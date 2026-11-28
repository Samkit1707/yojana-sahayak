"""Shared knowledge-base loading and retrieval (used by the eval and the demo app)."""
from __future__ import annotations

import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

ROOT = Path(__file__).resolve().parents[1]

# Field names the Adaption export may use for the improved prompt / completion.
PROMPT_KEYS = ("enhanced_prompt", "adapted_prompt", "prompt", "instruction")
COMPLETION_KEYS = ("enhanced_completion", "adapted_completion", "completion", "response")


def _portals() -> dict[str, str]:
    return {r["scheme_id"]: r["official_portal"] for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open())}


def load_seed() -> list[dict]:
    rows = []
    for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open()):
        rows.append({"id": r["id"], "scheme_id": r["scheme_id"], "instruction": r["instruction"],
                     "response": r["response"], "link": r["official_portal"]})
    return rows


def _first(d: dict, keys) -> str | None:
    for k in keys:
        if isinstance(d.get(k), str) and d[k].strip():
            return d[k]
    return None


def load_improved(path: Path | None = None) -> list[dict]:
    """Load the Adaption export, whatever its exact column names, into the KB shape.

    Rows that kept our `scheme_id` get that scheme's official portal as their link;
    generated (Expand) rows without one get no link.
    """
    path = path or ROOT / "data" / "improved.jsonl"
    portals = _portals()
    rows = []
    for n, r in enumerate(map(json.loads, path.open())):
        q, a = _first(r, PROMPT_KEYS), _first(r, COMPLETION_KEYS)
        if not q or not a:
            continue
        sid = r.get("scheme_id")
        # Index the original question too when the export keeps it (it does): users ask
        # short questions, while enhanced prompts are long formal instructions.
        orig = r.get("instruction") if isinstance(r.get("instruction"), str) else ""
        rows.append({"id": r.get("id") or f"gen-{n:04d}", "scheme_id": sid, "instruction": q,
                     "response": a, "link": portals.get(sid, ""),
                     "search_text": f"{orig} {q} {a}" if orig and orig != q else f"{q} {a}"})
    return rows


def load_combined(final_path: Path) -> list[dict]:
    """Seed rows (verified anchors) + gated FINAL rows; FINAL ids get an 'f:' prefix."""
    seed = [{**r, "is_seed": True} for r in load_seed()]
    final = [{**r, "id": f"f:{r['id']}", "is_seed": False} for r in load_improved(final_path)]
    return seed + final


class KnowledgeBase:
    def __init__(self, rows: list[dict], seed_anchor: bool = False):
        """seed_anchor: pre-registered rule for the combined KB (METHOD.md): if the top 3 hold
        no seed row and the seed has a row for the top hit's scheme, the 3rd result is
        replaced by the best-scoring seed row of that scheme."""
        self.rows = rows
        self.seed_anchor = seed_anchor
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.mat = self.vec.fit_transform([r.get("search_text") or f"{r['instruction']} {r['response']}"
                                           for r in rows])

    def search(self, query: str, k: int = 3) -> list[dict]:
        sims = linear_kernel(self.vec.transform([query]), self.mat).ravel()
        order = sims.argsort()[::-1]
        top = [self.rows[i] for i in order[:k]]
        if self.seed_anchor and top and not any(r.get("is_seed") for r in top):
            scheme = top[0].get("scheme_id")
            best = next((self.rows[i] for i in order
                         if self.rows[i].get("is_seed") and self.rows[i].get("scheme_id") == scheme), None)
            if best is not None:
                top[-1] = best
        return top
