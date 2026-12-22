"""create reusable venue templates and event-scoped availability

Revision ID: 7a1d2f4c8b90
Revises: 3c4d8a1e9f20
"""
from __future__ import annotations

import json
import math
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7a1d2f4c8b90"
down_revision: Union[str, Sequence[str], None] = "3c4d8a1e9f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _seat_geometry(index: int, total: int, row_index: int, row_count: int) -> dict:
    angle = (index - (total - 1) / 2) * 0.045
    radius = 0.22 + row_index * (0.58 / max(row_count, 1))
    return {"angle": round(angle, 4), "radius": round(radius, 4), "row_depth": row_index}


def upgrade() -> None:
    op.create_table(
        "venues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("map_type", sa.String(length=40), nullable=False),
        sa.Column("canvas_width", sa.Integer(), nullable=False),
        sa.Column("canvas_height", sa.Integer(), nullable=False),
        sa.Column("court_geometry", sa.JSON(), nullable=False),
        sa.UniqueConstraint("key", name="uq_venue_key"),
    )
    op.create_table(
        "venue_sectors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("tier", sa.String(length=30), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("default_price_cents", sa.Integer(), nullable=False),
        sa.Column("geometry", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["venue_id"], ["venues.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("venue_id", "code", name="uq_venue_sector_code"),
        sa.CheckConstraint("default_price_cents >= 0", name="ck_venue_sector_price_non_negative"),
    )
    op.create_index("ix_venue_sectors_venue_id", "venue_sectors", ["venue_id"])
    op.create_table(
        "venue_seats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue_sector_id", sa.Integer(), nullable=False),
        sa.Column("row", sa.String(length=5), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("geometry", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["venue_sector_id"], ["venue_sectors.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("venue_sector_id", "row", "number", name="uq_venue_seat_position"),
        sa.CheckConstraint("number > 0", name="ck_venue_seat_number_positive"),
    )
    op.create_index("ix_venue_seats_venue_sector_id", "venue_seats", ["venue_sector_id"])
    op.create_table(
        "event_seats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("venue_seat_id", sa.Integer(), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'FREE'"), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["venue_seat_id"], ["venue_seats.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("event_id", "venue_seat_id", name="uq_event_venue_seat"),
        sa.CheckConstraint("price_cents >= 0", name="ck_event_seat_price_non_negative"),
        sa.CheckConstraint("status IN ('FREE', 'SOLD', 'BLOCKED')", name="ck_event_seat_status_valid"),
    )
    op.create_index("ix_event_seats_event_id", "event_seats", ["event_id"])
    op.create_index("ix_event_seats_venue_seat_id", "event_seats", ["venue_seat_id"])
    op.add_column("events", sa.Column("venue_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_events_venue_id", "events", "venues", ["venue_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_events_venue_id", "events", ["venue_id"])
    op.add_column("tickets", sa.Column("event_seat_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_tickets_event_seat_id", "tickets", "event_seats", ["event_seat_id"], ["id"], ondelete="RESTRICT")
    op.create_unique_constraint("uq_tickets_event_seat_id", "tickets", ["event_seat_id"])
    op.execute("ALTER TABLE tickets DROP CONSTRAINT IF EXISTS tickets_seat_id_key")
    op.alter_column("tickets", "seat_id", nullable=True)

    conn = op.get_bind()
    conn.execute(sa.text(
        "INSERT INTO venues (key, name, category, description, map_type, canvas_width, canvas_height, court_geometry) "
        "VALUES (:key, :name, :category, :description, :map_type, :width, :height, CAST(:court AS jsonb)) "
        "ON CONFLICT (key) DO NOTHING"
    ), {
        "key": "basketball-arena-fedexforum",
        "name": "Arena de basquetebol — FedExForum inspired",
        "category": "basketball",
        "description": "Arena profissional com três anéis, sectores premium e camarotes.",
        "map_type": "basketball-arena",
        "width": 1200,
        "height": 900,
        "court": json.dumps({"x": 390, "y": 325, "width": 420, "height": 250, "orientation": "horizontal"}),
    })
    venue_id = conn.execute(sa.text("SELECT id FROM venues WHERE key = :key"), {"key": "basketball-arena-fedexforum"}).scalar_one()
    sector_count = conn.execute(sa.text("SELECT count(*) FROM venue_sectors WHERE venue_id = :venue_id"), {"venue_id": venue_id}).scalar_one()

    if sector_count == 0:
        rings = [
            ("lower", "Anel inferior", 16, 6, 12, 85000),
            ("middle", "Anel intermédio", 16, 7, 14, 55000),
            ("upper", "Anel superior", 16, 8, 16, 30000),
            ("vip", "VIP / Camarote", 8, 2, 8, 180000),
        ]
        sector_order = 0
        for tier, tier_name, count, row_count, seats_per_row, price in rings:
            for index in range(count):
                sector_order += 1
                angle = (360 / count) * index - 90
                radius = {"lower": 230, "middle": 320, "upper": 410, "vip": 465}[tier]
                geometry = {
                    "cx": round(600 + math.cos(math.radians(angle)) * radius, 2),
                    "cy": round(450 + math.sin(math.radians(angle)) * radius * .72, 2),
                    "width": {"lower": 150, "middle": 175, "upper": 200, "vip": 120}[tier],
                    "height": {"lower": 105, "middle": 120, "upper": 135, "vip": 85}[tier],
                    "rotation": angle + 90,
                    "ring": tier,
                    "shape": "arc",
                }
                sector_id = conn.execute(sa.text(
                    "INSERT INTO venue_sectors (venue_id, code, name, tier, sort_order, default_price_cents, geometry) "
                    "VALUES (:venue_id, :code, :name, :tier, :sort_order, :price, CAST(:geometry AS jsonb)) RETURNING id"
                ), {
                    "venue_id": venue_id,
                    "code": f"{tier[0].upper()}{index + 1:02d}",
                    "name": f"{tier_name} {index + 1:02d}",
                    "tier": tier,
                    "sort_order": sector_order,
                    "price": price,
                    "geometry": json.dumps(geometry),
                }).scalar_one()
                for row_index in range(row_count):
                    row_label = f"{chr(65 + row_index)}"
                    for seat_number in range(1, seats_per_row + 1):
                        conn.execute(sa.text(
                            "INSERT INTO venue_seats (venue_sector_id, row, number, geometry) "
                            "VALUES (:sector_id, :row, :number, CAST(:geometry AS jsonb))"
                        ), {
                            "sector_id": sector_id,
                            "row": row_label,
                            "number": seat_number,
                            "geometry": json.dumps(_seat_geometry(seat_number, seats_per_row, row_index, row_count)),
                        })

    conn.execute(sa.text(
        "UPDATE events SET venue_id = :venue_id "
        "WHERE template_key = 'basketball-arena' AND venue_id IS NULL"
    ), {"venue_id": venue_id})
    conn.execute(sa.text(
        "INSERT INTO event_seats (event_id, venue_seat_id, price_cents, status) "
        "SELECT e.id, vs.id, vsec.default_price_cents, 'FREE' "
        "FROM events e JOIN venue_sectors vsec ON vsec.venue_id = e.venue_id "
        "JOIN venue_seats vs ON vs.venue_sector_id = vsec.id "
        "WHERE e.venue_id IS NOT NULL "
        "ON CONFLICT (event_id, venue_seat_id) DO NOTHING"
    ))


def downgrade() -> None:
    op.drop_constraint("fk_tickets_event_seat_id", "tickets", type_="foreignkey")
    op.drop_constraint("uq_tickets_event_seat_id", "tickets", type_="unique")
    op.drop_column("tickets", "event_seat_id")
    op.drop_index("ix_events_venue_id", table_name="events")
    op.drop_constraint("fk_events_venue_id", "events", type_="foreignkey")
    op.drop_column("events", "venue_id")
    op.drop_index("ix_event_seats_venue_seat_id", table_name="event_seats")
    op.drop_index("ix_event_seats_event_id", table_name="event_seats")
    op.drop_table("event_seats")
    op.drop_index("ix_venue_seats_venue_sector_id", table_name="venue_seats")
    op.drop_table("venue_seats")
    op.drop_index("ix_venue_sectors_venue_id", table_name="venue_sectors")
    op.drop_table("venue_sectors")
    op.drop_table("venues")
