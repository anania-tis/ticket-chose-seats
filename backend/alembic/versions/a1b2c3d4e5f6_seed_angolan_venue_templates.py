"""Seed editable starter templates for major Angolan venues.

Revision ID: a1b2c3d4e5f6
Revises: 9c3d4e5f6a72
"""
from __future__ import annotations

import json
import math
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "9c3d4e5f6a72"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Kz prices below are editable demo defaults, not published venue tariffs.
#
# Each group: code, name, tier, sector_count, row_count, seats_per_row,
# price_cents, gap (px between seats), seat_w (px), row_h (px).
#
# Sector geometry (width/height) is derived from the seat footprint so the
# sector is always larger than the seats it hosts, with a visible gap between
# seats and padding around the edges.
TEMPLATES = [
    {
        "key": "estadio-11-de-novembro",
        "name": "Estádio Nacional 11 de Novembro",
        "category": "stadium",
        "description": "Layout inicial aproximado com 8.736 lugares (a capacidade pública é referida entre 48.500 e 50.000). Confirmar com a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 24, 10, 16, 50000, 4, 14, 18),
            ("M", "Bancada intermédia", "middle", 24, 8, 14, 35000, 4, 14, 17),
            ("U", "Bancada superior", "upper", 24, 6, 12, 20000, 4, 14, 16),
            ("V", "VIP / Camarote", "vip", 12, 4, 10, 1500000, 6, 18, 22),
        ],
    },
    {
        "key": "arena-do-kilamba",
        "name": "Pavilhão Multiusos do Kilamba (Arena do Kilamba)",
        "category": "basketball",
        "description": "Layout inicial aproximado com 4.288 lugares. Geometria e preços base são editáveis no painel; não representa uma planta oficial de venda.",
        "map_type": "basketball-arena",
        "groups": [
            ("L", "Anel inferior", "lower", 20, 8, 14, 85000, 4, 14, 17),
            ("M", "Anel intermédio", "middle", 20, 6, 12, 55000, 4, 14, 16),
            ("U", "Anel superior", "upper", 12, 4, 10, 30000, 4, 14, 16),
            ("V", "VIP / Camarote", "vip", 8, 2, 8, 180000, 6, 18, 22),
        ],
    },
    {
        "key": "ccb-centro-conferencias-belas",
        "name": "Centro de Conferências de Belas (CCB) — Auditório",
        "category": "conference",
        "description": "Layout inicial em formato teatro com 180 lugares; a lotação do CCB varia com a configuração e há referências até 3.000 pessoas. Ajustar ao evento e à planta autorizada.",
        "map_type": "conference-hall",
        "groups": [
            ("A", "Auditório", "lower", 1, 15, 12, 100000, 4, 16, 20),
        ],
    },
    {
        "key": "estadio-nacional-ombaka",
        "name": "Estádio Nacional de Ombaka",
        "category": "stadium",
        "description": "Layout inicial aproximado com 6.240 lugares, baseado na lotação pública de cerca de 35.000. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 24, 8, 14, 50000, 4, 14, 17),
            ("M", "Bancada intermédia", "middle", 24, 6, 12, 35000, 4, 14, 16),
            ("U", "Bancada superior", "upper", 24, 5, 10, 20000, 4, 14, 16),
            ("V", "VIP / Camarote", "vip", 12, 3, 8, 1500000, 6, 18, 22),
        ],
    },
    {
        "key": "estadio-nacional-chiazi",
        "name": "Estádio Nacional do Chiazi",
        "category": "stadium",
        "description": "Layout inicial aproximado com 4.320 lugares, baseado na lotação pública de cerca de 20.000. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 20, 7, 12, 50000, 4, 14, 17),
            ("M", "Bancada intermédia", "middle", 20, 5, 10, 35000, 4, 14, 16),
            ("U", "Bancada superior", "upper", 20, 4, 9, 20000, 4, 14, 16),
            ("V", "VIP / Camarote", "vip", 12, 3, 7, 1500000, 6, 18, 22),
        ],
    },
    {
        "key": "estadio-nacional-tundavala",
        "name": "Estádio Nacional da Tundavala",
        "category": "stadium",
        "description": "Layout inicial aproximado com 4.560 lugares, baseado nas referências públicas de 20.000 a 21.040. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 20, 8, 12, 50000, 4, 14, 17),
            ("M", "Bancada intermédia", "middle", 20, 6, 10, 35000, 4, 14, 16),
            ("U", "Bancada superior", "upper", 20, 5, 9, 20000, 4, 14, 16),
            ("V", "VIP / Camarote", "vip", 12, 2, 7, 1500000, 6, 18, 22),
        ],
    },
]

