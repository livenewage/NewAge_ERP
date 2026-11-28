import base64
import os
from datetime import datetime
import streamlit as st
from core.state_manager import (
    IMAGE_EXTS,
    UPLOAD_EXTS,
    extract_drive_folder_id,
    instant_backup,
    load_settings,
    safe_db_insert,
    safe_db_update,
    save_settings,
    upload_bytes_to_google_drive,
)
from core.pdf_studio import build_edition_pdf, render_newage_layout_html

try:
    import fitz
except ImportError:
    fitz = None


def _guess_mime(filename):
    low = (filename or "").lower()
    if low.endswith(".pdf"):
        return "application/pdf"
    if low.endswith(".avif"):
        return "image/avif"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".png"):
        return "image/png"
    if low.endswith((".html", ".htm")):
        return "text/html"
    return "image/jpeg"


def _pymupdf_extract_ad_info(pdf_path):
    doc = fitz.open(pdf_path)
    page_count = len(doc)
    pages_text = []
    ad_keywords = ["ad", "advt", "tender", "notice", "offer", "sale", "rate", "ro", "പരസ്യം", "ദർഘാസ്", "ഓഫർ"]
    detected_lines = []

    for p_idx, page in enumerate(doc):
        txt = page.get_text("text") or ""
        pages_text.append(txt)
        for line in txt.splitlines():
            ln = line.strip()
            if 4 <= len(ln) <= 120 and any(kw in ln.lower() for kw in ad_keywords):
                detected_lines.append(f"P{p_idx+1}: {ln}")

    combined = "\n".join(pages_text)
    client_guess = detected_lines[0] if detected_lines else f"PDF Edition ({page_count} Pages)"
    remarks_summary = (
        f"PyMuPDF Scan: {page_count} pages, {len(combined)} chars. "
        + ("Matches: " + " | ".join(detected_lines[:5]) if detected_lines else "No explicit ad keywords found.")
    )
    return {
        "client_name": client_guess[:100],
        "ad_size": f"{page_count} Page(s) Scanned",
        "ad_style": "Full Page",
        "custom_style": "",
        "client_type": "Private",
        "ad_color": "Colour",
        "comp_dept": "",
        "remarks": remarks_summary[:400],
        "has_ad": len(detected_lines) > 0,
    }


