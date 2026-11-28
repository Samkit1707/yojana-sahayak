"""Build data/test.jsonl, the fixed held-out test set (100 questions, v2 = harder).

The test set is NEVER uploaded to Adaption and never mixed into the seed.
Checks:
  * exactly 100 questions, at least 50 multi-part (2+ parts asked), 3-5 key facts each
  * every key fact is answerable: at least one accepted spelling appears in a
    seed response for the same scheme (otherwise retrieval can't help)
  * leakage report: highest word-overlap (Jaccard) between each test question
    and any seed instruction; exact matches fail the build

Usage:
  uv run python scripts/build_test.py                       # dev set: data/test.jsonl (100)
  uv run python scripts/build_test.py --v2                  # fresh set: data/test_v2.jsonl (60)
The --v2 build also fails if any question is similar (word Jaccard >= 0.5) to a
dev-set question or to any instruction in seed / run1 / run2 / pass2 / FINAL.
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
# yes/no verdicts in scenario questions are judged facts, not text that must be in the seed
YES_NO = {"हाँ", "नहीं", "yes", "no", "not"}


def norm(text: str) -> str:
    """Lowercase, Devanagari digits -> ASCII, drop thousands separators."""
    text = text.translate(DEV).lower()
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def words(text: str) -> set[str]:
    return set(re.findall(r"[\wऀ-ॿ]+", norm(text)))


OTHER_TEXTS = ["data/test.jsonl", "data/seed.jsonl", "data/improved_run1.jsonl",
               "data/improved_run2.jsonl", "data/improved_pass2.jsonl", "data/final.jsonl"]


def other_questions() -> list[tuple[str, set[str]]]:
    out = []
    for f in OTHER_TEXTS:
        for r in map(json.loads, (ROOT / f).open()):
            for key in ("question", "instruction", "enhanced_prompt"):
                if isinstance(r.get(key), str):
                    out.append((f"{Path(f).name}:{r.get('id')}:{key}", words(r[key])))
    return out


def main() -> int:
    v2 = "--v2" in sys.argv
    global SRC, OUT
    if v2:
        SRC, OUT = ROOT / "data" / "src" / "test_v2.psv", ROOT / "data" / "test_v2.jsonl"
    n_expected, min_multi = (60, 30) if v2 else (100, 50)
    others = other_questions() if v2 else []
    seed = [json.loads(l) for l in SEED.open()]
    by_scheme: dict[str, str] = {}
    for r in seed:
        by_scheme[r["scheme_id"]] = by_scheme.get(r["scheme_id"], "") + " " + norm(r["response"])
    seed_q = [(r["id"], words(r["instruction"]), norm(r["instruction"])) for r in seed]

    items, errors = [], []
    for n, line in enumerate(SRC.open(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        sids, lang, kind, parts, q, facts = [p.strip() for p in line.split(" | ")]
        schemes = [x.strip() for x in sids.split(",")]
        parts = [x.strip() for x in parts.split(";")]
        key_facts = [[alt.strip() for alt in f.split("/")] for f in facts.split(";")]
        if not 3 <= len(key_facts) <= 5:
            errors.append(f"line {n}: {len(key_facts)} key facts (need 3-5)")
        if any(x not in by_scheme for x in schemes):
            errors.append(f"line {n}: scheme {schemes} has no seed rows")
            continue
        pool = " ".join(by_scheme[x] for x in schemes)
        for alts in key_facts:
            if not any(norm(a) in pool for a in alts) and not set(alts) & YES_NO:
                errors.append(f"line {n}: key fact {alts} not in any {schemes} seed response")
        qw = words(q)
        best = max(seed_q, key=lambda s: len(qw & s[1]) / max(1, len(qw | s[1])))
        overlap = len(qw & best[1]) / max(1, len(qw | best[1]))
        if norm(q) == best[2]:
            errors.append(f"line {n}: identical to seed {best[0]}")
        if v2:
            near = max(others, key=lambda o: len(qw & o[1]) / max(1, len(qw | o[1])))
            sim = len(qw & near[1]) / max(1, len(qw | near[1]))
            if sim >= 0.5:
                errors.append(f"line {n}: too similar ({sim:.2f}) to {near[0]}")
            overlap = max(overlap, sim)
        items.append({"id": f"{'v' if v2 else 't'}{len(items) + 1:03d}", "scheme_id": schemes[0], "schemes": schemes,
                      "lang": lang, "kind": kind, "aspect": kind, "parts": parts,
                      "question": q, "key_facts": key_facts,
                      "nearest_seed": best[0], "nearest_seed_overlap": round(overlap, 2)})

    if len(items) != n_expected:
        errors.append(f"expected {n_expected} test questions, got {len(items)}")
    multi = sum(len(i["parts"]) >= 2 for i in items)
    if multi < min_multi:
        errors.append(f"only {multi} multi-part questions (need {min_multi}+)")
    if errors:
        print("\n".join(errors))
        print(f"FAILED: {len(errors)} problems")
        return 1
    OUT.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    ov = sorted(i["nearest_seed_overlap"] for i in items)
    kinds = {k: sum(i["kind"] == k for i in items) for k in ("multi", "compare", "scenario", "colloquial", "single")}
    print(f"multi-part: {multi}; kinds: {kinds}; key facts per question: "
          f"{min(len(i['key_facts']) for i in items)}-{max(len(i['key_facts']) for i in items)}")
    print(f"wrote {len(items)} test questions; langs="
          f"{ {l: sum(i['lang'] == l for i in items) for l in ('hi', 'en')} }; "
          f"word overlap with nearest other question: median {ov[len(ov) // 2]}, max {ov[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
