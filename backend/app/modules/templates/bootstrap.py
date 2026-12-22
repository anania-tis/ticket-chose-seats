"""Inicialização da camada visual dos templates.

- Cria a tabela ``seat_templates`` se não existir.
- Acrescenta as colunas de coordenadas a ``sectors``, ``seats`` e
  ``events.category`` (ALTER TABLE idempotente).
- Gera coordenadas para sectores/assentos existentes que ainda não as tenham
  (disposição em anel em torno do campo, consoante a categoria do evento).
- Preenche a categoria dos eventos a partir do recinto conhecido.
"""
import json
import logging
import math
from pathlib import Path

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.seats.models import Seat
from app.modules.sectors.models import Sector
from app.modules.templates.models import SeatTemplateModel
from app.modules.templates.service import (
    CATALOG_DIR,
    _infer_category,
    backfill_event_categories,
    detect_event_category,
)

logger = logging.getLogger(__name__)

# ViewBox do mapa (em unidades SVG) — alinhado com o frontend.
MAP_WIDTH = 1000
MAP_HEIGHT = 700

# Posição (centro) e orientação de cada sector no anel, por categoria.
# O anel assume um campo no centro; bancadas laterais são verticais.
RING_POSITIONS = {
    "football": [
        {"name": "norte", "x": 500, "y": 128, "rotation": 0},
        {"name": "leste", "x": 838, "y": 350, "rotation": 90},
        {"name": "sul", "x": 500, "y": 572, "rotation": 180},
        {"name": "oeste", "x": 162, "y": 350, "rotation": 270},
    ],
    "basketball": [
        {"name": "norte", "x": 500, "y": 118, "rotation": 0},
        {"name": "leste", "x": 848, "y": 350, "rotation": 90},
        {"name": "sul", "x": 500, "y": 582, "rotation": 180},
        {"name": "oeste", "x": 152, "y": 350, "rotation": 270},
    ],
    "concert": [
        {"name": "palco-frente", "x": 500, "y": 560, "rotation": 180},
        {"name": "lado-esq", "x": 170, "y": 350, "rotation": 270},
        {"name": "lado-dir", "x": 830, "y": 350, "rotation": 90},
        {"name": "balcao", "x": 500, "y": 160, "rotation": 0},
    ],
    "theatre": [
        {"name": "plateia", "x": 500, "y": 260, "rotation": 0},
        {"name": "balcao", "x": 500, "y": 120, "rotation": 0},
    ],
    "other": [
        {"name": "norte", "x": 500, "y": 128, "rotation": 0},
        {"name": "leste", "x": 838, "y": 350, "rotation": 90},
        {"name": "sul", "x": 500, "y": 572, "rotation": 180},
        {"name": "oeste", "x": 162, "y": 350, "rotation": 270},
    ],
}

SEAT_SPACING_X = 16.0
ROW_SPACING_Y = 16.0


def _ensure_columns(engine) -> None:
    """Garante as colunas novas em bases de dados já existentes."""
    inspector = inspect(engine)

    def columns(table: str) -> set[str]:
        if not inspector.has_table(table):
            return set()
        return {column["name"] for column in inspector.get_columns(table)}

    statements: list[str] = []

    if "category" not in columns("events"):
        statements.append(
            "ALTER TABLE events ADD COLUMN IF NOT EXISTS "
            "category VARCHAR(50)"
        )
    if "x" not in columns("sectors"):
        statements.append(
            "ALTER TABLE sectors ADD COLUMN IF NOT EXISTS x DOUBLE PRECISION"
        )
        statements.append(
            "ALTER TABLE sectors ADD COLUMN IF NOT EXISTS y DOUBLE PRECISION"
        )
        statements.append(
            "ALTER TABLE sectors ADD COLUMN IF NOT EXISTS rotation DOUBLE PRECISION "
            "DEFAULT 0 NOT NULL"
        )
    if "x" not in columns("seats"):
        statements.append(
            "ALTER TABLE seats ADD COLUMN IF NOT EXISTS x DOUBLE PRECISION"
        )
        statements.append(
            "ALTER TABLE seats ADD COLUMN IF NOT EXISTS y DOUBLE PRECISION"
        )

    if statements:
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))
        logger.info("Colunas visuais garantidas na base de dados.")


def _sector_block_center(index: int, total: int, category: str) -> dict:
    ring = RING_POSITIONS.get(category, RING_POSITIONS["other"])
    if total <= 0:
        total = 1
    pos = ring[index % len(ring)]
    # Se houver mais sectores do que posições, empilha em anéis.
    layer = index // len(ring)
    offset = layer * 42
    return {
        "x": pos["x"],
        "y": pos["y"] + (offset if pos["y"] > MAP_HEIGHT / 2 else -offset),
        "rotation": pos["rotation"],
    }


