"""Before/after evaluation on the held-out test set (data/test.jsonl).

Same answering model, same retriever, same prompt; only the knowledge base changes:
  none     - no retrieval (what the model knows by itself)
  seed     - retrieval over data/seed.jsonl
  run1 / run2 - retrieval over a raw Adaption export
  final    - retrieval over data/final.jsonl (Adaption output after scripts/fact_gate.py)

Scoring per answer:
  * key-fact exact match: share of the question's key facts found in the answer
    (any accepted spelling; Devanagari digits and thousands separators normalised)
  * LLM judge (a different model family from the answerer, blind to the condition):
    correct 0-2, complete 0-2 (every part the question asks is answered), useful 0-2 (eligibility / documents / where to apply when relevant),
    simple 0-2 (plain language a first-time rural applicant understands),
    hallucination = the judge quotes a specific false claim
  * language_match (computed in code, not by the judge): answer script == question script
  * link: answer contains an official source link

Usage:
  uv run python scripts/evaluate.py                 # none, seed, run1, run2, final
  uv run python scripts/evaluate.py --limit 5       # quick smoke test
Writes results/eval_before_after.json, results/eval_items.jsonl, results/eval_chart.png
"""
from __future__ import annotations

import argparse
import os
import sys
import json
import random
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

from retrieval import KnowledgeBase, load_combined, load_improved, load_seed  # noqa: E402

ANSWER_MODEL = "gemma-4-26b-a4b-it"
JUDGE_MODEL = "deepseek-v4-flash"
TOP_K = 3
DEV = str.maketrans("०१२३४५६७८९", "0123456789")

SYSTEM = (
    "आप 'योजना सहायक' हैं। आप गाँव के लोगों और पहली बार आवेदन करने वालों को सरकारी योजनाएँ "
    "आसान भाषा में समझाते हैं।\n"
    "- जिस भाषा में सवाल है, उसी भाषा में जवाब दें (हिंदी सवाल का जवाब देवनागरी हिंदी में)।\n"
    "- छोटे, सीधे वाक्य लिखें। 2 से 4 वाक्य काफ़ी हैं।\n"
    "- रकम, उम्र और तारीख ठीक-ठीक लिखें। अनुमान न लगाएँ।\n"
    "- अगर 'जानकारी' दी गई है, तो सिर्फ़ उसी के आधार पर जवाब दें। अगर उसमें जवाब नहीं है, "
    "तो साफ़ कहें कि पक्की जानकारी आधिकारिक वेबसाइट से लें।\n"
    "- आख़िर में एक लाइन में 'स्रोत:' लिखकर सबसे काम का लिंक दें, अगर जानकारी में लिंक है।\n"
)

SYSTEM_EN = (
    "You are 'Yojana Sahayak'. You explain Indian government welfare schemes in simple words to "
    "rural people and first-time applicants.\n"
    "- Answer in simple English only.\n"
    "- Use short, direct sentences.\n"
    "- Give amounts, ages and dates exactly. Do not guess.\n"
    "- If 'Information' is given, answer only from it. If it does not contain the answer, say so "
    "and tell the reader to check the official website.\n"
    "- End with one line 'Source:' and the most useful link, if the information has one."
)
LANG_LINE = {"hi": "जवाब सिर्फ़ हिंदी (देवनागरी लिपि) में दें।", "en": "Answer in English only."}
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")
URLISH = re.compile(r"https?://\S+|\S+\.(?:gov|nic|org)\.in\S*|\b[A-Z]{2,}[\w-]*")


def detect_lang(text: str) -> str:
    """'hi' if at least 30% of letters are Devanagari, else 'en'. URLs and acronyms are ignored."""
    t = URLISH.sub(" ", text)
    dev, lat = len(DEVANAGARI.findall(t)), len(LATIN.findall(t))
    return "hi" if dev and dev / (dev + lat) >= 0.3 else "en"

JUDGE = """You are grading an answer from a Hindi helpline about Indian government welfare schemes.
The users are rural, first-time applicants.

Question: {question}
Facts the answer must state (ground truth; "/" separates accepted spellings): {facts}
Question type: {aspect}
Parts the question asks (each must be answered): {parts}

Answer to grade:
<<<
{answer}
>>>

Score strictly. Return only JSON with these keys, in this order:
{{"reason": "one short sentence",
  "false_claim": "",     // copy the false or contradicting claim (amount, age, date, document, rule); "" if there is none
  "correct": 0-2,        // 2 = states all ground-truth facts correctly, 1 = partly, 0 = wrong or missing
  "complete": 0-2,       // 2 = answers every listed part, 1 = some parts, 0 = none or only one of several
  "useful": 0-2,         // 2 = directly answers and, where relevant, says who is eligible / which documents / where to apply
  "simple": 0-2          // 2 = short, plain, everyday language a person with little schooling understands
}}
Extra true details that are not in the ground truth are fine and are not false claims."""


