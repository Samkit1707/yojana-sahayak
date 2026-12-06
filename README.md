# Yojana Sahayak (योजना सहायक)

A Hindi-first assistant that explains Indian central government welfare schemes
(who is eligible, what you get, which documents you need, where to apply) in
simple language, with the official website for every answer. Built for the
Adaption Dataset Challenge.

## Results at a glance

All numbers come from the JSON files in `results/`. Test set: `data/test_v2.jsonl`, 60 multi-part
questions (Hindi and English), frozen and committed before it was first used.

* **FINAL v2 beats the seed on the frozen test.** `data/final_v2.jsonl` (1,433 verified rows,
  38 schemes) used as the retrieval knowledge base vs the 321-row seed: **judge score 0.73 → 0.80**
  (significant, +0.078 [+0.015, +0.144]), **key facts 71.9% → 76.0%** (not significant),
  **all key facts 26.7% → 41.7%**. Adaption's own grade for that run: **C → B (6.0 → 7.0)**.
  Sections 6c and 2.
* **The gates.** Rows with unsupported numbers **33% → 0%**. Unsupported sentences **30.1%** in raw
  Adaption output (run 1) → **1.1%** in FINAL v2 (8.8% → 1.1% for the FINAL v2 Adaption run itself).
  **100%** language match, the **official URL on every answer**, **0 test leaks**
  (`results/leak_check.json`). Sections 5 and 6c.
* **AutoScientist fine-tune of Gemma 3 4B: win rate 0.793** (target 0.7). Without retrieval, vs the
  base instruction model: **key facts +19.8 pts** (45.4% → 65.3%), **hallucination 85.0% → 35.6%**,
  both significant. Section 6d.
* **Honest limits:** FINAL v2 still hallucinates in 23.3% of answers (with retrieval); the earlier
  378-row FINAL lost to the seed in the pre-registered test (section 6a); Hinglish was not adapted,
  because Adaption answered every Hinglish question in Devanagari (section 8).

![test_v2 headline results: FINAL v2 vs seed, and the fine-tune vs base Gemma 3 4B IT](results/hero_chart.png)

**Demo video:** [▶ docs/demo.mp4](docs/demo.mp4)

42-second screen recording of the running app (KB = FINAL v2, 1,433 verified rows):\
(1) a 72-year-old grandmother's Ayushman eligibility – yes, 70+; (2) a misspelled Hindi PM-KISAN question – ₹6,000/year in 3 instalments; (3) Atal Pension at 45 in English – not eligible (18–40).\
Source links come from the verified rows, never from the model.

The full, unedited results follow: every condition, every measure, and the negative
results (sections 3–8).

## 1. Problem, users and value

Millions of rural households are eligible for schemes like PM-KISAN, Ayushman
Bharat, Ujjwala or MGNREGA but miss out because the rules are written in formal
Hindi or English, spread over many portals, and repeated (often wrongly) by
middlemen. A first-time applicant typically asks short, colloquial, sometimes
misspelled questions: *"उजवला गैस का फारम भरना हे, कौन कौन से कागज चाहिये?"*

**Users:** rural and first-time applicants, and the people who help them (CSC
operators, ASHA and Anganwadi workers, panchayat volunteers).

**Value:** a correct, simple answer in their own language, with the official
website, so they can act without paying a middleman. For this audience a wrong
amount or a made-up document is worse than no answer, so **factual accuracy is the
main metric**, ahead of fluency.

## 2. Data source and licence

