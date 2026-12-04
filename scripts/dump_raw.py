import json
import psycopg
from app.config import settings

with psycopg.connect(settings.database_url) as conn:
    rows = conn.execute(
        "SELECT id, title, description FROM vacancies WHERE id LIKE 'superjob:%'"
    ).fetchall()

with open("eval/raw_dump.jsonl", "w", encoding="utf-8") as f:
    for vid, title, desc in rows:
        f.write(json.dumps({"id": vid, "text": f"{title}\n{desc}"}, ensure_ascii=False) + "\n")
print("saved:", len(rows))