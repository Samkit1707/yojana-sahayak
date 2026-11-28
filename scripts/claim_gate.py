"""Claim gate (pre-registered in METHOD.md): check every non-source sentence of each
answer against that scheme's seed rows and Wikipedia text; remove unsupported sentences.

  uv run python scripts/claim_gate.py                 # data/final.jsonl -> data/final_claimgate.jsonl
  uv run python scripts/claim_gate.py --limit 3       # cost probe, writes nothing permanent

All of a row's sentences are labelled in one call (the evidence is sent once per row);
each sentence still gets its own label. The "after" measure is a second pass of the
same checker over the kept sentences.
Logs: results/claim_gate_log.jsonl   Report: results/claim_gate_report.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import chat, detect_lang  # noqa: E402  (loads .env)
from fact_gate import SENT_SPLIT, SOURCE_LINE, with_source  # noqa: E402

from adaption import Adaption  # noqa: E402

CHECKER = "qwen3.5-397b"
MIN_WORDS = 8

PROMPT = """You check an answer about an Indian government scheme against evidence, one sentence at a time.

EVIDENCE (the only allowed source of facts):
<<<
{evidence}
>>>

SENTENCES TO CHECK:
{sentences}

For each sentence give one label:
- "supported": the evidence states it or directly implies it
- "unsupported": it makes a factual claim (who, what, how much, which document, where, when, how) that the evidence does not support or that it contradicts
- "no_claim": pure advice or a pointer with no checkable fact (e.g. "check the official website", "ask at your bank")
Judge meaning, not wording; the evidence may be in another language.
Return only JSON: {{"labels": [{{"i": 1, "label": "...", "why": "short"}}, ...]}} with one entry per sentence, in order."""


def evidence_for(scheme: str, seed: list[dict], raw: dict) -> str:
    rows = [f"Q: {r['instruction']}\nA: {r['response']}" for r in seed if r["scheme_id"] == scheme]
    art = raw[scheme]
    texts = [art["en"]["text"]] + ([art["hi"]["text"]] if art["hi"] else [])
    return "SEED FACTS:\n" + "\n".join(rows) + "\n\nSOURCE ARTICLES:\n" + "\n\n".join(texts)


def split(answer: str) -> list[str]:
    body = SOURCE_LINE.sub("", answer).strip()
    return [s.strip() for s in SENT_SPLIT.split(body) if s.strip()]


def check(c: Adaption, evidence: str, sents: list[str]) -> list[str]:
    numbered = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sents))
    raw = chat(c, CHECKER, [{"role": "user", "content": PROMPT.format(evidence=evidence, sentences=numbered)}],
               max_tokens=4000, reasoning_effort="none", response_format={"type": "json_object"})
    try:
        labels = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))["labels"]
        out = [str(x.get("label", "")).strip() for x in labels]
        if len(out) != len(sents) or any(l not in ("supported", "unsupported", "no_claim") for l in out):
            raise ValueError("bad label list")
        return out
    except Exception:
        return ["error"] * len(sents)


def gate(c, seed_by_id, seed, raw, row) -> tuple[dict | None, dict]:
    sid, lang = row["scheme_id"], row["lang"]
    sents = split(row["response"])
    ev = evidence_for(sid, seed, raw)
    labels = check(c, ev, sents)
    log = {"id": row["id"], "scheme_id": sid, "origin": row.get("origin"), "sentences": len(sents),
           "labels": labels, "removed": [s for s, l in zip(sents, labels) if l == "unsupported"]}
    if "error" in labels:  # checker failed: do not guess, keep the row out of the gate counts
        return row, {**log, "status": "checker_error"}
    kept = [s for s, l in zip(sents, labels) if l != "unsupported"]
    body = " ".join(kept)
    enough = len(body.split()) >= MIN_WORDS and any(l == "supported" for l in labels)
    seed_row = seed_by_id.get(row["id"])
    if not log["removed"]:
        new, status = row["response"], "kept"
    elif enough:
        new, status = with_source(body, lang, row["official_portal"]), "repaired"
    elif seed_row:
        new, status = with_source(seed_row["response"], lang, row["official_portal"]), "seed_fallback"
        kept = split(seed_row["response"])
    else:
        return None, {**log, "status": "dropped"}
    # second pass over what is kept ("after" measure)
    after = check(c, ev, kept) if kept else []
    log.update(status=status, after_labels=after)
    return {**row, "response": new, "claim_gate": status}, log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    seed_by_id = {r["id"]: r for r in seed}
    raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
    rows = [json.loads(l) for l in (ROOT / "data" / "final.jsonl").open()][: args.limit]
    c = Adaption(timeout=180, max_retries=1)
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda r: gate(c, seed_by_id, seed, raw, r), rows))
    out = [r for r, _ in res if r]
    logs = [l for _, l in res]
    checked = [l for l in logs if l["status"] != "checker_error"]
    before = [x for l in checked for x in l["labels"]]
    after = [x for l in checked for x in l.get("after_labels", [])]
    pct = lambda xs, lab: round(100 * xs.count(lab) / max(1, len(xs)), 1)  # noqa: E731
    report = {
        "checker": CHECKER, "rows_in": len(rows), "rows_out": len(out),
        "checker_errors": sum(l["status"] == "checker_error" for l in logs),
        "kept_unchanged": sum(l["status"] == "kept" for l in logs),
        "repaired_sentences_removed": sum(l["status"] == "repaired" for l in logs),
        "seed_fallback": sum(l["status"] == "seed_fallback" for l in logs),
        "dropped": sum(l["status"] == "dropped" for l in logs),
        "sentences_checked_before": len(before),
        "pct_sentences_unsupported_before": pct(before, "unsupported"),
        "pct_sentences_no_claim_before": pct(before, "no_claim"),
        "sentences_checked_after": len(after),
        "pct_sentences_unsupported_after": pct(after, "unsupported"),
        "by_origin_pct_unsupported_before": {
            o: pct([x for l in checked if l["origin"] == o for x in l["labels"]], "unsupported")
            for o in ("seed_adapted", "adaption_expand")},
        "language_match_after": round(100 * sum(detect_lang(r["response"]) == r["lang"] for r in out)
                                      / max(1, len(out)), 1),
    }
    suffix = "_probe" if args.limit else ""
    (ROOT / "results" / f"claim_gate_log{suffix}.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
    (ROOT / "results" / f"claim_gate_report{suffix}.json").write_text(json.dumps(report, indent=2) + "\n")
    if not args.limit:
        (ROOT / "data" / "final_claimgate.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
