import json
from pathlib import Path

raw = [json.loads(l) for l in open("eval/raw_dump.jsonl", encoding="utf-8") if l.strip()]

old = {}
p = Path("eval/dataset.jsonl")
if p.exists():
    old = {json.loads(l)["id"]: json.loads(l)["label"]
           for l in p.read_text(encoding="utf-8").splitlines() if l.strip()}

out = []
for i, r in enumerate(raw, 1):
    if r["id"] in old:                      # уже размечено — не спрашиваем
        out.append({**r, "label": old[r["id"]]})
        continue
    title, _, desc = r["text"].partition("\n")
    print("\n" + "=" * 70)
    print(f"[{i}/{len(raw)}] {r['id']}  |  {title}")
    print("-" * 70)
    print(desc[:4000])
    print("-" * 70)
    while True:
        lab = input("твой вердикт (apply/maybe/skip): ").strip().lower()
        if lab in ("apply", "maybe", "skip"):
            break
    out.append({**r, "label": lab})

p.write_text("\n".join(json.dumps(o, ensure_ascii=False) for o in out), encoding="utf-8")
print("saved:", len(out), "| new labels:", len(out) - len(old))