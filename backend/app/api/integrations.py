from typing import Any

from fastapi import APIRouter, HTTPException, Query
import httpx

from app.config import get_settings
from app.integrations.odata_client import ODataClient

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/odata/{entity_set}")
async def query_odata_entity_set(
    entity_set: str,
    filter_expr: str | None = Query(default=None, alias="filter"),
    select: str | None = Query(default=None),
    top: int = Query(default=10, ge=1, le=100),
    orderby: str | None = Query(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    client = ODataClient(base_url=settings.odata_service_url)
    try:
        return await client.fetch_entity_set(
            entity_set,
            filter_expr=filter_expr,
            select=select,
            top=top,
            orderby=orderby,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail=f"OData service error: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OData request failed: {exc}") from exc
