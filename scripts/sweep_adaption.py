"""Phase 1b (METHOD.md): Adaption config sweep on 30 rows, then the full FINAL v2 run.

  uv run python scripts/sweep_adaption.py prepare         # 30-row stratified sample -> data/upload/sweep30.jsonl
  uv run python scripts/sweep_adaption.py estimate        # 10 uploads (C1..C5 x 2) + credit estimates
  uv run python scripts/sweep_adaption.py run             # launch the 10 pilots (each < 15 credits)
  uv run python scripts/sweep_adaption.py collect         # wait, download, evaluate, gate -> results/sweep_summary.json
  uv run python scripts/sweep_adaption.py full_estimate CFG
  uv run python scripts/sweep_adaption.py full_run CFG
  uv run python scripts/sweep_adaption.py full_collect CFG  # -> data/final_v2.jsonl, results/final_v2_report.json
"""
from __future__ import annotations

import json
import random
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_seed import numbers  # noqa: E402
from build_verified import lang3, nwords, pct  # noqa: E402  (loads .env)
from claim_gate import MIN_WORDS, check, split  # noqa: E402
from fact_gate import SOURCE_LINE, Support, clean, number_gate, with_source  # noqa: E402
from jobs import run_rows  # noqa: E402

from adaption import Adaption  # noqa: E402

STATE = ROOT / "results" / "adaption_state_sweep.json"
SAMPLE = ROOT / "data" / "upload" / "sweep30.jsonl"
FULL = ROOT / "data" / "upload" / "final_verified_for_adaption.jsonl"
BASE = {"deduplication": True, "prompt_rephrase": False, "reasoning_traces": False}
STRUCTURED = (
    "You answer questions for a helpline about Indian central government welfare schemes. Users are rural, "
    "first-time applicants with little schooling. Answer in the same language and script as the question: "
    "Hindi questions in Devanagari Hindi, Hinglish (Hindi in Roman letters) in Hinglish, English in plain English. "
    "Organise the answer in short sections with these headings, in the question's language: "
    "पात्रता / लाभ / दस्तावेज़ / आवेदन कैसे करें for Hindi; Kaun le sakta hai / Kya milega / Kaunse kagaz / "
    "Apply kaise karein for Hinglish; Eligibility / Benefits / Documents / How to apply for English. "
    "Start with a one-line direct answer. Use plain everyday words and short sentences."
)
CONFIGS = {
    "C1": {"recipes": BASE, "brand": {"length": "detailed"}, "context": False},
    "C2": {"recipes": {**BASE, "reasoning_traces": True}, "brand": {"length": "detailed"}, "context": False},
    "C3": {"recipes": BASE, "brand": {"length": "detailed", "blueprint": STRUCTURED}, "context": False},
    "C4": {"recipes": BASE, "brand": {"length": "detailed", "blueprint": STRUCTURED}, "context": True},
    "C5": {"recipes": {**BASE, "prompt_rephrase": True}, "brand": {"length": "detailed", "blueprint": STRUCTURED},
           "context": True},
}
REPS = (1, 2)


def c() -> Adaption:
    return Adaption(timeout=180, max_retries=2)


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw) -> None:
    STATE.write_text(json.dumps({**state(), **kw}, indent=2) + "\n")


def dump(o):
    return o.model_dump(mode="json") if hasattr(o, "model_dump") else o


def mapping(cfg: str) -> dict:
    m = {"prompt": "instruction", "completion": "response"}
    if CONFIGS[cfg]["context"]:
        m["context"] = ["scheme_facts", "official_portal"]
    return m


def params(cfg: str) -> dict:
    return {"column_mapping": mapping(cfg), "recipe_specification": {"recipes": CONFIGS[cfg]["recipes"]},
            "brand_controls": CONFIGS[cfg]["brand"]}


def scheme_facts() -> dict[str, str]:
    """All verified facts per scheme: seed rows + official facts (quote-verified)."""
    out: dict[str, list[str]] = {}
    for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open()):
        out.setdefault(r["scheme_id"], []).append(f"Q: {r['instruction']} A: {r['response']}")
    off = ROOT / "data" / "official_facts.jsonl"
    for r in (map(json.loads, off.open()) if off.exists() else []):
        out.setdefault(r["scheme_id"], []).append(f"Q: {r['instruction']} A: {r['response']} (official: {r['fact_source']})")
    return {k: "\n".join(v) for k, v in out.items()}


