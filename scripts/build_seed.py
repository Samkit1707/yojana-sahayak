"""Build data/seed.jsonl from the hand-written fact files in data/src/.

Every row is one fact, traced to a Wikipedia revision (CC BY-SA 4.0) or, for
"portal" rows, to the official scheme website address.

Checks (the build fails if any check fails):
  * scheme id and source article exist in data/raw/wikipedia.jsonl
  * number grounding: every number in a response appears in the cited
    source article (English digits, Devanagari digits or English/Hindi number words), except inside URLs
  * no duplicate instructions
  * no instruction from data/test.jsonl appears in the seed (test isolation)

Usage: uv run python scripts/build_seed.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "wikipedia.jsonl"
SRC = sorted((ROOT / "data" / "src").glob("facts_*.psv"))
OUT = ROOT / "data" / "seed.jsonl"
TEST = ROOT / "data" / "test.jsonl"

DEV = str.maketrans("०१२३४५६७८९", "0123456789")
URL = re.compile(r"(https?://\S+|\b[\w.-]+\.(?:gov|nic|org)\.in\S*|\b\w+\.in\b)")
NUM = re.compile(r"\d+(?:\.\d+)?")


WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
WORDS.update({"एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
              "छह": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10", "चौदह": "14"})
WORD = re.compile(r"(?<![\w\u0900-\u097F])(" + "|".join(WORDS) + r")(?![\w\u0900-\u097F])", re.I)


def numbers(text: str) -> set[str]:
    text = URL.sub(" ", text.translate(DEV)).replace(",", "")
    text = WORD.sub(lambda m: WORDS[m.group(1).lower()], text)
    return set(NUM.findall(text))


def norm_q(q: str) -> str:
    return re.sub(r"[\s?।.,!]+", " ", q.lower()).strip()


def main() -> int:
    raw = {json.loads(l)["scheme_id"]: json.loads(l) for l in RAW.open()}
    rows, errors, seen = [], [], set()
    for f in SRC:
        for n, line in enumerate(f.open(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.rstrip("\n").split(" | ")]
            if len(parts) != 6:
                errors.append(f"{f.name}:{n}: expected 6 fields, got {len(parts)}")
                continue
            sid, ftype, lang, src, q, a = parts
            where = f"{f.name}:{n}"
            if sid not in raw:
                errors.append(f"{where}: unknown scheme {sid}")
                continue
            s = raw[sid]
            if src in ("en", "hi"):
                art = s[src]
                if not art:
                    errors.append(f"{where}: no {src} article for {sid}")
                    continue
                pool = numbers(art["text"])  # only the cited article
                missing = sorted(numbers(a) - pool)
                if missing:
                    errors.append(f"{where}: numbers not in source: {missing}")
                source = {"type": "wikipedia", "lang": src, "title": art["title"],
                          "revision": art["revid"], "url": art["permalink"],
                          "licence": "CC BY-SA 4.0"}
            elif src == "portal":
                source = {"type": "official_portal", "url": s["official_portal"]}
            else:
                errors.append(f"{where}: bad src {src}")
                continue
            key = norm_q(q)
            if key in seen:
                errors.append(f"{where}: duplicate instruction")
            seen.add(key)
            rows.append({
                "id": f"{sid}-{len([r for r in rows if r['scheme_id'] == sid]) + 1:02d}",
                "scheme_id": sid, "fact_type": ftype, "lang": lang,
                "instruction": q, "response": a,
                "official_portal": s["official_portal"], "source": source,
            })

    test_files = [f for f in (TEST, TEST.with_name("test_v2.jsonl")) if f.exists()]
    if test_files:
        test_q = {norm_q(json.loads(l)["question"]) for f in test_files for l in f.open()}
        leaked = [r["id"] for r in rows if norm_q(r["instruction"]) in test_q]
        if leaked:
            errors.append(f"test questions found in seed: {leaked}")

    if errors:
        print("\n".join(errors))
        print(f"FAILED: {len(errors)} problems")
        return 1
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    langs = {l: sum(r["lang"] == l for r in rows) for l in ("hi", "en")}
    types = {}
    for r in rows:
        types[r["fact_type"]] = types.get(r["fact_type"], 0) + 1
    print(f"wrote {len(rows)} rows, {len({r["scheme_id"] for r in rows})} schemes, langs={langs}, types={types}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
