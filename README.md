# Yojana Sahayak (योजना सहायक)

A Hindi assistant that explains Indian central government welfare schemes
(eligibility, benefits, documents, how to apply) in simple language for rural
and first-time applicants. Entry for the Adaption Dataset Challenge.

Work in progress. See `DATA_LICENCE.md` for the data source and licence.

## Reproduce the data

```sh
uv sync
uv run python scripts/fetch_wikipedia.py   # data/raw/wikipedia.jsonl
uv run python scripts/build_seed.py        # data/seed.jsonl (+ grounding checks)
uv run python scripts/build_test.py        # data/test.jsonl (held out, never uploaded)
```
