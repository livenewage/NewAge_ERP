import io
import json
import os
import re
from datetime import datetime
import streamlit as st
from supabase import create_client
import config

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseUpload
    HAS_GDRIVE_API = True
except ImportError:
    HAS_GDRIVE_API = False

try:
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    HAS_OAUTH_LIB = True
except ImportError:
    HAS_OAUTH_LIB = False

SETTINGS_FILE = "settings.json"
LOCAL_ALERTS_FILE = os.path.join("backups", "live_alerts.json")
UPLOAD_EXTS = ["pdf", "png", "jpg", "jpeg", "webp", "avif", "html", "htm"]
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".avif")

DEFAULT_GDRIVE_URL = "https://drive.google.com/drive/folders/1eFG4_w6WWYk13q0E2M8X3uzuEptpGYBS"
DEFAULT_GDRIVE_ID = "1eFG4_w6WWYk13q0E2M8X3uzuEptpGYBS"

DEFAULT_8_PAGES = [
    "Page 1 (Front & Lead)",
    "Page 2 (Automobile & Technology)",
    "Page 3 (Editorial & Opinion)",
    "Page 4 (Market & Stocks)",
    "Page 5 (Corporate & National)",
    "Page 6 (Economy & Policy)",
    "Page 7 (Startups & Global Biz)",
    "Page 8 (Bussinestate & Regional)",
]
DEFAULT_DEAL_TYPES = ["Newspaper Ad", "Project", "Event Sponsor", "Supplement / Feature"]
DEFAULT_CLIENT_GROUPS = ["Private", "PRD", "Corporate", "Government / PSU"]
DEFAULT_EXP_CATEGORIES = [
    "Printing",
    "Courier & Dispatch",
    "Office & Admin",
    "Staff / Allowances",
    "Software & Cloud",
    "Other",
]
SOCIAL_TEMPLATES = [
    "Broadsheet Lead Card",
    "Executive Dark & Gold",
    "Crimson Editorial Card",
    "Emerald Market Infographic",
]


@st.cache_resource
def init_supabase():
    try:
        return create_client(config.SUPABASE_URL, config.SUPABASE_KEY)
    except Exception:
        return None