* **Source:** English and Hindi Wikipedia articles on 38 central schemes,
  **CC BY-SA 4.0** (verified from each wiki's API on 2026-11-28). Every row links to
  the exact article revision it came from. Full list, and why we did not use
  myScheme scrapes or data.gov.in, in [`DATA_LICENCE.md`](DATA_LICENCE.md).
* **Seed** (`data/seed.jsonl`): 321 instruction/response rows (213 Hindi, 108
  English), one fact per row, no personal data. Drafted with AI assistance (Claude
  Code) and checked by `scripts/build_seed.py`: every number in a response must
  appear in the cited revision, or the build fails.
* **Official government pages** (`data/official_facts.jsonl`): **116 fact rows (58 facts, Hindi +
  English) from 12 schemes' official websites** (mostly .gov.in), fetched 2026-11-29, mainly for
  documents needed and how to apply, which Wikipedia rarely covers. **No text is copied:** each row
  restates one fact in simple words and keeps the exact sentence it rests on (`fact_quote`), the page
  address (`fact_source`), the fetch date and the site's own stated policy (`fact_licence`). Most of
  these sites state no open licence and some say content may not be reproduced, so we publish only
  short restated facts (facts are not protected by copyright) with attribution; keep the
  `fact_source` link when reusing. myscheme.gov.in was not used (its Terms of Use forbid copying).
  Details in [`DATA_LICENCE.md`](DATA_LICENCE.md).
* **All derived datasets are CC BY-SA 4.0** (share-alike).

## 3. How Adaption was used

The Adaption Python SDK was used end to end: `datasets.upload_file`,
`datasets.adapt` (always with `estimate=True` first), `get_status`,
`get_evaluation`, `download`, and `chat.completions` (the answer, judge and claim-check models
are all served through Adaption). Total spend: **about 78 of 1,000 credits** (dashboard balance
1,000 → 921.682, read by the owner and logged in `results/credits_log.json`; the dashboard is the
only source, as the API has no balance endpoint). The three runs below cost about 14 of those;
the rest went on the dataset growth jobs, the Phase 1b sweep and C1 run, and the answer, judge and
claim-check chat calls. The AutoScientist fine-tune (6d) cost 0 credits.

| Run | Settings | Credits | Adaption score | Rows | Outcome |
|---|---|---|---|---|---|
| **Run 1** `a5011614` | dedup, prompt rephrase, simple-Hindi blueprint, web grounding, Expand +200 rows | 6 | **5.0 → 6.0 (+20%)**, C → C | 520 (199 new) | Used for FINAL |
| Run 2 `9dbcf8e3` | dedup, rephrase, "detailed" length, no Expand, no grounding | 4 | 5.0 → 5.9 (+18%), C → C | 321 | Compared |
| Pass 2 `d28b6530` | re-adapt run 2's output: 80–120 words, same language, cite source | 4 | **7.0 → 4.7 (−32.9%), C → D** | 321 | **Negative result, not used** |

The blueprint (in `scripts/adaption_run.py`) asked for short, simple Hindi, same
language as the question, and "never invent amounts, dates or rules".

**Negative result (pass 2).** Re-adapting already-adapted data made Adaption's own
score drop from 7.0 to 4.7 (grade D). Note also that Adaption scored the same
text 5.9 as run 2's output but 7.0 as pass 2's input, so its scale is not
comparable between runs. We report both and did not use pass 2.

**Adaption dashboard, one screenshot per run:**

| Run 1 `a5011614` (used) | Run 2 `9dbcf8e3` | Pass 2 `d28b6530` (negative) |
|---|---|---|
| ![Run 1 dashboard](docs/screenshots/run1_a5011614.png) | ![Run 2 dashboard](docs/screenshots/run2_9dbcf8e3.png) | ![Pass 2 dashboard](docs/screenshots/pass2_d28b6530.png) |

## 4. What Adaption changed, measured row by row

`scripts/audit_improved.py` checks every rewritten answer without any model:

| | Seed | Run 1 | Run 2 | Pass 2 |
|---|---|---|---|---|
| Median answer length (words) | 19 | 98 | 161 | 125 |
| Answer in the question's language | 100% | 68.5% | 67.0% | 93.1% |
| Rows with numbers found in no source | 0% | **33.0%** | **30.8%** | 13.4% |

Examples of unsupported numbers Adaption added: `1985`, `78000`, `155261`, a
`1600` subsidy amount. Most language mismatches were English questions answered in
Hindi. Of run 1's 199 Expand rows, 81 were about schemes outside our 38 (foreign
aid, RBI, NAIS), with no source to check them against.

## 5. Our verification gates

**Fact gate** (`scripts/fact_gate.py`, applied to run 1 → `data/final.jsonl`):

