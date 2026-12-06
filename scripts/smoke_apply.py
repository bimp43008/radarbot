from app.config import settings
from app.scoring import score_vacancy

resume = open(settings.resume_path, encoding="utf-8").read()
vacancy = """Стажёр Python-разработчик (удалённо)
Требования: базовый Python, SQL, Git; pet-проекты приветствуются;
коммерческий опыт не требуется; студенты 1-2 курса; удалённый формат.
Задачи: парсеры, API-интеграции, автоматизация отчётности."""
s = score_vacancy(resume, vacancy)
print(s.model_dump_json(indent=2))
assert s.verdict == "apply", "positive control провален: модель не говорит apply на идеальном совпадении"