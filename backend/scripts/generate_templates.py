"""Gera os ficheiros de layouts do catálogo de templates.

Executar a partir de backend/:  python scripts/generate_templates.py

Cada layout inclui a categoria visual (football, basketball, concert,
theatre, other) e coordenadas no viewBox 1000x700 para o sector e para
cada assento, usadas pela vista de cima no frontend.
"""
import json
import math
from pathlib import Path

CATALOG_DIR = Path(__file__).resolve().parents[1] / "app" / "template_catalog"

ROW_LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

MAP_WIDTH = 1000
MAP_HEIGHT = 700
SEAT_SPACING_X = 16
ROW_SPACING_Y = 16

# Posições em anel por categoria (centro do sector + orientação).
RING_POSITIONS = {
    "football": [
        {"x": 500, "y": 128, "rotation": 0},     # norte
        {"x": 838, "y": 350, "rotation": 90},    # leste
        {"x": 500, "y": 572, "rotation": 180},   # sul
        {"x": 162, "y": 350, "rotation": 270},   # oeste
    ],
    "basketball": [
        {"x": 500, "y": 118, "rotation": 0},
        {"x": 848, "y": 350, "rotation": 90},
        {"x": 500, "y": 582, "rotation": 180},
        {"x": 152, "y": 350, "rotation": 270},
    ],
    "concert": [
        {"x": 500, "y": 160, "rotation": 0},
        {"x": 170, "y": 350, "rotation": 270},
        {"x": 830, "y": 350, "rotation": 90},
        {"x": 500, "y": 560, "rotation": 180},
    ],
    "theatre": [
        {"x": 500, "y": 260, "rotation": 0},
        {"x": 500, "y": 120, "rotation": 0},
    ],
    "other": [
        {"x": 500, "y": 128, "rotation": 0},
        {"x": 838, "y": 350, "rotation": 90},
        {"x": 500, "y": 572, "rotation": 180},
        {"x": 162, "y": 350, "rotation": 270},
    ],
}


def build_rows(
    row_count: int,
    seats_per_row: int,
    center_x: float,
    center_y: float,
    rotation: float,
) -> list[dict]:
    rad = math.radians(rotation)
    block_width = seats_per_row * SEAT_SPACING_X
    block_height = row_count * ROW_SPACING_Y

    rows = []
    for row_index in range(row_count):
        seats = []
        for seat_number in range(1, seats_per_row + 1):
            local_x = (seat_number - 1) * SEAT_SPACING_X - block_width / 2
            local_y = row_index * ROW_SPACING_Y - block_height / 2
            rotated_x = local_x * math.cos(rad) - local_y * math.sin(rad)
            rotated_y = local_x * math.sin(rad) + local_y * math.cos(rad)
            seats.append(
                {
                    "number": seat_number,
                    "x": round(center_x + rotated_x, 2),
                    "y": round(center_y + rotated_y, 2),
                }
            )
        rows.append({"label": ROW_LABELS[row_index], "seats": seats})
    return rows


def sector(
    name: str,
    price_cents: int,
    row_count: int,
    seats_per_row: int,
    position: dict,
):
    return {
        "name": name,
        "price_cents": price_cents,
        "x": position["x"],
        "y": position["y"],
        "rotation": position["rotation"],
        "rows": build_rows(
            row_count,
            seats_per_row,
            position["x"],
            position["y"],
            position["rotation"],
        ),
    }


def write_layout(relative_dir: str, layout: dict) -> None:
    target = CATALOG_DIR / relative_dir / "layouts" / f"{layout['id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(layout, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Gerado: {target.relative_to(CATALOG_DIR)}")


def position_for(category: str, index: int) -> dict:
    ring = RING_POSITIONS.get(category, RING_POSITIONS["other"])
    base = ring[index % len(ring)]
    layer = index // len(ring)
    offset = layer * 42
    return {
        "x": base["x"],
        "y": base["y"] + (offset if base["y"] > MAP_HEIGHT / 2 else -offset),
        "rotation": base["rotation"],
    }


def build_sectors(category: str, specs: list[tuple]) -> list[dict]:
    return [
        sector(
            name,
            price_cents,
            row_count,
            seats_per_row,
            position_for(category, index),
        )
        for index, (name, price_cents, row_count, seats_per_row) in enumerate(specs)
    ]


def main() -> None:
    # Estádio 11 de Novembro — futebol
    write_layout(
        "sports/football/estadio_11_de_novembro",
        {
            "id": "football_default",
            "name": "Configuração padrão",
            "venue_id": "estadio_11_de_novembro",
            "version": 1,
            "category": "football",
            "sectors": build_sectors(
                "football",
                [
                    ("Bancada VIP", 2500000, 4, 15),
                    ("Bancada Central", 1500000, 8, 20),
                    ("Bancada Lateral", 1000000, 8, 18),
                    ("Bancada Superior", 500000, 10, 22),
                ],
            ),
        },
    )
    write_layout(
        "sports/football/estadio_11_de_novembro",
        {
            "id": "football_compact",
            "name": "Configuração compacta",
            "venue_id": "estadio_11_de_novembro",
            "version": 1,
            "category": "football",
            "sectors": build_sectors(
                "football",
                [
                    ("Central", 1500000, 5, 12),
                    ("Lateral", 800000, 6, 12),
                ],
            ),
        },
    )

    # Arena Multiusos do Kilamba — basquetebol
    write_layout(
        "sports/basketball/arena_multiusos_kilamba",
        {
            "id": "basketball_default",
            "name": "Configuração padrão",
            "venue_id": "arena_multiusos_kilamba",
            "version": 1,
            "category": "basketball",
            "sectors": build_sectors(
                "basketball",
                [
                    ("Tribuna VIP", 2000000, 3, 12),
                    ("Tribuna Central", 1200000, 8, 16),
                    ("Tribuna Lateral", 700000, 10, 14),
                ],
            ),
        },
    )

    # Centro de Conferências de Belas — concerto
    write_layout(
        "entertainment/concert/ccb",
        {
            "id": "concert_default",
            "name": "Configuração padrão",
            "venue_id": "ccb",
            "version": 1,
            "category": "concert",
            "sectors": build_sectors(
                "concert",
                [
                    ("Plateia VIP", 3000000, 5, 14),
                    ("Plateia", 1800000, 10, 18),
                    ("Balcão", 900000, 6, 20),
                ],
            ),
        },
    )


if __name__ == "__main__":
    main()
