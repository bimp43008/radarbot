from app.scoring import score_vacancy

resume = open("resume.md", encoding="utf-8").read()
vacancy =  """Стажер Python-разработчик
Обязанности: интеграция с API, работа с PostgreSQL, парсеры.
Требования: Python, SQL, Git, аглийский язык на уровне чтения доков.
Условия: неоплачиваемая стажировка 3 месяца, possible трудоустройство."""

print(score_vacancy(resume, vacancy).model_dump_json(indent=2))