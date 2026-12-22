import json
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.seats.models import Seat
from app.modules.sectors.models import Sector
from app.modules.templates.models import SeatTemplateModel
from app.modules.templates.schemas import (
    CustomTemplateCreate,
    CustomTemplateSummary,
    LayoutSummary,
    LayoutTemplate,
    SectorTemplate,
    VenueSummary,
)


CATALOG_DIR = Path(__file__).resolve().parents[2] / "template_catalog"


def _validate_identifier(value: str) -> None:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", value):
        raise ValueError("Identificador inválido.")


def _find_venue_dir(venue_id: str) -> Path:
    matches = [
        path
        for path in CATALOG_DIR.glob("*/*/*")
        if path.is_dir() and path.name == venue_id
    ]
    if not matches:
        raise FileNotFoundError("Recinto não encontrado.")
    return matches[0]


def _infer_category(venue_dir: Path) -> str | None:
    """Infere a categoria visual a partir do caminho do catálogo.

    .../template_catalog/sports/football/<venue>  -> "football"
    .../template_catalog/entertainment/concert/<venue> -> "concert"
    """
    try:
        relative = venue_dir.relative_to(CATALOG_DIR).parts
    except ValueError:
        return None

    if len(relative) >= 2:
        top = relative[0]
        second = relative[1].lower()
        if top == "sports":
            if second == "football":
                return "football"
            if second in ("basketball", "basket", "futsal"):
                return "basketball"
        if top == "entertainment":
            if second in ("concert", "music", "concerto"):
                return "concert"
            if second in ("theatre", "theater", "teatro"):
                return "theatre"
    return None


def _infer_venue_category(venue_dir: Path) -> str:
    try:
        relative = venue_dir.relative_to(CATALOG_DIR).parts
    except ValueError:
        return "entertainment"
    if len(relative) >= 2 and relative[0] == "sports":
        return "sports"
    return "entertainment"


def load_layout(venue_id: str, layout_id: str) -> LayoutTemplate:
    _validate_identifier(venue_id)
    _validate_identifier(layout_id)

    venue_dir = _find_venue_dir(venue_id)
    layout_path = venue_dir / "layouts" / f"{layout_id}.json"

    if not layout_path.is_file():
        raise FileNotFoundError("Layout não encontrado.")

    try:
        with layout_path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON inválido: {error}") from error

    if not data.get("category"):
        data["category"] = _infer_category(venue_dir)

    layout = LayoutTemplate.model_validate(data)

    if layout.venue_id != venue_id:
        raise ValueError("O layout não pertence ao recinto indicado.")

    if layout.id != layout_id:
        raise ValueError(
            "O identificador do ficheiro não corresponde ao layout."
        )

    _validate_layout_uniqueness(layout)
    return layout


def _validate_layout_uniqueness(layout: LayoutTemplate) -> None:
    sector_names = [sector.name for sector in layout.sectors]
    if len(sector_names) != len(set(sector_names)):
        raise ValueError("Existem sectores com o mesmo nome no layout.")

    for sector in layout.sectors:
        row_labels = [row.label for row in sector.rows]
        if len(row_labels) != len(set(row_labels)):
            raise ValueError(
                f"Existem filas repetidas no sector '{sector.name}'."
            )
        for row in sector.rows:
            seat_numbers = [seat.number for seat in row.seats]
            if len(seat_numbers) != len(set(seat_numbers)):
                raise ValueError(
                    f"Existem assentos repetidos na fila {row.label} "
                    f"do sector '{sector.name}'."
                )


def list_venues() -> list[VenueSummary]:
    venues = []
    for venue_file in sorted(CATALOG_DIR.glob("*/*/*/venue.json")):
        with venue_file.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)

        venue = VenueSummary.model_validate(data)
        venues.append(venue)
    return venues


def _category_for_venue(venue_id: str) -> str | None:
    try:
        venue_dir = _find_venue_dir(venue_id)
    except FileNotFoundError:
        return None
    return _infer_category(venue_dir)


