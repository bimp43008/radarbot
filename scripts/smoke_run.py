import json
from app.main import run
print(json.dumps(run(), ensure_ascii=False, indent=2))