from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        ForeignKeyConstraint(
            [
                "template_materialization_id",
                "template_version_id",
                "venue_id",
            ],
            [
                "venue_template_materializations.id",
                "venue_template_materializations.template_version_id",
                "venue_template_materializations.venue_id",
            ],
            name="fk_events_template_materialization_match",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "template_materialization_id IS NULL "
            "OR (template_version_id IS NOT NULL AND venue_id IS NOT NULL)",
            name="ck_events_materialization_requires_version_and_venue",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    venue: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    image_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    template_key: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="classic-seating",
        server_default="classic-seating"
    )

    template_version_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "venue_template_versions.id",
            name="fk_events_template_version_id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    venue_id: Mapped[int | None] = mapped_column(
        ForeignKey("venues.id", ondelete="RESTRICT"),
        nullable=True,
        index=True
    )

    template_materialization_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        index=True,
    )
