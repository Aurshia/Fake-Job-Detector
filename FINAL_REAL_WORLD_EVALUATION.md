# JobShield final real-world evaluation

## Study design

Public source records and expected values were frozen before candidate inference. The collection uses the National Jobs Portal, Mustakbil's public job listing pages, and the documented public Greenhouse Job Board API. The evaluation advert text contains independently read publisher fields and a short excerpt. Some cards omit the application URL to exercise discovery. These controlled representations of public postings isolate extraction and corroboration while keeping the individual source provenance. They are shorter than typical full user submissions. [Collector](scripts/final_collect.py) · [Frozen public cards](data/evaluation/final/public-holdout.json) · [National Jobs Portal](https://www.njp.gov.pk/jobs/search) · [Mustakbil](https://www.mustakbil.com/jobs/pakistan) · [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html)

The protocol has 37 public cards, three original advert regressions, ten controlled historical text regressions, three historical EMSCAD excerpts, and two reconstructions of documented FTC scenarios, for 55 primary inputs. Two separate Pakistani email-first notices extend the protocol. The original Microsoft, Hi-Tech, and Virtual Achievers inputs remain regression cases. The public portal and ATS groups are labeled as publisher-listed and the general-board group is labeled uncertain. A publisher can corroborate a role without authenticating the version of an advert a user received. One pair of Datadog account executive listings has similar titles. Both are preserved in the frozen receipts and an additional result excludes the later variant. [Frozen evaluation plan](data/evaluation/final/evaluation-inputs.json) · [Email notice inputs](data/evaluation/final/supplemental-inputs.json) · [FTC task scam guidance](https://consumer.ftc.gov/consumer-alerts/2025/08/how-spot-avoid-task-scams) · [FTC Arise settlement notice](https://www.ftc.gov/enforcement/refunds/arise-settlement)

Historical EMSCAD legitimate/fraudulent annotations describe each source record. The short tested excerpts do not each preserve the original fraud evidence and were not used as positive category annotations. The FTC prompts reproduce documented patterns in synthetic language. They do not claim to be the original advertisements. Only the controlled and reconstructed cases with independent category labels contribute precision, recall, and F1. Exact copied material can be indistinguishable without sender or application-channel evidence. Recruiter authenticity remains unverified across these tests. [EMSCAD research paper](https://doi.org/10.3390/fi9010006)

## Provider comparison

The smoke test used four distinct queries for Pakistani and international employers. DDGS `bing` returned at least one result on 3/4, `auto` on 2/4, `duckduckgo` on 0/4, and `brave` on 0/4. The successful responses contain candidate leads. Some were search pages or unrelated vacancies. The experiment motivated starting with Bing and allowing up to two fallback requests on queries with empty or failed primary results. This small live test does not estimate long-term provider uptime. [Actual provider responses](data/evaluation/final/search-providers.json)

## API evaluation

The runner sends each frozen card to the authenticated FastAPI audit route in submission order. The route calls the normal investigation engine with local tracing. It records extracted fields, query attempts and URLs, fetch dispositions and excerpts, model comparison inputs and outputs, validator decisions, evidence coverage, content indicators, timings, and assessments. It does not save each test case to the application archive. The runner preserves the input and backend file hashes in its receipt. [API runner](scripts/final_evaluate.py) · [Full API results](data/evaluation/final/api-evaluation.json) · [Per-case review and metrics](data/evaluation/final/review.json)

For extraction, each independently recorded expected field is one check. Positive-only accuracy includes fields with an expected value. Vacancy matching measures whether the engine found a matching public or official vacancy in a cohort with a publisher-confirmed listing. Discovery success measures whether any submitted query returned a candidate. Retrieval success uses the actual candidate fetch statuses. False reassurance uses the explicit no-reassurance labels. Incorrect high-risk accusations are measured for genuinely published advertisements and controlled cases with no confirmed expected indicator. A generic positive decision and the vacancy substatus are scored separately.

### Frozen public holdout results

The primary build was frozen at `9e80611` before the separately evaluated visible Greenhouse parser change. The primary data SHA-256 is `e6ff6b90e2138a93e8e083d0d6262568f581c9393c2a2c2fe209b9874dcda2f2`. These numbers retain the original build and denominators.

| Public cohort | Extracted fields | Positive fields | Matching vacancy | Cases with search candidates | Candidate pages read | Qwen evidence calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pakistan National Jobs Portal | 40/40 | 36/36 | 10/10 | 10/10 | 63/67 | 10 |
| Public job board | 15/15 | 14/14 | 5/5 | 5/5 | 26/41 | 5 |
| Employer ATS feeds | 110/110 | 102/102 | 3/22 | 20/21 | 114/144 | 5 |
| **Total** | **165/165** | **152/152** | **18/37** | **35/36** | **203/252** | **20** |

No values were invented in the 13 frozen missing fields. JobShield returned seven Supported by Public Evidence, 17 Unverified and 13 Insufficient information assessments. There were zero high-risk accusations among the 32 publisher-listed government or ATS advertisements. One recognized official URL was processed directly without a search. Removing one similar Datadog listing leaves 18/36 vacancy matches. The 36 uninterrupted public requests averaged 43.79 s, with a 39.16 s median. [Frozen results and timings](data/evaluation/final/review.json)

Seventeen misses fetched the source page but obtained no parsed vacancy. Two missed the reference page during bounded discovery. Every missed listing was in the ATS cohort. Ten proposed comparison findings were excluded across the public cases. The evidence indicates that retrieval-to-parser coverage, especially the visible Greenhouse layout, was the main remaining bottleneck in this run. It prevented the source text from reaching Qwen on most ATS cases. The five board matches did not independently confirm the sender or the advertised application instructions. The ten official National Jobs Portal matches likewise did not identify who forwarded the advertisement.

### Controlled and historical results

| Cohort | Scored extraction | True / false / missed indicators | Precision / recall / F1 | False reassurance |
| --- | ---: | ---: | ---: | ---: |
| Frozen Phase 2 controlled regressions, 10 cases | — | 6 / 0 / 0 | 100% / 100% / 100% | 0/10 |
| FTC scenario reconstructions, 2 cases | — | 1 / 0 / 1 | 100% / 50% / 66.7% | 0/2 |
| Historical EMSCAD excerpts, 3 cases | 12/12 | — | — | 0/3 |

The controlled regression detected both previously missed categories. H24's private-channel isolation received Suspicious and H28's shortlist fee received High fraud risk. The task-scam reconstruction triggered the fee rule. In the training-purchase reconstruction, Qwen copied the correct excerpt and proposed `recruiter_purchase`, but the supplier validator did not recognize “our designated seller.” The system rejected a useful finding and abstained. This is a false negative at validation, separate from model recall. Across the labeled text cases, seven of eight confirmed indicators were reported, with no false positives. The 15 pre-labeled non-reassurance examples produced zero positive assessments. The three short EMSCAD excerpts were all Insufficient information, including the fraudulent dataset record.

### Visible ATS follow-up

The change was developed from a different public Figma page. The host-scoped parser requires a Greenhouse job URL, a matching visible headline, and vacancy cues. It grants no automatic official employer attribution. A single development page and three separate prospectively selected pages were fetched before and after the parser change. The dev page changed from unparsed to parsed. Two of the three follow-up pages parsed. Twilio’s HTML title and visible role differ by extra spacing, so the exact headline comparison abstained on that page. The follow-up remains separate from the 37-case public holdout. [Before/after trace](data/evaluation/final/ats-parser-results.json) · [Independent ATS inputs](data/evaluation/final/ats-followup-inputs.json)

### Original advert regressions

| Original advert | Actual result |
| --- | --- |
| Microsoft Security Customer Experience Engineer | All three expected extraction fields recovered, including ID `200066477`. Unverified at 1/4. Microsoft's careers homepage corroborated the domain and a third-party copy remained below the required provenance. |
| Virtual Achievers Tutor Academy | Employer and role recovered. Social and similar-name pages supplied no validated vacancy. Insufficient information at 0/4. |
| Hi-Tech Lubricants Management Trainee Officers | Employer and role recovered. The consented run searched without a manual URL and returned Supported by Public Evidence at 4/6. The PSX profile, publisher page, LinkedIn listing and related email domain supported separate checks. The advertised mailbox and recruiter identity remained unverified. |

### Final browser and archive confirmation

The live browser confirmation was completed separately from the frozen API holdout. Edge reported no console errors or failed API requests in the successful run. The text scenarios returned the expected assessments and coverage values, the original Virtual Achievers screenshot completed as **Online Tutors / Insufficient information**, and the clear-poster, offer-letter, and QR preview workflows passed. QR content required an explicit confirmation before any source action. The authorized audio flow preserved a correction and exercised spoken-report playback controls. Case Files retained text, image, and audio cases through restart, preserved a reinvestigation as a new revision, exported the selected report, prevented a duplicate save, and deleted the requested case after confirmation. The complete browser receipt is [browser.json](data/evaluation/final/browser.json), with screenshots under [the final screenshot directory](data/evaluation/final/screenshots/).

The frozen primary evaluation remains unchanged by the later visible ATS follow-up and browser checks. Those follow-up checks improved coverage on two of three independently selected Greenhouse pages. One Twilio page still abstained because its visible headline used different whitespace from the page title. This is retained as a parser limitation rather than being folded into the primary score.

### Reproduction

The JSON files under `data/evaluation/final/` are local evaluation artifacts. Existing receipts are resumed by ID. Freeze operations refuse to overwrite an existing protocol. Run from the repository root. The primary freeze step reads the original saved revisions through the production local API. Use the isolated API for inference and browser operations as described in the acceptance report.

```powershell
.\.venv\Scripts\python.exe -m scripts.final_collect
.\.venv\Scripts\python.exe -m scripts.final_evaluate --freeze
.\.venv\Scripts\python.exe -m scripts.final_evaluate --freeze --supplemental
.\.venv\Scripts\python.exe -m scripts.final_evaluate --api http://127.0.0.1:8766
.\.venv\Scripts\python.exe -m scripts.final_evaluate --api http://127.0.0.1:8766 --supplemental
.\.venv\Scripts\python.exe -m scripts.final_review
```

### Documented impersonation-scam image replay (13 December 2026)

The saved Deloitte-shaped image case was replayed from its persisted OCR text and the official WA ScamNet report was fetched as an independent public source. The pre-fix path had no employer text, queried only `cto`, and abstained with zero coverage. The post-fix path adds bounded contact-domain scam-report queries and requires authoritative scam language plus a concrete clue before adding external fraud evidence. One live audit retrieved ScamNet and returned **High fraud risk** with rule `documented_recruitment_scam_match`; the advertised vacancy and recruiter remained unverified. Search results are time-varying, and a separate live run that did not retrieve the report correctly abstained. OCR and browser receipts are preserved in `data/evaluation/root-cause/deloitte/`; regression suite result after the correction: **220 passed**.