def layout_existing_sectors(db: Session) -> int:
    """Preenche coordenadas para eventos reais já existentes."""
    updated = 0

    events = db.scalars(select(Event)).all()
    for event in events:
        sectors = db.scalars(
            select(Sector)
            .where(Sector.event_id == event.id)
            .order_by(Sector.id)
        ).all()

        if not sectors:
            continue

        category = getattr(event, "category", None) or detect_event_category(event)
        changed = False

        for index, sector in enumerate(sectors):
            center = _sector_block_center(index, len(sectors), category)
            target_x = sector.x if sector.x is not None else center["x"]
            target_y = sector.y if sector.y is not None else center["y"]
            target_rotation = (
                sector.rotation if sector.rotation is not None else 0
            )

            if sector.x is None or sector.y is None:
                sector.x = target_x
                sector.y = target_y
                sector.rotation = target_rotation or center["rotation"]
                changed = True

            seats = db.scalars(
                select(Seat)
                .where(Seat.sector_id == sector.id)
                .order_by(Seat.row, Seat.number)
            ).all()

            if any(seat.x is not None for seat in seats):
                continue

            rows = {}
            for seat in seats:
                rows.setdefault(seat.row, []).append(seat)

            row_count = len(rows)
            max_cols = max((len(value) for value in rows.values()), default=1)
            block_width = max_cols * SEAT_SPACING_X
            block_height = row_count * ROW_SPACING_Y

            # Coordenadas relativas ao canto superior esquerdo do bloco,
            # rodadas em torno do centro do sector para ficarem orientadas
            # como uma bancada real.
            rad = math.radians(target_rotation or 0)

            for row_index, (_, row_seats) in enumerate(rows.items()):
                for col_index, seat in enumerate(row_seats):
                    local_x = col_index * SEAT_SPACING_X - block_width / 2
                    local_y = row_index * ROW_SPACING_Y - block_height / 2

                    rotated_x = local_x * math.cos(rad) - local_y * math.sin(rad)
                    rotated_y = local_x * math.sin(rad) + local_y * math.cos(rad)

                    seat.x = round(target_x + rotated_x, 2)
                    seat.y = round(target_y + rotated_y, 2)

            changed = True

        if changed:
            updated += 1

    if updated:
        db.commit()
    return updated


def _catalog_layout_files() -> list[Path]:
    return sorted(CATALOG_DIR.glob("*/*/*/layouts/*.json"))


def _apply_layout_positions(layout: dict, venue_dir: Path) -> bool:
    """Gera coordenadas (sector + assentos) para um layout do catálogo."""
    sectors = layout.get("sectors") or []
    if not sectors:
        return False

    changed = False
    category = layout.get("category") or _infer_category(venue_dir) or "other"
    ring = RING_POSITIONS.get(category, RING_POSITIONS["other"])

    for index, sector in enumerate(sectors):
        if sector.get("x") is not None and sector.get("y") is not None:
            continue

        pos = ring[index % len(ring)]
        layer = index // len(ring)
        center_x = pos["x"]
        center_y = pos["y"] + (
            layer * 42 if pos["y"] > MAP_HEIGHT / 2 else -layer * 42
        )
        rotation = pos["rotation"]

        sector["x"] = float(center_x)
        sector["y"] = float(center_y)
        sector["rotation"] = float(rotation)

        rows = sector.get("rows") or []
        max_cols = max((len(row.get("seats", [])) for row in rows), default=1)
        block_width = max_cols * SEAT_SPACING_X
        block_height = len(rows) * ROW_SPACING_Y

        rad = math.radians(rotation)

        for row_index, row in enumerate(rows):
            for col_index, seat in enumerate(row.get("seats", [])):
                if seat.get("x") is not None and seat.get("y") is not None:
                    continue
                local_x = col_index * SEAT_SPACING_X - block_width / 2
                local_y = row_index * ROW_SPACING_Y - block_height / 2

                rotated_x = local_x * math.cos(rad) - local_y * math.sin(rad)
                rotated_y = local_x * math.sin(rad) + local_y * math.cos(rad)

                seat["x"] = round(center_x + rotated_x, 2)
                seat["y"] = round(center_y + rotated_y, 2)

        changed = True

    if layout.get("category") is None:
        layout["category"] = category
        changed = True

    return changed


def seed_catalog_coordinates() -> int:
    """Garante coordenadas visuais nos layouts JSON do catálogo."""
    updated = 0
    for layout_file in _catalog_layout_files():
        try:
            data = json.loads(layout_file.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue

        venue_dir = layout_file.parent.parent
        if _apply_layout_positions(data, venue_dir):
            layout_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            updated += 1
    return updated


def ensure_visual_layer(engine, db: Session) -> None:
    """Ponto de entrada único chamado no arranque da API."""
    try:
        SeatTemplateModel.__table__.create(bind=engine, checkfirst=True)
        _ensure_columns(engine)
        seed_catalog_coordinates()
        layout_existing_sectors(db)
        backfill_event_categories(db)
    except Exception:  # pragma: no cover - nunca deve impedir o arranque
        logger.exception("Falha ao preparar a camada visual dos templates.")
