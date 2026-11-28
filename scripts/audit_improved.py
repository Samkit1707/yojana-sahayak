"""Audit an Adaption export against the seed (no model calls).

  uv run python scripts/audit_improved.py data/improved_run2.jsonl

Reports, for the enhanced completions:
  * rows, rows kept from the seed (by id), new rows
  * language consistency with the original question (Devanagari-share regex)
  * length in words (seed vs improved)
  * unsupported numbers: numbers in the answer found in none of that scheme's seed
    rows nor its English/Hindi Wikipedia article (same rule as scripts/fact_gate.py)
Writes results/audit_<name>.json
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import detect_lang  # noqa: E402
from fact_gate import Support, clean  # noqa: E402  (same support rule as the gate)


def main(path: str) -> None:
    p = Path(path)
    seed = {r["id"]: r for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open())}
    sup = Support()
    rows = [json.loads(l) for l in p.open()]
    kept = [r for r in rows if r.get("id") in seed]
    lang_ok, wl_seed, wl_new, unverified_rows, unverified_nums, examples = 0, [], [], 0, 0, []
    for r in kept:
        s = seed[r["id"]]
        a = clean(r.get("enhanced_completion") or r.get("response") or "")
        lang_ok += detect_lang(a) == detect_lang(r.get("instruction") or s["instruction"])
        wl_seed.append(len(s["response"].split()))
        wl_new.append(len(a.split()))
        extra = sup.unsupported(s["scheme_id"], a)
        if extra:
            unverified_rows += 1
            unverified_nums += len(extra)
            if len(examples) < 8:
                examples.append({"id": r["id"], "unverified_numbers": extra[:6]})
    out = {
        "file": p.name, "rows": len(rows), "rows_from_seed": len(kept), "new_rows": len(rows) - len(kept),
        "language_consistent": round(lang_ok / max(1, len(kept)), 3),
        "words_median_seed": statistics.median(wl_seed) if wl_seed else None,
        "words_median_improved": statistics.median(wl_new) if wl_new else None,
        "rows_with_unverified_numbers": unverified_rows,
        "share_rows_with_unverified_numbers": round(unverified_rows / max(1, len(kept)), 3),
        "unverified_numbers_total": unverified_nums,
        "examples": examples,
    }
    dest = ROOT / "results" / f"audit_{p.stem}.json"
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
