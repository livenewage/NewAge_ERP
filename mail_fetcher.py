import email
from email import policy
import imaplib
from datetime import datetime, timezone, timedelta
import config

BLOCKED_SENDERS = ["geethu119@gmail.com", "prd", "advertisement", "classifieds"]
BLOCKED_KEYWORDS = [
    "പരസ്യം", "ദർഘാസ്", "ടെൻഡർ", "tender", "quotation", "advt",
    "advertisement", "release order", "display advertisement", "bill submission", "ro no"
]

def is_blocked(subject, body, sender):
    text = f"{subject} {body} {sender}".lower()
    if any(b in sender.lower() for b in BLOCKED_SENDERS):
        return True
    if any(k in text for k in BLOCKED_KEYWORDS):
        return True
    return False

def fetch_unread_emails(start_dt, end_dt):
    results = []
    if not config.GMAIL_USER or not config.GMAIL_APP_PASSWORD or "your_newspaper" in config.GMAIL_USER:
        return results

    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(config.GMAIL_USER, config.GMAIL_APP_PASSWORD)
        
        status, _ = mail.select('"[Gmail]/All Mail"')
        if status != "OK":
            mail.select("inbox")

        status, messages = mail.search(None, 'UNSEEN')
        if status != "OK" or not messages[0]:
            mail.logout()
            return results

        for msg_id in messages[0].split():
            _, data = mail.fetch(msg_id, "(BODY.PEEK[])")
            msg = email.message_from_bytes(data[0][1], policy=policy.default)

            # മെയിൽ വന്ന സമയം പരിശോധിക്കുന്നു
            date_hdr = msg.get("Date")
            if not date_hdr:
                mail.store(msg_id, '-FLAGS', '\\Seen')
                continue

            try:
                msg_dt = email.utils.parsedate_to_datetime(date_hdr)
                if msg_dt.tzinfo:
                    msg_dt = msg_dt.astimezone(timezone(timedelta(hours=5, minutes=30))).replace(tzinfo=None)
                if not (start_dt <= msg_dt <= end_dt):
                    mail.store(msg_id, '-FLAGS', '\\Seen')
                    continue
            except:
                mail.store(msg_id, '-FLAGS', '\\Seen')
                continue

            sender = str(msg.get("From", "")).strip()
            subject = str(msg.get("Subject", "")).strip()
            body_text = ""

            for part in msg.walk():
                if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition") or ""):
                    payload = part.get_payload(decode=True)
                    if payload:
                        body_text += payload.decode("utf-8", errors="ignore")

            if is_blocked(subject, body_text, sender):
                mail.store(msg_id, '-FLAGS', '\\Seen')
                continue

            if subject and len(body_text.strip()) > 50:
                results.append({
                    "headline": subject,
                    "body": body_text.strip(),
                    "time": msg_dt.strftime("%d-%b-%Y %I:%M %p"),
                    "source": f"Gmail ({sender.split('<')[0].strip()})",
                    "url": "Gmail Inbox"
                })
                mail.store(msg_id, '+FLAGS', '\\Seen')
            else:
                mail.store(msg_id, '-FLAGS', '\\Seen')

        mail.logout()
    except Exception as e:
        print(f"Gmail Error: {e}")

    return results