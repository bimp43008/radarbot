import time 
from datetime import datetime, timezone
import httpx
from app.config import settings
from app.sources.base import Vacancy

BASE = "https://api.superjob.ru/2.0"

class SuperJobSource:
    name = "superjob"

    def search(self) -> list[Vacancy]:
        if not settings.sj_secret_key:
            raise RuntimeError("SJ_SECRET_KEY не задан — зарегистрируй приложение на api.superjob.ru")
        cutoff = time.time() - settings.sj_days * 86400
        out, seen = [], set()
        for kw in settings.sj_keyword.split(","):
            r = httpx.get(
                f"{BASE}/vacancies/",
                headers={"X-Api-App-Id": settings.sj_secret_key},
                params={"keyword": kw.strip(), "count": settings.sj_limit, "page": 0,
                        "order_field": "date_published", "order_direction": "desc", "published": 1},
                timeout=20,
            )
            r.raise_for_status()
            for o in r.json().get("objects", []):
                ts = o.get("date_published") or 0
                if ts < cutoff or o["id"] in seen:
                    continue
                if not (o.get("candidat") or "").strip():
                    continue
                seen.add(o["id"])
                out.append(Vacancy(
                    source=self.name, id=str(o["id"]),
                    title=o.get("profession") or "", company=o.get("firm_name"),
                    url=o.get("link"), region=(o.get("town") or {}).get("title"),
                    salary_from=o.get("payment_from") or None, salary_to=o.get("payment_to") or None,
                    published_at=datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None,
                    description=o.get("candidat") or "",
                    currency={"rub": "RUR", "usd": "USD", "eur": "EUR"}.get(
                    o.get("currency"), o.get("currency") or "RUR"),
                ))
        return out