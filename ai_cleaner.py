import json
from google import genai
import config

client = genai.Client(api_key=config.GEMINI_API_KEY) if config.GEMINI_API_KEY else None

def clean_and_filter_full_content(articles, selected_categories):
    if not articles: return []
    if not client or "YOUR_GEMINI" in config.GEMINI_API_KEY:
        return articles

    cleaned = []

    for art in articles:
        # ഓരോ വാർത്തയും തനിയെ പ്രോസസ്സ് ചെയ്ത്, ഒഴിവാക്കാതെ ക്ലീൻ മാത്രം ചെയ്യുന്നു
        single_input = [{"headline": art["headline"], "body": art["body"][:3000]}]

        prompt = f"""
You are a professional Malayalam News Editor. 

TASK: Deep Cleaning Only
For the given article, remove all ads, promotional text, English summaries, 'Also Read', and meta descriptions. Keep only the pure factual Malayalam news content and provide a clean, professional headline and body. Do NOT discard the article.

Return ONLY a valid JSON array with one object having keys: "clean_headline" (string), "clean_body" (string).

Article JSON:
{json.dumps(single_input, ensure_ascii=False)}
"""
        try:
            response = client.models.generate_content(model="gemini-3.8-flash", contents=prompt)
            raw_text = response.text.strip()
            if raw_text.startswith("```json"): raw_text = raw_text[7:]
            if raw_text.startswith("```"): raw_text = raw_text[3:]
            if raw_text.endswith("```"): raw_text = raw_text[:-3]
            
            parsed = json.loads(raw_text.strip())
            if parsed and isinstance(parsed, list):
                item = parsed[0]
                cleaned.append({
                    "headline": item.get("clean_headline", art["headline"]),
                    "body": item.get("clean_body", art["body"]),
                    "url": art["url"]
                })
            else:
                cleaned.append(art)
        except:
            # എന്തെങ്കിലും എറർ വന്നാലും ഒറിജിനൽ കണ്ടന്റ് നഷ്ടപ്പെടാതിരിക്കാൻ
            cleaned.append(art)
            
    return cleaned