1. **Numbers.** Every number must appear in that scheme's seed rows or its
   Wikipedia articles. If not: remove the sentence when the seed answer's own
   numbers survive, otherwise fall back to the verified seed answer. Expand rows get
   no repair. They must name one of our schemes, contain only supported numbers, and
   not resemble a test question, or they are dropped.
2. **Language.** A code check (Devanagari share), not an LLM. A mismatch is
   translated by the model and accepted only if it keeps exactly the same numbers.
3. **Source.** Every answer ends with the scheme's official website.

**Claim gate** (`scripts/claim_gate.py`, pre-registered in [`METHOD.md`](METHOD.md),
→ `data/final_claimgate.jsonl`). Each sentence is labelled `supported`,
`unsupported` or `no_claim` by `qwen3.5-397b`, a different model family from the
answerer and the judge. It sees only that scheme's seed rows and source articles.
Unsupported sentences are removed. Every change in both gates is logged
(`results/fact_gate_log.jsonl`, `results/claim_gate_log.jsonl`).

| Gate | Before | After |
|---|---|---|
| Rows with unsupported numbers (seed-derived rows) | 33.0% | **0%** |
| Rows with unsupported numbers (Expand rows, on-topic) | 39.8% | **0%** |
| Answer language = question language | 68.5% | **100%** |
| Answers ending with the official URL | – | **100%** |
| Sentences unsupported by the sources (claim checker) | 30.1% of 2,351 | **5.7%** of 1,620 |
| Rows | 520 | 392 after fact gate → **378** after claim gate |

Fact gate: 212 rows unchanged, 180 repaired, 128 dropped (81 off-topic and 47
unsupported Expand rows). Claim gate: 142 unchanged, 204 with sentences removed, 31
fell back to the seed answer, 14 dropped, 1 checker error (kept, counted).
"After" for the claim gate is a second, independent pass of the same checker, which
is not perfectly self-consistent, so it is not 0%.

## 6. Before/after evaluation

**Setup, the same for every condition.** Answer model `gemma-4-26b-a4b-it` (temperature
0), TF-IDF character n-gram retrieval with the top 3 rows, and the same prompt. Only the
knowledge base changes.

**Scoring.**
- Key-fact exact match (3–5 strict facts per question).
- A blind LLM judge (`deepseek-v4-flash`) scoring correctness, completeness (every
  part asked), usefulness and simplicity.
- A hallucination is counted only when the judge quotes a specific false claim.
- Language match is computed in code.
- Paired bootstrap 95% CIs (`scripts/evaluate.py`).

### 6a. Fresh test set: final, pre-registered result

`data/test_v2.jsonl`: 60 new questions, all multi-part (multi-question,
comparison, "am I eligible if…", colloquial or misspelled Hindi), 35 Hindi and 25 English.
It was **frozen and committed before** the claim gate and combined knowledge base were
built (sha256 in `data/TEST_V2_FROZEN.txt`). Its maximum word overlap with any dataset
row or development question is 0.48. Method in [`METHOD.md`](METHOD.md), committed before
any test_v2 run.

| Metric | No retrieval | **Seed** | Run 1 raw | FINAL, number gate only | FINAL (number + claim gate) | COMBINED (seed + FINAL) |
|---|---|---|---|---|---|---|
| Rows in knowledge base | 0 | 321 | 520 | 392 | 378 | 699 |
| **Key facts found** | 52.5% | **71.9%** | 54.6% | 58.0% | 60.9% | 65.0% |
| All key facts found | 23.3% | **26.7%** | 15.0% | 13.3% | 18.3% | 18.3% |
| Judge: correct (0–2) | 0.88 | **1.24** | 1.02 | 1.03 | 1.15 | 1.12 |
| Judge: complete (0–2) | 1.19 | **1.31** | 1.19 | 1.16 | 1.18 | 1.19 |
| Judge: useful (0–2) | 1.17 | 1.27 | 1.22 | 1.29 | **1.35** | 1.21 |
| Hallucination rate | 20.3% | 20.3% | 30.5% | 32.8% | **18.3%** | 19.0% |
| Language match (code) | 100% | 100% | 100% | 100% | 100% | 100% |
| Official source link | 93.3% | 100% | 100% | 100% | 100% | 100% |
| Overall judge score (0–1) | 0.65 | **0.73** | 0.67 | 0.68 | 0.71 | 0.69 |

