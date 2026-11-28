import csv
import io
import json
import os
from datetime import datetime, timedelta
import streamlit as st
from core.pdf_studio import generate_newage_payment_invoice_pdf
from core.state_manager import (
    UPLOAD_EXTS,
    instant_backup,
    push_notification,
    read_activity_logs,
    safe_db_insert,
    safe_db_update,
    save_settings,
)

try:
    import fitz
except ImportError:
    fitz = None


def _ro_summary(row):
    r = row or {}
    url = str(r.get("ro_drive_url") or "").strip()
    fname = str(r.get("ro_file_name") or "").strip()
    num = str(r.get("ro_number") or "").strip()
    if not url and "RO Drive:" in str(r.get("remarks") or ""):
        url = str(r.get("remarks")).split("RO Drive:", 1)[1].split(" | ")[0].strip()
    has_ro = bool(r.get("ro_attached") or url or fname or num)
    txt = " | ".join([p for p in [f"RO#{num}" if num else "", fname] if p]) or ("Attached" if has_ro else "Pending")
    return has_ro, txt, url


def _parse_dt_any(val):
    s = str(val or "").strip()[:10]
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None


def _filter_rows_by_date(rows, date_col, mode, from_d=None, to_d=None):
    today = datetime.now().date()
    if mode == "All Dates":
        return list(rows)
    out = []
    for r in rows:
        d_obj = _parse_dt_any(r.get(date_col))
        if d_obj is None:
            continue
        if mode == "Today" and d_obj == today:
            out.append(r)
        elif mode == "This Week":
            ws = today - timedelta(days=today.weekday())
            we = ws + timedelta(days=6)
            if ws <= d_obj <= we:
                out.append(r)
        elif mode == "This Month" and d_obj.year == today.year and d_obj.month == today.month:
            out.append(r)
        elif mode == "This Year" and d_obj.year == today.year:
            out.append(r)
        elif mode == "Custom Range" and from_d and to_d:
            s_d, e_d = (from_d, to_d) if from_d <= to_d else (to_d, from_d)
            if s_d <= d_obj <= e_d:
                out.append(r)
    return out


def _render_invoice_preview(bill_dict, key_tag):
    doc_data = bill_dict or {}
    pdf_bytes = generate_newage_payment_invoice_pdf(doc_data)
    inv_no = str(doc_data.get("invoice_no") or "Invoice")
    with st.container(border=True):
        st.markdown(f"##### 📄 Invoice Preview — `{inv_no}`")
        if fitz is not None:
            doc = None
            try:
                doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                if len(doc) > 0:
                    pix = doc[0].get_pixmap(dpi=140)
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
            label=f"📥 Download {inv_no}.pdf",
            data=pdf_bytes,
            file_name=f"{inv_no.replace('/', '_')}.pdf",
            mime="application/pdf",
            key=f"md_prev_dl_{key_tag}",
        )


