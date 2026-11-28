"""Phase 1: grow the dataset with Adaption, one adapt job per question style (METHOD.md, Phase 1).

  uv run python scripts/grow_adaption.py upload STYLE [--probe]   # build + upload data/upload/grow_STYLE.jsonl
  uv run python scripts/grow_adaption.py estimate STYLE [--probe]  # credits only, starts nothing
  uv run python scripts/grow_adaption.py adapt STYLE [--probe]     # spends credits
  uv run python scripts/grow_adaption.py status
  uv run python scripts/grow_adaption.py download STYLE [--probe]  # -> data/grow/STYLE.jsonl + results/adaption_eval_grow_STYLE.json

STYLE: colloquial | hinglish | scenario | english. --probe = 12 rows only.
Input: data/grow/questions_STYLE.jsonl (scripts/make_questions.py).
State: results/adaption_state_phase1.json. Reads ADAPTION_API_KEY from .env (never printed).
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

STATE = ROOT / "results" / "adaption_state_phase1.json"
MAPPING = {"prompt": "instruction", "completion": "response", "context": ["scheme_facts", "official_portal"]}
# prompt_rephrase OFF (METHOD.md P1-1): the prompt column must stay the user's question only.
RECIPES = {"recipe_specification": {"recipes": {"deduplication": True, "prompt_rephrase": False,
                                                "reasoning_traces": False}}}

COMMON = (
    "You write training data for a helpline about Indian central government welfare schemes. "
    "Users are rural, first-time applicants with little schooling. "
    "The prompt is only the user's question; it is already written in the right style, so do not "
    "rewrite it. {style} "
    "ANSWER RULES: (a) Answer in {answer_lang}. (b) 60 to 110 words, short simple sentences, "
    "everyday words, no headings, no tables, no lists. (c) First sentence answers the question "
    "directly. (d) Use ONLY facts stated in the context column scheme_facts; never add an amount, "
    "age, date, document, helpline number or rule that is not there. If the facts do not answer "
    "part of the question, say so plainly and tell the user to check the official website. "
    "(e) Last line exactly: '{source_word}: ' followed by the official_portal value from the context."
)
STYLES = {
    "colloquial": dict(
        style="Questions are in informal spoken Hindi, possibly misspelled.",
        answer_lang="simple Hindi in Devanagari script", source_word="स्रोत"),
    "hinglish": dict(
        style="Questions are Hindi typed in Roman script (Hinglish).",
        answer_lang="simple Hinglish, i.e. Hindi written in Roman (Latin) script, with no Devanagari "
                    "characters", source_word="Source"),
    "scenario": dict(
        style="Questions describe the user's own situation and ask whether they are eligible or what they get.",
        answer_lang="the same language as the question (Hindi in Devanagari script, or plain English); "
                    "say clearly whether the person seems eligible according to the facts, or what is "
                    "not known", source_word="स्रोत for Hindi or Source for English"),
    "english": dict(
        style="Questions are in plain English.",
        answer_lang="plain simple English", source_word="Source"),
}


COMMON_B = (
    "You write answers for a helpline about Indian central government welfare schemes. Users are rural, "
    "first-time applicants with little schooling. The prompt is only the user's question; do not rewrite it. "
    "{style} Write a complete, helpful answer in {answer_lang}: 60 to 110 words, short simple sentences, "
    "everyday words, no headings, tables or lists. Answer the question directly in the first sentence, then "
    "add what the user most needs to know next (who is eligible, the benefit, where or how to apply), using "
    "the facts in the context column scheme_facts. Never invent an amount, age limit, date, document or "
    "helpline number."
)
VARIANT = __import__("os").environ.get("BLUEPRINT", "A")  # A = first blueprint, B = METHOD.md P1-4


def blueprint(style: str) -> str:
    if VARIANT == "B":
        st = dict(STYLES[style])
        st["answer_lang"] = st["answer_lang"].split(";")[0]
        return COMMON_B.format(**st)
    return COMMON.format(**STYLES[style])


def plan(style: str) -> dict:
    return {**RECIPES, "brand_controls": {"length": "detailed", "blueprint": blueprint(style)}}


def c() -> Adaption:
    return Adaption(timeout=120, max_retries=2)


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw) -> None:
    STATE.write_text(json.dumps({**state(), **kw}, indent=2) + "\n")


def dump(o):
    return o.model_dump(mode="json") if hasattr(o, "model_dump") else o


def key(style: str, probe: bool) -> str:
    return f"{style}{'_probe' if probe else ''}{'_B' if VARIANT == 'B' else ''}"


def build(style: str, probe: bool) -> Path:
    """Upload rows: prompt = styled user question only; context = scheme_facts + official_portal."""
    rows = [json.loads(l) for l in (ROOT / "data" / "grow" / f"questions_{style}.jsonl").open()]
    if probe:
        rows = random.Random(0).sample(rows, 12)
    out = ROOT / "data" / "upload" / f"grow_{key(style, probe)}.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_text("".join(json.dumps({
        "id": r["id"], "scheme_id": r["scheme_id"], "instruction": r["instruction"], "response": r["response"],
        "scheme_facts": r["scheme_facts"], "official_portal": r["official_portal"]},
        ensure_ascii=False) + "\n" for r in rows))
    return out


def cmd_upload(style: str, probe: bool) -> None:
    path = build(style, probe)
    # leak gate on the upload itself (Phase 0): it must be 0
    import subprocess
    if subprocess.run([sys.executable, str(ROOT / "scripts" / "leak_check.py"), str(path.relative_to(ROOT))]).returncode:
        sys.exit("leak in upload: stop")
    d = dump(c().datasets.upload_file(path, name=f"yojana-grow-{key(style, probe)}"))
    save(**{f"{key(style, probe)}_dataset_id": d.get("dataset_id") or d.get("id")})
    print(json.dumps({k: v for k, v in d.items() if k in ("dataset_id", "id", "name", "status", "row_count")}))


def cmd_estimate(style: str, probe: bool) -> None:
    ds = state()[f"{key(style, probe)}_dataset_id"]
    for _ in range(20):  # upload may still be processing
        try:
            r = dump(c().datasets.adapt(ds, column_mapping=MAPPING, estimate=True, **plan(style)))
            break
        except Exception as e:
            if "process" in str(e).lower() or "not ready" in str(e).lower():
                time.sleep(15)
                continue
            raise
    est = {"credits": r.get("estimatedCreditsConsumed", r.get("estimated_credits_consumed")),
           "minutes": r.get("estimatedMinutes", r.get("estimated_minutes"))}
    save(**{f"{key(style, probe)}_estimate": est})
    print(json.dumps({"job": key(style, probe), **est}))


def cmd_adapt(style: str, probe: bool) -> None:
    k = key(style, probe)
    est = state().get(f"{k}_estimate", {}).get("credits")
    if est is None or est >= 15:
        sys.exit(f"estimate {est}: needs the owner's OK (rule: auto-approve < 15 credits only)")
    r = dump(c().datasets.adapt(state()[f"{k}_dataset_id"], column_mapping=MAPPING, **plan(style),
                                job_specification={"idempotency_key": f"yojana-grow-{k}-v2"}))
    save(**{f"{k}_run": r, f"{k}_output_dataset_id": r.get("dataset_id")})
    print(json.dumps(r)[:600])


def cmd_status() -> None:
    s = state()
    for k, v in s.items():
        if k.endswith("_dataset_id") and not k.endswith("output_dataset_id"):
            try:
                d = dump(c().datasets.get(v))
                print(k, v, d.get("status"), d.get("row_count"), str(d.get("progress", ""))[:80])
            except Exception as e:
                print(k, "ERR", str(e)[:200])


def cmd_download(style: str, probe: bool) -> None:
    k = key(style, probe)
    s = state()
    cl = c()
    ev = dump(cl.datasets.get_evaluation(s[f"{k}_dataset_id"]))
    (ROOT / "results" / f"adaption_eval_grow_{k}.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False) + "\n")
    out_id = s.get(f"{k}_output_dataset_id") or s[f"{k}_dataset_id"]
    raw = cl.datasets.download(out_id, file_format="jsonl")
    data = raw.read() if hasattr(raw, "read") else raw.content if hasattr(raw, "content") else raw
    if isinstance(data, str) and data.startswith("http"):
        import httpx
        data = httpx.get(data, timeout=120).content
    out = ROOT / "data" / "grow" / f"{k}.jsonl"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(data if isinstance(data, bytes) else str(data).encode())
    rows = [json.loads(l) for l in out.open()]
    pw = sorted(len(str(r.get("enhanced_prompt") or r.get("instruction") or "").split()) for r in rows)
    aw = sorted(len(str(r.get("enhanced_completion") or "").split()) for r in rows)
    stats = {"rows": len(rows), "prompt_words_median": pw[len(pw) // 2], "prompt_words_max": pw[-1],
             "answer_words_median": aw[len(aw) // 2], "quality": ev.get("quality", {})}
    save(**{f"{k}_download": stats})
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    probe = "--probe" in rest
    rest = [a for a in rest if a != "--probe"]
    {"upload": cmd_upload, "estimate": cmd_estimate, "adapt": cmd_adapt, "download": cmd_download}.get(
        cmd, lambda *a: cmd_status())(*([rest[0], probe] if cmd != "status" else []))
