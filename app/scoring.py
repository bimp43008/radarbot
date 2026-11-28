import json 
from typing import Literal
from pydantic import BaseModel, Field
from openai import OpenAI
from app.config import settings

class FitAssessment(BaseModel):
    """Что оценивает модель: ТОЛЬКО соответствие стека и уровня."""
    score: int = Field(ge=0, le=100)
    matched_skills: list[str]
    gaps: list[str]
    red_flags: list[str]
    summary: str = Field(description="1-2 предложения, почему такая оценка")

class VacancyScore(FitAssessment):
    """Результат для пайплайна: fit + детерминированный вердикт."""
    verdict: Literal["apply", "meaybe", "skip"]


SYSTEM = """Ты строгий рекрутер. Оцени ТОЛЬКО соответствие стека и уровня кандидата требованиям вакансии.
score: 85-100 - стек и уровень совпадают; 60-84 - частично, стоит посмотреть;
0-59 - не тот профиль или завышенные требования для стажера.
Условия работы и стоп-факторы НЕ влияют на score.
red_flags - только жесткие стоп факторы: неоплачиваемая стажировка, продажи под видом IT, платное обучение.
Не выдумывай опыт, которого нет в резюме. Мягкие сомнения пиши в gaps."""

client = OpenAI(
    api_key=settings.openai_api_key,
    base_url= settings.openai_base_url
)

def decide_verdict(score: int, red_flags: list[str]) -> str:
    if red_flags:
        return "skip"
    if score >= 85:
        return "apply"
    if score >= 60:
        return "maybe"
    return "skip" 

def score_vacancy(resume: str, vacancy_text: str) -> VacancyScore:
    schema = json.dumps(FitAssessment.model_json_schema(), ensure_ascii=False)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM + "\n\nРЕЗЮМЕ:\n" + resume + "\n\nВерни JSON строго по схеме:\n" + schema},
            {"role": "user", "content": vacancy_text[:12000]}
        ],
    )
    fit = FitAssessment.model_validate_json(resp.choices[0].message.content)
    return VacancyScore(**fit.model_dump(), verdict=decide_verdict(fit.score, fit.red_flags))