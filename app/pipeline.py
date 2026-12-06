import json
import psycopg
from psycopg.rows import dict_row
from app.config import settings
from app.scoring import score_vacancy
from app.sources.fixture import FixtureSource
from app.sources.superjob import SuperJobSource

REGISTRY = {"fixture": FixtureSource, "superjob": SuperJobSource}

def run_pipeline() -> dict:
    resume = open(settings.resume_path, encoding="utf-8").read()
    sources = [REGISTRY[s]() for s in settings.sources.split(",")]
    fetched = [v for src in sources for v in src.search()]
    with psycopg.connect(settings.database_url) as conn:
        seen = {r[0] for r in conn.execute("SELECT id FROM vacancies")}
        fresh = [v for v in fetched if f"{v.source}:{v.id}" not in seen]
        scored = []
        for v in fresh:
            s = score_vacancy(resume, f"{v.title}\n{v.description}")
            conn.execute("""
                INSERT INTO vacancies (id,title,employer,url,salary_from,salary_to,currency,
                    description,published_at,score,verdict,matched_skills,gaps,red_flags,summary)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (id) DO NOTHING""",
                (f"{v.source}:{v.id}", v.title, v.company, v.url, v.salary_from, v.salary_to,
                v.currency, v.description, v.published_at, s.score, s.verdict,
                json.dumps(s.matched_skills), json.dumps(s.gaps), json.dumps(s.red_flags), s.summary))
            scored.append({"id": f"{v.source}:{v.id}", "source": v.source, "title": v.title, 
                           "url": v.url, "salary_from": v.salary_from, "salary_to": v.salary_to,
                           "currency": v.currency, **s.model_dump()})
            conn.commit()
        scored.sort(key=lambda x: x["score"], reverse=True)
        return{"fetched": len(fetched), "new": len(fresh), "top": scored[:5]}

def get_digest(limit: int = 5) -> list[dict]:
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        return conn.execute(
            "SELECT id, title, employer AS company, url, salary_from, salary_to, "
            "currency, score, verdict, summary FROM vacancies "
            "WHERE id NOT LIKE 'fixture:%%' AND id NOT IN (SELECT vacancy_id FROM feedback) "
            "ORDER BY score DESC LIMIT %s", (limit,)).fetchall()

def save_feedback(vacancy_id: str, signal: str) -> None:
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("INSERT INTO feedback (vacancy_id, signal) VALUES (%s, %s)",
                     (vacancy_id, signal))
        conn.commit()