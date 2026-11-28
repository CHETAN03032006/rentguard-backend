"""
Multilingual Translation Service using Amazon Translate
"""
import logging
from typing import Dict, Any, Optional, List

from config import get_settings
from utils.aws_clients import translate
from models.schemas import Language

logger = logging.getLogger(__name__)
settings = get_settings()


class TranslationService:
    def __init__(self):
        self.translate_client = translate()
        self.supported_languages = settings.SUPPORTED_LANGUAGES
    
    async def translate_text(
        self,
        text: str,
        source_language: str,
        target_language: str = "en"
    ) -> Dict[str, Any]:
        """Translate text using Amazon Translate"""
        
        if source_language == target_language:
            return {
                "translated_text": text,
                "source_language": source_language,
                "target_language": target_language,
                "chunks": [text]
            }
        
        # Map language codes
        source_code = self._map_language_code(source_language)
        target_code = self._map_language_code(target_language)
        
        if not source_code or not target_code:
            logger.warning(f"Unsupported language: {source_language} -> {target_language}")
            return {
                "translated_text": text,
                "source_language": source_language,
                "target_language": target_language,
                "chunks": [text]
            }
        
        # Split text into chunks (Translate has 5000 byte limit)
        chunks = self._chunk_text(text, 4000)
        translated_chunks = []
        
        for chunk in chunks:
            try:
                response = self.translate_client.translate_text(
                    Text=chunk,
                    SourceLanguageCode=source_code,
                    TargetLanguageCode=target_code
                )
                translated_chunks.append(response['TranslatedText'])
            except Exception as e:
                logger.warning(f"Translation failed for chunk: {e}")
                translated_chunks.append(chunk)  # Fallback to original
        
        translated_text = " ".join(translated_chunks)
        
        return {
            "translated_text": translated_text,
            "source_language": source_language,
            "target_language": target_language,
            "chunks": translated_chunks
        }
    
    async def translate_to_english(
        self,
        text: str,
        source_language: str
    ) -> str:
        """Translate to English for analysis"""
        result = await self.translate_text(text, source_language, "en")
        return result["translated_text"]
    
    async def translate_analysis(
        self,
        analysis_data: Dict[str, Any],
        target_language: str
    ) -> Dict[str, Any]:
        """Translate analysis results to target language"""
        
        if target_language == "en":
            return analysis_data
        
        # Fields to translate
        translatable_fields = [
            'overallExplanation',
            'explanation',
            'beginner_explanation',
            'suggestion',
            'counter_clause',
            'reasoning',
            'recommendation'
        ]
        
        # Recursively translate
        return await self._translate_dict(analysis_data, target_language, translatable_fields)
    
    async def _translate_dict(
        self,
        data: Dict[str, Any],
        target_language: str,
        fields: List[str]
    ) -> Dict[str, Any]:
        """Recursively translate dictionary values"""
        result = {}
        
        for key, value in data.items():
            if key in fields and isinstance(value, str) and value:
                try:
                    translated = await self.translate_text(value, "en", target_language)
                    result[key] = translated["translated_text"]
                except:
                    result[key] = value
            elif isinstance(value, dict):
                result[key] = await self._translate_dict(value, target_language, fields)
            elif isinstance(value, list):
                result[key] = [
                    await self._translate_dict(item, target_language, fields) 
                    if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                result[key] = value
        
        return result
    
    def _map_language_code(self, language: str) -> Optional[str]:
        """Map internal language codes to AWS Translate codes"""
        mapping = {
            "en": "en",
            "hi": "hi",
            "mr": "mr",
            "kn": "kn",
            "te": "te",
            "ta": "ta",
            "gu": "gu",
            "bn": "bn",
            "auto": "auto"
        }
        return mapping.get(language.lower())
    
    def _chunk_text(self, text: str, max_bytes: int) -> List[str]:
        """Split text into chunks respecting byte limit"""
        if len(text.encode('utf-8')) <= max_bytes:
            return [text]
        
        chunks = []
        current_chunk = ""
        
        for paragraph in text.split('\n\n'):
            test_chunk = current_chunk + "\n\n" + paragraph if current_chunk else paragraph
            
            if len(test_chunk.encode('utf-8')) > max_bytes:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = paragraph
            else:
                current_chunk = test_chunk
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    def get_supported_languages(self) -> Dict[str, str]:
        """Get list of supported languages"""
        return self.supported_languages
    
    async def detect_language(self, text: str) -> str:
        """Detect language using Translate"""
        try:
            response = self.translate_client.detect_dominant_language(Text=text[:1000])
            languages = response.get('Languages', [])
            if languages:
                return languages[0]['LanguageCode']
        except:
            pass
        return "en"


translation_service = TranslationService()