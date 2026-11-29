"""Fetch official scheme pages (METHOD.md P1-6). robots.txt obeyed, 1 request/second per site,
at most 8 pages per site. myscheme.gov.in is skipped (Terms of Use forbid copying).

  uv run python scripts/fetch_official.py      # -> data/raw/official.jsonl, results/official_fetch_log.json
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
UA = "Mozilla/5.0 (compatible; yojana-sahayak-research/1.0)"
SKIP_HOSTS = {"www.myscheme.gov.in": "myScheme Terms of Use forbid copying platform pages"}
KEYS = re.compile(r"document|apply|application|eligib|faq|guideline|how-to|how to|scheme detail|about|"
                  r"benefit|register|आवेदन|दस्तावेज|पात्रता|लाभ|दिशानिर्देश|पंजीकरण", re.I)
MAX_PAGES = 8


def text_of(page: str) -> str:
    t = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", page)
    t = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d|tr|td)>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    lines = [re.sub(r"\s+", " ", x).strip() for x in t.split("\n")]
    return "\n".join(x for x in lines if x)


def links(page: str, base: str) -> list[tuple[str, str]]:
    out = []
    for href, label in re.findall(r'(?is)<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', page):
        u = urljoin(base, href.strip())
        if u.startswith("http") and not re.search(r"\.(jpg|png|gif|zip|xls|xlsx|doc|docx)$", u, re.I):
            out.append((u, re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", label))).strip()))
    return out


def fetch_site(sid: str, portal: str) -> tuple[list[dict], dict]:
    host = urlparse(portal).netloc
    log = {"scheme_id": sid, "portal": portal, "pages": [], "skipped": None}
    if host in SKIP_HOSTS:
        log["skipped"] = SKIP_HOSTS[host]
        return [], log
    root = f"{urlparse(portal).scheme}://{host}"
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = httpx.get(root + "/robots.txt", headers={"User-Agent": UA}, timeout=15, follow_redirects=True)
        rp.parse(r.text.splitlines() if r.status_code == 200 else [])
    except Exception:
        rp.parse([])
    cl = httpx.Client(headers={"User-Agent": UA}, timeout=20, follow_redirects=True, verify=False)

    def get(u: str) -> str | None:
        if not rp.can_fetch(UA, u):
            log["pages"].append({"url": u, "status": "robots.txt disallows"})
            return None
        time.sleep(1)
        try:
            resp = cl.get(u)
        except Exception as e:
            log["pages"].append({"url": u, "status": f"error {type(e).__name__}"})
            return None
        ok = resp.status_code == 200 and "html" in resp.headers.get("content-type", "")
        log["pages"].append({"url": u, "status": resp.status_code})
        return resp.text if ok else None

    home = get(portal)
    if home is None:
        log["skipped"] = "portal did not answer or is disallowed"
        return [], log
    cands, seen = [], {portal}
    copyright_url = None
    for u, label in links(home, portal):
        if urlparse(u).netloc != host or u in seen:
            continue
        if re.search(r"copyright|terms", u + " " + label, re.I) and not copyright_url:
            copyright_url = u
        if KEYS.search(u + " " + label):
            seen.add(u)
            cands.append(u)
    pages = [{"scheme_id": sid, "url": portal, "text": text_of(home)}]
    for u in cands[: MAX_PAGES - 1]:
        p = get(u)
        if p:
            pages.append({"scheme_id": sid, "url": u, "text": text_of(p)})
    policy = ""
    if copyright_url:
        p = get(copyright_url)
        if p:
            t = text_of(p)
            i = max(t.lower().find("reproduc"), t.lower().find("copyright"))
            policy = t[max(0, i - 100): i + 600] if i >= 0 else t[:600]
    pages = [p for p in pages if len(p["text"]) >= 300]
    if not pages:
        log["skipped"] = "only a script-rendered shell or near-empty pages"
    for p in pages:
        p.update(fetched=str(date.today()), copyright_url=copyright_url, policy=policy)
    log.update(kept_pages=len(pages), copyright_url=copyright_url, policy=policy[:400])
    return pages, log


def main() -> None:
    portals = {}
    for r in map(json.loads, (ROOT / "data" / "seed.jsonl").open()):
        portals.setdefault(r["scheme_id"], r["official_portal"])
    import warnings
    warnings.filterwarnings("ignore")
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda kv: fetch_site(*kv), portals.items()))
    pages = [p for ps, _ in res for p in ps]
    logs = [l for _, l in res]
    (ROOT / "data" / "raw" / "official.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pages))
    (ROOT / "results" / "official_fetch_log.json").write_text(json.dumps(logs, indent=2, ensure_ascii=False) + "\n")
    ok = [l for l in logs if not l["skipped"]]
    print(f"{len(pages)} pages from {len(ok)} of {len(logs)} schemes")
    for l in logs:
        print(l["scheme_id"], "SKIPPED: " + l["skipped"] if l["skipped"] else f"{l['kept_pages']} pages",
              "| policy:", (l.get("policy") or "")[:90].replace("\n", " "))


if __name__ == "__main__":
    main()
