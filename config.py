import os
import streamlit as st


def _get_secret(key, default=""):
    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key, default)


GEMINI_API_KEY = _get_secret("GEMINI_API_KEY", "")
SUPABASE_URL = _get_secret("SUPABASE_URL", "")
SUPABASE_KEY = _get_secret("SUPABASE_KEY", "")
GMAIL_USER = _get_secret("GMAIL_USER", "")
GMAIL_APP_PASSWORD = _get_secret("GMAIL_APP_PASSWORD", "")

COMPANY_NAME = _get_secret("COMPANY_NAME", "NEWAGE NEWS")
COMPANY_TAGLINE = _get_secret("COMPANY_TAGLINE", "The First Regional Business Daily")
COMPANY_ADDRESS = _get_secret(
    "COMPANY_ADDRESS",
    "1st Floor, Alunkal Srinivas Building, Near Santhigiri Ayurveda Hospital, Azad Road, Kaloor, Kochi - 682017",
)
COMPANY_EMAIL = _get_secret("COMPANY_EMAIL", "advtnewage@gmail.com")
COMPANY_GSTIN = _get_secret("COMPANY_GSTIN", "32AAOFN6860F1Z4")
COMPANY_PAN = _get_secret("COMPANY_PAN", "AAOFN6860F")
BANK_NAME = _get_secret("BANK_NAME", "Federal Bank - Ernakulam/Kaloor Branch")
BANK_ACC_NAME = _get_secret("BANK_ACC_NAME", "NEW AGE NEWS")
BANK_ACC_NO = _get_secret("BANK_ACC_NO", "14210200014115")
BANK_IFSC = _get_secret("BANK_IFSC", "FDRL0001421")

DEFAULT_CATEGORIES = [
    "Economy", "Corporate", "Finance", "Stock Market", "Startup",
    "Technology", "Automobile", "News", "Global", "Regional",
    "Launchpad", "Opinion", "Stories", "Entertainment", "Lifestyle",
    "Health", "Agriculture", "Sports",
]

DEFAULT_TAGS = [
    "General Stock Market News & Updates", "IPO News, Forecast & Analysis",
    "Regulatory Updates", "Trading Tips, Analysis etc", "Market Learning Stories",
    "Global Market News", "Daily Pre & Post Market Analysis Report",
    "Crypto currency News Updates", "Comments by Market Experts",
    "Big Shark Portfolios", "Daily Trending Stocks", "Corporate Actions",
    "Company Results", "Startups News", "Mutual Funds", "Insurance",
    "Company Mergers & Acquisition News", "Corporate Investment News",
    "Company & Business Growth Stories", "Comments by Corporate Key Persons",
    "Global Business News",
]

_RAW_WEBSITES = [
    "https://www.manoramaonline.com/automobile.html",
    "https://www.manoramaonline.com/business.html",
    "https://www.manoramaonline.com/technology.html",
    "https://www.asianetnews.com/money",
    "https://www.asianetnews.com/technology",
    "https://www.asianetnews.com/automobile",
    "https://www.mathrubhumi.com/",
    "https://www.mathrubhumi.com/money",
    "https://www.expresskerala.com/news/sports",
    "https://www.expresskerala.com/news/auto",
    "https://www.expresskerala.com/news/technology",
    "https://www.expresskerala.com/news/business",
    "https://www.twentyfournews.com/business#",
    "https://www.deepika.com/business",
    "https://www.keralakaumudi.com/news-360/business",
    "https://www.madhyamam.com/business",
    "https://malayalam.news18.com/money/",
    "https://www.etvbharat.com/ml/!business",
    "https://www.mediaoneonline.com/business",
    "https://www.reporterlive.com/business-news",
    "https://www.reporterlive.com/business-news/money-news",
    "https://www.reporterlive.com/business-news/economy-news",
    "https://www.reporterlive.com/business-news/finance",
    "https://www.manoramanews.com/business.html",
    "https://www.myfinpoint.com/",
    "https://dhanamonline.com/",
    "https://www.samakalikamalayalam.com/business-news",
    "https://www.mathrubhumi.com/money/economy",
    "https://www.mathrubhumi.com/money/personal-finance",
    "https://www.mathrubhumi.com/money/mutual-fund",
    "https://www.mathrubhumi.com/money/stock-market",
    "https://www.mathrubhumi.com/money/news",
    "https://www.twentyfournews.com/business",
    "https://www.madhyamam.com/business/personal-finance",
    "https://www.madhyamam.com/business/corporates",
    "https://www.madhyamam.com/business/banking",
    "https://www.madhyamam.com/business/finance",
    "https://www.madhyamam.com/business/market",
    "https://www.madhyamam.com/business/biz-news",
    "https://www.reporterlive.com/business-news#",
    "https://www.manoramanews.com/business/personal-finance.html",
    "https://www.manoramanews.com/business/economy.html",
    "https://www.manoramanews.com/business/latest.html",
    "https://dhanamonline.com/investment",
    "https://dhanamonline.com/news-views",
    "https://dhanamonline.com/collection/latest-stories",
]

DEFAULT_WEBSITES = list(dict.fromkeys(_RAW_WEBSITES))