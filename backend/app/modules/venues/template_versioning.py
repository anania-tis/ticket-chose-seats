"""Persistence operations for immutable venue-template versions."""

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.venues.models import VenueTemplate, VenueTemplateVersion
from app.modules.venues.template_contracts import VenueTemplate as VenueTemplateDocument


@dataclass(frozen=True)
class TemplateVersionView:
    id: int
    template_id: int
    template_key: str
    version_number: int
    schema_version: str
    status: str
    name: str | None
    description: str | None
    document: dict[str, Any]
    created_at: datetime
    validated_at: datetime | None
    published_at: datetime | None
    created_by_admin_id: int | None


@dataclass(frozen=True)
class TemplateView:
    id: int
    key: str
    created_at: datetime
    latest_version: TemplateVersionView | None


class TemplateVersionStatus(str, Enum):
    DRAFT = "DRAFT"
    VALIDATED = "VALIDATED"
    PUBLISHED = "PUBLISHED"
    RETIRED = "RETIRED"


class TemplateVersionError(ValueError):
    """Base exception for template-version lifecycle violations."""


class TemplateNotFoundError(TemplateVersionError):
    pass


class TemplateVersionNotFoundError(TemplateVersionError):
    pass


class TemplateIdentityConflictError(TemplateVersionError):
    pass


class TemplateVersionConflictError(TemplateVersionError):
    pass


class TemplateVersionStateError(TemplateVersionError):
    pass


def create_template_identity(
    db: Session,
    key: str,
) -> VenueTemplate:
    try:
        existing_id = db.scalar(
            select(VenueTemplate.id).where(VenueTemplate.key == key)
        )
    except SQLAlchemyError:
        db.rollback()
        raise
    if existing_id is not None:
        db.rollback()
        raise TemplateIdentityConflictError("A chave lógica do template já existe.")

    template = VenueTemplate(key=key)
    db.add(template)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if _is_template_key_conflict(error):
            raise TemplateIdentityConflictError(
                "A chave lógica do template já existe."
            ) from error
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    db.refresh(template)
    return template


def get_template(db: Session, template_id: int) -> TemplateView:
    latest = _latest_version_number_subquery()
    result = db.execute(
        select(VenueTemplate, VenueTemplateVersion)
        .outerjoin(latest, latest.c.template_id == VenueTemplate.id)
        .outerjoin(
            VenueTemplateVersion,
            and_(
                VenueTemplateVersion.template_id == VenueTemplate.id,
                VenueTemplateVersion.version_number == latest.c.version_number,
            ),
        )
        .where(VenueTemplate.id == template_id)
    ).first()
    if result is None:
        raise TemplateNotFoundError("Template lógico não encontrado.")
    template, version = result
    return _to_template_view(template, version)


def get_template_by_key(db: Session, key: str) -> TemplateView:
    template_id = db.scalar(
        select(VenueTemplate.id).where(VenueTemplate.key == key)
    )
    if template_id is None:
        raise TemplateNotFoundError("Template lógico não encontrado.")
    return get_template(db, template_id)


def list_templates(db: Session) -> list[TemplateView]:
    latest = _latest_version_number_subquery()
    rows = db.execute(
        select(VenueTemplate, VenueTemplateVersion)
        .outerjoin(latest, latest.c.template_id == VenueTemplate.id)
        .outerjoin(
            VenueTemplateVersion,
            and_(
                VenueTemplateVersion.template_id == VenueTemplate.id,
                VenueTemplateVersion.version_number == latest.c.version_number,
            ),
        )
        .order_by(VenueTemplate.key, VenueTemplate.id)
    )
    return [
        _to_template_view(template, version)
        for template, version in rows
    ]


def create_template_version(
    db: Session,
    template_id: int,
    version_number: int,
    schema_version: str,
    document: dict[str, Any],
    created_by_admin_id: int | None = None,
) -> VenueTemplateVersion:
    if version_number <= 0:
        raise ValueError("O número da versão tem de ser positivo.")
    _validate_schema_version(schema_version)
    if not isinstance(document, dict):
        raise ValueError("O documento do template tem de ser um objecto JSON.")
    _ensure_geometric_document(document)

    template = _get_template_for_update(db, template_id)
    try:
        existing_version = db.scalar(
            select(VenueTemplateVersion.id).where(
                VenueTemplateVersion.template_id == template_id,
                VenueTemplateVersion.version_number == version_number,
            )
        )
        latest_version_number = db.scalar(
            select(func.max(VenueTemplateVersion.version_number)).where(
                VenueTemplateVersion.template_id == template_id
            )
        ) or 0
    except SQLAlchemyError:
        db.rollback()
        raise
    if existing_version is not None:
        db.rollback()
        raise TemplateVersionConflictError(
            "Este número de versão já existe para o template."
        )
    expected_version_number = latest_version_number + 1
    if version_number != expected_version_number:
        db.rollback()
        raise TemplateVersionConflictError(
            f"A próxima versão disponível é {expected_version_number}."
        )

    version = VenueTemplateVersion(
        template_id=template.id,
        version_number=version_number,
        schema_version=schema_version,
        document=deepcopy(document),
        status=TemplateVersionStatus.DRAFT.value,
        created_by_admin_id=created_by_admin_id,
    )
    db.add(version)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if _is_version_number_conflict(error):
            raise TemplateVersionConflictError(
                "Outra operação criou esta versão; tente novamente."
            ) from error
        raise
    except OperationalError as error:
        db.rollback()
        if _is_sqlite_lock_error(error):
            raise TemplateVersionConflictError(
                "O template está a ser alterado em simultâneo; tente novamente."
            ) from error
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    db.refresh(version)
    return version


