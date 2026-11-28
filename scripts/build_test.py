"""Build data/test.jsonl, the fixed held-out test set (100 questions).

The test set is NEVER uploaded to Adaption and never mixed into the seed.
Checks:
  * exactly 100 questions
  * every key fact is answerable: at least one accepted spelling appears in a
    seed response for the same scheme (otherwise retrieval can't help)
  * leakage report: highest word-overlap (Jaccard) between each test question
    and any seed instruction; exact matches fail the build

Usage: uv run python scripts/build_test.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "src" / "test.psv"
SEED = ROOT / "data" / "seed.jsonl"
OUT = ROOT / "data" / "test.jsonl"
DEV = str.maketrans("०१२३४५६७८९", "0123456789")


def norm(text: str) -> str:
    """Lowercase, Devanagari digits -> ASCII, drop thousands separators."""
    text = text.translate(DEV).lower()
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def words(text: str) -> set[str]:
    return set(re.findall(r"[\wऀ-ॿ]+", norm(text)))


def main() -> int:
    seed = [json.loads(l) for l in SEED.open()]
    by_scheme: dict[str, str] = {}
    for r in seed:
        by_scheme[r["scheme_id"]] = by_scheme.get(r["scheme_id"], "") + " " + norm(r["response"])
    seed_q = [(r["id"], words(r["instruction"]), norm(r["instruction"])) for r in seed]

    items, errors = [], []
    for n, line in enumerate(SRC.open(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        sid, lang, aspect, q, facts = [p.strip() for p in line.split(" | ")]
        key_facts = [[alt.strip() for alt in f.split("/")] for f in facts.split(";")]
        if sid not in by_scheme:
            errors.append(f"line {n}: scheme {sid} has no seed rows")
            continue
        for alts in key_facts:
            if not any(norm(a) in by_scheme[sid] for a in alts):
                errors.append(f"line {n}: key fact {alts} not in any {sid} seed response")
        qw = words(q)
        best = max(seed_q, key=lambda s: len(qw & s[1]) / max(1, len(qw | s[1])))
        overlap = len(qw & best[1]) / max(1, len(qw | best[1]))
        if norm(q) == best[2]:
            errors.append(f"line {n}: identical to seed {best[0]}")
        items.append({"id": f"t{len(items) + 1:03d}", "scheme_id": sid, "lang": lang,
                      "aspect": aspect, "question": q, "key_facts": key_facts,
                      "nearest_seed": best[0], "nearest_seed_overlap": round(overlap, 2)})

    if len(items) != 100:
        errors.append(f"expected 100 test questions, got {len(items)}")
    if errors:
        print("\n".join(errors))
        print(f"FAILED: {len(errors)} problems")
        return 1
    OUT.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    ov = sorted(i["nearest_seed_overlap"] for i in items)
    print(f"wrote {len(items)} test questions; langs="
          f"{ {l: sum(i['lang'] == l for i in items) for l in ('hi', 'en')} }; "
          f"word overlap with nearest seed question: median {ov[50]}, max {ov[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
