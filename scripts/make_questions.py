"""Phase 1 (METHOD.md deviation P1-1): write styled user questions for each seed row.

  uv run python scripts/make_questions.py            # all four styles -> data/grow/questions_{style}.jsonl

One call per scheme and style (qwen3.5-397b via Adaption's chat API). The model sees only
that scheme's seed rows. Kept only if: language == style target (3-way detector), not a
near-copy of the seed question (Jaccard < 0.9), and no leak (Phase 0). Log:
results/question_gen_log.jsonl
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
from build_verified import lang3, target_lang  # noqa: E402
from leak_check import jac, load_tests, row_leaks, words  # noqa: E402

from adaption import Adaption  # noqa: E402

MODEL = "qwen3.5-397b"
STYLE_TEXT = {
    "colloquial": "everyday spoken Hindi in Devanagari script, as a rural person with little schooling would "
                  "type it on a phone: informal words (पैसा, कागज, कितना मिलेगा, कैसे मिलेगा), and one or two "
                  "realistic spelling slips (a missing nukta or matra, e.g. योजाना, किसन, बिमा).",
    "hinglish": "Hinglish: Hindi typed in Roman (Latin) script as on WhatsApp, e.g. 'pm kisan me saal ka "
                "kitna paisa milta hai?'. No Devanagari characters, and not English sentences.",
    "scenario": "a first-person situation: 'am I / is my mother eligible if ...' or 'I am a ..., will I get ...'. "
                "Give one or two personal details that matter for this scheme (job, family, land, house, "
                "bank account), WITHOUT any new number (no ages, incomes or amounts unless that exact number "
                "is in the original question or answer). Write it in {lang}.",
    "english": "plain, simple English, as a first-time applicant with basic English would ask it.",
}
PROMPT = """You help build training data for a helpline about Indian government welfare schemes.
Rewrite each user question below in this style: {style}

Rules:
- Keep the same scheme and ask for the same information, so that the given answer still answers it.
- Do not add any fact, number, amount, age or date that is not in that question or its answer.
- One question per item, short (under 35 words), sounding like a real person.

Items (id, original question, its answer):
{items}

Return only JSON: {{"questions": [{{"id": "...", "question": "..."}}, ...]}} with one entry per item, same ids."""


def rewrite(c: Adaption, style: str, rows: list[dict]) -> dict[str, str]:
    items = "\n".join(f"- id={r['id']} | Q: {r['instruction']} | A: {r['response']}" for r in rows)
    lang = {"hi": "simple Hindi (Devanagari script)", "en": "simple English"}
    style_text = STYLE_TEXT[style]
    if style == "scenario":  # language follows each seed row, so ask per language group
        style_text = style_text.format(lang=lang[rows[0]["lang"]])
    raw = chat(c, MODEL, [{"role": "user", "content": PROMPT.format(style=style_text, items=items)}],
               max_tokens=4000, reasoning_effort="none", response_format={"type": "json_object"})
    try:
        qs = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))["questions"]
        return {str(q["id"]): str(q["question"]).strip() for q in qs if q.get("question")}
    except Exception:
        return {}


def main() -> None:
    seed = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").open()]
    facts: dict[str, list[str]] = {}
    for r in seed:
        facts.setdefault(r["scheme_id"], []).append(f"Q: {r['instruction']} A: {r['response']}")
    tests = load_tests()
    c = Adaption(timeout=180, max_retries=1)
    batches = []
    for style in STYLE_TEXT:
        for sid in sorted({r["scheme_id"] for r in seed}):
            rows = [r for r in seed if r["scheme_id"] == sid]
            groups = [[r for r in rows if r["lang"] == l] for l in ("hi", "en")] if style == "scenario" else [rows]
            batches += [(style, g) for g in groups if g]
    with ThreadPoolExecutor(8) as ex:
        outs = list(ex.map(lambda b: (b, rewrite(c, *b)), batches))
    logs, kept = [], {s: [] for s in STYLE_TEXT}
    for (style, rows), got in outs:
        for r in rows:
            q = got.get(r["id"], "")
            want = target_lang(style, r["lang"])
            why = None
            if not q:
                why = "no question returned"
            elif lang3(q) != want:
                why = f"language {lang3(q)} != {want}"
            elif jac(words(q), words(r["instruction"])) >= 0.9:
                why = "near-copy of the seed question"
            else:
                row = {"id": r["id"], "scheme_id": r["scheme_id"], "instruction": q}
                if row_leaks(row, tests)[0]:
                    why = "leak"
            logs.append({"style": style, "id": r["id"], "seed_question": r["instruction"], "question": q,
                         "kept": why is None, "why": why})
            if why is None:
                kept[style].append({"id": r["id"], "scheme_id": r["scheme_id"], "style": style, "target_lang": want,
                                    "instruction": q, "response": r["response"], "seed_question": r["instruction"],
                                    "scheme_facts": "\n".join(facts[r["scheme_id"]]),
                                    "official_portal": r["official_portal"]})
    (ROOT / "data" / "grow").mkdir(exist_ok=True)
    for style, rows in kept.items():
        (ROOT / "data" / "grow" / f"questions_{style}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (ROOT / "results" / "question_gen_log.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in logs))
    summary = {s: {"kept": len(kept[s]), "rejected": {}} for s in STYLE_TEXT}
    for l in logs:
        if not l["kept"]:
            summary[l["style"]]["rejected"][l["why"]] = summary[l["style"]]["rejected"].get(l["why"], 0) + 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
