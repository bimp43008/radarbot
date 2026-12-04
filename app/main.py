import json
from fastapi import FastAPI
import psycopg
from app.config import settings
from app.scoring import score_vacancy
from app.sources.fixture import FixtureSource
from app.sources.superjob import SuperJobSource

REGISTRY = {"fixture": FixtureSource, "superjob": SuperJobSource}

app = FastAPI(title="radarbot")

@app.post("/run")
def run():
    sources = [REGISTRY[n.strip()]() for n in settings.sources.split(",")]
    resume = open(settings.resume_path, encoding="utf-8").read()

    with psycopg.connect(settings.database_url) as conn:
        fetched = [v for src in sources for v in src.search()]

        keys = [f"{v.source}:{v.id}" for v in fetched]
        rows = conn.execute("SELECT id FROM vacancies WHERE id = ANY(%s)", (keys,)).fetchall()
        existing = {r[0] for r in rows}
        fresh = [v for v in fetched if f"{v.source}:{v.id}" not in existing]

        scored = []
        for v in fresh:
            s = score_vacancy(resume, f"{v.title}\n{v.description}")
            conn.execute("""
                INSERT INTO vacancies (id,title,employer,url,salary_from,salary_to,currency,
                    description,published_at,score,verdict,matched_skills,gaps,red_flags,summary)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (id) DO NOTHING""",
                (f"{v.source}:{v.id}", v.title, v.company, v.url, v.salary_from, v.salary_to, v.currency,
                 v.description, v.published_at, s.score, s.verdict,
                 json.dumps(s.matched_skills), json.dumps(s.gaps), json.dumps(s.red_flags), s.summary))
            scored.append({"id": v.id, "source": v.source, "title": v.title, "url": v.url,
                           "salary_from": v.salary_from, "salary_to": v.salary_to, **s.model_dump()})
        conn.commit()

    scored.sort(key=lambda x: x["score"], reverse=True)
    return {"fetched": len(fetched), "new": len(fresh), "top": scored[:5]}