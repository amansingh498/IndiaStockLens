from typing import Any

import httpx


class ODataClient:
    """Async OData v4 REST client for querying enterprise CDS/OData services."""

    def __init__(self, base_url: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @staticmethod
    def build_query_params(
        *,
        filter_expr: str | None = None,
        select: str | None = None,
        top: int | None = None,
        orderby: str | None = None,
    ) -> dict[str, str]:
        """Build standard OData v4 system query options."""
        params: dict[str, str] = {}
        if filter_expr:
            params["$filter"] = filter_expr
        if select:
            params["$select"] = select
        if top is not None:
            params["$top"] = str(top)
        if orderby:
            params["$orderby"] = orderby
        return params

    async def fetch_entity_set(
        self,
        entity_set: str,
        *,
        filter_expr: str | None = None,
        select: str | None = None,
        top: int = 20,
        orderby: str | None = None,
    ) -> dict[str, Any]:
        """Fetch records from an OData v4 entity set."""
        cleaned_entity = entity_set.strip().lstrip("/")
        if not cleaned_entity:
            raise ValueError("Entity set name is required.")

        url = f"{self.base_url}/{cleaned_entity}"
        params = self.build_query_params(
            filter_expr=filter_expr,
            select=select,
            top=top,
            orderby=orderby,
        )
        headers = {"Accept": "application/json"}

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()

        records = payload.get("value", []) if isinstance(payload, dict) else []
        return {
            "entity_set": cleaned_entity,
            "context": payload.get("@odata.context") if isinstance(payload, dict) else None,
            "count": len(records),
            "records": records,
        }
