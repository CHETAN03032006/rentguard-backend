"""
Legal RAG Service for local law compliance checking
"""
import json
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

from config import get_settings
from utils.aws_clients import bedrock, s3
from models.schemas import LegalCompliance

logger = logging.getLogger(__name__)
settings = get_settings()


class LegalRAGService:
    def __init__(self):
        self.bedrock_client = bedrock()
        self.model_id = settings.BEDROCK_MODEL_ID
        self.legal_documents = self._load_legal_documents()
        self.state_acts = self._load_state_acts()
    
    def _load_legal_documents(self) -> Dict[str, str]:
        """Load legal act texts from data directory"""
        documents = {}
        data_dir = Path(__file__).parent.parent / "data" / "legal_acts"
        
        if data_dir.exists():
            for file in data_dir.glob("*.txt"):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        documents[file.stem] = f.read()
                except Exception as e:
                    logger.warning(f"Failed to load {file}: {e}")
        
        # Default documents if files not found
        if not documents:
            documents = self._get_default_documents()
        
        return documents
    
    def _get_default_documents(self) -> Dict[str, str]:
        """Default legal document summaries"""
        return {
            "model_tenancy_act": """
            Model Tenancy Act, 2021 - Key Provisions:
            Section 4: Rent agreement must be in writing
            Section 5: Security deposit max 2 months (residential), 6 months (commercial)
            Section 6: Rent revision - mutual agreement required
            Section 10: Tenancy duration - minimum 11 months for residential
            Section 11: Termination notice - 30 days for monthly tenancy
            Section 12: Security deposit refund within 15 days of vacating
            Section 14: Landlord entry - 24 hours notice required except emergency
            Section 15: Maintenance - structural repairs by landlord, minor by tenant
            Section 16: Eviction only on specified grounds
            Section 17: Subletting - requires landlord consent
            Section 21: Dispute resolution through Rent Authority
            """,
            "karnataka_rent_act": """
            Karnataka Rent Control Act, 1999 - Key Provisions:
            Section 4: Standard rent determination
            Section 5: Fair rent fixation
            Section 6: Prohibition of premium/premium-like charges
            Section 7: Security deposit limits
            Section 8: Unlawful eviction prohibited
            Section 9: Landlord's right to recover possession on specific grounds
            Section 10: Tenant's right to deposit rent in court
            Section 11: Maintenance and amenities
            Section 12: Rent receipt mandatory
            """,
            "maharashtra_rent_act": """
            Maharashtra Rent Control Act, 1999 - Key Provisions:
            Section 6: Standard rent and permitted increases
            Section 7: Security deposit restrictions
            Section 8: Landlord's duty to maintain
            Section 9: Tenant's right to repair and deduct
            Section 10: Eviction only on specific grounds
            Section 11: Notice periods for termination
            Section 12: Subletting restrictions
            Section 13: Rent receipt and agreement registration
            Section 14: Unlawful eviction penalties
            """,
            "delhi_rent_act": """
            Delhi Rent Control Act, 1958 - Key Provisions:
            Section 6: Standard rent
            Section 7: Permitted increases
            Section 8: Security deposit
            Section 9: Landlord's repair obligations
            Section 10: Eviction grounds
            Section 11: Notice requirements
            Section 14: Subletting
            Section 15: Rent receipt
            """
        }
    
    def _load_state_acts(self) -> Dict[str, List[str]]:
        """Map states to applicable acts"""
        return {
            "karnataka": ["model_tenancy_act", "karnataka_rent_act"],
            "maharashtra": ["model_tenancy_act", "maharashtra_rent_act"],
            "delhi": ["model_tenancy_act", "delhi_rent_act"],
            "tamil nadu": ["model_tenancy_act", "tamil_nadu_rent_act"],
            "telangana": ["model_tenancy_act", "telangana_rent_act"],
            "gujarat": ["model_tenancy_act", "gujarat_rent_act"],
            "west bengal": ["model_tenancy_act", "west_bengal_rent_act"],
            "india": ["model_tenancy_act"]  # Default
        }
    
    async def check_compliance(
        self,
        text: str,
        location: str = "india"
    ) -> LegalCompliance:
        """Check agreement compliance with local laws"""
        
        # Get applicable acts for location
        state = location.lower().split(',')[0].strip()
        acts = self.state_acts.get(state, ["model_tenancy_act"])
        
        # Prepare context from relevant acts
        legal_context = "\n\n".join([
            self.legal_documents.get(act, "") for act in acts
        ])
        
        # Use Bedrock to check compliance
        compliance_result = await self._analyze_compliance(text, legal_context, acts)
        
        return LegalCompliance(
            state=state.title(),
            applicable_acts=acts,
            compliance_checks=compliance_result.get('checks', {}),
            violations=compliance_result.get('violations', []),
            references=compliance_result.get('references', [])
        )
    
    async def _analyze_compliance(
        self,
        agreement_text: str,
        legal_context: str,
        acts: List[str]
    ) -> Dict[str, Any]:
        """Use Bedrock to analyze compliance"""
        
        prompt = f"""You are a legal expert on Indian tenancy laws. 
        Analyze this rental agreement for compliance with the following laws:

APPLICABLE LAWS:
{legal_context}

AGREEMENT TEXT:
{agreement_text[:12000]}

Check compliance for these specific requirements:
1. Security deposit limit (max 2-3 months rent)
2. Written agreement requirement
3. Rent revision - mutual consent required
4. Notice period for termination (min 30 days)
5. Security deposit refund timeline (15-30 days)
6. Landlord entry notice (24 hours)
7. Maintenance responsibilities (structural vs minor)
8. Eviction only on valid grounds
9. Subletting consent requirements
10. Rent receipt issuance
11. Agreement registration (if >11 months)
12. Dispute resolution mechanism

Return JSON:
{{
    "checks": {{
        "max_deposit_compliant": true/false,
        "written_agreement": true/false,
        "mutual_rent_revision": true/false,
        "notice_period_30_days": true/false,
        "deposit_refund_timeline": true/false,
        "entry_notice_24_hours": true/false,
        "maintenance_responsibilities": true/false,
        "eviction_valid_grounds": true/false,
        "subletting_consent": true/false,
        "rent_receipt": true/false,
        "registration_compliant": true/false,
        "dispute_resolution": true/false
    }},
    "violations": [
        {{
            "requirement": "requirement name",
            "violation": "description of violation",
            "law_reference": "Act and section",
            "severity": "low|moderate|high|critical"
        }}
    ],
    "references": ["list of specific law sections cited"]
}}"""
        
        try:
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 3000,
                "temperature": 0.1,
                "messages": [{"role": "user", "content": prompt}]
            }
            
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            
            response_body = json.loads(response['body'].read())
            result_text = response_body['content'][0]['text']
            
            # Extract JSON
            json_str = self._extract_json(result_text)
            return json.loads(json_str)
            
        except Exception as e:
            logger.error(f"Compliance analysis failed: {e}")
            return self._default_compliance()
    
    def _default_compliance(self) -> Dict[str, Any]:
        """Default compliance result"""
        return {
            "checks": {
                "max_deposit_compliant": False,
                "written_agreement": True,
                "mutual_rent_revision": False,
                "notice_period_30_days": False,
                "deposit_refund_timeline": False,
                "entry_notice_24_hours": False,
                "maintenance_responsibilities": False,
                "eviction_valid_grounds": False,
                "subletting_consent": False,
                "rent_receipt": False,
                "registration_compliant": False,
                "dispute_resolution": False
            },
            "violations": [],
            "references": []
        }
    
    def _extract_json(self, text: str) -> str:
        """Extract JSON from response"""
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1:
            return text[start:end+1]
        return "{}"
    
    async def get_legal_references(self, state: str) -> Dict[str, Any]:
        """Get legal references for a state"""
        acts = self.state_acts.get(state.lower(), ["model_tenancy_act"])
        
        return {
            "state": state,
            "applicable_acts": acts,
            "key_sections": {
                act: self._extract_key_sections(self.legal_documents.get(act, ""))
                for act in acts
            }
        }
    
    def _extract_key_sections(self, text: str) -> List[str]:
        """Extract section references from legal text"""
        import re
        sections = re.findall(r'Section\s+\d+[A-Z]?', text)
        return list(set(sections))[:10]


legal_rag_service = LegalRAGService()