Paired differences (95% CI; significant only if the interval excludes 0):

| Comparison | Key facts | Hallucination |
|---|---|---|
| **Primary: COMBINED vs seed** | **−6.9 pts [−11.0, −2.8]** | −1.8 [−14.0, +8.8] |
| Claim gate: FINAL vs number-gate-only | +2.9 [−2.3, +8.2] | **−13.8 [−25.9, −1.7]** |
| Both gates: FINAL vs run 1 raw | +6.3 [−0.4, +12.9] | −11.9 [−25.4, +3.4] |
| FINAL vs seed | **−10.9 [−17.3, −4.4]** | −3.4 [−17.0, +10.2] |
| Seed vs no retrieval | **+19.4 [+9.6, +29.3]** | 0.0 [−13.8, +13.8] |

![test_v2 results](results/eval_chart_test_v2.png)

#### The trade-off (pre-registered)

On the fresh, frozen test set (`data/test_v2.jsonl`, method fixed in advance in
[`METHOD.md`](METHOD.md)), **key-fact recall with the 378-row FINAL is lower than with the
short, hand-checked seed** (FINAL v2 later reversed this; see 6c):

| Paired vs seed, key facts found | Difference | 95% CI |
|---|---|---|
| FINAL (gated Adaption) | **−10.9 pts** | −17.3 to −4.4 |
| COMBINED (seed + FINAL), the pre-registered primary test | **−6.9 pts** | −11.0 to −2.8 |

Both differences are significant, so the primary hypothesis is not supported. Why we
think this happens (from reading the logs, not tested, since that would mean tuning on
the test set):

1. **Long answers dilute top-3 retrieval.** Adaption's rows are longer and cover
   several points each, so the three retrieved rows hold less of the exact fact a
   question needs than three one-fact seed rows do.
2. **The gates remove facts.** The claim gate deletes every sentence it cannot match
   to a source, and it is strict, so some correct details go with the wrong ones.

### 6b. Development set: used while designing the gates, not held out

`data/test.jsonl`, 100 questions (99 multi-part). We used these results to design the
fact gate, so they are **not** an unbiased estimate.

| Metric | No retrieval | Seed | Run 1 raw | Run 2 raw | FINAL (number gate) |
|---|---|---|---|---|---|
| Key facts found | 51.6% | **75.2%** | 62.5% | 70.3% | 67.1% |
| Judge: complete (0–2) | 1.25 | 1.39 | 1.26 | **1.47** | 1.34 |
| Judge: useful (0–2) | 1.21 | 1.44 | 1.26 | **1.53** | 1.41 |
| Hallucination rate | 24.0% | **13.3%** | 35.4% | 24.7% | 24.7% |
| Overall judge score (0–1) | 0.68 | 0.77 | 0.70 | **0.79** | 0.74 |

Dev-set paired differences: run 1 raw vs seed −12.7 pts key facts [−20.0, −5.6]; the
fact gate on run 1 cut hallucinations by 10.7 points [−20.4, −1.1]; on
colloquial or misspelled questions, FINAL found 85.1% of key facts vs the seed's 68.9%.

![development set results](results/eval_chart.png)

### 6c. FINAL v2 (Phase 1b): secondary comparison on test_v2

Not a pre-registered hypothesis; written into [`METHOD.md`](METHOD.md) (Phase 1b) before it ran
and run once (the third use of test_v2; a 2-question smoke run is recorded as a deviation).

**Dataset.** `data/final_v2.jsonl` = the 1,433-row verified dataset (`data/final_verified.jsonl`:
one answer per question; Hindi 58.1%, English 26.2%, Hinglish 15.7%; 38 schemes) adapted once
more by Adaption (config C1, chosen on a 30-row pilot sweep by a pre-registered rule) and
passed through the same gates. A row whose adapted answer fails a gate keeps its verified answer.

