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
