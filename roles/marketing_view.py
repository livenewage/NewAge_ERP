from datetime import datetime, timedelta
import json
import os
import streamlit as st
from core.state_manager import (
    UPLOAD_EXTS,
    extract_drive_folder_id,
    instant_backup,
    push_notification,
    safe_db_insert,
    safe_db_update,
    save_settings,
    upload_bytes_to_google_drive,
)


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


def _is_booked(row):
    r = row or {}
    return bool(r.get("confirmed_for_desk")) or str(r.get("status") or "").lower() in ("won", "booked", "confirmed")


def _parse_date_safe(val):
    s = str(val or "").strip()[:10]
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None


def _filter_by_period(rows, period_mode, from_d=None, to_d=None):
    today = datetime.now().date()
    if period_mode == "All":
        return list(rows)
    if period_mode == "Today":
        return [r for r in rows if _parse_date_safe(r.get("ad_date")) == today]
    if period_mode == "This Week":
        start_w = today - timedelta(days=today.weekday())
        end_w = start_w + timedelta(days=6)
        return [
            r for r in rows
            if (_parse_date_safe(r.get("ad_date")) is not None) and (start_w <= _parse_date_safe(r.get("ad_date")) <= end_w)
        ]
    if period_mode == "This Month":
        return [
            r for r in rows
            if (_parse_date_safe(r.get("ad_date")) is not None)
            and (_parse_date_safe(r.get("ad_date")).year == today.year)
            and (_parse_date_safe(r.get("ad_date")).month == today.month)
        ]
    if period_mode == "Quarter":
        q_idx = (today.month - 1) // 3
        q_start_m = q_idx * 3 + 1
        q_start = today.replace(month=q_start_m, day=1)
        if q_start_m + 3 > 12:
            q_end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            q_end = today.replace(month=q_start_m + 3, day=1) - timedelta(days=1)
        return [
            r for r in rows
            if (_parse_date_safe(r.get("ad_date")) is not None) and (q_start <= _parse_date_safe(r.get("ad_date")) <= q_end)
        ]
    if period_mode == "Yearly":
        return [
            r for r in rows
            if (_parse_date_safe(r.get("ad_date")) is not None) and (_parse_date_safe(r.get("ad_date")).year == today.year)
        ]
    if period_mode == "Custom Range" and from_d and to_d:
        start_c, end_c = (from_d, to_d) if from_d <= to_d else (to_d, from_d)
        return [
            r for r in rows
            if (_parse_date_safe(r.get("ad_date")) is not None) and (start_c <= _parse_date_safe(r.get("ad_date")) <= end_c)
        ]
    return list(rows)


def _pick_folder_dialog(initial_dir=""):
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askdirectory(initialdir=initial_dir if os.path.isdir(initial_dir) else os.getcwd(), title="Select Backup Folder")
        root.destroy()
        return chosen or initial_dir
    except Exception:
        return initial_dir