* **Adaption's own score** of its raw output (before our gates; `results/adaption_eval_final_v2.json`):
  6.0 → 7.0, **+16.7%, grade C → B**, percentile 10.8.
* **Adapted answers kept after our gates: 82.2%** (Hindi 97.4%, English 97.9%, **Hinglish 0%**).
  Unsupported numbers 19.9% → 0%; unsupported sentences 8.8% → 1.1%; language match 100%;
  every answer ends with the official URL; 0 test leaks (`results/final_v2_report.json`).
* **Adaption's model answered every Hinglish question in Devanagari Hindi**, in all 10 pilot runs
  and in the full run, whatever the config. Those 225 rows therefore kept their verified
  Hinglish answers. For code-mixed (Roman-script Hindi) users this is a real limitation of
  the platform today.

| Metric (test_v2, 60 questions, retrieval top 3) | Seed | FINAL | **FINAL v2** |
|---|---|---|---|
| Rows in knowledge base | 321 | 378 | 1,433 |
| **Key facts found** | 71.9% | 60.9% | **76.0%** |
| All key facts found | 26.7% | 18.3% | **41.7%** |
| Overall judge score (0–1) | 0.73 | 0.71 | **0.80** |
| Hallucination rate | 20.3% | **18.3%** | 23.3% |
| Language match / source link | 100% / 100% | 100% / 100% | 100% / 100% |

| Paired difference (95% CI) | Key facts | Judge score | Hallucination |
|---|---|---|---|
| FINAL v2 vs seed | +4.2 pts [−3.2, +11.5] | **+0.078 [+0.015, +0.144]** | +3.4 pts [−8.5, +15.3] |
| FINAL v2 vs FINAL | **+15.1 pts [+6.4, +23.8]** | **+0.094 [+0.023, +0.165]** | +5.0 pts [−10.0, +18.3] |

Seed and FINAL numbers are the stored 28 Nov answers (same model, prompt, temperature 0 and
judge), not re-run. FINAL v2 is the first knowledge base to beat the seed on the judge score
(significant) and on key facts (not significant). Its hallucination rate is the highest of the
three, but the intervals are wide. Targets (`TARGETS.md`): key facts ≥ 70% met, judge ≥ 0.75
met, hallucination ≤ 15% **missed**.

### 6d. Phase 2: fine-tuning Gemma 3 4B with AutoScientist

**AutoScientist win rate 0.793** (target 0.7; iteration 1: 0.511), the platform's own
measure (`results/autoscientist_final.json`). TARGETS F1 (≥ 60%) met.

Pre-registered in [`METHOD.md`](METHOD.md) (Phase 2) before launch. Base model
`google/gemma-3-4b-pt`, trained on the **1,295-row train split of the verified dataset only**
(validation and test never uploaded), uploaded raw, **augmentation 0 same-domain / 0 general**,
at most 2 iterations, no hyperparameter overrides. Run `e869f5f3` took 35 minutes and cost
**0 credits** (dashboard 921.691 before, 921.682 after; the 0.009 is judge calls). The
platform's best iteration: LoRA r 32 / α 64 on all 7 projections, 5 epochs, lr 1e-4, cosine.

**It overfits.** Training loss fell from 2.0 to **0.42**, while the platform's held-out eval
loss ended at **1.15** (`trainer_state.json` in the downloaded artifact). Five epochs on
1,295 rows is a lot; the model has learned the answer style and many of the facts by heart,
and it states wrong ones just as confidently (below).

**Evaluation.** test_v2 (60 questions, its fourth and last use), **no retrieval**, same answer
prompt, judge and metrics as 6a. All three models were run the same way on this laptop's CPU
(llama.cpp b12427, Q8_0, greedy, seed 7); the fine-tune is the PT model with the LoRA applied
at runtime. Each model is prompted in its own format: the downloaded adapter was trained with
a Llama-2 style `[INST]` template, so the fine-tune and PT use that one and IT uses Gemma's
own (recorded in METHOD.md before any test_v2 run). Failed judge calls were retried once per
the pre-written rule; one fine-tune answer is still unjudged (the per-run `eval_before_after_phase2_*.json` files predate the retries). Numbers from
`results/phase2_eval.json` and `results/phase2_url_check.json`.

