# Pre-registered method for the final evaluation

Written and committed on 2026-11-28, **before** the claim gate or the combined
knowledge base was built and before any model saw `data/test_v2.jsonl`.
The fresh test set was frozen one commit earlier (see `data/TEST_V2_FROZEN.txt`,
sha256 `e451b998eb1a10c10561b3e668fe47a5d7d5c0e0bbe8fc6a2da69f24c53836d8`).
Nothing below is changed after results are seen. Any deviation is listed at the end
of this file under "Deviations", with the reason.

## Data sets

| Name | What it is |
|---|---|
| Development set | `data/test.jsonl`, 100 questions. Used while designing the fact gate. **Not held out**; reported only as "development set". |
| Test set | `data/test_v2.jsonl`, 60 questions, frozen before this method. The only set used for the final claims. |

`test_v2` key facts come from the facts already verified in the seed (each traced to
an exact Wikipedia revision, CC BY-SA 4.0) and the schemes' official portal addresses.
No new pages were read to write it, so the test measures what the knowledge bases
contain, not the model's own memory.

## Knowledge bases (conditions)

| Condition | Rows | Built how |
|---|---|---|
| `none` | 0 | No retrieval. |
| `seed` | 321 | `data/seed.jsonl`, hand-written, one verified fact per row. |
| `run1` | 520 | Raw Adaption run 1 export (adapt + web grounding + Expand 200). |
| `final_numgate` *(secondary)* | 392 | run1 → number gate → language gate → official URL line (`data/final.jsonl`, already built). |
| `final` | ≤392 | `final_numgate` → **claim gate** (below) → `data/final_claimgate.jsonl`. |
| `combined` | 321 + rows of `final` | `seed` rows plus `final` rows, with the seed-anchor retrieval rule. |

## Claim gate (non-number claims)

* Applied to every row of `data/final.jsonl`. The trailing "स्रोत:/Source:" line is not checked.
* Sentences are split with the same splitter as the number gate (`. । ! ?` and newlines).
* Checker model: `qwen3.5-397b` via Adaption, temperature 0, seed 7. A different model
  family from the answerer (`gemma-4-26b-a4b-it`) and the judge (`deepseek-v4-flash`).
* Evidence given to the checker for a row of scheme S: all seed rows of S (question and
  answer) and the full plain text of S's English and Hindi Wikipedia articles.
