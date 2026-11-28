"""
Document processing service - OCR, text extraction, file handling
"""
import io
import uuid
import logging
from typing import Dict, Any, Optional, Tuple
from datetime import datetime

import boto3
from botocore.exceptions import ClientError
from PIL import Image
import PyPDF2

from config import get_settings
from utils.aws_clients import s3, textract
from models.schemas import DocumentType, Language

logger = logging.getLogger(__name__)
settings = get_settings()


class DocumentService:
    def __init__(self):
        self.s3_client = s3()
        self.textract_client = textract()
        self.bucket = settings.S3_BUCKET_NAME
    
    async def upload_document(
        self,
        file_content: bytes,
        filename: str,
        document_type: DocumentType
    ) -> Dict[str, Any]:
        """Upload document to S3 and return metadata"""
        document_id = str(uuid.uuid4())
        s3_key = f"{settings.S3_DOCUMENTS_PREFIX}{document_id}/{filename}"
        
        # Upload to S3
        try:
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=s3_key,
                Body=file_content,
                ContentType=self._get_content_type(filename),
                Metadata={
                    'document_id': document_id,
                    'original_filename': filename,
                    'document_type': document_type.value
                }
            )
        except ClientError as e:
            logger.error(f"S3 upload failed: {e}")
            raise
        
        return {
            'document_id': document_id,
            's3_key': s3_key,
            'filename': filename,
            'file_size': len(file_content)
        }
    
    async def process_document(
        self,
        file_content: bytes,
        filename: str,
        language: Language = Language.AUTO_DETECT
    ) -> Dict[str, Any]:
        """Extract text from document using Textract"""
        file_ext = filename.lower().split('.')[-1]
        
        if file_ext == 'pdf':
            return await self._process_pdf(file_content, language)
        elif file_ext in ['jpg', 'jpeg', 'png', 'tiff', 'tif']:
            return await self._process_image(file_content, language)
        else:
            # Try as text
            return await self._process_text(file_content, language)
    
    async def _process_pdf(
        self,
        content: bytes,
        language: Language
    ) -> Dict[str, Any]:
        """Process PDF using Textract"""
        try:
            # Use Textract for PDF
            response = self.textract_client.analyze_document(
                Document={'Bytes': content},
                FeatureTypes=settings.TEXTRACT_FEATURE_TYPES
            )
            
            # Extract text from blocks
            text = self._extract_text_from_textract(response)
            
            # Get page count
            page_count = self._count_pages(response)
            
            # Detect language if auto
            detected_lang = language.value
            if language == Language.AUTO_DETECT:
                detected_lang = self._detect_language(text)
            
            return {
                'text': text,
                'language': detected_lang,
                'page_count': page_count,
                'raw_response': response
            }
            
        except ClientError as e:
            logger.warning(f"Textract failed, falling back to PyPDF2: {e}")
            return await self._fallback_pdf_extraction(content, language)
    
    async def _process_image(
        self,
        content: bytes,
        language: Language
    ) -> Dict[str, Any]:
        """Process image using Textract"""
        try:
            response = self.textract_client.detect_document_text(
                Document={'Bytes': content}
            )
            
            text = self._extract_text_from_textract(response)
            
            detected_lang = language.value
            if language == Language.AUTO_DETECT:
                detected_lang = self._detect_language(text)
            
            return {
                'text': text,
                'language': detected_lang,
                'page_count': 1,
                'raw_response': response
            }
            
        except ClientError as e:
            logger.error(f"Image Textract failed: {e}")
            raise
    
    async def _process_text(
        self,
        content: bytes,
        language: Language
    ) -> Dict[str, Any]:
        """Process plain text file"""
        text = content.decode('utf-8', errors='ignore')
        
        detected_lang = language.value
        if language == Language.AUTO_DETECT:
            detected_lang = self._detect_language(text)
        
        return {
            'text': text,
            'language': detected_lang,
            'page_count': 1,
            'raw_response': None
        }
    
    async def _fallback_pdf_extraction(
        self,
        content: bytes,
        language: Language
    ) -> Dict[str, Any]:
        """Fallback PDF extraction using PyPDF2"""
        try:
            pdf_file = io.BytesIO(content)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() or ""
            
            detected_lang = language.value
            if language == Language.AUTO_DETECT:
                detected_lang = self._detect_language(text)
            
            return {
                'text': text,
                'language': detected_lang,
                'page_count': len(pdf_reader.pages),
                'raw_response': None
            }
        except Exception as e:
            logger.error(f"Fallback PDF extraction failed: {e}")
            raise
    
    def _extract_text_from_textract(self, response: Dict) -> str:
        """Extract plain text from Textract response"""
        text_parts = []
        for block in response.get('Blocks', []):
            if block['BlockType'] in ['LINE', 'WORD']:
                text_parts.append(block.get('Text', ''))
        return ' '.join(text_parts)
    
    def _count_pages(self, response: Dict) -> int:
        """Count pages from Textract response"""
        pages = set()
        for block in response.get('Blocks', []):
            if 'Page' in block:
                pages.add(block['Page'])
        return len(pages) if pages else 1
    
    def _detect_language(self, text: str) -> str:
        """Simple language detection"""
        # Hindi/Devanagari
        if any('\u0900' <= c <= '\u097F' for c in text):
            return 'hi'
        # Marathi (also Devanagari)
        if any('\u0900' <= c <= '\u097F' for c in text):
            # Could be Marathi or Hindi - default to Hindi
            return 'hi'
        # Kannada
        if any('\u0C80' <= c <= '\u0CFF' for c in text):
            return 'kn'
        # Telugu
        if any('\u0C00' <= c <= '\u0C7F' for c in text):
            return 'te'
        # Tamil
        if any('\u0B80' <= c <= '\u0BFF' for c in text):
            return 'ta'
        # Gujarati
        if any('\u0A80' <= c <= '\u0AFF' for c in text):
            return 'gu'
        # Bengali
        if any('\u0980' <= c <= '\u09FF' for c in text):
            return 'bn'
        return 'en'
    
    def _get_content_type(self, filename: str) -> str:
        ext = filename.lower().split('.')[-1]
        types = {
            'pdf': 'application/pdf',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'tiff': 'image/tiff',
            'tif': 'image/tiff',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        }
        return types.get(ext, 'application/octet-stream')
    
    async def generate_presigned_url(self, s3_key: str, expiration: int = 3600) -> str:
        """Generate presigned URL for document access"""
        try:
            url = self.s3_client.generate_presigned_url(
                'get_object',
                Params={'Bucket': self.bucket, 'Key': s3_key},
                ExpiresIn=expiration
            )
            return url
        except ClientError as e:
            logger.error(f"Presigned URL generation failed: {e}")
            return ""
    
    async def delete_document(self, s3_key: str) -> bool:
        """Delete document from S3"""
        try:
            self.s3_client.delete_object(Bucket=self.bucket, Key=s3_key)
            return True
        except ClientError as e:
            logger.error(f"Document deletion failed: {e}")
            return False


document_service = DocumentService()