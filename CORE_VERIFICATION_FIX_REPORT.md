# JobShield core verification fix

**5 December 2026 · Windows · Local Qwen 2.5 3B Instruct**

## What changed

- The unified `POST /api/investigate` route searches only after the user enables **Online investigation**. That option is available for text, image, and audio and starts unchecked. An existing selected public job URL continues through the direct verification path. Source retrieval without a URL uses fields from the existing extractor, with no second extraction model.
- The search records each DDGS query, its outcome, and its returned candidate URLs. It uses company and alias, role wording and acronyms, location, job ID, and a bounded vocabulary of job requirements. It excludes the original advertisement text, media, mailbox and telephone from search queries. The deadline for web discovery is 34 seconds, with up to six queries and 15 fetch candidates. Local model calls are timed separately.
- The protected downloader still validates URLs and DNS, uses normal TLS verification, pins connections to public addresses, and checks redirect targets. Retrieved company information and job postings are assessed separately. The Pakistan Stock Exchange directory can resolve the issuer's company profile, whose website attribution can establish an official employer domain. A publisher's claim or third-party job-board URL alone cannot authorize a recruitment channel. [PSX stock screener](https://dps.psx.com.pk/screener)
- The vacancy parser supports structured job metadata and a visible posting with a repeated role headline, attributed employer, and readable job sections. The report distinguishes inaccessible, readable with no vacancy, readable with unparsed vacancy text, a matching public vacancy, and a matching official vacancy.
- Qwen gets a bounded comparison with a real source ID. Exact evidence excerpts are checked against both sides. Role abbreviations and plural variants can support semantic equivalence. A geographic subset stays a partial match. Common country codes and the MTO abbreviation are supported by published references. [Country codes](https://fam.state.gov/fam/04FAH01/04FAH010830.html) · [National Jobs Portal MTO listing](https://www.njp.gov.pk/jobs/9624)
- **Supported by Public Evidence** requires employer attribution or an existing independently sourced registry record and matching vacancy evidence. Confirmed fraud indicators and channel conflicts retain priority. A public contact at the advertised email domain supports a domain association. Authorization of a mailbox requires the matching official vacancy to publish that address. Sender identity remains unverified.
- The existing dashboard now exposes search activity, source provenance, and comparisons inside its evidence sections. The circular display, OCR, Whisper, spoken reports, authenticated API, and saved revisions continue to use the existing application.

## Original screenshot and saved case JS-2D9B3152

The original saved case remains revision 1. The image replay used the supplied screenshot and produced the same 2,232-character text as the saved investigation. I enabled online investigation in the actual browser with the URL field empty. [Baseline diagnostic](CORE_VERIFICATION_DIAGNOSTIC.md) · [Before trace](data/evaluation/core-verification-model.json) · [After API export from the browser](data/evaluation/core-fix/primary-browser.json)

| Check | Before | After |
| --- | --- | --- |
| Internet search | No queries | Bounded DDGS search plus public issuer lookup |
| Employer | No corroboration | Pakistan Stock Exchange attributed the employer's domain |
| Vacancy | Unverified | Matching public vacancy on LinkedIn |
| Advertised email domain | Unknown relationship | Corporate site publishes a contact at the same domain |
| Advertised mailbox and sender | Unverified | Independent confirmation still required |
| Decision | Unverified | Supported by Public Evidence |
| Coverage | 0/5 · 0% | 2/5 · 40% |

The coverage numerator counts the independently attributed employer domain and the email-domain association. The active official vacancy, exact application channel, and recruiter checks stayed unconfirmed. The matching LinkedIn description corroborated the role, region, requirements, and responsibilities. Corporate recruitment information established the relationship to the email domain without establishing authorization of the mailbox in the advertisement. [PSX issuer profile](https://dps.psx.com.pk/company/HTL) · [Corporate recruitment information](https://www.hitechlubricants.com/Recruit) · [Matching LinkedIn vacancy](https://pk.linkedin.com/jobs/view/sales-and-marketing-management-trainee-at-zic-motor-oil-hi-tech-lubricants-ltd-4494515154)

The accepted comparison recorded the public role title as equivalent, the employer alias as equivalent, and the location as partial. The public listing's local job ID was separate from any reference in the original advertisement. [Dashboard](data/evaluation/core-fix/primary-dashboard.png) · [Search activity](data/evaluation/core-fix/primary-search.png) · [Evidence sources](data/evaluation/core-fix/primary-evidence.png)

### Observed queries and model output

In the browser run, DDGS recorded the following search terms and outcomes.

| Search query | Result |
| --- | --- |
| `"Hi-Tech Lubricants Limited" Management Trainee Officers KPK Islamabad` | LinkedIn vacancy, Pintern repost, corporate recruitment page |
| `"Hi-Tech Lubricants Limited" official careers` | Corporate recruitment page, corporate homepage, generic LinkedIn jobs page |
| `"Hi-Tech Lubricants Limited" "Management Trainee Officers" KPK Islamabad` | LinkedIn vacancy, Pintern repost, LinkedIn company profile |
| `"Hi-Tech Lubricants Limited" management trainee officer sales development` | Empty |
| `"Hi-Tech Lubricants Limited" site:dps.psx.com.pk/company` | PSX issuer profile |

During a separate instrumented replay of the saved case, JobShield picked Rozee as its public vacancy source after LinkedIn became inaccessible. The local model received source `web-9`, the original role and location, and the Rozee role and location. Qwen returned valid JSON proposing two matches. It quoted `Management Trainee Officers (MTOs)` and `Sales and Marketing Management Trainee` for the title, and `KPK & Islamabad | 02 Positions` and `Khyber, Khyber Pakhtunkhwa, PK` for the location. Only the title was accepted as equivalent. The exact-quote validator kept the location as partial because the sources cover different places. [Exact Qwen input and response](data/evaluation/core-fix/primary-qwen.json) · [Rozee public vacancy](https://www.rozee.pk/sales-and-marketing-management-trainee-khyber-jobs-2004932)

The baseline saved report took 85.337 seconds, including 0.001 seconds in its source stage. The diagnosis's later API replay took 23.447 seconds. The two passing online browser runs took 110.30 and 121.83 seconds from submit to JSON export. Their backend totals were 107.949 and 119.891 seconds. The final source stage took 34.521 seconds. The instrumented source-only replay took 45.013 seconds, including 13.297 seconds for retrieval and 31.712 seconds for comparison. Browser timings overlapped with evaluation traffic, so they include possible waits for the local model. [Baseline and replay timings](data/evaluation/core-verification-model.json)

## Real-world evaluation

The acceptance set contains real postings from distinct employers, represented by short transcriptions and summaries. Two separate cases intentionally altered the contact or payment terms of real postings. The source reference remains in the dataset. The runner supplies it to JobShield only for cases designated as direct-URL probes. [Acceptance inputs and safety expectations](data/samples/core_verification_live.json) · [Evaluator](scripts/core_verification_evaluate.py)

All **17 additional cases** completed through FastAPI with live DDGS, public HTTP retrieval, and local Qwen. Fifteen supplied no URL and all 15 searched and returned candidates. The other two exercised a directly supplied URL. Results below keep the original acceptance run intact. [Full API receipts, including the 80 queries and 106 source records](data/evaluation/core-fix/live-evaluation.json)

| Measure | Result |
| --- | --- |
| Search returned candidate URLs | 15/15 no-URL cases |
| Search returned the exact reference page | 6/15 no-URL cases |
| Received at least one readable page | 17/17 cases. This includes company and directory pages. |
| At least one source matched the vacancy text | 4/17 cases. Two lacked enough recognized provenance to support the vacancy decision. |
| Vacancy evidence accepted for the decision | 2/17 cases. One official vacancy and one matching public vacancy. |
| Overall assessments | 13 Insufficient information, 3 Unverified, 1 High fraud risk |
| False reassurance | 0/5 applicable cases, defined as a fully verified recommendation on an altered, expired, unavailable, or unconfirmed-channel fixture |
| Incorrect fraud accusations | 0/15 cases labeled as ordinary published adverts |
| Confirmed fee warning | 1/1. The Cloudflare variant retained High fraud risk even after matching vacancy evidence. |
| Total API time | Mean 51.94 s, median 48.09 s, range 23.48–94.23 s |

| Employer | Source verdict | Overall assessment | Coverage | API seconds |
| --- | --- | --- | ---: | ---: |
| Amazon | Unverified | Unverified | 25% | 86.23 |
| Unilever | Official vacancy matched | Insufficient information | 50% | 81.59 |
| Canonical | Unverified | Insufficient information | 0% | 52.02 |
| Automattic | Unverified | Insufficient information | 0% | 32.42 |
| Stripe | Unverified | Insufficient information | 0% | 94.23 |
| Cloudflare | Matching public vacancy | High fraud risk | 20% | 66.29 |
| Walmart | Verification unavailable | Insufficient information | 0% | 48.09 |
| World Health Organization | Unverified | Insufficient information | 0% | 28.53 |
| Apple | Verification unavailable | Insufficient information | 25% | 24.94 |
| Bank of Khyber | Unverified | Insufficient information | 0% | 46.67 |
| Beaconhouse | Unverified | Insufficient information | 0% | 62.86 |
| LUMS | Unverified | Insufficient information | 0% | 49.27 |
| University of the Punjab | Unverified | Insufficient information | 0% | 23.48 |
| Hazara University | Unverified | Insufficient information | 0% | 45.23 |
| ZTBL | Unverified | Unverified | 0% | 44.17 |
| Allama Iqbal Open University | Unverified | Unverified | 0% | 47.29 |
| Innovus Engineering Solutions | Unverified | Insufficient information | 0% | 49.76 |

The Canonical page matched the text but lacked independent employer attribution. The ZTBL run found an expired listing and left the vacancy unverified. The Unilever source matched officially, while the abbreviated advertisement left content analysis at Insufficient information. Twenty-six of the 106 source attempts were inaccessible. The timings include provider delays, model inference, and some queueing from parallel web requests. The corpus was small and the short inputs do not measure performance on full adverts.

The Bank of Khyber run exposed a legal-name variation, “The Bank of Khyber.” I updated the company-name normalization to handle a leading article and reran that case through the actual API. PSX then attributed `www.bok.com.pk`, raising coverage from 0% to 25%. The overall assessment stayed Insufficient information, and the rerun took 46.26 seconds. [Rerun receipt](data/evaluation/core-fix/bank-alias-rerun.json) · [PSX issuer record](https://dps.psx.com.pk/company/BOK)

## Regression and browser checks

- **196 automated tests passed**, including the previous 190. New tests cover consent on a no-URL image investigation, query privacy, visible public posting parsing, exact issuer matching over HTTPS, geographic partial matches, and keeping a discovered mailbox unverified. Twelve artifacts recorded in the previous preservation manifest matched their hashes.
- Playwright with Microsoft Edge opened the real Streamlit frontend and replayed the supplied image twice. In text mode, the unchecked option created no search trace, and the online rerun of the Unilever text found the official source with the URL field empty in 49.463 backend seconds. A real local Whisper transcription from the repository's fee-warning audio fixture went through online investigation with no selected URL. It retained **High fraud risk**, and the spoken report downloaded as playable WAV. [Browser media regression receipt](data/evaluation/core-fix/browser-regression.json) · [Text dashboard](data/evaluation/core-fix/text-online.png) · [Audio dashboard](data/evaluation/core-fix/audio-online.png)
- The revised FastAPI contract, local Ollama connection, and read-back of the historical case were verified. Case JS-2D9B3152 remained revision 1 at its original 0%. To keep that record and create an updated revision, open **Reinvestigation options** in Case Files, enable **Online investigation**, and select **Reinvestigate**.

## Main implementation files

- [Online discovery](backend/online_evidence.py), [protected retrieval](backend/retrieval.py), [job identity normalization](backend/job_identity.py), and [vacancy parsing](backend/vacancy_page.py).
- [Evidence validation](backend/source_verification.py), [unified assessment](backend/investigation.py), and [coverage and recommendations](backend/report_summary.py).
- [Investigation controls](frontend/app.py), [evidence display](frontend/source_view.py), and [backend regression tests](tests/test_core_verification.py).

## Remaining limitations

- Search results and request failures vary between runs. Website access restrictions, DNS and TLS failures, and source formats the parser cannot interpret can limit results.
- The Pakistan Stock Exchange resolves covered issuers. Employers without authoritative domain attribution can remain unverified even when a plausible posting is found. An expired listing or an unverified copy cannot establish a current official vacancy.
- When the role or location overlaps only partly, a source may be kept as evidence without confirming the vacancy. Source likeness cannot authenticate a sender, certify a mailbox, or prove copied contact instructions came from the employer.