| test_v2, no retrieval | Base IT (`gemma-3-4b-it`) | **Fine-tune** (PT + LoRA) | Base PT (floor) |
|---|---|---|---|
| **Key facts found** | 45.4% | **65.3%** | 26.4% |
| All key facts found | 11.7% | **26.7%** | 8.3% |
| Overall judge score (0–1) | 0.67 | **0.73** | 0.31 |
| Hallucination rate | 85.0% | 35.6% | 25.0% |
| Language match | 100% | 100% | 95.0% |
| Gives a URL / URL is the scheme's official site | 98.3% / 6 of 59 | 100% / **57 of 60** | 18.3% / 1 of 11 |

| Fine-tune, paired difference (95% CI) | Key facts | All key facts | Judge score | Hallucination |
|---|---|---|---|---|
| vs base IT | **+19.8 pts [+11.8, +27.5]** | **+15.0 pts [+5.0, +26.7]** | +0.059 [−0.004, +0.121] | **−49.1 pts [−62.7, −33.9]** |
| vs base PT | **+38.9 pts [+27.9, +49.0]** | **+18.3 pts [+5.0, +31.7]** | **+0.422 [+0.320, +0.519]** | +11.9 pts [−3.4, +27.1] |

* **Against the instruction-tuned base (the fair rival), the fine-tune finds far more key
  facts and hallucinates far less** (both significant). The judge-score gain is just short of
  significant. TARGETS F2 (key facts without retrieval ≥ 65%) is met, by a hair (65.3%).
* **Base PT is a floor, not a rival.** It has no instruction tuning, so it mostly continues the
  prompt instead of answering; its low hallucination rate comes from saying little.
* **Still 35.6% hallucination.** Without retrieval the fine-tune invents a wrong detail in
  about a third of answers, so it must not be used without retrieval for real users.
* **Hallucinated URLs.** The fine-tune learned the dataset's source line: 57 of 60 URLs are
  the right scheme's official site. The other 3 are real government sites for **another**
  scheme (e.g. pmjay.gov.in for the PMSBY accident cover), and on a dev question it gave
  kcc.gov.in for PM-KISAN. The base IT model invents domains (`ayushmanbharat.gov.in`,
  `ujwalawebsite.com`): only 6 of its 59 URLs are official. Hence the demo never shows a
  model-written URL (section 9).

**Extra condition: fine-tune + FINAL v2 retrieval** (added after the fine-tune-only results and
before the IT/PT results, run once; **descriptive only**, because the 6c FINAL v2 answers come
from a different, much larger model, gemma-4-26b-a4b-it via Adaption):

| test_v2, retrieval top 3 from FINAL v2 | FINAL v2, gemma-4-26b (6c) | Fine-tune + FINAL v2 | Difference (95% CI) |
|---|---|---|---|
| Key facts found | **76.0%** | 59.0% | −17.0 pts [−25.9, −8.1] |
| All key facts found | **41.7%** | 33.3% | −8.3 pts [−20.0, +3.3] |
| Overall judge score (0–1) | **0.80** | 0.63 | −0.175 [−0.271, −0.081] |
| Hallucination rate | 23.3% | 23.3% | 0 pts [−15.0, +15.0] |
| URL is the scheme's official site | 60 of 60 | 57 of 59 | |

Retrieval brings the fine-tune's hallucination rate down from 35.6% to 23.3%, but it also
lowers key facts from 65.3% to 59.0%, mainly on Hindi questions (63.7% → 46.2%; English
67.4% → 76.9%). Our reading, not tested: the model was trained on bare questions, so a long
prompt with three retrieved rows is unlike anything it saw in training. The 4B fine-tune is
well behind the 26B model with the same retrieval.

## 7. What we conclude

1. **Retrieval over verified data is what makes the assistant useful:** +19 to +24
   points of key facts over the model alone, on both sets.
