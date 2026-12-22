from sqlalchemy import CheckConstraint, ForeignKey, Integer, JSON, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    map_type: Mapped[str] = mapped_column(String(40), nullable=False)
    canvas_width: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    canvas_height: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    court_geometry: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class VenueSector(Base):
    __tablename__ = "venue_sectors"

    __table_args__ = (
        UniqueConstraint("venue_id", "code", name="uq_venue_sector_code"),
        CheckConstraint("default_price_cents >= 0", name="ck_venue_sector_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    tier: Mapped[str] = mapped_column(String(30), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    default_price_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    geometry: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class VenueSeat(Base):
    __tablename__ = "venue_seats"

    __table_args__ = (
        UniqueConstraint("venue_sector_id", "row", "number", name="uq_venue_seat_position"),
        CheckConstraint("number > 0", name="ck_venue_seat_number_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venue_sector_id: Mapped[int] = mapped_column(ForeignKey("venue_sectors.id", ondelete="CASCADE"), nullable=False, index=True)
    row: Mapped[str] = mapped_column(String(5), nullable=False)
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
