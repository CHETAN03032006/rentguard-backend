"""
Benchmark and area comparison routes
"""
from fastapi import APIRouter, HTTPException
from typing import Optional, List, Dict, Any

from services.benchmark_service import benchmark_service
from models.schemas import BenchmarkComparison, BenchmarkQueryRequest

router = APIRouter(prefix="/benchmarks", tags=["Benchmarks"])


@router.get("/{state}", response_model=Dict[str, Any])
async def get_state_benchmarks(state: str, city: Optional[str] = None):
    """Get all benchmarks for a state"""
    benchmarks = await benchmark_service.get_all_benchmarks(state)
    if not benchmarks:
        raise HTTPException(status_code=404, detail=f"No benchmarks found for state: {state}")
    return {"state": state, "city": city, "benchmarks": benchmarks}


@router.get("/{state}/{city}", response_model=Dict[str, Any])
async def get_city_benchmarks(state: str, city: str, property_type: Optional[str] = None):
    """Get benchmarks for a specific city"""
    state_data = await benchmark_service.get_all_benchmarks(state)
    city_data = state_data.get(city.lower())
    if not city_data:
        raise HTTPException(status_code=404, detail=f"No benchmarks for {city}, {state}")
    
    if property_type:
        return {property_type: city_data.get(property_type.upper(), {})}
    return {"state": state, "city": city, "benchmarks": city_data}


@router.post("/compare", response_model=BenchmarkComparison)
async def compare_with_benchmark(request: BenchmarkQueryRequest):
    """Compare user's rental terms with area benchmarks"""
    # This would extract rent/deposit from user's agreement
    # For now, return benchmark data
    benchmarks = await benchmark_service.get_all_benchmarks(request.state)
    city_data = benchmarks.get(request.city.lower()) if request.city else None
    
    if not city_data:
        # Use state average
        city_data = benchmark_service._get_state_average(request.state)
    
    prop_data = city_data.get(request.property_type, city_data.get("1BHK", {}))
    
    return BenchmarkComparison(
        state=request.state,
        city=request.city,
        property_type=request.property_type,
        user_rent=None,
        user_deposit_months=None,
        benchmark_avg_rent=prop_data.get("avg_rent", 0),
        benchmark_max_deposit_months=prop_data.get("max_deposit_months", 3),
        benchmark_notice_period_days=prop_data.get("notice_days", 30),
        rent_difference_percent=None,
        deposit_compliant=True,
        issues=[],
        recommendation="Provide your rent and deposit details for comparison"
    )


@router.get("/", response_model=List[str])
async def list_states():
    """List all states with benchmark data"""
    return list(benchmark_service.benchmarks.keys())