def load_all_layouts() -> list[LayoutTemplate]:
    layouts: list[LayoutTemplate] = []
    for venue_dir in sorted(CATALOG_DIR.glob("*/*/*")):
        if not venue_dir.is_dir():
            continue
        inferred = _infer_category(venue_dir)
        for layout_file in sorted(venue_dir.glob("layouts/*.json")):
            with layout_file.open("r", encoding="utf-8-sig") as file:
                data = json.load(file)
            if not data.get("category"):
                data["category"] = inferred
            layouts.append(LayoutTemplate.model_validate(data))
    return layouts


def _summarize_layout(layout: LayoutTemplate) -> LayoutSummary:
    sector_count = len(layout.sectors)
    seat_count = sum(
        len(row.seats)
        for sector in layout.sectors
        for row in sector.rows
    )
    return LayoutSummary(
        id=layout.id,
        name=layout.name,
        venue_id=layout.venue_id,
        version=layout.version,
        category=layout.category,
        sector_count=sector_count,
        seat_count=seat_count,
    )


def list_all_layouts() -> list[LayoutSummary]:
    return [_summarize_layout(layout) for layout in load_all_layouts()]


def list_layouts(venue_id: str) -> list[LayoutSummary]:
    _validate_identifier(venue_id)
    venue_dir = _find_venue_dir(venue_id)

    inferred = _infer_category(venue_dir)
    layouts = []
    for layout_file in sorted(venue_dir.glob("layouts/*.json")):
        with layout_file.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
        if not data.get("category"):
            data["category"] = inferred
        layout = LayoutTemplate.model_validate(data)
        layouts.append(_summarize_layout(layout))
    return layouts


# ============================================================
# TEMPLATES PERSONALIZADOS (base de dados)
# ============================================================

def _summarize_custom(template: SeatTemplateModel) -> CustomTemplateSummary:
    sectors = template.sectors or []
    seat_count = sum(
        len(row.get("seats", []))
        for sector in sectors
        for row in sector.get("rows", [])
    )
    return CustomTemplateSummary(
        id=template.id,
        name=template.name,
        category=template.category,
        venue_id=template.venue_id,
        sector_count=len(sectors),
        seat_count=seat_count,
        updated_at=template.updated_at.isoformat()
        if template.updated_at else None,
    )


def list_custom_templates(db: Session) -> list[CustomTemplateSummary]:
    templates = db.scalars(
        select(SeatTemplateModel).order_by(SeatTemplateModel.id)
    ).all()
    return [_summarize_custom(template) for template in templates]


def get_custom_template(db: Session, template_id: int) -> SeatTemplateModel:
    template = db.get(SeatTemplateModel, template_id)
    if template is None:
        raise FileNotFoundError("Template não encontrado.")
    return template


def create_custom_template(
    db: Session, payload: CustomTemplateCreate
) -> SeatTemplateModel:
    sectors = [sector.model_dump() for sector in payload.sectors]
    template = SeatTemplateModel(
        name=payload.name,
        category=payload.category,
        venue_id=payload.venue_id,
        sectors=sectors,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


def update_custom_template(
    db: Session, template_id: int, payload: CustomTemplateCreate
) -> SeatTemplateModel:
    template = get_custom_template(db, template_id)
    template.name = payload.name
    template.category = payload.category
    template.venue_id = payload.venue_id
    template.sectors = [sector.model_dump() for sector in payload.sectors]
    db.commit()
    db.refresh(template)
    return template


def delete_custom_template(db: Session, template_id: int) -> None:
    template = get_custom_template(db, template_id)
    db.delete(template)
    db.commit()


def apply_custom_template_to_event(
    db: Session, event_id: int, template_id: int
) -> list[Sector]:
    template = get_custom_template(db, template_id)
    sectors = [
        SectorTemplate.model_validate(sector)
        for sector in (template.sectors or [])
    ]
    _validate_layout_uniqueness(
        LayoutTemplate(
            id=f"template-{template.id}",
            name=template.name,
            venue_id=template.venue_id or "custom",
            version=1,
            category=template.category,
            sectors=sectors,
        )
    )
    return _apply_sectors_to_event(
        db, event_id, sectors, category=template.category
    )


# ============================================================
# APLICAÇÃO DE LAYOUT A UM EVENTO
# ============================================================

def _apply_sectors_to_event(
    db: Session,
    event_id: int,
    sectors: list[SectorTemplate],
    category: str | None = None,
) -> list[Sector]:
    event = db.get(Event, event_id)
    if event is None:
        raise FileNotFoundError("Evento não encontrado.")

    existing = db.scalars(
        select(Sector).where(Sector.event_id == event_id).limit(1)
    ).first()
    if existing is not None:
        raise ValueError(
            "O evento já possui sectores. Os templates só podem ser "
            "aplicados a eventos sem sectores."
        )

    created_sectors: list[Sector] = []
    try:
        for sector_template in sectors:
            sector = Sector(
                event_id=event_id,
                name=sector_template.name,
                price_cents=sector_template.price_cents,
                x=sector_template.x,
                y=sector_template.y,
                rotation=sector_template.rotation,
            )
            db.add(sector)
            db.flush()

            seats = [
                Seat(
                    sector_id=sector.id,
                    row=row.label,
                    number=seat.number,
                    x=seat.x,
                    y=seat.y,
                )
                for row in sector_template.rows
                for seat in row.seats
            ]
            db.add_all(seats)
            created_sectors.append(sector)

        if category and not event.category:
            event.category = category

        db.commit()
    except Exception:
        db.rollback()
        raise

    for sector in created_sectors:
        db.refresh(sector)

    return created_sectors


def apply_layout_to_event(
    db: Session, event_id: int, venue_id: str, layout_id: str
) -> list[Sector]:
    layout = load_layout(venue_id=venue_id, layout_id=layout_id)
    return _apply_sectors_to_event(
        db, event_id, layout.sectors, category=layout.category
    )


# ============================================================
# GARANTIR QUE A TABELA DE TEMPLATES EXISTE
# ============================================================

def ensure_template_storage(engine) -> None:
    """Cria a tabela de templates personalizados se ainda não existir."""
    SeatTemplateModel.__table__.create(bind=engine, checkfirst=True)


# ============================================================
# DETECÇÃO DE CATEGORIA / RECINTO DO EVENTO
# ============================================================

def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def detect_venue_for_event(event: Event) -> VenueSummary | None:
    """Descobre o recinto do catálogo que corresponde ao evento."""
    venues = list_venues()
    normalized_venue = _normalize(event.venue or "")
    normalized_name = _normalize(event.name or "")

    if not normalized_venue and not normalized_name:
        return None

    for venue in venues:
        if _normalize(venue.name) == normalized_venue:
            return venue

    # Correspondência parcial (ex.: "Estádio 11 de Novembro").
    for venue in venues:
        if normalized_venue and (
            _normalize(venue.name) in normalized_venue
            or normalized_venue in _normalize(venue.name)
        ):
            return venue

    # Tenta pelo nome do evento.
    for venue in venues:
        if normalized_name and _normalize(venue.name) in normalized_name:
            return venue

    return None


def detect_event_category(event: Event) -> str:
    """Determina a categoria visual (futebol, basquetebol, concerto...)."""
    if getattr(event, "category", None):
        return event.category

    venue = detect_venue_for_event(event)
    if venue is not None:
        if venue.sport:
            sport = venue.sport.lower()
            if sport in ("football", "soccer"):
                return "football"
            if sport in ("basketball", "basket"):
                return "basketball"
        if venue.category == "sports":
            return "football"
        if venue.category == "entertainment":
            return "concert"

    text = _normalize(f"{event.name or ''} {event.venue or ''}")
    if any(word in text for word in (
        "futebol", "football", "estádio", "estadio", "estádio", "liga",
        "jogo", "corrida", "match",
    )):
        return "football"
    if any(word in text for word in (
        "basquetebol", "basketball", "basket", "nba",
    )):
        return "basketball"
    if any(word in text for word in (
        "concerto", "concert", "show", "música", "musica", "festival",
    )):
        return "concert"
    if any(word in text for word in (
        "teatro", "theatre", "theater", "ópera", "opera",
    )):
        return "theatre"
    return "other"


def backfill_event_categories(db: Session) -> int:
    """Preenche a categoria dos eventos existentes quando possível."""
    events = db.scalars(select(Event)).all()
    updated = 0
    for event in events:
        if getattr(event, "category", None):
            continue
        venue = detect_venue_for_event(event)
        if venue is not None:
            event.category = detect_event_category(event)
            updated += 1
    if updated:
        db.commit()
    return updated
