# Architecture

Streamlit exchanges JSON and multipart uploads with the localhost FastAPI API. Uvicorn and Streamlit bind to loopback. OCR and PDF rendering operate on bounded input in memory or use library-managed temporary files. SQLite stores serialized reports with parameterized queries only after opt-in. Ollama gets structured data and selected excerpts through its loopback chat endpoint.

Online retrieval performs public DNS resolution, validates all returned addresses, pins requests to a vetted address, preserves TLS hostname checks and validates redirects. It records actual fetches, including failed fetch attempts. Cached webpage retrieval uses short time buckets. Explicitly supplied URLs retain their provenance. Offline mode skips public retrieval and DNS checks. There are no cloud model endpoints.

The default official-source registry covers Pakistani government sources. For an international or Pakistani private employer, independently establish its official domain and add a record to a local copy of `config/official_sources.json`. Use `category: "company website"`, an exact employer `name`, a `domain`, and an optional public HTTPS starting `url`. Set `JOBSHIELD_OFFICIAL_SOURCES` to that file. Search results from unknown domains remain low-trust public evidence. Government portals and configured company pages qualify for stronger verification when they publish a comparable structured JobPosting. The engine can follow exact vacancy links from a configured employer into an ATS. Links that redirect and pages without structured vacancy records remain available for manual review.

The final score comes from transparent configurable weights in `config/fraud_rules.json`. Missing sources, absence of MX and untrusted supporting documents add no risk by themselves. Qualification of registry records depends on accessible structured legal identifiers. Human review is necessary for restricted registry systems and scanned or otherwise unstructured online notices.

