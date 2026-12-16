# SpaceX ATS verification repair report

Date: 2026-12-16  
Input: `Aerodynamics Engineer (Starship)`  
Supplied URL: <https://job-boards.greenhouse.io/spacex/jobs/8945991002>

## Scope

This was a targeted repair of the online evidence path. No model, OCR, speech,
frontend design, recruiter-identity rule, or copied-advertisement safeguard was
removed. The test used the public Greenhouse listing and the running local
FastAPI/Streamlit application; no mocked search or vacancy response was used in
the live trace.

## Root causes confirmed

1. `application_channel()` only inspected extracted advertisement URLs and
   email addresses. A URL entered in the separate URL field was stored as
   `source.selected_url`, but was treated as if it were an advertised link.
   Therefore the previous result was `missing` even though the supplied URL was
   checked.
2. SpaceX was not in `config/company_registry.json`. The Greenhouse tenant
   slug (`spacex`) was correctly not trusted by itself, but the old path stopped
   after structured ATS retrieval and never searched for an independently
   authenticated corporate careers page. `_ats_provenance()` consequently
   returned `unconfirmed_recruitment_board`.
3. Structured retrieval returned early. This made a valid Greenhouse vacancy
   available for field comparison but prevented employer-to-ATS provenance
   discovery.
4. The old path spent time on broad, mailbox-derived warning-index retrieval
   even when a structured ATS vacancy already supplied the authoritative seed.
   The new path uses two bounded corporate-careers queries for that case. It
   does not claim that a shorter time is guaranteed on every network run.

## Implemented correction

- A supplied URL with no advertised application URL is now represented as
  `user_supplied_verification_url`. It produces an explicit finding that the
  URL was checked but no application link was extracted. It remains an
  unconfirmed application channel; it is not counted as recruiter
  authentication.
- After successful Greenhouse/Lever/Ashby structured retrieval, the pipeline
  continues with bounded queries of the form `"<claimed employer>" official
  careers` and `"<claimed employer>" corporate careers`.
- A corporate provenance candidate must be HTTPS, non-ATS/non-job-board, have a
  careers/navigation context, and independently name the claimed employer. A
  tenant name alone cannot confirm provenance. Direct corporate links to the
  ATS are preferred; dynamic corporate pages can still establish provenance
  when their employer identity matches the structured posting.
- The structured ATS seed and corporate page are retained together, and the
  independently registered corporate domain is propagated to the verification
  summary. Recruiter identity and mailbox authenticity remain separate checks.
- The dashboard/report label for the new channel is explicit and amber.

## Actual evidence trace

The live structured retrieval returned Greenhouse board `spacex`, vacancy
`8945991002`, title `Aerodynamics Engineer (Starship)`, employer `SpaceX`, and
location `Starbase, TX` from the Greenhouse public endpoint. The bounded Bing
search returned:

- `"SpaceX" official careers` -> `https://www.spacex.com/careers`,
  `https://www.spacex.com/careers/jobs?programs=Corporate`, and a LinkedIn jobs
  page.
- `"SpaceX" corporate careers` -> empty on one attempt and a later deadline
  timeout; this did not invalidate the first authoritative result.

The retrieved `https://www.spacex.com/careers` page was not a vacancy listing,
but its page title/metadata named SpaceX and its careers path established
independent corporate provenance. The final source trace contains:

- `web-1`: Greenhouse structured vacancy, `provenance:
  confirmed_employer_associated`, `status: matching_official_vacancy`.
- `web-2`: SpaceX corporate careers page, findings `Corporate careers
  provenance` and `Employer existence evidence`.

The structured posting had no extracted `application_urls`; the full replay
text did contain the official EEO accommodation mailbox
`EEOCompliance@spacex.com`. Consequently the full replay's channel was
`email_domain_associated`, with the mailbox still unverified. A separate
regression test with the same supplied-URL condition and no email returns
`user_supplied_verification_url`, proving that the supplied URL is no longer
silently reported as a missing input or as an advertised application link.

## Before and after

The earlier manual result (provided with the issue) was: matching public
vacancy, employer identity unverified, application channel missing, 40%
evidence verification, low observed risk, and 233.4 seconds. No stage trace was
available for that historical run, so its stage times are not reconstructed.

The corrected authenticated `/api/investigate` trace is saved at
`data/evaluation/space-x/spacex-api-trace.json` and measured:

| Result | Before | Corrected live replay |
|---|---:|---:|
| Overall assessment | generic/unverified result | `Supported by Public Evidence` |
| Vacancy status | matching public vacancy | `Official vacancy matched` |
| Employer provenance | unverified | `Known official domain` (`spacex.com`) |
| Evidence summary | 40% | 67% (4/6 checks; channel and recruiter remain unconfirmed) |
| Content risk | Low observed risk | Low observed risk |
| Recruiter identity | unverified | unverified |
| Total API time | 233.4 s | 182.855 s |

The corrected trace's measured stages were extraction **63.323 s**, content
**73.547 s**, source retrieval/comparison **45.979 s**, decision **0.001 s**,
and explanation **0.001 s**. The main bottlenecks are the two sequential local
LLM calls (extraction and content analysis), not the provenance decision.

## Browser validation

The actual Edge/Streamlit workflow submitted the Greenhouse listing through the
running frontend with Online investigation enabled. The dashboard rendered the
title, SpaceX, Official vacancy matched, employer identity, Save Case and
Listen to Report controls. Browser receipt and screenshot:

- `data/evaluation/space-x/spacex-browser.json`
- `data/evaluation/space-x/spacex-browser.png`

The recorded browser run had no console errors and no failed network requests.
The latest browser replay took 230.517 seconds end to end (browser overhead is included;
the authenticated API trace is the comparable backend timing). Because the
replayed full public description includes `EEOCompliance@spacex.com`, its
visible channel row is the email-domain-associated, mailbox-unverified state;
the no-email supplied-URL state is covered by the backend regression test and
is intentionally not upgraded to a confirmed channel.

## Regression coverage

Added tests cover:

- supplied URL versus advertised application link;
- unknown employers on Greenhouse, Lever, and Ashby with named corporate
  careers provenance;
- tenant-name-only ATS pages remaining unconfirmed;
- structured ATS retrieval continuing into bounded provenance discovery.

Commands and actual results:

```text
PYTHONPATH=. .venv\\Scripts\\pytest.exe tests/test_final_acceptance.py tests/test_core_verification.py tests/test_phase4_investigation.py -q
50 passed in 41.96s

PYTHONPATH=. .venv\\Scripts\\pytest.exe -q
264 passed in 92.30s
```

## Remaining limitations

- Public corporate pages are sometimes dynamic or temporarily unreachable;
  provenance remains unverified when the independent identity evidence cannot
  be retrieved.
- A genuine vacancy and a genuine employer domain cannot establish who sent a
  copied advertisement. Recruiter identity remains unverified by design.
- A supplied verification URL is evidence to inspect, not permission to call it
  the advertisement's application channel.
- The local Qwen calls dominate runtime on this laptop. The repair removes
  avoidable structured-path searching but does not trade away evidence checks or
  model accuracy for an artificial latency target.
