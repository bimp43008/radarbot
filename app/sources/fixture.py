import json
from app.config import settings
from app.sources.base import Vacancy

class FixtureSource:
    name = "fixture"

    def search(self) -> list[Vacancy]:
        raw = json.loads(open(settings.fixture_path, encoding="utf-8").read())
        return [Vacancy(source=self.name, **item) for item in raw]