def upload_rows(rows: list[dict], path: Path) -> None:
    facts = scheme_facts()
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps({
        "id": r["id"], "scheme_id": r["scheme_id"], "lang": r["lang"], "instruction": r["instruction"],
        "response": clean(r["response"]), "scheme_facts": facts[r["scheme_id"]],
        "official_portal": r["official_portal"]}, ensure_ascii=False) + "\n" for r in rows))


def cmd_prepare() -> None:
    rows = [json.loads(l) for l in (ROOT / "data" / "final_verified.jsonl").open()]
    rng = random.Random(0)
    n = len(rows)
    by = Counter(r["lang"] for r in rows)
    quota = {k: round(30 * v / n) for k, v in by.items()}
    quota[max(quota, key=quota.get)] += 30 - sum(quota.values())
    pick = []
    for lang, q in quota.items():
        pick += rng.sample([r for r in rows if r["lang"] == lang], q)
    upload_rows(pick, SAMPLE)
    print(SAMPLE, len(pick), dict(Counter(r["lang"] for r in pick)), dict(Counter(r["origin"] for r in pick)))


def wait_ready(fn, tries: int = 40):
    for _ in range(tries):
        try:
            return fn()
        except Exception as e:
            if any(w in str(e).lower() for w in ("process", "not ready", "pending", "upload")):
                time.sleep(15)
                continue
            raise
    raise RuntimeError("dataset never became ready")


def cmd_estimate() -> None:
    cl = c()
    out = {}
    for cfg in CONFIGS:
        for rep in REPS:
            k = f"{cfg}_r{rep}"
            if f"{k}_dataset_id" not in state():
                d = dump(cl.datasets.upload_file(SAMPLE, name=f"yojana-sweep-{k}"))
                save(**{f"{k}_dataset_id": d.get("dataset_id") or d.get("id")})
            ds = state()[f"{k}_dataset_id"]
            r = dump(wait_ready(lambda: cl.datasets.adapt(ds, estimate=True, **params(cfg))))
            out[k] = r.get("estimatedCreditsConsumed")
            save(**{f"{k}_estimate": out[k]})
    print(json.dumps(out), "total", sum(v or 0 for v in out.values()))


def cmd_run() -> None:
    cl = c()
    for cfg in CONFIGS:
        for rep in REPS:
            k = f"{cfg}_r{rep}"
            est = state().get(f"{k}_estimate")
            if est is None or est >= 15:
                sys.exit(f"{k}: estimate {est} needs the owner's OK")
            if f"{k}_output_dataset_id" in state():
                continue
            r = dump(cl.datasets.adapt(state()[f"{k}_dataset_id"], **params(cfg),
                                       job_specification={"idempotency_key": f"yojana-sweep-{k}-v2"}))
            save(**{f"{k}_output_dataset_id": r.get("dataset_id")})
            print(k, r.get("dataset_id"))


def wait_done(cl, ids: list[str]) -> None:
    last, t0 = None, time.time()
    while True:
        st = [dump(cl.datasets.get(i)).get("status") for i in ids]
        summary = dict(Counter(st))
        if summary != last or int(time.time() - t0) % 300 < 30:
            print(f"[wait] {int(time.time() - t0) // 60} min: {summary}", flush=True)
            last = summary
        if all(s not in ("running", "pending", "queued", "awaiting_input") for s in st):
            return
        time.sleep(30)


def download(cl, k: str, out: Path) -> tuple[list[dict], dict]:
    ev = dump(cl.datasets.get_evaluation(state()[f"{k}_dataset_id"]))
    (ROOT / "results" / f"adaption_eval_{k}.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n")
    raw = cl.datasets.download(state()[f"{k}_output_dataset_id"], file_format="jsonl")
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(raw.read())
    return [json.loads(l) for l in out.open()], ev.get("quality", {})


