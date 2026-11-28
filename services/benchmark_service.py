"""
Benchmark Service for rent/deposit comparisons
"""
import logging
from typing import Dict, Any, List, Optional
from pathlib import Path
import json

from config import get_settings
from utils.aws_clients import sagemaker
from models.schemas import BenchmarkComparison
from models.database import db_manager

logger = logging.getLogger(__name__)
settings = get_settings()


class BenchmarkService:
    def __init__(self):
        self.sagemaker_client = sagemaker()
        self.endpoint_name = settings.SAGEMAKER_ENDPOINT_NAME
        self.benchmarks = self._load_benchmarks()
    
    def _load_benchmarks(self) -> Dict[str, Any]:
        """Load benchmarks from JSON file"""
        benchmarks_file = Path(__file__).parent.parent / "data" / "benchmarks.json"
        
        if benchmarks_file.exists():
            try:
                with open(benchmarks_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load benchmarks: {e}")
        
        # Default benchmarks for major Indian cities
        return {
            "karnataka": {
                "bangalore": {
                    "1BHK": {"avg_rent": 18000, "max_deposit_months": 3, "notice_days": 30},
                    "2BHK": {"avg_rent": 28000, "max_deposit_months": 3, "notice_days": 30},
                    "3BHK": {"avg_rent": 40000, "max_deposit_months": 3, "notice_days": 30},
                    "PG": {"avg_rent": 12000, "max_deposit_months": 2, "notice_days": 15}
                },
                "mysore": {
                    "1BHK": {"avg_rent": 10000, "max_deposit_months": 3, "notice_days": 30},
                    "2BHK": {"avg_rent": 15000, "max_deposit_months": 3, "notice_days": 30},
                    "PG": {"avg_rent": 8000, "max_deposit_months": 2, "notice_days": 15}
                }
            },
            "maharashtra": {
                "mumbai": {
                    "1BHK": {"avg_rent": 35000, "max_deposit_months": 2, "notice_days": 30},
                    "2BHK": {"avg_rent": 60000, "max_deposit_months": 2, "notice_days": 30},
                    "3BHK": {"avg_rent": 90000, "max_deposit_months": 2, "notice_days": 30},
                    "PG": {"avg_rent": 18000, "max_deposit_months": 1, "notice_days": 15}
                },
                "pune": {
                    "1BHK": {"avg_rent": 15000, "max_deposit_months": 3, "notice_days": 30},
                    "2BHK": {"avg_rent": 22000, "max_deposit_months": 3, "notice_days": 30},
                    "PG": {"avg_rent": 10000, "max_deposit_months": 2, "notice_days": 15}
                }
            },
            "delhi": {
                "delhi": {
                    "1BHK": {"avg_rent": 20000, "max_deposit_months": 2, "notice_days": 30},
                    "2BHK": {"avg_rent": 35000, "max_deposit_months": 2, "notice_days": 30},
                    "3BHK": {"avg_rent": 50000, "max_deposit_months": 2, "notice_days": 30},
                    "PG": {"avg_rent": 12000, "max_deposit_months": 1, "notice_days": 15}
                },
                "gurgaon": {
                    "1BHK": {"avg_rent": 22000, "max_deposit_months": 2, "notice_days": 30},
                    "2BHK": {"avg_rent": 38000, "max_deposit_months": 2, "notice_days": 30},
                    "PG": {"avg_rent": 14000, "max_deposit_months": 1, "notice_days": 15}
                }
            },
            "tamil nadu": {
                "chennai": {
                    "1BHK": {"avg_rent": 14000, "max_deposit_months": 3, "notice_days": 30},
                    "2BHK": {"avg_rent": 22000, "max_deposit_months": 3, "notice_days": 30},
                    "PG": {"avg_rent": 9000, "max_deposit_months": 2, "notice_days": 15}
                }
            },
            "telangana": {
                "hyderabad": {
                    "1BHK": {"avg_rent": 16000, "max_deposit_months": 2, "notice_days": 30},
                    "2BHK": {"avg_rent": 25000, "max_deposit_months": 2, "notice_days": 30},
                    "PG": {"avg_rent": 10000, "max_deposit_months": 1, "notice_days": 15}
                }
            }
        }
    
    async def compare_with_benchmark(
        self,
        text: str,
        location: str = "india",
        rent_amount: Optional[float] = None,
        deposit_months: Optional[int] = None
    ) -> BenchmarkComparison:
        """Compare agreement terms with area benchmarks"""
        
        # Extract rent and deposit from text if not provided
        if rent_amount is None:
            rent_amount = self._extract_rent(text)
        if deposit_months is None:
            deposit_months = self._extract_deposit_months(text)
        
        # Parse location
        state, city = self._parse_location(location)
        
        # Get benchmark data
        benchmark_data = self._get_benchmark_data(state, city)
        
        if not benchmark_data:
            # Use state average
            benchmark_data = self._get_state_average(state)
        
        # Determine property type from text
        property_type = self._detect_property_type(text)
        bench = benchmark_data.get(property_type, benchmark_data.get("1BHK", {}))
        
        # Compare
        issues = []
        recommendation = "Terms appear reasonable"
        
        if rent_amount and bench.get("avg_rent"):
            diff_pct = ((rent_amount - bench["avg_rent"]) / bench["avg_rent"]) * 100
            if diff_pct > 20:
                issues.append(f"Rent is {diff_pct:.0f}% above area average")
                recommendation = "Negotiate rent closer to area average"
            elif diff_pct < -20:
                issues.append(f"Rent is {abs(diff_pct):.0f}% below area average (good deal)")
        
        deposit_compliant = True
        if deposit_months and bench.get("max_deposit_months"):
            if deposit_months > bench["max_deposit_months"]:
                issues.append(f"Security deposit ({deposit_months} months) exceeds recommended max ({bench['max_deposit_months']} months)")
                deposit_compliant = False
                recommendation = "Request deposit reduction to legal maximum"
        
        return BenchmarkComparison(
            state=state.title(),
            city=city.title() if city else None,
            property_type=property_type,
            user_rent=rent_amount,
            user_deposit_months=deposit_months,
            benchmark_avg_rent=bench.get("avg_rent", 0),
            benchmark_max_deposit_months=bench.get("max_deposit_months", 3),
            benchmark_notice_period_days=bench.get("notice_days", 30),
            rent_difference_percent=diff_pct if rent_amount and bench.get("avg_rent") else None,
            deposit_compliant=deposit_compliant,
            issues=issues,
            recommendation=recommendation
        )
    
    def _extract_rent(self, text: str) -> Optional[float]:
        """Extract rent amount from text"""
        import re
        patterns = [
            r'rent\s*(?:of|:)?\s*(?:rs\.?|₹)?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
            r'monthly\s*(?:rent|payment)\s*(?:of|:)?\s*(?:rs\.?|₹)?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
            r'(?:rs\.?|₹)\s*(\d+(?:,\d{3})*(?:\.\d{2})?)\s*(?:per\s*month|monthly|/month)',
        ]
        
        text_lower = text.lower()
        for pattern in patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            if matches:
                # Take the most reasonable value (typically monthly rent)
                for match in matches:
                    try:
                        val = float(match.replace(',', ''))
                        if 1000 <= val <= 500000:  # Reasonable rent range
                            return val
                    except:
                        continue
        return None
    
    def _extract_deposit_months(self, text: str) -> Optional[int]:
        """Extract security deposit in months"""
        import re
        patterns = [
            r'security\s*deposit\s*(?:of|:)?\s*(\d+)\s*months?',
            r'deposit\s*(?:of|:)?\s*(\d+)\s*months?',
            r'(\d+)\s*months?\s*(?:rent|as\s*deposit|security)',
        ]
        
        text_lower = text.lower()
        for pattern in patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            if matches:
                try:
                    return int(matches[0])
                except:
                    continue
        return None
    
    def _parse_location(self, location: str) -> tuple:
        """Parse location into state and city"""
        parts = [p.strip().lower() for p in location.split(',')]
        if len(parts) >= 2:
            return parts[1], parts[0]  # city, state
        elif len(parts) == 1:
            # Check if it's a known city
            city = parts[0]
            for state, cities in self.benchmarks.items():
                if city in cities:
                    return state, city
            return "india", city
        return "india", None
    
    def _get_benchmark_data(self, state: str, city: Optional[str]) -> Optional[Dict]:
        """Get benchmark for state/city"""
        state_data = self.benchmarks.get(state.lower(), {})
        if city:
            return state_data.get(city.lower())
        return None
    
    def _get_state_average(self, state: str) -> Dict:
        """Get average benchmarks for state"""
        state_data = self.benchmarks.get(state.lower(), {})
        if not state_data:
            return {}
        
        # Average across cities
        prop_types = ["1BHK", "2BHK", "3BHK", "PG"]
        avg = {}
        for prop in prop_types:
            rents = [c.get(prop, {}).get("avg_rent", 0) for c in state_data.values() if prop in c]
            deposits = [c.get(prop, {}).get("max_deposit_months", 3) for c in state_data.values() if prop in c]
            notices = [c.get(prop, {}).get("notice_days", 30) for c in state_data.values() if prop in c]
            
            if rents:
                avg[prop] = {
                    "avg_rent": sum(rents) / len(rents),
                    "max_deposit_months": max(deposits) if deposits else 3,
                    "notice_days": max(notices) if notices else 30
                }
        return avg
    
    def _detect_property_type(self, text: str) -> str:
        """Detect property type from text"""
        text_lower = text.lower()
        if any(kw in text_lower for kw in ['pg', 'paying guest', 'hostel', 'room']):
            return "PG"
        elif '3bhk' in text_lower or '3 bhk' in text_lower:
            return "3BHK"
        elif '2bhk' in text_lower or '2 bhk' in text_lower:
            return "2BHK"
        return "1BHK"
    
    async def get_all_benchmarks(self, state: str) -> Dict[str, Any]:
        """Get all benchmarks for a state"""
        return self.benchmarks.get(state.lower(), {})


benchmark_service = BenchmarkService()