def get_template_version(db: Session, version_id: int) -> TemplateVersionView:
    result = db.execute(
        select(VenueTemplateVersion, VenueTemplate)
        .join(VenueTemplate, VenueTemplate.id == VenueTemplateVersion.template_id)
        .where(VenueTemplateVersion.id == version_id)
    ).first()
    if result is None:
        raise TemplateVersionNotFoundError("Versão do template não encontrada.")
    version, template = result
    return _to_version_view(template, version)


def list_template_versions(
    db: Session,
    template_id: int,
) -> list[TemplateVersionView]:
    if db.get(VenueTemplate, template_id) is None:
        raise TemplateNotFoundError("Template lógico não encontrado.")
    rows = db.execute(
        select(VenueTemplateVersion, VenueTemplate)
        .join(VenueTemplate, VenueTemplate.id == VenueTemplateVersion.template_id)
        .where(VenueTemplateVersion.template_id == template_id)
        .order_by(VenueTemplateVersion.version_number)
    )
    return [
        _to_version_view(template, version)
        for version, template in rows
    ]


def create_next_template_version(
    db: Session,
    template_id: int,
    schema_version: str,
    document: dict[str, Any],
    created_by_admin_id: int | None = None,
) -> VenueTemplateVersion:
    _validate_schema_version(schema_version)
    if not isinstance(document, dict):
        raise ValueError("O documento do template tem de ser um objecto JSON.")
    _ensure_geometric_document(document)

    try:
        template = _get_template_for_update(db, template_id)

        latest_version = db.scalar(
            select(func.max(VenueTemplateVersion.version_number)).where(
                VenueTemplateVersion.template_id == template_id
            )
        )
        return create_template_version(
            db=db,
            template_id=template_id,
            version_number=(latest_version or 0) + 1,
            schema_version=schema_version,
            document=document,
            created_by_admin_id=created_by_admin_id,
        )
    except OperationalError as error:
        db.rollback()
        if _is_sqlite_lock_error(error):
            raise TemplateVersionConflictError(
                "O template está a ser alterado em simultâneo; tente novamente."
            ) from error
        raise


def update_draft_template_version(
    db: Session,
    version_id: int,
    schema_version: str,
    document: dict[str, Any],
) -> VenueTemplateVersion:
    _validate_schema_version(schema_version)
    if not isinstance(document, dict):
        raise ValueError("O documento do template tem de ser um objecto JSON.")
    _ensure_geometric_document(document)

    version = _get_version(db, version_id, for_update=True)
    if version.status != TemplateVersionStatus.DRAFT.value:
        db.rollback()
        raise TemplateVersionStateError("Só é possível editar uma versão DRAFT.")

    version.schema_version = schema_version
    version.document = deepcopy(document)
    _commit(db)
    db.refresh(version)
    return version


def validate_template_version(
    db: Session,
    version_id: int,
) -> VenueTemplateVersion:
    version = _get_version(db, version_id, for_update=True)
    if version.status != TemplateVersionStatus.DRAFT.value:
        db.rollback()
        raise TemplateVersionStateError("Só é possível validar uma versão DRAFT.")

    template = _get_template(db, version.template_id)
    if template is None:
        db.rollback()
        raise TemplateNotFoundError("Template lógico não encontrado.")
    try:
        document = _validate_document(version, template)
    except ValueError:
        db.rollback()
        raise

    version.document = document.model_dump(
        mode="json",
        exclude_computed_fields=True,
    )
    version.status = TemplateVersionStatus.VALIDATED.value
    version.validated_at = func.now()
    _commit(db)
    db.refresh(version)
    return version


def publish_template_version(
    db: Session,
    version_id: int,
) -> VenueTemplateVersion:
    version = _get_version(db, version_id, for_update=True)
    if version.status != TemplateVersionStatus.VALIDATED.value:
        db.rollback()
        raise TemplateVersionStateError(
            "A versão tem de estar VALIDATED antes de ser publicada."
        )

    template = _get_template(db, version.template_id)
    if template is None:
        db.rollback()
        raise TemplateNotFoundError("Template lógico não encontrado.")
    try:
        _validate_document(version, template)
    except ValueError:
        db.rollback()
        raise

    version.status = TemplateVersionStatus.PUBLISHED.value
    version.published_at = func.now()
    _commit(db)
    db.refresh(version)
    return version


