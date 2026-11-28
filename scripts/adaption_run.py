"""Adaption steps for Yojana Sahayak. Reads ADAPTION_API_KEY from .env (never printed).

  uv run python scripts/adaption_run.py upload      # upload data/seed.jsonl (test set is never uploaded)
  uv run python scripts/adaption_run.py estimate    # credit quotes only, starts nothing
  uv run python scripts/adaption_run.py adapt PLAN  # start the run (spends credits)
  uv run python scripts/adaption_run.py status
  uv run python scripts/adaption_run.py eval        # -> results/adaption_eval.json
  uv run python scripts/adaption_run.py download    # -> data/improved.jsonl

State (dataset id, run id) is kept in results/adaption_state.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402  (needs the env loaded first)

SEED = ROOT / "data" / "seed.jsonl"
TEST = ROOT / "data" / "test.jsonl"
UPLOAD = ROOT / "data" / "upload" / "seed_for_adaption.jsonl"
STATE = ROOT / "results" / "adaption_state.json"

COLUMN_MAPPING = {"prompt": "instruction", "completion": "response"}

BLUEPRINT = (
    "You write answers for a Hindi helpline about Indian government welfare schemes. "
    "Readers are rural, first-time applicants who may have little schooling. "
    "Rules: (1) Answer in the same language as the question: Hindi questions get "
    "Hindi in Devanagari script; English questions get plain English. (2) Use short, "
    "simple sentences and everyday words (e.g. 'पैसा', 'कागज़', 'उम्र'), not formal or "
    "Sanskritised Hindi. (3) Keep every number, amount, age limit, date and website "
    "exactly as in the original answer. Never invent amounts, dates, eligibility "
    "rules or documents that are not in the original answer. (4) Answer the question "
    "directly in the first sentence. (5) If useful, end by telling the reader to check "
    "the official website or ask at the bank, post office, gram panchayat or Common "
    "Service Centre."
)
BRAND = {"length": "concise", "blueprint": BLUEPRINT}
RECIPES = {"recipe_specification": {"recipes": {"deduplication": True, "prompt_rephrase": True,
                                                "reasoning_traces": False}}}

# Candidate plans. "estimate" prices each one; "adapt PLAN" runs one.
PLANS = {
    "adapt_only": {**RECIPES, "brand_controls": BRAND},
    "adapt_grounded": {**RECIPES, "brand_controls": {**BRAND, "hallucination_mitigation": True}},
    "adapt_expand200": {**RECIPES, "brand_controls": BRAND, "expand": {"similar_rows": 200}},
    "adapt_grounded_expand200": {**RECIPES,
                                 "brand_controls": {**BRAND, "hallucination_mitigation": True},
                                 "expand": {"similar_rows": 200}},
}

INVENT_PROMPT = (
    "Question-and-answer pairs in simple Hindi (Devanagari) for rural, first-time "
    "applicants about Indian central government welfare schemes such as PM-KISAN, "
    "Ayushman Bharat PM-JAY, PM Awas Yojana, Ujjwala, Jan Dhan, MGNREGA, Atal Pension, "
    "PMJJBY, PMSBY, Sukanya Samriddhi, ration cards and PM SVANidhi. Each pair covers "
    "one fact: who is eligible, what the benefit is, which documents are needed, or "
    "how and where to apply. Answers are short, exact about amounts and ages, and "
    "point to the official website."
)


def client() -> Adaption:
    return Adaption()  # reads ADAPTION_API_KEY from the environment


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw) -> None:
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps({**state(), **kw}, indent=2) + "\n")


def dump(obj) -> dict:
    return obj.model_dump(mode="json") if hasattr(obj, "model_dump") else obj


def cmd_upload() -> None:
    test_q = {json.loads(l)["question"] for l in TEST.open()}
    rows = [json.loads(l) for l in SEED.open()]
    assert not any(r["instruction"] in test_q for r in rows), "test question in seed"
    UPLOAD.parent.mkdir(exist_ok=True)
    UPLOAD.write_text("".join(json.dumps({
        "id": r["id"], "scheme_id": r["scheme_id"], "instruction": r["instruction"],
        "response": r["response"], "source_url": r["source"]["url"]}, ensure_ascii=False) + "\n"
        for r in rows))
    res = client().datasets.upload_file(UPLOAD, name="yojana-sahayak-seed")
    d = dump(res)
    save(dataset_id=d.get("dataset_id") or d.get("id"), uploaded_rows=len(rows))
    print(json.dumps(d, indent=2, ensure_ascii=False)[:1500])


def cmd_estimate() -> None:
    c, ds = client(), state()["dataset_id"]
    out = {}
    for name, plan in PLANS.items():
        try:
            r = dump(c.datasets.adapt(ds, column_mapping=COLUMN_MAPPING, estimate=True, **plan))
            out[name] = {"credits": r.get("estimatedCreditsConsumed", r.get("estimated_credits_consumed")),
                         "minutes": r.get("estimatedMinutes", r.get("estimated_minutes"))}
        except Exception as e:  # e.g. Expand not enabled for this org
            out[name] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    for n in (200, 500):
        try:
            r = dump(c.datasets.invent(rows=n, dataset_prompt=INVENT_PROMPT, estimate=True,
                                       name="yojana-sahayak-invent"))
            out[f"invent_{n}"] = {k: v for k, v in r.items() if "credit" in k.lower() or "minute" in k.lower() or k == "estimate"}
        except Exception as e:
            out[f"invent_{n}"] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    save(estimates=out)
    print(json.dumps(out, indent=2))


def cmd_adapt(plan: str) -> None:
    c, ds = client(), state()["dataset_id"]
    r = dump(c.datasets.adapt(ds, column_mapping=COLUMN_MAPPING, **PLANS[plan],
                              job_specification={"idempotency_key": f"yojana-{plan}-v1"}))
    save(run_plan=plan, run=r, output_dataset_id=r.get("dataset_id"))
    print(json.dumps(r, indent=2))


def out_id() -> str:
    """The adapt run writes to its own dataset id; fall back to the upload id."""
    return state().get("output_dataset_id") or state()["dataset_id"]


def cmd_status() -> None:
    print(json.dumps(dump(client().datasets.get_status(out_id())), indent=2))


def cmd_eval() -> None:
    r = dump(client().datasets.get_evaluation(out_id()))
    out = ROOT / "results" / "adaption_eval.json"
    out.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(r.get("quality"), indent=2), "->", out.relative_to(ROOT))


def cmd_download() -> None:
    resp = client().datasets.download(out_id(), file_format="jsonl")
    out = ROOT / "data" / "improved.jsonl"
    out.write_bytes(resp.read())
    n = sum(1 for _ in out.open())
    save(downloaded_rows=n)
    print(f"wrote {n} rows -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["status"]
    globals()[f"cmd_{cmd}"](*args)