class Gate:
    """Number, claim, language gates + official URL line for one adapted answer (METHOD.md Phase 1b)."""

    def __init__(self) -> None:
        self.sup = Support()
        self.seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
        self.raw = {r["scheme_id"]: r for r in map(json.loads, (ROOT / "data" / "raw" / "wikipedia.jsonl").open())}
        self.off: dict[str, list[dict]] = {}
        off = ROOT / "data" / "official_facts.jsonl"
        for r in (map(json.loads, off.open()) if off.exists() else []):
            self.off.setdefault(r["scheme_id"], []).append(r)
        for sid, rs in self.off.items():  # official numbers count as supported (P1-6)
            for r in rs:
                self.sup.pool.setdefault(sid, set()).update(numbers(r["fact_quote"]))
        self.c = Adaption(timeout=180, max_retries=1)

    def evidence(self, sid: str) -> str:
        rows = [f"Q: {r['instruction']}\nA: {r['response']}" for r in self.seed if r["scheme_id"] == sid]
        art = self.raw[sid]
        texts = [art["en"]["text"]] + ([art["hi"]["text"]] if art["hi"] else [])
        off = [f"- {r['fact_quote']} ({r['fact_source']})" for r in self.off.get(sid, [])]
        return ("SEED FACTS:\n" + "\n".join(rows) + ("\n\nOFFICIAL PAGE FACTS:\n" + "\n".join(off) if off else "")
                + "\n\nSOURCE ARTICLES:\n" + "\n\n".join(texts))

    def __call__(self, row: dict, answer: str) -> tuple[str | None, dict]:
        sid, want = row["scheme_id"], row["lang"]
        a0 = clean(answer or "")
        log = {"id": row["id"], "lang": want, "a_lang": lang3(a0), "words_before": nwords(a0),
               "unsupported_numbers_before": self.sup.unsupported(sid, a0)}
        if not a0:
            return None, {**log, "status": "dropped", "why": "empty"}
        if log["a_lang"] != want:
            return None, {**log, "status": "dropped", "why": "language mismatch"}
        a1, ns, _ = number_gate(self.sup, sid, None, a0)
        if a1 is None:
            return None, {**log, "status": "dropped", "why": "unsupported numbers"}
        ev = self.evidence(sid)
        sents = split(a1)
        labels = check(self.c, ev, sents)
        if "error" in labels:
            return None, {**log, "status": "dropped", "why": "claim checker error", "labels": labels}
        kept = [s for s, l in zip(sents, labels) if l != "unsupported"]
        removed = [s for s, l in zip(sents, labels) if l == "unsupported"]
        body = "\n".join(kept) if "\n" in a1 else " ".join(kept)
        if len(body.split()) < MIN_WORDS or "supported" not in labels:
            return None, {**log, "status": "dropped", "why": "claim gate: too little supported text", "labels": labels}
        after = check(self.c, ev, kept) if removed else labels
        final = with_source(body, "hi" if want == "hi" else "en", row["official_portal"])
        return final, {**log, "status": "repaired" if (removed or ns != "kept") else "kept", "labels": labels,
                       "after_labels": [] if "error" in after else after, "removed": removed,
                       "unsupported_numbers_after": self.sup.unsupported(sid, final), "words_after": nwords(final),
                       "lang_after": lang3(final)}


