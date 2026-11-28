"""
Legal compliance and law reference routes
"""
from fastapi import APIRouter, HTTPException
from typing import Optional, Dict, Any

from services.legal_rag_service import legal_rag_service

router = APIRouter(prefix="/legal", tags=["Legal"])


@router.get("/laws/{state}", response_model=Dict[str, Any])
async def get_state_laws(state: str):
    """Get applicable tenancy laws for a state"""
    return await legal_rag_service.get_legal_references(state)


@router.get("/compliance/{document_id}", response_model=Dict[str, Any])
async def check_compliance(document_id: str):
    """Check document compliance with local laws"""
    from models.database import db_manager
    
    document = await db_manager.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    text = document.translated_text or document.redacted_text or document.extracted_text
    compliance = await legal_rag_service.check_compliance(text, document.location or "india")
    
    return compliance.model_dump()


@router.get("/acts", response_model=Dict[str, Any])
async def list_available_acts():
    """List all available legal acts in the system"""
    return {
        "acts": list(legal_rag_service.legal_documents.keys()),
        "state_mapping": legal_rag_service.state_acts
    }


@router.post("/search")
async def search_legal_provisions(query: str, state: Optional[str] = None):
    """Search legal provisions by keyword"""
    # This would use vector search in production
    # For now, simple text search
    results = []
    
    for act_name, content in legal_rag_service.legal_documents.items():
        if state and act_name not in legal_rag_service.state_acts.get(state.lower(), []):
            continue
        if query.lower() in content.lower():
            # Extract relevant sections
            import re
            sections = re.findall(r'Section\s+\d+[A-Z]?.*?(?=Section\s+\d+|$)', content, re.DOTALL)
            matching = [s for s in sections if query.lower() in s.lower()]
            if matching:
                results.append({
                    "act": act_name,
                    "sections": matching[:3]
                })
    
    return {"query": query, "results": results}