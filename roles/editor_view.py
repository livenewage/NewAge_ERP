import json
import os
import re
from datetime import datetime, timedelta, time
import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from scraper import scan_headlines_from_url, fetch_full_content
from mail_fetcher import fetch_unread_emails
from core.state_manager import (
    UPLOAD_EXTS,
    extract_drive_folder_id,
    instant_backup,
    safe_db_insert,
    safe_db_update,
    save_settings,
    upload_bytes_to_google_drive,
)
import config

try:
    import fitz
except ImportError:
    fitz = None

client = (
    genai.Client(api_key=config.GEMINI_API_KEY)
    if config.GEMINI_API_KEY and "YOUR_GEMINI" not in config.GEMINI_API_KEY
    else None
)


def _fast_clean_text(txt):
    junk_patterns = [
        r"(?i)subscribe\s*(now|here)?",
        r"(?i)follow\s*us\s*on",
        r"(?i)read\s*also\s*:",
        r"(?i)ഇതും\s*കൂടി\s*വായിക്കൂ",
        r"(?i)കൂടുതൽ\s*വാർത്തകൾക്കായി",
        r"(?i)advertisement\s*[:\-]?",
        r"(?i)sponsored\s*content",
        r"(?i)download\s*(our\s*)?(app|android|ios)",
        r"(?i)whatsapp\s*channel",
        r"(?i)telegram\s*channel",
        r"(?i)all\s*rights\s*reserved",
    ]
    lines = []
    for line in str(txt or "").splitlines():
        s = line.strip()
        if not s or len(s) < 6:
            continue
        if any(re.search(pat, s) for pat in junk_patterns):
            continue
        lines.append(s)
    return "\n\n".join(lines)


def _clean_articles_with_progress(articles, selected_categories, use_ai=False):
    prepared = []
    for a in articles or []:
        h = re.sub(r"\s+", " ", str((a or {}).get("headline", ""))).strip()
        b = _fast_clean_text((a or {}).get("body", ""))
        if h or b:
            prepared.append({
                "headline": h,
                "body": b if b else h,
                "url": (a or {}).get("url", ""),
            })

    if not prepared:
        return []

    prog = st.progress(0, text="Cleaning articles...")
    cleaned_final = []
    total = len(prepared)

    if use_ai and client:
        batch_size = 3
        cats_str = ", ".join(selected_categories or ["Business", "Economy", "Finance", "Market"])
        for start_i in range(0, total, batch_size):
            batch = prepared[start_i : start_i + batch_size]
            prompt = f"""
Clean these newspaper articles for NewAge Business Daily ({cats_str}).
Remove ads/promos/nav clutter, keep all factual news content intact.
Return strictly valid JSON array: [{{"clean_headline": "...", "clean_body": "..."}}]

Articles JSON:
{json.dumps([{"headline": x["headline"], "body": x["body"][:2200]} for x in batch], ensure_ascii=False)}
"""
            try:
                resp = client.models.generate_content(model="gemini-3.8-flash", contents=prompt)
                raw = re.sub(r"^```json\s*|\s*```$", "", (resp.text or "").strip(), flags=re.MULTILINE).strip()
                parsed = json.loads(raw)
                if isinstance(parsed, list) and len(parsed) == len(batch):
                    for orig, p_item in zip(batch, parsed):
                        ch = _fast_clean_text((p_item or {}).get("clean_headline") or orig["headline"]) or orig["headline"]
                        cb = _fast_clean_text((p_item or {}).get("clean_body") or orig["body"]) or orig["body"]
                        cleaned_final.append({"headline": ch, "body": cb, "url": orig["url"]})
                else:
                    cleaned_final.extend(batch)
            except Exception:
                cleaned_final.extend(batch)

            pct = min(100, int(((start_i + len(batch)) / total) * 100))
            prog.progress(pct, text=f"Cleaning progress: {pct}%")
    else:
        for idx_p, item_p in enumerate(prepared):
            cleaned_final.append(item_p)
            pct = int(((idx_p + 1) / total) * 100)
            prog.progress(pct, text=f"Fast cleaning progress: {pct}%")

    prog.progress(100, text="Cleaning completed!")
    return cleaned_final


def _pymupdf_extract_ad_info(pdf_path):
    doc = fitz.open(pdf_path)
    try:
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
    finally:
        try:
            doc.close()
        except Exception:
            pass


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


