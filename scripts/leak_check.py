"""Leak check: no dev (data/test.jsonl) or frozen test (data/test_v2.jsonl) question may
appear in any training / knowledge-base dataset.

  uv run python scripts/leak_check.py data/seed.jsonl data/final_claimgate.jsonl ...

Three checks, every dataset row against every one of the 160 test questions
(rules fixed in METHOD.md, "Phase 0"; the 6 decontaminated dev
questions in data/dev_excluded.json are skipped, leaving 94 dev + 60 test = 154):

  exact    normalised test question == normalised row question, or the normalised
           test question appears inside the row's question or answer text
  fuzzy    word Jaccard(test question, row question) >= 0.6
  fact     same scheme AND an aspect in common AND the row's question contains every
           number of the test question (test questions with no number are skipped)
           AND word Jaccard >= 0.3, i.e. the same question with the same figures

"Row question" means every question-like field of the row: instruction, question,
adaption_prompt, enhanced_prompt. Exit code 1 if any leak is found (pipelines stop).
Writes results/leak_check.json.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_seed import numbers  # noqa: E402

DEV = str.maketrans("०१२३४५६७८९", "0123456789")
FUZZY, FACT_MIN = 0.6, 0.3
TESTS = ("data/test.jsonl", "data/test_v2.jsonl")
Q_KEYS = ("instruction", "question", "adaption_prompt", "enhanced_prompt", "prompt")
A_KEYS = ("response", "answer", "enhanced_completion", "completion")

ASPECTS = {
    "eligibility": ["पात्र", "कौन", "उम्र", "आयु", "eligible", "who can", "age", "qualify", "मिलेगा क्या",
                    "ले सकत", "मिल सकत", "जुड़ सकत", "can i", "can my", "if i", "अगर"],
    "benefit": ["कितना", "कितनी", "कितने", "राशि", "लाभ", "रुपये", "बीमा", "पेंशन", "how much", "amount",
                "benefit", "cover", "premium", "प्रीमियम", "ब्याज", "interest", "किस्त"],
    "documents": ["दस्तावेज", "कागज", "डॉक्यूमेंट", "document", "papers", "id proof", "आधार", "aadhaar"],
    "apply": ["आवेदन", "कैसे", "कहाँ", "कहां", "apply", "how do", "where", "register", "पंजीकरण", "खुलवा",
              "वेबसाइट", "website", "portal"],
    "helpline": ["हेल्पलाइन", "helpline", "toll", "टोल", "फ़ोन", "फोन", "call"],
    "deadline": ["अंतिम तारीख", "last date", "deadline", "कब तक", "by when", "तारीख"],
}


def norm(t: str) -> str:
    t = t.translate(DEV).lower()
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    return re.sub(r"[^\wऀ-ॿ]+", " ", t).strip()


def words(t: str) -> set[str]:
    return set(norm(t).split())


def jac(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(1, len(a | b))


def aspects(text: str) -> set[str]:
    t = text.lower()
    return {a for a, kws in ASPECTS.items() if any(k in t for k in kws)}


EXCLUDED = set(json.loads((ROOT / "data" / "dev_excluded.json").read_text())["excluded_dev_ids"])


def load_tests() -> list[dict]:
    out = []
    for f in TESTS:
        for it in map(json.loads, (ROOT / f).open()):
            if f == "data/test.jsonl" and it["id"] in EXCLUDED:
                continue  # decontaminated dev questions (data/dev_excluded.json)
            q = it["question"]
            out.append({"id": it["id"], "set": Path(f).stem, "q": q, "nq": norm(q), "w": words(q),
                        "schemes": set(it.get("schemes") or [it["scheme_id"]]),
                        "aspects": aspects(q + " " + " ".join(it.get("parts", []))),
                        "nums": numbers(q)})
    return out


def row_leaks(r: dict, tests: list[dict]) -> tuple[list[dict], float]:
    """All leak hits for one dataset row, and the highest Jaccard seen."""
    qs = [r[k] for k in Q_KEYS if isinstance(r.get(k), str) and r[k].strip()]
    ans = " ".join(r[k] for k in A_KEYS if isinstance(r.get(k), str))
    full = norm(" ".join(qs) + " " + ans)
    r_asp = aspects(" ".join(qs)) | ({r["fact_type"]} if r.get("fact_type") else set())
    q_nums = set().union(*(numbers(q) for q in qs)) if qs else set()
    out, max_j = [], 0.0
    for t in tests:
        hit = None
        if any(norm(q) == t["nq"] for q in qs) or (len(t["nq"]) > 25 and t["nq"] in full):
            hit = ("exact", 1.0)
        else:
            j = max((jac(words(q), t["w"]) for q in qs), default=0.0)
            max_j = max(max_j, j)
            if j >= FUZZY:
                hit = ("fuzzy", j)
            elif (j >= FACT_MIN and t["nums"] and r.get("scheme_id") in t["schemes"]
                  and r_asp & t["aspects"] and t["nums"] <= q_nums):
                hit = ("fact", j)
        if hit:
            out.append({"row": r.get("id"), "test": t["id"], "set": t["set"], "check": hit[0],
                        "jaccard": round(hit[1], 3), "row_question": qs[0][:160] if qs else "",
                        "test_question": t["q"][:160]})
    return out, max_j


def check_file(path: Path, tests: list[dict]) -> dict:
    rows = [json.loads(l) for l in path.open() if l.strip()]
    leaks, max_j = [], 0.0
    for r in rows:
        hits, j = row_leaks(r, tests)
        leaks += hits
        max_j = max(max_j, j)
    by = {c: sum(l["check"] == c for l in leaks) for c in ("exact", "fuzzy", "fact")}
    return {"file": str(path.relative_to(ROOT)), "rows": len(rows), "leaks": len(leaks), "by_check": by,
            "max_jaccard_seen": round(max_j, 3), "examples": leaks[:20]}


def main(paths: list[str]) -> int:
    tests = load_tests()
    report = {"test_questions": len(tests), "thresholds": {"fuzzy": FUZZY, "fact_min_jaccard": FACT_MIN},
              "files": [check_file(ROOT / p if not Path(p).is_absolute() else Path(p), tests) for p in paths]}
    out = ROOT / "results" / "leak_check.json"
    old = json.loads(out.read_text()) if out.exists() else {"files": []}
    done = {f["file"] for f in report["files"]}
    report["files"] = [f for f in old.get("files", []) if f["file"] not in done] + report["files"]
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    total = 0
    for f in report["files"]:
        if f["file"] in done:
            total += f["leaks"]
            print(f"{f['file']}: {f['rows']} rows, leaks={f['leaks']} {f['by_check']}, max Jaccard {f['max_jaccard_seen']}")
    print("LEAK CHECK", "FAILED" if total else "PASSED", f"({total} leaks)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
