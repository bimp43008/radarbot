from typing import Protocol
from pydantic import BaseModel

class Vacancy(BaseModel):
    source: str
    id: str
    title: str
    company: str | None = None
    url: str | None = None
    region: str | None = None
    salary_from: int | None = None
    salary_to: int | None = None
    published_at: str | None = None
    description: str = ""
    currency: str = "RUR"

class Source(Protocol):
    name: str
    def search(self) -> list[Vacancy]: ...