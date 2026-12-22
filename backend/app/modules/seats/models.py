
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Seat(Base):
    __tablename__ = "seats"

    __table_args__ = (
        UniqueConstraint(
            "sector_id",
            "row",
            "number",
            name="uq_seat_sector_row_number"
        ),
        CheckConstraint(
            "number > 0",
            name="ck_seat_number_positive"
        ),
        CheckConstraint(
            "length(trim(row)) > 0",
            name="ck_seat_row_not_empty"
        ),
        CheckConstraint(
            "status IN ('FREE', 'SOLD', 'BLOCKED')",
            name="ck_seat_status_valid"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    sector_id: Mapped[int] = mapped_column(
        ForeignKey("sectors.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    row: Mapped[str] = mapped_column(
        String(5),
        nullable=False
    )

    number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="FREE",
        server_default=text("'FREE'"),
        nullable=False
    )

    # Coordenadas visuais do assento no mapa (opcional).
    x: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    y: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )
