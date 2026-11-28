import json


"""
Negotiation Assistant Service - Generate counter-clauses and messages
"""
import logging
from typing import List, Dict, Any, Optional

from config import get_settings
from utils.aws_clients import bedrock
from models.schemas import (
    RedFlagCategory, RiskLevel, Language, NegotiationSuggestion
)

logger = logging.getLogger(__name__)
settings = get_settings()


class NegotiationService:
    def __init__(self):
        self.bedrock_client = bedrock()
        self.model_id = settings.BEDROCK_MODEL_ID
        self.templates = self._load_templates()
    
    def _load_templates(self) -> Dict[str, Dict[str, str]]:
        """Load negotiation templates"""
        return {
            "professional": {
                "opening": "Dear {landlord_name},\n\nI hope this message finds you well. I've reviewed the rental agreement and would like to discuss a few clauses before signing.",
                "closing": "\n\nI believe these changes will create a fair and balanced agreement for both parties. I'm happy to discuss this further at your convenience.\n\nBest regards,\n{tenant_name}",
                "counter_intro": "Regarding the {category} clause, I'd like to propose the following modification:"
            },
            "friendly": {
                "opening": "Hi {landlord_name},\n\nThanks for sharing the agreement! I've had a chance to go through it and wanted to chat about a few things.",
                "closing": "\n\nI'm really excited about this place and want to make sure we're both comfortable with the terms. Let me know what you think!\n\nThanks,\n{tenant_name}",
                "counter_intro": "For the {category} section, I was thinking we could do:"
            },
            "firm": {
                "opening": "Dear {landlord_name},\n\nI have reviewed the rental agreement dated {date}. Several clauses require modification to comply with applicable tenancy laws and ensure fair terms.",
                "closing": "\n\nThese modifications are necessary for legal compliance and mutual protection. Please provide your response within 7 days.\n\nSincerely,\n{tenant_name}",
                "counter_intro": "The {category} clause must be amended as follows:"
            }
        }
    
    async def generate_negotiation_suggestions(
        self,
        red_flags: List[Dict[str, Any]],
        tone: str = "professional",
        language: Language = Language.ENGLISH,
        tenant_name: str = "[Your Name]",
        landlord_name: str = "[Landlord Name]"
    ) -> List[NegotiationSuggestion]:
        """Generate negotiation messages for red flags"""
        
        suggestions = []
        template = self.templates.get(tone, self.templates["professional"])
        
        for flag in red_flags:
            # Generate counter-clause using Bedrock
            counter_clause = await self._generate_counter_clause(flag)
            
            # Build message
            message = self._build_message(
                flag=flag,
                counter_clause=counter_clause,
                template=template,
                tenant_name=tenant_name,
                landlord_name=landlord_name
            )
            
            suggestion = NegotiationSuggestion(
                flag_id=flag.get('flag_id', ''),
                category=RedFlagCategory(flag.get('category', 'other')),
                original_clause=flag.get('original_text', ''),
                suggested_message=message,
                counter_clause_text=counter_clause,
                reasoning=flag.get('explanation', ''),
                tone=tone
            )
            suggestions.append(suggestion)
        
        # Translate if needed
        if language != Language.ENGLISH:
            suggestions = await self._translate_suggestions(suggestions, language)
        
        return suggestions
    
    async def _generate_counter_clause(self, flag: Dict[str, Any]) -> str:
        """Generate legally sound counter-clause using Bedrock"""
        
        category = flag.get('category', 'other')
        original = flag.get('original_text', '')
        suggestion = flag.get('suggestion', '')
        legal_ref = flag.get('legal_reference', '')
        
        prompt = f"""You are a legal expert drafting rental agreement clauses for Indian tenancy law.
        
        Original problematic clause: {original}
        Issue: {flag.get('explanation', '')}
        Suggested fix: {suggestion}
        Legal reference: {legal_ref}
        
        Draft a precise, legally enforceable replacement clause that:
        1. Addresses the specific issue
        2. Complies with Model Tenancy Act 2021 and state rent control acts
        3. Is fair to both landlord and tenant
        4. Uses clear, unambiguous language
        
        Return ONLY the clause text, no explanations."""
        
        try:
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 500,
                "temperature": 0.2,
                "messages": [{"role": "user", "content": prompt}]
            }
            
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            
            response_body = json.loads(response['body'].read())
            return response_body['content'][0]['text'].strip()
            
        except Exception as e:
            logger.warning(f"Counter-clause generation failed: {e}")
            return flag.get('counter_clause', suggestion)
    
    def _build_message(
        self,
        flag: Dict[str, Any],
        counter_clause: str,
        template: Dict[str, str],
        tenant_name: str,
        landlord_name: str
    ) -> str:
        """Build complete negotiation message"""
        
        category_name = flag.get('category', '').replace('_', ' ').title()
        
        message = template["opening"].format(
            landlord_name=landlord_name,
            tenant_name=tenant_name,
            date="[Date]"
        )
        
        message += f"\n\n{template['counter_intro'].format(category=category_name.lower())}"
        message += f"\n\nCurrent clause: \"{flag.get('original_text', '')[:200]}...\""
        message += f"\n\nProposed replacement:\n\"{counter_clause}\""
        message += f"\n\nReason: {flag.get('explanation', '')}"
        
        message += template["closing"].format(
            tenant_name=tenant_name,
            landlord_name=landlord_name
        )
        
        return message
    
    async def _translate_suggestions(
        self,
        suggestions: List[NegotiationSuggestion],
        target_language: Language
    ) -> List[NegotiationSuggestion]:
        """Translate suggestions to target language"""
        # This would use translation_service
        # For now, return as-is
        return suggestions
    
    async def generate_summary_message(
        self,
        red_flags: List[Dict[str, Any]],
        risk_score: int,
        tone: str = "professional"
    ) -> str:
        """Generate a summary negotiation message for all flags"""
        
        critical_flags = [f for f in red_flags if f.get('severity') in ['high', 'critical']]
        high_flags = [f for f in red_flags if f.get('severity') == 'moderate']
        
        template = self.templates.get(tone, self.templates["professional"])
        
        message = template["opening"].format(
            landlord_name="[Landlord Name]",
            tenant_name="[Your Name]",
            date="[Date]"
        )
        
        message += f"\n\nOverall Risk Assessment: {risk_score}/100"
        
        if critical_flags:
            message += f"\n\nCRITICAL ISSUES ({len(critical_flags)}):"
            for flag in critical_flags:
                message += f"\n- {flag.get('category', '').replace('_', ' ').title()}: {flag.get('explanation', '')[:100]}"
        
        if high_flags:
            message += f"\n\nIMPORTANT ISSUES ({len(high_flags)}):"
            for flag in high_flags:
                message += f"\n- {flag.get('category', '').replace('_', ' ').title()}: {flag.get('explanation', '')[:100]}"
        
        message += "\n\nI've prepared specific counter-clauses for each issue. Would you be available to discuss these?"
        
        message += template["closing"].format(
            tenant_name="[Your Name]",
            landlord_name="[Landlord Name]"
        )
        
        return message


negotiation_service = NegotiationService()