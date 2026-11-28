"""
Side-by-side Comparison Service
"""
import logging
from typing import List, Dict, Any, Optional
from difflib import SequenceMatcher

from config import get_settings
from utils.aws_clients import bedrock
from models.schemas import ComparisonResult
from models.database import db_manager

logger = logging.getLogger(__name__)
settings = get_settings()


class ComparisonService:
    def __init__(self):
        self.bedrock_client = bedrock()
        self.model_id = settings.BEDROCK_MODEL_ID
    
    async def compare_documents(
        self,
        document_a_id: str,
        document_b_id: str,
        comparison_type: str = "side_by_side"
    ) -> ComparisonResult:
        """Compare two analyzed documents"""
        
        # Get analyses
        analysis_a = await db_manager.get_analysis(document_a_id)
        analysis_b = await db_manager.get_analysis(document_b_id)
        
        if not analysis_a or not analysis_b:
            raise ValueError("One or both analyses not found")
        
        # Get document info
        doc_a = await db_manager.get_document(document_a_id)
        doc_b = await db_manager.get_document(document_b_id)
        
        # Build comparison
        if comparison_type == "side_by_side":
            return await self._side_by_side_comparison(analysis_a, analysis_b, doc_a, doc_b)
        elif comparison_type == "diff":
            return await self._diff_comparison(analysis_a, analysis_b, doc_a, doc_b)
        else:
            return await self._summary_comparison(analysis_a, analysis_b, doc_a, doc_b)
    
    async def _side_by_side_comparison(
        self,
        analysis_a: Any,
        analysis_b: Any,
        doc_a: Any,
        doc_b: Any
    ) -> ComparisonResult:
        """Detailed side-by-side comparison"""
        
        # Compare risk scores
        risk_a = analysis_a.risk_score
        risk_b = analysis_b.risk_score
        
        # Compare red flags by category
        flags_a = {f['category']: f for f in analysis_a.red_flags}
        flags_b = {f['category']: f for f in analysis_b.red_flags}
        
        all_categories = set(flags_a.keys()) | set(flags_b.keys())
        
        differences = []
        side_by_side = []
        
        for category in all_categories:
            flag_a = flags_a.get(category)
            flag_b = flags_b.get(category)
            
            if flag_a and flag_b:
                # Both have this category - compare severity
                sev_a = flag_a.get('severity', 'low')
                sev_b = flag_b.get('severity', 'low')
                
                severity_order = {'low': 1, 'moderate': 2, 'high': 3, 'critical': 4}
                
                if severity_order[sev_a] > severity_order[sev_b]:
                    differences.append({
                        'category': category,
                        'document_a': f"{sev_a} severity",
                        'document_b': f"{sev_b} severity",
                        'winner': 'document_b'
                    })
                elif severity_order[sev_b] > severity_order[sev_a]:
                    differences.append({
                        'category': category,
                        'document_a': f"{sev_a} severity",
                        'document_b': f"{sev_b} severity",
                        'winner': 'document_a'
                    })
                
                side_by_side.append({
                    'category': category,
                    'document_a': {
                        'severity': sev_a,
                        'text': flag_a.get('original_text', '')[:150],
                        'suggestion': flag_a.get('suggestion', '')
                    },
                    'document_b': {
                        'severity': sev_b,
                        'text': flag_b.get('original_text', '')[:150],
                        'suggestion': flag_b.get('suggestion', '')
                    }
                })
                
            elif flag_a:
                differences.append({
                    'category': category,
                    'document_a': f"Present ({flag_a.get('severity')})",
                    'document_b': "Not found",
                    'winner': 'document_b'
                })
                side_by_side.append({
                    'category': category,
                    'document_a': {
                        'severity': flag_a.get('severity'),
                        'text': flag_a.get('original_text', '')[:150]
                    },
                    'document_b': None
                })
                
            else:
                differences.append({
                    'category': category,
                    'document_a': "Not found",
                    'document_b': f"Present ({flag_b.get('severity')})",
                    'winner': 'document_a'
                })
                side_by_side.append({
                    'category': category,
                    'document_a': None,
                    'document_b': {
                        'severity': flag_b.get('severity'),
                        'text': flag_b.get('original_text', '')[:150]
                    }
                })
        
        # Compare missing clauses
        missing_a = set(analysis_a.missing_clauses)
        missing_b = set(analysis_b.missing_clauses)
        
        for clause in missing_a - missing_b:
            differences.append({
                'category': 'missing_clause',
                'clause': clause,
                'document_a': 'Missing',
                'document_b': 'Present',
                'winner': 'document_b'
            })
        
        for clause in missing_b - missing_a:
            differences.append({
                'category': 'missing_clause',
                'clause': clause,
                'document_a': 'Present',
                'document_b': 'Missing',
                'winner': 'document_a'
            })
        
        # Determine better document
        better = self._determine_better_document(risk_a, risk_b, differences)
        
        # Generate recommendation
        recommendation = await self._generate_recommendation(
            risk_a, risk_b, differences, better
        )
        
        return ComparisonResult(
            document_a_id=document_a_id,
            document_b_id=document_b_id,
            document_a_filename=doc_a.filename if doc_a else "Unknown",
            document_b_filename=doc_b.filename if doc_b else "Unknown",
            risk_score_a=risk_a,
            risk_score_b=risk_b,
            better_document=better,
            differences=differences,
            side_by_side=side_by_side,
            recommendation=recommendation
        )
    
    def _determine_better_document(
        self,
        risk_a: int,
        risk_b: int,
        differences: List[Dict]
    ) -> str:
        """Determine which document is better"""
        
        # Lower risk score is better
        if risk_a < risk_b - 10:
            return "document_a"
        elif risk_b < risk_a - 10:
            return "document_b"
        
        # Close scores - count critical differences
        a_wins = sum(1 for d in differences if d.get('winner') == 'document_a')
        b_wins = sum(1 for d in differences if d.get('winner') == 'document_b')
        
        if a_wins > b_wins:
            return "document_a"
        elif b_wins > a_wins:
            return "document_b"
        
        return "document_a" if risk_a <= risk_b else "document_b"
    
    async def _generate_recommendation(
        self,
        risk_a: int,
        risk_b: int,
        differences: List[Dict],
        better: str
    ) -> str:
        """Generate AI recommendation"""
        
        try:
            prompt = f"""Compare two rental agreements and give a concise recommendation:

Document A: Risk score {risk_a}/100
Document B: Risk score {risk_b}/100
Better document: {better}

Key differences:
{json.dumps(differences[:10], indent=2)}

Provide a 2-3 sentence recommendation for which agreement to choose and why."""
            
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 300,
                "temperature": 0.3,
                "messages": [{"role": "user", "content": prompt}]
            }
            
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            
            response_body = json.loads(response['body'].read())
            return response_body['content'][0]['text'].strip()
            
        except Exception as e:
            logger.warning(f"Recommendation generation failed: {e}")
            return f"Document {better.replace('document_', '').upper()} is recommended with lower risk score ({risk_a if better == 'document_a' else risk_b}/100)."
    
    async def _diff_comparison(self, *args) -> ComparisonResult:
        """Text diff comparison - simplified"""
        return await self._side_by_side_comparison(*args)
    
    async def _summary_comparison(self, *args) -> ComparisonResult:
        """Summary comparison - simplified"""
        return await self._side_by_side_comparison(*args)
    
    async def compare_with_baseline(
        self,
        document_id: str,
        baseline_type: str = "fair_agreement"
    ) -> ComparisonResult:
        """Compare document with a fair agreement baseline"""
        # This would compare against a standard fair agreement template
        # For now, return basic comparison
        analysis = await db_manager.get_analysis(document_id)
        doc = await db_manager.get_document(document_id)
        
        # Create a synthetic "fair" baseline
        fair_baseline = self._create_fair_baseline(analysis)
        
        return ComparisonResult(
            document_a_id=document_id,
            document_b_id="fair_baseline",
            document_a_filename=doc.filename if doc else "Unknown",
            document_b_filename="Fair Agreement Baseline",
            risk_score_a=analysis.risk_score,
            risk_score_b=15,  # Fair baseline has low risk
            better_document="document_b",
            differences=[{
                'category': 'overall',
                'document_a': f'Risk score: {analysis.risk_score}',
                'document_b': 'Risk score: 15 (fair baseline)',
                'winner': 'document_b'
            }],
            side_by_side=[],
            recommendation="The fair agreement baseline has significantly better terms. Consider negotiating towards these standards."
        )
    
    def _create_fair_baseline(self, analysis: Any) -> Dict:
        """Create a fair agreement baseline for comparison"""
        return {
            'risk_score': 15,
            'red_flags': [],
            'missing_clauses': []
        }


comparison_service = ComparisonService()