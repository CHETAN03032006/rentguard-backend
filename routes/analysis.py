"""
Document analysis routes
"""
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Optional, List, Dict, Any
import time
import logging

from services.clause_service import clause_service
from services.legal_rag_service import legal_rag_service
from services.benchmark_service import benchmark_service
from services.negotiation_service import negotiation_service
from models.database import db_manager
from models.schemas import (
    AnalysisRequest, AnalysisResult, RiskScore, RiskLevel,
    RedFlag, ClauseHighlight, MissingClause, ExplainLevel,
    NegotiationSuggestion, RedFlagCategory, AnalysisRecord
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analysis", tags=["Analysis"])


@router.post("/analyze", response_model=AnalysisResult)
async def analyze_document(request: AnalysisRequest):
    """Analyze uploaded document for red flags and risks"""

    start_time = time.time()

    # Get document
    document = await db_manager.get_document(request.document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Use translated text if available, otherwise redacted, otherwise original
    text = document.translated_text or document.redacted_text or document.extracted_text

    if not text or len(text.strip()) < 50:
        raise HTTPException(status_code=400, detail="Document text too short for analysis")

    try:
        # 1. Analyze clauses using Bedrock
        clause_results = await clause_service.analyze_clauses(
            text=text,
            location=document.location or "india",
            document_type=document.document_type.value,
            explain_level=request.explain_level.value
        )

        # 2. Check legal compliance
        legal_compliance = None
        if request.include_legal_compliance:
            legal_compliance = await legal_rag_service.check_compliance(
                text=text,
                location=document.location or "india"
            )

        # 3. Benchmark comparison
        benchmark_comparison = None
        if request.include_benchmarks and document.location:
            rent = None
            deposit = None
            benchmark_comparison = await benchmark_service.compare_with_benchmark(
                text=text,
                location=document.location,
                rent_amount=rent,
                deposit_months=deposit
            )

        # 4. Check missing clauses
        missing_clauses = []
        if request.include_missing_clauses:
            missing_clauses = await _check_missing_clauses(text, document.location or "india")

        # 5. Build red flags
        red_flags = _build_red_flags(clause_results)

        # 6. Build clause highlights
        clause_highlights = _build_clause_highlights(clause_results)

        # 7. Calculate risk score
        risk_score = _calculate_risk_score(clause_results)

        # 8. Generate negotiation suggestions
        negotiation_suggestions = []
        if request.include_negotiation and red_flags:
            negotiation_suggestions = await negotiation_service.generate_negotiation_suggestions(
                red_flags=[f.model_dump() for f in red_flags]
            )

        processing_time = int((time.time() - start_time) * 1000)

        # Build result
        result = AnalysisResult(
            document_id=request.document_id,
            document_filename=document.filename,
            analysis_id=f"analysis_{request.document_id[:8]}",
            risk_score=risk_score,
            red_flags=red_flags,
            clause_highlights=clause_highlights,
            missing_clauses=missing_clauses,
            benchmark_comparison=benchmark_comparison,
            legal_compliance=legal_compliance,
            negotiation_suggestions=negotiation_suggestions,
            processing_time_ms=processing_time
        )

        # Store analysis
        analysis_record = AnalysisRecord(
            analysis_id=result.analysis_id,
            document_id=request.document_id,
            risk_score=risk_score.score,
            risk_level=risk_score.level.value,
            red_flags=[f.model_dump() for f in red_flags],
            clause_highlights=[c.model_dump() for c in clause_highlights],
            missing_clauses=[c.model_dump() for c in missing_clauses],
            benchmark_comparison=benchmark_comparison.model_dump() if benchmark_comparison else None,
            legal_compliance=legal_compliance.model_dump() if legal_compliance else None,
            negotiation_suggestions=[n.model_dump() for n in negotiation_suggestions],
            explain_level=request.explain_level.value,
            processing_time_ms=processing_time
        )

        await db_manager.create_analysis(analysis_record)

        return result

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.get("/{document_id}", response_model=AnalysisResult)
async def get_analysis(document_id: str):
    """Get analysis results for a document"""
    analysis = await db_manager.get_analysis(document_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    return AnalysisResult(
        document_id=analysis.document_id,
        document_filename="",
        analysis_id=analysis.analysis_id,
        risk_score=RiskScore(
            score=analysis.risk_score,
            level=RiskLevel(analysis.risk_level),
            explanation="",
            breakdown={}
        ),
        red_flags=[RedFlag(**f) for f in analysis.red_flags],
        clause_highlights=[ClauseHighlight(**c) for c in analysis.clause_highlights],
        missing_clauses=[MissingClause(**c) for c in analysis.missing_clauses],
        benchmark_comparison=analysis.benchmark_comparison,
        legal_compliance=analysis.legal_compliance,
        negotiation_suggestions=[NegotiationSuggestion(**n) for n in analysis.negotiation_suggestions],
        processing_time_ms=analysis.processing_time_ms
    )


@router.post("/{document_id}/negotiate", response_model=List[NegotiationSuggestion])
async def generate_negotiation(
    document_id: str,
    tone: str = "professional",
    language: str = "en",
    flag_ids: Optional[List[str]] = None
):
    """Generate negotiation messages for red flags"""
    analysis = await db_manager.get_analysis(document_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    red_flags = analysis.red_flags
    if flag_ids:
        red_flags = [f for f in red_flags if f.get('flag_id') in flag_ids]

    suggestions = await negotiation_service.generate_negotiation_suggestions(
        red_flags=red_flags,
        tone=tone,
        language=language
    )

    return suggestions


# ============ Helper Functions ============

async def _check_missing_clauses(text: str, location: str) -> List[MissingClause]:
    """Check for missing important clauses"""
    required = [
        ("deposit_refund_timeline", "Security deposit refund timeline",
         "Model Tenancy Act Section 12"),
        ("maintenance_responsibility", "Maintenance and repair responsibilities",
         "Model Tenancy Act Section 15"),
        ("repair_procedure", "Procedure for repairs and deductions",
         "Model Tenancy Act Section 15"),
        ("subletting_policy", "Subletting and assignment policy",
         "Model Tenancy Act Section 17"),
        ("termination_conditions", "Valid grounds for termination",
         "Model Tenancy Act Section 16"),
        ("notice_period", "Notice period for termination",
         "Model Tenancy Act Section 11"),
        ("dispute_resolution", "Dispute resolution mechanism",
         "Model Tenancy Act Section 21"),
        ("governing_law", "Governing law and jurisdiction",
         "Model Tenancy Act Section 1"),
        ("rent_receipt", "Rent receipt issuance", "State Rent Control Acts"),
        ("entry_notice", "Landlord entry notice requirement",
         "Model Tenancy Act Section 14"),
    ]

    text_lower = text.lower()
    missing = []

    for clause_id, name, legal_ref in required:
        keywords = clause_id.replace('_', ' ').split()
        found = any(kw in text_lower for kw in keywords)

        if not found:
            missing.append(MissingClause(
                clause_name=name,
                description=f"The agreement does not specify {name.lower()}. "
                           f"This creates ambiguity and potential disputes.",
                importance=RiskLevel.HIGH,
                suggested_text=_get_suggested_clause_text(clause_id),
                legal_reference=legal_ref
            ))

    return missing


def _get_suggested_clause_text(clause_id: str) -> str:
    """Get suggested clause text for missing clauses"""
    suggestions = {
        "deposit_refund_timeline": "The security deposit shall be refunded to the Tenant "
            "within 15 days of vacation of the premises.",
        "maintenance_responsibility": "Structural repairs and major maintenance shall be "
            "the Landlord's responsibility.",
        "repair_procedure": "Tenant shall notify Landlord of required repairs in writing.",
        "subletting_policy": "Tenant shall not sublet without Landlord's prior written consent.",
        "termination_conditions": "Either party may terminate by giving 30 days written notice.",
        "notice_period": "Notice period for termination shall be 30 days for both parties.",
        "dispute_resolution": "Disputes shall be resolved through mediation first.",
        "governing_law": "This agreement shall be governed by the laws of India.",
        "rent_receipt": "Landlord shall issue rent receipt for every payment.",
        "entry_notice": "Landlord shall provide at least 24 hours written notice before entry.",
    }
    return suggestions.get(clause_id, "Add appropriate clause as per applicable law.")


def _build_red_flags(clause_results: List) -> List[RedFlag]:
    """Build RedFlag objects from clause analysis"""
    red_flags = []

    for i, clause in enumerate(clause_results):
        flag = RedFlag(
            flag_id=f"flag_{clause.category.value}_{i}",
            category=clause.category,
            severity=clause.risk_level,
            title=clause.category.value.replace('_', ' ').title(),
            original_text=clause.original_text,
            explanation=clause.explanation,
            beginner_explanation=clause.beginner_explanation,
            suggestion=clause.suggestion,
            counter_clause=clause.counter_clause,
            legal_reference=clause.legal_reference,
            law_section=clause.law_section,
            mitigation_required=clause.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL],
            confidence=clause.confidence,
            page_number=clause.page_number
        )
        red_flags.append(flag)

    return red_flags


def _build_clause_highlights(clause_results: List) -> List[ClauseHighlight]:
    """Build ClauseHighlight objects from clause analysis"""
    highlights = []

    for i, clause in enumerate(clause_results):
        highlight = ClauseHighlight(
            clause_id=f"clause_{clause.category.value}_{i}",
            clause_type=clause.category.value,
            category=clause.category,
            original_text=clause.original_text,
            risk_level=clause.risk_level,
            risk_score=clause.risk_score,
            explanation=clause.explanation,
            beginner_explanation=clause.beginner_explanation,
            suggestion=clause.suggestion,
            legal_reference=clause.legal_reference,
            law_section=clause.law_section,
            page_number=clause.page_number,
            char_start=clause.char_start,
            char_end=clause.char_end,
            confidence=clause.confidence
        )
        highlights.append(highlight)

    return highlights


def _calculate_risk_score(clause_results: List) -> RiskScore:
    """Calculate overall risk score from clause analysis results"""
    if not clause_results:
        return RiskScore(
            score=0,
            level=RiskLevel.LOW,
            explanation="No risky clauses detected",
            breakdown={}
        )

    weights = {
        "security_deposit": 15,
        "lock_in_period": 12,
        "rent_escalation": 10,
        "notice_period": 10,
        "landlord_access": 8,
        "maintenance": 8,
        "eviction": 15,
        "hidden_charges": 12,
        "missing_clause": 10,
        "unfair_terms": 10,
        "other": 5
    }

    risk_values = {"low": 1, "moderate": 2, "high": 3, "critical": 4}

    total_score = 0
    breakdown = {}

    for clause in clause_results:
        weight = weights.get(clause.category.value, 5)
        risk_val = risk_values.get(clause.risk_level.value, 1)
        category_score = weight * risk_val
        total_score += category_score
        breakdown[clause.category.value] = category_score

    max_possible = sum(weights.values()) * 4
    score = min(100, int((total_score / max_possible) * 100))

    if score >= 80:
        level = RiskLevel.CRITICAL
    elif score >= 60:
        level = RiskLevel.HIGH
    elif score >= 30:
        level = RiskLevel.MODERATE
    else:
        level = RiskLevel.LOW

    major_concerns = [
        c.category.value.replace('_', ' ')
        for c in clause_results
        if c.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]
    ]

    return RiskScore(
        score=score,
        level=level,
        explanation=f"Overall risk is {level.value} with score {score}/100. "
                   f"Major concerns: {', '.join(major_concerns) if major_concerns else 'None'}",
        breakdown=breakdown
    )