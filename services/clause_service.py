"""
Clause Analysis Service using Amazon Bedrock
"""
import json
import logging
from typing import Dict, Any, List, Optional,Tuple
from dataclasses import dataclass

from config import get_settings
from utils.aws_clients import bedrock
from models.schemas import RedFlagCategory, RiskLevel, ClauseHighlight

logger = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class ClauseAnalysisResult:
    category: RedFlagCategory
    risk_level: RiskLevel
    risk_score: int
    original_text: str
    explanation: str
    beginner_explanation: str
    suggestion: str
    counter_clause: str
    legal_reference: Optional[str]
    law_section: Optional[str]
    confidence: float
    page_number: Optional[int]
    char_start: Optional[int]
    char_end: Optional[int]


class ClauseService:
    def __init__(self):
        self.bedrock_client = bedrock()
        self.model_id = settings.BEDROCK_MODEL_ID
        self.prompts = self._load_prompts()
    
    def _load_prompts(self) -> Dict[str, str]:
        """Load analysis prompts"""
        return {
            'system': """You are a legal expert specializing in Indian rental agreements and tenancy laws.
            Analyze the provided rental agreement text for risky clauses that could harm tenants.
            
            Key Indian laws to reference:
            - Model Tenancy Act, 2021
            - State Rent Control Acts (Karnataka, Maharashtra, Delhi, etc.)
            - Transfer of Property Act, 1882
            - Registration Act, 1908
            
            For each risky clause found, provide:
            1. Category (security_deposit, lock_in_period, rent_escalation, notice_period, 
               landlord_access, maintenance, eviction, hidden_charges, missing_clause, unfair_terms)
            2. Risk level (low, moderate, high, critical)
            3. Risk score (0-100)
            4. The exact clause text
            5. Plain English explanation
            6. Beginner-friendly explanation (for first-time renters)
            7. Specific suggestion for negotiation
            8. Counter-clause text to propose
            9. Legal reference (Act and section)
            10. Confidence score (0-1)
            
            Return as JSON array.""",
            
            'user_template': """Analyze this rental agreement text for risky clauses:

{text}

Location context: {location}
Document type: {doc_type}

Focus on these categories:
1. Security deposit - excessive amounts, non-refundable, unclear refund timeline
2. Lock-in period - long lock-in, heavy exit penalties, no early exit
3. Rent escalation - high percentage, vague terms, unilateral increases
4. Notice period - asymmetric (landlord 1 month, tenant 3 months), too long
5. Landlord access - entry without notice, unrestricted access
6. Maintenance - tenant bears all costs, undefined responsibilities
7. Eviction - arbitrary termination, no valid grounds required
8. Hidden charges - maintenance fees, inflated utilities, exit cleaning fees
9. Missing clauses - no refund timeline, no repair procedure, no dispute resolution
10. Unfair terms - one-sided clauses favoring landlord

Return JSON array with this structure for each finding:
{{
    "category": "category_name",
    "risk_level": "low|moderate|high|critical",
    "risk_score": 0-100,
    "original_text": "exact clause text",
    "explanation": "plain english explanation",
    "beginner_explanation": "simple explanation for first-time renter",
    "suggestion": "specific negotiation suggestion",
    "counter_clause": "proposed replacement clause text",
    "legal_reference": "Act name and section",
    "law_section": "specific section number",
    "confidence": 0.0-1.0,
    "page_number": null,
    "char_start": null,
    "char_end": null
}}"""
        }
    
    async def analyze_clauses(
        self,
        text: str,
        location: str = "india",
        document_type: str = "rental_agreement",
        explain_level: str = "standard"
    ) -> List[ClauseAnalysisResult]:
        """Analyze document for risky clauses using Bedrock"""
        
        # Prepare prompt
        user_prompt = self.prompts['user_template'].format(
            text=text[:15000],  # Limit context
            location=location,
            doc_type=document_type
        )
        
        # Call Bedrock
        response = await self._call_bedrock(
            system_prompt=self.prompts['system'],
            user_prompt=user_prompt
        )
        
        # Parse response
        results = self._parse_response(response, text)
        
        # Enhance with beginner explanations if needed
        if explain_level == "beginner":
            results = await self._add_beginner_explanations(results)
        
        return results
    
    async def _call_bedrock(
        self,
        system_prompt: str,
        user_prompt: str
    ) -> str:
        """Call Amazon Bedrock with Claude"""
        try:
            concise_prompt = (
                user_prompt
                + "\n\nIMPORTANT: Return ONLY a valid JSON array of the top 8-10 most important risky clauses. Keep each field concise (1-2 sentences) so the JSON completes cleanly without truncation."
            )
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 16384,
                "temperature": settings.BEDROCK_TEMPERATURE,
                "system": system_prompt,
                "messages": [
                    {"role": "user", "content": concise_prompt}
                ]
            }
            
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json"
            )
            
            response_body = json.loads(response['body'].read())
            return response_body['content'][0]['text']
            
        except Exception as e:
            logger.error(f"Bedrock call failed: {e}")
            return await self._fallback_analysis(user_prompt)
    
    async def _fallback_analysis(self, prompt: str) -> str:
        """Fallback rule-based analysis"""
        return "[]"
    
    def _parse_response(
        self,
        response: str,
        original_text: str
    ) -> List[ClauseAnalysisResult]:
        """Parse Bedrock response into structured results"""
        try:
            json_str = self._extract_json(response)
            findings = json.loads(json_str)
            
            results = []
            for finding in findings:
                char_start, char_end = self._find_text_position(
                    original_text, 
                    finding.get('original_text', '')
                )
                raw_cat = str(finding.get('category', 'unfair_terms')).lower().strip()
                try:
                    category = RedFlagCategory(raw_cat)
                except ValueError:
                    category = RedFlagCategory.UNFAIR_TERMS if hasattr(RedFlagCategory, 'UNFAIR_TERMS') else list(RedFlagCategory)[0]

                raw_risk = str(finding.get('risk_level', 'moderate')).lower().strip()
                try:
                    risk_level = RiskLevel(raw_risk)
                except ValueError:
                    risk_level = RiskLevel.MODERATE if hasattr(RiskLevel, 'MODERATE') else list(RiskLevel)[0]
                
                result = ClauseAnalysisResult(
                    category=category,
                    risk_level=risk_level,
                    risk_score=int(finding.get('risk_score', 60)),
                    original_text=finding.get('original_text', ''),
                    explanation=finding.get('explanation', ''),
                    beginner_explanation=finding.get('beginner_explanation', ''),
                    suggestion=finding.get('suggestion', ''),
                    counter_clause=finding.get('counter_clause', ''),
                    legal_reference=finding.get('legal_reference'),
                    law_section=finding.get('law_section'),
                    confidence=float(finding.get('confidence', 0.85)),
                    page_number=finding.get('page_number'),
                    char_start=char_start,
                    char_end=char_end
                )
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error(f"Response parsing failed: {e}")
            return []
    
    def _extract_json(self, text: str) -> str:
        """Extract JSON array from response text, recovering truncated arrays if needed"""
        start = text.find('[')
        if start == -1:
            return "[]"
        end = text.rfind(']')
        if end != -1 and end > start:
            candidate = text[start:end+1]
            try:
                json.loads(candidate)
                return candidate
            except Exception:
                pass
        # Recover complete objects if output was truncated mid-array
        partial = text[start:]
        last_obj_end = partial.rfind('}')
        while last_obj_end != -1:
            candidate = partial[:last_obj_end+1].rstrip().rstrip(',') + ']'
            try:
                json.loads(candidate)
                return candidate
            except Exception:
                last_obj_end = partial.rfind('}', 0, last_obj_end)
        return "[]"
    
    def _find_text_position(
        self,
        original_text: str,
        search_text: str
    ) -> Tuple[Optional[int], Optional[int]]:
        """Find character positions of clause in original text"""
        if not search_text:
            return None, None
        
        # Try exact match
        pos = original_text.lower().find(search_text.lower())
        if pos != -1:
            return pos, pos + len(search_text)
        
        # Try fuzzy match (first 50 chars)
        short = search_text[:50]
        pos = original_text.lower().find(short.lower())
        if pos != -1:
            return pos, pos + len(search_text)
        
        return None, None
    
    async def _add_beginner_explanations(
        self,
        results: List[ClauseAnalysisResult]
    ) -> List[ClauseAnalysisResult]:
        """Add beginner-friendly explanations using Bedrock"""
        for result in results:
            if not result.beginner_explanation:
                prompt = f"""Explain this rental agreement issue in very simple terms for a first-time renter (college student):

Issue: {result.explanation}
Clause: {result.original_text}

Write 2-3 sentences max. Use simple words. No legal jargon."""
                
                try:
                    body = {
                        "anthropic_version": "bedrock-2023-05-31",
                        "max_tokens": 200,
                        "temperature": 0.3,
                        "messages": [{"role": "user", "content": prompt}]
                    }
                    
                    response = self.bedrock_client.invoke_model(
                        modelId=self.model_id,
                        body=json.dumps(body)
                    )
                    
                    response_body = json.loads(response['body'].read())
                    result.beginner_explanation = response_body['content'][0]['text'].strip()
                except:
                    result.beginner_explanation = result.explanation
        
        return results


clause_service = ClauseService()