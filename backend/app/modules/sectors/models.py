
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Sector(Base):
    __tablename__ = "sectors"

    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "name",
            name="uq_sector_event_name"
        ),
        CheckConstraint(
            "price_cents >= 0",
            name="ck_sector_price_non_negative"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    price_cents: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    # Coordenadas visuais do centro do sector no mapa (viewBox 1000x700).
    x: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    y: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    rotation: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0,
        server_default="0"
    )
