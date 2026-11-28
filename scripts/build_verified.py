"""Phase 1: gate the Adaption style candidates and build the verified dataset (METHOD.md, Phase 1).

  uv run python scripts/build_verified.py                 # all data/grow/{style}.jsonl present
  uv run python scripts/build_verified.py --only hinglish_probe --dry   # inspect a probe, write nothing final

Gates per candidate, in order: style/language (3-way) -> number gate -> claim gate ->
official URL line -> leak filter -> near-duplicate filter.
Verified dataset = seed (321) + FINAL (data/final_claimgate.jsonl) + gated candidates,
with a grouped 10% validation split (random seed 0).
Outputs: data/final_verified.jsonl, results/verified_gate_log.jsonl, results/verified_report.json
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from claim_gate import MIN_WORDS, check, evidence_for, split  # noqa: E402
from evaluate import detect_lang  # noqa: E402  (loads .env)
from fact_gate import Support, clean, number_gate, with_source  # noqa: E402
from leak_check import load_tests, row_leaks, words, jac  # noqa: E402

from adaption import Adaption  # noqa: E402

STYLES = ("colloquial", "hinglish", "scenario", "english")
# Common Roman-script Hindi function words. Scheme names are left out on purpose, so an
# English sentence that names "PM Kisan Yojana" is not mistaken for Hinglish.
HINGLISH = set("""hai hain kya kaise kitna kitni kitne mujhe milega milegi milenge milta milti milte mein
ka ki ke ko se aur nahi nahin kaun kahan kab liye hota hoti sakte sakta sakti karna karein kare chahiye
agar toh bhi wale wali apna apne kaha hoga hogi jaise unko aapko aap hum humein yeh ye woh wo par
tak lekin sirf jab tab hua hui""".split())


def lang3(text: str) -> str:
    """'hi' (>= 30% Devanagari letters), else 'hinglish' (>= 2 Roman-Hindi words and >= 10% of
    words), else 'en'. The source line is ignored."""
    t = clean(text)
    if detect_lang(t) == "hi":
        return "hi"
    ws = re.findall(r"[a-z]+", t.lower())
    hits = sum(w in HINGLISH for w in ws)
    return "hinglish" if hits >= 2 and hits / max(1, len(ws)) >= 0.10 else "en"


def target_lang(style: str, seed_lang: str) -> str:
    return {"colloquial": "hi", "hinglish": "hinglish", "english": "en"}.get(style, seed_lang)


def nwords(text: str) -> int:
    return len(clean(text).split())


def gate(c, sup, seed_by_id, seed, raw, tests, style, r) -> tuple[dict | None, dict]:
    sid = r["scheme_id"]
    seed_row = seed_by_id[r["id"]]
    q = (r.get("enhanced_prompt") or r.get("instruction") or "").strip()
    a0 = clean(r.get("enhanced_completion") or "")
    want = target_lang(style, seed_row["lang"])
    log = {"id": r["id"], "style": style, "scheme_id": sid, "want": want, "q_lang": lang3(q),
           "a_lang": lang3(a0), "unsupported_numbers_before": sup.unsupported(sid, a0),
           "words_before": nwords(a0), "question": q[:200]}
    if not q or not a0:
        return None, {**log, "status": "dropped", "why": "empty"}
    # 1. style / language gate
    if log["q_lang"] != want or log["a_lang"] != want:
        return None, {**log, "status": "dropped", "why": "language/style mismatch"}
    # 2. number gate (no seed fallback: the seed row is already in the dataset)
    a1, num_status, info = number_gate(sup, sid, None, a0)
    log["number_gate"] = num_status
    if a1 is None:
        return None, {**log, "status": "dropped", "why": "unsupported numbers", **info}
    # 3. claim gate
    ev = evidence_for(sid, seed, raw)
    sents = split(a1)
    labels = check(c, ev, sents)
    log.update(labels=labels, removed=[s for s, l in zip(sents, labels) if l == "unsupported"])
    if "error" in labels:
        return None, {**log, "status": "dropped", "why": "claim checker error"}
    kept = [s for s, l in zip(sents, labels) if l != "unsupported"]
    body = " ".join(kept)
    if len(body.split()) < MIN_WORDS or not any(l == "supported" for l in labels):
        return None, {**log, "status": "dropped", "why": "claim gate: too little supported text"}
    log["after_labels"] = check(c, ev, kept) if log["removed"] else labels
    if log["after_labels"] and "error" in log["after_labels"]:
        log["after_labels"] = []
    # 4. official URL line
    final = with_source(body, "hi" if want == "hi" else "en", seed_row["official_portal"])
    changed = num_status != "kept" or bool(log["removed"])
    row = {"id": f"{r['id']}~{style}", "group": r["id"], "origin": f"adaption_grow_{style}", "style": style,
           "scheme_id": sid, "lang": want, "instruction": q, "response": final,
           "official_portal": seed_row["official_portal"], "source_url": seed_row["source"]["url"],
           "licence": "CC BY-SA 4.0", "gate": "repaired" if changed else "kept"}
    # 5. leak filter
    hits, _ = row_leaks(row, tests)
    if hits:
        return None, {**log, "status": "dropped", "why": "leak", "leak": hits[0]}
    log.update(status=row["gate"], unsupported_numbers_after=sup.unsupported(sid, final),
               words_after=nwords(final), lang_after=lang3(final))
    return row, log


def base_rows(seed: list[dict]) -> list[dict]:
    out = []
    for r in seed:
        out.append({"id": r["id"], "group": r["id"], "origin": "seed", "style": "seed", "scheme_id": r["scheme_id"],
                    "lang": r["lang"], "instruction": r["instruction"],
                    "response": with_source(r["response"], r["lang"], r["official_portal"]),
                    "official_portal": r["official_portal"], "source_url": r["source"]["url"],
                    "licence": "CC BY-SA 4.0", "gate": "seed"})
    for r in map(json.loads, (ROOT / "data" / "final_claimgate.jsonl").open()):
        out.append({"id": f"f:{r['id']}", "group": r["id"], "origin": "adaption_run1_gated", "style": "run1",
                    "scheme_id": r["scheme_id"], "lang": r["lang"], "instruction": r["instruction"],
                    "response": r["response"], "official_portal": r["official_portal"],
                    "source_url": r.get("source_url", ""), "licence": "CC BY-SA 4.0",
                    "gate": f"{r.get('gate')}/{r.get('claim_gate')}"})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=list(STYLES))
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    seed_by_id = {r["id"]: r for r in seed}
    raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
    sup, tests, c = Support(), load_tests(), Adaption(timeout=180, max_retries=1)

    jobs = []
    for name in args.only:
        style = name.replace("_probe", "")
        for r in map(json.loads, (ROOT / "data" / "grow" / f"{name}.jsonl").open()):
            jobs.append((style, r))
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda j: gate(c, sup, seed_by_id, seed, raw, tests, *j), jobs))
    logs = [l for _, l in res]
    gated = [r for r, _ in res if r]

    # 6. near-duplicate filter against everything already in (seed, FINAL, earlier candidates)
    rows = base_rows(seed) if not args.dry else []
    seen: dict[str, list[set]] = {}
    for r in rows:
        seen.setdefault(r["scheme_id"], []).append(words(r["instruction"]))
    dup = 0
    for r in gated:
        w = words(r["instruction"])
        if any(jac(w, x) >= 0.9 for x in seen.get(r["scheme_id"], [])):
            dup += 1
            next(l for l in logs if l["id"] == r["group"] and l["style"] == r["style"]).update(
                status="dropped", why="near-duplicate")
            continue
        seen.setdefault(r["scheme_id"], []).append(w)
        rows.append(r)

    # grouped validation split
    groups = sorted({r["group"] for r in rows})
    rng = random.Random(0)
    val = set(rng.sample(groups, round(0.10 * len(groups)))) if groups else set()
    for r in rows:
        r["split"] = "validation" if r["group"] in val else "train"

    pct = lambda n, d: round(100 * n / max(1, d), 1)  # noqa: E731
    before = [x for l in logs if "labels" in l for x in l["labels"]]
    after = [x for l in logs if l.get("status") in ("kept", "repaired") for x in l.get("after_labels", [])]
    new = [r for r in rows if r["origin"].startswith("adaption_grow")]
    report = {
        "candidates": len(logs),
        "by_status": dict(Counter(l["status"] for l in logs)),
        "dropped_why": dict(Counter(l.get("why") for l in logs if l["status"] == "dropped")),
        "pct_rows_unsupported_numbers_before": pct(sum(bool(l["unsupported_numbers_before"]) for l in logs), len(logs)),
        "pct_rows_unsupported_numbers_after": pct(sum(bool(l.get("unsupported_numbers_after")) for l in logs
                                                      if l["status"] in ("kept", "repaired")), len(new)),
        "sentences_checked_before": len(before),
        "pct_sentences_unsupported_before": pct(before.count("unsupported"), len(before)),
        "sentences_checked_after": len(after),
        "pct_sentences_unsupported_after": pct(after.count("unsupported"), len(after)),
        "pct_language_match_before": pct(sum(l["q_lang"] == l["want"] and l["a_lang"] == l["want"] for l in logs), len(logs)),
        "pct_language_match_after": pct(sum(lang3(r["response"]) == r["lang"] and lang3(r["instruction"]) == r["lang"]
                                            for r in new), len(new)),
        "pct_answers_60_110_words_before": pct(sum(60 <= l["words_before"] <= 110 for l in logs), len(logs)),
        "pct_answers_60_110_words_after": pct(sum(60 <= nwords(r["response"]) <= 110 for r in new), len(new)),
        "kept_by_style": dict(Counter(r["style"] for r in new)),
        "candidates_by_style": dict(Counter(l["style"] for l in logs)),
        "verified_rows": len(rows),
        "verified_by_origin": dict(Counter(r["origin"] for r in rows)),
        "verified_by_lang": dict(Counter(r["lang"] for r in rows)),
        "schemes": len({r["scheme_id"] for r in rows}),
        "split": dict(Counter(r["split"] for r in rows)),
        "validation_groups": len(val),
    }
    suffix = "_dry" if args.dry else ""
    (ROOT / "results" / f"verified_gate_log{suffix}.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
    (ROOT / "results" / f"verified_report{suffix}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    out = ROOT / "data" / f"final_verified{suffix}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
