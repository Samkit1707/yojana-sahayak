"""Official facts (METHOD.md P1-6): propose one-fact rows from official pages, keep only verified ones.

  uv run python scripts/extract_official.py   # data/raw/official.jsonl -> data/official_facts.jsonl

Verification is done in code: the quote must occur in the page; every number in the answer
must occur in the quote; the question must name the scheme; the claim checker must find every
answer sentence supported by the quote; no leak; not a near-copy of a seed question.
Log: results/official_facts_log.jsonl
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import chat  # noqa: E402  (loads .env)
from build_seed import numbers  # noqa: E402
from claim_gate import check, split  # noqa: E402
from fact_gate import match_scheme  # noqa: E402
from leak_check import jac, load_tests, row_leaks, words  # noqa: E402

from adaption import Adaption  # noqa: E402

MODEL = "qwen3.5-397b"
PROMPT = """Below is text from an official Indian government web page about the scheme "{name}".
Find facts on the page that a rural first-time applicant needs, about THIS scheme only:
which DOCUMENTS are needed, HOW / WHERE TO APPLY, who is ELIGIBLE, and the BENEFIT.
Prefer documents and how-to-apply facts. Give at most 6 facts; skip menus, news and general text.

For each fact return:
- "aspect": one of documents, apply, eligibility, benefit
- "quote": the exact sentence or list item from the page that states it, copied character for character (max 50 words)
- "q_hi", "a_hi": a short question and a one-to-two sentence answer in simple Hindi (Devanagari); the question must name the scheme
- "q_en", "a_en": the same in simple English; the question must name the scheme
The answers must restate only what the quote says, in your own simple words. No other facts, no numbers that are not in the quote.

Page ({url}):
<<<
{text}
>>>

Return only JSON: {{"facts": [ ... ]}} (an empty list if the page has no such facts)."""


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def main() -> None:
    pages = [json.loads(l) for l in (ROOT / "data" / "raw" / "official.jsonl").open()]
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    names = {r["scheme_id"]: r["instruction"] for r in seed}  # fallback name hint
    raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
    seed_q = {}
    for r in seed:
        seed_q.setdefault(r["scheme_id"], []).append(words(r["instruction"]))
    tests = load_tests()
    c = Adaption(timeout=180, max_retries=1)

    def propose(p: dict) -> list[dict]:
        name = raw.get(p["scheme_id"], {}).get("en", {}).get("title") or names[p["scheme_id"]]
        out = chat(c, MODEL, [{"role": "user", "content": PROMPT.format(name=name, url=p["url"], text=p["text"][:24000])}],
                   max_tokens=4000, reasoning_effort="none", response_format={"type": "json_object"})
        try:
            return json.loads(re.search(r"\{.*\}", out, re.S).group(0)).get("facts", [])
        except Exception:
            return []

    with ThreadPoolExecutor(8) as ex:
        proposals = list(ex.map(propose, pages))

    def verify(args):
        p, f = args
        sid, page = p["scheme_id"], norm(p["text"])
        quote = str(f.get("quote", "")).strip()
        why = None
        if not quote or norm(quote) not in page:
            why = "quote not found on the page"
        elif f.get("aspect") not in ("documents", "apply", "eligibility", "benefit"):
            why = "bad aspect"
        rows = []
        if not why:
            for lang in ("hi", "en"):
                q, a = str(f.get(f"q_{lang}", "")).strip(), str(f.get(f"a_{lang}", "")).strip()
                if not q or not a:
                    why = f"missing {lang}"
                elif not numbers(a) <= numbers(quote):
                    why = f"{lang} answer has a number not in the quote"
                elif match_scheme(q) != sid:
                    why = f"{lang} question does not name the scheme"
                else:
                    labels = check(c, f"OFFICIAL PAGE SENTENCE:\n{quote}", split(a))
                    if any(l != "supported" and l != "no_claim" for l in labels):
                        why = f"{lang} answer not supported by the quote ({labels})"
                if why:
                    break
                rows.append({"scheme_id": sid, "fact_type": f["aspect"], "lang": lang, "instruction": q, "response": a,
                             "fact_source": p["url"], "fact_quote": quote, "fetched": p["fetched"],
                             "fact_licence": (p.get("policy") or "no licence stated on the site")[:300]})
        if not why:
            for r in rows:
                if row_leaks(r, tests)[0]:
                    why = "leak"
                elif any(jac(words(r["instruction"]), w) >= 0.9 for w in seed_q.get(sid, [])):
                    why = "near-copy of a seed question"
        return rows if not why else [], {"scheme_id": sid, "url": p["url"], "aspect": f.get("aspect"),
                                         "quote": quote[:200], "kept": not why, "why": why}

    jobs = [(p, f) for p, fs in zip(pages, proposals) for f in fs if isinstance(f, dict)]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(verify, jobs))
    out, logs, seen = [], [], set()
    n = {}
    for rows, log in res:
        key = (log["scheme_id"], norm(log["quote"]))
        if rows and key in seen:
            log.update(kept=False, why="duplicate quote")
            rows = []
        seen.add(key)
        logs.append(log)
        for r in rows:
            n[r["scheme_id"]] = n.get(r["scheme_id"], 0) + 1
            out.append({"id": f"off-{r['scheme_id']}-{n[r['scheme_id']]:02d}", **r})
    (ROOT / "data" / "official_facts.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    (ROOT / "results" / "official_facts_log.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
    from collections import Counter
    print(json.dumps({"pages": len(pages), "proposed": len(jobs), "kept_facts": sum(l["kept"] for l in logs),
                      "rows": len(out), "by_aspect": dict(Counter(r["fact_type"] for r in out)),
                      "schemes": dict(Counter(r["scheme_id"] for r in out)),
                      "dropped_why": dict(Counter((l["why"] or "").split(" (")[0] for l in logs if not l["kept"]))},
                     indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