def render_editor_view(supabase, settings, active_nav, current_user):
    st.subheader("📰 Editor News Desk & Edition Management")
    st.caption("Structured editorial workflow: Fetch & Clean News ➔ Assign Pages & Sync to Designer ➔ Manage Editions & ROs")

    with st.expander("⚙️ Desk Configuration (Categories, Websites, Pages & Google Drive)", expanded=False):
        c1, c2, c3 = st.columns(3)
        with c1:
            nc = st.text_input("New Category", key="nc_input")
            if st.button("Add Category") and nc.strip():
                if nc.strip() not in settings["categories"]:
                    settings["categories"].append(nc.strip())
                    save_settings(settings)
                    st.rerun()
            rc = st.selectbox("Remove Category", ["Select..."] + settings["categories"], key="rc_select")
            if st.button("Delete Category") and rc != "Select...":
                settings["categories"].remove(rc)
                save_settings(settings)
                st.rerun()
        with c2:
            nw = st.text_input("New Website URL", key="nw_input")
            if st.button("Add Website") and nw.strip().startswith("http"):
                if nw.strip() not in settings["websites"]:
                    settings["websites"].append(nw.strip())
                    save_settings(settings)
                    st.rerun()
            rw = st.selectbox("Remove Website", ["Select..."] + settings["websites"], key="rw_select")
            if st.button("Delete Website") and rw != "Select...":
                settings["websites"].remove(rw)
                save_settings(settings)
                st.rerun()
        with c3:
            np_new = st.text_input("Add Extra Page", key="ed_add_pg_in")
            if st.button("Add Extra Page") and np_new.strip():
                if np_new.strip() not in st.session_state["custom_pages"]:
                    st.session_state["custom_pages"].append(np_new.strip())
                    st.rerun()

        st.markdown("---")
        gd1, gd2 = st.columns(2)
        with gd1:
            gd_folder_in = st.text_input(
                "Google Drive Folder URL or Folder ID",
                value=settings.get("gdrive_folder_url") or settings.get("gdrive_folder_id") or "",
                key="ed_gd_folder_in",
            )
        with gd2:
            gd_oauth_in = st.text_input(
                "OAuth Credentials JSON Path",
                value=settings.get("gdrive_oauth_path") or "oauth_credentials.json",
                key="ed_gd_oauth_in",
            )
        if st.button("💾 Save Google Drive Settings", key="ed_save_gd_btn"):
            settings["gdrive_folder_url"] = gd_folder_in.strip()
            settings["gdrive_folder_id"] = extract_drive_folder_id(gd_folder_in)
            settings["gdrive_oauth_path"] = gd_oauth_in.strip() or "oauth_credentials.json"
            save_settings(settings)
            instant_backup("gdrive_settings", {"folder": gd_folder_in.strip()})
            st.success("Google Drive settings saved!")

    if active_nav == "Web & Mail News Fetcher":
        with st.container(border=True):
            st.markdown("#### Step 1: Source & Time Window Selection")
            cat_choices = ["All Categories"] + list(settings["categories"])
            web_choices = ["All Websites"] + list(settings["websites"])

            dd1, dd2 = st.columns(2)
            with dd1:
                cat_dd = st.selectbox("Target Categories:", options=cat_choices, index=0, key="ed_cat_dropdown")
            with dd2:
                web_dd = st.selectbox("Websites to Scan:", options=web_choices, index=0, key="ed_web_dropdown")

            default_cats = settings["categories"] if cat_dd == "All Categories" else [cat_dd]
            default_webs = settings["websites"] if web_dd == "All Websites" else [web_dd]

            with st.expander("Custom Multi-Select (Optional)", expanded=False):
                multi_cats = st.multiselect(
                    "Select Categories:",
                    options=settings["categories"],
                    default=default_cats,
                    key="ed_cats_multi",
                )
                multi_webs = st.multiselect(
                    "Select Websites:",
                    options=settings["websites"],
                    default=default_webs,
                    key="ed_webs_multi",
                )

            sel_cats = multi_cats or default_cats
            sel_webs = multi_webs or default_webs

            t1, t2, t3, t4, t5 = st.columns([1.2, 1, 1.2, 1, 1.5])
            yesterday = datetime.now().date() - timedelta(days=1)
            today = datetime.now().date()
            with t1:
                start_date = st.date_input("From Date", value=yesterday)
            with t2:
                start_time = st.time_input("From Time", value=time(17, 0))
            with t3:
                end_date = st.date_input("To Date", value=today)
            with t4:
                end_time = st.time_input("To Time", value=time(17, 0))
            with t5:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                inc_gmail = st.checkbox("Include Gmail Unread", value=True)

            use_ai_clean = st.checkbox("Use Smart AI Cleaning", value=False)
            start_dt = datetime.combine(start_date, start_time)
            end_dt = datetime.combine(end_date, end_time)

            if st.button("🔍 Scan Headlines", type="primary", use_container_width=True):
                if start_dt >= end_dt:
                    st.error("'From' time must be earlier than 'To' time.")
                else:
                    scanned, scan_logs = [], []
                    seen_u, seen_t = set(), set()
                    p_bar = st.progress(0, text="Scanning sources...")
                    tot_s = max(1, len(sel_webs) + (1 if inc_gmail else 0))
                    step_i = 0
                    for url in sel_webs:
                        domain_label = url.split("/")[2] if len(url.split("/")) > 2 else url
                        try:
                            arts, msg = scan_headlines_from_url(url, start_dt, end_dt, seen_u, seen_t)
                        except Exception as sc_err:
                            arts, msg = [], f"Scan error: {sc_err}"
                        scanned.extend(arts or [])
                        scan_logs.append(f"🌐 **{domain_label}** ➔ {msg}")
                        step_i += 1
                        p_bar.progress(min(100, int((step_i / tot_s) * 100)), text=f"Scanning {domain_label}...")
                    if inc_gmail:
                        try:
                            gmail_arts = fetch_unread_emails(start_dt, end_dt) or []
                            g_msg = f"Fetched {len(gmail_arts)} emails"
                        except Exception as gm_err:
                            gmail_arts, g_msg = [], f"Gmail error: {gm_err}"
                        scanned.extend(gmail_arts)
                        scan_logs.append(f"📧 **Gmail Inbox** ➔ {g_msg}")
                        step_i += 1
                        p_bar.progress(100, text="Scan finished!")
                    st.session_state["scanned_headlines"] = scanned
                    st.session_state["scan_logs"] = scan_logs
                    st.session_state["fetched_full"] = []
                    st.rerun()

        if st.session_state.get("scan_logs"):
            with st.expander("📊 Scan Status Report", expanded=True):
                for log in st.session_state["scan_logs"]:
                    st.markdown(log)

        scanned_list = st.session_state.get("scanned_headlines", [])
        if scanned_list:
            with st.container(border=True):
                st.subheader(f"Step 2: Scanned Headlines ({len(scanned_list)} found)")
                selected_for_fetch = []
                for i, item in enumerate(scanned_list):
                    if st.checkbox(
                        f"[{item.get('source', 'Unknown')}] {item.get('headline', '')} ({item.get('time', '')})",
                        value=True,
                        key=f"scan_chk_{i}",
                    ):
                        selected_for_fetch.append(item)

                if st.button("⚡ Fetch Full Content & Clean", type="primary"):
                    raw_full = []
                    f_bar = st.progress(0, text="Fetching full articles...")
                    total_sel = max(1, len(selected_for_fetch))
                    for idx_f, art in enumerate(selected_for_fetch):
                        try:
                            body = art.get("body", "") if art.get("url") == "Gmail Inbox" else fetch_full_content(art["url"])
                        except Exception:
                            body = art.get("body", "")
                        if not body or len(str(body).strip()) < 10:
                            body = art.get("body", "") or art.get("headline", "")
                        raw_full.append({"headline": art.get("headline", ""), "body": body, "url": art.get("url", "")})
                        f_bar.progress(min(100, int(((idx_f + 1) / total_sel) * 100)), text=f"Fetched {idx_f + 1}/{total_sel}")

                    st.session_state["fetched_full"] = _clean_articles_with_progress(raw_full, sel_cats, use_ai=use_ai_clean)
                    st.rerun()

        fetched_list = st.session_state.get("fetched_full", [])
        if fetched_list:
            st.markdown("---")
            st.subheader(f"Step 3: Cleaned Articles ({len(fetched_list)} ready)")
            st.bar_chart(
                pd.DataFrame({"Articles Ready": [len(fetched_list)], "Sources": [len(sel_webs)]}, index=["Current Batch"]),
                height=120,
            )
            with st.container(border=True):
                target_pub_date = st.date_input("Target Publishing Date:", value=datetime.now().date(), key="sync_pub_date")
            page_options = st.session_state["custom_pages"]
            selected_dl, article_page_mapping = [], {}

            for idx, art in enumerate(fetched_list):
                with st.container(border=True):
                    st.markdown(
                        f'<div class="news-card" style="border:none; box-shadow:none; padding:0; margin-bottom:8px;"><div class="news-title">{idx + 1}. {art.get("headline", "")}</div><div class="news-body">{art.get("body", "")}</div></div>',
                        unsafe_allow_html=True,
                    )
                    assigned_pg = st.selectbox(f"Assign Page #{idx+1}", page_options, key=f"page_sel_{idx}")
                    if st.checkbox(f"Include #{idx+1} — {art.get('headline', '')[:50]}...", value=True, key=f"dl_chk_{idx}"):
                        selected_dl.append((idx, art))
                        article_page_mapping[idx] = assigned_pg

            c_d1, c_d2 = st.columns(2)
            with c_d1:
                if selected_dl:
                    export_str = "\n\n".join(
                        [f"{item.get('headline', '')}\n\n{item.get('body', '')}\n\n" + "=" * 70 for _, item in selected_dl]
                    )
                    st.download_button(
                        label=f"📥 Download Selected ({len(selected_dl)}) as .TXT",
                        data=export_str,
                        file_name=f"NewAge_News_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
                        mime="text/plain",
                        type="primary",
                        use_container_width=True,
                    )
            with c_d2:
                if st.button("🚀 Sync Approved Articles to Designer Desk", type="primary", use_container_width=True):
                    ok_cnt = 0
                    for idx, item in selected_dl:
                        actual_page = article_page_mapping.get(idx, page_options[0])
                        rec = {
                            "publish_date": str(target_pub_date),
                            "page_name": actual_page,
                            "headline": item.get("headline", ""),
                            "body": item.get("body", ""),
                            "url": item.get("url", ""),
                            "status": "approved",
                            "created_by": current_user,
                        }
                        instant_backup("approved_article", rec)
                        ok, _ = safe_db_insert(supabase, "approved_articles", rec)
                        if ok:
                            ok_cnt += 1
                    st.success(f"Synced {ok_cnt} article(s) to Designer Desk & backed up!")

    elif active_nav == "PDF Edition Upload & Ad Scan":
        with st.container(border=True):
            pub_date = st.date_input("Publishing Date", value=datetime.now().date(), key="pdf_pub_date")
            no_ad_day = st.checkbox("No Advertisement on This Day (No Ad)", value=False, key="no_ad_checkbox")
            pdf_file = st.file_uploader("Upload Edition PDF / Webpage / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="edition_pdf_uploader")
            gdrive_pdf_link = st.text_input(
                "Google Drive Folder / File Link",
                value=settings.get("gdrive_folder_url", ""),
                key="ed_pdf_gdrive",
            )

        saved_pdf_path = st.session_state.get("saved_pdf_path")
        uploaded_pdf_bytes = st.session_state.get("uploaded_pdf_bytes")
        uploaded_pdf_name = st.session_state.get("uploaded_pdf_name")

        if pdf_file is not None:
            uploaded_pdf_bytes = bytes(pdf_file.getbuffer())
            uploaded_pdf_name = pdf_file.name
            os.makedirs("temp_uploads", exist_ok=True)
            saved_pdf_path = os.path.join("temp_uploads", uploaded_pdf_name)
            with open(saved_pdf_path, "wb") as f:
                f.write(uploaded_pdf_bytes)
            st.session_state["saved_pdf_path"] = saved_pdf_path
            st.session_state["uploaded_pdf_bytes"] = uploaded_pdf_bytes
            st.session_state["uploaded_pdf_name"] = uploaded_pdf_name

        if saved_pdf_path and os.path.exists(saved_pdf_path):
            with st.container(border=True):
                m_c1, m_c2, m_c3 = st.columns([3, 1, 1])
                with m_c1:
                    st.info(f"Active File: **{os.path.basename(saved_pdf_path)}**")
                with m_c2:
                    if st.button("🗑️ Delete File", key="ed_del_uploaded_pdf"):
                        try:
                            os.remove(saved_pdf_path)
                        except Exception:
                            pass
                        st.session_state["saved_pdf_path"] = None
                        st.session_state["uploaded_pdf_bytes"] = None
                        st.session_state["uploaded_pdf_name"] = None
                        st.rerun()
                with m_c3:
                    if st.button("🔄 Replace File", key="ed_rep_uploaded_pdf"):
                        st.session_state["saved_pdf_path"] = None
                        st.session_state["uploaded_pdf_bytes"] = None
                        st.session_state["uploaded_pdf_name"] = None
                        st.rerun()

        if "ad_extracted_data" not in st.session_state:
            st.session_state["ad_extracted_data"] = {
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

        with st.container(border=True):
            scan_mode = st.radio(
                "Extraction Method",
                ["Non-AI Fast Text Scan (PyMuPDF)", "AI Vision / Smart Scan (Gemini)"],
                key="pdf_scan_mode",
            )

            if st.button("📥 Fetch Advertisement Data from PDF"):
                if not saved_pdf_path or not os.path.exists(saved_pdf_path):
                    st.warning("Please upload a PDF file first.")
                elif scan_mode.startswith("Non-AI"):
                    if fitz is None:
                        st.error("PyMuPDF (fitz) is not installed. Run: pip install pymupdf")
                    else:
                        try:
                            st.session_state["ad_extracted_data"] = _pymupdf_extract_ad_info(saved_pdf_path)
                            st.success("Extracted PDF data via PyMuPDF!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"PyMuPDF error: {e}")
                else:
                    if not client:
                        st.error("Gemini API Key missing in config.py")
                    else:
                        try:
                            with open(saved_pdf_path, "rb") as f:
                                pdf_bytes = f.read()
                            prompt = (
                                "Analyze this newspaper PDF for advertisements. "
                                "Return strictly valid JSON: {\"has_ad\": bool, \"client_name\": str, \"ad_size\": str, \"ad_style\": str, \"ad_color\": str}."
                            )
                            pdf_part = types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")
                            resp = client.models.generate_content(model="gemini-3.8-flash", contents=[prompt, pdf_part])
                            raw = re.sub(r"^```json\s*|\s*```$", "", (resp.text or "").strip(), flags=re.MULTILINE).strip()
                            ad_data = json.loads(raw)
                            st.session_state["ad_extracted_data"] = {
                                "client_name": ad_data.get("client_name", ""),
                                "ad_size": ad_data.get("ad_size", ""),
                                "ad_style": ad_data.get("ad_style", "Full Page"),
                                "custom_style": "",
                                "client_type": "Private",
                                "ad_color": ad_data.get("ad_color", "Colour"),
                                "comp_dept": "",
                                "remarks": "",
                                "has_ad": bool(ad_data.get("has_ad", True)),
                            }
                            st.success("AI Vision scan completed!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error analyzing PDF via AI: {e}")

        ad_state = st.session_state["ad_extracted_data"]
        with st.container(border=True):
            client_name = st.text_input("Advertiser / Client Name (Optional)", value=ad_state.get("client_name", ""))
            ad_styles = ["Jacket", "Full Page", "Half Page", "Quarter Page", "Box Ad", "Tender Ad", "Custom"]
            def_idx = ad_styles.index(ad_state.get("ad_style", "Full Page")) if ad_state.get("ad_style") in ad_styles else 1
            ad_style = st.selectbox("Ad Style", ad_styles, index=def_idx)
            custom_style = st.text_input("Custom Ad Style", value=ad_state.get("custom_style", "")) if ad_style == "Custom" else ""
            ad_size = st.text_input("Ad Size", value=ad_state.get("ad_size", ""))
            ad_color = st.selectbox("Ad Color", ["Colour", "Black & White (B&W)"], index=0 if ad_state.get("ad_color") == "Colour" else 1)
            grp_opts = settings.get("client_groups", ["Private", "PRD"])
            client_type = st.selectbox("Client / Institution Group", grp_opts)
            comp_dept = st.text_input("Company / Department", value=ad_state.get("comp_dept", ""))
            remarks = st.text_area("Remarks", value=ad_state.get("remarks", ""))
            ro_file = st.file_uploader("Upload Release Order (RO) / Webpage / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="ro_uploader")

            if st.button("Save & Sync Edition", type="primary"):
                if gdrive_pdf_link.strip():
                    settings["gdrive_folder_url"] = gdrive_pdf_link.strip()
                    settings["gdrive_folder_id"] = extract_drive_folder_id(gdrive_pdf_link.strip())
                    save_settings(settings)

                drive_pdf_url = gdrive_pdf_link.strip()
                drive_status_msgs = []
                local_kept_path = saved_pdf_path or ""
                if uploaded_pdf_bytes and uploaded_pdf_name:
                    up_url, up_msg = upload_bytes_to_google_drive(
                        uploaded_pdf_bytes,
                        f"{pub_date}_{uploaded_pdf_name}",
                        mime_type=_guess_mime(uploaded_pdf_name),
                        override_link=gdrive_pdf_link,
                    )
                    if up_url:
                        drive_pdf_url = up_url
                        if local_kept_path and os.path.exists(local_kept_path):
                            try:
                                os.remove(local_kept_path)
                            except Exception:
                                pass
                        local_kept_path = ""
                        st.session_state["saved_pdf_path"] = None
                    drive_status_msgs.append(up_msg)

                ro_drive_url = ""
                ro_fname = ""
                if ro_file is not None:
                    ro_bytes = bytes(ro_file.getbuffer())
                    ro_fname = ro_file.name
                    r_url, r_msg = upload_bytes_to_google_drive(
                        ro_bytes, f"RO_{pub_date}_{ro_fname}", mime_type=_guess_mime(ro_fname), override_link=gdrive_pdf_link
                    )
                    if r_url:
                        ro_drive_url = r_url
                    drive_status_msgs.append(f"RO: {r_msg}")

                effective_has_ad = False if no_ad_day else bool(client_name.strip() or ad_state.get("has_ad", True))
                final_client = "No Advertisement" if no_ad_day else (client_name.strip() or "Edition Upload")
                ro_note = f"RO File: {ro_fname} | RO Drive: {ro_drive_url}".strip(" |") if (ro_fname or ro_drive_url) else ""
                ad_rec = {
                    "publish_date": str(pub_date),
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
                    "uploaded_by_role": "Editor",
                    "created_by": current_user,
                }
                instant_backup("edition_ad", ad_rec)
                ok_ad, err_ad = safe_db_insert(supabase, "newspaper_ads", ad_rec)

                arch_rec = {
                    "edition_date": str(pub_date),
                    "edition_title": f"NewAge Edition ({pub_date})",
                    "total_pages": len(st.session_state["custom_pages"]),
                    "notes": "No Advertisement" if no_ad_day else f"Ad: {final_client} ({ad_rec['ad_style']}) | {ro_note}".strip(" |"),
                    "file_path": local_kept_path,
                    "drive_url": drive_pdf_url,
                    "created_by": current_user,
                }
                instant_backup("edition_archive", arch_rec)
                safe_db_insert(supabase, "edition_archive", arch_rec)

                info_txt = " • ".join(drive_status_msgs) if drive_status_msgs else "Edition recorded."
                if ok_ad:
                    st.success(f"Edition saved! {info_txt}")
                else:
                    st.warning(f"{info_txt} | DB note: {err_ad}")

    elif active_nav == "Update RO / Documents":
        with st.container(border=True):
            up_date = st.date_input("Select Publishing Date", value=datetime.now().date(), key="up_ro_date")
            up_client = st.text_input("Client Name / Identifier", key="up_ro_client")
            ro_num_in = st.text_input("RO Number", key="up_ro_num")
            ro_drive_in = st.text_input("Google Drive Folder / Link", value=settings.get("gdrive_folder_url", ""), key="up_ro_gd_link")
            late_ro_file = st.file_uploader("Upload Pending RO / Webpage / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="late_ro_up")

            if st.button("Upload & Sync RO to Google Drive & Database", type="primary"):
                if not up_client.strip():
                    st.warning("Please enter Client Name.")
                else:
                    ro_url = ro_drive_in.strip()
                    ro_fname = late_ro_file.name if late_ro_file else ""
                    ro_msg = "No RO file attached"
                    if late_ro_file:
                        ro_bytes = bytes(late_ro_file.getbuffer())
                        u_url, ro_msg = upload_bytes_to_google_drive(
                            ro_bytes, f"RO_{up_date}_{ro_fname}", mime_type=_guess_mime(ro_fname), override_link=ro_drive_in
                        )
                        if u_url:
                            ro_url = u_url

                    upd_payload = {
                        "ro_attached": True,
                        "ro_number": ro_num_in.strip(),
                        "ro_drive_url": ro_url,
                        "ro_file_name": ro_fname,
                        "uploaded_by_role": "Editor",
                        "remarks": f"RO File: {ro_fname} | RO Drive: {ro_url or 'Pending Drive Link'}".strip(" |"),
                    }
                    instant_backup("ro_update", {"publish_date": str(up_date), "client_name": up_client.strip(), **upd_payload})
                    if supabase:
                        try:
                            rows = (
                                supabase.table("newspaper_ads")
                                .select("id")
                                .eq("publish_date", str(up_date))
                                .eq("client_name", up_client.strip())
                                .execute()
                                .data
                                or []
                            )
                            if rows:
                                for r in rows:
                                    safe_db_update(supabase, "newspaper_ads", upd_payload, "id", r["id"])
                            else:
                                safe_db_insert(supabase, "newspaper_ads", {
                                    "publish_date": str(up_date),
                                    "client_name": up_client.strip(),
                                    "has_ad": True,
                                    "created_by": current_user,
                                    **upd_payload,
                                })
                            st.success(f"RO updated for '{up_client.strip()}'! ({ro_msg})")
                        except Exception as e:
                            st.error(f"Error updating RO: {e}")

    elif active_nav == "Add External News":
        with st.container(border=True):
            ext_date = st.date_input("Publish Date", value=datetime.now().date(), key="ext_pub_date")
            ext_page = st.selectbox("Assign to Newspaper Page", st.session_state["custom_pages"], key="ext_page_sel")
            ext_web_file = st.file_uploader("Upload Webpage / HTML / PDF / Image (.avif, .webp, .png, .jpg)", type=UPLOAD_EXTS, key="ext_web_up")
            ext_headline = st.text_input("News Headline")
            ext_body = st.text_area("News Full Content / Body", height=200)

            if ext_web_file is not None and not ext_body.strip() and ext_web_file.name.lower().endswith((".html", ".htm")):
                raw_w = ext_web_file.getvalue().decode("utf-8", errors="ignore")
                txt_w = re.sub(r"<[^>]+>", " ", raw_w)
                st.info("Webpage text extracted; paste or review below.")
                st.caption(re.sub(r"\s+", " ", txt_w)[:300])

            if st.button("🚀 Push External News to Designer Desk", type="primary"):
                if ext_headline.strip() and ext_body.strip():
                    ext_rec = {
                        "publish_date": str(ext_date),
                        "page_name": ext_page,
                        "headline": ext_headline.strip(),
                        "body": ext_body.strip(),
                        "url": "Manual / External Input",
                        "status": "approved",
                        "created_by": current_user,
                    }
                    instant_backup("external_news", ext_rec)
                    ok, err = safe_db_insert(supabase, "approved_articles", ext_rec)
                    if ok:
                        st.success("External news pushed to Designer Desk!")
                    else:
                        st.error(f"Database error: {err}")
                else:
                    st.warning("Please enter both headline and body content.")

    elif active_nav == "Returned / Hold News":
        if supabase:
            try:
                hold_articles = supabase.table("approved_articles").select("*").eq("status", "hold").execute().data or []
                if hold_articles:
                    for h_art in hold_articles:
                        with st.container(border=True):
                            st.markdown(
                                f'<div class="news-card" style="border:none; box-shadow:none; padding:0; margin-bottom:8px;"><div class="news-title">{h_art.get("headline")}</div><div style="font-size:12px; color:#64748b; margin-bottom:6px;">Scheduled: {h_art.get("publish_date")} | {h_art.get("page_name")}</div><div class="news-body">{h_art.get("body")}</div></div>',
                                unsafe_allow_html=True,
                            )
                            hc1, hc2, hc3 = st.columns([1.5, 1.5, 1])
                            with hc1:
                                new_pub_date = st.date_input("New Publish Date", value=datetime.now().date() + timedelta(days=1), key=f"re_date_{h_art['id']}")
                            with hc2:
                                new_pg = st.selectbox("Assign Page", st.session_state["custom_pages"], key=f"re_pg_{h_art['id']}")
                            with hc3:
                                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                                if st.button("📤 Re-Send to Designer", key=f"resend_btn_{h_art['id']}"):
                                    upd = {"publish_date": str(new_pub_date), "page_name": new_pg, "status": "approved"}
                                    safe_db_update(supabase, "approved_articles", upd, "id", h_art["id"])
                                    instant_backup("resend_hold_news", {"id": h_art["id"], **upd})
                                    st.success("Re-sent to Designer Desk!")
                                    st.rerun()
                else:
                    st.info("No returned/hold articles at the moment.")
            except Exception as e:
                st.error(f"Could not fetch hold articles: {e}")