# Dataset card: FINAL v2 (`data/final_v2.jsonl`)

## What it is

Question/answer rows that explain **38 Indian central government welfare schemes** in simple
language: who is eligible, what you get, which documents you need and how to apply. Each answer
ends with the scheme's official website. It is the published dataset of Yojana Sahayak and the
default knowledge base of the demo app. Results: [README, Results at a glance](README.md#results-at-a-glance)
and [section 6c](README.md#6c-final-v2-phase-1b-secondary-comparison-on-test_v2).

| | |
|---|---|
| Rows | **1,433** (train 1,295 / validation 138, split grouped by fact) |
| Schemes | **38** central schemes (e.g. PM-KISAN, PM-JAY / Ayushman Bharat, Ujjwala, MGNREGA, Sukanya Samriddhi, Atal Pension). No state schemes |
| Languages | Hindi (Devanagari) 833 (58.1%), English 375 (26.2%), Hinglish (Roman-script Hindi) 225 (15.7%) |
| Question styles | `run1` 378, `colloquial` 304, `hinglish` 223, `english` 213, `scenario` 204, `official` 111 |
| Fact types | benefit 405, about 303, eligibility 262, apply 184, documents 89, other 133, unset 57 |
| Format | JSON Lines, UTF-8, one row per line |
| Licence | **CC BY-SA 4.0** (see Sources) |

## Fields

| Field | Meaning |
|---|---|
| `id`, `group` | Row id; `group` ties variants of the same fact (used for the grouped split) |
| `scheme_id` | One of the 38 scheme ids (e.g. `pm_kisan`, `pmjay`, `apy`) |
| `lang` | `hi`, `en` or `hinglish` (question and answer always match) |
| `instruction` | The user's question |
| `response` | The answer, ending with the official website |
| `official_portal` | The scheme's official website |
| `fact_source` | Permanent link to the exact source: a Wikipedia revision (`oldid=`) or an official page |
| `fact_quote`, `fact_licence` | Only on the 111 official-page rows: the exact sentence the fact rests on, and the site's stated policy |
| `licence` | Licence note for the row |
| `style`, `fact_type`, `origin` | Question style, fact category, and the pipeline steps the row went through |
| `gate`, `final_v2` | Gate outcomes: `kept`, `repaired` (unsupported sentences removed) or `kept_verified_original` (Adaption's rewrite failed a gate, so the verified answer was kept) |
| `adaption_question` | The question as Adaption rephrased it, where it did (1,178 rows) |
| `split` | `train` or `validation` |

## Sources and licence

* **Wikipedia** (1,252 rows cite an English or Hindi Wikipedia revision): articles on the 38
  schemes, **CC BY-SA 4.0**, confirmed from each wiki's API on 2026-11-28. Contributors: see each
  article's history.
* **Official government pages** (111 rows, 12 schemes' sites, fetched 2026-11-29): one fact per row,
  **restated in our own words, no text copied**, with the exact sentence in `fact_quote` and the page in
  `fact_source`. Most of these sites state no open licence, so keep the `fact_source` link when
  reusing these rows.
* myscheme.gov.in was **not** used (its terms forbid copying).
* The dataset as a whole is **CC BY-SA 4.0** (share-alike). Full list of articles and revisions, and
  why other sources were not used: [`DATA_LICENCE.md`](DATA_LICENCE.md) and
  [README section 2](README.md#2-data-source-and-licence).
* No personal data: rows describe schemes only.

## How it was built and verified

1. **Seed:** 321 one-fact rows written from the Wikipedia articles (AI-assisted); every number is
   checked against the cited revision, or the build fails.
2. **Adaption run 1** rewrote and expanded the seed, and **our gates** produced the 378-row FINAL:
   - a number gate (every number must appear in the sources);
   - a code-based language check;
   - an LLM claim gate (`qwen3.5-397b`, a different model family) that removes unsupported sentences;
   - the official URL on every answer.

   See [README sections 3–5](README.md#3-how-adaption-was-used).
3. **Growth:** colloquial Hindi, Hindi scenario, English and Hinglish question variants plus the
   official-page facts went through the same gates, with leak and near-duplicate filters, leaving one
   answer per question (`data/final_verified.jsonl`). This step is pre-registered in [`METHOD.md`](METHOD.md).
4. **Adaption run C1** (config chosen by a pre-registered pilot rule) adapted the 1,433 rows once more.
   Adaption's own grade went from **C to B (6.0 → 7.0)**. The output went through the gates again, and
   a row whose rewrite failed keeps its verified answer.
5. **Result:** 0% rows with unsupported numbers, 1.1% unsupported sentences (down from 8.8% in the raw
   C1 output), 100% language match, an official URL on every answer, and 0 leaks into the test set.
   See [README section 6c](README.md#6c-final-v2-phase-1b-secondary-comparison-on-test_v2).

## Known limitations

Full list: [README section 8](README.md#8-limitations).

* **Answers can still be wrong.** Used for retrieval on the frozen 60-question test, answers built on
  it still hallucinated in **23.3%** of answers. The number gate checks that a number is present in
  the sources, not that it belongs to the right fact. The claim checker is itself an LLM.
* **Freshness:** Wikipedia can lag scheme changes (amounts, interest rates). Always confirm on the
  official website in each row.
* **Hinglish rows are not Adaption-adapted:** Adaption's model answered every Hinglish question in
  Devanagari, so those 225 rows keep our verified answers.
* **Coverage:** 38 central schemes only; no state schemes; text only. Documents and how-to-apply facts
  are thinner than eligibility and benefits (89 `documents` rows).
* **Small evaluation:** the test set is 60 questions, so only large differences are detectable.
