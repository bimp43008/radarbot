import hashlib
import json
import psycopg
import redis
from app.config import settings
from psycopg.rows import dict_row
from openai import OpenAI

_cache = redis.Redis.from_url(settings.redis_url, decode_responses=True)
_client = OpenAI(
    api_key=settings.openai_api_key,
    base_url=settings.openai_base_url
)
_model = None

def _local_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(model_name="sentence-transformers/all-MiniLM-L6-v2")
    return _model


def chunk_resume(text: str, size: int = 700) -> list[str]:
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 2 > size:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks

def embed(texts: list[str]) -> list[list[float]]:
    keys = ["emb:" + hashlib.sha256(t.encode()).hexdigest() for t in texts]
    out: list = []
    missing: list[str] = []
    for t, k in zip(texts, keys):
        hit = _cache.get(k)
        if hit:
            out.append(json.loads(hit))
        else:
            out.append(None)
            missing.append(t)
    if missing:
        it = iter(list(map(float, v)) for v in _local_model().embed(missing))
        for i, v in enumerate(out):
            if v is None:
                vec = next(it)
                out[i] = vec
                _cache.set(keys[i], json.dumps(vec), ex=86400 * 30)
    return out

def index_resume() -> int:
    text = open(settings.resume_path, encoding="utf-8").read()
    chunks = chunk_resume(text)
    vecs = embed(chunks)
    with psycopg.connect(settings.database_url) as conn:
        conn.execute("DELETE FROM resume_chunks")
        for c, v in zip(chunks, vecs):
            conn.execute(
                "INSERT INTO resume_chunks (chunk_text, embedding) VALUES (%s, %s)",
                (c, json.dumps(v)))
        conn.commit()
    return len(chunks)

def retrieve(query: str, k: int = 4) -> list[str]:
    qv = embed([query])[0]
    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT chunk_text FROM resume_chunks ORDER BY embedding <=> %s::vector LIMIT %s",
            (json.dumps(qv), k)).fetchall()
    return [r[0] for r in rows]

def cover_letter(v: dict) -> str:
    chunks = retrieve(f"{v['title']}\n{v['description']}", k=4)
    experience = "\n\n---\n\n".join(chunks)
    resp = _client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.4,
        messages=[
            {"role": "system", "content": (
                "Ты используешь сопроводительные письма на стажировки. "
                "Используй ТОЛЬКО факты из блоков опыта кандидата ниже. "
                "Не выдумывай навыки, проекты и опыт: чего нет в блоках - не упоминай. "
                "Свяжи 2-3 конкретных факта кандидата с требованиями вакансии. "
                "Деловой тон, 120-180, русский язык, без воды и лести. "),
            },
            {"role": "user", "content" : (
                f"ВАКАНСИЯ: {v['title']} @ {v['employer']}\n{v['description']}\n\n"
                f"БЛОКИ ОПЫТА КАНДИДАТА:\n{experience}")},
        ],
    )
    return resp.choices[0].message.content

def letter_for(vacancy_id: str) -> str:
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:        
        v = conn.execute(
            "SELECT title, employer, description FROM vacancies WHERE id=%s",
            (vacancy_id,)).fetchone()
    if not v:
        return "Вакансия не найдена в базе."
    return cover_letter(v)