"""Are the URLs a model writes the official ones? (Phase 2 reporting; descriptive, no LLM calls.)

  uv run python scripts/url_check.py results/eval_items_phase2_ft.jsonl [more items files ...]

For each answer: every URL / bare domain in the text is reduced to its host. A host counts as
official if it is the official portal of any scheme the question is about (test_v2 `schemes`,
portal from data/seed.jsonl) or a known umbrella government host (india.gov.in, myscheme.gov.in).
Reports per condition: answers with a URL, answers whose URLs are all official, answers with at
least one non-official host, and the most common non-official hosts.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
HOST = re.compile(r"(?i)\b(?:https?://)?((?:[\w-]+\.)+(?:gov|nic|org|com|net|in|co)(?:\.in)?)\b")
UMBRELLA = {"india.gov.in", "myscheme.gov.in"}


def host(u: str) -> str:
    h = urlparse(u if "//" in u else "//" + u).netloc.lower()
    return h.removeprefix("www.")


def official_hosts() -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open()):
        p = r.get("official_portal")
        if p:
            out[r["scheme_id"]].add(host(p))
    return out


def main(paths: list[str]) -> None:
    off = official_hosts()
    tests = {r["id"]: r for r in map(json.loads, (ROOT / "data" / "test_v2.jsonl").open())}
    report = {}
    for p in paths:
        rows = [json.loads(l) for l in Path(p).open()]
        for cond in sorted({r["condition"] for r in rows}):
            n = with_url = all_ok = bad = 0
            bad_hosts: Counter = Counter()
            for r in (x for x in rows if x["condition"] == cond):
                n += 1
                t = tests[r["id"]]
                schemes = t["schemes"]
                schemes = ast.literal_eval(schemes) if isinstance(schemes, str) else schemes
                allowed = set().union(*(off.get(s, set()) for s in schemes)) | UMBRELLA
                hosts = {h.lower().removeprefix("www.") for h in HOST.findall(r["answer"])}
                if not hosts:
                    continue
                with_url += 1
                wrong = {h for h in hosts if h not in allowed}
                if wrong:
                    bad += 1
                    bad_hosts.update(wrong)
                else:
                    all_ok += 1
            report[f"{Path(p).name}:{cond}"] = {
                "answers": n, "with_url": with_url, "all_urls_official": all_ok,
                "some_url_not_official": bad,
                "pct_with_url_not_official": round(100 * bad / with_url, 1) if with_url else None,
                "top_non_official_hosts": bad_hosts.most_common(8)}
    out = ROOT / "results" / "phase2_url_check.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
