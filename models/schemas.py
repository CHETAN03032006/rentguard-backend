"""
Pydantic models for API request/response validation
"""
from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime
from enum import Enum
import uuid
from datetime import datetime
from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    RENTAL_AGREEMENT = "rental_agreement"
    PG_AGREEMENT = "pg_agreement"
    LEAVE_LICENSE = "leave_license"
    OTHER = "other"


class Language(str, Enum):
    ENGLISH = "en"
    HINDI = "hi"
    MARATHI = "mr"
    KANNADA = "kn"
    TELUGU = "te"
    TAMIL = "ta"
    GUJARATI = "gu"
    BENGALI = "bn"
    AUTO_DETECT = "auto"


class RiskLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class RedFlagCategory(str, Enum):
    SECURITY_DEPOSIT = "security_deposit"
    LOCK_IN_PERIOD = "lock_in_period"
    RENT_ESCALATION = "rent_escalation"
    NOTICE_PERIOD = "notice_period"
    LANDLORD_ACCESS = "landlord_access"
    MAINTENANCE = "maintenance"
    EVICTION = "eviction"
    HIDDEN_CHARGES = "hidden_charges"
    MISSING_CLAUSE = "missing_clause"
    UNFAIR_TERMS = "unfair_terms"
    OTHER = "other"


class ExportFormat(str, Enum):
    PDF = "pdf"
    JSON = "json"
    DOCX = "docx"


class ExplainLevel(str, Enum):
    STANDARD = "standard"
    BEGINNER = "beginner"
    DETAILED = "detailed"


# ============ Request Models ============

class DocumentUploadRequest(BaseModel):
    document_type: DocumentType = DocumentType.RENTAL_AGREEMENT
    language: Language = Language.AUTO_DETECT
    location: Optional[str] = None  # City/State for benchmarks
    enable_pii_redaction: bool = True
    enable_translation: bool = True


class AnalysisRequest(BaseModel):
    document_id: str
    compare_with_baseline: bool = False
    explain_level: ExplainLevel = ExplainLevel.STANDARD
    include_negotiation: bool = True
    include_missing_clauses: bool = True
    include_benchmarks: bool = True
    include_legal_compliance: bool = True


class ComparisonRequest(BaseModel):
    document_a_id: str
    document_b_id: str
    comparison_type: Literal["side_by_side", "diff", "summary"] = "side_by_side"


class NegotiationRequest(BaseModel):
    document_id: str
    red_flag_ids: Optional[List[str]] = None
    tone: Literal["professional", "friendly", "firm"] = "professional"
    language: Language = Language.ENGLISH


class ExportRequest(BaseModel):
    document_id: str
    format: ExportFormat = ExportFormat.PDF
    include_analysis: bool = True
    include_original_text: bool = False
    include_redacted_text: bool = False
    language: Language = Language.ENGLISH


class BenchmarkQueryRequest(BaseModel):
    state: str
    city: Optional[str] = None
    property_type: Literal["1BHK", "2BHK", "3BHK", "PG", "COMMERCIAL"] = "1BHK"
    furnishing: Literal["furnished", "semi_furnished", "unfurnished"] = "unfurnished"


# ============ Response Models ============

class UploadResponse(BaseModel):
    document_id: str
    status: str
    message: str
    presigned_url: Optional[str] = None
    detected_language: Optional[str] = None
    page_count: Optional[int] = None


class DocumentInfo(BaseModel):
    document_id: str
    filename: str
    document_type: DocumentType
    language: str
    page_count: int
    file_size: int
    upload_time: datetime
    status: str
    location: Optional[str] = None


class PIIEntity(BaseModel):
    entity_type: str
    text: str
    confidence: float
    begin_offset: int
    end_offset: int


class PIIRedactionResult(BaseModel):
    original_text: str
    redacted_text: str
    entities_found: List[PIIEntity]
    entity_count: int