def load_settings():
    defaults = {
        "categories": config.DEFAULT_CATEGORIES.copy(),
        "tags": config.DEFAULT_TAGS.copy(),
        "websites": config.DEFAULT_WEBSITES.copy(),
        "deal_types": DEFAULT_DEAL_TYPES.copy(),
        "client_groups": DEFAULT_CLIENT_GROUPS.copy(),
        "expense_categories": DEFAULT_EXP_CATEGORIES.copy(),
        "md_backup_dir": os.path.join(os.getcwd(), "backups", "MD"),
        "fin_backup_dir": os.path.join(os.getcwd(), "backups", "Finance"),
        "gdrive_folder_url": DEFAULT_GDRIVE_URL,
        "gdrive_folder_id": DEFAULT_GDRIVE_ID,
        "gdrive_creds_path": "gdrive_credentials.json",
        "gdrive_oauth_path": "oauth_credentials.json",
        "gdrive_token_path": "token.json",
        "gdrive_auto_backup": True,
        "local_passwords": {},
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                for k, v in defaults.items():
                    if k not in loaded or loaded[k] in (None, ""):
                        loaded[k] = v
                return loaded
        except Exception:
            pass
    return defaults


def save_settings(data):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def extract_drive_folder_id(raw_val):
    s = (raw_val or "").strip()
    if not s:
        return ""
    m = re.search(r"/folders/([A-Za-z0-9_-]+)", s)
    if m:
        return m.group(1)
    m2 = re.search(r"[?&]id=([A-Za-z0-9_-]+)", s)
    if m2:
        return m2.group(1)
    return s


def _get_oauth_drive_service(oauth_file="oauth_credentials.json", token_file="token.json"):
    if not HAS_GDRIVE_API or not HAS_OAUTH_LIB or not os.path.exists(oauth_file):
        return None
    scopes = ["https://www.googleapis.com/auth/drive"]
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, scopes=scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(oauth_file, scopes=scopes)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w", encoding="utf-8") as tf:
            tf.write(creds.to_json())
    return build("drive", "v3", credentials=creds)


def _get_service_account_drive_service(creds_path="gdrive_credentials.json"):
    if not HAS_GDRIVE_API or not creds_path or not os.path.exists(creds_path):
        return None
    scopes = ["https://www.googleapis.com/auth/drive.file"]
    creds = service_account.Credentials.from_service_account_file(creds_path, scopes=scopes)
    return build("drive", "v3", credentials=creds)


def upload_bytes_to_google_drive(file_bytes, filename, mime_type="application/pdf", override_link=""):
    settings = load_settings()
    folder_id = extract_drive_folder_id(
        override_link or settings.get("gdrive_folder_id") or settings.get("gdrive_folder_url") or DEFAULT_GDRIVE_ID
    )
    if not folder_id:
        return "", "Google Drive folder ID missing"

    oauth_file = settings.get("gdrive_oauth_path") or "oauth_credentials.json"
    token_file = settings.get("gdrive_token_path") or "token.json"
    creds_path = settings.get("gdrive_creds_path") or "gdrive_credentials.json"

    drv = None
    auth_mode = ""
    oauth_err_msg = ""
    if os.path.exists(oauth_file) or os.path.exists(token_file):
        try:
            drv = _get_oauth_drive_service(oauth_file=oauth_file, token_file=token_file)
            auth_mode = "OAuth"
        except Exception as oauth_err:
            drv = None
            oauth_err_msg = str(oauth_err)

    if drv is None and os.path.exists(creds_path):
        try:
            drv = _get_service_account_drive_service(creds_path=creds_path)
            auth_mode = "Service Account"
        except Exception as sa_err:
            return "", f"Google Drive auth error: {sa_err}"

    if drv is None:
        detail = f" ({oauth_err_msg})" if oauth_err_msg else ""
        return "", f"Google Drive credentials not ready{detail}"

    try:
        metadata = {"name": filename, "parents": [folder_id]}
        media = MediaIoBaseUpload(io.BytesIO(file_bytes), mimetype=mime_type, resumable=False)
        created = drv.files().create(
            body=metadata,
            media_body=media,
            fields="id, webViewLink",
            supportsAllDrives=True,
        ).execute()
        file_id = created.get("id", "")
        view_link = created.get("webViewLink") or (
            f"https://drive.google.com/file/d/{file_id}/view" if file_id else ""
        )
        return view_link, f"Uploaded directly to Google Drive via {auth_mode} ({filename})"
    except Exception as e:
        return "", f"Google Drive error: {e}"


def instant_backup(event_name, record_obj, sync_drive=True):
    settings = load_settings()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    packet = {
        "timestamp": datetime.now().isoformat(),
        "event": event_name,
        "user": st.session_state.get("username") or "guest",
        "role": st.session_state.get("role") or "none",
        "data": record_obj,
    }
    fname = f"backup_{event_name}_{timestamp}.json"
    raw_json = json.dumps(packet, ensure_ascii=False, indent=2, default=str)

    for folder_key in ["md_backup_dir", "fin_backup_dir"]:
        target_dir = settings.get(folder_key) or os.path.join(os.getcwd(), "backups", folder_key)
        try:
            os.makedirs(target_dir, exist_ok=True)
            with open(os.path.join(target_dir, fname), "w", encoding="utf-8") as bf:
                bf.write(raw_json)
            with open(os.path.join(target_dir, "latest_ledger_snapshot.json"), "w", encoding="utf-8") as lf:
                lf.write(raw_json)
        except Exception:
            pass

    if sync_drive and settings.get("gdrive_auto_backup", True):
        token_file = settings.get("gdrive_token_path") or "token.json"
        if os.path.exists(token_file):
            try:
                upload_bytes_to_google_drive(raw_json.encode("utf-8"), fname, mime_type="application/json")
            except Exception:
                pass


def read_activity_logs(limit=250):
    settings = load_settings()
    logs = []
    md_dir = settings.get("md_backup_dir") or os.path.join(os.getcwd(), "backups", "MD")
    if os.path.isdir(md_dir):
        files = sorted(
            [f for f in os.listdir(md_dir) if f.startswith("backup_") and f.endswith(".json")],
            reverse=True,
        )[:limit]
        for fn in files:
            try:
                with open(os.path.join(md_dir, fn), "r", encoding="utf-8") as fp:
                    item = json.load(fp)
                    logs.append({
                        "timestamp": item.get("timestamp", ""),
                        "role": item.get("role", ""),
                        "user": item.get("user", ""),
                        "event": item.get("event", ""),
                        "summary": str(item.get("data", ""))[:180],
                    })
            except Exception:
                pass
    return logs


def _append_local_alert(alert_item):
    os.makedirs(os.path.dirname(LOCAL_ALERTS_FILE), exist_ok=True)
    existing = []
    if os.path.exists(LOCAL_ALERTS_FILE):
        try:
            with open(LOCAL_ALERTS_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
                if not isinstance(existing, list):
                    existing = []
        except Exception:
            existing = []
    existing.insert(0, alert_item)
    with open(LOCAL_ALERTS_FILE, "w", encoding="utf-8") as f:
        json.dump(existing[:100], f, ensure_ascii=False, indent=2, default=str)


def read_notifications(supabase, limit=10):
    combined = []
    if supabase:
        try:
            rows = supabase.table("erp_notifications").select("*").order("id", desc=True).limit(limit).execute().data or []
            for r in rows:
                combined.append({
                    "title": r.get("title", "Alert"),
                    "message": r.get("message", ""),
                    "source_role": r.get("source_role", ""),
                    "target_role": r.get("target_role", "All"),
                    "attachment_path": r.get("attachment_path", ""),
                    "created_at": r.get("created_at", ""),
                })
        except Exception:
            pass
    if os.path.exists(LOCAL_ALERTS_FILE):
        try:
            with open(LOCAL_ALERTS_FILE, "r", encoding="utf-8") as f:
                loc = json.load(f)
                if isinstance(loc, list):
                    for r in loc:
                        if not any(x.get("title") == r.get("title") and x.get("message") == r.get("message") for x in combined):
                            combined.append(r)
        except Exception:
            pass
    return combined[:limit]


def push_notification(supabase, title, message, source_role, target_role="All", attachment_path=""):
    item = {
        "title": title,
        "message": message,
        "source_role": source_role,
        "target_role": target_role,
        "attachment_path": attachment_path,
        "created_by": st.session_state.get("username") or source_role,
        "created_at": datetime.now().isoformat(),
    }
    _append_local_alert(item)
    instant_backup("notification", item)
    if supabase:
        safe_db_insert(supabase, "erp_notifications", item)


def safe_db_insert(supabase, table_name, payload):
    if not supabase:
        return False, "Supabase client not initialized"
    data = dict(payload)
    for _ in range(12):
        try:
            supabase.table(table_name).insert(data).execute()
            return True, None
        except Exception as e:
            err_str = str(e)
            m = re.search(r"Could not find the '([^']+)' column", err_str)
            if m and m.group(1) in data:
                data.pop(m.group(1), None)
            else:
                return False, err_str
    return False, "Schema retry limit exceeded"


def safe_db_update(supabase, table_name, payload, eq_col, eq_val):
    if not supabase:
        return False, "Supabase client not initialized"
    data = dict(payload)
    for _ in range(12):
        try:
            supabase.table(table_name).update(data).eq(eq_col, eq_val).execute()
            return True, None
        except Exception as e:
            err_str = str(e)
            m = re.search(r"Could not find the '([^']+)' column", err_str)
            if m and m.group(1) in data:
                data.pop(m.group(1), None)
            else:
                return False, err_str
    return False, "Schema retry limit exceeded"