from copy import deepcopy

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.dependencies import get_current_admin
from app.database.base import Base
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.venues import router as venues_router
from app.modules.venues.models import VenueTemplate, VenueTemplateVersion


def valid_document(key: str) -> dict:
    return {
        "schema_version": "1.0",
        "metadata": {
            "key": key,
            "name": "API Test Arena",
            "category": "sports",
            "sport": "basketball",
            "description": "Synthetic document for API lifecycle tests",
        },
        "canvas_width": 1200,
        "canvas_height": 900,
        "surfaces": [
            {
                "id": "court",
                "name": "Court",
                "order": 0,
                "geometry": {
                    "shape": "rectangle",
                    "center": {"x": 0.5, "y": 0.5},
                    "width": 0.3,
                    "height": 0.2,
                },
            }
        ],
        "sectors": [
            {
                "id": "east",
                "code": "E",
                "name": "East",
                "order": 0,
                "surface_id": "court",
                "geometry": {
                    "shape": "polygon",
                    "points": [
                        {"x": 0.65, "y": 0.3},
                        {"x": 0.95, "y": 0.3},
                        {"x": 0.95, "y": 0.7},
                    ],
                },
                "rows": [
                    {
                        "id": "east-row-a",
                        "label": "A",
                        "order": 0,
                        "geometry": {
                            "shape": "polyline",
                            "points": [
                                {"x": 0.7, "y": 0.4},
                                {"x": 0.9, "y": 0.4},
                            ],
                        },
                        "seats": [
                            {
                                "id": "east-a-1",
                                "number": 1,
                                "order": 0,
                                "position": {"x": 0.75, "y": 0.4},
                                "orientation_deg": 90,
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.fixture
def versioned_template_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            Admin.__table__,
            VenueTemplate.__table__,
            VenueTemplateVersion.__table__,
        ],
    )
    db = Session(engine, expire_on_commit=False)
    admin = Admin(
        email="version-api@example.test",
        hashed_password="not-a-real-password",
    )
    db.add(admin)
    db.commit()

    app = FastAPI()
    app.include_router(venues_router.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_admin] = lambda: admin

    try:
        with TestClient(app) as client:
            yield client, admin.id
    finally:
        app.dependency_overrides.clear()
        db.close()
        engine.dispose()


def test_versioned_template_api_exposes_authenticated_lifecycle(
    versioned_template_client,
):
    client, admin_id = versioned_template_client
    template_response = client.post(
        "/venues/templates/versioned",
        json={"key": "api-test-arena"},
    )

    assert template_response.status_code == 201
    template = template_response.json()
    assert template["key"] == "api-test-arena"
    assert template["latest_version"] is None
    duplicate_identity = client.post(
        "/venues/templates/versioned",
        json={"key": "api-test-arena"},
    )
    assert duplicate_identity.status_code == 409

    document = valid_document("api-test-arena")
    draft_response = client.post(
        f"/venues/templates/versioned/{template['id']}/versions",
        json={"schema_version": "1.0", "document": document},
    )

    assert draft_response.status_code == 201
    draft = draft_response.json()
    assert draft["status"] == "DRAFT"
    assert draft["created_by_admin_id"] == admin_id

    changed_document = deepcopy(document)
    changed_document["metadata"]["name"] = "Updated API Test Arena"
    update_response = client.put(
        f"/venues/templates/versioned/{template['id']}/versions/{draft['id']}",
        json={"schema_version": "1.0", "document": changed_document},
    )
    assert update_response.status_code == 200
    assert update_response.json()["document"]["metadata"]["name"] == (
        "Updated API Test Arena"
    )

    history_response = client.get(
        f"/venues/templates/versioned/{template['id']}/versions"
    )
    assert history_response.status_code == 200
    assert [version["version_number"] for version in history_response.json()] == [1]
    assert "document" not in history_response.json()[0]

    validation_response = client.post(
        f"/venues/templates/versioned/{template['id']}/versions/{draft['id']}/validate"
    )
    assert validation_response.status_code == 200
    assert validation_response.json()["status"] == "VALIDATED"

    publish_response = client.post(
        f"/venues/templates/versioned/{template['id']}/versions/{draft['id']}/publish"
    )
    assert publish_response.status_code == 200
    assert publish_response.json()["status"] == "PUBLISHED"

    latest = client.get("/venues/templates/versioned").json()[0]["latest_version"]
    assert latest["status"] == "PUBLISHED"
    assert latest["version_number"] == 1

    retire_response = client.post(
        f"/venues/templates/versioned/{template['id']}/versions/{draft['id']}/retire"
    )
    assert retire_response.status_code == 200
    assert retire_response.json()["status"] == "RETIRED"


def test_versioned_template_api_returns_conflict_for_invalid_transition(
    versioned_template_client,
):
    client, _admin_id = versioned_template_client
    template = client.post(
        "/venues/templates/versioned",
        json={"key": "transition-test-arena"},
    ).json()
    draft = client.post(
        f"/venues/templates/versioned/{template['id']}/versions",
        json={
            "schema_version": "1.0",
            "document": valid_document("transition-test-arena"),
        },
    ).json()

    response = client.post(
        f"/venues/templates/versioned/{template['id']}/versions/{draft['id']}/publish"
    )

    assert response.status_code == 409
    assert "VALIDATED" in response.json()["detail"]
