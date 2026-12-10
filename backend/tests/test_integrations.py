from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.integrations.odata_client import ODataClient
from app.main import app


client = TestClient(app)


def test_odata_build_query_params() -> None:
    params = ODataClient.build_query_params(
        filter_expr="Country eq 'India'",
        select="CustomerID,CompanyName",
        top=5,
        orderby="CompanyName asc",
    )
    assert params == {
        "$filter": "Country eq 'India'",
        "$select": "CustomerID,CompanyName",
        "$top": "5",
        "$orderby": "CompanyName asc",
    }


def test_odata_endpoint_returns_normalized_records() -> None:
    mock_payload = {
        "entity_set": "Products",
        "context": "https://services.odata.org/V4/Northwind/Northwind.svc/$metadata#Products",
        "count": 1,
        "records": [{"ProductID": 1, "ProductName": "Chai"}],
    }
    with patch("app.api.integrations.ODataClient.fetch_entity_set", new=AsyncMock(return_value=mock_payload)):
        response = client.get("/integrations/odata/Products?top=1")

    assert response.status_code == 200
    data = response.json()
    assert data["entity_set"] == "Products"
    assert data["count"] == 1
    assert data["records"][0]["ProductName"] == "Chai"