def gate_table(logs: list[dict]) -> dict:
    ok = [l for l in logs if l["status"] in ("kept", "repaired")]
    before = [x for l in logs for x in l.get("labels", []) if x != "error"]
    after = [x for l in ok for x in l.get("after_labels", [])]
    return {"rows": len(logs), "kept_unchanged": sum(l["status"] == "kept" for l in logs),
            "repaired": sum(l["status"] == "repaired" for l in logs),
            "dropped": sum(l["status"] == "dropped" for l in logs),
            "pct_dropped": pct(sum(l["status"] == "dropped" for l in logs), len(logs)),
            "dropped_why": dict(Counter(l.get("why") for l in logs if l["status"] == "dropped")),
            "pct_rows_unsupported_numbers_before": pct(sum(bool(l["unsupported_numbers_before"]) for l in logs), len(logs)),
            "pct_rows_unsupported_numbers_after": pct(sum(bool(l.get("unsupported_numbers_after")) for l in ok), len(ok)),
            "pct_sentences_unsupported_before": pct(before.count("unsupported"), len(before)),
            "pct_sentences_unsupported_after": pct(after.count("unsupported"), len(after)),
            "pct_language_match_before": pct(sum(l["a_lang"] == l["lang"] for l in logs), len(logs)),
            "answer_words_median_before": sorted(l["words_before"] for l in logs)[len(logs) // 2],
            "answer_words_median_after": (sorted(l["words_after"] for l in ok)[len(ok) // 2] if ok else None)}


def cmd_collect() -> None:
    cl = c()
    keys = [f"{cfg}_r{rep}" for cfg in CONFIGS for rep in REPS]
    wait_done(cl, [state()[f"{k}_output_dataset_id"] for k in keys])
    src = {r["id"]: r for r in map(json.loads, SAMPLE.open())}
    g = Gate()
    per = {}
    for k in keys:
        rows, q = download(cl, k, ROOT / "data" / "sweep" / f"{k}.jsonl")
        pw = sorted(len(str(r.get("enhanced_prompt") or r.get("instruction") or "").split()) for r in rows)

        def one(r):
            base = {**src[r["id"]], "official_portal": src[r["id"]]["official_portal"]}
            return g(base, r.get("enhanced_completion"))[1]
        logs = run_rows(f"sweep gate {k}", rows, key=lambda r: r["id"], fn=one,
                        ckpt=ROOT / "results" / "checkpoints" / f"sweep_gate_{k}.jsonl",
                        kept=lambda l: l["status"] != "dropped")
        (ROOT / "results" / f"sweep_gate_log_{k}.jsonl").write_text(
            "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
        per[k] = {"adaption": q, "prompt_words_median": pw[len(pw) // 2], "prompt_words_max": pw[-1], **gate_table(logs)}
        print(k, json.dumps(per[k]["adaption"]), "drop", per[k]["pct_dropped"], "prompt", per[k]["prompt_words_median"])
    summary = {}
    for cfg in CONFIGS:
        rs = [per[f"{cfg}_r{rep}"] for rep in REPS]
        summary[cfg] = {"gains": [r["adaption"].get("improvement_percent") for r in rs],
                        "mean_gain": round(sum(r["adaption"].get("improvement_percent") or 0 for r in rs) / len(rs), 1),
                        "scores": [f"{r['adaption'].get('score_before')}->{r['adaption'].get('score_after')} "
                                   f"{r['adaption'].get('grade_after')}" for r in rs],
                        "mean_drop_pct": round(sum(r["pct_dropped"] for r in rs) / len(rs), 1),
                        "prompt_words_median": max(r["prompt_words_median"] for r in rs),
                        "unsupported_sentences_after": [r["pct_sentences_unsupported_after"] for r in rs]}
    ok = {k: v for k, v in summary.items() if v["prompt_words_median"] < 50}
    best_drop = min(v["mean_drop_pct"] for v in ok.values())
    near = {k: v for k, v in ok.items() if v["mean_drop_pct"] <= best_drop + 10}
    winner = max(near, key=lambda k: (near[k]["mean_gain"], -near[k]["mean_drop_pct"]))
    out = {"per_run": per, "per_config": summary, "rule": "METHOD.md Phase 1b choice rule", "winner": winner}
    (ROOT / "results" / "sweep_summary.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=1, ensure_ascii=False), "\nWINNER", winner)


def cmd_full_estimate(cfg: str) -> None:
    rows = [json.loads(l) for l in (ROOT / "data" / "final_verified.jsonl").open()]
    upload_rows(rows, FULL)
    cl = c()
    if "full_dataset_id" not in state():
        d = dump(cl.datasets.upload_file(FULL, name="yojana-final-verified"))
        save(full_dataset_id=d.get("dataset_id") or d.get("id"), full_config=cfg)
    r = dump(wait_ready(lambda: cl.datasets.adapt(state()["full_dataset_id"], estimate=True, **params(cfg))))
    save(full_estimate=r.get("estimatedCreditsConsumed"))
    print(json.dumps({"config": cfg, "rows": len(rows), "credits": r.get("estimatedCreditsConsumed"),
                      "minutes": r.get("estimatedMinutes")}))


def cmd_full_run(cfg: str, approved: float | None) -> None:
    est = state().get("full_estimate")
    if est is None or approved is None or est > approved:
        sys.exit(f"full run estimate {est}: needs the owner's OK (pass --approved N, N = credits the owner approved)")
    save(full_approved_credits=approved)
    r = dump(c().datasets.adapt(state()["full_dataset_id"], **params(cfg),
                                job_specification={"idempotency_key": f"yojana-final-v2-{cfg}-v1"}))
    save(full_output_dataset_id=r.get("dataset_id"))
    print(json.dumps(r)[:300])


def cmd_full_collect(cfg: str) -> None:
    cl = c()
    wait_done(cl, [state()["full_output_dataset_id"]])
    ev = dump(cl.datasets.get_evaluation(state()["full_dataset_id"]))
    (ROOT / "results" / "adaption_eval_final_v2.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n")
    raw = cl.datasets.download(state()["full_output_dataset_id"], file_format="jsonl")
    outp = ROOT / "data" / "adaption_final_v2_raw.jsonl"
    outp.write_bytes(raw.read())
    adapted = {r["id"]: r for r in map(json.loads, outp.open())}
    verified = [json.loads(l) for l in (ROOT / "data" / "final_verified.jsonl").open()]
    g = Gate()

    def one(v):
        a = adapted.get(v["id"])
        if a is None:
            return v, {"id": v["id"], "status": "dropped", "why": "missing from Adaption output", "lang": v["lang"],
                       "a_lang": None, "words_before": 0, "unsupported_numbers_before": []}
        ans, log = g(v, a.get("enhanced_completion"))
        if ans is None:  # keep the pre-Adaption verified version
            return {**v, "final_v2": "kept_verified_original"}, log
        return {**v, "response": ans, "origin": v["origin"] + "+adaption_v2", "final_v2": log["status"],
                "adaption_question": a.get("enhanced_prompt")}, log
    res = run_rows("final_v2 gate", verified, key=lambda v: v["id"], fn=lambda v: list(one(v)),
                   ckpt=ROOT / "results" / "checkpoints" / "final_v2_gate.jsonl",
                   kept=lambda v: v[0].get("final_v2") != "kept_verified_original")
    rows = [r for r, _ in res]
    logs = [l for _, l in res]
    # Deviation (METHOD.md): unsupported numbers in the FINAL text count as a failed gate, so the row
    # keeps its pre-Adaption verified version (the claim gate's re-join can move list markers mid-line).
    vby = {v["id"]: v for v in verified}
    for i, (r, l) in enumerate(zip(rows, logs)):
        if r.get("final_v2") in ("kept", "repaired") and g.sup.unsupported(r["scheme_id"], clean(r["response"])):
            rows[i] = {**vby[r["id"]], "final_v2": "kept_verified_original"}
            logs[i] = {**l, "status": "dropped", "why": "unsupported numbers after re-join (final check)"}
    (ROOT / "data" / "final_v2.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (ROOT / "results" / "final_v2_gate_log.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
    sup = g.sup
    n = len(rows)
    report = {"config": cfg, "adaption": ev.get("quality", {}),
              "note": "Adaption's score is of its own raw output, before our gates.",
              **gate_table(logs),
              "pct_rows_adapted_version_kept": pct(sum(r.get("final_v2") in ("kept", "repaired") for r in rows), n),
              "final_v2_rows": n,
              "pct_adapted_kept_by_lang": {lg: pct(sum(r.get("final_v2") in ("kept", "repaired") for r in rows if r["lang"] == lg),
                                                   sum(r["lang"] == lg for r in rows)) for lg in ("hi", "en", "hinglish")},
              "rows_by_lang": dict(Counter(r["lang"] for r in rows)),
              "final_v2_pct_rows_unsupported_numbers": pct(sum(bool(sup.unsupported(r["scheme_id"], clean(r["response"])))
                                                               for r in rows), n),
              "final_v2_pct_language_match": pct(sum(lang3(r["response"]) == r["lang"] for r in rows), n),
              "final_v2_pct_url_line": pct(sum(r["response"].rstrip().endswith(r["official_portal"]) for r in rows), n),
              "final_v2_answer_words_median": sorted(nwords(r["response"]) for r in rows)[n // 2]}
    (ROOT / "results" / "final_v2_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    if cmd == "full_run":
        cfg, *flags = rest
        approved = float(flags[flags.index("--approved") + 1]) if "--approved" in flags else None
        cmd_full_run(cfg, approved)
    else:
        globals()[f"cmd_{cmd}"](*rest)
