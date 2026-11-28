"""Fetch plain-text extracts of Wikipedia articles on central government schemes.

Source: English and Hindi Wikipedia, text licensed CC BY-SA 4.0.
Every article is saved with its exact revision id so each fact can be traced
to a permanent URL (…/w/index.php?oldid=REVID).

Usage: uv run python scripts/fetch_wikipedia.py
Writes data/raw/wikipedia.jsonl (one line per scheme).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "wikipedia.jsonl"
UA = "yojana-sahayak/0.1 (dataset research; https://github.com/Samkit1707/yojana-sahayak)"

# (scheme id, English Wikipedia title, official portal for the user-facing link)
SCHEMES = [
    ("pm_kisan", "Pradhan Mantri Kisan Samman Nidhi", "https://pmkisan.gov.in"),
    ("pmjay", "Ayushman Bharat Yojana", "https://pmjay.gov.in"),
    ("pmay", "Pradhan Mantri Awas Yojana", "https://pmayg.nic.in"),
    ("ujjwala", "Pradhan Mantri Ujjwala Yojana", "https://pmuy.gov.in"),
    ("jan_dhan", "Pradhan Mantri Jan Dhan Yojana", "https://pmjdy.gov.in"),
    ("mgnrega", "Mahatma Gandhi National Rural Employment Guarantee Act, 2005", "https://nrega.nic.in"),
    ("apy", "Atal Pension Yojana", "https://npscra.nsdl.co.in/scheme-details.php"),
    ("pmjjby", "Pradhan Mantri Jeevan Jyoti Bima Yojana", "https://jansuraksha.gov.in"),
    ("pmsby", "Pradhan Mantri Suraksha Bima Yojana", "https://jansuraksha.gov.in"),
    ("sukanya", "Sukanya Samriddhi Account", "https://www.indiapost.gov.in"),
    ("pmfby", "Pradhan Mantri Fasal Bima Yojana", "https://pmfby.gov.in"),
    ("mudra", "Micro Units Development and Refinance Agency Bank", "https://www.mudra.org.in"),
    ("pmmvy", "Pradhan Mantri Matru Vandana Yojana", "https://pmmvy.wcd.gov.in"),
    ("jsy", "Janani Suraksha Yojana", "https://nhm.gov.in"),
    ("nfsa", "National Food Security Act, 2013", "https://nfsa.gov.in"),
    ("pmgkay", "Pradhan Mantri Garib Kalyan Anna Yojana", "https://dfpd.gov.in"),
    ("svanidhi", "Pradhan Mantri SVANidhi Scheme", "https://pmsvanidhi.mohua.gov.in"),
    ("vishwakarma", "Pradhan Mantri Vishwakarma Kaushal Samman Yojana", "https://pmvishwakarma.gov.in"),
    ("standup", "Stand-Up India", "https://www.standupmitra.in"),
    ("kcc", "Kisan Credit Card", "https://www.myscheme.gov.in/schemes/kcc"),
    ("soil_health", "Soil Health Card Scheme", "https://soilhealth.dac.gov.in"),
    ("bbbp", "Beti Bachao Beti Padhao", "https://wcd.gov.in"),
    ("swachh", "Swachh Bharat Mission", "https://swachhbharatmission.ddws.gov.in"),
    ("jal_jeevan", "Jal Jeevan Mission", "https://jaljeevanmission.gov.in"),
    ("saubhagya", "Saubhagya scheme", "https://powermin.gov.in"),
    ("pmsym", "Pradhan Mantri Shram Yogi Mandhan", "https://maandhan.in"),
    ("nsap", "National Social Assistance Scheme", "https://nsap.nic.in"),
    ("nrlm", "National Rural Livelihood Mission", "https://aajeevika.gov.in"),
    ("ddugky", "Deen Dayal Upadhyaya Grameen Kaushalya Yojana", "https://ddugky.gov.in"),
    ("pmkvy", "Pradhan Mantri Kaushal Vikas Yojana", "https://www.pmkvyofficial.org"),
    ("onorc", "Ration card (India)", "https://nfsa.gov.in"),
    ("surya_ghar", "Pradhan Mantri Surya Ghar Muft Bijli Yojana", "https://pmsuryaghar.gov.in"),
    ("pm_poshan", "Midday Meal Scheme", "https://pmposhan.education.gov.in"),
    ("icds", "Integrated Child Development Services", "https://wcd.gov.in"),
    ("indradhanush", "Mission Indradhanush", "https://nhm.gov.in"),
    ("pmgsy", "Pradhan Mantri Gram Sadak Yojana", "https://pmgsy.nic.in"),
    ("nps", "National Pension System", "https://www.npscra.nsdl.co.in"),
    ("ab_hwc", "Ayushman Bharat Digital Mission", "https://abdm.gov.in"),
    ("pm_internship", "PM Internship Scheme", "https://pminternship.mca.gov.in"),
    ("ignoaps", "Indira Gandhi National Old Age Pension Scheme", "https://nsap.nic.in"),
]


def api(client: httpx.Client, lang: str, **params) -> dict:
    params = {"format": "json", "formatversion": "2", **params}
    r = client.get(f"https://{lang}.wikipedia.org/w/api.php", params=params)
    r.raise_for_status()
    time.sleep(0.3)  # be polite
    return r.json()


def page(client: httpx.Client, lang: str, title: str) -> dict | None:
    data = api(
        client, lang, action="query", titles=title, redirects=1,
        prop="extracts|revisions|langlinks|info", explaintext=1, exsectionformat="plain",
        rvprop="ids|timestamp", lllang="hi", inprop="url",
    )
    pages = data["query"]["pages"]
    if not pages or pages[0].get("missing"):
        return None
    p = pages[0]
    rev = p["revisions"][0]
    return {
        "title": p["title"],
        "revid": rev["revid"],
        "rev_timestamp": rev["timestamp"],
        "url": p["fullurl"],
        "permalink": f"https://{lang}.wikipedia.org/w/index.php?oldid={rev['revid']}",
        "text": p.get("extract", ""),
        "hi_title": (p.get("langlinks") or [{}])[0].get("title"),
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows, missing = [], []
    with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
        for sid, en_title, portal in SCHEMES:
            en = page(c, "en", en_title)
            if en is None:
                missing.append(en_title)
                continue
            hi = page(c, "hi", en["hi_title"]) if en.get("hi_title") else None
            rows.append({
                "scheme_id": sid,
                "official_portal": portal,
                "en": {k: v for k, v in en.items() if k != "hi_title"},
                "hi": {k: v for k, v in hi.items() if k != "hi_title"} if hi else None,
            })
            print(f"{sid:14} en={len(en['text']):6} hi={len(hi['text']) if hi else 0:6}")
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"wrote {len(rows)} schemes to {OUT.relative_to(ROOT)}; missing: {missing}")


if __name__ == "__main__":
    main()
