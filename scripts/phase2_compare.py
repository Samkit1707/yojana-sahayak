"""Phase 2 test_v2 report (METHOD.md Phase 2): re-judge failed judge calls, then compare.

  uv run python scripts/phase2_compare.py rejudge   # judge-retry rule: failed rows only, same answer, up to 2 tries
  uv run python scripts/phase2_compare.py report    # -> results/phase2_eval.json

Inputs: results/eval_items_phase2_{ft,it,pt}.jsonl (condition "none" = no retrieval) and, when
present, results/eval_items_phase2_ft_rag.jsonl (conditions ft_final_v2 and the stored final_v2).
Comparisons (paired bootstrap 95%): ft vs it, ft vs pt; descriptive: ft_final_v2 vs final_v2.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import judge, paired_bootstrap, score, summarise  # noqa: E402  (loads .env)

from adaption import Adaption  # noqa: E402

RES = ROOT / "results"
FILES = {"ft": "eval_items_phase2_ft.jsonl", "it": "eval_items_phase2_it.jsonl",
         "pt": "eval_items_phase2_pt.jsonl", "ft_rag": "eval_items_phase2_ft_rag.jsonl"}
LABEL = {"ft": "fine-tune (PT + LoRA), no retrieval", "it": "gemma-3-4b-it, no retrieval",
         "pt": "gemma-3-4b-pt, no retrieval", "ft_final_v2": "fine-tune + FINAL v2 retrieval (top 3)",
         "final_v2": "FINAL v2 retrieval, gemma-4-26b-a4b-it via Adaption (stored 6c result)"}
TESTS = {r["id"]: r for r in map(json.loads, (ROOT / "data" / "test_v2.jsonl").open())}


def load(name: str) -> list[dict]:
    p = RES / FILES[name]
    return [json.loads(l) for l in p.open()] if p.exists() else []


def cmd_rejudge() -> None:
    """Optional names after 'rejudge' limit it to those files (each file is re-judged once only)."""
    c = Adaption()
    logp = RES / "phase2_rejudge_log.json"
    log = json.loads(logp.read_text()) if logp.exists() else {}
    for name in sys.argv[2:] or FILES:
        if name in log:
            print(name, "already re-judged once; skipped")
            continue
        rows = load(name)
        if not rows:
            continue
        fixed = []
        for r in rows:
            if "error" not in r["judge"] or r["condition"] == "final_v2":  # stored rows are not touched
                continue
            for attempt in (1, 2):
                j = judge(c, TESTS[r["id"]], r["answer"])
                if "error" not in j:
                    r["judge"] = j | {"rejudged_attempt": attempt}
                    break
            fixed.append({"id": r["id"], "condition": r["condition"], "ok": "error" not in r["judge"]})
        (RES / FILES[name]).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        log[name] = fixed
        print(name, fixed, flush=True)
    logp.write_text(json.dumps(log, indent=2) + "\n")


def cmd_report() -> None:
    conds = {}
    for name in ("ft", "it", "pt"):
        if rows := load(name):
            conds[name] = rows
    for r in load("ft_rag"):
        conds.setdefault(r["condition"], []).append(r)
    metrics = {"fact_match": lambda r: r["fact_match"], "judge_score": score,
               "hallucination": lambda r: None if "error" in r["judge"] else r["judge"]["hallucination"],
               "all_facts_found": lambda r: None if r["fact_match"] is None else int(r["fact_match"] == 1)}
    pairs = [("it", "ft", "pre-registered"), ("pt", "ft", "pre-registered"),
             ("final_v2", "ft_final_v2", "descriptive only (different answer model)")]
    comp = {}
    for a, b, kind in pairs:
        if a in conds and b in conds:
            comp[f"{b}_vs_{a}"] = {"kind": kind} | {m: paired_bootstrap(conds[a], conds[b], f)
                                                     for m, f in metrics.items()}
    out = {"test": "data/test_v2.jsonl (60 questions)", "route": "llama.cpp b12427 CPU, Q8_0, greedy, seed 7; "
           "see METHOD.md 'Serving record'", "labels": {k: LABEL.get(k, k) for k in conds},
           "summary": {k: summarise(v) for k, v in conds.items()},
           "by_lang": {k: {l: summarise([r for r in v if r["lang"] == l]) for l in sorted({r["lang"] for r in v})}
                       for k, v in conds.items()},
           "comparisons": comp}
    (RES / "phase2_eval.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"summary": out["summary"], "comparisons": comp}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    globals()[f"cmd_{sys.argv[1]}"]()