def retire_template_version(
    db: Session,
    version_id: int,
) -> VenueTemplateVersion:
    version = _get_version(db, version_id, for_update=True)
    if version.status != TemplateVersionStatus.PUBLISHED.value:
        db.rollback()
        raise TemplateVersionStateError("Só é possível retirar uma versão PUBLISHED.")

    version.status = TemplateVersionStatus.RETIRED.value
    _commit(db)
    db.refresh(version)
    return version


def delete_template_version(db: Session, version_id: int) -> None:
    version = _get_version(db, version_id, for_update=True)
    if version.status != TemplateVersionStatus.DRAFT.value:
        db.rollback()
        raise TemplateVersionStateError(
            "Só é possível eliminar versões DRAFT; o histórico validado deve ser preservado."
        )

    db.delete(version)
    _commit(db)


def _get_version(
    db: Session,
    version_id: int,
    *,
    for_update: bool = False,
) -> VenueTemplateVersion:
    statement = select(VenueTemplateVersion).where(
        VenueTemplateVersion.id == version_id
    )
    if for_update:
        statement = statement.with_for_update()
    try:
        version = db.scalar(statement)
    except SQLAlchemyError:
        db.rollback()
        raise
    if version is None:
        db.rollback()
        raise TemplateVersionNotFoundError("Versão do template não encontrada.")
    return version


def _get_template_for_update(
    db: Session,
    template_id: int,
) -> VenueTemplate:
    try:
        template = db.scalar(
            select(VenueTemplate)
            .where(VenueTemplate.id == template_id)
            .with_for_update()
        )
    except SQLAlchemyError:
        db.rollback()
        raise
    if template is None:
        db.rollback()
        raise TemplateNotFoundError("Template lógico não encontrado.")
    return template


def _get_template(db: Session, template_id: int) -> VenueTemplate | None:
    try:
        return db.get(VenueTemplate, template_id)
    except SQLAlchemyError:
        db.rollback()
        raise


def _validate_schema_version(schema_version: str) -> None:
    if not schema_version.strip() or len(schema_version) > 20:
        raise ValueError(
            "A versão do schema tem de conter entre 1 e 20 caracteres."
        )


def _ensure_geometric_document(document: dict[str, Any]) -> None:
    def visit(value: Any, path: tuple[str | int, ...]) -> None:
        if isinstance(value, dict):
            for key, nested_value in value.items():
                normalized_key = str(key).casefold().replace("-", "_")
                if (
                    "price" in normalized_key
                    or "availability" in normalized_key
                    or "status" in normalized_key
                    or "sold" in normalized_key
                ):
                    field_path = ".".join(str(part) for part in (*path, key))
                    raise ValueError(
                        f"O documento geométrico não pode conter o campo '{field_path}'."
                    )
                visit(nested_value, (*path, key))
        elif isinstance(value, list):
            for index, nested_value in enumerate(value):
                visit(nested_value, (*path, index))

    visit(document, ())


def _latest_version_number_subquery():
    return (
        select(
            VenueTemplateVersion.template_id.label("template_id"),
            func.max(VenueTemplateVersion.version_number).label("version_number"),
        )
        .group_by(VenueTemplateVersion.template_id)
        .subquery()
    )


def _to_template_view(
    template: VenueTemplate,
    version: VenueTemplateVersion | None,
) -> TemplateView:
    return TemplateView(
        id=template.id,
        key=template.key,
        created_at=template.created_at,
        latest_version=(
            _to_version_view(template, version) if version is not None else None
        ),
    )


def _to_version_view(
    template: VenueTemplate,
    version: VenueTemplateVersion,
) -> TemplateVersionView:
    metadata = version.document.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    name = metadata.get("name")
    description = metadata.get("description")
    return TemplateVersionView(
        id=version.id,
        template_id=template.id,
        template_key=template.key,
        version_number=version.version_number,
        schema_version=version.schema_version,
        status=version.status,
        name=name if isinstance(name, str) else None,
        description=description if isinstance(description, str) else None,
        document=deepcopy(version.document),
        created_at=version.created_at,
        validated_at=version.validated_at,
        published_at=version.published_at,
        created_by_admin_id=version.created_by_admin_id,
    )


def _is_template_key_conflict(error: IntegrityError) -> bool:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    message = str(error.orig)
    return (
        constraint_name == "uq_venue_templates_key"
        or "venue_templates.key" in message
    )


def _is_version_number_conflict(error: IntegrityError) -> bool:
    constraint_name = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    message = str(error.orig)
    return (
        constraint_name == "uq_venue_template_versions_number"
        or (
            "venue_template_versions.template_id" in message
            and "venue_template_versions.version_number" in message
        )
    )


def _is_sqlite_lock_error(error: OperationalError) -> bool:
    return "database is locked" in str(error.orig).lower()


def _validate_document(
    version: VenueTemplateVersion,
    template: VenueTemplate,
) -> VenueTemplateDocument:
    document = VenueTemplateDocument.model_validate(version.document)
    if document.metadata.key != template.key:
        raise ValueError("document.metadata.key tem de corresponder à chave lógica.")
    if document.schema_version != version.schema_version:
        raise ValueError("document.schema_version não corresponde à versão registada.")
    return document


def _commit(db: Session) -> None:
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
