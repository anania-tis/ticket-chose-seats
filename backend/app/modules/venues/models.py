from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class VenueTemplate(Base):
    __tablename__ = "venue_templates"
    __table_args__ = (
        UniqueConstraint("key", name="uq_venue_templates_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class VenueTemplateVersion(Base):
    __tablename__ = "venue_template_versions"

    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_venue_template_versions_number",
        ),
        CheckConstraint("version_number > 0", name="ck_venue_template_version_positive"),
        CheckConstraint(
            "length(trim(schema_version)) > 0",
            name="ck_venue_template_schema_version_non_empty",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'VALIDATED', 'PUBLISHED', 'RETIRED')",
            name="ck_venue_template_version_status",
        ),
        CheckConstraint(
            "(status IN ('PUBLISHED', 'RETIRED') AND published_at IS NOT NULL) "
            "OR (status IN ('DRAFT', 'VALIDATED') AND published_at IS NULL)",
            name="ck_venue_template_version_publication_timestamp",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("venue_templates.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    validated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    map_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    canvas_width: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    canvas_height: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    court_geometry: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class VenueTemplateMaterialization(Base):
    __tablename__ = "venue_template_materializations"

    __table_args__ = (
        UniqueConstraint(
            "template_version_id",
            name="uq_venue_template_materialization_version",
        ),
        UniqueConstraint(
            "venue_id",
            name="uq_venue_template_materialization_venue",
        ),
        UniqueConstraint(
            "id",
            "template_version_id",
            "venue_id",
            name="uq_venue_template_materialization_event_ref",
        ),
        CheckConstraint(
            "length(document_sha256) = 64",
            name="ck_venue_template_materialization_document_sha256",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_version_id: Mapped[int] = mapped_column(
        ForeignKey("venue_template_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="RESTRICT"),
        nullable=False,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    materializer_version: Mapped[str] = mapped_column(String(40), nullable=False)
    coordinate_system: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class VenueSurface(Base):
    __tablename__ = "venue_surfaces"

    __table_args__ = (
        UniqueConstraint(
            "venue_id",
            "source_template_surface_id",
            name="uq_venue_surface_template_source",
        ),
        UniqueConstraint("id", "venue_id", name="uq_venue_surface_id_venue"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_id: Mapped[int] = mapped_column(
        ForeignKey("venues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_template_surface_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry: Mapped[dict] = mapped_column(JSON, nullable=False)


class VenueSector(Base):
    __tablename__ = "venue_sectors"

    __table_args__ = (
        UniqueConstraint("venue_id", "code", name="uq_venue_sector_code"),
        UniqueConstraint(
            "venue_id",
            "source_template_sector_id",
            name="uq_venue_sector_template_source",
        ),
        ForeignKeyConstraint(
            ["surface_id", "venue_id"],
            ["venue_surfaces.id", "venue_surfaces.venue_id"],
            name="fk_venue_sector_surface_same_venue",
            ondelete="RESTRICT",
        ),
        CheckConstraint("default_price_cents >= 0", name="ck_venue_sector_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True)
    surface_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    source_template_sector_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    tier: Mapped[str | None] = mapped_column(String(30), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    default_price_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    geometry: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class VenueRow(Base):
    __tablename__ = "venue_rows"

    __table_args__ = (
        UniqueConstraint(
            "venue_sector_id",
            "source_template_row_id",
            name="uq_venue_row_template_source",
        ),
        UniqueConstraint(
            "id",
            "venue_sector_id",
            name="uq_venue_row_id_sector",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_sector_id: Mapped[int] = mapped_column(
        ForeignKey("venue_sectors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_template_row_id: Mapped[str] = mapped_column(String(100), nullable=False)
    label: Mapped[str] = mapped_column(String(20), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry: Mapped[dict] = mapped_column(JSON, nullable=False)


class VenueSeat(Base):
    __tablename__ = "venue_seats"

    __table_args__ = (
        UniqueConstraint("venue_sector_id", "row", "number", name="uq_venue_seat_position"),
        UniqueConstraint(
            "venue_row_id",
            "number",
            name="uq_venue_seat_template_position",
        ),
        UniqueConstraint(
            "venue_row_id",
            "source_template_seat_id",
            name="uq_venue_seat_template_source",
        ),
        ForeignKeyConstraint(
            ["venue_row_id", "venue_sector_id"],
            ["venue_rows.id", "venue_rows.venue_sector_id"],
            name="fk_venue_seat_row_same_sector",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(venue_row_id IS NULL AND row IS NOT NULL "
            "AND source_template_seat_id IS NULL AND sort_order IS NULL) "
            "OR (venue_row_id IS NOT NULL AND row IS NULL "
            "AND source_template_seat_id IS NOT NULL AND sort_order IS NOT NULL)",
            name="ck_venue_seat_legacy_or_template_row",
        ),
        CheckConstraint("number > 0", name="ck_venue_seat_number_positive"),
        CheckConstraint(
            "sort_order IS NULL OR sort_order >= 0",
            name="ck_venue_seat_sort_order_non_negative",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_sector_id: Mapped[int] = mapped_column(ForeignKey("venue_sectors.id", ondelete="CASCADE"), nullable=False, index=True)
    venue_row_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    source_template_seat_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sort_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row: Mapped[str | None] = mapped_column(String(5), nullable=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class EventSeat(Base):
    __tablename__ = "event_seats"

    __table_args__ = (
        UniqueConstraint("event_id", "venue_seat_id", name="uq_event_venue_seat"),
        CheckConstraint("price_cents >= 0", name="ck_event_seat_price_non_negative"),
        CheckConstraint("status IN ('FREE', 'SOLD', 'BLOCKED')", name="ck_event_seat_status_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    venue_seat_id: Mapped[int] = mapped_column(ForeignKey("venue_seats.id", ondelete="RESTRICT"), nullable=False, index=True)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="FREE", server_default=text("'FREE'"))