def _save_md_backup(folder_path, payload):
    dest = (folder_path or "").strip() or os.path.join(os.getcwd(), "backups", "MD_Full")
    os.makedirs(dest, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    j_path = os.path.join(dest, f"NewAge_MD_Backup_{ts}.json")
    raw_j = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    with open(j_path, "w", encoding="utf-8") as jf:
        jf.write(raw_j)
    return j_path, raw_j


def render_md_view(supabase, settings, active_nav, current_user, all_roles):
    st.subheader("👑 Managing Director — Oversight & Governance")
    st.caption("Monitor live activity & Marketing/Finance data • Delegate routine approvals • Recheck approved bills • Seek clarifications")

    ads, proj, exp, users, leads, arts, archs = [], [], [], [], [], [], []
    if supabase:
        try:
            ads = supabase.table("newspaper_ads").select("*").order("publish_date", desc=True).execute().data or []
            proj = supabase.table("project_invoices").select("*").order("invoice_date", desc=True).execute().data or []
            exp = supabase.table("finance_expenses").select("*").order("expense_date", desc=True).execute().data or []
            users = supabase.table("users").select("id, username, role, full_name, is_active").execute().data or []
            leads = supabase.table("marketing_leads").select("*").order("id", desc=True).execute().data or []
            arts = supabase.table("approved_articles").select("*").execute().data or []
            archs = supabase.table("erp_archives").select("*").order("id", desc=True).execute().data or []
        except Exception as e:
            st.error(f"Database load error: {e}")

    billed = sum(float(x.get("net_amount") or 0) for x in ads if x.get("invoice_no")) + sum(
        float(x.get("net_amount") or 0) for x in proj
    )
    collected = sum(
        float(x.get("net_amount") or 0) for x in ads if x.get("invoice_no") and x.get("is_payment_received")
    ) + sum(float(x.get("net_amount") or 0) for x in proj if x.get("payment_status") == "Paid")
    expenses = sum(float(x.get("amount") or 0) for x in exp)
    approved_cnt = sum(1 for a in ads if a.get("md_approved") and (a or {}).get("has_ad", True) is not False)
    pending_cnt = sum(1 for a in ads if not a.get("md_approved") and (a or {}).get("has_ad", True) is not False)

    if active_nav in (None, "", "Executive Analytics & Approvals"):
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Total Billed", f"₹ {billed:,.2f}")
        with m2:
            st.metric("Collected", f"₹ {collected:,.2f}")
        with m3:
            st.metric("Expenses", f"₹ {expenses:,.2f}")
        with m4:
            st.metric("Approved / Pending", f"{approved_cnt} / {pending_cnt}")

        with st.container(border=True):
            st.markdown("#### 🔐 Approval Delegation (Assign to Finance Staff)")
            fin_users = [u.get("username") for u in users if u.get("role") == "Finance" and u.get("username")]
            fin_choices = ["MD Only"] + (fin_users or ["finance_user"])
            cur_del = settings.get("finance_approver_user") or "MD Only"
            del_idx = fin_choices.index(cur_del) if cur_del in fin_choices else 0

            dc1, dc2, dc3 = st.columns([2, 1.5, 1])
            with dc1:
                assigned_fin_user = st.selectbox("Finance Approver Login", fin_choices, index=del_idx, key="md_del_fin_user")
            with dc2:
                fin_cap = st.number_input(
                    "Auto-Approve Limit (₹, 0 = Unlimited)",
                    min_value=0.0,
                    step=5000.0,
                    value=float(settings.get("finance_approval_limit") or 0.0),
                    key="md_del_fin_cap",
                )
            with dc3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("Save Rule", type="primary", key="md_save_del_rule", use_container_width=True):
                    settings["finance_approver_user"] = assigned_fin_user
                    settings["finance_approval_limit"] = fin_cap
                    save_settings(settings)
                    instant_backup("approval_delegation_updated", {"approver": assigned_fin_user, "limit": fin_cap})
                    st.success(f"Approval authority updated: {assigned_fin_user}")

        # Date Filter Bar for MD Oversight
        with st.container(border=True):
            st.markdown("#### 📅 Date Filter (Live Data, Bills & Activities)")
            df_c1, df_c2, df_c3 = st.columns([2, 1.5, 1.5])
            with df_c1:
                md_dt_mode = st.selectbox(
                    "Select Period",
                    ["All Dates", "Today", "This Week", "This Month", "This Year", "Custom Range"],
                    key="md_global_dt_mode",
                )
            d_from, d_to = None, None
            if md_dt_mode == "Custom Range":
                with df_c2:
                    d_from = st.date_input("From Date", value=datetime.now().date().replace(day=1), key="md_g_from")
                with df_c3:
                    d_to = st.date_input("To Date", value=datetime.now().date(), key="md_g_to")

        f_leads = _filter_rows_by_date(leads, "ad_date", md_dt_mode, d_from, d_to)
        f_ads = _filter_rows_by_date(ads, "publish_date", md_dt_mode, d_from, d_to)

        tab_live, tab_recheck, tab_clarify, tab_act = st.tabs([
            "📊 Marketing & Finance Live",
            "🔍 Bill Preview & Recheck",
            "❓ Ask Clarification",
            "🕒 Live Login Activities",
        ])

        with tab_live:
            st.markdown("##### Marketing Pipeline & Bookings")
            if f_leads:
                st.dataframe(
                    [
                        {
                            "ID": l.get("id"),
                            "Client": l.get("client_name"),
                            "Type": l.get("deal_type"),
                            "Pub Date": l.get("ad_date"),
                            "Value (₹)": float(l.get("estimated_value") or 0),
                            "Status": l.get("status"),
                            "RO": l.get("ro_file_name") or ("Attached" if l.get("ro_attached") else "Pending"),
                        }
                        for l in f_leads
                    ],
                    use_container_width=True,
                )
            else:
                st.info("No marketing leads/bookings in selected period.")

            st.markdown("##### Finance Bills & 5-Stage Status")
            billable = [
                a for a in f_ads
                if (a or {}).get("has_ad", True) is not False and str((a or {}).get("client_name") or "").strip().lower() != "no advertisement"
            ]
            if billable:
                st.dataframe(
                    [
                        {
                            "ID": a.get("id"),
                            "Date": a.get("publish_date"),
                            "Client": a.get("client_name"),
                            "Bill No": a.get("invoice_no") or "Unbilled",
                            "Net (₹)": float(a.get("net_amount") or 0),
                            "Approved": "✅" if a.get("md_approved") else "⏳",
                            "Paid": "✅" if a.get("is_payment_received") else "⏳",
                            "GST Paid": "✅" if a.get("is_gst_paid") else "⏳",
                            "RO": _ro_summary(a)[1],
                        }
                        for a in billable
                    ],
                    use_container_width=True,
                )
            else:
                st.info("No finance ad bills in selected period.")

        with tab_recheck:
            st.caption("Recheck both approved and unapproved bills with live A4 preview; flag any discrepancy for clarification.")
            recheck_filter = st.radio("Filter Bills", ["All Bills", "Approved Only", "Pending Approval"], horizontal=True, key="md_rc_flt")
            pool = [
                a for a in f_ads
                if (a or {}).get("has_ad", True) is not False and str((a or {}).get("client_name") or "").strip().lower() != "no advertisement"
            ]
            if recheck_filter == "Approved Only":
                pool = [a for a in pool if a.get("md_approved")]
            elif recheck_filter == "Pending Approval":
                pool = [a for a in pool if not a.get("md_approved")]

            if pool:
                b_lbls = [
                    f"{'✅ Approved' if a.get('md_approved') else '⏳ Pending'} | #{a.get('id')} | {a.get('publish_date')} | {a.get('client_name')} | Inv: {a.get('invoice_no') or 'Unbilled'} | ₹{float(a.get('net_amount') or 0):,.2f}"
                    for a in pool
                ]
                chosen_b = pool[b_lbls.index(st.selectbox("Select Bill to Preview & Recheck", b_lbls, key="md_rc_pick"))]
                has_r, r_txt, r_url = _ro_summary(chosen_b)

                st.write(
                    f"**Client:** {chosen_b.get('client_name')}  •  **RO:** `{r_txt}`  •  **Created By:** `{chosen_b.get('created_by') or '-'}`"
                )
                if str(r_url or "").startswith("http"):
                    st.link_button("📎 Open RO Document", r_url)

                _render_invoice_preview(
                    {
                        "invoice_no": chosen_b.get("invoice_no") or f"AD-{chosen_b.get('id')}",
                        "invoice_date": str(chosen_b.get("publish_date") or ""),
                        "publish_date": str(chosen_b.get("publish_date") or ""),
                        "client_name": chosen_b.get("client_name") or "",
                        "billed_to": chosen_b.get("comp_dept") or chosen_b.get("client_name") or "",
                        "ro_number": chosen_b.get("ro_number") or r_txt,
                        "page_no": str(chosen_b.get("page_no") or "1"),
                        "base_amount": float(chosen_b.get("base_amount") or 0.0),
                        "premium_amount": float(chosen_b.get("premium_amount") or 0.0),
                        "discount_amount": float(chosen_b.get("discount_amount") or 0.0),
                        "gst_rate": float(chosen_b.get("gst_rate") or 5.0),
                        "gst_amount": float(chosen_b.get("gst_amount") or 0.0),
                        "net_amount": float(chosen_b.get("net_amount") or 0.0),
                        "caption": chosen_b.get("remarks") or "",
                    },
                    f"rc_{chosen_b.get('id')}",
                )

                recheck_note = st.text_input("Recheck / Audit Note", value=str(chosen_b.get("md_recheck_note") or ""), key=f"md_rc_note_{chosen_b.get('id')}")
                rc1, rc2, rc3 = st.columns(3)
                with rc1:
                    if st.button("✅ Mark Rechecked OK", type="primary", key=f"md_rc_ok_{chosen_b.get('id')}", use_container_width=True):
                        safe_db_update(
                            supabase,
                            "newspaper_ads",
                            {"md_approved": True, "md_recheck_note": recheck_note.strip() or "Verified by MD"},
                            "id",
                            chosen_b["id"],
                        )
                        instant_backup("md_recheck_ok", {"id": chosen_b["id"], "note": recheck_note.strip()})
                        st.success("Bill verified & marked OK!")
                        st.rerun()
                with rc2:
                    if st.button("↩️ Hold for Re-verification", key=f"md_rc_hold_{chosen_b.get('id')}", use_container_width=True):
                        safe_db_update(
                            supabase,
                            "newspaper_ads",
                            {"md_approved": False, "md_recheck_note": recheck_note.strip() or "Flagged for recheck by MD"},
                            "id",
                            chosen_b["id"],
                        )
                        instant_backup("md_recheck_hold", {"id": chosen_b["id"], "note": recheck_note.strip()})
                        st.warning("Bill placed on re-verification hold.")
                        st.rerun()
                with rc3:
                    if st.button("❓ Send Clarification to Finance", key=f"md_rc_ask_{chosen_b.get('id')}", use_container_width=True):
                        push_notification(
                            supabase,
                            f"MD Clarification: {chosen_b.get('invoice_no') or chosen_b.get('client_name')}",
                            recheck_note.strip() or f"Please clarify details for #{chosen_b.get('id')} ({chosen_b.get('client_name')}).",
                            "Managing Director",
                            target_role="Finance",
                        )
                        st.info("Clarification request sent to Finance!")
            else:
                st.info("No bills match the current filter.")

        with tab_clarify:
            st.caption("Ask any department for clarification on bills, leads, ROs, layouts, or entries.")
            dept_target = st.selectbox(
                "Department to Ask",
                [r for r in all_roles if r != "Managing Director"],
                key="md_cl_dept",
            )
            ref_topic = st.text_input("Reference (Bill No / Client / Date)", key="md_cl_ref")
            q_text = st.text_area("Clarification Question / Instruction", height=95, key="md_cl_q")
            q_file = st.file_uploader("Attach Reference File (Optional)", type=UPLOAD_EXTS, key="md_cl_file")

            if st.button("📤 Request Clarification", type="primary", key="md_cl_send", use_container_width=True):
                if q_text.strip() or ref_topic.strip():
                    att_p = ""
                    if q_file is not None:
                        os.makedirs("temp_uploads/md_clarifications", exist_ok=True)
                        att_p = os.path.join(
                            "temp_uploads/md_clarifications", f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{q_file.name}"
                        )
                        with open(att_p, "wb") as fp:
                            fp.write(q_file.getbuffer())
                    full_msg = f"[{ref_topic.strip() or 'General'}] {q_text.strip()}"
                    push_notification(
                        supabase,
                        f"MD Clarification Required ({dept_target})",
                        full_msg,
                        "Managing Director",
                        target_role=dept_target,
                        attachment_path=att_p,
                    )
                    instant_backup("md_clarification", {"to_role": dept_target, "ref": ref_topic.strip(), "question": q_text.strip()})
                    st.success(f"Clarification sent to {dept_target}!")
                else:
                    st.warning("Please enter a reference or question.")

        with tab_act:
            st.caption("Monitor activities across all logins in real time.")
            logs = _filter_rows_by_date(read_activity_logs(), "timestamp", md_dt_mode, d_from, d_to)
            if logs:
                r_opts = ["All Roles"] + sorted(list({str(x.get("role") or "none") for x in logs}))
                r_sel = st.selectbox("Filter Activity by Login Role", r_opts, key="md_tab_act_role")
                f_logs = logs if r_sel == "All Roles" else [x for x in logs if str(x.get("role")) == r_sel]
                st.dataframe(f_logs, use_container_width=True)
            else:
                st.info("No activity logs in selected period.")

    elif active_nav == "All Activities & Audit Log":
        with st.container(border=True):
            st.markdown("#### All Login Activities & Audit Log")
            a_mode = st.selectbox("Period", ["All Dates", "Today", "This Week", "This Month", "This Year", "Custom Range"], key="md_aud_pmode")
            af, at = None, None
            if a_mode == "Custom Range":
                ac1, ac2 = st.columns(2)
                with ac1:
                    af = st.date_input("From", value=datetime.now().date().replace(day=1), key="md_aud_f")
                with ac2:
                    at = st.date_input("To", value=datetime.now().date(), key="md_aud_t")
            logs = _filter_rows_by_date(read_activity_logs(), "timestamp", a_mode, af, at)
            if logs:
                r_opts = ["All"] + sorted(list({str(x.get("role") or "none") for x in logs}))
                r_pick = st.selectbox("Filter by Role", r_opts, key="md_log_r")
                f_logs = logs if r_pick == "All" else [x for x in logs if str(x.get("role")) == r_pick]
                st.dataframe(f_logs, use_container_width=True)
            else:
                st.info("No activity logs recorded yet.")

    elif active_nav == "Staff Management":
        with st.container(border=True):
            st.markdown("#### Staff Accounts & Approver Setup")
            st.caption("Removing a login revokes sign-in only; historical records stay preserved.")
            with st.form("md_new_user"):
                c1, c2 = st.columns(2)
                with c1:
                    u_in = st.text_input("Username")
                    p_in = st.text_input("Password", type="password")
                with c2:
                    r_in = st.selectbox("Role", all_roles)
                    n_in = st.text_input("Full Name")
                if st.form_submit_button("Create Account", type="primary") and u_in.strip() and p_in:
                    ok, err = safe_db_insert(
                        supabase,
                        "users",
                        {
                            "username": u_in.strip(),
                            "password": p_in,
                            "role": r_in,
                            "full_name": n_in.strip(),
                            "is_active": True,
                        },
                    )
                    instant_backup("user_create", {"username": u_in.strip(), "role": r_in})
                    if ok:
                        st.success("Account created!")
                        st.rerun()
                    else:
                        st.error(err)

            if users:
                st.dataframe(users, use_container_width=True)
                del_c1, del_c2 = st.columns([4, 1])
                removable = [u for u in users if u.get("username") != "admin"]
                if removable:
                    u_lbls = [f"{u.get('username')} • {u.get('role')}" for u in removable]
                    with del_c1:
                        pick_u = removable[u_lbls.index(st.selectbox("Select Account to Remove", u_lbls, key="md_u_del_pick"))]
                    with del_c2:
                        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                        if st.button("Remove", key="md_u_del_btn", use_container_width=True):
                            instant_backup("user_remove", pick_u)
                            if supabase:
                                supabase.table("users").delete().eq("id", pick_u["id"]).execute()
                            st.rerun()

    elif active_nav == "Archive & Master Reset":
        with st.container(border=True):
            st.markdown("#### 1. Full System Backup")
            b_dir = st.text_input(
                "Target Folder Path",
                value=settings.get("md_backup_dir") or os.path.join(os.getcwd(), "backups", "MD_Full"),
                key="md_bkp_folder_path",
            )
            bc1, bc2 = st.columns(2)
            with bc1:
                if st.button("📦 Backup Full System Data", type="primary", key="md_bkp_now_btn", use_container_width=True):
                    snap = {
                        "timestamp": datetime.now().isoformat(),
                        "user": current_user,
                        "role": "Managing Director",
                        "tables": {
                            "newspaper_ads": ads,
                            "project_invoices": proj,
                            "finance_expenses": exp,
                            "marketing_leads": leads,
                            "approved_articles": arts,
                            "erp_archives": archs,
                        },
                    }
                    saved_p, raw_j = _save_md_backup(b_dir, snap)
                    settings["md_backup_dir"] = b_dir.strip() or settings.get("md_backup_dir")
                    save_settings(settings)
                    instant_backup("md_full_backup", {"folder": b_dir.strip(), "file": saved_p})
                    st.session_state["md_bkp_raw"] = raw_j
                    st.session_state["md_bkp_fname"] = os.path.basename(saved_p)
                    st.success(f"Saved backup to `{saved_p}`")
            with bc2:
                if st.session_state.get("md_bkp_raw"):
                    st.download_button(
                        label=f"📥 Download {st.session_state.get('md_bkp_fname', 'MD_Backup.json')}",
                        data=st.session_state["md_bkp_raw"],
                        file_name=st.session_state.get("md_bkp_fname") or "NewAge_MD_Backup.json",
                        mime="application/json",
                        key="md_bkp_dl_btn",
                        use_container_width=True,
                    )

        with st.container(border=True):
            st.markdown("#### 2. Archive Data")
            scope = st.selectbox("Archive Scope", ["Full System Data", "By Login / User"], key="md_ar_sc")
            u_sel = ""
            if scope == "By Login / User":
                creators = sorted(
                    list({str(r.get("created_by")) for r in (ads + proj + exp + leads + arts) if r.get("created_by")})
                )
                u_sel = st.selectbox("Select User", creators or [current_user], key="md_ar_u")

            ar_dir = st.text_input(
                "Archive Folder Path",
                value=settings.get("md_backup_dir") or os.path.join(os.getcwd(), "backups", "Archives"),
                key="md_ar_dir",
            )
            ar_lbl = st.text_input("Archive Label", value=f"Archive_{datetime.now().strftime('%Y%m%d_%H%M')}", key="md_ar_lbl")

            if st.button("🗄️ Create Archive Snapshot", type="primary", key="md_ar_btn", use_container_width=True):
                if scope == "Full System Data":
                    payload = {
                        "newspaper_ads": ads,
                        "project_invoices": proj,
                        "finance_expenses": exp,
                        "marketing_leads": leads,
                        "approved_articles": arts,
                    }
                else:
                    flt = lambda rows: [r for r in rows if str(r.get("created_by")) == u_sel]
                    payload = {
                        "user": u_sel,
                        "newspaper_ads": flt(ads),
                        "project_invoices": flt(proj),
                        "finance_expenses": flt(exp),
                        "marketing_leads": flt(leads),
                        "approved_articles": flt(arts),
                    }

                arch_obj = {
                    "archive_scope": scope,
                    "archive_label": ar_lbl.strip(),
                    "payload": payload,
                    "created_by": current_user,
                    "created_at": datetime.now().isoformat(),
                }
                dest = (ar_dir or "").strip() or os.path.join(os.getcwd(), "backups", "Archives")
                os.makedirs(dest, exist_ok=True)
                f_path = os.path.join(dest, f"{ar_lbl.strip().replace(' ', '_')}_{datetime.now().strftime('%H%M%S')}.json")
                raw_ar = json.dumps(arch_obj, ensure_ascii=False, indent=2, default=str)
                with open(f_path, "w", encoding="utf-8") as af:
                    af.write(raw_ar)

                instant_backup("archive_create", arch_obj)
                ok_a, _ = safe_db_insert(
                    supabase,
                    "erp_archives",
                    {
                        "archive_scope": scope,
                        "archive_label": ar_lbl.strip(),
                        "payload": payload,
                        "created_by": current_user,
                    },
                )
                if not ok_a:
                    safe_db_insert(
                        supabase,
                        "erp_archives",
                        {
                            "archive_scope": scope,
                            "archive_label": ar_lbl.strip(),
                            "payload": raw_ar,
                            "created_by": current_user,
                        },
                    )

                st.session_state["md_last_ar_raw"] = raw_ar
                st.session_state["md_last_ar_name"] = os.path.basename(f_path)
                st.success(f"Archive saved to `{f_path}`")
                st.rerun()

            if st.session_state.get("md_last_ar_raw"):
                st.download_button(
                    label=f"📥 Download {st.session_state.get('md_last_ar_name', 'Archive.json')}",
                    data=st.session_state["md_last_ar_raw"],
                    file_name=st.session_state.get("md_last_ar_name") or "NewAge_Archive.json",
                    mime="application/json",
                    key="md_ar_dl_new",
                )

            if archs:
                st.dataframe(
                    [
                        {
                            "id": x.get("id"),
                            "scope": x.get("archive_scope"),
                            "label": x.get("archive_label"),
                            "by": x.get("created_by"),
                            "at": x.get("created_at"),
                        }
                        for x in archs[:20]
                    ],
                    use_container_width=True,
                )
                a_opts = [f"#{x.get('id')} — {x.get('archive_label')}" for x in archs[:20]]
                pick_a = archs[a_opts.index(st.selectbox("Select Saved Archive", a_opts, key="md_ar_pick"))]
                ac1, ac2 = st.columns(2)
                with ac1:
                    st.download_button(
                        label=f"📥 Download Archive #{pick_a.get('id')}.json",
                        data=json.dumps(pick_a, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
                        file_name=f"Archive_{pick_a.get('id')}_{str(pick_a.get('archive_label') or 'snap').replace(' ', '_')}.json",
                        mime="application/json",
                        key="md_ar_dl_saved",
                        use_container_width=True,
                    )
                with ac2:
                    a_csv = io.StringIO()
                    aw = csv.writer(a_csv)
                    aw.writerow(["id", "archive_scope", "archive_label", "created_by", "created_at"])
                    aw.writerow([
                        pick_a.get("id"),
                        pick_a.get("archive_scope"),
                        pick_a.get("archive_label"),
                        pick_a.get("created_by"),
                        pick_a.get("created_at"),
                    ])
                    st.download_button(
                        label=f"📊 Download Archive #{pick_a.get('id')}.csv",
                        data=a_csv.getvalue(),
                        file_name=f"Archive_{pick_a.get('id')}_{str(pick_a.get('archive_label') or 'snap').replace(' ', '_')}.csv",
                        mime="text/csv",
                        key="md_ar_dl_csv",
                        use_container_width=True,
                    )

        with st.container(border=True):
            st.markdown("#### 3. Master Reset")
            st.warning("Saves a pre-reset snapshot first, then clears operational records while keeping user accounts.")
            code_in = st.text_input("Type RESET LIVE to confirm", key="md_rst_in")
            if st.button("Execute Master Reset", type="primary", disabled=(code_in.strip() != "RESET LIVE")):
                pre_snap = {
                    "reset_at": datetime.now().isoformat(),
                    "newspaper_ads": ads,
                    "project_invoices": proj,
                    "finance_expenses": exp,
                    "marketing_leads": leads,
                    "approved_articles": arts,
                }
                instant_backup("pre_reset_backup", pre_snap)
                safe_db_insert(
                    supabase,
                    "erp_archives",
                    {
                        "archive_scope": "PRE_MASTER_RESET",
                        "archive_label": f"PreReset_{datetime.now().strftime('%Y%m%d_%H%M')}",
                        "payload": pre_snap,
                        "created_by": current_user,
                    },
                )
                if supabase:
                    for t in [
                        "approved_articles",
                        "newspaper_ads",
                        "marketing_leads",
                        "project_invoices",
                        "finance_expenses",
                        "edition_archive",
                        "erp_notifications",
                    ]:
                        try:
                            supabase.table(t).delete().neq("id", 0).execute()
                        except Exception:
                            pass
                st.session_state["confirmed_pages"] = {}
                st.session_state["local_extra_articles"] = {}
                st.success("Master Reset complete!")
                st.rerun()