TIER_LAYOUT = {
    "lower": (280, 78, 44),
    "middle": (390, 102, 46),
    "upper": (500, 126, 48),
    "vip": (580, 92, 36),
}


def _sector_size(seats_per_row: int, row_count: int, gap: int, seat_w: int, row_h: int) -> tuple[int, int]:
    width = seats_per_row * seat_w + (seats_per_row - 1) * gap + 40
    height = row_count * row_h + (row_count - 1) * gap + 40
    return width, height


def _insert_template(conn, template: dict) -> None:
    existing_id = conn.execute(
        sa.text("SELECT id FROM venues WHERE key = :key"),
        {"key": template["key"]},
    ).scalar_one_or_none()
    if existing_id is not None:
        return

    venue_id = conn.execute(
        sa.text(
            "INSERT INTO venues (key, name, category, description, map_type, canvas_width, canvas_height, court_geometry) "
            "VALUES (:key, :name, :category, :description, :map_type, 1200, 900, CAST(:court AS jsonb)) RETURNING id"
        ),
        {
            "key": template["key"],
            "name": template["name"],
            "category": template["category"],
            "description": template["description"],
            "map_type": template["map_type"],
            "court": json.dumps({"shape": template["map_type"]}),
        },
    ).scalar_one()

    tier_counts: dict[str, int] = {}
    for group in template["groups"]:
        _code, _name, tier, count, _rows, _seats, _price = group[:7]
        tier_counts[tier] = tier_counts.get(tier, 0) + count
    tier_seen = {tier: 0 for tier in tier_counts}
    sort_order = 0

    for group in template["groups"]:
        (prefix, name, tier, count, row_count, seats_per_row,
         price_cents, gap, seat_w, row_h) = group[:10]
        radius, _width, _height = TIER_LAYOUT[tier]
        sector_width, sector_height = _sector_size(seats_per_row, row_count, gap, seat_w, row_h)
        for group_index in range(count):
            ring_index = tier_seen[tier]
            tier_seen[tier] += 1
            sort_order += 1
            angle = -90 + 360 * (ring_index + 0.5) / tier_counts[tier]
            radians = math.radians(angle)
            sector_id = conn.execute(
                sa.text(
                    "INSERT INTO venue_sectors (venue_id, code, name, tier, sort_order, default_price_cents, geometry) "
                    "VALUES (:venue_id, :code, :name, :tier, :sort_order, :price, CAST(:geometry AS jsonb)) RETURNING id"
                ),
                {
                    "venue_id": venue_id,
                    "code": f"{prefix}{group_index + 1:02d}",
                    "name": f"{name} {group_index + 1:02d}" if count > 1 else name,
                    "tier": tier,
                    "sort_order": sort_order,
                    "price": price_cents,
                    "geometry": json.dumps({
                        "cx": round(600 + math.cos(radians) * radius, 2),
                        "cy": round(450 + math.sin(radians) * radius * 0.72, 2),
                        "width": sector_width,
                        "height": sector_height,
                        "rotation": angle + 90,
                        "ring": tier,
                        "ring_count": tier_counts[tier],
                        "ring_index": ring_index,
                        "shape": "arc",
                        "gap": gap,
                        "seat_w": seat_w,
                        "row_h": row_h,
                    }),
                },
            ).scalar_one()

            seat_rows = []
            # Wider angular step so seats keep a visible gap on the arc.
            angle_step = 0.06
            for row_index in range(row_count):
                row_name = chr(ord("A") + row_index)
                row_radius = 0.22 + row_index * (0.58 / max(row_count, 1))
                for seat_number in range(1, seats_per_row + 1):
                    seat_angle = (seat_number - (seats_per_row + 1) / 2) * angle_step
                    seat_rows.append({
                        "sector_id": sector_id,
                        "row": row_name,
                        "number": seat_number,
                        "geometry": json.dumps({
                            "angle": round(seat_angle, 4),
                            "radius": round(row_radius, 4),
                            "row_depth": row_index,
                            "gap": gap,
                        }),
                    })
            conn.execute(
                sa.text(
                    "INSERT INTO venue_seats (venue_sector_id, row, number, geometry) "
                    "VALUES (:sector_id, :row, :number, CAST(:geometry AS jsonb))"
                ),
                seat_rows,
            )


def upgrade() -> None:
    conn = op.get_bind()
    for template in TEMPLATES:
        _insert_template(conn, template)


def downgrade() -> None:
    # These templates may already be referenced by events; preserve physical data.
    pass