class ClauseHighlight(BaseModel):
    clause_id: str
    clause_type: str
    category: RedFlagCategory
    original_text: str
    translated_text: Optional[str] = None
    risk_level: RiskLevel
    risk_score: int  # 0-100 for this clause
    explanation: str
    beginner_explanation: Optional[str] = None
    suggestion: str
    legal_reference: Optional[str] = None
    law_section: Optional[str] = None
    page_number: Optional[int] = None
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    confidence: float


class RedFlag(BaseModel):
    flag_id: str
    category: RedFlagCategory
    severity: RiskLevel
    title: str
    original_text: str
    explanation: str
    beginner_explanation: Optional[str] = None
    suggestion: str
    counter_clause: Optional[str] = None
    legal_reference: Optional[str] = None
    law_section: Optional[str] = None
    mitigation_required: bool = True
    confidence: float
    page_number: Optional[int] = None


class MissingClause(BaseModel):
    clause_name: str
    description: str
    importance: RiskLevel
    suggested_text: str
    legal_reference: Optional[str] = None
    law_section: Optional[str] = None


class BenchmarkComparison(BaseModel):
    state: str
    city: Optional[str] = None
    property_type: str
    user_rent: Optional[float] = None
    user_deposit_months: Optional[int] = None
    benchmark_avg_rent: float
    benchmark_max_deposit_months: int
    benchmark_notice_period_days: int
    rent_difference_percent: Optional[float] = None
    deposit_compliant: bool
    issues: List[str]
    recommendation: str


class LegalCompliance(BaseModel):
    state: str
    applicable_acts: List[str]
    compliance_checks: Dict[str, bool]
    violations: List[Dict[str, Any]]
    references: List[str]


class NegotiationSuggestion(BaseModel):
    flag_id: str
    category: RedFlagCategory
    original_clause: str
    suggested_message: str
    counter_clause_text: str
    reasoning: str
    tone: str


class ComparisonResult(BaseModel):
    document_a_id: str
    document_b_id: str
    document_a_filename: str
    document_b_filename: str
    risk_score_a: int
    risk_score_b: int
    better_document: str
    differences: List[Dict[str, Any]]
    side_by_side: List[Dict[str, Any]]
    recommendation: str


class RiskScore(BaseModel):
    score: int = Field(ge=0, le=100)
    level: RiskLevel
    explanation: str
    breakdown: Dict[str, int]


class AnalysisResult(BaseModel):
    document_id: str
    document_filename: str
    analysis_id: str
    risk_score: RiskScore
    red_flags: List[RedFlag]
    clause_highlights: List[ClauseHighlight]
    missing_clauses: List[MissingClause]
    benchmark_comparison: Optional[BenchmarkComparison] = None
    legal_compliance: Optional[LegalCompliance] = None
    negotiation_suggestions: List[NegotiationSuggestion] = []
    pii_redaction: Optional[PIIRedactionResult] = None
    processing_time_ms: int
    created_at: datetime = Field(default_factory=datetime.utcnow)
    status: str = "completed"


class ExportResponse(BaseModel):
    export_id: str
    download_url: str
    format: ExportFormat
    filename: str
    expires_at: datetime
    file_size: Optional[int] = None


class HealthCheck(BaseModel):
    status: str
    version: str
    services: Dict[str, str]
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ============ Database Models ============

class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    document_type: DocumentType
    original_s3_key: str
    extracted_text: str
    redacted_text: Optional[str] = None
    translated_text: Optional[str] = None
    language: str
    page_count: int
    file_size: int
    location: Optional[str] = None
    upload_time: datetime
    status: str
    pii_entities: List[Dict[str, Any]] = []


class AnalysisRecord(BaseModel):
    analysis_id: str
    document_id: str
    risk_score: int
    risk_level: str
    red_flags: List[Dict[str, Any]]
    clause_highlights: List[Dict[str, Any]]
    missing_clauses: List[Dict[str, Any]]
    benchmark_comparison: Optional[Dict[str, Any]] = None
    legal_compliance: Optional[Dict[str, Any]] = None
    negotiation_suggestions: List[Dict[str, Any]] = []
    explain_level: str
    processing_time_ms: int
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None