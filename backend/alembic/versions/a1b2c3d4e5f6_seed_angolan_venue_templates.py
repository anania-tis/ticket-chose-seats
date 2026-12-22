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
# Group tuple: code, name, tier, sectors, rows/sector, seats/row, price in cents.
TEMPLATES = [
    {
        "key": "estadio-11-de-novembro",
        "name": "Estádio Nacional 11 de Novembro",
        "category": "stadium",
        "description": "Layout inicial aproximado com 48.512 lugares (a capacidade pública é referida entre 48.500 e 50.000). Confirmar com a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 16, 26, 48, 50000),
            ("M", "Bancada intermédia", "middle", 16, 26, 38, 35000),
            ("U", "Bancada superior", "upper", 16, 26, 26, 20000),
            ("V", "VIP / Camarote", "vip", 8, 12, 20, 1500000),
        ],
    },
    {
        "key": "arena-do-kilamba",
        "name": "Pavilhão Multiusos do Kilamba (Arena do Kilamba)",
        "category": "basketball",
        "description": "Layout inicial aproximado com 12.720 lugares. Geometria e preços base são editáveis no painel; não representa uma planta oficial de venda.",
        "map_type": "basketball-arena",
        "groups": [
            ("L", "Anel inferior", "lower", 16, 13, 32, 85000),
            ("M", "Anel intermédio", "middle", 16, 12, 30, 55000),
            ("U", "Anel superior", "upper", 8, 2, 19, 30000),
        ],
    },
    {
        "key": "ccb-centro-conferencias-belas",
        "name": "Centro de Conferências de Belas (CCB) — Auditório",
        "category": "conference",
        "description": "Layout inicial em formato teatro com 1.200 lugares; a lotação do CCB varia com a configuração e há referências até 3.000 pessoas. Ajustar ao evento e à planta autorizada.",
        "map_type": "conference-hall",
        "groups": [
            ("A", "Auditório", "lower", 12, 10, 10, 100000),
        ],
    },
    {
        "key": "estadio-nacional-ombaka",
        "name": "Estádio Nacional de Ombaka",
        "category": "stadium",
        "description": "Layout inicial aproximado com 35.072 lugares, baseado na lotação pública de cerca de 35.000. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 16, 20, 40, 50000),
            ("M", "Bancada intermédia", "middle", 16, 20, 32, 35000),
            ("U", "Bancada superior", "upper", 16, 20, 34, 20000),
            ("V", "VIP / Camarote", "vip", 8, 12, 12, 1500000),
        ],
    },
    {
        "key": "estadio-nacional-chiazi",
        "name": "Estádio Nacional do Chiazi",
        "category": "stadium",
        "description": "Layout inicial aproximado com 20.032 lugares, baseado na lotação pública de cerca de 20.000. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 16, 16, 32, 50000),
            ("M", "Bancada intermédia", "middle", 16, 14, 26, 35000),
            ("U", "Bancada superior", "upper", 16, 12, 24, 20000),
            ("V", "VIP / Camarote", "vip", 8, 8, 22, 1500000),
        ],
    },
    {
        "key": "estadio-nacional-tundavala",
        "name": "Estádio Nacional da Tundavala",
        "category": "stadium",
        "description": "Layout inicial aproximado com 21.040 lugares, baseado nas referências públicas de 20.000 a 21.040. Confirmar a planta oficial antes da venda.",
        "map_type": "stadium-bowl",
        "groups": [
            ("L", "Bancada inferior", "lower", 16, 20, 32, 50000),
            ("M", "Bancada intermédia", "middle", 16, 12, 30, 35000),
            ("U", "Bancada superior", "upper", 16, 10, 30, 20000),
            ("V", "VIP / Camarote", "vip", 8, 2, 15, 1500000),
        ],
    },
]

TIER_LAYOUT = {
    "lower": (280, 78, 44),
    "middle": (390, 102, 46),
    "upper": (500, 126, 48),
    "vip": (580, 92, 36),
}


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
    for _prefix, _name, tier, count, _rows, _seats, _price in template["groups"]:
        tier_counts[tier] = tier_counts.get(tier, 0) + count
    tier_seen = {tier: 0 for tier in tier_counts}
    sort_order = 0

    for prefix, name, tier, count, row_count, seats_per_row, price_cents in template["groups"]:
        radius, width, height = TIER_LAYOUT[tier]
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
                        "width": width,
                        "height": height,
                        "rotation": angle + 90,
                        "ring": tier,
                        "ring_count": tier_counts[tier],
                        "ring_index": ring_index,
                        "shape": "arc",
                    }),
                },
            ).scalar_one()

            seat_rows = []
            for row_index in range(row_count):
                row_name = chr(ord("A") + row_index)
                row_radius = 0.22 + row_index * (0.58 / max(row_count, 1))
                for seat_number in range(1, seats_per_row + 1):
                    seat_angle = (seat_number - (seats_per_row + 1) / 2) * 0.045
                    seat_rows.append({
                        "sector_id": sector_id,
                        "row": row_name,
                        "number": seat_number,
                        "geometry": json.dumps({
                            "angle": round(seat_angle, 4),
                            "radius": round(row_radius, 4),
                            "row_depth": row_index,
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
