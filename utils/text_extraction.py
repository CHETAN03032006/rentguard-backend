"""
Text extraction utilities for PDF and image documents
"""
import io
from typing import Dict, Any, Optional
from PIL import Image
import PyPDF2
import pytesseract

from config import get_settings
from utils.aws_clients import textract

logger = __name__


class TextExtractionError(Exception):
    """Custom exception for text extraction errors"""
    pass


class TextExtractor:
    """Class for extracting text from various document formats"""
    
    def __init__(self):
        self.s3_client = self._get_s3_client()
        self.textract_client = self._get_textract_client()
        self.bucket = get_settings().S3_BUCKET_NAME
    
    def _get_s3_client(self):
        """Get S3 client"""
        return self._get_s3_client_impl()
    
    def _get_s3_client_impl(self):
        """Implementation detail for S3 client"""
        from utils.aws_clients import s3
        return s3()
    
    def _get_textract_client(self):
        """Get Textract client"""
        from utils.aws_clients import textract
        return textract()
    
    def _is_s3_object(self, filename: str) -> bool:
        """Check if file is already in S3"""
        return '.' in filename and 's3://' in filename
    
    def _download_from_s3(self, s3_key: str) -> bytes:
        """Download file from S3"""
        try:
            response = self.s3_client.get_object(Bucket=self.bucket, Key=s3_key)
            return response['Body'].read()
        except Exception as e:
            logger.error(f"S3 download failed: {e}")
            raise TextExtractionError(f"Failed to download {s3_key}: {str(e)}")
    
    def _is_pdf(self, filename: str) -> bool:
        """Check if file is PDF"""
        return filename.lower().endswith('.pdf')
    
    def _is_image(self, filename: str) -> bool:
        """Check if file is an image"""
        image_extensions = ['.jpg', '.jpeg', '.png', '.tiff', '.tif']
        return any(filename.lower().endswith(ext) for ext in image_extensions)
    
    def _extract_text_from_pdf(self, content: bytes) -> str:
        """Extract text from PDF using PyPDF2 as fallback"""
        try:
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() or ""
            return text
        except Exception as e:
            logger.warning(f"PDF text extraction failed: {e}")
            return ""
    
    def _extract_text_from_image(self, content: bytes, filename: str) -> str:
        """Extract text from image using Textract"""
        try:
            response = self.textract_client.analyze_document(
                Document={'Bytes': content},
                FeatureTypes=['FORMS', 'TABLES']
            )
            return self._extract_text_from_textract(response)
        except Exception as e:
            logger.error(f"Textract image extraction failed: {e}")
            raise TextExtractionError(f"Image OCR failed: {str(e)}")
    
    def _extract_text_from_textract(self, response: Dict) -> str:
        """Extract plain text from Textract response"""
        text_parts = []
        for block in response.get('Blocks', []):
            if block['BlockType'] in ['LINE', 'WORD']:
                text_parts.append(block.get('Text', ''))
        return ' '.join(text_parts)
    
    def extract_text(self, file_content: bytes, filename: str) -> Dict[str, Any]:
        """Main text extraction method"""
        try:
            if self._is_pdf(filename):
                return self._extract_text_from_pdf(file_content)
            elif self._is_image(filename):
                return self._extract_text_from_image(file_content, filename)
            else:
                # Assume it's text content
                return {
                    'text': file_content.decode('utf-8', errors='ignore'),
                    'language': 'en',
                    'page_count': 1,
                    'raw_response': None
                }
        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
            raise TextExtractionError(f"Failed to extract text: {str(e)}")