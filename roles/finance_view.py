import csv
import io
import json
import os
from datetime import datetime
import pandas as pd
import streamlit as st
from core.state_manager import (
    UPLOAD_EXTS,
    extract_drive_folder_id,
    instant_backup,
    safe_db_insert,
    safe_db_update,
    save_settings,
    upload_bytes_to_google_drive,
)
from core.pdf_studio import generate_newage_payment_invoice_pdf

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


def _ro_summary(row):
    r = row or {}
    url = str(r.get("ro_drive_url") or "").strip()
    fname = str(r.get("ro_file_name") or "").strip()
    num = str(r.get("ro_number") or "").strip()
    if not url and "RO Drive:" in str(r.get("remarks") or ""):
        url = str(r.get("remarks")).split("RO Drive:", 1)[1].split(" | ")[0].strip()
    has_ro = bool(r.get("ro_attached") or url or fname or num)
    label = " | ".join([p for p in [f"RO#{num}" if num else "", fname] if p])
    return has_ro, label or ("Attached" if has_ro else "Pending"), url


def _stage_badge(row):
    r = row or {}
    if r.get("is_gst_paid"):
        return "5/5 GST Paid"
    if r.get("is_payment_received"):
        return "4/5 Payment Recd"
    if r.get("is_sanctioned"):
        return "3/5 Sanctioned"
    if r.get("is_dispatched"):
        return "2/5 Dispatched"
    if r.get("is_printed"):
        return "1/5 Printed"
    return "0/5 Draft"


def _render_a4_pdf_box(bill_dict, key_tag, close_key=None):
    doc_data = bill_dict or {}
    pdf_bytes = generate_newage_payment_invoice_pdf(doc_data)
    inv_label = str(doc_data.get("invoice_no") or "Invoice")
    with st.container(border=True):
        tc1, tc2 = st.columns([5, 1])
        with tc1:
            st.markdown(f"##### 📄 A4 Invoice Preview — `{inv_label}`")
        with tc2:
            if close_key and st.button("✕", key=f"close_btn_{key_tag}", help="Close Preview"):
                st.session_state[close_key] = False
                st.rerun()

        if fitz is not None:
            doc = None
            try:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                if len(doc) > 0:
                    pix = doc[0].get_pixmap(dpi=150)
                    st.image(pix.tobytes("png"), use_container_width=True)
            except Exception:
                pass
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass
        st.download_button(
            label=f"📥 Download {inv_label}.pdf",
            data=pdf_bytes,
            file_name=f"{inv_label.replace('/', '_')}.pdf",
            mime="application/pdf",
            type="primary",
            key=f"fin_pdf_dl_{key_tag}",
        )