2. **Adaption made answers longer, more complete and more "useful"** by the judge
   (run 2 scored highest on completeness and usefulness on the dev set). Its own score
   rose by 18–20%. But for a facts-first audience it also added unsupported numbers
   and claims, in about a third of rows.
3. **The gates recover much of that.** Unsupported numbers went from 33% to 0%,
   unsupported sentences from 30.1% to 5.7% (1.1% in FINAL v2), and hallucinations on the fresh test
   dropped by 13.8 points. Every change is logged, so a reviewer can audit each one.
4. **Lesson learned: gates alone did not recover all of it.** With the first, 378-row FINAL,
   the short, one-fact seed remained the most accurate knowledge base, and adding gated Adaption rows to it made accuracy
   worse (pre-registered primary result, −6.9 points). Our reading of the logs is
   that long rows crowd the top-3 retrieval with less exact text. We did not test
   this further, because that would mean tuning on the test set.
5. **More verified coverage fixed it.** FINAL v2 (`data/final_v2.jsonl`: 1,433 verified rows
   across 38 schemes, including official-site facts, colloquial, scenario, Hinglish and English
   questions, adapted by Adaption and gated again) is the first knowledge base to beat the seed:
   judge score 0.80 vs 0.73 (significant), key facts 76.0% vs 71.9% (not significant). Its
   hallucination rate (23.3%) is not lower than the seed's (20.3%; difference not significant).
6. **Recommendation and published dataset:** for this use, adapted data should go through a
   source-checking gate and keep a verified answer as the fallback. **FINAL v2
   (`data/final_v2.jsonl`) is the published Adaption-improved dataset.** The seed, the 378-row
   FINAL (`data/final_claimgate.jsonl`) and all the measurements above are kept, including the
   negative result in 6a.

### What I would do next

* **Shorter answers and per-fact chunking for retrieval:** split each gated answer into
  one-fact chunks, so retrieval sees seed-sized units while answers keep Adaption's
  fuller wording. To be judged on a new held-out set, not test_v2.
* **Fine-tune with AutoScientist** (done, section 6d: win rate 0.793; without retrieval it
  beats the base instruction model on key facts and hallucination, but it overfits). Next:
  fewer epochs, and training prompts that include retrieved rows, judged on a new held-out set.

## 8. Limitations

* **Source freshness.** Wikipedia can lag scheme changes (interest rates, subsidy
  amounts). Dated facts say so. MGNREGA's English article is in the past tense, and
  Hindi Wikipedia's MUDRA article swaps two loan categories (those rows were dropped).
  Users are always sent to the official portal.
* **The number gate checks presence, not meaning.** A supported number can still be
  attached to the wrong fact.
* **Claim checking is done by an LLM.** 5.7% of kept sentences were labelled
  unsupported on a second pass, and the checker is strict, sometimes rejecting
  harmless advice (e.g. "ask at a CSC").
* **LLM judge.** One judge model scores the answers. Hallucinations count only when the
  judge quotes a specific false claim. 1–4 answers per condition could not be scored.
* **Small test set.** 60 fresh questions detect only large differences. Key facts were
  written from the seed's sources, so the test measures coverage of those facts.
* **One answer model, simple retrieval** (TF-IDF, top 3). Better retrieval or
  re-ranking might change the COMBINED result. Not tested.
* **Hinglish is not adapted.** Adaption's model answered every Roman-script Hindi
  (Hinglish) question in Devanagari, in every config we tried, so the 225 Hinglish rows in
  FINAL v2 are our verified answers, not Adaption's. Code-mixed users are a large part of
  India's phone users, so this is a real gap in the platform for this use.
* **Stored baselines.** In the FINAL v2 comparison (6c) the seed and FINAL answers are the
  stored 28 Nov results, not re-generated; the answer model is deterministic at temperature 0
  but the API may have changed in between.
* **The fine-tune overfits and still hallucinates.** Train loss 0.42 vs held-out eval loss
  1.15; 35.6% hallucination on test_v2 without retrieval; 3 of 60 answers cite another
  scheme's official site. It was trained on bare questions, and with retrieval its key-fact
  recall drops (59.0% vs 65.3%). Phase 2 numbers come from local Q8_0 inference of the
  downloaded adapter (applied to Google's PT weights; the platform trained on Together's copy
  of the same model), not from Adaption-hosted inference.
