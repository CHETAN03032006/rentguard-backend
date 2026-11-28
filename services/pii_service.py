"""
PII Redaction service using Amazon Comprehend
"""
import re
import logging
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass

from config import get_settings
from utils.aws_clients import comprehend
from models.schemas import PIIEntity, PIIRedactionResult

logger = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class PIIMatch:
    entity_type: str
    text: str
    start: int
    end: int
    confidence: float


class PIIService:
    def __init__(self):
        self.comprehend_client = comprehend()
        self.custom_patterns = self._load_custom_patterns()
    
    def _load_custom_patterns(self) -> List[Tuple[str, re.Pattern]]:
        """Load Indian-specific PII patterns"""
        return [
            ("AADHAAR", re.compile(r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b')),
            ("PAN", re.compile(r'\b[A-Z]{5}\d{4}[A-Z]\b')),
            ("PASSPORT", re.compile(r'\b[A-Z]\d{7}\b')),
            ("DRIVING_LICENSE", re.compile(r'\b[A-Z]{2}\d{2}\s?\d{11}\b')),
            ("VOTER_ID", re.compile(r'\b[A-Z]{3}\d{7}\b')),
            ("PHONE_INDIA", re.compile(r'\b(?:\+91[\s-]?)?[6-9]\d{9}\b')),
            ("IFSC", re.compile(r'\b[A-Z]{4}0[A-Z0-9]{6}\b')),
        ]
    
    async def redact_text(
        self,
        text: str,
        language: str = "en",
        custom_entities: List[str] = None
    ) -> PIIRedactionResult:
        """Redact PII from text using Comprehend + custom patterns"""
        all_entities = []
        
        # 1. Use Amazon Comprehend for standard PII
        comprehend_entities = await self._detect_with_comprehend(text, language)
        all_entities.extend(comprehend_entities)
        
        # 2. Use custom patterns for Indian IDs
        custom_entities = self._detect_with_patterns(text)
        all_entities.extend(custom_entities)
        
        # 3. Merge overlapping entities
        merged_entities = self._merge_entities(all_entities)
        
        # 4. Redact text
        redacted_text = self._apply_redaction(text, merged_entities)
        
        # 5. Convert to PIIEntity models
        pii_entities = [
            PIIEntity(
                entity_type=e.entity_type,
                text=e.text,
                confidence=e.confidence,
                begin_offset=e.start,
                end_offset=e.end
            )
            for e in merged_entities
        ]
        
        return PIIRedactionResult(
            original_text=text,
            redacted_text=redacted_text,
            entities_found=pii_entities,
            entity_count=len(pii_entities)
        )
    
    async def _detect_with_comprehend(
        self,
        text: str,
        language: str
    ) -> List[PIIMatch]:
        """Detect PII using Amazon Comprehend"""
        entities = []
        
        # Comprehend has a 5KB limit per request
        chunks = self._chunk_text(text, 4500)
        offset = 0
        
        for chunk in chunks:
            try:
                response = self.comprehend_client.detect_pii_entities(
                    Text=chunk,
                    LanguageCode=language if language in ['en', 'es', 'fr', 'de', 'it', 'pt'] else 'en'
                )
                
                for entity in response.get('Entities', []):
                    entities.append(PIIMatch(
                        entity_type=entity['Type'],
                        text=chunk[entity['BeginOffset']:entity['EndOffset']],
                        start=offset + entity['BeginOffset'],
                        end=offset + entity['EndOffset'],
                        confidence=entity.get('Score', 0.95)
                    ))
            except Exception as e:
                logger.warning(f"Comprehend PII detection failed: {e}")
            
            offset += len(chunk)
        
        return entities
    
    def _detect_with_patterns(self, text: str) -> List[PIIMatch]:
        """Detect PII using custom regex patterns"""
        entities = []
        
        for entity_type, pattern in self.custom_patterns:
            for match in pattern.finditer(text):
                entities.append(PIIMatch(
                    entity_type=entity_type,
                    text=match.group(),
                    start=match.start(),
                    end=match.end(),
                    confidence=0.9
                ))
        
        return entities
    
    def _merge_entities(self, entities: List[PIIMatch]) -> List[PIIMatch]:
        """Merge overlapping entities, keeping highest confidence"""
        if not entities:
            return []
        
        # Sort by start position
        entities.sort(key=lambda e: (e.start, -e.confidence))
        
        merged = []
        current = entities[0]
        
        for entity in entities[1:]:
            if entity.start <= current.end:
                # Overlap - keep higher confidence
                if entity.confidence > current.confidence:
                    current = entity
            else:
                merged.append(current)
                current = entity
        
        merged.append(current)
        return merged
    
    def _apply_redaction(self, text: str, entities: List[PIIMatch]) -> str:
        """Apply redaction to text"""
        if not entities:
            return text
        
        # Sort by start position (descending) to maintain offsets
        entities.sort(key=lambda e: e.start, reverse=True)
        
        result = text
        for entity in entities:
            replacement = f"[{entity.entity_type} REDACTED]"
            result = result[:entity.start] + replacement + result[entity.end:]
        
        return result
    
    def _chunk_text(self, text: str, max_size: int) -> List[str]:
        """Split text into chunks preserving word boundaries"""
        if len(text) <= max_size:
            return [text]
        
        chunks = []
        start = 0
        
        while start < len(text):
            end = min(start + max_size, len(text))
            
            # Try to break at sentence boundary
            if end < len(text):
                # Look for sentence end
                for i in range(end, max(start, end - 200), -1):
                    if text[i] in '.!?\n':
                        end = i + 1
                        break
            
            chunks.append(text[start:end])
            start = end
        
        return chunks


pii_service = PIIService()