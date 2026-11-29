"""Phase 1: gate the Adaption style candidates and build the verified dataset (METHOD.md, Phase 1).

  uv run python scripts/build_verified.py gate        # gate data/grow/{style}_B.jsonl -> data/grow/gated_{style}.jsonl
  uv run python scripts/build_verified.py assemble    # seed + FINAL + official + sampled candidates (METHOD.md P1-5)
  uv run python scripts/build_verified.py gate --only english_probe_B --dry   # inspect a pilot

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
from jobs import run_rows  # noqa: E402
from leak_check import load_tests, row_leaks, words, jac  # noqa: E402
from build_seed import norm_q, numbers  # noqa: E402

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
           "official_portal": seed_row["official_portal"], "fact_source": seed_row["source"]["url"],
           "licence": "CC BY-SA 4.0", "gate": "repaired" if changed else "kept"}
    # 5. leak filter
    hits, _ = row_leaks(row, tests)
    if hits:
        return None, {**log, "status": "dropped", "why": "leak", "leak": hits[0]}
    log.update(status=row["gate"], unsupported_numbers_after=sup.unsupported(sid, final),
               words_after=nwords(final), lang_after=lang3(final))
    return row, log


def wiki_permalink(raw: dict, sid: str) -> str:
    return raw[sid]["en"]["permalink"]


def base_rows(seed: list[dict], raw: dict) -> list[dict]:
    """Rows that are always kept (P1-5): seed, FINAL (run 1 gated), official facts."""
    portal = {r["scheme_id"]: r["official_portal"] for r in seed}
    out = []
    for r in seed:
        src = r["source"]["url"] if r["source"]["type"] != "official_portal" else r["official_portal"]
        out.append({"id": r["id"], "group": r["id"], "origin": "seed", "style": "seed", "scheme_id": r["scheme_id"],
                    "fact_type": r["fact_type"], "lang": r["lang"], "instruction": r["instruction"],
                    "response": with_source(r["response"], r["lang"], r["official_portal"]),
                    "official_portal": r["official_portal"], "fact_source": src,
                    "licence": "CC BY-SA 4.0", "gate": "seed"})
    for r in map(json.loads, (ROOT / "data" / "final_claimgate.jsonl").open()):
        out.append({"id": f"f:{r['id']}", "group": r["id"], "origin": "adaption_run1_gated", "style": "run1",
                    "scheme_id": r["scheme_id"], "lang": r["lang"], "instruction": r["instruction"],
                    "response": r["response"], "official_portal": r["official_portal"],
                    "fact_source": r.get("source_url") or wiki_permalink(raw, r["scheme_id"]),
                    "licence": "CC BY-SA 4.0", "gate": f"{r.get('gate')}/{r.get('claim_gate')}"})
    off = ROOT / "data" / "official_facts.jsonl"
    for r in (map(json.loads, off.open()) if off.exists() else []):
        out.append({"id": r["id"] + "-" + r["lang"], "group": r["id"], "origin": "official_fact", "style": "official",
                    "scheme_id": r["scheme_id"], "fact_type": r["fact_type"], "lang": r["lang"],
                    "instruction": r["instruction"], "response": with_source(r["response"], r["lang"], portal[r["scheme_id"]]),
                    "official_portal": portal[r["scheme_id"]], "fact_source": r["fact_source"],
                    "fact_quote": r["fact_quote"], "fact_licence": r["fact_licence"],
                    "licence": "facts restated from an official page (no text copied); dataset CC BY-SA 4.0",
                    "gate": "quote-verified"})
    return out


def pct(n: float, d: float) -> float:
    return round(100 * n / max(1, d), 1)


def cmd_gate(only: list[str], dry: bool) -> None:
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    seed_by_id = {r["id"]: r for r in seed}
    raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
    sup, tests, c = Support(), load_tests(), Adaption(timeout=180, max_retries=1)
    all_logs, table = [], {}
    for name in only:
        style = name.split("_")[0]
        rows = [json.loads(l) for l in (ROOT / "data" / "grow" / f"{name}.jsonl").open()]
        res = run_rows(f"gate {name}", list(enumerate(rows)), key=lambda x: f"{x[0]}:{x[1]['id']}",
                       fn=lambda x: list(gate(c, sup, seed_by_id, seed, raw, tests, style, x[1])),
                       ckpt=ROOT / "results" / "checkpoints" / f"gate_{name}{'_dry' if dry else ''}.jsonl",
                       kept=lambda v: v[0] is not None)
        logs = [l for _, l in res]
        kept = [r for r, _ in res if r]
        all_logs += logs
        ok = [l for l in logs if l["status"] in ("kept", "repaired")]
        before = [x for l in logs if "labels" in l for x in l["labels"]]
        after = [x for l in ok for x in l.get("after_labels", [])]
        table[name] = {
            "candidates": len(logs), "kept_unchanged": sum(l["status"] == "kept" for l in logs),
            "repaired": sum(l["status"] == "repaired" for l in logs),
            "dropped": sum(l["status"] == "dropped" for l in logs),
            "dropped_why": dict(Counter(l.get("why") for l in logs if l["status"] == "dropped")),
            "pct_rows_unsupported_numbers_before": pct(sum(bool(l["unsupported_numbers_before"]) for l in logs), len(logs)),
            "pct_rows_unsupported_numbers_after": pct(sum(bool(l.get("unsupported_numbers_after")) for l in ok), len(ok)),
            "pct_sentences_unsupported_before": pct(before.count("unsupported"), len(before)),
            "pct_sentences_unsupported_after": pct(after.count("unsupported"), len(after)),
            "pct_language_match_before": pct(sum(l["q_lang"] == l["want"] and l["a_lang"] == l["want"] for l in logs), len(logs)),
            "pct_language_match_after": pct(sum(l.get("lang_after") == l["want"] for l in ok), len(ok)),
            "pct_answers_60_110_words_before": pct(sum(60 <= l["words_before"] <= 110 for l in logs), len(logs)),
            "pct_answers_60_110_words_after": pct(sum(60 <= l.get("words_after", 0) <= 110 for l in ok), len(ok)),
        }
        if not dry:
            (ROOT / "data" / "grow" / f"gated_{style}.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept))
    sfx = "_dry" if dry else ""
    (ROOT / "results" / f"verified_gate_log{sfx}.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in all_logs))
    (ROOT / "results" / f"verified_gate_table{sfx}.json").write_text(json.dumps(table, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(table, indent=2, ensure_ascii=False))


TARGET_T, MIX = 1500, {"hi": 0.60, "hinglish": 0.15, "en": 0.25}


EMPTY_MARKER = re.compile(r"(?m)(?<!\S)\d{1,2}[.)](?:[ \t]+(?=\d{1,2}[.)](?:\s|$))|[ \t]*$)")


def fix_format(text: str) -> str:
    """P1-8: remove empty list markers (a marker followed only by another marker or the line end).
    Only the markers (and the spaces right after them) are removed; nothing else changes."""
    prev = None
    while prev != text:
        prev, text = text, EMPTY_MARKER.sub("", text)
    return text


RENUMBER = {"f:svanidhi-01", "f:exp-svanidhi-710030", "f:soil_health-01"}  # P1-9


def renumber(text: str) -> str:
    """P1-9: renumber list markers 1, 2, ... in order (formatting only)."""
    it = iter(range(1, 100))
    return re.sub(r"(?<!\S)\d{1,2}\.(?=\s)", lambda m: f"{next(it)}.", text)


def cmd_assemble() -> None:
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    seed_by_id = {r["id"]: r for r in seed}
    raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
    base = base_rows(seed, raw)
    fixes = {"empty_markers_removed": [], "relabelled_hinglish": []}
    for r in base:
        r.setdefault("fact_type", seed_by_id.get(r["group"], {}).get("fact_type"))
        if r["origin"] != "adaption_run1_gated":
            continue
        new = fix_format(r["response"])
        if new != r["response"]:
            fixes["empty_markers_removed"].append(r["id"])
            r["response"] = new
        if r["id"] in RENUMBER:
            fixes.setdefault("renumbered", []).append(r["id"])
            r["response"] = renumber(r["response"])
        if r["lang"] == "en" and lang3(r["response"]) == "hinglish":
            fixes["relabelled_hinglish"].append(r["id"])
            r["lang"] = "hinglish"
    # P1-8: one answer per question. FINAL first, then seed (only where no FINAL), then official facts.
    order = {"adaption_run1_gated": 0, "seed": 1, "official_fact": 2}
    rows, qseen, skipped = [], set(), Counter()
    for r in sorted(base, key=lambda r: order[r["origin"]]):
        q = norm_q(r["instruction"])
        if q in qseen:
            skipped[r["origin"]] += 1
            continue
        qseen.add(q)
        rows.append(r)
    # candidate pools: exact-question and near-duplicate filters
    seen: dict[str, list[set]] = {}
    for r in rows:
        seen.setdefault(r["scheme_id"], []).append(words(r["instruction"]))
    pools = {"colloquial": [], "hi_scenario": [], "hinglish": [], "en": []}
    dups = exact = 0
    leaked: list[str] = []
    tests = load_tests()
    for style in STYLES:
        for r in map(json.loads, (ROOT / "data" / "grow" / f"gated_{style}.jsonl").open()):
            q = norm_q(r["instruction"])
            if q in qseen:
                exact += 1
                continue
            w = words(r["instruction"])
            if any(jac(w, x) >= 0.9 for x in seen.get(r["scheme_id"], [])):
                dups += 1
                continue
            r["fact_type"] = seed_by_id.get(r["group"], {}).get("fact_type")
            if row_leaks(r, tests)[0]:  # leak filter again, now that the row carries its fact type
                leaked.append(r["id"])
                continue
            qseen.add(q)
            seen.setdefault(r["scheme_id"], []).append(w)
            key = ("colloquial" if style == "colloquial" else "hinglish" if style == "hinglish"
                   else "hi_scenario" if r["lang"] == "hi" else "en")
            pools[key].append(r)
    # P1-8 refill with dynamic priority
    rng = random.Random(0)
    for k in sorted(pools):
        rng.shuffle(pools[k])
    want = {k: round(TARGET_T * v) for k, v in MIX.items()}          # hi 900, hinglish 225, en 375
    have = Counter(r["lang"] for r in rows)
    per_scheme = Counter(r["scheme_id"] for r in rows)

    def take(pool: list[dict], n: int) -> list[dict]:
        out = []
        while pool and len(out) < n:
            i = min(range(len(pool)), key=lambda j: (per_scheme[pool[j]["scheme_id"]] >= 30,
                                                     pool[j]["fact_type"] not in ("documents", "apply"), j))
            r = pool.pop(i)
            out.append(r)
            per_scheme[r["scheme_id"]] += 1
        return out

    need_hi = max(0, want["hi"] - have["hi"])
    colloq = take(pools["colloquial"], min(round(want["hi"] / 3), need_hi))
    hi_rest = take(pools["hi_scenario"], need_hi - len(colloq))
    colloq += take(pools["colloquial"], need_hi - len(colloq) - len(hi_rest))
    hing = take(pools["hinglish"], max(0, want["hinglish"] - have["hinglish"]))
    en = take(pools["en"], max(0, want["en"] - have["en"]))
    sampled = colloq + hi_rest + hing + en
    rows += sampled
    if len(rows) < 1200:
        print(f"WARNING: only {len(rows)} rows (< 1,200)", flush=True)
    # grouped validation split (Phase 0)
    groups = sorted({r["group"] for r in rows})
    val = set(random.Random(0).sample(groups, round(0.10 * len(groups))))
    for r in rows:
        r["split"] = "validation" if r["group"] in val else "train"
    out = ROOT / "data" / "final_verified.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))

    n = len(rows)
    lang = Counter(r["lang"] for r in rows)
    qw = [len(r["instruction"].split()) for r in rows]
    aw = [nwords(r["response"]) for r in rows]
    per = Counter(r["scheme_id"] for r in rows)
    asp = {}
    for r in rows:
        if r.get("fact_type"):
            asp.setdefault(r["scheme_id"], set()).add(r["fact_type"])
    five = {"eligibility", "benefit", "documents", "apply", "about"}
    exact_dup = n - len({norm_q(r["instruction"]) for r in rows})
    sup = Support()
    for r in map(json.loads, (ROOT / "data" / "official_facts.jsonl").open()):  # P1-6/P1-8
        sup.pool.setdefault(r["scheme_id"], set()).update(numbers(r["fact_quote"]) | numbers(r["response"]))
    report = {
        "rows": n, "by_origin": dict(Counter(r["origin"] for r in rows)),
        "by_style": dict(Counter(r["style"] for r in rows)),
        "language_mix_pct": {k: pct(v, n) for k, v in lang.items()},
        "colloquial_share_of_hindi_pct": pct(sum(r["style"] == "colloquial" for r in rows), lang["hi"]),
        "pool_sizes_after_dedup": {k: len(v) for k, v in pools.items()},
        "sampled": {"colloquial": len(colloq), "hi_scenario": len(hi_rest), "hinglish": len(hing), "en": len(en)},
        "near_duplicates_removed_before_sampling": dups,
        "exact_question_duplicates_removed": {**dict(skipped), "candidates": exact},
        "candidates_dropped_as_leaks": leaked,
        "format_fixes": {k: len(v) for k, v in fixes.items()}, "format_fix_ids": fixes,
        "schemes_with_documents_rows": sum(1 for v in asp.values() if "documents" in v),
        "rows_by_fact_type": dict(Counter(r.get("fact_type") for r in rows)),
        "pct_duplicate_questions": pct(exact_dup, n),
        "schemes": len(per), "rows_per_scheme_min": min(per.values()), "rows_per_scheme_median": sorted(per.values())[len(per) // 2],
        "schemes_with_30_plus_rows": sum(v >= 30 for v in per.values()),
        "schemes_with_all_5_aspects": sum(five <= v for v in asp.values()),
        "schemes_with_documents_fact": sum("documents" in v for v in asp.values()),
        "pct_questions_8_40_words": pct(sum(8 <= w <= 40 for w in qw), n),
        "pct_answers_60_110_words": pct(sum(60 <= w <= 110 for w in aw), n),
        "pct_answers_end_with_official_url": pct(sum(r["response"].rstrip().endswith(r["official_portal"]) for r in rows), n),
        "pct_language_match": pct(sum(lang3(r["response"]) == r["lang"] for r in rows), n),
        "pct_rows_unsupported_numbers": pct(sum(bool(sup.unsupported(r["scheme_id"], clean(r["response"]))) for r in rows), n),
        "rows_unsupported_numbers": [r["id"] for r in rows if sup.unsupported(r["scheme_id"], clean(r["response"]))],
        "split": dict(Counter(r["split"] for r in rows)), "validation_groups": len(val),
    }
    (ROOT / "results" / "verified_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    import subprocess
    rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "leak_check.py"), "data/final_verified.jsonl"]).returncode
    if rc:
        sys.exit("LEAK in data/final_verified.jsonl: stop")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gate", "assemble"])
    ap.add_argument("--only", nargs="*", default=[f"{s}_B" for s in STYLES])
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    cmd_gate(a.only, a.dry) if a.cmd == "gate" else cmd_assemble()
