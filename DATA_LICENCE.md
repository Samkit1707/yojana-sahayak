# Data licence and sources

## Summary

| | |
|---|---|
| **Source** | English Wikipedia and Hindi Wikipedia articles on Indian central government schemes |
| **Licence** | [Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/) |
| **How verified** | Read from each wiki's own API (`meta=siteinfo&siprop=rightsinfo`) on 2026-11-28: both `en.wikipedia.org` and `hi.wikipedia.org` return "Creative Commons Attribution-Share Alike 4.0" |
| **Fetched** | 2026-11-28 with `scripts/fetch_wikipedia.py` (MediaWiki API, plain-text extracts) |
| **Licence of this dataset** | `data/seed.jsonl`, `data/test.jsonl` and every dataset derived from them (including the Adaption-improved dataset) are released under **CC BY-SA 4.0**, as the share-alike term requires |

## Attribution

The instruction/response rows were drafted with AI assistance (Claude Code) under
Samkit Jain's direction, from the text of the Wikipedia articles listed below
(contributors: see each article's history). Every number in every row is checked
automatically against the cited article revision by `scripts/build_seed.py`.
Each row in `data/seed.jsonl` carries `source.url`, a permanent link to the exact
article revision the fact was taken from. Changes made: facts were restated
in short, simple Hindi or English question-and-answer form, one fact per row.

18 rows have `source.type = "official_portal"`. They state only the address of
the scheme's official government website (a plain fact, not copied text).

## Why not other sources

* **data.gov.in (GODL-India):** I searched the catalogue and found beneficiary and
  budget tables, but no dataset describing scheme eligibility, benefits,
  documents or how to apply.
* **myscheme.gov.in and datasets scraped from it** (several on Hugging Face and
  Kaggle carry an Apache-2.0 or similar tag): the myScheme Terms of Use grant
  only a "nonexclusive, nontransferable, revocable, limited license to access
  and use" the site, and add that "to access, monitor, or copy the platform
  pages is prohibited unless expressly authorized by the myScheme in writing"
  ([terms of use](https://www.myscheme.gov.in/terms-of-use), last updated
  18/09/2026, read 2026-11-28). The page mentions no open licence (no GODL,
  no Creative Commons). A tag on a scraped copy does not change the licence of
  the underlying content, so I did not use them.

## Known source problems (found while building)

* Hindi Wikipedia's MUDRA article swaps the Kishore and Tarun loan ranges
  compared with the scheme's own definition. Those two rows were dropped.
* Wikipedia figures can be out of date (for example interest rates and subsidy
  amounts). Dated facts say so in the response ("स्रोत लेख के अनुसार…", "from
  1 January 2024…"). Users are always pointed to the official portal.
* MGNREGA's English article is written in the past tense, so the scheme's
  current status should be checked on the official portal.

## Personal data

None. Rows describe schemes only, with no names of applicants or officials and
no addresses or ID numbers. A check for politicians' names in `seed.jsonl`
returns 0 rows.

## Articles and exact revisions used

| Scheme id | Wiki | Article | Revision | Revision date |
|---|---|---|---|---|
| `pm_kisan` | en | Pradhan Mantri Kisan Samman Nidhi | [1387739855](https://en.wikipedia.org/w/index.php?oldid=1387739855) | 2026-11-25 |
| `pm_kisan` | hi | प्रधानमंत्री किसान सम्मान निधि | [6463930](https://hi.wikipedia.org/w/index.php?oldid=6463930) | 2025-08-10 |
| `pmjay` | en | Ayushman Bharat Yojana | [1387980153](https://en.wikipedia.org/w/index.php?oldid=1387980153) | 2026-11-26 |
| `pmjay` | hi | आयुष्मान भारत योजना | [6612608](https://hi.wikipedia.org/w/index.php?oldid=6612608) | 2026-09-10 |
| `pmay` | en | Pradhan Mantri Awas Yojana | [1382591236](https://en.wikipedia.org/w/index.php?oldid=1382591236) | 2026-10-29 |
| `pmay` | hi | प्रधानमंत्री आवास योजना | [6624809](https://hi.wikipedia.org/w/index.php?oldid=6624809) | 2026-10-04 |
| `ujjwala` | en | Pradhan Mantri Ujjwala Yojana | [1388050146](https://en.wikipedia.org/w/index.php?oldid=1388050146) | 2026-11-26 |
| `ujjwala` | hi | प्रधान मंत्री उज्ज्वला योजना | [6556441](https://hi.wikipedia.org/w/index.php?oldid=6556441) | 2026-05-26 |
| `jan_dhan` | en | Pradhan Mantri Jan Dhan Yojana | [1388050137](https://en.wikipedia.org/w/index.php?oldid=1388050137) | 2026-11-26 |
| `jan_dhan` | hi | प्रधानमंत्री जन धन योजना | [6521888](https://hi.wikipedia.org/w/index.php?oldid=6521888) | 2026-02-16 |
| `mgnrega` | en | Mahatma Gandhi National Rural Employment Guarantee Act, 2005 | [1388027411](https://en.wikipedia.org/w/index.php?oldid=1388027411) | 2026-11-26 |
| `mgnrega` | hi | महात्मा गांधी राष्ट्रीय ग्रामीण रोजगार गारंटी अधिनियम | [6407746](https://hi.wikipedia.org/w/index.php?oldid=6407746) | 2025-04-28 |
| `apy` | en | Atal Pension Yojana | [1387665674](https://en.wikipedia.org/w/index.php?oldid=1387665674) | 2026-11-25 |
| `apy` | hi | अटल पेंशन योजना | [6266317](https://hi.wikipedia.org/w/index.php?oldid=6266317) | 2024-09-26 |
| `pmjjby` | en | Pradhan Mantri Jeevan Jyoti Bima Yojana | [1383386315](https://en.wikipedia.org/w/index.php?oldid=1383386315) | 2026-11-02 |
| `pmjjby` | hi | प्रधानमंत्री जीवन ज्योति बीमा योजना | [6357558](https://hi.wikipedia.org/w/index.php?oldid=6357558) | 2025-02-03 |
| `pmsby` | en | Pradhan Mantri Suraksha Bima Yojana | [1323282106](https://en.wikipedia.org/w/index.php?oldid=1323282106) | 2025-11-20 |
| `pmsby` | hi | प्रधानमंत्री सुरक्षा बीमा योजना | [6327246](https://hi.wikipedia.org/w/index.php?oldid=6327246) | 2024-12-19 |
| `sukanya` | en | Sukanya Samriddhi Account | [1377674057](https://en.wikipedia.org/w/index.php?oldid=1377674057) | 2026-09-30 |
| `sukanya` | hi | सुकन्या समृद्धि | [6653138](https://hi.wikipedia.org/w/index.php?oldid=6653138) | 2026-11-27 |
| `pmfby` | en | Pradhan Mantri Fasal Bima Yojana | [1342955743](https://en.wikipedia.org/w/index.php?oldid=1342955743) | 2026-03-11 |
| `mudra` | en | Micro Units Development and Refinance Agency Bank | [1387447225](https://en.wikipedia.org/w/index.php?oldid=1387447225) | 2026-11-24 |
| `mudra` | hi | मुद्रा बैंक | [6409391](https://hi.wikipedia.org/w/index.php?oldid=6409391) | 2025-05-03 |
| `pmmvy` | en | Pradhan Mantri Matri Vandana Yojana | [1387739884](https://en.wikipedia.org/w/index.php?oldid=1387739884) | 2026-11-25 |
| `pmmvy` | hi | प्रधानमंत्री मातृ वंदना योजना | [6419894](https://hi.wikipedia.org/w/index.php?oldid=6419894) | 2025-05-26 |
| `nfsa` | en | National Food Security Act, 2013 | [1388039297](https://en.wikipedia.org/w/index.php?oldid=1388039297) | 2026-11-26 |
| `nfsa` | hi | राष्‍ट्रीय खाद्य सुरक्षा अधिनियम | [6270966](https://hi.wikipedia.org/w/index.php?oldid=6270966) | 2024-10-02 |
| `pmgkay` | en | Pradhan Mantri Garib Kalyan Anna Yojana | [1388173749](https://en.wikipedia.org/w/index.php?oldid=1388173749) | 2026-11-26 |
| `pmgkay` | hi | प्रधानमंत्री गरीब कल्याण अन्न योजना | [6162032](https://hi.wikipedia.org/w/index.php?oldid=6162032) | 2024-07-15 |
| `svanidhi` | en | Pradhan Mantri SVANidhi Scheme | [1331084882](https://en.wikipedia.org/w/index.php?oldid=1331084882) | 2026-01-04 |
| `svanidhi` | hi | प्रधान मंत्री स्वनिधि योजना | [6414280](https://hi.wikipedia.org/w/index.php?oldid=6414280) | 2025-05-13 |
| `vishwakarma` | en | Pradhan Mantri Vishwakarma Kaushal Samman Yojana | [1388050151](https://en.wikipedia.org/w/index.php?oldid=1388050151) | 2026-11-26 |
| `standup` | en | Stand-Up India | [1388073395](https://en.wikipedia.org/w/index.php?oldid=1388073395) | 2026-11-26 |
| `standup` | hi | स्टैण्ड-अप इंडिया | [6651313](https://hi.wikipedia.org/w/index.php?oldid=6651313) | 2026-11-22 |
| `kcc` | en | Kisan Credit Card | [1341659021](https://en.wikipedia.org/w/index.php?oldid=1341659021) | 2026-03-04 |
| `kcc` | hi | किसान क्रेडिट कार्ड | [6525067](https://hi.wikipedia.org/w/index.php?oldid=6525067) | 2026-02-22 |
| `soil_health` | en | Soil Health Card Scheme | [1388071350](https://en.wikipedia.org/w/index.php?oldid=1388071350) | 2026-11-26 |
| `soil_health` | hi | मृदा स्वास्थ्य कार्ड योजना | [6581721](https://hi.wikipedia.org/w/index.php?oldid=6581721) | 2026-07-11 |
| `bbbp` | en | Beti Bachao Beti Padhao | [1386390939](https://en.wikipedia.org/w/index.php?oldid=1386390939) | 2026-11-18 |
| `bbbp` | hi | बेटी बचाओ बेटी पढ़ाओ योजना | [6255591](https://hi.wikipedia.org/w/index.php?oldid=6255591) | 2024-09-12 |
| `swachh` | en | Swachh Bharat Mission | [1387759759](https://en.wikipedia.org/w/index.php?oldid=1387759759) | 2026-11-25 |
| `swachh` | hi | स्वच्छ भारत अभियान | [6639989](https://hi.wikipedia.org/w/index.php?oldid=6639989) | 2026-11-06 |
| `jal_jeevan` | en | Jal Jeevan Mission | [1388130886](https://en.wikipedia.org/w/index.php?oldid=1388130886) | 2026-11-26 |
| `jal_jeevan` | hi | हर घर जल | [6099786](https://hi.wikipedia.org/w/index.php?oldid=6099786) | 2024-04-09 |
| `saubhagya` | en | Saubhagya scheme | [1388064964](https://en.wikipedia.org/w/index.php?oldid=1388064964) | 2026-11-26 |
| `saubhagya` | hi | सौभाग्य योजना | [6646927](https://hi.wikipedia.org/w/index.php?oldid=6646927) | 2026-11-10 |
| `pmsym` | en | Pradhan Mantri Shram Yogi Mandhan | [1378948805](https://en.wikipedia.org/w/index.php?oldid=1378948805) | 2026-10-07 |
| `nsap` | en | National Social Assistance Scheme | [1388456111](https://en.wikipedia.org/w/index.php?oldid=1388456111) | 2026-11-28 |
| `nsap` | hi | राष्ट्रीय सामाजिक सहायता योजना | [6618409](https://hi.wikipedia.org/w/index.php?oldid=6618409) | 2026-09-24 |
| `nrlm` | en | National Rural Livelihood Mission | [1290334322](https://en.wikipedia.org/w/index.php?oldid=1290334322) | 2025-05-14 |
| `ddugky` | en | Deen Dayal Upadhyaya Grameen Kaushalya Yojana | [1282097770](https://en.wikipedia.org/w/index.php?oldid=1282097770) | 2025-03-24 |
| `ddugky` | hi | दीन दयाल उपाध्याय ग्रामीण कौशल्य योजना | [6492816](https://hi.wikipedia.org/w/index.php?oldid=6492816) | 2025-10-31 |
| `pmkvy` | en | Pradhan Mantri Kaushal Vikas Yojana | [1379912978](https://en.wikipedia.org/w/index.php?oldid=1379912978) | 2026-10-12 |
| `pmkvy` | hi | प्रधानमंत्री कौशल विकास योजना | [6618729](https://hi.wikipedia.org/w/index.php?oldid=6618729) | 2026-09-24 |
| `onorc` | en | Ration card (India) | [1388171717](https://en.wikipedia.org/w/index.php?oldid=1388171717) | 2026-11-26 |
| `onorc` | hi | राशन कार्ड (भारत) | [6645002](https://hi.wikipedia.org/w/index.php?oldid=6645002) | 2026-11-09 |
| `surya_ghar` | en | Pradhan Mantri Surya Ghar Muft Bijli Yojana | [1375371754](https://en.wikipedia.org/w/index.php?oldid=1375371754) | 2026-09-17 |
| `pm_poshan` | en | Midday Meal Scheme | [1387723077](https://en.wikipedia.org/w/index.php?oldid=1387723077) | 2026-11-25 |
| `pm_poshan` | hi | मध्याह्न भोजन योजना | [6548946](https://hi.wikipedia.org/w/index.php?oldid=6548946) | 2026-05-06 |
| `icds` | en | Integrated Child Development Services | [1387695850](https://en.wikipedia.org/w/index.php?oldid=1387695850) | 2026-11-25 |
| `icds` | hi | समन्वित बाल विकास योजना | [6245431](https://hi.wikipedia.org/w/index.php?oldid=6245431) | 2024-08-29 |
| `indradhanush` | en | Mission Indradhanush | [1368708294](https://en.wikipedia.org/w/index.php?oldid=1368708294) | 2026-08-10 |
| `indradhanush` | hi | मिशन इंद्रधनुष अभियान | [5380949](https://hi.wikipedia.org/w/index.php?oldid=5380949) | 2021-11-18 |
| `pmgsy` | en | Pradhan Mantri Gram Sadak Yojana | [1323346690](https://en.wikipedia.org/w/index.php?oldid=1323346690) | 2025-11-21 |
| `pmgsy` | hi | प्रधानमन्त्री ग्राम सड़क योजना | [6252326](https://hi.wikipedia.org/w/index.php?oldid=6252326) | 2024-09-08 |
| `nps` | en | National Pension System | [1385566797](https://en.wikipedia.org/w/index.php?oldid=1385566797) | 2026-11-13 |
| `nps` | hi | राष्ट्रीय पेंशन प्रणाली | [5900796](https://hi.wikipedia.org/w/index.php?oldid=5900796) | 2023-07-06 |
| `ab_hwc` | en | Ayushman Bharat Digital Mission | [1385778129](https://en.wikipedia.org/w/index.php?oldid=1385778129) | 2026-11-15 |
| `pm_internship` | en | Prime Minister Internship Scheme | [1370895177](https://en.wikipedia.org/w/index.php?oldid=1370895177) | 2026-08-23 |

## Official government pages (facts only, added 2026-11-29)

Wikipedia rarely lists the documents needed or the steps to apply, so official pages
were added as a **fact source** (owner decision, 2026-11-29). Procedure: `METHOD.md`, P1-6.

* **No text is copied.** Each row restates one fact in simple words. Each row keeps the exact
  sentence it rests on (`fact_quote`), the page address (`fact_source`), the fetch date and
  the site's stated policy (`fact_licence`). Facts as such are not protected by copyright. Most
  of these sites state no open licence, and some say content "may not be reproduced"
  without permission (e.g. PMJDY, PM Vishwakarma). We reproduce no content, only short
  restated facts with attribution. Anyone reusing the dataset should keep the `fact_source` link.
* A row is kept only if its quote occurs on the page and every number in the answer occurs
  in the quote (checked in code), and if a claim checker finds the answer supported by the quote.
* **myscheme.gov.in was not used.** Its Terms of Use forbid copying platform pages (quoted below).
* robots.txt was obeyed, with at most 8 pages per site at 1 request per second. Sites that did not
  answer or served only a script-rendered page were skipped, as listed below.

| Scheme | Official site | Result | Fact rows (en + hi) |
|---|---|---|---|
| `pm_kisan` | https://pmkisan.gov.in | 1 pages read | 6 |
| `pmjay` | https://pmjay.gov.in | skipped: portal did not answer or is disallowed | 0 |
| `pmay` | https://pmayg.nic.in | skipped: portal did not answer or is disallowed | 0 |
| `ujjwala` | https://pmuy.gov.in | 4 pages read | 14 |
| `jan_dhan` | https://pmjdy.gov.in | 3 pages read | 16 |
| `mgnrega` | https://nrega.nic.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `apy` | https://npscra.nsdl.co.in/scheme-details.php | skipped: portal did not answer or is disallowed | 0 |
| `pmjjby` | https://jansuraksha.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `pmsby` | https://jansuraksha.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `sukanya` | https://www.indiapost.gov.in | 8 pages read | 0 |
| `pmfby` | https://pmfby.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `mudra` | https://www.mudra.org.in | 6 pages read | 20 |
| `pmmvy` | https://pmmvy.wcd.gov.in | 3 pages read | 0 |
| `nfsa` | https://nfsa.gov.in | 2 pages read | 4 |
| `pmgkay` | https://dfpd.gov.in | 1 pages read | 0 |
| `svanidhi` | https://pmsvanidhi.mohua.gov.in | 6 pages read | 6 |
| `vishwakarma` | https://pmvishwakarma.gov.in | 5 pages read | 24 |
| `standup` | https://www.standupmitra.in | 5 pages read | 16 |
| `kcc` | https://www.myscheme.gov.in/schemes/kcc | skipped: myScheme Terms of Use forbid copying platform pages | 0 |
| `soil_health` | https://soilhealth.dac.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `bbbp` | https://wcd.gov.in | 8 pages read | 0 |
| `swachh` | https://swachhbharatmission.ddws.gov.in | 4 pages read | 2 |
| `jal_jeevan` | https://jaljeevanmission.gov.in | 3 pages read | 2 |
| `saubhagya` | https://powermin.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `pmsym` | https://maandhan.in | 3 pages read | 4 |
| `nsap` | https://nsap.nic.in | skipped: portal did not answer or is disallowed | 0 |
| `nrlm` | https://aajeevika.gov.in | skipped: portal did not answer or is disallowed | 0 |
| `ddugky` | https://ddugky.gov.in | skipped: portal did not answer or is disallowed | 0 |
| `pmkvy` | https://www.pmkvyofficial.org | skipped: portal did not answer or is disallowed | 0 |
| `onorc` | https://nfsa.gov.in | 2 pages read | 0 |
| `surya_ghar` | https://pmsuryaghar.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `pm_poshan` | https://pmposhan.education.gov.in | 1 pages read | 2 |
| `icds` | https://wcd.gov.in | 8 pages read | 0 |
| `indradhanush` | https://nhm.gov.in | 4 pages read | 0 |
| `pmgsy` | https://pmgsy.nic.in | skipped: portal did not answer or is disallowed | 0 |
| `nps` | https://www.npscra.nsdl.co.in | skipped: portal did not answer or is disallowed | 0 |
| `pm_internship` | https://pminternship.mca.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |
| `ab_hwc` | https://abdm.gov.in | skipped: only a script-rendered shell or near-empty pages | 0 |

Total: 116 rows (58 facts) from 12 schemes, fetched 2026-11-29.

## Every answer ends with the official URL

In `data/final_verified.jsonl` (and FINAL v2), every answer ends with the scheme's
**official website** (`स्रोत:` / `Source:`). Where the fact came from is kept separately in
`fact_source`: the exact Wikipedia revision, or the official page.

## Licence of the published datasets

Rows whose wording derives from Wikipedia text make the dataset an adaptation of
CC BY-SA 4.0 material, so **the whole dataset (`data/final_verified.jsonl`, `data/final_v2.jsonl`,
the seed and the test sets) is released under CC BY-SA 4.0**:
* **Attribution:** "Yojana Sahayak dataset by Samkit Jain, built from Wikipedia articles
  (CC BY-SA 4.0; revisions listed above) and facts from official Government of India
  scheme websites (linked per row)". Keep each row's `fact_source` link.
* **Share-alike:** adaptations must be shared under CC BY-SA 4.0 or a compatible licence.
* Indicate if changes were made.
