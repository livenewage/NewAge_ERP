import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin
from datetime import datetime, timezone, timedelta
import dateutil.parser
import json

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

TZ_INFOS = {
    "IST": timezone(timedelta(hours=5, minutes=30)),
    "UTC": timezone.utc
}

def get_publish_date_flexible(soup):
    date_candidates = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string)
            if isinstance(data, list): data = data[0]
            if isinstance(data, dict):
                if "dateModified" in data: date_candidates.append(data["dateModified"])
                if "datePublished" in data: date_candidates.append(data["datePublished"])
        except:
            pass

    for attr, val in [("property", "article:modified_time"), ("property", "article:published_time"), ("name", "publish-date"), ("itemprop", "datePublished")]:
        tag = soup.find("meta", {attr: val})
        if tag and tag.get("content"):
            date_candidates.append(tag["content"])

    time_tag = soup.find("time")
    if time_tag:
        date_candidates.append(time_tag.get("datetime") or time_tag.get_text().strip())

    for d_str in date_candidates:
        if not d_str: continue
        try:
            parsed = dateutil.parser.parse(d_str, tzinfos=TZ_INFOS, fuzzy=True)
            if parsed.tzinfo:
                parsed = parsed.astimezone(timezone(timedelta(hours=5, minutes=30))).replace(tzinfo=None)
            if parsed.year >= 2024:
                return parsed
        except:
            continue
    return None

def scan_headlines_from_url(category_url, start_dt, end_dt, seen_urls, seen_titles):
    results = []
    domain_name = urlparse(category_url).netloc.replace("www.", "")
    try:
        res = requests.get(category_url, headers=HEADERS, timeout=8)
        if res.status_code != 200: return results, f"Failed ({res.status_code})"

        soup = BeautifulSoup(res.content, 'html.parser')
        for junk in soup(["nav", "header", "footer", "aside"]): junk.decompose()

        domain = urlparse(category_url).netloc
        candidate_links = []

        for a in soup.find_all("a", href=True):
            href, text = a["href"].strip(), a.get_text().strip()
            if len(text) > 20 and len(text.split()) >= 3:
                full_url = urljoin(category_url, href)
                if domain in urlparse(full_url).netloc and full_url not in seen_urls:
                    seen_urls.add(full_url)
                    candidate_links.append((full_url, text))

        matched_count = 0
        for link, headline in candidate_links[:15]:
            try:
                sub_res = requests.get(link, headers=HEADERS, timeout=6)
                if sub_res.status_code != 200: continue
                sub_soup = BeautifulSoup(sub_res.content, 'html.parser')
                pub_dt = get_publish_date_flexible(sub_soup)
                
                if not pub_dt: continue

                if pub_dt.hour == 0 and pub_dt.minute == 0:
                    if not (start_dt.date() <= pub_dt.date() <= end_dt.date()): continue
                else:
                    if not (start_dt <= pub_dt <= end_dt): continue

                h1 = sub_soup.find("h1")
                real_headline = h1.get_text().strip() if h1 else headline

                # കർശനമായ ഡ്യൂപ്ലിക്കേഷൻ പരിശോധന (ഹെഡിംഗിലെ പ്രധാന വാക്കുകൾ നോക്കുന്നു)
                title_clean = "".join([c for c in real_headline if c.isalnum()]).lower()
                is_duplicate = False
                for existing_t in seen_titles:
                    existing_clean = "".join([c for c in existing_t if c.isalnum()]).lower()
                    # 70 ശതമാനത്തിലധികം സാമ്യമുള്ള ഹെഡിംഗുകൾ ഒഴിവാക്കുന്നു
                    if len(set(title_clean.split()).intersection(set(existing_clean.split()))) >= 4:
                        is_duplicate = True
                        break

                if is_duplicate: continue

                seen_titles.add(real_headline)
                results.append({
                    "headline": real_headline,
                    "time": pub_dt.strftime("%d-%b-%Y %I:%M %p"),
                    "source": domain_name,
                    "url": link
                })
                matched_count += 1
            except:
                continue
        return results, f"Success ({matched_count} news found)"
    except Exception as e:
        return results, f"Error: {str(e)[:30]}"

def fetch_full_content(article_url):
    """ഏത് വെബ്സൈറ്റിൽ നിന്നും മുഴുവൻ കണ്ടന്റും വിടാതെ എടുക്കുന്നു"""
    if not article_url or not article_url.startswith("http"):
        return ""
    try:
        res = requests.get(article_url, headers=HEADERS, timeout=10)
        if res.status_code != 200: return ""
        soup = BeautifulSoup(res.content, 'html.parser')
        
        for junk in soup(["nav", "header", "footer", "script", "style", "aside", "form", "iframe"]):
            junk.decompose()

        paragraphs = []
        for p in soup.find_all("p"):
            txt = p.get_text().strip()
            if len(txt) > 20 and not any(k in txt.lower() for k in ["subscribe", "copyright", "follow us", "read also", "ഇതു കൂടി വായിക്കൂ", "download app"]):
                paragraphs.append(txt)

        return "\n\n".join(paragraphs)
    except:
        return ""