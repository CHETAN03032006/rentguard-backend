"""
Negotiation assistant routes
"""
from fastapi import APIRouter, HTTPException
from typing import List, Optional,Dict , Any

from services.negotiation_service import negotiation_service
from models.database import db_manager
from models.schemas import (
    NegotiationSuggestion, Language, RiskLevel
)

router = APIRouter(prefix="/negotiation", tags=["Negotiation"])


@router.post("/{document_id}", response_model=List[NegotiationSuggestion])
async def generate_negotiation_messages(
    document_id: str,
    tone: str = "professional",
    language: Language = Language.ENGLISH,
    flag_ids: Optional[List[str]] = None,
    tenant_name: str = "[Your Name]",
    landlord_name: str = "[Landlord Name]"
):
    """Generate ready-to-send negotiation messages for red flags"""
    analysis = await db_manager.get_analysis(document_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    red_flags = analysis.red_flags
    if flag_ids:
        red_flags = [f for f in red_flags if f.get('flag_id') in flag_ids]

    suggestions = await negotiation_service.generate_negotiation_suggestions(
        red_flags=red_flags,
        tone=tone,
        language=language,
        tenant_name=tenant_name,
        landlord_name=landlord_name
    )

    return suggestions


@router.post("/{document_id}/summary", response_model=Dict[str, str])
async def generate_summary_message(
    document_id: str,
    tone: str = "professional",
    tenant_name: str = "[Your Name]",
    landlord_name: str = "[Landlord Name]"
):
    """Generate a single summary negotiation message"""
    analysis = await db_manager.get_analysis(document_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")

    message = await negotiation_service.generate_summary_message(
        red_flags=analysis.red_flags,
        risk_score=analysis.risk_score,
        tone=tone
    )

    return {"message": message}


@router.get("/templates", response_model=Dict[str, Any])
async def get_negotiation_templates():
    """Get available negotiation templates"""
    return {
        "tones": ["professional", "friendly", "firm"],
        "languages": ["en", "hi", "mr", "kn", "te", "ta"],
        "template_structure": {
            "opening": "Greeting and context",
            "issues": "List of concerns",
            "proposals": "Specific counter-clauses",
            "closing": "Call to action and sign-off"
        }
    }