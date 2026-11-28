import base64
import io
import mimetypes
import os
from datetime import datetime
import streamlit as st
from PIL import Image

try:
    import fitz
except ImportError:
    fitz = None

st.set_page_config(
    page_title="NEWAGE ERP SUITE",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

from core.state_manager import (
    DEFAULT_8_PAGES,
    extract_drive_folder_id,
    init_supabase,
    instant_backup,
    load_settings,
    read_notifications,
    safe_db_update,
    save_settings,
)

supabase = init_supabase()
settings = load_settings()

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Anek+Malayalam:wght@400;500;600;700;800&family=Noto+Sans+Malayalam:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
    --bg-main: #0b1120;
    --bg-card: #111827;
    --bg-elevated: #1e293b;
    --text-main: #f8fafc;
    --text-muted: #cbd5e1;
    --accent: #f97316;
    --accent-hover: #ea580c;
    --border-dark: #334155;
}

html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], .main {
    font-family: 'Plus Jakarta Sans', 'Noto Sans Malayalam', 'Anek Malayalam', sans-serif !important;
    background-color: var(--bg-main) !important;
    color: var(--text-main) !important;
}

[data-testid="stSidebar"] {
    background-color: #090e1a !important;
    border-right: 1px solid var(--border-dark) !important;
}

/* Force crisp light text on dark surfaces without white label boxes */
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6,
.stApp p, .stApp label, .stApp span, .stApp div, [data-testid="stMarkdownContainer"] * {
    color: var(--text-main);
}

[data-testid="stMarkdownContainer"] h1,
[data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3,
[data-testid="stMarkdownContainer"] h4,
[data-testid="stMarkdownContainer"] h5,
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] strong {
    background: transparent !important;
    color: #f8fafc !important;
}

.stCaption, [data-testid="stCaptionContainer"] * {
    color: var(--text-muted) !important;
    background: transparent !important;
}

/* Inputs, Selects, TextAreas, Date/Number Inputs */
.stTextInput input, .stTextArea textarea, .stNumberInput input, .stDateInput input, .stTimeInput input {
    background-color: #1e293b !important;
    color: #f8fafc !important;
    border: 1px solid #475569 !important;
    border-radius: 8px !important;
}

[data-baseweb="select"] > div {
    background-color: #1e293b !important;
    color: #f8fafc !important;
    border-color: #475569 !important;
}
[data-baseweb="popover"], [data-baseweb="popover"] *, [role="listbox"], [role="listbox"] * {
    background-color: #1e293b !important;
    color: #f8fafc !important;
}

[data-testid="stFileUploader"] section {
    background-color: #111827 !important;
    border: 1px dashed #64748b !important;
    color: #f8fafc !important;
}

[data-testid="stExpander"] {
    background-color: var(--bg-card) !important;
    border: 1px solid var(--border-dark) !important;
    border-radius: 10px !important;
}
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * {
    background-color: #162033 !important;
    color: #f8fafc !important;
}

/* Metrics & Cards */
[data-testid="stMetric"] {
    background-color: #111827 !important;
    border: 1px solid #334155 !important;
    border-radius: 10px !important;
    padding: 14px 16px !important;
}
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
    color: #cbd5e1 !important;
    background: transparent !important;
}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {
    color: #ffffff !important;
    font-weight: 800 !important;
    background: transparent !important;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #111827 !important;
    border: 1px solid #334155 !important;
    border-radius: 10px !important;
}

[data-testid="stDataFrame"], .stTable {
    background-color: #111827 !important;
    border: 1px solid #334155 !important;
    border-radius: 10px !important;
}

