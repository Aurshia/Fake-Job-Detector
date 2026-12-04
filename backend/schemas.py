from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Job(BaseModel):
    company: str | None = None
    title: str | None = None
    description: str | None = None
    employment_type: str | None = None
    location: str | None = None
    work_arrangement: str | None = None
    salary: str | None = None
    currency: str | None = None
    experience: str | None = None
    education: str | None = None
    skills: list[str] = Field(default_factory=list)
    recruiter_name: str | None = None
    recruiter_email: str | None = None
    phone: str | None = None
    website: str | None = None
    application_url: str | None = None
    reference: str | None = None
    posting_date: str | None = None
    deadline: str | None = None
    registration_fee: str | None = None
    training_fee: str | None = None
    other_payment: str | None = None
    sensitive_data_request: str | None = None
    communication_platform: str | None = None
    urls: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    payment_requirements: list[str] = Field(default_factory=list)
    responsibilities: str | None = None
    qualifications: str | None = None
    recruitment_claims: list[str] = Field(default_factory=list)
    suspicious_language: list[str] = Field(default_factory=list)


class Options(BaseModel):
    mode: Literal["online", "offline"] = "offline"
    language: Literal["en", "ur"] = "en"
    save: bool = False
    diagnostics: bool = False
    source_urls: list[str] = Field(default_factory=list, max_length=5)


class TextRequest(Options):
    text: str = Field(min_length=1, max_length=24000)
    extracted_text: str | None = Field(default=None, max_length=24000)
    documents: list[str] = Field(default_factory=list, max_length=5)


class URLRequest(Options):
    url: str = Field(min_length=1, max_length=2048)
    documents: list[str] = Field(default_factory=list, max_length=5)


class Evidence(BaseModel):
    id: str
    title: str = ""
    url: str
    final_url: str | None = None
    domain: str = ""
    category: str = "public webpage"
    retrieved_at: str
    publication_date: str | None = None
    excerpt: str = ""
    success: bool = False
    relevance: float | None = None
    title_similarity: float | None = None
    trust: Literal["low", "medium", "high"] = "low"
    direction: Literal["supports", "contradicts", "inconclusive"] = "inconclusive"
    provenance: Literal["search", "submitted URL", "advertisement URL", "configured source", "official link"] = "search"
    linked_from: str | None = None
    redirects: list[str] = Field(default_factory=list)
    retrieval_status: str | None = None
    reasoning_relevance: float | None = None


class EmployerCandidate(BaseModel):
    name: str
    source_id: str
    basis: str
    claimed_domain: str | None = None
    title: str | None = None
    reference: str | None = None
    location: str | None = None


class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(max_length=1600)
    evidence_ids: list[str] = Field(max_length=12)


class Indicator(BaseModel):
    id: str
    name: str
    description: str
    severity: str
    weight: int
    evidence: str
    explanation: str


class Report(BaseModel):
    id: str
    created_at: str
    mode: Literal["online", "offline"]
    online_completed: bool
    language: Literal["en", "ur"]
    detected_language: str
    original_text: str
    analyzed_text: str
    job: Job
    classification: str
    company_legitimacy: str
    vacancy_authenticity: str
    recruiter_authenticity: str
    fraud_risk_score: int
    evidence_quality: Literal["low", "medium", "high"]
    missing_evidence: list[str]
    manual_steps: list[str]
    evidence: list[Evidence]
    indicators: list[Indicator]
    ai_explanation: Explanation | None = None
    warnings: list[str]
    models: dict[str, str]
    supporting_documents: int = 0
    employer_existence: str = "UNVERIFIED"
    employer_identity: str = "UNVERIFIED"
    website_authenticity: str = "UNVERIFIED"
    employer_candidates: list[EmployerCandidate] = Field(default_factory=list)
    decision_reasons: list[str] = Field(default_factory=list)
    diagnostics: dict | None = None

