import json
import sqlite3
import config
from google import genai
import numpy as np

client = genai.Client(api_key=config.GEMINI_API_KEY)


def get_embedding(text):
  """വാർത്തയുടെ ആശയം അടിസ്ഥാനമാക്കിയുള്ള വെക്റ്റർ നിർമ്മിക്കുന്നു"""
  try:
    response = client.models.embed_content(
        model="text-embedding-004", contents=text[:2500]
    )
    return response.embedding.values
  except:
    return None


def cosine_similarity(a, b):
  a, b = np.array(a), np.array(b)
  return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


class NewsArchive:

  def __init__(self, db_path="archive.db"):
    self.conn = sqlite3.connect(db_path, check_same_thread=False)
    self.create_table()

  def create_table(self):
    cursor = self.conn.cursor()
    cursor.execute("""
            CREATE TABLE IF NOT EXISTS archive (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT,
                headline TEXT,
                embedding TEXT
            )
        """)
    self.conn.commit()

  def is_duplicate(self, embedding, threshold=0.82):
    if embedding is None:
      return False
    cursor = self.conn.cursor()
    cursor.execute(
        "SELECT headline, embedding FROM archive ORDER BY id DESC LIMIT 500"
    )
    rows = cursor.fetchall()
    for _, emb_str in rows:
      past_emb = json.loads(emb_str)
      if cosine_similarity(embedding, past_emb) >= threshold:
        return True
    return False

  def add(self, date_str, headline, embedding):
    if embedding is None:
      return
    cursor = self.conn.cursor()
    cursor.execute(
        "INSERT INTO archive (date, headline, embedding) VALUES (?, ?, ?)",
        (date_str, headline, json.dumps(embedding)),
    )
    self.conn.commit()


def process_deduplication(news_list, archive):
  unique_pool = []
  for item in news_list:
    text = f"{item['headline']} {item['body']}"
    emb = get_embedding(text)
    item["embedding"] = emb

    # 1. ആർക്കൈവിലെ മുൻ വാർത്തകളുമായി താരതമ്യം ചെയ്യുന്നു
    if archive.is_duplicate(emb):
      continue

    # 2. ഇന്നത്തെ മറ്റ് വാർത്തകളുമായി ഒത്തുനോക്കുന്നു
    matched = False
    for existing in unique_pool:
      if (
          emb
          and existing["embedding"]
          and cosine_similarity(emb, existing["embedding"]) >= 0.82
      ):
        matched = True
        # കൂടുതൽ വിവരങ്ങളുള്ള വലിയ വാർത്ത നിലനിർത്തുന്നു
        if len(item["body"]) > len(existing["body"]):
          existing.update(item)
        break

    if not matched:
      unique_pool.append(item)

  return unique_pool