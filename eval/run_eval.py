import json
from collections import Counter
from app.config import settings
from app.scoring import score_vacancy

resume = open(settings.resume_path, encoding="utf-8").read()
rows = [json.loads(l) for l in open("eval/dataset.jsonl", encoding="utf-8") if l.strip()]
labels = ["apply", "maybe", "skip"]
cm, details = Counter(), []

for r in rows:
    s = score_vacancy(resume, r["text"])
    cm[(r["label"], s.verdict)] += 1
    details.append({"id": r["id"], "label": r["label"], "pred": s.verdict, "score": s.score})
    print(r["id"], r["label"], "->", s.verdict, s.score)

print("\nconfusion (строки = твой label, столбцы = предсказание):")
print("        " + "  ".join(f"{p:>6}" for p in labels))
for l in labels:
    print(f"{l:>7} " + "  ".join(f"{cm[(l, p)]:>6}" for p in labels))

print("\nper-class P/R/F1:")
for t in labels:
    tp = cm[(t, t)]
    fp = sum(cm[(l, t)] for l in labels if l != t)
    fn = sum(cm[(t, p)] for p in labels if p != t)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    print(f"{t:>6}: P={p:.2f} R={r:.2f} F1={f1:.2f}")

json.dump({"confusion": {f"{l}->{p}": c for (l, p), c in cm.items()}, "details": details},
          open("eval/results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)