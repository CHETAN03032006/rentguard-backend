"""
Export and report generation routes
"""
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Optional, Dict, Any, List

from services.export_service import export_service
from services.translation_service import translation_service
from models.database import db_manager
from models.schemas import (
    ExportRequest, ExportResponse, ExportFormat, Language, AnalysisResult
)

router = APIRouter(prefix="/export", tags=["Export"])


@router.post("/", response_model=ExportResponse)
async def export_report(request: ExportRequest, background_tasks: BackgroundTasks):
    """Export analysis report as PDF, DOCX, or JSON"""
    
    analysis = await db_manager.get_analysis(request.document_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    
    document = await db_manager.get_document(request.document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Reconstruct AnalysisResult object
    result = _reconstruct_analysis(analysis, document)
    
    # Translate if needed
    if request.language != Language.ENGLISH:
        result = await translation_service.translate_analysis(
            result.model_dump(), request.language.value
        )
        # Convert back to AnalysisResult
        result = AnalysisResult(**result)
    
    # Generate export
    export_data = await export_service.generate_export(
        analysis=result,
        document=document.model_dump(),
        format=request.format,
        include_analysis=request.include_analysis,
        include_original=request.include_original_text,
        language=request.language.value
    )
    
    # Schedule cleanup
    background_tasks.add_task(
        export_service.cleanup_old_exports,
        max_age_days=7
    )
    
    return ExportResponse(
        export_id=export_data['export_id'],
        download_url=export_data['download_url'],
        format=export_data['format'],
        filename=export_data['filename'],
        expires_at=export_data['expires_at'],
        file_size=export_data['file_size']
    )


@router.get("/{export_id}/download")
async def download_export(export_id: str):
    """Direct download endpoint for exports"""
    # In production, this would stream from S3
    # For now, redirect to presigned URL
    raise HTTPException(status_code=501, detail="Use download_url from export response")


@router.get("/formats", response_model=Dict[str, Any])
async def get_export_formats():
    """Get available export formats and options"""
    return {
        "formats": [
            {"value": "pdf", "label": "PDF Report", "description": "Professional formatted report"},
            {"value": "docx", "label": "Word Document", "description": "Editable Word document"},
            {"value": "json", "label": "JSON Data", "description": "Raw analysis data for developers"}
        ],
        "options": {
            "include_analysis": "Include full analysis details",
            "include_original_text": "Include original document text",
            "include_redacted_text": "Include PII-redacted text",
            "language": "Output language"
        }
    }


def _reconstruct_analysis(analysis: Any, document: Any) -> AnalysisResult:
    """Reconstruct AnalysisResult from stored data"""
    from models.schemas import (
        RiskScore, RiskLevel, RedFlag, ClauseHighlight, 
        MissingClause, NegotiationSuggestion, RedFlagCategory
    )
    
    return AnalysisResult(
        document_id=analysis.document_id,
        document_filename=document.filename,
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