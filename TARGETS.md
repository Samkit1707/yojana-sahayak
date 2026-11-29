# Project targets

Set by the owner on 2026-11-29. Progress is reported against them after each phase.
**Nothing is tuned on test_v2 to hit them. A missed target is reported as missed.**

| # | Target | Value | Baseline (before Phase 1) | After Phase 1 | After Phase 2 |
|---|---|---|---|---|---|
| D1 | Verified rows | 1,200–1,500 | 699 (seed 321 + FINAL 378) | 1,433 (FINAL v2 same rows) – met | |
| D2 | Schemes | 25–30 | 38 (already above; none removed) | 38 – met | |
| D3 | Rows per scheme | ≥ 30 each | seed: 3–17 (median 7) | min 12, median 34; 21 of 38 schemes ≥ 30 – missed | |
| D4 | Aspects per scheme | all 5 (eligibility, benefit, documents, how to apply, about) | 5 of 38 schemes; 30 have no documents fact in the sources | 7 of 38 with all 5; documents in 10 – missed | |
| D5 | Question length | 8–40 words, question only | seed: 124 of 321 under 8 words | 79.2% – partly | |
| D6 | Answer length | 60–110 words | seed: one-fact answers (mostly < 40) | 66.4% (verified); FINAL v2 median 103 words – partly | |
| D7 | Language mix | Hindi 60% (⅓ of it colloquial/misspelled), Hinglish 15%, English 25% | Hindi 69%, Hinglish 0%, English 31% | Hindi 58.1% (36.5% colloquial), Hinglish 15.7%, English 26.2% – Hindi 1.9 pts short | |
| Q1 | Unsupported numbers | 0% | FINAL 0% | 0.0% – met | |
| Q2 | Unsupported sentences | ≤ 5% | FINAL 5.7% | 1.1% of kept adapted sentences – met | |
| Q3 | Language match | 100% | 100% | 100.0% – met | |
| Q4 | Source URL in answer | 100% | FINAL 100% | 100.0% – met | |
| Q5 | Duplicates | < 2% | | 0.0% (exact question) – met | |
| Q6 | leak_check | 0 | 0 (after dev decontamination) | 0 (final_verified, final_v2) – met | |
| A1 | Adaption quality score | ≥ 6.5, gain ≥ +20%, no grade D | run 1 5.0 → 6.0 (+20%, C); pass 2 grade D | 7.0, +16.7%, grade B – score and grade met, gain ≥ +20% missed | |
| T1 | test_v2 hallucination | ≤ 15% | best 18.3% (FINAL) | 23.3% (FINAL v2) – missed | fine-tune 35.6% without retrieval, 23.3% with FINAL v2 retrieval – missed |
| T2 | test_v2 key facts | ≥ 70% | seed 71.9%, FINAL 60.9% | 76.0% (FINAL v2) – met | |
| T3 | Colloquial key facts | ≥ 80% | dev: FINAL 85.1% (not held out) | 72.0% on 14 colloquial test_v2 Qs (FINAL v2) – missed | |
| T4 | Judge overall | ≥ 0.75 | seed 0.73 | 0.80 (FINAL v2) – met | |
| F1 | AutoScientist win rate | ≥ 60% | – | – | 0.793 (iteration 1: 0.511; `results/autoscientist_final.json`) – met |
| F2 | Fine-tuned, no retrieval, key facts | ≥ 65% | base model, no retrieval: 52.5% | – | 65.3% on test_v2 (base IT 45.4%, base PT 26.4%; `results/phase2_eval.json`) – met, just |
| C1 | Credits used | < 150 in total | ~17 (+1 Phase 1 pilot) | see results/credits_log.json (dashboard readings) | 78.3 in total (dashboard 1,000 → 921.682; AutoScientist 0) – met |

## Known risks, stated in advance

* **D4 (documents)**: Wikipedia, our only openly licensed text source, rarely lists the
  documents needed. Official pages are used to cross-check only (owner decision), so
  the documents aspect will likely stay missing for most schemes. Rows will not invent it.
* **D3 (≥ 30 per scheme)**: schemes with 3–5 seed facts can reach 30 only through
  several phrasings of the same few facts, which is weaker data than new facts.
* **D5**: short seed questions ("NSAP कौन सा मंत्रालय चलाता है?") are realistic. They stay
  in the dataset and are counted against the target, not padded.
