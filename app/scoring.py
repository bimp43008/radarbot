import json 
import re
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
    verdict: Literal["apply", "maybe", "skip"]

def _clean_json(text: str) -> str:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start != -1 and end > start else text

SYSTEM = """Ты строгий рекрутер. Оцени соответствие кандидата требованиям вакансии.
score: 85-100 - базовые требования выполнены, грейд и формат подходят (apply);
60-84 - частичное соответствие, стоит посмотреть (maybe);
0-59 - не тот профиль/грейд или завышенные требования (skip).
Различай «требования к кандидату» и «стек команды/задачи»: незнакомый стек команды
(Airflow, Hadoop, Trino, Spark и т.п.) не является пробелом, если базовые требования выполнены.
Отсутствие коммерческого опыта для стажёрской позиции — не пробел; требования 3+ лет
коммерческого опыта для стажировки считай завышенными и снижай score.
Условия работы и стоп-факторы НЕ влияют на score.
red_flags - только жесткие стоп-факторы: неоплачиваемая стажировка, продажи под видом IT, платное обучение.
Не выдумывай опыт, которого нет в резюме. Мягкие сомнения пиши в gaps.
Учитывай город и формат работы из резюме; несовпадение формата — в gaps, не в red_flags.
Обязательная работа в другой стране без удалёнки и без релокационной поддержки — жёсткий стоп-фактор: red_flags.
Только явные формулировки; если условия неясны — пиши в gaps, не в red_flags.
Профиль вне разработки/ML/данных (HR, логистика, продажи, финансы, право, QA) — 0-59 даже при совпадении Python/SQL.
Грейды middle/senior/lead — 0-59 для стажёрского резюме.
Data engineering и аналитика данных — смежные dev-профили: оценивай по базовым требованиям (Python/SQL/БД), а не по незнакомому стеку команды."""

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
    fit = FitAssessment.model_validate_json(_clean_json(resp.choices[0].message.content))
    return VacancyScore(**fit.model_dump(), verdict=decide_verdict(fit.score, fit.red_flags))