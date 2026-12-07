"""Auth and input-bound tests for the reports API."""

import pytest
from fastapi.testclient import TestClient

from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["incidents", "sources", "export"])
def test_reports_require_authentication(client, path):
    response = client.get(f"/api/v1/reports/{path}")
    assert response.status_code in (401, 403)


@pytest.mark.parametrize(
    "query",
    [
        "incidents?days=0",
        "incidents?days=999999999",
        "sources?limit=-1",
        "sources?limit=101",
    ],
)
def test_reports_reject_out_of_range_input(client, query):
    app.dependency_overrides[get_current_user] = lambda: None
    response = client.get(f"/api/v1/reports/{query}")
    assert response.status_code == 422