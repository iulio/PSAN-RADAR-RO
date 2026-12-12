"""Official funding opportunity endpoints."""

from fastapi import APIRouter, Query

from funding_opportunities import FundingOpportunitiesResponse, get_active_opportunities

router = APIRouter()

@router.get("/api/v1/funding/opportunities", response_model=FundingOpportunitiesResponse)
async def funding_opportunities(refresh: bool = Query(False, description="Force refresh from the official MIPE portal")) -> FundingOpportunitiesResponse:
    """Read active calls from the official MIPE portal with an explicit cache/freshness state."""
    return await get_active_opportunities(force_refresh=refresh)