def norm(t: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", t.translate(DEV).lower())


def fact_hits(answer: str, key_facts: list[list[str]]) -> float:
    a = norm(answer)
    return sum(any(norm(alt) in a for alt in alts) for alts in key_facts) / len(key_facts)


def chat(c: Adaption, model: str, messages: list[dict], **kw) -> str:
    for attempt in range(4):
        try:
            r = c.chat.completions.create(model=model, messages=messages, temperature=0, seed=7, **kw)
            return r.choices[0].message.content or ""
        except Exception as e:  # transient API errors: retry a few times
            if attempt == 3:
                return f"<<error: {type(e).__name__}>>"
    return ""


LOCAL = os.environ.get("ANSWER_BACKEND", "")  # "llama:http://127.0.0.1:8080" = local llama-server (Phase 2)


def local_chat(messages: list[dict], max_tokens: int) -> str:
    """Same messages, greedy decoding, via a local llama-server (OpenAI-compatible endpoint)."""
    import httpx
    url = LOCAL.split(":", 1)[1].rstrip("/") + "/v1/chat/completions"
    for attempt in range(3):
        try:
            r = httpx.post(url, json={"messages": messages, "temperature": 0, "top_k": 1, "seed": 7,
                                      "max_tokens": max_tokens}, timeout=1800)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"] or ""
        except Exception as e:
            if attempt == 2:
                return f"<<error: {type(e).__name__}>>"
    return ""


def answer_chat(c: Adaption, msgs: list[dict]) -> str:
    return local_chat(msgs, 400) if LOCAL else chat(c, ANSWER_MODEL, msgs, max_tokens=400)


def answer(c: Adaption, kb: KnowledgeBase | None, q: str) -> tuple[str, list[str]]:
    lang = detect_lang(q)
    hi = lang == "hi"
    msgs = [{"role": "system", "content": SYSTEM if hi else SYSTEM_EN}]
    hits = []
    if kb is not None:
        hits = kb.search(q, TOP_K)
        if hi:
            ctx = "\n\n".join(f"[{i + 1}] प्रश्न: {h['instruction']}\nउत्तर: {h['response']}\nलिंक: {h['link']}"
                              for i, h in enumerate(hits))
            user = f"जानकारी:\n{ctx}\n\nसवाल: {q}\n\n{LANG_LINE[lang]}"
        else:
            ctx = "\n\n".join(f"[{i + 1}] Q: {h['instruction']}\nA: {h['response']}\nLink: {h['link']}"
                              for i, h in enumerate(hits))
            user = f"Information (may be in Hindi):\n{ctx}\n\nQuestion: {q}\n\n{LANG_LINE[lang]}"
    else:
        user = f"{'सवाल' if hi else 'Question'}: {q}\n\n{LANG_LINE[lang]}"
    msgs.append({"role": "user", "content": user})
    out = answer_chat(c, msgs)
    if detect_lang(out) != lang:  # one retry with a stricter instruction
        msgs.append({"role": "assistant", "content": out})
        msgs.append({"role": "user", "content": ("Rewrite your answer in English only."
                                                  if lang == "en" else "अपना जवाब सिर्फ़ हिंदी में दोबारा लिखें।")})
        out = answer_chat(c, msgs)
    return out, [h["id"] for h in hits]


def judge(c: Adaption, item: dict, ans: str) -> dict:
    facts = "; ".join("/".join(a) for a in item["key_facts"])
    raw = chat(c, JUDGE_MODEL, [{"role": "user", "content": JUDGE.format(
        question=item["question"], facts=facts, aspect=item["aspect"],
        parts="; ".join(item.get("parts", [])) or "-", answer=ans)}],
        max_tokens=2000, reasoning_effort="low", response_format={"type": "json_object"})
    try:
        j = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        out = {k: j.get(k) for k in ("correct", "complete", "useful", "simple", "false_claim", "reason")}
        out["hallucination"] = int(bool((j.get("false_claim") or "").strip()))
        return out
    except Exception:
        return {"error": raw[:200]}


def run_condition(c: Adaption, name: str, kb, items: list[dict]) -> list[dict]:
    def one(it):
        ans, ids = answer(c, kb, it["question"])
        j = judge(c, it, ans)
        return {"id": it["id"], "condition": name, "lang": it["lang"], "aspect": it["aspect"],
                "kind": it.get("kind"), "n_parts": len(it.get("parts", [])),
                "question": it["question"], "answer": ans, "retrieved": ids,
                "fact_match": fact_hits(ans, it["key_facts"]),
                "answer_lang": detect_lang(ans),
                "language_match": int(detect_lang(ans) == detect_lang(it["question"])),
                "has_link": bool(re.search(r"https?://|\.gov\.in|\.nic\.in", ans)), "judge": j}
    from jobs import run_rows  # progress every 50, checkpoint, 8-16 workers
    tag = os.environ.get("EVAL_CKPT_TAG", "")
    return run_rows(f"eval {name}", items, key=lambda it: it["id"], fn=one,
                    ckpt=ROOT / "results" / "checkpoints" / f"eval_{name}{tag}.jsonl",
                    kept=lambda r: "error" not in r["judge"])


def score(r: dict) -> float | None:
    """One 0-1 number per answer: mean of the judge's four 0-2 scores, scaled."""
    j = r["judge"]
    if "error" in j:
        return None
    return (j["correct"] + j["complete"] + j["useful"] + j["simple"]) / 8


def summarise(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r["judge"]]
    mean = lambda xs: round(statistics.mean(xs), 4) if xs else None  # noqa: E731
    return {
        "n": len(rows), "judged": len(ok),
        "fact_match": mean([r["fact_match"] for r in rows]),
        "all_facts_found": mean([float(r["fact_match"] == 1) for r in rows]),
        "judge_correct_0_2": mean([r["judge"]["correct"] for r in ok]),
        "judge_complete_0_2": mean([r["judge"]["complete"] for r in ok]),
        "judge_useful_0_2": mean([r["judge"]["useful"] for r in ok]),
        "judge_simple_0_2": mean([r["judge"]["simple"] for r in ok]),
        "language_match": mean([r["language_match"] for r in rows]),  # computed in code
        "hallucination_rate": mean([r["judge"]["hallucination"] for r in ok]),
        "has_source_link": mean([float(r["has_link"]) for r in rows]),
        "overall_0_1": mean([score(r) for r in ok]),
    }


def paired_bootstrap(a: list[dict], b: list[dict], key, n: int = 5000) -> dict:
    """Mean difference b - a over paired questions, with a 95% bootstrap interval."""
    pa, pb = {r["id"]: key(r) for r in a}, {r["id"]: key(r) for r in b}
    ids = [i for i in pa if pa[i] is not None and pb.get(i) is not None]
    d = [pb[i] - pa[i] for i in ids]
    rng = random.Random(0)
    boots = sorted(statistics.mean(rng.choices(d, k=len(d))) for _ in range(n))
    return {"diff": round(statistics.mean(d), 4), "ci95": [round(boots[int(0.025 * n)], 4),
            round(boots[int(0.975 * n)], 4)], "n": len(d),
            "better": sum(x > 0 for x in d), "worse": sum(x < 0 for x in d)}


def chart(summary: dict, path: Path, title: str = "Held-out test", final_label: str | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    conds = list(summary)
    labels = {"none": "No retrieval", "seed": "Seed", "run1": "Adaption run 1 (raw)",
              "final_numgate": "FINAL, number gate only", "combined": "COMBINED (seed + FINAL)",
              "run2": "Adaption run 2 (raw)",
              "pass2": "Adaption pass 2 (raw)", "final": final_label or "FINAL (Adaption + fact gate)"}
    metrics = [("fact_match", "Key facts found"), ("all_facts_found", "All facts found"),
               ("overall_0_1", "Judge score"),
               ("has_source_link", "Source link given"), ("hallucination_rate", "Hallucination rate")]
    colors = {"none": "#9aa0a6", "seed": "#5b8def", "run1": "#e69138", "final_numgate": "#93c47d",
              "combined": "#674ea7", "run2": "#f6b26b", "pass2": "#b45f06",
              "final": "#2e7d32"}
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=150)
    w = 0.8 / len(conds)
    for i, cnd in enumerate(conds):
        vals = [summary[cnd][m] or 0 for m, _ in metrics]
        bars = ax.bar([x + i * w for x in range(len(metrics))], vals, w, label=labels.get(cnd, cnd),
                      color=colors.get(cnd, "#777"))
        ax.bar_label(bars, labels=[f"{v:.0%}" for v in vals], fontsize=7, padding=2)
    ax.set_xticks([x + w * (len(conds) - 1) / 2 for x in range(len(metrics))], [m[1] for m in metrics])
    ax.set_ylim(0, 1.1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(f"{title}, {summary[conds[0]]['n']} questions (higher is better, except hallucination)",
                 fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1),
              ncol=min(len(conds), 3))
    fig.tight_layout()
    fig.savefig(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--kbs", default="none,seed,run1=data/improved_run1.jsonl,"
                    "run2=data/improved_run2.jsonl,final=data/final.jsonl",
                    help="comma list: none, seed, or name=path to an Adaption export / gated file")
    ap.add_argument("--tag", default="", help="suffix for output files")
    ap.add_argument("--stored", default="", help="items file with stored conditions to compare against, "
                    "e.g. results/eval_items_test_v2.jsonl:seed,final (those conditions are not re-run)")
    ap.add_argument("--test", default="data/test.jsonl", help="question set (dev: test.jsonl; final: test_v2.jsonl)")
    args = ap.parse_args()
    items = [json.loads(l) for l in (ROOT / args.test).open()][: args.limit]
    c = Adaption()
    kbs, files = {}, {}
    for spec in args.kbs.split(","):
        name, _, path = spec.partition("=")
        if name == "none":
            kbs[name] = None
        elif name == "seed":
            kbs[name] = KnowledgeBase(load_seed())
        elif name == "combined":  # combined=<gated FINAL path>, seed-anchor rule on
            kbs[name] = KnowledgeBase(load_combined(ROOT / path), seed_anchor=True)
            files[name] = f"seed + {path}"
        elif (ROOT / path).exists():
            kbs[name] = KnowledgeBase(load_improved(ROOT / path))
            files[name] = path
        else:
            print(f"skipping {name}: {path} not found")
    conds = list(kbs)

    rows = {}
    for cnd in conds:
        rows[cnd] = run_condition(c, cnd, kbs[cnd], items)
        print(cnd, json.dumps(summarise(rows[cnd])))
    if args.stored:
        spath, _, names = args.stored.partition(":")
        stored = [json.loads(l) for l in (ROOT / spath).open()]
        want_ids = {it["id"] for it in items}
        for nm in names.split(","):
            rows[nm] = [r for r in stored if r["condition"] == nm and r["id"] in want_ids]
            files[nm] = f"stored: {spath}"
        conds = names.split(",") + conds
    summary = {cnd: summarise(rows[cnd]) for cnd in conds}
    by_kind = {cnd: {k: summarise([r for r in rows[cnd] if r["kind"] == k])
                     for k in sorted({r["kind"] for r in rows[cnd]})} for cnd in conds}
    comparisons = {}
    if "combined" in conds:  # pre-registered comparisons (METHOD.md)
        pairs = [("seed", "combined"), ("run1", "final"), ("final_numgate", "final"),
                 ("final", "combined"), ("seed", "final"), ("none", "seed")]
    elif args.stored:
        new = [x for x in conds if x not in args.stored.partition(":")[2].split(",")]
        pairs = [(a, b) for b in new for a in args.stored.partition(":")[2].split(",")]
    else:
        pairs = [("none", "seed")] + [("seed", x) for x in conds if x not in ("none", "seed")]
    for a, b in pairs:
        if a in rows and b in rows:
            comparisons[f"{b}_vs_{a}"] = {
                "fact_match": paired_bootstrap(rows[a], rows[b], lambda r: r["fact_match"]),
                "judge_score": paired_bootstrap(rows[a], rows[b], score),
                "hallucination": paired_bootstrap(rows[a], rows[b], lambda r: None if "error" in r["judge"]
                                                  else r["judge"]["hallucination"])}
    out = {"answer_model": os.environ.get("ANSWER_LABEL", ANSWER_MODEL) if LOCAL else ANSWER_MODEL,
           "answer_backend": LOCAL or "adaption chat", "judge_model": JUDGE_MODEL, "retriever":
           f"TF-IDF char 2-4 grams, top {TOP_K}", "test_questions": len(items),
           "kb_rows": {k: len(v.rows) for k, v in kbs.items() if v is not None}, "kb_files": files,
           "summary": summary, "by_kind": by_kind, "comparisons": comparisons}
    res = ROOT / "results"
    suffix = args.tag + ("" if args.limit is None else "_smoke")
    (res / f"eval_before_after{suffix}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    (res / f"eval_items{suffix}.jsonl").write_text("".join(
        json.dumps(r, ensure_ascii=False) + "\n" for cnd in conds for r in rows[cnd]))
    v2 = "test_v2" in args.test
    chart(summary, res / f"eval_chart{suffix}.png", "Fresh test set (test_v2)" if v2 else "Development set",
          "FINAL (number + claim gate)" if v2 else "FINAL (number gate)")
    print(json.dumps(comparisons, indent=2))


if __name__ == "__main__":
    main()
