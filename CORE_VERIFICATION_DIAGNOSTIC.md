# JobShield core verification diagnostic

**5 December 2026 · Case JS-2D9B3152, revision 1 · Hi-Tech Lubricants Limited, Management Trainee Officers (MTOs)**

The original investigation never searched the web and never fetched a page. The unified investigation requires a selected, confirmed URL before it retrieves a source for an image. This advertisement supplied an email address and no application URL. The separate employer lookup can find and fetch company pages, but its results never enter the unified source check, Qwen comparison, or coverage calculation. This is the primary cause of the result. I reproduced **Unverified, 0 of 5 checks confirmed** through the actual FastAPI endpoint and through a replay with the actual Ollama requests and responses recorded.

The public evidence is stronger than the saved report indicates. Pakistan Stock Exchange identifies the employer's domain. A LinkedIn posting and a Rozee listing corroborate the role, region and requirements. The public listings and company pages leave the exact advertised mailbox and the sender's identity unverified. [PSX company profile](https://dps.psx.com.pk/company/HTL) · [LinkedIn posting](https://pk.linkedin.com/jobs/view/sales-and-marketing-management-trainee-at-zic-motor-oil-hi-tech-lubricants-ltd-4494515154) · [Company recruitment page](https://www.hitechlubricants.com/Recruit)

## Investigation from input to assessment

| Step | Observed result |
| --- | --- |
| Original input | Read the user's saved image case by its local API ID. The reviewed text was identical to the 2,232-character OCR text. The user made no text edits and the report had no confirmed source URL or saved discovery result. |
| Fresh image replay | Submitted the original 738 × 1,600 image to `POST /api/media/image`. It returned the same 2,232 characters, quality `readable`, 85.6 mean word confidence, one OCR attempt, and no QR URL. |
| Request fields | `job_url=null`, `retrieve_public_source=true`, `input_review.source_confirmed=false`, and `explain_with_ai=false`. The media-specific gate made the effective retrieval flag false. Also, the unified verifier has no search fallback when it is called with no eligible URL. |
| Structured extraction | Qwen found the employer and role. The accepted extraction had location `KPK & Islamabad | 02 Positions`, zero application URLs, no claimed employer domain, no job ID, and a contact at `masgroup.org`. The location retained the OCR line's position count. Two model fields failed extraction grounding or context checks. |
| Content analysis | Qwen returned `{"indicators":[]}`. The resulting content assessment was **Low observed risk**, with analysis complete. |
| Registry and source stage | No match in the 16-employer registry. `selected_url=null`, `page=null`, `comparisons=[]`, `model_status=not_needed`. The original report records retrieval and comparison at 0.000 s and the full source stage at 0.001 s. Its limitation says “Public source retrieval was skipped. A source can be checked after confirmation.” The stage still displays as complete because the function returned a result. |
| Decision and replay | `Unverified`, rule `insufficient_corroboration_for_verification`. The archived report, instrumented local replay, and live streamed `POST /api/investigate` replay all show one extraction and one content call, with zero source and explanation calls. Both replays produced 0/5 coverage. |

The model trace captured the outgoing `/api/chat` JSON and the incoming Ollama JSON by forwarding the actual requests. The two unified calls sent the entire reviewed advertisement, including its line breaks, to local `qwen2.5:3b-instruct`. The user message in both calls was `{"advertisement": "<original OCR text>"}`. The schema names were `SemanticFields` and `ModelAssessment`. Both returned HTTP 200, `done_reason=stop`, and valid JSON. The extraction response included the following values. The full output includes the model's responsibility and qualification text.

```json
{
  "company_name": "Hi-Tech Lubricants Limited",
  "job_title": "Management Trainee Officers (MTOs)",
  "location": "KPK & Islamabad"
}
```

The raw location proposal and final displayed location differ because the extraction layer prefers a labeled location line when one is available. The model output contains neither a source URL nor a claim that it inspected public websites. [Saved report, OCR, stage events, exact Ollama request and response payloads, API replay](data/evaluation/core-verification-model.json)

## Search behavior and real responses

The bundled Python provider is **DDGS 9.16.1**, called as `DDGS(timeout=4).text(query, max_results=3, backend="auto")`. The app delegates engine selection to DDGS. The captured responses do not establish a single fixed upstream engine for these calls. Before contacting any website, the running API rejected an unconfirmed employer lookup with “Confirm online employer discovery first.”

- **Unified image investigation with no URL** made **zero queries**. The same unified route can fetch a selected page after confirmation. It has no general vacancy search. For text input, a single extracted application URL can be selected automatically, but no-URL text input also has no search fallback.
- **Confirmed employer lookup** is a separate action on a new report for an employer outside the registry. The only query was `"Hi-Tech Lubricants Limited" official website careers company`. The instrumented execution of the real discovery handler recorded DDGS `No results found.` and returned `unavailable`, with an empty source list. A confirmed request to the running API returned two retrieved sources on a separate run. It returned the official homepage and the general `/Recruit` page, both labeled **Organization lead**. The variability is observable. The API's positive result contains fetched excerpts, while raw DDGS records were captured in the separate instrumented run.
- The frontend attaches the discovery result to `report["discovery"]` for display. It never reruns source comparison or recomputes the report. That lookup made zero Ollama calls. Search can therefore succeed and the original 0% can remain unchanged.

To check whether the installed provider could discover the vacancy, I ran the existing general query builder with the extracted fields and then tried bounded variations derived from the same role and location. These were diagnostic queries, separate from the unified image request.

| Actual DDGS query | Observed results |
| --- | --- |
| `"Hi-Tech Lubricants Limited" "Management Trainee Officers MTOs" careers` | No results. |
| `"Hi-Tech Lubricants Limited" official careers` | Corporate Recruit page, corporate homepage, and a generic LinkedIn jobs search. |
| `"Hi-Tech Lubricants Limited" recruitment scam warning` | No results. |
| `"Hi-Tech Lubricants Limited" site:njp.gov.pk OR site:fpsc.gov.pk` | Three generic FPSC URLs, with no match for this private-sector role. |
| `"masgroup.org" recruitment employer` | A LinkedIn profile, a ZoomInfo profile, and an email-format directory. These results did not establish the employer or recruiter relationship. |
| `"Hi-Tech Lubricants Limited" "Management Trainee Officers"` | No results. |
| `"Hi-Tech Lubricants Limited" "Management Trainee Officers" KPK   Islamabad` | The specific LinkedIn vacancy, Pintern's matching advert, and the employer's LinkedIn company page. |
| `"Hi-Tech Lubricants Limited" "Management Trainee Officers" "Sales Development"` | No results. |

The exact strings, ranked URLs, search snippets and DDGS errors are preserved in the receipt. An independent search also located the employer's PSX profile and corroborating results, so the vacancy lead was discoverable even though several queries returned nothing. [DDGS and confirmed API responses](data/evaluation/core-verification-discover.json) · [PSX profile](https://dps.psx.com.pk/company/HTL)

### The older online pipeline is still present

`POST /api/verify/text`, `/api/verify/image`, and the other legacy routes are wired to a different pipeline. In online mode it can generate queries without an application URL and send selected excerpts to the local explanation model. I ran that same pipeline with `mode=online`, diagnostics enabled, and saving disabled. The real `SemanticJob` response omitted both employer and role on this input, even though the unified extractor found them. The fallback query was `"sales" vacancy`. DDGS returned a Wikipedia result titled **Sedesvacancy**, and the downloader got HTTP 403. The explanation request had `"retrieved_sources": {}`, and the run returned **UNVERIFIED**. The older path therefore has both a search and a model evidence interface, but this run produced no usable evidence and the current frontend investigation never called it. [Legacy query, fetch result, and actual Qwen payloads](data/evaluation/core-verification-legacy.json)

## Retrieval and evidence validation

I passed search-discovered public URLs to JobShield's existing downloader and used its normal source verifier with the real saved extraction. The source checks below used live responses. No URLs or employer-specific logic were added to the application.

| Source | Actual JobShield result |
| --- | --- |
| Corporate homepage and Recruit page | Both fetched and readable. The general Recruit page published a careers address on the company domain and a corporate contact address at `masgroup.org`. It contained no matched MTO listing. The vacancy parser returned `no_listing` for both pages. [Company homepage](https://www.hitechlubricants.com/) · [Recruit page](https://www.hitechlubricants.com/Recruit) |
| Pakistan Stock Exchange profile | Fetched and readable. The exchange's profile links to the corporate hostname. The unified verifier processes this URL only as a potential vacancy page, returned `no_listing`, and did not credit the employer-domain check. [PSX profile](https://dps.psx.com.pk/company/HTL) |
| LinkedIn job | JobShield downloaded 7,834 characters of text. They included the MTO role, North Region, two positions across KPK and Islamabad, and mandatory Pashto. The parser found no supported `JobPosting` metadata or suitable labeled-field structure, returned `no_listing`, and skipped the comparison call. The generic limitation suggests JavaScript or removal, even though the vacancy text was present in the downloaded response. [LinkedIn job](https://pk.linkedin.com/jobs/view/sales-and-marketing-management-trainee-at-zic-motor-oil-hi-tech-lubricants-ltd-4494515154) |
| Pintern repost | Fetched and parsed as `job_posting`. The parsed headline was `Sales & Marketing MTO`, the organization used the ZIC/Hi-Tech alias, and the metadata listed `Khyber, PK`. The source reached Qwen only during this manual URL probe. The source still lacked approved employer provenance and stayed **Unverified**. [Pintern repost](https://pintern.net/job/sales-marketing-mto-at-hi-tech-lubricants-2026/) |
| Rozee | The generic search page timed out from the laptop. The exact listing linked by Pintern returned 9,959 characters and `JobPosting` metadata with ID `2004932`. Its role description included the North Region and mandatory Pashto. The parser marked it `expired=false`. Qwen's title match was accepted. The location match was rejected and the source stayed **Unverified** because the board URL lacks established employer provenance in the registry. [Rozee listing](https://www.rozee.pk/sales-and-marketing-management-trainee-khyber-jobs-2004932) |
| Careers hosts | The recruitment subdomain linked by the company returned a TLS trust error on this laptop. The Trakstar candidate returned DNS error 11002 locally. An independent view of the Trakstar site showed a Sales Executive opening. It did not establish the MTO vacancy or prove the site is linked from the company. [Company page pointing to the recruitment subdomain](https://www.hitechlubricants.com/Recruit) · [Trakstar candidate](https://hitech.hire.trakstar.com/) |

The Pintern comparison sent Qwen two field pairs. The complete user payload is below. It contains parsed field values rather than the full posting because that is how the current source comparison works.

```json
{
  "pairs": {
    "job_title": {"ad": "Management Trainee Officers (MTOs)", "source": "Sales & Marketing MTO"},
    "location": {"ad": "KPK & Islamabad | 02 Positions", "source": "Khyber, PK"}
  }
}
```

Qwen proposed `match` for both pairs. The title proposal quoted both sides correctly, but the exact-token intersection was empty, including `mtos` versus `mto`, so the validator rejected it. The location proposal quoted the source as `Khyber, PK | 02 Positions`. The source supplied only `Khyber, PK`, so the validator correctly rejected that invented suffix. The source score remained `model_status=complete` with two rejected findings. This exposes both a restrictive title comparison and an actual model grounding error once evidence is supplied. Neither caused the original no-URL outcome. [Manual retrieval, parsed records, comparisons, exact Ollama requests and outputs](data/evaluation/core-verification-pages.json) · [Exact Rozee listing and corporate careers subdomain probes](data/evaluation/core-verification-pages-extra.json)

For Rozee, Qwen compared the same advert against `Sales and Marketing Management Trainee` and `Khyber, Khyber Pakhtunkhwa, PK`. It proposed two exact-quote matches. The title passed because the two inputs share `management` and `trainee`. The location excerpts shared no validator tokens, so that finding was rejected. Even with the accepted title, the board's provenance gate kept the vacancy unverified. [Rozee comparison request, response, and accepted findings](data/evaluation/core-verification-pages-extra.json)

## Why coverage stayed at 0%

| Applicable check | Saved result |
| --- | --- |
| Employer domain | Unconfirmed. The advertisement had no explicit website and the employer had no registry record. The company evidence discovered separately cannot feed this check. |
| Active vacancy | Unconfirmed. The request selected no URL, no page was fetched, and the vacancy was never compared. |
| Application channel | Missing. The current decision function considers advertised application URLs. The advertisement's email is handled in a separate check. |
| Advertised email domain | `unknown_relationship` for `masgroup.org`. The current matcher needs a registry domain or registered partner. The company's published corporate contact supports a domain association but does not prove that this mailbox is authorized to take these applications. |
| Recruiter identity | Unconfirmed. The system cannot authenticate the sender from any of the public pages. |

The dashboard calculated the backend tally correctly. Qwen received enough input to extract this job. A variable provider response, DNS/TLS failures, and the strict vacancy parser and validators affected later probes. The immediate failure was the absent connection between search and the active investigation route. The remaining lack of recognized application provenance is a legitimate constraint on a positive application recommendation.

## Proposed targeted solution

1. Wire the existing search and retrieval into the unified **confirmed online** flow. When no URL is supplied, generate bounded queries from the extracted employer, role, and normalized location, with conservative term variations and traceable provider outcomes. Keep only public job fields in search queries. Preserve offline operation and explicit consent.
2. Treat employer identity evidence and vacancy evidence separately at validation time. Accept a corporate domain only after independent attribution such as a listing by the relevant public exchange. A homepage or corporate contact can support employer or domain verification while its vacancy check remains unresolved. A board's matching listing is corroboration unless the employer's official recruitment relationship is independently established.
3. Support readable public job views with explicit role context in addition to structured metadata. Keep exact-quote checks. Normalize acronyms, plural variants, and a location line's position count before comparing. Test the same real advertisement against the matched role, a similar but different role, an inaccessible source, and a copied listing. Keep uncertainty when sources cannot be authenticated.
4. Pass grounded candidate excerpts into the existing local comparison, with source identifiers, and preserve the validation result. Report the distinction among no search, empty provider results, fetch errors, a retrieved page with no parsed vacancy, and a match with unresolved application provenance. Keep the content-risk and recruiter checks independent.

Acceptance for this case should require that the employer evidence and the matching public listing are surfaced with their provenance, that the claimed mailbox remains subject to independent confirmation, and that a missing listing alone never raises fraud risk. Changing the model or weakening the assessment rules would leave the first failure in place.

Application code, model files, settings, and saved case contents were left unchanged. The receipts redact the original named mailbox and omit the local API key and narration token. They are live observations from this date rather than fixed expected results for later searches.

The relevant code is in [image submission](frontend/app.py#L198), [unified orchestration](backend/investigation.py#L309), [source selection and comparison](backend/source_verification.py#L224), [employer discovery](backend/employer_discovery.py#L51), [discovery display](frontend/investigation_view.py#L147), [DDGS provider](backend/retrieval.py#L189), and [coverage calculation](backend/report_summary.py#L12).
