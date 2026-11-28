"""
Document comparison routes
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional,Dict, Any, List

from services.comparison_service import comparison_service
from models.database import db_manager
from models.schemas import ComparisonResult

router = APIRouter(prefix="/compare", tags=["Comparison"])


@router.get("/", response_model=ComparisonResult)
async def compare_documents(
    document_a: str = Query(..., description="First document ID"),
    document_b: str = Query(..., description="Second document ID"),
    comparison_type: str = Query("side_by_side", description="Comparison type")
):
    """Compare two analyzed documents side-by-side"""
    
    # Verify both documents exist
    doc_a = await db_manager.get_document(document_a)
    doc_b = await db_manager.get_document(document_b)
    
    if not doc_a:
        raise HTTPException(status_code=404, detail=f"Document {document_a} not found")
    if not doc_b:
        raise HTTPException(status_code=404, detail=f"Document {document_b} not found")
    
    # Verify both have analyses
    analysis_a = await db_manager.get_analysis(document_a)
    analysis_b = await db_manager.get_analysis(document_b)
    
    if not analysis_a:
        raise HTTPException(status_code=400, detail=f"Document {document_a} not analyzed yet")
    if not analysis_b:
        raise HTTPException(status_code=400, detail=f"Document {document_b} not analyzed yet")
    
    result = await comparison_service.compare_documents(
        document_a_id=document_a,
        document_b_id=document_b,
        comparison_type=comparison_type
    )
    
    return result


@router.get("/baseline/{document_id}", response_model=ComparisonResult)
async def compare_with_fair_baseline(document_id: str):
    """Compare document with fair agreement baseline"""
    doc = await db_manager.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    analysis = await db_manager.get_analysis(document_id)
    if not analysis:
        raise HTTPException(status_code=400, detail="Document not analyzed yet")
    
    result = await comparison_service.compare_with_baseline(document_id)
    return result


@router.get("/history/{document_id}", response_model=List[Dict[str, Any]])
async def get_comparison_history(document_id: str):
    """Get comparison history for a document"""
    # This would query a comparisons table in production
    return []