"""Yojana Sahayak demo: Hindi question -> simple answer + official source links.

  uv run python app.py            # http://127.0.0.1:7860

Uses the same retriever, prompt and model as scripts/evaluate.py. Choose the knowledge
base with KB=final_v2 (default: the 1,433-row verified dataset after the C1 Adaption run and
all gates; best on test_v2, README 6c), KB=final (the older 378-row FINAL), KB=seed or KB=combined.

Source links always come from the retrieved scheme rows, never from the model's text: any
URL or "स्रोत:/Source:" line the model writes is removed before the answer is shown (the
fine-tune and the base models both invent plausible-looking but wrong URLs).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import gradio as gr

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate import ANSWER_MODEL, TOP_K, answer  # noqa: E402  (also loads .env)
from retrieval import KnowledgeBase, load_combined, load_improved, load_seed  # noqa: E402

from adaption import Adaption  # noqa: E402

FINAL_V2 = ROOT / "data" / "final_v2.jsonl"
FINAL = ROOT / "data" / "final_claimgate.jsonl"
KB_CHOICE = os.environ.get("KB", "final_v2")
if KB_CHOICE == "final_v2" and FINAL_V2.exists():
    KB_NAME, KB = "FINAL v2 (verified 1,433 rows + Adaption C1 + all gates)", KnowledgeBase(load_improved(FINAL_V2))
elif KB_CHOICE == "seed" or not FINAL.exists():
    KB_NAME, KB = "seed", KnowledgeBase(load_seed())
elif KB_CHOICE == "combined":
    KB_NAME, KB = "COMBINED (seed + FINAL)", KnowledgeBase(load_combined(FINAL), seed_anchor=True)
else:
    KB_NAME, KB = "FINAL (Adaption + number, language and claim gates)", KnowledgeBase(load_improved(FINAL))
SEED = {r["id"]: r for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open())}
CLIENT = Adaption()

EXAMPLES = [
    "मैं छोटा किसान हूँ, किसान निधि में साल में कितना पैसा मिलेगा?",
    "उज्ज्वला गैस के लिए कौन से कागज़ लगेंगे?",
    "मेरी दादी 72 साल की हैं, क्या उनका आयुष्मान कार्ड बन सकता है?",
    "नरेगा में काम माँगने के लिए अर्जी किसको दें?",
    "मेरी बेटी 8 साल की है, सुकन्या खाता कहाँ खुलवाऊँ?",
]


def sources(ids: list[str]) -> str:
    lines, seen = [], set()
    for i in ids:
        row = next((r for r in KB.rows if r["id"] == i), None)
        seed = SEED.get(i.removeprefix("f:"))
        portal = (row or {}).get("link") or (seed or {}).get("official_portal")
        if portal and portal not in seen:
            seen.add(portal)
            lines.append(f"- आधिकारिक वेबसाइट: <{portal}>")
        if seed and seed["source"]["type"] == "wikipedia" and seed["source"]["url"] not in seen:
            seen.add(seed["source"]["url"])
            lines.append(f"- जानकारी का स्रोत: [{seed['source']['title']}]({seed['source']['url']}) "
                         f"(Wikipedia, CC BY-SA 4.0)")
    return "\n".join(lines) or "- कोई स्रोत नहीं मिला"


SOURCE_LINE = re.compile(r"(?im)^\s*(?:\*\*)?(?:स्रोत|source|sources|link|लिंक)\s*(?:\*\*)?\s*[:：].*$")
URL = re.compile(r"(?i)<?\b(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:gov|nic|org|com|in)(?:\.in)?(?:/\S*)?>?")


def strip_model_sources(text: str) -> str:
    """Drop every source line and URL the model wrote; links are added from the retrieved rows."""
    text = SOURCE_LINE.sub("", text)
    text = URL.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+([।.,!?])", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def ask(question: str) -> tuple[str, str]:
    question = (question or "").strip()
    if not question:
        return "कृपया अपना सवाल लिखें।", ""
    text, ids = answer(CLIENT, KB, question)
    return strip_model_sources(text), sources(ids)


with gr.Blocks(title="योजना सहायक") as demo:
    gr.Markdown("# योजना सहायक\nसरकारी योजनाओं के बारे में आसान हिंदी में पूछें: कौन पात्र है, "
                "क्या फ़ायदा है, कौन से कागज़ चाहिए, आवेदन कहाँ करें।")
    q = gr.Textbox(label="आपका सवाल", placeholder="जैसे: अटल पेंशन में कितनी उम्र तक जुड़ सकते हैं?", lines=2)
    btn = gr.Button("पूछें", variant="primary")
    a = gr.Markdown(label="जवाब")
    src = gr.Markdown(label="स्रोत")
    gr.Examples(EXAMPLES, inputs=q)
    gr.Markdown(f"<small>जानकारी: {KB_NAME} dataset ({len(KB.rows)} rows), top-{TOP_K} retrieval, "
                f"model {ANSWER_MODEL} via Adaption. पक्की जानकारी के लिए हमेशा आधिकारिक "
                f"वेबसाइट देखें।</small>")
    btn.click(ask, q, [a, src])
    q.submit(ask, q, [a, src])

if __name__ == "__main__":
    demo.launch()