def _save_finance_backup(folder_path, payload_obj):
    dest = (folder_path or "").strip() or os.path.join(os.getcwd(), "backups", "Finance")
    os.makedirs(dest, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fpath = os.path.join(dest, f"NewAge_Finance_Backup_{ts}.json")
    raw_txt = json.dumps(payload_obj, ensure_ascii=False, indent=2, default=str)
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(raw_txt)
    return fpath, raw_txt


def render_finance_view(supabase, settings, active_nav, current_user):
    st.subheader("💼 Finance Desk")
    st.caption("Connected Daily Flow: Step 1 Create/Edit Invoice (Calendar Ad Picker) ➔ Step 2 5-Stage Lifecycle, Approval & Courier")

    ads, proj, exp, leads = [], [], [], []
    if supabase:
        try:
            ads = supabase.table("newspaper_ads").select("*").order("publish_date", desc=True).execute().data or []
            proj = supabase.table("project_invoices").select("*").order("invoice_date", desc=True).execute().data or []
            exp = supabase.table("finance_expenses").select("*").order("expense_date", desc=True).execute().data or []
            leads = supabase.table("marketing_leads").select("*").order("id", desc=True).execute().data or []
        except Exception as e:
            st.error(f"Database load error: {e}")

    billable_ads = [
        a for a in ads
        if (a or {}).get("has_ad", True) is not False and str((a or {}).get("client_name") or "").strip().lower() != "no advertisement"
    ]

    billed_amt = sum(float(x.get("net_amount") or 0) for x in billable_ads if x.get("invoice_no"))
    recd_amt = sum(float(x.get("net_amount") or 0) for x in billable_ads if x.get("invoice_no") and x.get("is_payment_received"))
    pending_amt = max(0.0, billed_amt - recd_amt)
    unbilled_cnt = sum(1 for x in billable_ads if not x.get("invoice_no"))

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Billed (Ads)", f"₹ {billed_amt:,.2f}")
    with m2:
        st.metric("Collected", f"₹ {recd_amt:,.2f}")
    with m3:
        st.metric("Pending", f"₹ {pending_amt:,.2f}")
    with m4:
        st.metric("Unbilled Ads", unbilled_cnt)

    with st.expander("💾 System Backup (Expand / Minimize)", expanded=False):
        b_dir = st.text_input(
            "Backup Folder Path",
            value=settings.get("fin_backup_dir") or os.path.join(os.getcwd(), "backups", "Finance"),
            key="fin_bkp_dir_input",
        )
        bc1, bc2 = st.columns(2)
        with bc1:
            if st.button("📦 Save Backup to Folder", type="primary", key="fin_bkp_save_btn", use_container_width=True):
                snap = {
                    "timestamp": datetime.now().isoformat(),
                    "user": current_user,
                    "role": "Finance",
                    "tables": {
                        "newspaper_ads": ads,
                        "project_invoices": proj,
                        "finance_expenses": exp,
                        "marketing_leads": leads,
                    },
                }
                saved_p, raw_j = _save_finance_backup(b_dir, snap)
                settings["fin_backup_dir"] = b_dir.strip() or settings.get("fin_backup_dir")
                save_settings(settings)
                instant_backup("finance_backup", {"folder": b_dir.strip(), "file": saved_p})
                st.session_state["fin_bkp_raw"] = raw_j
                st.session_state["fin_bkp_fname"] = os.path.basename(saved_p)
                st.success(f"Saved to `{saved_p}`")
        with bc2:
            if st.session_state.get("fin_bkp_raw"):
                st.download_button(
                    label=f"📥 Download {st.session_state.get('fin_bkp_fname', 'Finance_Backup.json')}",
                    data=st.session_state["fin_bkp_raw"],
                    file_name=st.session_state.get("fin_bkp_fname") or "NewAge_Finance_Backup.json",
                    mime="application/json",
                    key="fin_bkp_dl_btn",
                    use_container_width=True,
                )

    if active_nav in (None, "", "Ad Invoicing & 5-Stage"):
        with st.expander("1️⃣ Step 1 — Select Advertisement (Calendar) & Create/Edit Invoice (Expand / Minimize)", expanded=True):
            cal_c1, cal_c2 = st.columns([1.2, 2.8])
            with cal_c1:
                use_cal_flt = st.checkbox("Filter Ads by Calendar Date", value=False, key="fin_use_cal_flt")
                picked_ad_date = st.date_input("Ad Publish Date", value=datetime.now().date(), key="fin_ad_cal_picker")

            base_pool = [a for a in billable_ads if not a.get("invoice_no")] + [a for a in billable_ads if a.get("invoice_no")]
            if use_cal_flt:
                dt_str = str(picked_ad_date)
                filtered_pool = [a for a in base_pool if str(a.get("publish_date") or "")[:10] == dt_str]
                pool = filtered_pool if filtered_pool else base_pool
                if not filtered_pool and base_pool:
                    st.caption(f"No ads on {dt_str}; showing all available ads.")
            else:
                pool = base_pool

            if pool:
                ad_labels = []
                for a in pool:
                    tag_b = "UNBILLED" if not a.get("invoice_no") else f"INV: {a.get('invoice_no')}"
                    _, r_lbl, _ = _ro_summary(a)
                    ad_labels.append(f"[{tag_b}] #{a.get('id')} | {a.get('publish_date')} | {a.get('client_name')} | RO: {r_lbl}")

                with cal_c2:
                    sel_ad = pool[ad_labels.index(st.selectbox("Select Advertisement", ad_labels, key="fin_sel_ad"))]

                st.session_state["fin_active_ad_id"] = sel_ad.get("id")
                _, _, r_url = _ro_summary(sel_ad)

                info_bits = [
                    f"**Stage:** {_stage_badge(sel_ad)}",
                    f"**Approval:** {'✅ Approved' if sel_ad.get('md_approved') else '⏳ Pending'}",
                ]
                if sel_ad.get("finance_note"):
                    info_bits.append(f"**Note:** {sel_ad.get('finance_note')}")
                st.info("  •  ".join(info_bits))
                if str(r_url or "").startswith("http"):
                    st.link_button("📎 Open RO", r_url)

                c1, c2, c3 = st.columns(3)
                with c1:
                    inv_no = st.text_input("Bill No *", value=sel_ad.get("invoice_no") or f"{sel_ad.get('id')}/2026-27", key="fin_in_no")
                    inv_dt = st.text_input("Bill Date", value=str(datetime.now().date()), key="fin_in_dt")
                    pub_dt = st.text_input("Publish Date", value=str(sel_ad.get("publish_date") or datetime.now().date()), key="fin_in_pdt")
                    ro_no = st.text_input("R.O. No", value=sel_ad.get("ro_number") or "", key="fin_in_ro")
                    to_auth = st.text_input("To (Authority / Dept)", value=sel_ad.get("comp_dept") or sel_ad.get("client_name") or "", key="fin_in_to")
                    gstin = st.text_input("Client GSTIN", value=sel_ad.get("client_gstin") or "", key="fin_in_gst")
                    addr = st.text_input("Address", value=sel_ad.get("client_address") or "", key="fin_in_addr")
                with c2:
                    edition = st.text_input("Edition", value=sel_ad.get("edition") or "All Kerala", key="fin_in_ed")
                    pg_no = st.text_input("Page", value=str(sel_ad.get("page_no") or "1"), key="fin_in_pg")
                    cols_v = st.text_input("Cols", value=str(sel_ad.get("cols") or "8"), key="fin_in_col")
                    cms_v = st.text_input("Cms", value=str(sel_ad.get("cms") or "50"), key="fin_in_cm")
                    space_v = st.text_input("Space", value=str(sel_ad.get("space") or "400"), key="fin_in_sp")
                    rate_v = st.text_input("Rate", value=str(sel_ad.get("rate") or ""), key="fin_in_rt")
                    caption_v = st.text_input("Caption / Remarks", value=sel_ad.get("remarks") or sel_ad.get("ad_style") or "", key="fin_in_cap")
                with c3:
                    base_a = st.number_input("Base Amount (₹)", min_value=0.0, step=100.0, value=float(sel_ad.get("base_amount") or 0.0), key="fin_in_base")
                    prem_a = st.number_input("Premium (₹)", min_value=0.0, step=100.0, value=float(sel_ad.get("premium_amount") or 0.0), key="fin_in_prem")
                    disc_a = st.number_input("Discount (₹)", min_value=0.0, step=100.0, value=float(sel_ad.get("discount_amount") or 0.0), key="fin_in_disc")
                    gst_r = st.selectbox("GST %", [5.0, 18.0, 0.0], index=0, key="fin_in_gstr")
                    taxable = max(0.0, base_a + prem_a - disc_a)
                    gst_a = round(taxable * gst_r / 100.0, 2)
                    net_a = round(taxable + gst_a, 2)
                    st.metric("Net Amount", f"₹ {net_a:,.2f}")

                current_bill_obj = {
                    "record_id": sel_ad.get("id"),
                    "invoice_no": inv_no.strip(),
                    "invoice_date": inv_dt.strip(),
                    "publish_date": pub_dt.strip(),
                    "client_name": sel_ad.get("client_name") or "",
                    "advertiser": sel_ad.get("client_name") or "",
                    "billed_to": to_auth.strip(),
                    "client_gstin": gstin.strip(),
                    "client_address": addr.strip(),
                    "ro_number": ro_no.strip(),
                    "edition": edition.strip(),
                    "page_no": pg_no.strip(),
                    "cols": cols_v.strip(),
                    "cms": cms_v.strip(),
                    "space": space_v.strip(),
                    "rate": rate_v.strip(),
                    "caption": caption_v.strip(),
                    "base_amount": base_a,
                    "premium_amount": prem_a,
                    "discount_amount": disc_a,
                    "gst_rate": gst_r,
                    "gst_amount": gst_a,
                    "net_amount": net_a,
                }

                prev_flag_key = f"fin_show_prev_ad_{sel_ad.get('id')}"
                if st.session_state.get(prev_flag_key, True):
                    _render_a4_pdf_box(current_bill_obj, f"ad_{sel_ad.get('id')}", close_key=prev_flag_key)
                elif st.button("👁️ Re-open Invoice Preview", key=f"fin_reopen_ad_{sel_ad.get('id')}"):
                    st.session_state[prev_flag_key] = True
                    st.rerun()

                if st.button("💾 Save Invoice & Move to Stage 1 (Printed)", type="primary", key="fin_save_inv_btn", use_container_width=True):
                    upd = {
                        "invoice_no": inv_no.strip(),
                        "publish_date": pub_dt.strip() or str(datetime.now().date()),
                        "ro_number": ro_no.strip(),
                        "comp_dept": to_auth.strip(),
                        "page_no": pg_no.strip(),
                        "base_amount": base_a,
                        "premium_amount": prem_a,
                        "discount_amount": disc_a,
                        "gst_rate": gst_r,
                        "gst_amount": gst_a,
                        "net_amount": net_a,
                        "remarks": caption_v.strip(),
                        "is_printed": True,
                    }
                    if sel_ad.get("id"):
                        safe_db_update(supabase, "newspaper_ads", upd, "id", sel_ad["id"])
                    instant_backup("invoice_confirmed", upd)
                    pdf_out = generate_newage_payment_invoice_pdf(current_bill_obj)
                    upload_bytes_to_google_drive(pdf_out, f"Invoice_{inv_no.strip().replace('/', '_')}.pdf", mime_type="application/pdf")
                    st.success("Invoice saved & linked to 5-Stage Lifecycle!")
                    st.rerun()
            else:
                st.info("No billable advertisements available.")

        with st.expander("2️⃣ Step 2 — Linked Invoice Lifecycle, Approval & Courier (Expand / Minimize)", expanded=True):
            if billable_ads:
                active_id = st.session_state.get("fin_active_ad_id")
                t_lbls = [
                    f"#{x.get('id')} | {x.get('publish_date')} | {x.get('client_name')} | Inv: {x.get('invoice_no') or 'Unbilled'} ({_stage_badge(x)})"
                    for x in billable_ads
                ]
                default_idx = 0
                if active_id is not None:
                    for idx_b, b_item in enumerate(billable_ads):
                        if b_item.get("id") == active_id:
                            default_idx = idx_b
                            break

                scope_m = st.radio("Update Mode", ["Linked / Single Bill", "Group (All)", "Group (Selected)"], horizontal=True, key="fin_5s_scope")

                if scope_m == "Linked / Single Bill":
                    chosen_b = billable_ads[t_lbls.index(st.selectbox("Linked Bill", t_lbls, index=default_idx, key="fin_5s_one"))]
                    st.markdown(
                        f"**Bill:** `{chosen_b.get('invoice_no') or 'Unbilled'}`  •  **Client:** `{chosen_b.get('client_name')}`  •  "
                        f"**Net:** `₹{float(chosen_b.get('net_amount') or 0):,.2f}`  •  **Status:** `{_stage_badge(chosen_b)}`"
                    )

                    approver_user = str(settings.get("finance_approver_user") or "MD Only").strip()
                    approval_limit = float(settings.get("finance_approval_limit") or 0.0)
                    can_approve_here = (
                        not chosen_b.get("md_approved")
                        and ((approver_user == current_user) or (current_user == "admin"))
                        and (approval_limit <= 0.0 or float(chosen_b.get("net_amount") or 0.0) <= approval_limit)
                    )

                    st.markdown("**A. 5-Stage Lifecycle Checkpoints**")
                    c1, c2, c3, c4, c5 = st.columns(5)
                    with c1:
                        p_ok = st.checkbox("1. Printed", value=bool(chosen_b.get("is_printed", True)), key=f"fin_5s_p_{chosen_b.get('id')}")
                    with c2:
                        d_ok = st.checkbox("2. Dispatched", value=bool(chosen_b.get("is_dispatched", False)), key=f"fin_5s_d_{chosen_b.get('id')}")
                    with c3:
                        s_ok = st.checkbox("3. Sanctioned", value=bool(chosen_b.get("is_sanctioned", False)), key=f"fin_5s_s_{chosen_b.get('id')}")
                    with c4:
                        r_ok = st.checkbox("4. Payment Recd", value=bool(chosen_b.get("is_payment_received", False)), key=f"fin_5s_r_{chosen_b.get('id')}")
                    with c5:
                        g_ok = st.checkbox("5. GST Paid", value=bool(chosen_b.get("is_gst_paid", False)), key=f"fin_5s_g_{chosen_b.get('id')}")

                    st.markdown("**B. Courier & Proof Details**")
                    cc1, cc2 = st.columns(2)
                    with cc1:
                        courier_txt = st.text_input("Courier Tracking / Dispatch Ref", value=str(chosen_b.get("courier_tracking") or ""), key=f"fin_5s_cour_{chosen_b.get('id')}")
                    with cc2:
                        slip_up = st.file_uploader("Dispatch / Payment Proof", type=UPLOAD_EXTS, key="fin_5s_slip")

                    upd_5s = {
                        "is_printed": p_ok,
                        "is_dispatched": d_ok,
                        "is_sanctioned": s_ok,
                        "is_payment_received": r_ok,
                        "is_gst_paid": g_ok,
                        "courier_tracking": courier_txt.strip(),
                    }

                    btn_cols = st.columns(2 if can_approve_here else 1)
                    with btn_cols[0]:
                        if st.button("✅ Save Stage & Courier", type="primary", key="fin_5s_btn_one", use_container_width=True):
                            if slip_up is not None:
                                upload_bytes_to_google_drive(bytes(slip_up.getbuffer()), f"Courier_{chosen_b['id']}_{slip_up.name}", mime_type=_guess_mime(slip_up.name))
                            safe_db_update(supabase, "newspaper_ads", upd_5s, "id", chosen_b["id"])
                            instant_backup("5stage_one", {"id": chosen_b["id"], **upd_5s})
                            st.success("Bill stage & courier updated!")
                            st.rerun()
                    if can_approve_here and len(btn_cols) > 1:
                        with btn_cols[1]:
                            if st.button("🔐 Approve Bill (Delegated)", key="fin_del_ap_btn", use_container_width=True):
                                safe_db_update(
                                    supabase,
                                    "newspaper_ads",
                                    {**upd_5s, "md_approved": True, "md_recheck_note": f"Approved by Finance ({current_user})"},
                                    "id",
                                    chosen_b["id"],
                                )
                                instant_backup("finance_delegated_approval", {"id": chosen_b["id"], "approved_by": current_user})
                                st.success("Bill approved & saved!")
                                st.rerun()
                else:
                    c1, c2, c3, c4, c5 = st.columns(5)
                    with c1:
                        p_ok = st.checkbox("1. Printed", value=True, key="fin_grp_5s_p")
                    with c2:
                        d_ok = st.checkbox("2. Dispatched", value=False, key="fin_grp_5s_d")
                    with c3:
                        s_ok = st.checkbox("3. Sanctioned", value=False, key="fin_grp_5s_s")
                    with c4:
                        r_ok = st.checkbox("4. Payment Recd", value=False, key="fin_grp_5s_r")
                    with c5:
                        g_ok = st.checkbox("5. GST Paid", value=False, key="fin_grp_5s_g")

                    courier_txt = st.text_input("Group Courier Tracking / Note", key="fin_grp_5s_cour")
                    upd_5s = {
                        "is_printed": p_ok,
                        "is_dispatched": d_ok,
                        "is_sanctioned": s_ok,
                        "is_payment_received": r_ok,
                        "is_gst_paid": g_ok,
                        "courier_tracking": courier_txt.strip(),
                    }
                    g_names = sorted(list(set(settings.get("client_groups") or ["Private", "PRD"]) | {str(x.get("client_type") or "Private") for x in billable_ads}))
                    sel_g = st.selectbox("Select Group", g_names, key="fin_5s_grp")
                    g_items = [x for x in billable_ads if str(x.get("client_type") or "Private") == sel_g]

                    if scope_m == "Group (All)":
                        if st.button(f"✅ Update All ({len(g_items)}) in {sel_g}", type="primary", key="fin_5s_btn_all", use_container_width=True):
                            for gi in g_items:
                                safe_db_update(supabase, "newspaper_ads", upd_5s, "id", gi["id"])
                            instant_backup("5stage_grp_all", {"group": sel_g, **upd_5s})
                            st.success(f"Updated all {len(g_items)} bill(s) in {sel_g}!")
                            st.rerun()
                    else:
                        sel_ids = [
                            gi["id"] for gi in g_items
                            if st.checkbox(f"#{gi.get('id')} {gi.get('client_name')} ({gi.get('invoice_no') or 'Unbilled'})", value=True, key=f"f5s_chk_{gi.get('id')}")
                        ]
                        if st.button(f"✅ Update Selected ({len(sel_ids)}) in {sel_g}", type="primary", key="fin_5s_btn_sel", use_container_width=True):
                            for sid in sel_ids:
                                safe_db_update(supabase, "newspaper_ads", upd_5s, "id", sid)
                            instant_backup("5stage_grp_sel", {"group": sel_g, "ids": sel_ids, **upd_5s})
                            st.success(f"Updated {len(sel_ids)} selected bill(s)!")
                            st.rerun()

                with st.expander("📋 All Bills Register (Expand / Minimize)", expanded=False):
                    st.dataframe(
                        [
                            {
                                "ID": x.get("id"),
                                "Date": x.get("publish_date"),
                                "Client": x.get("client_name"),
                                "Group": x.get("client_type") or "Private",
                                "Bill No": x.get("invoice_no") or "Unbilled",
                                "Net (₹)": float(x.get("net_amount") or 0),
                                "Stage": _stage_badge(x),
                                "Approved": "✅" if x.get("md_approved") else "⏳",
                                "Courier": x.get("courier_tracking") or "-",
                            }
                            for x in billable_ads
                        ],
                        use_container_width=True,
                    )

    elif active_nav == "Standalone Project Bills":
        with st.expander("📝 Create Project / Event Invoice (Expand / Minimize)", expanded=True):
            with st.form("fin_proj_form"):
                c1, c2 = st.columns(2)
                with c1:
                    p_no = st.text_input("Project Bill No", value=f"PRJ/{datetime.now().strftime('%Y%m%d')}/01")
                    p_dt = st.date_input("Date", value=datetime.now().date())
                    p_cli = st.text_input("Client / Sponsor *")
                with c2:
                    p_base = st.number_input("Base Amount (₹)", min_value=0.0, step=500.0, value=50000.0)
                    p_gst = st.selectbox("GST %", [18.0, 5.0, 0.0], index=0)
                    p_st = st.selectbox("Status", ["Pending", "Partial", "Paid"])
                p_addr = st.text_input("Address & GSTIN")
                p_desc = st.text_area("Description", height=80)
                go_p = st.form_submit_button("Save Project Bill", type="primary")

            g_amt = round(p_base * p_gst / 100.0, 2)
            n_amt = round(p_base + g_amt, 2)
            doc_p = {
                "invoice_no": p_no.strip(),
                "invoice_date": str(p_dt),
                "publish_date": str(p_dt),
                "client_name": p_cli.strip() or "Project Client",
                "client_address": p_addr.strip(),
                "description": p_desc.strip() or "Project Billing",
                "base_amount": p_base,
                "gst_rate": p_gst,
                "gst_amount": g_amt,
                "net_amount": n_amt,
            }
            if go_p:
                rec = {
                    "invoice_no": p_no.strip(),
                    "invoice_date": str(p_dt),
                    "client_name": p_cli.strip() or "Project Client",
                    "client_address_gstin": p_addr.strip(),
                    "description": p_desc.strip() or "Project Billing",
                    "base_amount": p_base,
                    "gst_rate": p_gst,
                    "gst_amount": g_amt,
                    "net_amount": n_amt,
                    "payment_status": p_st,
                    "created_by": current_user,
                }
                instant_backup("project_bill", rec)
                safe_db_insert(supabase, "project_invoices", rec)
                upload_bytes_to_google_drive(generate_newage_payment_invoice_pdf(doc_p), f"{p_no.replace('/', '_')}.pdf", mime_type="application/pdf")
                st.session_state["fin_proj_doc"] = doc_p
                st.session_state["fin_show_proj_doc"] = True
                st.success("Project bill saved & synced!")
                st.rerun()

        if st.session_state.get("fin_proj_doc") and st.session_state.get("fin_show_proj_doc", True):
            _render_a4_pdf_box(st.session_state["fin_proj_doc"], "proj_active", close_key="fin_show_proj_doc")

        if proj:
            with st.expander("📂 Recorded Project Bills (Expand / Minimize)", expanded=True):
                p_lbls = [f"{p.get('invoice_no')} • {p.get('invoice_date')} • {p.get('client_name')} • ₹{float(p.get('net_amount') or 0):,.2f}" for p in proj]
                pick_p = proj[p_lbls.index(st.selectbox("Select Project Bill", p_lbls, key="fin_proj_pick"))]
                p_prev_key = f"fin_show_proj_row_{pick_p.get('id')}"
                if st.session_state.get(p_prev_key, True):
                    _render_a4_pdf_box(
                        {
                            "invoice_no": pick_p.get("invoice_no") or "",
                            "invoice_date": str(pick_p.get("invoice_date") or ""),
                            "publish_date": str(pick_p.get("invoice_date") or ""),
                            "client_name": pick_p.get("client_name") or "",
                            "client_address": pick_p.get("client_address_gstin") or "",
                            "description": pick_p.get("description") or "",
                            "base_amount": float(pick_p.get("base_amount") or 0.0),
                            "gst_rate": float(pick_p.get("gst_rate") or 18.0),
                            "gst_amount": float(pick_p.get("gst_amount") or 0.0),
                            "net_amount": float(pick_p.get("net_amount") or 0.0),
                        },
                        f"proj_row_{pick_p.get('id')}",
                        close_key=p_prev_key,
                    )
                elif st.button("👁️ Show Selected Bill Preview", key=f"fin_reopen_proj_{pick_p.get('id')}"):
                    st.session_state[p_prev_key] = True
                    st.rerun()

    elif active_nav == "Expenses & GSTR Export":
        with st.expander("➕ Record Expense (Expand / Minimize)", expanded=True):
            exp_cat = st.selectbox("Category", settings.get("expense_categories") or ["Printing", "Courier & Dispatch", "Office & Admin", "Other"], key="fin_ec_sel")
            other_txt = st.text_input("Specify Other Category", key="fin_ec_other") if str(exp_cat).lower() == "other" else ""
            with st.form("fin_exp_form"):
                c1, c2, c3 = st.columns(3)
                with c1:
                    e_dt = st.date_input("Date", value=datetime.now().date())
                    e_md = st.selectbox("Mode", ["Bank Transfer", "UPI", "Cash", "Cheque"])
                with c2:
                    e_am = st.number_input("Amount (₹)", min_value=0.0, step=50.0, value=500.0)
                with c3:
                    e_ds = st.text_input("Details *")
                e_fl = st.file_uploader("Bill / Proof", type=UPLOAD_EXTS, key="fin_ef_up")
                if st.form_submit_button("Save Expense", type="primary"):
                    final_c = f"Other ({other_txt.strip()})" if (str(exp_cat).lower() == "other" and other_txt.strip()) else exp_cat
                    if e_ds.strip() or other_txt.strip():
                        rec = {
                            "expense_date": str(e_dt),
                            "category": final_c,
                            "description": e_ds.strip() or final_c,
                            "amount": e_am,
                            "payment_mode": e_md,
                            "created_by": current_user,
                        }
                        instant_backup("expense", rec)
                        safe_db_insert(supabase, "finance_expenses", rec)
                        if e_fl is not None:
                            upload_bytes_to_google_drive(bytes(e_fl.getbuffer()), f"Exp_{e_dt}_{e_fl.name}", mime_type=_guess_mime(e_fl.name))
                        st.success("Expense saved!")
                        st.rerun()

        with st.expander("📊 Expenses & GSTR Report (Expand / Minimize)", expanded=True):
            f1, f2 = st.columns(2)
            with f1:
                c_opts = ["All Categories"] + sorted(list({str(x.get("category") or "Other") for x in exp}))
                c_pick = st.selectbox("Category", c_opts, key="fin_gf_c")
            with f2:
                p_mode = st.selectbox("Period", ["All Dates", "Date", "Month", "Year", "Custom Range"], key="fin_gf_p")

            f_exp = [x for x in exp if c_pick == "All Categories" or str(x.get("category") or "Other") == c_pick]
            tag = "All"
            if p_mode == "Date":
                d_s = str(st.date_input("Date", value=datetime.now().date(), key="fin_gf_d"))
                tag = d_s
                f_exp = [x for x in f_exp if str(x.get("expense_date") or "").startswith(d_s)]
            elif p_mode == "Month":
                m_s = st.text_input("Month (YYYY-MM)", value=datetime.now().strftime("%Y-%m"), key="fin_gf_m").strip()
                tag = m_s
                f_exp = [x for x in f_exp if str(x.get("expense_date") or "").startswith(m_s)]
            elif p_mode == "Year":
                y_s = st.text_input("Year (YYYY)", value=datetime.now().strftime("%Y"), key="fin_gf_y").strip()
                tag = y_s
                f_exp = [x for x in f_exp if str(x.get("expense_date") or "").startswith(y_s)]
            elif p_mode == "Custom Range":
                r1, r2 = st.columns(2)
                with r1:
                    df = str(st.date_input("From", value=datetime.now().date().replace(day=1), key="fin_gf_df"))
                with r2:
                    dt = str(st.date_input("To", value=datetime.now().date(), key="fin_gf_dt"))
                tag = f"{df}_to_{dt}"
                f_exp = [x for x in f_exp if df <= str(x.get("expense_date") or "")[:10] <= dt]

            if f_exp:
                edf = pd.DataFrame(f_exp)
                if "category" in edf.columns and "amount" in edf.columns:
                    st.bar_chart(edf.groupby("category")["amount"].sum(), height=140)
                st.dataframe(
                    [
                        {
                            "ID": x.get("id"),
                            "Date": x.get("expense_date"),
                            "Category": x.get("category"),
                            "Details": x.get("description"),
                            "Amount (₹)": float(x.get("amount") or 0),
                            "Mode": x.get("payment_mode"),
                        }
                        for x in f_exp
                    ],
                    use_container_width=True,
                )
                d_c1, d_c2 = st.columns([4, 1])
                e_lbls = [f"#{x.get('id')} • {x.get('expense_date')} • {x.get('description')} • ₹{float(x.get('amount') or 0):,.2f}" for x in f_exp]
                with d_c1:
                    pick_e = f_exp[e_lbls.index(st.selectbox("Select Expense to Remove", e_lbls, key="fin_exp_del_pick"))]
                with d_c2:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button("🗑️ Delete", key="fin_exp_del_btn", use_container_width=True):
                        if supabase and pick_e.get("id") is not None:
                            instant_backup("expense_delete", pick_e)
                            supabase.table("finance_expenses").delete().eq("id", pick_e["id"]).execute()
                            st.rerun()

            gstr = []
            for a in billable_ads:
                gstr.append({
                    "Type": "Ad Bill",
                    "Date": a.get("publish_date"),
                    "Party": a.get("client_name"),
                    "Category": a.get("client_type") or "Private",
                    "Invoice": a.get("invoice_no") or "",
                    "Base": float(a.get("base_amount") or 0),
                    "GST %": float(a.get("gst_rate") or 5),
                    "GST": float(a.get("gst_amount") or 0),
                    "Net": float(a.get("net_amount") or 0),
                })
            for e in f_exp:
                gstr.append({
                    "Type": "Expense",
                    "Date": e.get("expense_date"),
                    "Party": e.get("description") or e.get("category"),
                    "Category": e.get("category") or "Other",
                    "Invoice": "-",
                    "Base": float(e.get("amount") or 0),
                    "GST %": 0.0,
                    "GST": 0.0,
                    "Net": float(e.get("amount") or 0),
                })

            if gstr:
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(list(gstr[0].keys()))
                for row in gstr:
                    w.writerow(list(row.values()))
                st.download_button(
                    label="📥 Download GSTR & Expenses (.CSV)",
                    data=buf.getvalue(),
                    file_name=f"NewAge_GSTR_{tag}_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    type="primary",
                )