def _save_marketing_backup_to_folder(folder_path, payload_obj):
    dest = (folder_path or "").strip() or os.path.join(os.getcwd(), "backups", "Marketing_Auto")
    os.makedirs(dest, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fpath = os.path.join(dest, f"NewAge_Marketing_Backup_{ts}.json")
    raw_txt = json.dumps(payload_obj, ensure_ascii=False, indent=2, default=str)
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(raw_txt)
    with open(os.path.join(dest, "latest_marketing_backup.json"), "w", encoding="utf-8") as lf:
        lf.write(raw_txt)
    return fpath, raw_txt


def render_marketing_view(supabase, settings, active_nav, current_user):
    st.subheader("💼 Marketing — Lead & Ad Booking Desk")
    st.caption("Capture leads & ad bookings ➔ Attach RO/Creative ➔ Hand over clean note to Finance")

    if active_nav not in (None, "", "Leads & Confirmed Ads"):
        return

    leads = []
    if supabase:
        try:
            leads = supabase.table("marketing_leads").select("*").order("id", desc=True).execute().data or []
        except Exception as e:
            st.error(f"Could not load leads: {e}")

    booked_rows = [x for x in leads if _is_booked(x)]
    pipeline_total = sum(float(x.get("estimated_value") or 0) for x in leads if str(x.get("status") or "") != "Lost")
    booked_total = sum(float(x.get("estimated_value") or 0) for x in booked_rows)

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Total Leads", len(leads))
    with m2:
        st.metric("Ad Booked", len(booked_rows))
    with m3:
        st.metric("Active Pipeline", f"₹ {pipeline_total:,.2f}")
    with m4:
        st.metric("Booked Value", f"₹ {booked_total:,.2f}")

    default_mkt_bkp = settings.get("mkt_backup_dir") or os.path.join(os.getcwd(), "backups", "Marketing_Auto")
    if "mkt_bkp_folder_state" not in st.session_state:
        st.session_state["mkt_bkp_folder_state"] = default_mkt_bkp

    with st.expander("💾 Auto Backup & Target Folder (Marketing Login Data)", expanded=False):
        b1, b2, b3 = st.columns([3, 1, 1])
        with b1:
            mkt_bkp_folder = st.text_input(
                "Computer Backup Folder Path",
                value=st.session_state["mkt_bkp_folder_state"],
                key="mkt_bkp_folder_in",
            )
            st.session_state["mkt_bkp_folder_state"] = mkt_bkp_folder
        with b2:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            if st.button("📁 Browse", key="mkt_browse_folder_btn", use_container_width=True):
                picked_dir = _pick_folder_dialog(mkt_bkp_folder)
                st.session_state["mkt_bkp_folder_state"] = picked_dir
                settings["mkt_backup_dir"] = picked_dir
                save_settings(settings)
                st.rerun()
        with b3:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            auto_bkp_on = st.checkbox("Auto Backup", value=bool(settings.get("mkt_auto_backup", True)), key="mkt_auto_bkp_chk")

        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            if st.button("💾 Save Settings", key="mkt_save_bkp_cfg", use_container_width=True):
                settings["mkt_backup_dir"] = mkt_bkp_folder.strip() or default_mkt_bkp
                settings["mkt_auto_backup"] = auto_bkp_on
                save_settings(settings)
                st.success("Backup folder & Auto Backup saved!")
        with bc2:
            if st.button("📦 Backup Now", type="primary", key="mkt_bkp_now", use_container_width=True):
                snap = {
                    "timestamp": datetime.now().isoformat(),
                    "user": current_user,
                    "role": "Marketing",
                    "leads": leads,
                }
                saved_p, raw_j = _save_marketing_backup_to_folder(mkt_bkp_folder, snap)
                settings["mkt_backup_dir"] = mkt_bkp_folder.strip() or default_mkt_bkp
                settings["mkt_auto_backup"] = auto_bkp_on
                save_settings(settings)
                st.session_state["mkt_last_bkp_raw"] = raw_j
                st.session_state["mkt_last_bkp_name"] = os.path.basename(saved_p)
                st.success(f"Backed up to `{saved_p}`")
        with bc3:
            if st.session_state.get("mkt_last_bkp_raw"):
                st.download_button(
                    label=f"📥 Download ({st.session_state.get('mkt_last_bkp_name', 'Backup.json')})",
                    data=st.session_state["mkt_last_bkp_raw"],
                    file_name=st.session_state.get("mkt_last_bkp_name") or "NewAge_Marketing_Backup.json",
                    mime="application/json",
                    key="mkt_dl_bkp_btn",
                    use_container_width=True,
                )

    def _run_auto_backup_if_enabled(latest_leads):
        if settings.get("mkt_auto_backup", True):
            try:
                folder_now = st.session_state.get("mkt_bkp_folder_state") or settings.get("mkt_backup_dir") or default_mkt_bkp
                _save_marketing_backup_to_folder(
                    folder_now,
                    {
                        "timestamp": datetime.now().isoformat(),
                        "user": current_user,
                        "role": "Marketing",
                        "leads": latest_leads,
                    },
                )
            except Exception:
                pass

    with st.expander("➕ New Lead / Ad Booking & Finance Handover", expanded=False):
        t_c1, t_c2 = st.columns([4, 1])
        with t_c1:
            deal_type = st.selectbox("Deal Type", settings.get("deal_types") or ["Newspaper Ad", "Project", "Event Sponsor"], key="mkt_dt_sel")
        with t_c2:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            if st.button("➕ Type", key="mkt_add_dt_toggle"):
                st.session_state["mkt_show_new_dt"] = not st.session_state.get("mkt_show_new_dt", False)

        if st.session_state.get("mkt_show_new_dt", False):
            nd1, nd2 = st.columns([3, 1])
            with nd1:
                new_dt = st.text_input("New Deal Type Name", key="mkt_new_dt_val")
            with nd2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("Save", key="mkt_save_new_dt") and new_dt.strip():
                    dts = settings.setdefault("deal_types", [])
                    if new_dt.strip() not in dts:
                        dts.append(new_dt.strip())
                        save_settings(settings)
                    st.session_state["mkt_show_new_dt"] = False
                    st.rerun()

        with st.form("mkt_clean_form"):
            c1, c2, c3 = st.columns(3)
            with c1:
                client_name = st.text_input("Client / Advertiser *")
                contact_person = st.text_input("Contact Person")
                phone_email = st.text_input("Phone / Email")
            with c2:
                received_dt = st.date_input("Received Date", value=datetime.now().date())
                pub_dt = st.date_input("Publish / Target Date", value=datetime.now().date())
                followup_dt = st.date_input("Follow-up Date", value=datetime.now().date())
            with c3:
                ad_size = st.text_input("Size (e.g. 8x50 / 12x10 cm)")
                ad_style = st.selectbox("Ad Style", ["Full Page", "Half Page", "Quarter Page", "Jacket", "Box Ad", "Tender Ad"])
                ad_pos = st.text_input("Position (e.g. Page 1 / Page 4)")

            f1, f2, f3 = st.columns(3)
            with f1:
                est_val = st.number_input("Estimated Value (₹)", min_value=0.0, step=500.0, value=0.0)
            with f2:
                status = st.selectbox("Stage", ["New", "In Progress", "Booked", "Won", "Lost"])
            with f3:
                ro_no = st.text_input("RO Number")

            d1, d2 = st.columns(2)
            with d1:
                drive_url_in = st.text_input("Google Drive Link", value=settings.get("gdrive_folder_url", ""))
            with d2:
                ro_file = st.file_uploader("Upload RO / Creative (.pdf, .png, .jpg, .webp, .avif)", type=UPLOAD_EXTS, key="mkt_ro_up")

            finance_note = st.text_area("Finance Handover Note / Remarks", height=75)
            send_to_finance = st.checkbox("Mark as Booked & Send Handover Note to Finance", value=True)

            if st.form_submit_button("Save & Handover to Finance", type="primary"):
                if not client_name.strip():
                    st.warning("Client / Advertiser name is required.")
                else:
                    if drive_url_in.strip():
                        settings["gdrive_folder_url"] = drive_url_in.strip()
                        settings["gdrive_folder_id"] = extract_drive_folder_id(drive_url_in.strip())
                        save_settings(settings)

                    ro_link = drive_url_in.strip()
                    ro_name = ""
                    if ro_file is not None:
                        ro_name = ro_file.name
                        u_lnk, _ = upload_bytes_to_google_drive(
                            bytes(ro_file.getbuffer()),
                            f"RO_{pub_dt}_{ro_name}",
                            mime_type=_guess_mime(ro_name),
                            override_link=drive_url_in,
                        )
                        if u_lnk:
                            ro_link = u_lnk

                    is_bk = bool(send_to_finance or status in ("Booked", "Won"))
                    final_st = "Booked" if (send_to_finance and status not in ("Booked", "Won", "Lost")) else status
                    note_summary = (
                        f"Client: {client_name.strip()} | {deal_type} | Pub: {pub_dt} | "
                        f"Size: {ad_size.strip() or '-'} | Pos: {ad_pos.strip() or '-'} | "
                        f"Est: ₹{est_val:,.2f} | RO: {ro_no.strip() or ro_name or 'Pending'} | {finance_note.strip()}"
                    )

                    lead_payload = {
                        "client_name": client_name.strip(),
                        "contact_person": contact_person.strip(),
                        "phone_email": phone_email.strip(),
                        "deal_type": deal_type,
                        "ad_date": str(pub_dt),
                        "ad_size": ad_size.strip(),
                        "ad_style": ad_style,
                        "ad_position": ad_pos.strip(),
                        "event_or_followup_date": str(followup_dt),
                        "estimated_value": est_val,
                        "status": final_st,
                        "confirmed_for_desk": is_bk,
                        "ro_number": ro_no.strip(),
                        "ro_attached": bool(ro_file or ro_link),
                        "ro_drive_url": ro_link,
                        "ro_file_name": ro_name,
                        "finance_note": note_summary,
                        "remarks": f"Recd: {received_dt} | {finance_note.strip()}".strip(" |"),
                        "created_by": current_user,
                    }
                    instant_backup("marketing_entry", lead_payload)
                    ok, err = safe_db_insert(supabase, "marketing_leads", lead_payload)
                    _run_auto_backup_if_enabled([lead_payload] + leads)

                    if is_bk:
                        ad_handover = {
                            "publish_date": str(pub_dt),
                            "page_no": ad_pos.strip() or "1",
                            "position": ad_pos.strip() or "Standard",
                            "has_ad": True,
                            "client_name": client_name.strip(),
                            "ad_style": ad_style,
                            "ad_size": ad_size.strip(),
                            "client_type": "Private",
                            "base_amount": est_val,
                            "ro_number": ro_no.strip(),
                            "ro_attached": bool(ro_file or ro_link),
                            "ro_drive_url": ro_link,
                            "ro_file_name": ro_name,
                            "uploaded_by_role": "Marketing",
                            "marketing_confirmed": True,
                            "finance_note": note_summary,
                            "remarks": note_summary,
                            "created_by": current_user,
                        }
                        safe_db_insert(supabase, "newspaper_ads", ad_handover)
                        push_notification(
                            supabase,
                            f"Finance Handover: {client_name.strip()}",
                            note_summary,
                            "Marketing",
                            target_role="Finance",
                        )

                    if ok:
                        st.success("Saved & synced cleanly!")
                        st.rerun()
                    else:
                        st.warning(f"Backed up locally. DB note: {err}")

    with st.container(border=True):
        st.markdown("#### 📋 Pipeline & Bookings")

        f_col1, f_col2 = st.columns([1.4, 1.6])
        with f_col1:
            view_mode = st.radio("Show", ["All", "Lead", "Ad Booked"], horizontal=True, key="mkt_view_mode_rad")
        with f_col2:
            period_opt = st.selectbox(
                "Period Filter",
                ["All", "Today", "This Week", "This Month", "Quarter", "Yearly", "Custom Range"],
                key="mkt_period_filter_sel",
            )

        c_from_d, c_to_d = None, None
        if period_opt == "Custom Range":
            dr1, dr2 = st.columns(2)
            with dr1:
                c_from_d = st.date_input("From Date", value=datetime.now().date().replace(day=1), key="mkt_custom_from")
            with dr2:
                c_to_d = st.date_input("To Date", value=datetime.now().date(), key="mkt_custom_to")

        if view_mode == "Ad Booked":
            rows = booked_rows
        elif view_mode == "Lead":
            rows = [x for x in leads if not _is_booked(x)]
        else:
            rows = leads

        rows = _filter_by_period(rows, period_opt, c_from_d, c_to_d)

        if rows:
            st.dataframe(
                [
                    {
                        "ID": r.get("id"),
                        "Client": r.get("client_name"),
                        "Type": r.get("deal_type"),
                        "Pub Date": r.get("ad_date"),
                        "Size": r.get("ad_size") or "-",
                        "Value (₹)": float(r.get("estimated_value") or 0),
                        "Status": r.get("status"),
                        "RO": r.get("ro_file_name") or ("Attached" if r.get("ro_attached") else "Pending"),
                    }
                    for r in rows
                ],
                use_container_width=True,
            )

            act_c1, act_c2, act_c3, act_c4 = st.columns([3.0, 1.0, 1.0, 1.0])
            row_choices = [
                f"#{r.get('id')} — {r.get('client_name')} ({r.get('ad_date')}) • ₹{float(r.get('estimated_value') or 0):,.2f}"
                for r in rows
            ]
            with act_c1:
                picked_label = st.selectbox("Select Entry", row_choices, key="mkt_unified_row_pick")
            picked_row = rows[row_choices.index(picked_label)]
            picked_id = picked_row.get("id")

            with act_c2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("👁️ Preview", key="mkt_unified_prev_btn", use_container_width=True):
                    st.session_state["mkt_preview_id"] = None if st.session_state.get("mkt_preview_id") == picked_id else picked_id
            with act_c3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("✏️ Edit", key="mkt_unified_edit_btn", use_container_width=True):
                    st.session_state["mkt_edit_id"] = picked_id
            with act_c4:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("🗑️ Delete", key="mkt_unified_del_btn", use_container_width=True):
                    if supabase and picked_id is not None:
                        instant_backup("marketing_delete", picked_row)
                        supabase.table("marketing_leads").delete().eq("id", picked_id).execute()
                        _run_auto_backup_if_enabled([x for x in leads if x.get("id") != picked_id])
                        if st.session_state.get("mkt_edit_id") == picked_id:
                            st.session_state["mkt_edit_id"] = None
                        if st.session_state.get("mkt_preview_id") == picked_id:
                            st.session_state["mkt_preview_id"] = None
                        st.rerun()

            if st.session_state.get("mkt_preview_id") == picked_id:
                with st.container(border=True):
                    st.markdown(f"##### 📄 Entry Preview — #{picked_id} ({picked_row.get('client_name')})")
                    p1, p2, p3 = st.columns(3)
                    with p1:
                        st.write(f"**Deal Type:** {picked_row.get('deal_type') or '-'}")
                        st.write(f"**Contact:** {picked_row.get('contact_person') or '-'}")
                        st.write(f"**Phone/Email:** {picked_row.get('phone_email') or '-'}")
                    with p2:
                        st.write(f"**Publish Date:** `{picked_row.get('ad_date') or '-'}`")
                        st.write(f"**Follow-up:** `{picked_row.get('event_or_followup_date') or '-'}`")
                        st.write(f"**Stage:** `{picked_row.get('status') or '-'}`")
                    with p3:
                        st.write(f"**Size / Style:** {picked_row.get('ad_size') or '-'} • {picked_row.get('ad_style') or '-'}")
                        st.write(f"**Position:** {picked_row.get('ad_position') or '-'}")
                        st.write(f"**Value:** ₹{float(picked_row.get('estimated_value') or 0):,.2f}")
                    if picked_row.get("finance_note") or picked_row.get("remarks"):
                        st.caption(f"**Handover / Remarks:** {picked_row.get('finance_note') or picked_row.get('remarks')}")
                    ro_u = str(picked_row.get("ro_drive_url") or "").strip()
                    if ro_u.startswith("http"):
                        st.link_button("📎 Open RO / Drive File", ro_u)

            if st.session_state.get("mkt_edit_id") == picked_id:
                with st.form("mkt_edit_form"):
                    st.markdown(f"##### Edit Entry #{picked_id}")
                    ec1, ec2, ec3 = st.columns(3)
                    with ec1:
                        e_cli = st.text_input("Client", value=picked_row.get("client_name", ""))
                        e_val = st.number_input("Value (₹)", value=float(picked_row.get("estimated_value") or 0), step=500.0)
                    with ec2:
                        e_sz = st.text_input("Size", value=picked_row.get("ad_size") or "")
                        e_pos = st.text_input("Position", value=picked_row.get("ad_position") or "")
                    with ec3:
                        sts = ["New", "In Progress", "Booked", "Won", "Lost"]
                        cur = picked_row.get("status") if picked_row.get("status") in sts else "New"
                        e_st = st.selectbox("Status", sts, index=sts.index(cur))
                        e_ro = st.text_input("RO No", value=picked_row.get("ro_number") or "")
                    e_note = st.text_input("Finance Note", value=picked_row.get("finance_note") or picked_row.get("remarks") or "")
                    if st.form_submit_button("Save Changes", type="primary"):
                        upd = {
                            "client_name": e_cli.strip(),
                            "estimated_value": e_val,
                            "ad_size": e_sz.strip(),
                            "ad_position": e_pos.strip(),
                            "status": e_st,
                            "ro_number": e_ro.strip(),
                            "confirmed_for_desk": e_st in ("Booked", "Won"),
                            "finance_note": e_note.strip(),
                            "remarks": e_note.strip(),
                        }
                        safe_db_update(supabase, "marketing_leads", upd, "id", picked_id)
                        instant_backup("marketing_update", {"id": picked_id, **upd})
                        _run_auto_backup_if_enabled(
                            [{**x, **upd} if x.get("id") == picked_id else x for x in leads]
                        )
                        st.session_state["mkt_edit_id"] = None
                        st.rerun()
        else:
            st.info("No entries match the selected filter.")