* Label per sentence, as JSON: `supported` (the evidence states or directly implies it),
  `unsupported` (a factual claim the evidence does not support or contradicts), or
  `no_claim` (pure advice or a pointer with no checkable fact, e.g. "check the official
  website", "ask at your bank").
* `unsupported` sentences are removed. `supported` and `no_claim` sentences are kept, in order.
* If what remains has fewer than 8 words, or no `supported` sentence: a seed-derived row
  falls back to its seed answer; an expanded row is dropped.
* The official URL line is re-attached. Every removal and fallback is logged to
  `results/claim_gate_log.jsonl`.
* Reported: % of checked sentences labelled `unsupported` before the gate, and the same
  measure after (a second pass of the same checker over the kept sentences), plus rows
  kept, repaired (sentences removed), fallen back to seed and dropped.

## Retrieval

* Same as before for every condition: TF-IDF over character 2-4-grams, top 3 rows.
* `combined` only, seed-anchor rule: take the top 3. Let S be the scheme of the
  top-ranked row. If none of the 3 is a seed row and the seed has a row for S, replace
  the 3rd result with the highest-scoring seed row of scheme S.

## Answering and scoring (unchanged from the development runs)

* Answer model `gemma-4-26b-a4b-it`, temperature 0, seed 7, same system prompts
  (Hindi or English chosen by the question's script) and one language retry.
* Key-fact match: share of key facts found in the answer, any accepted spelling,
  Devanagari digits and thousands separators normalised.
* Judge `deepseek-v4-flash`, blind to the condition: correct, complete, useful, simple
  (each 0-2) and `false_claim` (a hallucination is counted only when the judge quotes
  one). Language match is computed in code.
* Overall judge score = (correct + complete + useful + simple) / 8.

## Hypotheses and statistics

* **Primary:** `combined` vs `seed` on key-fact match.
* **Secondary:** `final` vs `run1` (effect of the full gate), `final` vs `final_numgate`
  (effect of the claim gate), `combined` vs `final`, `final` vs `seed`; on key-fact
  match, overall judge score and hallucination rate.
* Paired by question; mean difference with a 95% bootstrap interval (5,000 resamples,
  random seed 0). Questions the judge failed to score are left out of judge metrics only.
* A difference is called significant only when its 95% interval excludes 0. With 60
  questions, small effects will not be detectable; that is reported, not hidden.
* Whatever the outcome, all conditions and all of the measures above are reported.

## Deviations

Implementation details that the plan above did not fix, recorded before any test_v2 run:

1. **One checker call per row, not per sentence.** The evidence for a scheme is up to
   ~40k characters; sending it once per sentence would multiply cost about sixfold. The
   call lists the row's sentences, numbered, and the checker returns one label per
   sentence, as specified. A reply whose label count does not match is treated as a
   checker error.
2. **Checker reasoning set to `none`.** With `reasoning_effort` `low` or the default,
   `qwen3.5-397b` spent its whole 8,000-token budget reasoning and returned an empty reply
   (tested on row `pmgsy-05`: 92 s and 87 s, empty); with `none` it returned valid JSON in
   about 5 s. Client timeout 180 s with one retry, so a stuck call cannot hang the run.
3. **Rows the checker fails on** (empty or malformed reply after the retry) are kept
   unchanged and counted as `checker_error` in the report, rather than guessed at.
4. **ID prefix in `combined`.** FINAL rows keep the seed id they came from, so in the
   combined KB their ids get an `f:` prefix to keep seed and FINAL rows apart.

---

# Phase 0–1 (scaling the verified dataset), written 2026-11-29 before any of it runs

## Phase 0: protecting the test sets

* `scripts/leak_check.py` compares every row of a dataset (all question-like fields)
  with every dev and test question. Three checks: **exact** (same normalised question,
  or a test question copied into the row), **fuzzy** (word Jaccard ≥ 0.6), **fact** (same
  scheme, an aspect in common, the row's question contains every number of the test
  question, and Jaccard ≥ 0.3). Writes `results/leak_check.json`.
* On the existing seed it found 6 hits, all against the **development** set and none
  against test_v2: those dev questions had been built by joining seed facts. Decision
  (owner, 2026-11-29): **decontaminate the dev set**. The 6 dev questions are listed with
  their seed pairs in `data/dev_excluded.json` and skipped from now on (dev = 94). The
  seed rows stay. After that, seed and FINAL have 0 leaks.
* Every generated candidate that fails the leak check is dropped inside the pipeline and
  logged. The **published verified dataset must then score 0 leaks**; if it does not, or if
  the seed ever fails, work stops.
* **Validation split.** 10% of the verified dataset, chosen by group: all rows derived
  from one seed row (the seed row itself and every variant of it) share one group, so a
  fact never appears in both train and validation. Groups are sampled with random seed 0.
  Model selection in Phase 2 uses only this validation split.
* **Status of test_v2.** It was used once, on 2026-11-28, for the pre-registered
  knowledge-base comparison (results in README). It will be used once more, at the end of
  Phase 2, for the pre-registered fine-tuning comparison, and for nothing in between. Known
  caveat: that first run told us short seed rows retrieve better than long rows; this
  is public in the README and is the only test_v2 information used in this plan.

## Phase 1: growing to ≥ 1,200 verified rows

**Sources.** Text comes from Wikipedia only (CC BY-SA 4.0), as before. Official `.gov.in`
pages are not openly licensed (e.g. PMJDY: content "may not be reproduced partially or
fully, without due permission"), so they are used **only to cross-check** facts and as
the address users are sent to; no text is copied from them (owner decision, 2026-11-29).
The 38 schemes already covered exceed the 25–30 target, so no schemes are added.

**Candidates from Adaption.** Four `datasets.adapt` jobs, one per style, each on an
upload built from the 321 seed rows (test questions are never uploaded):

| Job | Question style | Answer language |
|---|---|---|
| `colloquial` | everyday spoken Hindi in Devanagari, with typical spelling slips | Hindi (Devanagari) |
| `hinglish` | Hindi typed in Roman script | Hinglish (Roman script) |
| `scenario` | "am I / is my … eligible if …", first person, in the seed row's language | same as question |
| `english` | plain English | English |

* Columns: `prompt` = seed question, `completion` = seed answer, `context` =
  `scheme_facts` (every seed Q&A of the same scheme) and `official_portal`.
* Recipes: deduplication and prompt rephrase on, reasoning traces off. Length
  `detailed`. **Web grounding off**: in run 1 it came with 33% of rows carrying unsupported
  numbers. **No Expand**: in run 1, 81 of 199 expanded rows were off-topic.
* Blueprint per job: rewrite the question in the job's style; answer in 60–110 words,
  in the question's language, using only facts in `scheme_facts`; end with
  `स्रोत: <official_portal>` / `Source: <official_portal>`.
* A 12-row probe of the `hinglish` blueprint runs first to check that Adaption follows a
  style instruction; anything learned is recorded below as a deviation before the full jobs.
* Credits: `estimate=True` before every job; under 15 credits runs, above 15 waits for the owner.

**Also included:** the 378 rows of `data/final_claimgate.jsonl` (run 1 after the number
and claim gates), unchanged.

**Gates on every new candidate, in this order** (each removal is logged to
`results/verified_gate_log.jsonl`):
1. **Style and language gate.** A 3-way detector: `hi` if ≥ 30% of letters are
   Devanagari; else `hinglish` if the text has ≥ 2 common Roman-Hindi words (a fixed list
   in `scripts/build_verified.py`: hai, kya, mujhe, milega, kitna, kaise, ...); else `en`.
   The question and answer must both match the job's target. No repair by translation
   (that would add unchecked text): a mismatch is dropped.
2. **Number gate** (`fact_gate.number_gate`, unchanged): every number must be in the
   scheme's articles or seed rows; a sentence with an unsupported number is removed, and
   a row left with no content is dropped.
3. **Claim gate** (`claim_gate.py` method, unchanged: `qwen3.5-397b`, evidence = scheme's
   seed rows + articles): unsupported sentences removed; under 8 words or no supported
   sentence → dropped (no seed fallback, as these are variants of seed rows that are
   already in the dataset).
4. **Official URL line** re-attached; **leak filter** (Phase 0); **near-duplicate filter**
   (question Jaccard ≥ 0.9 with an earlier row of the same scheme → dropped).

**Reported** (`results/verified_report.json`): candidates, kept, repaired, dropped
(by gate); % rows with an unsupported number before/after; % sentences unsupported
before/after (the after measure is a second claim-checker pass); language match %;
share of answers 60–110 words; rows per style, language and scheme.

**Verified dataset** = seed (321) + FINAL (378) + gated candidates, written to
`data/final_verified.jsonl` with `split` = train/validation. Target 1,200–1,500 rows.
If fewer than 1,200 survive, this is reported as is, and further generation needs a new
plan here first.

**Adaption evaluation of the verified dataset.** `get_evaluation` is only available
after an adapt run, so the verified dataset is uploaded and given one adapt pass
(the same rules as above, `colloquial` blueprint switched off, length `concise`). Its
**score_before** is the quality of the verified dataset as published, compared with the
seed's 5.0. The pass's output is **not** used, since it has not been through the gates.
Estimate first, as above.

### Phase 1 deviations (recorded before the full jobs run)

P1-1. **Questions are styled before Adaption, not by it.** The 12-row `hinglish` probe
(1 credit, `data/grow/hinglish_probe.jsonl`) showed that Adaption's `prompt_rephrase`
did not restyle the question: it turned each prompt into a context-stuffed instruction
("निम्नलिखित संदर्भ सामग्री का उपयोग करके प्रश्न का उत्तर दें: …"). The answers *did*
follow the blueprint: Hinglish, 60–110 words, facts from `scheme_facts` only, source
line at the end. So:
* `scripts/make_questions.py` writes the styled user questions first, one call per
  scheme and style, with `qwen3.5-397b` through Adaption's chat API (prompt in the
  script). It sees only the seed rows of that scheme (never a dev or test question) and is
  told to keep the same information need and to add no number that is not in the seed
  question or answer.
* A styled question is kept only if its 3-way language is the job's target, it is not a
  near-copy of the seed question (Jaccard < 0.9), and it passes the leak filter. Every
  rejection goes to `results/question_gen_log.jsonl`.
* The four adapt jobs then run with `prompt_rephrase` **off**. Adaption writes only the
  answers, with the same blueprint answer rules as before. The row's question is our
  styled question (the `instruction` column), not Adaption's `enhanced_prompt`.
* The probe's own Adaption score was 5.0 → 4.7 (−6%). It is reported with the other jobs.

P1-2. The Adaption evaluation pass on the verified dataset (last paragraph above) uses
the run-1 blueprint (`BLUEPRINT` in `scripts/adaption_run.py`) with length `concise` and
`prompt_rephrase` off. ("`colloquial` blueprint switched off" above meant: no style
blueprint.)

P1-3. **Questions must say which scheme they ask about.** A spot check found styled
questions such as "इस योजाना से कौन सी बिमारी से बचाव मिलत है?" that never name the scheme.
Matching scheme names exactly would also drop good misspelled or Roman-script questions
("आयुसमान कार्ड", "standup india"), which are the styles we want. So a question is dropped
when no scheme alias matches **and** it points at "this scheme" instead (इस योजना/योजाना/
स्कीम/कानून, this scheme/yojana, is/iss yojana/scheme). Applied to
`data/grow/questions_*.jsonl` before upload, and logged in `results/question_gen_log.jsonl`.

P1-4. **Pilot results and blueprint B.** With the prompt fixed to the question only
(median 7–12 words), three 12-row pilots still lost Adaption score: hinglish 5.0 → 4.1,
colloquial 5.0 → 4.2, english 6.0 → 4.5. The drop is in completion quality (hinglish
4.83 → 2.17), while prompt quality rose (+7.5%). The blueprints that lost score here and
in pass 2 (−32.9%) share a forced "Source:" last line and "use only these facts, else
say so and send the user to the website". Runs 1 and 2 (+20%, +18%) had neither. Both
are redundant inside Adaption: the gate re-attaches the official URL line, and the number
and claim gates enforce grounding. Blueprint B drops the two clauses and asks for a
complete, helpful answer from the scheme facts, without inventing amounts, ages or dates.
One 12-row English pilot of B (1 credit) runs. The four jobs use B only if it shows a
positive gain with prompts under 50 words (owner's condition); otherwise the owner decides.
The Adaption score is used only for choosing the blueprint, never on test_v2.

P1-5. **Sampling rule for the verified dataset** (owner, 2026-11-29; fixed before the build).
* Always kept: all 321 seed rows, all FINAL rows (Adaption run 1 after the gates), and all
  official-fact rows (P1-6).
* Gated Adaption candidates are then sampled to reach **T = 1,500 rows** at about **60% Hindi,
  15% Hinglish, 25% English**, with colloquial/misspelled rows making up at least ⅓ of the
  Hindi rows. Target counts per language: Hindi 900 (of which colloquial ≥ 300),
  Hinglish 225, English 375. The fixed rows count toward these targets first.
* Pools: Hindi = colloquial + Hindi scenario candidates (colloquial first, up to its
  quota); Hinglish = hinglish candidates; English = english + English scenario
  candidates. Within each pool, candidates from schemes that still have < 30 rows come
  first, in random order, then the rest, in random order. Uses `random.Random(0)`.
* If the fixed rows already exceed a language's target, no candidates of that language
  are added. If a pool runs out, T shrinks (never below 1,200 without saying so).
* The actual mix is recorded in `results/verified_report.json` and `TARGETS.md`.

P1-6. **Official facts (documents, how to apply)** (owner, 2026-11-29).
* Sources: each scheme's own official site (the `official_portal` in the seed) and
  data.gov.in (GODL-India). **myscheme.gov.in is skipped**: its Terms of Use say "to
  access, monitor, or copy the platform pages is prohibited unless expressly authorized"
  (see DATA_LICENCE.md). A site is also skipped, and recorded, if its robots.txt disallows
  the page, if it does not answer, or if it serves only a script-rendered shell.
* Fetching: `scripts/fetch_official.py`, at most 8 pages per site (the portal page plus
  same-site links whose text or address mentions documents, apply, eligibility, FAQ,
  guidelines, आवेदन, दस्तावेज, पात्रता), 1 request per second, robots.txt obeyed. The
  text of each page and its copyright/terms page, if linked, is saved with the fetch date.
* Extraction: `qwen3.5-397b` reads one page and proposes short one-fact rows (aspects:
  documents, apply, eligibility, benefit), each in Hindi and English. Each row must quote
  the exact supporting sentence from the page.
* **Verification (in code, no model):** the quote must occur in the page text (whitespace
  and case normalised), and every number in the answer must occur in the quote. Otherwise
  the row is dropped and logged (`results/official_facts_log.jsonl`).
* Text is not copied: answers restate the fact in simple words. Rows carry
  `fact_source` = the official page address and `fact_licence` = the site's stated policy.
  The official facts are also added to that scheme's evidence for the number and claim
  gates.
* **Every answer in the verified dataset ends with the scheme's official URL**, and every
  row keeps where its facts came from in a separate `fact_source` field (the Wikipedia
  revision link, or the official page).

P1-7. **The four blueprint-B jobs** (job → Adaption score): scenario 5.0 → 5.2 (+4.0%),
hinglish 6.0 → 5.9 (−1.7%), english 6.0 → 5.5 (−8.3%), colloquial 6.0 → 5.1 (−15.0%); all
grade C. Gated against seed + Wikipedia evidence, as pre-registered. The official facts
were not ready yet, and these answers were written from seed facts only.

---

# Phase 1b: FINAL v2, maximising Adaption's own score (owner, 2026-11-29)

Written before any of it runs. Goal set by the owner: Adaption gain ≥ +25%, grade B
(≈ 7/10), no grade D, without breaking our gates. Credit cap for Phase 1b: 40.

**Pilot sweep** (tuning here is allowed; the pilots never touch test_v2).
* Sample: 30 rows of `data/final_verified.jsonl`, stratified by language in proportion to
  the dataset (`random.Random(0)`). Columns uploaded: `instruction`, `response`,
  `scheme_facts` (all verified facts of the scheme: seed rows plus official facts),
  `official_portal`. Each run gets its own upload of the same 30 rows.
* Configs (recipes: deduplication on in all):
  * C1: run-2 settings, length `detailed`, no blueprint, prompt rephrase off, reasoning traces off.
  * C2: C1 + reasoning traces.
  * C3: C1 + structured-answer blueprint (question's language; short sections
    पात्रता/Eligibility, लाभ/Benefits, दस्तावेज़/Documents, आवेदन कैसे करें/How to apply;
    plain words; no fact-restriction clause; no forced source line).
  * C4: C3 + `context` mapping (`scheme_facts`, `official_portal`); prompt = question only.
  * C5: C4 + prompt rephrase on.
* Each config runs **twice** (noise check), 10 runs in all. Estimate first.
* Every pilot output goes through our gates: number gate, claim gate, language gate (the
  target is the row's language), official URL line. Evidence = seed rows + Wikipedia +
  official facts of the scheme.
* **Choice rule:** a config qualifies only if its median prompt length is < 50 words. Among
  qualifying configs, take those whose mean post-gate drop rate is within 10 points of the
  lowest; pick the highest mean Adaption gain; ties go to the lower drop rate.

**Full run.** The winning config runs once on all of `data/final_verified.jsonl` (estimate
first; Phase 1b stays under 40 credits). Its output goes through the same gates. A row
whose adapted version fails a gate **keeps its pre-Adaption verified version**, so FINAL v2
has the same rows, groups and split. Reported: Adaption before/after/gain/grade/percentile
(this is Adaption's score of its own raw output, *before* our gates; said so wherever
quoted), % of rows whose adapted version passed the gates (target ≥ 90%), unsupported
numbers (target 0%), unsupported sentences (target ≤ 5%), language match, URL line.
Output: `data/final_v2.jsonl`.

**test_v2, once, for FINAL v2.** The protocol is the same as the pre-registered evaluation
(retrieval top 3, answer model, judge, metrics, paired bootstrap), with FINAL v2 as the
knowledge base, compared with the stored seed and FINAL results. This is the **third** use of
test_v2 (28 Nov evaluation; this; the Phase 2 comparison still to come). It is a secondary
comparison, not a pre-registered hypothesis, and is labelled that way. Nothing is changed
after seeing it.

P1-8. **Rebuild of the verified dataset** (owner, 2026-11-29; written before the rebuild runs).
Replaces the P1-5 assembly. `data/seed.jsonl` stays unchanged as the "before" set.
* **Formatting fixes to FINAL rows (run 1), formatting only:** empty list markers (a
  `1.`/`2)` followed only by another marker or the end of the text) are removed. Rows whose
  answer is Hinglish by `lang3` but labelled `en` are relabelled `hinglish` (2 rows:
  `svanidhi`, `ujjwala`). No words are changed.
* **Number checker:** list markers are not numbers. A `N.` or `N)` followed by a space is a
  marker if it starts a line or a sentence (after `.`, `।`, `!`, `?`), or if `1.` … `N-1.`
  also occur as markers in the same answer (inline lists). Official-fact numbers (quote and
  answer) count as supported for their scheme (P1-6) in the report's number check too.
  Target: 0% rows with unsupported numbers, all rows included.
* **One answer per question:** questions are compared exactly after lower-casing and
  removing punctuation and extra spaces. For a seed question with a FINAL rewrite, the
  FINAL row is kept and the seed row left out; a seed row whose FINAL version was dropped by
  the gates stays. Official-fact rows and candidates whose question already occurs are left
  out. Near-duplicates (word Jaccard ≥ 0.9 within a scheme) are still removed from candidates.
* **Refill to T = 1,500** from the unused gated candidates, same mix as P1-5 (Hindi 900 of
  which colloquial ≥ 300, Hinglish 225, English 375); the fixed rows count first. Hindi:
  colloquial up to 300, then Hindi scenario, then more colloquial if scenario runs out.
* **Priority within each pool**, re-evaluated after every pick: (1) candidates from schemes
  that still have < 30 rows, (2) then candidates whose fact type is `documents` or `apply`,
  (3) then the rest; ties in a fixed random order (`random.Random(0)` shuffle). A candidate's
  fact type is that of its seed row.
* Target: < 2% duplicate questions by exact question. If a pool runs out, T shrinks (never
  below 1,200 without saying so). Validation split as before (grouped 10%, `random.Random(0)`).

P1-9. **Renumbering 3 FINAL rows** (owner, 2026-11-29; formatting only, decided after the P1-8 report).
In `f:svanidhi-01`, `f:exp-svanidhi-710030` and `f:soil_health-01` a numbered list starts at
2 or 3 after a heading (the claim gate had removed the first items). Their list markers are
renumbered 1, 2, … in order. No words change. The C1 full run uses the renumbered rows.
Accepted by the owner: 1,433 rows at the mix reported in P1-8.

Deviation (2026-11-29). While testing `evaluate.py --stored`, a 2-question smoke run used
test_v2 questions (with `final_verified.jsonl` as knowledge base) instead of the dev set.
Nothing was tuned; the outputs were deleted unread. Recorded here so the count of test_v2
uses is complete.

---

# Phase 2: fine-tuning with AutoScientist (owner, 2026-11-29; written before anything runs)

**What is trained.** `data/final_verified.jsonl`, **train split only** (1,295 rows; the 138
validation rows and both test sets are never uploaded). Columns: `prompt` = `instruction`,
`completion` = `response`. Uploaded as a raw dataset (no `adapt` step, so no rewriting).

**Settings (API launch, `autoscientist.create`).**
* Base model: `google/gemma-3-4b-pt` (Gemma 3 4B, "Tiny < 10B"), instruction tuning (SFT).
* **Augmentation off:** `augmentation_domain_rows = 0` (synthetic scheme facts would be
  unverified and break the verification claim) and `augmentation_general_rows = 0`. If the
  API refuses 0 for general rows, the smallest accepted value is used and recorded; domain
  rows stay 0 or nothing is launched. The UI default (+9,840 domain, +9,840 general) is not used.
* `max_iterations = 2`; `target_win_rate` left at the platform default (recorded).
* Hyperparameters not overridden. `recommend_hyperparams` is called first (free) and its
  values are recorded; the UI recommended LoRA r 32 / α 64, 3 epochs, lr 1e-5, cosine,
  `train_on_inputs = false`. Any difference between the two is reported.
* The values the platform actually resolves (returned by `create`) are saved to
  `results/autoscientist_run.json`.

**Cost control.** Neither the UI nor the API shows a credit estimate for AutoScientist.
* The owner reads the dashboard balance just before launch and about 10 minutes after.
  If the run is spending more than **60 credits per hour** (more than about 10 credits in
  those 10 minutes), it is cancelled with `autoscientist.cancel`.
* Hard stop: the total balance stays **≥ 800**; the run is cancelled before it could cross it.
* The run is cancelled at once if the `create` response shows any domain augmentation rows.
* Every reading goes into `results/credits_log.json` ("dashboard, read by the user").

**Evaluation (test_v2, no retrieval).** Same 60 questions, same answer prompt, same judge
and metrics as the pre-registered protocol, but **no retrieved context**, so it measures
what the model knows by itself. Conditions:
1. **Base instruction-tuned model** (`gemma-3-4b-it`): the fair comparison for a chat use.
2. **Fine-tuned model** (best AutoScientist iteration).
3. **Base pretrained model** (`gemma-3-4b-pt`), reported too because the fine-tune starts
   from it. A pretrained model without instruction tuning does not follow instructions
   well, so condition 3 is a floor, not a fair rival; the README says this.
Decoding is greedy (temperature 0) with the same maximum length for all three. How the
models are served (Adaption inference for the trained model, or local inference) is checked
and recorded before the evaluation runs; all three use the same route where possible.
* Reported: key facts found, judge score, hallucination rate, language match, source link,
  each with paired bootstrap 95% intervals (fine-tuned vs IT; fine-tuned vs PT).
* Targets (TARGETS.md): F1 AutoScientist win rate ≥ 60% (the platform's own measure, from
  its JSON); F2 fine-tuned key facts without retrieval ≥ 65%.
* This is the last planned use of test_v2. Nothing is tuned on it.

Deviation (2026-11-29, Phase 1b full run, before test_v2). After the claim gate, 19 adapted
answers still showed "unsupported" numbers in the final text. All were list markers that the claim gate's
re-join had moved from a line start to after a colon or a `---` line (e.g. "हैं: 1. लाभार्थी").
Rather than change the number rule after seeing data, these 19 rows were treated as failing
the number gate, so they keep their pre-Adaption verified version (the pre-registered fallback).
Effect: adapted-version keep rate 83.5% -> 82.2%; FINAL v2 unsupported numbers 1.3% -> 0%.

Serving record (2026-11-29, Phase 2, written after training and before any test_v2 run).
* **Trained model.** AutoScientist run `e869f5f3`, succeeded after 2 iterations, best win rate
  0.7926 (target 0.7); best iteration LoRA r 32 / α 64, 5 epochs, lr 1e-4, cosine, all 7
  projection modules, `train_on_inputs = false` (`results/autoscientist_final.json`). The
  platform searched these itself; we overrode nothing. Downloaded artifact: PEFT LoRA,
  sha256 d1819ba1…c8dc; trained on `togethercomputer/gemma-3-4b-pt` (text-only copy of the
  Gemma 3 4B PT weights); we apply it to `google/gemma-3-4b-pt`, assumed identical text weights.
* **Route (all three):** llama.cpp b12427 `llama-server` on this laptop's CPU, Q8_0 base,
  greedy, seed 7, 400-token cap, `--kbs none`; the fine-tune is PT Q8_0 + the LoRA (f16 GGUF
  from `convert_lora_to_gguf.py`) applied at runtime, scale 1.0.
* **Prompt format (deviation from the plan to use the Gemma template for all three).** The
  artifact ships the template it was trained with, a Llama-2 style `[INST] <<SYS>> … [/INST]`
  format, not Gemma's `<start_of_turn>` format. Prompting the fine-tune in a format it never
  saw would measure the mismatch, not the fine-tune. So: **IT** uses its own Gemma 3 template;
  **fine-tune** uses its shipped training template; **PT** (no template of its own) uses the
  same training template as the fine-tune, so fine-tune vs PT differ only by the LoRA weights.
  Same messages (system + user) for all three.
* Checked on 2 dev questions only (`data/test.jsonl`, `results/*phase2_ft_dev_smoke*`):
  Hindi answers with the source line, clean stop, ~21 s per answer.
* Judge failures (added 21:40 IST, after the fine-tune run, before the IT and PT runs finish):
  3 of 60 fine-tune rows (v008, v021, v047) got an empty judge reply, so they were not scored.
  Rule for all three models: after the runs, every row whose judge call failed is judged again
  (same answer, same judge prompt; up to 2 more tries). Answers are never regenerated. Rows still
  failing are reported as unjudged.

Extra Phase 2 condition (2026-11-29 21:45 IST), **added after FT-only results, before IT/PT
results**. Requested by the owner after seeing the fine-tune's no-retrieval numbers above.
* **FT + FINAL v2 retrieval:** the fine-tune (PT Q8_0 + LoRA, its own training template, same
  local route) answers test_v2 with top-3 retrieval from `data/final_v2.jsonl`: the same
  retriever (TF-IDF char 2-4 grams), answer prompt, judge and metrics as the 6c evaluation.
* Run **once**, after the PT run. Condition name `ft_final_v2`.
* Compared with the stored 6c FINAL v2 condition (`results/eval_items_test_v2_final_v2.jsonl`,
  answered by gemma-4-26b-a4b-it through Adaption): paired bootstrap 95% intervals on the same
  60 questions. Different answer model, so the comparison is **descriptive only**; no
  hypothesis is tested with it.
