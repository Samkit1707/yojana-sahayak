# Project targets

Set by the owner on 2026-11-29. Progress is reported against them after each phase.
**Nothing is tuned on test_v2 to hit them. A missed target is reported as missed.**

| # | Target | Value | Baseline (before Phase 1) | After Phase 1 | After Phase 2 |
|---|---|---|---|---|---|
| D1 | Verified rows | 1,200–1,500 | 699 (seed 321 + FINAL 378) | | |
| D2 | Schemes | 25–30 | 38 (already above; none removed) | | |
| D3 | Rows per scheme | ≥ 30 each | seed: 3–17 (median 7) | | |
| D4 | Aspects per scheme | all 5 (eligibility, benefit, documents, how to apply, about) | 5 of 38 schemes; 30 have no documents fact in the sources | | |
| D5 | Question length | 8–40 words, question only | seed: 124 of 321 under 8 words | | |
| D6 | Answer length | 60–110 words | seed: one-fact answers (mostly < 40) | | |
| D7 | Language mix | Hindi 60% (⅓ of it colloquial/misspelled), Hinglish 15%, English 25% | Hindi 69%, Hinglish 0%, English 31% | | |
| Q1 | Unsupported numbers | 0% | FINAL 0% | | |
| Q2 | Unsupported sentences | ≤ 5% | FINAL 5.7% | | |
| Q3 | Language match | 100% | 100% | | |
| Q4 | Source URL in answer | 100% | FINAL 100% | | |
| Q5 | Duplicates | < 2% | | | |
| Q6 | leak_check | 0 | 0 (after dev decontamination) | | |
| A1 | Adaption quality score | ≥ 6.5, gain ≥ +20%, no grade D | run 1 5.0 → 6.0 (+20%, C); pass 2 grade D | | |
| T1 | test_v2 hallucination | ≤ 15% | best 18.3% (FINAL) | – | |
| T2 | test_v2 key facts | ≥ 70% | seed 71.9%, FINAL 60.9% | – | |
| T3 | Colloquial key facts | ≥ 80% | dev: FINAL 85.1% (not held out) | – | |
| T4 | Judge overall | ≥ 0.75 | seed 0.73 | – | |
| F1 | AutoScientist win rate | ≥ 60% | – | – | |
| F2 | Fine-tuned, no retrieval, key facts | ≥ 65% | base model, no retrieval: 52.5% | – | |
| C1 | Credits used | < 150 in total | ~17 (+1 Phase 1 pilot) | | |

## Known risks, stated in advance

* **D4 (documents)**: Wikipedia, our only openly licensed text source, rarely lists the
  documents needed. Official pages are used to cross-check only (owner decision), so
  the documents aspect will likely stay missing for most schemes. Rows will not invent it.
* **D3 (≥ 30 per scheme)**: schemes with 3–5 seed facts can reach 30 only through
  several phrasings of the same few facts, which is weaker data than new facts.
* **D5**: short seed questions ("NSAP कौन सा मंत्रालय चलाता है?") are realistic. They stay
  in the dataset and are counted against the target, not padded.
