from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.modules.admins.models import Admin
from app.modules.venues.models import VenueTemplate, VenueTemplateVersion
from app.modules.venues.template_versioning import (
    TemplateIdentityConflictError,
    TemplateVersionConflictError,
    TemplateVersionStateError,
    TemplateVersionStatus,
    create_next_template_version,
    create_template_identity,
    create_template_version,
    delete_template_version,
    get_template,
    get_template_by_key,
    get_template_version,
    list_template_versions,
    list_templates,
    publish_template_version,
    retire_template_version,
    update_draft_template_version,
    validate_template_version,
)


def valid_document(key: str = "test-arena-template") -> dict:
    return {
        "schema_version": "1.0",
        "metadata": {
            "key": key,
            "name": "Test Arena",
            "category": "sports",
            "sport": "basketball",
            "description": "Synthetic venue for version-service tests",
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
                "id": "sector-east",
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
def versioning_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(
        engine,
        tables=[
            Admin.__table__,
            VenueTemplate.__table__,
            VenueTemplateVersion.__table__,
        ],
    )
    db = Session(engine, expire_on_commit=False)
    admin = Admin(email="versions@example.test", hashed_password="not-a-real-password")
    db.add(admin)
    db.commit()

    yield db, admin

    db.close()
    engine.dispose()


def make_template_and_v1(db: Session, admin_id: int):
    template = create_template_identity(db, "test-arena-template")
    version = create_template_version(
        db,
        template.id,
        1,
        "1.0",
        valid_document(),
        created_by_admin_id=admin_id,
    )
    return template, version


def test_create_template_and_first_version(versioning_db):
    db, admin = versioning_db

    template, version = make_template_and_v1(db, admin.id)

    assert template.key == "test-arena-template"
    assert version.version_number == 1
    assert version.status == TemplateVersionStatus.DRAFT.value
    assert version.created_by_admin_id == admin.id
    assert version.created_at is not None
    assert version.published_at is None


def test_create_second_version_preserves_published_first_version(versioning_db):
    db, admin = versioning_db
    template, first = make_template_and_v1(db, admin.id)
    validate_template_version(db, first.id)
    publish_template_version(db, first.id)
    original_document = deepcopy(first.document)

    second = create_next_template_version(
        db,
        template.id,
        "1.0",
        valid_document(),
        created_by_admin_id=admin.id,
    )

    db.refresh(first)
    assert second.version_number == 2
    assert second.status == TemplateVersionStatus.DRAFT.value
    assert first.status == TemplateVersionStatus.PUBLISHED.value
    assert first.document == original_document
    assert first.published_at is not None
    assert db.scalars(
        select(VenueTemplateVersion).where(
            VenueTemplateVersion.template_id == template.id
        ).order_by(VenueTemplateVersion.version_number)
    ).all() == [first, second]


def test_template_and_version_queries_return_internal_views(versioning_db):
    db, admin = versioning_db
    template, first = make_template_and_v1(db, admin.id)
    validate_template_version(db, first.id)
    publish_template_version(db, first.id)
    second_document = valid_document()
    second_document["metadata"]["name"] = "New Arena Name"
    second_document["metadata"]["description"] = "New version details"
    second = create_next_template_version(
        db,
        template.id,
        "1.0",
        second_document,
        created_by_admin_id=admin.id,
    )
    empty_template = create_template_identity(db, "empty-arena-template")

    by_id = get_template(db, template.id)
    by_key = get_template_by_key(db, template.key)
    version_view = get_template_version(db, first.id)
    history = list_template_versions(db, template.id)
    templates = list_templates(db)

    assert by_id == by_key
    assert by_id.latest_version is not None
    assert by_id.latest_version.version_number == 2
    assert by_id.latest_version.name == "New Arena Name"
    assert by_id.latest_version.description == "New version details"
    assert by_id.latest_version.status == TemplateVersionStatus.DRAFT.value
    assert by_id.latest_version.schema_version == "1.0"
    assert by_id.latest_version.document == second.document
    assert version_view.validated_at is not None
    assert version_view.published_at is not None
    assert version_view.created_by_admin_id == admin.id
    assert [version.version_number for version in history] == [1, 2]
    assert {item.id for item in templates} == {template.id, empty_template.id}
    assert next(item for item in templates if item.id == empty_template.id).latest_version is None
    assert second.id == history[-1].id


def test_duplicate_template_key_and_version_number_are_rejected(versioning_db):
    db, admin = versioning_db
    template, _first = make_template_and_v1(db, admin.id)

    with pytest.raises(TemplateIdentityConflictError):
        create_template_identity(db, template.key)
    with pytest.raises(TemplateVersionConflictError):
        create_template_version(
            db,
            template.id,
            1,
            "1.0",
            valid_document(),
        )
    with pytest.raises(TemplateVersionConflictError):
        create_template_version(
            db,
            template.id,
            3,
            "1.0",
            valid_document(),
        )


def test_draft_can_be_edited(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)
    revised_document = valid_document()
    revised_document["metadata"]["name"] = "Revised Arena"

    updated = update_draft_template_version(
        db,
        version.id,
        "1.0",
        revised_document,
    )

    assert updated.status == TemplateVersionStatus.DRAFT.value
    assert updated.document["metadata"]["name"] == "Revised Arena"


def test_draft_rejects_commercial_seat_data(versioning_db):
    db, _admin = versioning_db
    template = create_template_identity(db, "test-arena-template")
    document = valid_document()
    document["sectors"][0]["rows"][0]["seats"][0]["price_cents"] = 5000

    with pytest.raises(ValueError, match="price_cents"):
        create_template_version(db, template.id, 1, "1.0", document)


def test_published_version_cannot_be_edited_or_deleted(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)
    validate_template_version(db, version.id)
    publish_template_version(db, version.id)

    with pytest.raises(TemplateVersionStateError):
        update_draft_template_version(db, version.id, "1.0", valid_document())
    with pytest.raises(TemplateVersionStateError):
        delete_template_version(db, version.id)

    assert db.get(VenueTemplateVersion, version.id) is not None


def test_validated_version_cannot_be_edited_or_deleted(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)
    validate_template_version(db, version.id)

    with pytest.raises(TemplateVersionStateError):
        update_draft_template_version(db, version.id, "1.0", valid_document())
    with pytest.raises(TemplateVersionStateError):
        delete_template_version(db, version.id)

    assert db.get(VenueTemplateVersion, version.id) is not None


def test_valid_document_can_be_validated_and_published(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)

    validated = validate_template_version(db, version.id)
    assert validated.status == TemplateVersionStatus.VALIDATED.value

    published = publish_template_version(db, version.id)
    assert published.status == TemplateVersionStatus.PUBLISHED.value
    assert published.published_at is not None


def test_publication_revalidates_the_stored_document(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)
    validate_template_version(db, version.id)
    invalid_document = deepcopy(version.document)
    invalid_document["sectors"][0]["rows"][0]["seats"][0]["position"]["y"] = -0.1
    version.document = invalid_document
    db.commit()

    with pytest.raises(ValidationError):
        publish_template_version(db, version.id)

    db.refresh(version)
    assert version.status == TemplateVersionStatus.VALIDATED.value
    assert version.published_at is None


def test_invalid_document_cannot_be_validated_or_published(versioning_db):
    db, _admin = versioning_db
    template = create_template_identity(db, "test-arena-template")
    document = valid_document()
    document["sectors"][0]["rows"][0]["seats"][0]["position"]["x"] = 1.2
    version = create_template_version(db, template.id, 1, "1.0", document)

    with pytest.raises(ValidationError):
        validate_template_version(db, version.id)
    with pytest.raises(TemplateVersionStateError):
        publish_template_version(db, version.id)

    db.refresh(version)
    assert version.status == TemplateVersionStatus.DRAFT.value
    assert version.published_at is None


def test_published_version_can_be_retired_and_remains_queryable(versioning_db):
    db, admin = versioning_db
    _template, version = make_template_and_v1(db, admin.id)
    validate_template_version(db, version.id)
    publish_template_version(db, version.id)

    retired = retire_template_version(db, version.id)

    assert retired.status == TemplateVersionStatus.RETIRED.value
    assert retired.published_at is not None
    assert db.get(VenueTemplateVersion, version.id) is retired


def test_only_drafts_can_be_deleted(versioning_db):
    db, _admin = versioning_db
    template = create_template_identity(db, "test-arena-template")
    draft = create_template_version(
        db,
        template.id,
        1,
        "1.0",
        valid_document(),
    )
    delete_template_version(db, draft.id)

    assert db.get(VenueTemplateVersion, draft.id) is None


def test_concurrent_version_creation_never_duplicates_a_version_number(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent-template-versions.db'}",
        connect_args={"timeout": 2},
    )
    Base.metadata.create_all(
        engine,
        tables=[
            Admin.__table__,
            VenueTemplate.__table__,
            VenueTemplateVersion.__table__,
        ],
    )
    with Session(engine) as db:
        template = create_template_identity(db, "concurrent-arena-template")
        template_id = template.id

    start_together = Barrier(2)

    def create_next():
        with Session(engine, expire_on_commit=False) as db:
            start_together.wait(timeout=10)
            try:
                version = create_next_template_version(
                    db,
                    template_id,
                    "1.0",
                    valid_document("concurrent-arena-template"),
                )
                return version.version_number
            except TemplateVersionConflictError:
                return None

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _index: create_next(), range(2)))

        with Session(engine) as db:
            version_numbers = db.scalars(
                select(VenueTemplateVersion.version_number)
                .where(VenueTemplateVersion.template_id == template_id)
                .order_by(VenueTemplateVersion.version_number)
            ).all()

        assert any(outcome is not None for outcome in outcomes)
        assert version_numbers == list(range(1, len(version_numbers) + 1))
        assert len(version_numbers) == len(set(version_numbers))
    finally:
        engine.dispose()
