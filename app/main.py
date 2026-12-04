from typing import Literal
from fastapi import FastAPI
from pydantic import BaseModel
from app import pipeline

app = FastAPI(title="radarbot")

@app.post("/run")
def run():
    return pipeline.run_pipeline()

@app.get("/digest")
def digest(limit: int = 5):
    return {"top": pipeline.get_digest(limit)}

class FeedbackIn(BaseModel):
    vacancy_id: str
    signal: Literal["up", "down"]

@app.post("/feedback")
def feedback(f: FeedbackIn):
    pipeline.save_feedback(f.vacancy_id, f.signal)
    return {"ok": True}