* **Model-written URLs are not trusted.** All models write plausible but wrong URLs at times
  (the base IT model mostly invents them), so the demo always takes the link from the
  retrieved row.
* **Central schemes only**, 38 of them; no state schemes; text only, no voice.
* Adaption run 1 sat at 0% progress for about 1.5 hours before completing. Status
  endpoints sometimes lagged the dataset record.

## 9. Demo

```sh
uv sync
echo 'ADAPTION_API_KEY=...' > .env      # never committed
uv run python app.py                    # http://127.0.0.1:7860
KB=seed uv run python app.py            # or KB=final, KB=combined
```

Hindi question in, a simple answer out with the official website and the exact
Wikipedia revision. Default knowledge base: **`KB=final_v2`** (`data/final_v2.jsonl`, 1,433
verified rows), the best on test_v2 (section 6c: key facts 76.0%, judge 0.80). `KB=final`
(older 378-row FINAL), `KB=seed` and `KB=combined` are also available.

**Source links always come from the retrieved scheme rows, never from the model's text.** Any
URL or "स्रोत:/Source:" line the model writes is removed before the answer is shown, because
models write plausible but wrong URLs (section 6d). Demo video: `docs/demo.mp4`.

## 10. Reproduce

```sh
uv run python scripts/fetch_wikipedia.py                  # sources
uv run python scripts/build_seed.py                       # seed + grounding checks
uv run python scripts/build_test.py && uv run python scripts/build_test.py --v2
uv run python scripts/adaption_run.py upload              # then: estimate, adapt PLAN, status, eval, download
PYTHONPATH=scripts uv run python scripts/fact_gate.py data/improved_run1.jsonl data/final.jsonl
PYTHONPATH=scripts uv run python scripts/claim_gate.py
PYTHONPATH=scripts uv run python scripts/evaluate.py --test data/test_v2.jsonl --tag _test_v2 \
  --kbs "none,seed,run1=data/improved_run1.jsonl,final_numgate=data/final.jsonl,final=data/final_claimgate.jsonl,combined=data/final_claimgate.jsonl"

# Phase 2 (AutoScientist fine-tune; local llama.cpp evaluation, see METHOD.md "Serving record")
uv run python scripts/phase2_autoscientist.py prepare     # then: recommend, launch --approved, status
scripts/phase2_eval_local.sh ft it pt ft_rag              # needs ~/llm-local (Q8_0 GGUFs + LoRA GGUF)
uv run python scripts/phase2_compare.py rejudge && uv run python scripts/phase2_compare.py report
uv run python scripts/url_check.py results/eval_items_phase2_*.jsonl
uv run python scripts/hero_chart.py                       # README hero chart
```
Backup route on a free Colab T4: `notebooks/phase2_eval_colab.ipynb`.

| File | What |
|---|---|
| `data/seed.jsonl` | 321 verified seed rows |
| `data/improved_run1.jsonl`, `_run2`, `_pass2` | raw Adaption exports |
| `data/final.jsonl` | run 1 after number + language gates (392) |
| `data/final_claimgate.jsonl` | first FINAL, after all gates (378; lost to the seed, 6a) |
| `data/final_verified.jsonl` / `data/final_v2.jsonl` | 1,433 verified rows / **FINAL v2, the published dataset** (C1 Adaption run + all gates) |
| `data/official_facts.jsonl` | 116 restated facts from 12 schemes' official sites |
| `data/upload/phase2_train.jsonl` | the 1,295-row train split uploaded to AutoScientist (made by `prepare`; not committed) |
| `data/test.jsonl` / `data/test_v2.jsonl` | development set / fresh frozen test set |
| `results/phase2_eval.json`, `results/phase2_url_check.json` | Phase 2 test_v2 results (after judge retries) |
| `results/` | Adaption evaluations, audits, gate logs and reports, eval items and charts |

## Team

Solo: **Samkit Jain**.
