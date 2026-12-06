import json
from pathlib import Path

RAW = Path("eval/raw_dump.jsonl")
DS = Path("eval/dataset.jsonl")


def load_rows(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def save(rows: list[dict]) -> None:
    DS.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in rows),
                  encoding="utf-8")


def main() -> None:
    raw = load_rows(RAW)
    old = {r["id"]: r["label"] for r in load_rows(DS)}
    out = [{**r, "label": old[r["id"]]} for r in raw if r["id"] in old]
    new = 0
    for i, r in enumerate(raw, 1):
        if r["id"] in old:
            continue
        title, _, desc = r["text"].partition("\n")
        print("\n" + "=" * 70)
        print(f"[{i}/{len(raw)}] {r['id']}  |  {title}")
        print("=" * 70)
        print(desc[:4000])
        print("=" * 70)
        while True:
            lab = input("твой вердикт (apply/maybe/skip, q=выход): ").strip().lower()
            if lab in ("apply", "maybe", "skip", "q"):
                break
        if lab == "q":
            break
        out.append({**r, "label": lab})
        new += 1
        save(out)
    save(out)
    print("saved:", len(out), "| new labels:", new)


if __name__ == "__main__":
    main()