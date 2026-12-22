from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SeatTemplateModel(Base):
    """Template de disposição de assentos criado pelo administrador."""

    __tablename__ = "seat_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="entertainment"
    )

    venue_id: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    # Lista de sectores, incluindo disposição visual:
    # {"id", "name", "price_cents", "x", "y", "rotation",
    #  "rows": [{"label", "seats": [{"number", "x", "y"}]}]}
    sectors: Mapped[list] = mapped_column(
        JSON,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