def render_designer_view(supabase, active_nav, current_user):
    st.subheader("🎨 Newspaper Page Layout & Print-Ready PDF Studio")
    st.caption(
        "Page Size: 35 cm x 56 cm (350mm x 560mm) | Body: 33.2 cm x 50.5 cm (332mm x 505mm) | Preserves Uploaded Page Templates & Malayalam TTF Fonts"
    )
    settings = load_settings()

    edition_date = st.date_input("Publishing / Issue Date", value=datetime.now().date(), key="designer_date")
    top_c1, top_c2 = st.columns([1.5, 1.5])
    with top_c1:
        new_add_page = st.text_input("Add Additional Page", key="new_add_pg_input")
        if st.button("➕ Add Page") and new_add_page.strip():
            if new_add_page.strip() not in st.session_state["custom_pages"]:
                st.session_state["custom_pages"].append(new_add_page.strip())
                instant_backup("designer_add_page", {"page": new_add_page.strip(), "user": current_user})
                st.rerun()
    with top_c2:
        st.info(f"✅ Confirmed: **{len(st.session_state['confirmed_pages'])} / {len(st.session_state['custom_pages'])}** Pages")

    if active_nav == "Page-by-Page Layout Studio":
        with st.expander("📄 Master Page Design Template (Keep Uploaded Page Design & Change Content/Images Only)", expanded=True):
            tpl_up = st.file_uploader(
                "Upload Master Newspaper PDF Template (Each page's design will be preserved as-is)",
                type=["pdf"],
                key="des_master_tpl_up",
            )
            if tpl_up is not None:
                os.makedirs("temp_uploads", exist_ok=True)
                tpl_path = os.path.join("temp_uploads", f"master_tpl_{edition_date}_{tpl_up.name}")
                with open(tpl_path, "wb") as tf:
                    tf.write(tpl_up.getbuffer())
                st.session_state["designer_master_tpl_path"] = tpl_path
                st.success(f"Master template active: {tpl_up.name}")
            elif st.session_state.get("saved_pdf_path") and os.path.exists(st.session_state["saved_pdf_path"]):
                st.session_state["designer_master_tpl_path"] = st.session_state["saved_pdf_path"]

            active_tpl = st.session_state.get("designer_master_tpl_path")
            keep_tpl_flag = st.checkbox(
                "Keep uploaded page design intact (only update content & images)",
                value=bool(active_tpl and os.path.exists(active_tpl)),
                key="des_keep_tpl_chk",
            )
            if active_tpl and os.path.exists(active_tpl):
                st.caption(f"Active Template File: `{os.path.basename(active_tpl)}`")
            else:
                st.caption("Upload a reference newspaper PDF above to lock its exact page designs across all pages.")

        sel_page = st.selectbox("Select Page to Design:", st.session_state["custom_pages"], key="designer_sel_page")
        db_articles = []
        if supabase:
            try:
                db_articles = (
                    supabase.table("approved_articles")
                    .select("*")
                    .eq("publish_date", str(edition_date))
                    .eq("page_name", sel_page)
                    .neq("status", "hold")
                    .execute()
                    .data
                    or []
                )
            except Exception as e:
                st.error(f"Error loading articles: {e}")

        extra_key = f"{edition_date}_{sel_page}"
        local_extras = st.session_state["local_extra_articles"].get(extra_key, [])
        all_page_articles = db_articles + local_extras

        with st.expander("➕ Add Extra News, Image (.avif, .webp, .png, .jpg) or Webpage File Directly to This Page", expanded=False):
            ex_head = st.text_input("Extra Article Headline", key=f"ex_h_{extra_key}")
            ex_body = st.text_area("Extra Article Content", height=120, key=f"ex_b_{extra_key}")
            ex_img = st.file_uploader("Upload Image / Webpage File (Optional)", type=UPLOAD_EXTS, key=f"ex_i_{extra_key}")
            if st.button("Add Article to Page", key=f"ex_btn_{extra_key}"):
                if ex_head.strip() and ex_body.strip():
                    new_id = f"local_{len(local_extras)}_{datetime.now().strftime('%H%M%S')}"
                    if ex_img is not None and ex_img.name.lower().endswith(IMAGE_EXTS):
                        st.session_state["article_images"][new_id] = base64.b64encode(ex_img.getvalue()).decode("utf-8")
                    st.session_state["local_extra_articles"].setdefault(extra_key, []).append({
                        "id": new_id,
                        "headline": ex_head.strip(),
                        "body": ex_body.strip(),
                        "is_local": True,
                    })
                    instant_backup("designer_extra_article", {"page": sel_page, "headline": ex_head.strip(), "user": current_user})
                    st.rerun()
                else:
                    st.warning("Please enter both headline and content.")

        edited_articles_for_page = []
        for idx, art in enumerate(all_page_articles):
            art_id = str(art.get("id", idx))
            with st.expander(f"📌 {idx+1}. {art.get('headline')}", expanded=True):
                ec1, ec2 = st.columns([2, 1])
                with ec1:
                    ed_head = st.text_input("Edit Headline", value=art.get("headline", ""), key=f"ed_h_{art_id}")
                    ed_body = st.text_area("Edit Content", value=art.get("body", ""), height=140, key=f"ed_b_{art_id}")
                with ec2:
                    up_img = st.file_uploader("Choose Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key=f"img_up_{art_id}")
                    if up_img is not None and up_img.name.lower().endswith(IMAGE_EXTS):
                        img_bytes = up_img.getvalue()
                        st.session_state["article_images"][art_id] = base64.b64encode(img_bytes).decode("utf-8")
                        st.image(img_bytes, width=180)
                    elif art_id in st.session_state["article_images"]:
                        st.image(base64.b64decode(st.session_state["article_images"][art_id]), width=180)

                    if not art.get("is_local", False):
                        if st.button("↩️ Return to Editor (Hold)", key=f"ret_ed_{art_id}"):
                            safe_db_update(supabase, "approved_articles", {"status": "hold"}, "id", art["id"])
                            instant_backup("return_to_editor", {"id": art["id"], "headline": art.get("headline")})
                            st.warning("Article returned to Editor!")
                            st.rerun()
                    else:
                        if st.button("🗑️ Remove Extra Article", key=f"rem_loc_{art_id}"):
                            st.session_state["local_extra_articles"][extra_key] = [
                                x for x in local_extras if str(x.get("id")) != art_id
                            ]
                            st.rerun()

                if st.button("💾 Save Text Changes", key=f"save_txt_{art_id}"):
                    if not art.get("is_local", False) and "id" in art:
                        safe_db_update(supabase, "approved_articles", {"headline": ed_head, "body": ed_body}, "id", art["id"])
                    else:
                        for x in st.session_state["local_extra_articles"].get(extra_key, []):
                            if str(x.get("id")) == art_id:
                                x["headline"], x["body"] = ed_head, ed_body
                    instant_backup("designer_edit_text", {"id": art_id, "headline": ed_head})
                    st.success("Saved!")
                    st.rerun()

                edited_articles_for_page.append({"id": art_id, "headline": ed_head, "body": ed_body})

        st.markdown("---")
        gc1, gc2, gc3 = st.columns(3)
        with gc1:
            if st.button("✨ Generate Page Design", type="primary", use_container_width=True):
                st.session_state[f"show_preview_{sel_page}"] = True
                st.session_state["design_variants"].setdefault(sel_page, 0)
        with gc2:
            if st.button("🔄 Try Another Content Arrangement", use_container_width=True):
                st.session_state[f"show_preview_{sel_page}"] = True
                st.session_state["design_variants"][sel_page] = st.session_state["design_variants"].get(sel_page, 0) + 1
        with gc3:
            if st.button("✅ Confirm Page Design", type="primary", use_container_width=True):
                st.session_state["confirmed_pages"][sel_page] = {
                    "articles": edited_articles_for_page,
                    "variant": st.session_state["design_variants"].get(sel_page, 0),
                    "keep_template": keep_tpl_flag,
                }
                instant_backup(
                    "confirm_page_design",
                    {"page": sel_page, "date": str(edition_date), "articles_count": len(edited_articles_for_page)},
                )
                st.success(f"🎉 {sel_page} design confirmed!")

        if st.session_state.get(f"show_preview_{sel_page}", False):
            v_idx = st.session_state["design_variants"].get(sel_page, 0)
            st.markdown(render_newage_layout_html(sel_page, edition_date, edited_articles_for_page, v_idx), unsafe_allow_html=True)

    elif active_nav == "Full Edition Preview & PDF":
        if not st.session_state["confirmed_pages"]:
            st.warning("No pages confirmed yet. Confirm pages in 'Page-by-Page Layout Studio' first.")
        else:
            if st.button("👁️ Preview Full Edition in Page Order", type="primary"):
                st.session_state["show_full_edition"] = True

            if st.session_state.get("show_full_edition", False):
                for pg_name in sorted(st.session_state["confirmed_pages"].keys()):
                    pg_info = st.session_state["confirmed_pages"][pg_name]
                    st.markdown(f"### 📄 {pg_name}")
                    st.markdown(
                        render_newage_layout_html(pg_name, edition_date, pg_info["articles"], pg_info["variant"]),
                        unsafe_allow_html=True,
                    )

            tpl_path = st.session_state.get("designer_master_tpl_path")
            pdf_filename = f"Newage_{edition_date.strftime('%b')} {edition_date.strftime('%d')}.pdf"
            pdf_bytes = build_edition_pdf(st.session_state["confirmed_pages"], edition_date, template_pdf_path=tpl_path)

            dc1, dc2 = st.columns(2)
            with dc1:
                st.download_button(
                    label=f"📥 Download High-Quality PDF ({pdf_filename})",
                    data=pdf_bytes,
                    file_name=pdf_filename,
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
            with dc2:
                if st.button("☁️ Save Final PDF to Google Drive & Archive", type="primary", use_container_width=True):
                    up_url, up_msg = upload_bytes_to_google_drive(pdf_bytes, pdf_filename, mime_type="application/pdf")
                    arch_rec = {
                        "edition_date": str(edition_date),
                        "edition_title": f"Designer Final Edition ({edition_date})",
                        "total_pages": len(st.session_state["confirmed_pages"]),
                        "notes": "Designer Studio Final PDF",
                        "file_path": "",
                        "drive_url": up_url,
                        "created_by": current_user,
                    }
                    instant_backup("designer_final_pdf", arch_rec)
                    safe_db_insert(supabase, "edition_archive", arch_rec)
                    if up_url:
                        st.success(f"Uploaded to Google Drive! {up_msg}")
                    else:
                        st.warning(up_msg)

    elif active_nav == "PDF Edition Upload & Ad Scan":
        st.markdown("#### 📤 Designer PDF Edition Upload, Ad Scan & RO Sync")
        no_ad_day = st.checkbox("No Advertisement on This Day (No Ad)", value=False, key="des_no_ad_checkbox")
        pdf_file = st.file_uploader("Upload Edition PDF / Webpage / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="des_edition_pdf_uploader")
        gdrive_pdf_link = st.text_input(
            "Google Drive Folder / File Link",
            value=settings.get("gdrive_folder_url", ""),
            key="des_pdf_gdrive",
        )

        saved_pdf_path = st.session_state.get("des_saved_pdf_path")
        uploaded_pdf_bytes = st.session_state.get("des_uploaded_pdf_bytes")
        uploaded_pdf_name = st.session_state.get("des_uploaded_pdf_name")

        if pdf_file is not None:
            uploaded_pdf_bytes = bytes(pdf_file.getbuffer())
            uploaded_pdf_name = pdf_file.name
            os.makedirs("temp_uploads", exist_ok=True)
            saved_pdf_path = os.path.join("temp_uploads", uploaded_pdf_name)
            with open(saved_pdf_path, "wb") as f:
                f.write(uploaded_pdf_bytes)
            st.session_state["des_saved_pdf_path"] = saved_pdf_path
            st.session_state["des_uploaded_pdf_bytes"] = uploaded_pdf_bytes
            st.session_state["des_uploaded_pdf_name"] = uploaded_pdf_name
            if uploaded_pdf_name.lower().endswith(".pdf"):
                st.session_state["designer_master_tpl_path"] = saved_pdf_path

        if "des_ad_extracted_data" not in st.session_state:
            st.session_state["des_ad_extracted_data"] = {
                "client_name": "",
                "ad_size": "",
                "ad_style": "Full Page",
                "custom_style": "",
                "client_type": "Private",
                "ad_color": "Colour",
                "comp_dept": "",
                "remarks": "",
                "has_ad": True,
            }

        if st.button("📥 Fetch Advertisement Data from PDF", key="des_fetch_ad_btn"):
            if not saved_pdf_path or not os.path.exists(saved_pdf_path) or not saved_pdf_path.lower().endswith(".pdf"):
                st.warning("Please upload a PDF file first.")
            elif fitz is None:
                st.error("PyMuPDF (fitz) is not installed.")
            else:
                try:
                    st.session_state["des_ad_extracted_data"] = _pymupdf_extract_ad_info(saved_pdf_path)
                    st.success("Extracted PDF data via PyMuPDF!")
                    st.rerun()
                except Exception as e:
                    st.error(f"PyMuPDF error: {e}")

        ad_state = st.session_state["des_ad_extracted_data"]
        client_name = st.text_input("Advertiser / Client Name (Optional)", value=ad_state.get("client_name", ""), key="des_ad_client")
        ad_styles = ["Jacket", "Full Page", "Half Page", "Quarter Page", "Box Ad", "Tender Ad", "Custom"]
        def_idx = ad_styles.index(ad_state.get("ad_style", "Full Page")) if ad_state.get("ad_style") in ad_styles else 1
        ad_style = st.selectbox("Ad Style", ad_styles, index=def_idx, key="des_ad_style")
        custom_style = st.text_input("Custom Ad Style", value=ad_state.get("custom_style", ""), key="des_ad_cstyle") if ad_style == "Custom" else ""
        ad_size = st.text_input("Ad Size", value=ad_state.get("ad_size", ""), key="des_ad_size")
        ad_color = st.selectbox("Ad Color", ["Colour", "Black & White (B&W)"], index=0 if ad_state.get("ad_color") == "Colour" else 1, key="des_ad_color")
        grp_opts = settings.get("client_groups", ["Private", "PRD"])
        client_type = st.selectbox("Client / Institution Group", grp_opts, key="des_ad_grp")
        comp_dept = st.text_input("Company / Department", value=ad_state.get("comp_dept", ""), key="des_ad_dept")
        remarks = st.text_area("Remarks", value=ad_state.get("remarks", ""), key="des_ad_rem")
        ro_file = st.file_uploader("Upload Release Order (RO) / Webpage / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="des_ro_uploader")

        if st.button("Save & Sync Edition", type="primary", key="des_save_sync_btn"):
            if gdrive_pdf_link.strip():
                settings["gdrive_folder_url"] = gdrive_pdf_link.strip()
                settings["gdrive_folder_id"] = extract_drive_folder_id(gdrive_pdf_link.strip())
                save_settings(settings)

            drive_pdf_url = gdrive_pdf_link.strip()
            drive_status_msgs = []
            if uploaded_pdf_bytes and uploaded_pdf_name:
                up_url, up_msg = upload_bytes_to_google_drive(
                    uploaded_pdf_bytes,
                    f"{edition_date}_{uploaded_pdf_name}",
                    mime_type=_guess_mime(uploaded_pdf_name),
                    override_link=gdrive_pdf_link,
                )
                if up_url:
                    drive_pdf_url = up_url
                drive_status_msgs.append(up_msg)

            ro_drive_url = ""
            ro_fname = ""
            if ro_file is not None:
                ro_bytes = bytes(ro_file.getbuffer())
                ro_fname = ro_file.name
                r_url, r_msg = upload_bytes_to_google_drive(
                    ro_bytes, f"RO_{edition_date}_{ro_fname}", mime_type=_guess_mime(ro_fname), override_link=gdrive_pdf_link
                )
                if r_url:
                    ro_drive_url = r_url
                drive_status_msgs.append(f"RO: {r_msg}")

            effective_has_ad = False if no_ad_day else bool(client_name.strip() or ad_state.get("has_ad", True))
            final_client = "No Advertisement" if no_ad_day else (client_name.strip() or "Designer Edition Upload")
            ro_note = f"RO File: {ro_fname} | RO Drive: {ro_drive_url}".strip(" |") if (ro_fname or ro_drive_url) else ""
            ad_rec = {
                "publish_date": str(edition_date),
                "has_ad": effective_has_ad,
                "client_name": final_client,
                "ad_style": custom_style.strip() if (ad_style == "Custom" and custom_style.strip()) else ad_style,
                "ad_size": ad_size.strip(),
                "ad_color": ad_color,
                "client_type": client_type,
                "comp_dept": comp_dept.strip(),
                "remarks": f"{remarks.strip()} | {ro_note}".strip(" |"),
                "ro_attached": bool(ro_file or ro_drive_url),
                "ro_drive_url": ro_drive_url,
                "ro_file_name": ro_fname,
                "uploaded_by_role": "Designer",
                "created_by": current_user,
            }
            instant_backup("designer_edition_ad", ad_rec)
            ok_ad, err_ad = safe_db_insert(supabase, "newspaper_ads", ad_rec)

            arch_rec = {
                "edition_date": str(edition_date),
                "edition_title": f"NewAge Edition ({edition_date})",
                "total_pages": len(st.session_state["custom_pages"]),
                "notes": "No Advertisement" if no_ad_day else f"Ad: {final_client} ({ad_rec['ad_style']}) | {ro_note}".strip(" |"),
                "file_path": saved_pdf_path or "",
                "drive_url": drive_pdf_url,
                "created_by": current_user,
            }
            instant_backup("designer_edition_archive", arch_rec)
            safe_db_insert(supabase, "edition_archive", arch_rec)

            info_txt = " • ".join(drive_status_msgs) if drive_status_msgs else "Edition recorded."
            if ok_ad:
                st.success(f"Edition saved! {info_txt}")
            else:
                st.warning(f"{info_txt} | DB note: {err_ad}")