/* Top Executive Header */
.intl-header {
    background: linear-gradient(125deg, #0f172a 0%, #1e1b4b 55%, #111827 100%);
    color: #ffffff;
    padding: 16px 24px;
    border-radius: 12px;
    margin-bottom: 18px;
    border: 1px solid #334155;
    border-bottom: 3px solid #f97316;
    display: flex;
    justify-content: space-between;
    align-items: center;
}
.brand-pill {
    display: inline-block;
    background: #f97316;
    color: #0b1120 !important;
    font-family: 'Noto Sans Malayalam', 'Anek Malayalam', sans-serif !important;
    font-weight: 800;
    padding: 4px 12px;
    border-radius: 7px;
    font-size: 19px;
}
.intl-brand {
    font-size: 24px;
    font-weight: 800;
    letter-spacing: -0.4px;
    color: #ffffff !important;
}
.intl-accent { color: #fb923c !important; }
.intl-sub {
    font-size: 11.5px;
    color: #cbd5e1 !important;
    margin-top: 3px;
}
.intl-badge {
    background: rgba(249, 115, 22, 0.22);
    border: 1px solid #fb923c;
    color: #ffedd5 !important;
    padding: 6px 14px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
    white-space: nowrap;
}

.news-card {
    background: #111827;
    border: 1px solid #334155;
    border-left: 4px solid #f97316;
    border-radius: 10px;
    padding: 16px 20px;
    margin-bottom: 12px;
}
.news-title {
    font-family: 'Noto Sans Malayalam', 'Anek Malayalam', sans-serif !important;
    font-size: 19px;
    font-weight: 700;
    line-height: 1.5;
    color: #f8fafc !important;
    margin-bottom: 8px;
}
.news-body {
    font-family: 'Noto Sans Malayalam', 'Anek Malayalam', sans-serif !important;
    font-size: 15px;
    line-height: 1.85;
    color: #e2e8f0 !important;
    white-space: pre-line;
}

.stButton > button, .stDownloadButton > button {
    background-color: #f97316 !important;
    color: #0b1120 !important;
    font-weight: 700 !important;
    border-radius: 8px !important;
    border: none !important;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    background-color: #ea580c !important;
    color: #ffffff !important;
}
</style>
""",
    unsafe_allow_html=True,
)

qp = st.query_params
if "logged_in" not in st.session_state:
    if qp.get("auth_user") and qp.get("auth_role"):
        st.session_state["logged_in"] = True
        st.session_state["username"] = qp.get("auth_user")
        st.session_state["role"] = qp.get("auth_role")
    else:
        st.session_state["logged_in"] = False
        st.session_state["role"] = None
        st.session_state["username"] = None

if "custom_pages" not in st.session_state:
    st.session_state["custom_pages"] = DEFAULT_8_PAGES.copy()
if "confirmed_pages" not in st.session_state:
    st.session_state["confirmed_pages"] = {}
if "design_variants" not in st.session_state:
    st.session_state["design_variants"] = {}
if "article_images" not in st.session_state:
    st.session_state["article_images"] = {}
if "local_extra_articles" not in st.session_state:
    st.session_state["local_extra_articles"] = {}

ALL_ROLES = [
    "Editor",
    "Designer",
    "Marketing",
    "Finance",
    "Social Media Editor",
    "Managing Director",
]

logo_candidates = [
    "newage_logo.png",
    "newage_logo.jpg",
    "newage_logo.jpeg",
    "newage_logo.webp",
    "logo.png",
    "logo.jpg",
    os.path.join("assets", "logo.png"),
    os.path.join("assets", "newage_logo.jpg"),
    "WhatsApp Image 2025-03-27 at 8.59.12 PM.jpg",
]

logo_file_path = next((p for p in logo_candidates if os.path.exists(p)), None)
if not logo_file_path:
    try:
        for fname in os.listdir("."):
            low = fname.lower()
            if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".avif")) and (
                "logo" in low or "newage" in low or "whatsapp image 2025-03-27" in low
            ):
                logo_file_path = fname
                break
    except Exception:
        logo_file_path = None

# Single logo location: Top Header Banner only
brand_visual = '<span class="brand-pill">ന്യൂഏജ്</span>'
if logo_file_path:
    try:
        with open(logo_file_path, "rb") as lf:
            logo_b64 = base64.b64encode(lf.read()).decode("utf-8")
        mime_t, _ = mimetypes.guess_type(logo_file_path)
        if not mime_t:
            ext = os.path.splitext(logo_file_path)[1].lower()
            mime_t = (
                "image/png"
                if ext == ".png"
                else ("image/webp" if ext == ".webp" else ("image/avif" if ext == ".avif" else "image/jpeg"))
            )
        brand_visual = (
            f'<img src="data:{mime_t};base64,{logo_b64}" alt="ന്യൂഏജ് ലോഗോ" '
            f'style="height:46px; width:auto; border-radius:6px; object-fit:contain; background:#f97316; padding:2px 6px;">'
        )
    except Exception:
        brand_visual = '<span class="brand-pill">ന്യൂഏജ്</span>'

st.markdown(
    f"""
<div class="intl-header">
    <div style="display:flex; align-items:center; gap:14px;">
        {brand_visual}
        <div>
            <div class="intl-brand">NEWAGE <span class="intl-accent">ERP SUITE</span></div>
            <div class="intl-sub">Dark Mode • Editorial, Design, Marketing, Finance, Social &amp; MD</div>
        </div>
    </div>
    <div class="intl-badge">{st.session_state.get("role") or "PORTAL ACCESS"}</div>
</div>
""",
    unsafe_allow_html=True,
)


def _check_credentials(uname, pwd, r_choice):
    u_clean = (uname or "").strip()
    local_pwds = settings.get("local_passwords") or {}
    if u_clean in local_pwds and local_pwds[u_clean].get("password") == pwd:
        if not local_pwds[u_clean].get("role") or local_pwds[u_clean].get("role") == r_choice:
            return True

    if supabase and u_clean:
        try:
            rpc_res = supabase.rpc(
                "verify_erp_login",
                {"p_username": u_clean, "p_password": pwd, "p_role": r_choice},
            ).execute()
            if rpc_res.data is True:
                return True
        except Exception:
            pass

        try:
            res = (
                supabase.table("users")
                .select("id, is_active")
                .eq("username", u_clean)
                .eq("password", pwd)
                .eq("role", r_choice)
                .execute()
            )
            users = res.data or []
            if users and users[0].get("is_active", True):
                return True
        except Exception:
            pass

    if u_clean == "admin" and pwd == "newage123":
        return True
    return False


if not st.session_state["logged_in"]:
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown("### 🔐 NEWAGE ERP SUITE — Sign In")
        with st.container(border=True):
            role_choice = st.selectbox("Department / Role", ALL_ROLES)
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")

            if st.button("Sign In to Portal", use_container_width=True):
                u_clean = username.strip()
                if _check_credentials(u_clean, password, role_choice):
                    st.session_state["logged_in"] = True
                    st.session_state["role"] = role_choice
                    st.session_state["username"] = u_clean
                    st.query_params["auth_user"] = u_clean
                    st.query_params["auth_role"] = role_choice
                    instant_backup("login", {"username": u_clean, "role": role_choice})
                    st.rerun()
                else:
                    st.error("Invalid Username, Password, or Role.")
    st.stop()

role = st.session_state["role"]
current_user = st.session_state["username"]


def render_calendar_pdf_viewer(key_prefix):
    import re as _re

    st.markdown("### 📅 Edition Calendar & NewAge Edition Preview")
    with st.expander("🗓️ Date & Edition Source (Expand / Minimize)", expanded=True):
        c1, c2 = st.columns([1.2, 2])
        with c1:
            selected_dt = st.date_input("Select Edition Date", value=datetime.now().date(), key=f"{key_prefix}_cal_dt")
        with c2:
            drive_link = st.text_input(
                "NewAge Edition Drive Link",
                value=settings.get("gdrive_folder_url", ""),
                key=f"{key_prefix}_gdrive_url",
                placeholder="https://drive.google.com/drive/folders/...",
            )
            if drive_link != settings.get("gdrive_folder_url", ""):
                settings["gdrive_folder_url"] = drive_link
                settings["gdrive_folder_id"] = extract_drive_folder_id(drive_link)
                save_settings(settings)
            if drive_link.strip().startswith("http"):
                st.link_button("📂 Open NewAge Edition", drive_link.strip())

    dt_str = str(selected_dt)
    matched_files = []

    if supabase:
        try:
            arch_rows = supabase.table("edition_archive").select("*").eq("edition_date", dt_str).execute().data or []
            for r in arch_rows:
                raw_notes = str(r.get("notes") or "")
                ro_m = _re.search(r"https?://\S+", raw_notes)
                ro_btn_url = ro_m.group(0).strip(" |") if ro_m else ""
                clean_notes = _re.sub(r"\s*\|\s*RO Drive:\s*https?://\S+", "", raw_notes)
                clean_notes = _re.sub(r"RO Drive:\s*https?://\S+", "", clean_notes).strip(" |")
                matched_files.append({
                    "title": r.get("edition_title") or f"Edition {dt_str}",
                    "path": r.get("file_path") or "",
                    "drive_url": r.get("drive_url") or "",
                    "ro_url": ro_btn_url,
                    "notes": clean_notes,
                })
        except Exception:
            pass

    if os.path.isdir("temp_uploads"):
        date_tag = selected_dt.strftime("%b %d").lower()
        for fname in os.listdir("temp_uploads"):
            if fname.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp", ".avif")) and (
                date_tag in fname.lower() or dt_str in fname
            ):
                fpath = os.path.join("temp_uploads", fname)
                if not any(m["path"] == fpath for m in matched_files):
                    matched_files.append({"title": fname, "path": fpath, "drive_url": "", "ro_url": "", "notes": "Local Archive"})

    if matched_files:
        for idx, mf in enumerate(matched_files):
            prev_open_key = f"{key_prefix}_show_ed_{idx}_{dt_str}"
            if prev_open_key not in st.session_state:
                st.session_state[prev_open_key] = True

            with st.container(border=True):
                h1, h2 = st.columns([5, 1])
                with h1:
                    note_part = f" — {mf['notes']}" if mf.get("notes") else ""
                    st.markdown(f"**🗂️ {mf['title']}**{note_part}")
                with h2:
                    if st.session_state[prev_open_key]:
                        if st.button("✕", key=f"{key_prefix}_cls_{idx}_{dt_str}", help="Close Preview"):
                            st.session_state[prev_open_key] = False
                            st.rerun()
                    else:
                        if st.button("👁️", key=f"{key_prefix}_opn_{idx}_{dt_str}", help="Open Preview"):
                            st.session_state[prev_open_key] = True
                            st.rerun()

                btn_row = []
                if str(mf.get("drive_url") or "").startswith("http"):
                    btn_row.append(("☁️ Open NewAge Edition", mf["drive_url"], f"ed_btn_{idx}_{dt_str}"))
                if str(mf.get("ro_url") or "").startswith("http"):
                    btn_row.append(("📎 Open RO", mf["ro_url"], f"ro_btn_{idx}_{dt_str}"))
                if btn_row:
                    b_cols = st.columns(len(btn_row))
                    for b_i, (blbl, burl, bkey) in enumerate(btn_row):
                        with b_cols[b_i]:
                            st.link_button(blbl, burl, key=bkey)

                if st.session_state[prev_open_key]:
                    fpath = mf.get("path", "")
                    if fpath and os.path.exists(fpath):
                        with open(fpath, "rb") as fp:
                            file_raw = fp.read()
                        st.download_button(
                            label=f"📥 Download {os.path.basename(fpath)}",
                            data=file_raw,
                            file_name=os.path.basename(fpath),
                            mime="application/pdf" if fpath.lower().endswith(".pdf") else "application/octet-stream",
                            key=f"{key_prefix}_dl_{idx}_{dt_str}",
                        )
                        if fpath.lower().endswith(".pdf") and fitz is not None:
                            doc = None
                            try:
                                doc = fitz.open(fpath)
                                pno = st.number_input(
                                    "Select Paper Page",
                                    min_value=1,
                                    max_value=max(1, len(doc)),
                                    value=1,
                                    key=f"{key_prefix}_pg_{idx}_{dt_str}",
                                )
                                pix = doc[int(pno) - 1].get_pixmap(dpi=150)
                                st.image(pix.tobytes("png"), caption=f"{os.path.basename(fpath)} • Page {int(pno)}", use_container_width=True)
                            except Exception as e:
                                st.warning(f"PDF preview error: {e}")
                            finally:
                                if doc is not None:
                                    try:
                                        doc.close()
                                    except Exception:
                                        pass
                        elif fpath.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".avif")):
                            try:
                                im_prev = Image.open(io.BytesIO(file_raw))
                                if getattr(im_prev, "is_animated", False):
                                    im_prev.seek(0)
                                st.image(im_prev.convert("RGB"), caption=os.path.basename(fpath), use_container_width=True)
                            except Exception as e:
                                st.warning(f"Image preview error: {e}")
    else:
        st.info(f"No edition file matched {dt_str}. Use the Edition button above or upload a paper for {dt_str}.")


st.sidebar.markdown("### NEWAGE ERP SUITE")
st.sidebar.markdown(f"👤 **User:** `{current_user}`")
st.sidebar.markdown(f"🏷️ **Role:** `{role}`")

role_menus = {
    "Editor": [
        "Web & Mail News Fetcher",
        "PDF Edition Upload & Ad Scan",
        "Update RO / Documents",
        "Add External News",
        "Returned / Hold News",
        "Edition Calendar & PDF",
    ],
    "Designer": [
        "Page-by-Page Layout Studio",
        "Full Edition Preview & PDF",
        "PDF Edition Upload & Ad Scan",
        "Edition Calendar & PDF",
    ],
    "Marketing": [
        "Leads & Confirmed Ads",
        "Edition Calendar & PDF",
    ],
    "Finance": [
        "Ad Invoicing & 5-Stage",
        "Standalone Project Bills",
        "Expenses & GSTR Export",
        "Edition Calendar & PDF",
    ],
    "Social Media Editor": [
        "Social Card Generator",
        "Edition Calendar & PDF",
    ],
    "Managing Director": [
        "Executive Analytics & Approvals",
        "All Activities & Audit Log",
        "Staff Management",
        "Archive & Master Reset",
        "Edition Calendar & PDF",
    ],
}

nav_options = role_menus.get(role, ["Edition Calendar & PDF"])
active_nav = st.sidebar.radio("🧭 Navigation", nav_options, key=f"nav_{role}")

st.sidebar.markdown("---")
st.sidebar.markdown("🔔 **Live Desk Alerts**")
vis_alerts = [
    a for a in read_notifications(supabase, limit=6)
    if (a.get("target_role") in [None, "", "All", role])
]
if vis_alerts:
    for n in vis_alerts:
        st.sidebar.caption(f"**{n.get('title')}** ({n.get('source_role')}): {n.get('message')}")
        att_p = n.get("attachment_path") or ""
        if att_p and os.path.exists(att_p):
            with open(att_p, "rb") as afp:
                st.sidebar.download_button(
                    label=f"📎 {os.path.basename(att_p)}",
                    data=afp.read(),
                    file_name=os.path.basename(att_p),
                    key=f"sb_att_{abs(hash(att_p + str(n.get('created_at'))))}",
                )
else:
    st.sidebar.caption("No new alerts.")

with st.sidebar.expander("🔑 Change Password", expanded=False):
    new_pwd_in = st.text_input("New Password", type="password", key="sb_new_pwd")
    if st.button("Update Password", key="sb_upd_pwd_btn"):
        if new_pwd_in.strip():
            lp = settings.get("local_passwords") or {}
            lp[current_user] = {"password": new_pwd_in.strip(), "role": role}
            settings["local_passwords"] = lp
            save_settings(settings)
            if supabase:
                safe_db_update(supabase, "users", {"password": new_pwd_in.strip()}, "username", current_user)
            instant_backup("password_changed", {"username": current_user, "role": role})
            st.success("Password updated!")
        else:
            st.warning("Enter a new password.")

st.sidebar.markdown("---")
if st.sidebar.button("🚪 Sign Out", use_container_width=True):
    st.session_state["logged_in"] = False
    st.session_state["role"] = None
    st.session_state["username"] = None
    st.query_params.clear()
    st.rerun()

if active_nav == "Edition Calendar & PDF":
    render_calendar_pdf_viewer(role[:3].lower())
elif role == "Editor":
    from roles.editor_view import render_editor_view
    render_editor_view(supabase, settings, active_nav, current_user)
elif role == "Designer":
    from roles.designer_view import render_designer_view
    render_designer_view(supabase, active_nav, current_user)
elif role == "Marketing":
    from roles.marketing_view import render_marketing_view
    render_marketing_view(supabase, settings, active_nav, current_user)
elif role == "Finance":
    from roles.finance_view import render_finance_view
    render_finance_view(supabase, settings, active_nav, current_user)
elif role == "Social Media Editor":
    from roles.social_view import render_social_view
    render_social_view(active_nav, current_user)
elif role == "Managing Director":
    from roles.md_view import render_md_view
    render_md_view(supabase, settings, active_nav, current_user, ALL_ROLES)