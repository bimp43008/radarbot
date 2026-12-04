import httpx
from app.config import settings
from app.sources.superjob import SuperJobSource, BASE

r = httpx.get(
    f"{BASE}/vacancies/",
    headers={"X-Api-App-Id": settings.sj_secret_key},
    params={"keyword": settings.sj_keyword, "count": 3}, timeout=20)
print("status:", r.status_code)
data = r.json()
print("total:", data.get("total"))
if data.get("objects"):
    print("keys:", sorted(data["objects"][0].keys()))
    print("currency sample:", data["objects"][0].get("currency"))
for v in SuperJobSource().search():
    print(v.id, "|", v.title, "|", v.company, "|", v.salary_from, v.salary_to, "| desc:", len(v.description))