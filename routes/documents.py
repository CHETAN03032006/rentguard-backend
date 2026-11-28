"""
Document upload and management routes
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, Form, BackgroundTasks
from typing import Optional
import logging

from config import get_settings
from services.document_service import document_service
from services.pii_service import pii_service
from services.translation_service import translation_service
from models.database import db_manager
from models.schemas import (
    DocumentType, Language, UploadResponse, DocumentInfo, PIIRedactionResult
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents"])
settings = get_settings()


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    document_type: DocumentType = Form(DocumentType.RENTAL_AGREEMENT),
    language: Language = Form(Language.AUTO_DETECT),
    location: Optional[str] = Form(None),
    enable_pii_redaction: bool = Form(True),
    enable_translation: bool = Form(True)
):
    """Upload and process a rental agreement document"""
    
    # Validate file
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    
    file_ext = file.filename.lower().split('.')[-1]
    if f".{file_ext}" not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"File type .{file_ext} not allowed")
    
    # Read file
    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File size exceeds 50MB limit")
    
    try:
        # Upload to S3
        upload_result = await document_service.upload_document(content, file.filename, document_type)
        document_id = upload_result['document_id']
        s3_key = upload_result['s3_key']
        
        # Process document (OCR/Textract)
        extracted = await document_service.process_document(content, file.filename, language)
        
        # PII Redaction
        pii_result = None
        redacted_text = extracted['text']
        if enable_pii_redaction:
            pii_result = await pii_service.redact_text(extracted['text'], extracted['language'])
            redacted_text = pii_result.redacted_text
        
        # Translation
        translated_text = None
        if enable_translation and extracted['language'] != 'en':
            translation = await translation_service.translate_to_english(
                redacted_text, extracted['language']
            )
            translated_text = translation
        
        # Store in database
        from models.schemas import DocumentRecord
        from datetime import datetime
        
        document_record = DocumentRecord(
            document_id=document_id,
            filename=file.filename,
            document_type=document_type,
            original_s3_key=s3_key,
            extracted_text=extracted['text'],
            redacted_text=redacted_text,
            translated_text=translated_text,
            language=extracted['language'],
            page_count=extracted['page_count'],
            file_size=len(content),
            location=location,
            upload_time=datetime.utcnow(),
            status="processed",
            pii_entities=[e.model_dump() for e in pii_result.entities_found] if pii_result else []
        )
        
        await db_manager.create_document(document_record)
        
        # Generate presigned URL for frontend preview
        presigned_url = await document_service.generate_presigned_url(s3_key)
        
        return UploadResponse(
            document_id=document_id,
            status="success",
            message=f"Document processed successfully. Language detected: {extracted['language']}",
            presigned_url=presigned_url,
            detected_language=extracted['language'],
            page_count=extracted['page_count']
        )
        
    except Exception as e:
        logger.error(f"Document upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Document processing failed: {str(e)}")


@router.get("/{document_id}", response_model=DocumentInfo)
async def get_document(document_id: str):
    """Get document metadata"""
    document = await db_manager.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    return DocumentInfo(
        document_id=document.document_id,
        filename=document.filename,
        document_type=document.document_type,
        language=document.language,
        page_count=document.page_count,
        file_size=document.file_size,
        upload_time=document.upload_time,
        status=document.status,
        location=document.location
    )


@router.post("/{document_id}/pii-redact", response_model=PIIRedactionResult)
async def redact_pii(document_id: str):
    """Redact PII from document text"""
    document = await db_manager.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    text_to_redact = document.redacted_text or document.extracted_text
    result = await pii_service.redact_text(text_to_redact, document.language)
    
    # Update database
    await db_manager.update_document(document_id, {
        'redacted_text': result.redacted_text,
        'pii_entities': [e.model_dump() for e in result.entities_found]
    })
    
    return result


@router.delete("/{document_id}")
async def delete_document(document_id: str):
    """Delete document and associated data"""
    document = await db_manager.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Delete from S3
    await document_service.delete_document(document.original_s3_key)
    
    # Delete from database
    await db_manager.delete_document(document_id)
    
    return {"status": "success", "message": "Document deleted"}


@router.get("/{document_id}/text")
async def get_document_text(
    document_id: str,
    version: str = "redacted"  # original, redacted, translated
):
    """Get document text in specified version"""
    document = await db_manager.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if version == "original":
        text = document.extracted_text
    elif version == "translated":
        text = document.translated_text or document.redacted_text or document.extracted_text
    else:  # redacted
        text = document.redacted_text or document.extracted_text
    
    return {"document_id": document_id, "version": version, "text": text}