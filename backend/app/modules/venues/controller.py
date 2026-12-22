import math

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.venues.models import EventSeat, Venue, VenueSeat, VenueSector
from app.modules.venues.schemas import VenueTemplateCreate


_TIER_LAYOUT = {
    "lower": (280, 78, 44),
    "middle": (390, 102, 46),
    "upper": (500, 126, 48),
    "vip": (580, 92, 36),
}


def get_templates(db: Session) -> list[dict]:
    venues = db.scalars(select(Venue).order_by(Venue.name, Venue.id)).all()
    sectors = db.scalars(
        select(VenueSector).order_by(VenueSector.venue_id, VenueSector.sort_order)
    ).all()
    seat_stats = {
        sector_id: {
            "capacity": capacity,
            "row_count": row_count,
            "seats_per_row": seats_per_row,
        }
        for sector_id, capacity, row_count, seats_per_row in
        db.execute(
            select(
                VenueSeat.venue_sector_id,
                func.count(VenueSeat.id),
                func.count(func.distinct(VenueSeat.row)),
                func.max(VenueSeat.number),
            )
            .group_by(VenueSeat.venue_sector_id)
        ).all()
    }
    sectors_by_venue: dict[int, list[dict]] = {}

    for sector in sectors:
        stats = seat_stats.get(sector.id, {"capacity": 0, "row_count": 0, "seats_per_row": 0})
        sectors_by_venue.setdefault(sector.venue_id, []).append({
            "id": sector.id,
            "code": sector.code,
            "name": sector.name,
            "tier": sector.tier,
            "sort_order": sector.sort_order,
            "price_cents": sector.default_price_cents,
            **stats,
            "geometry": sector.geometry,
        })

    templates = []
    for venue in venues:
        venue_sectors = sectors_by_venue.get(venue.id, [])
        templates.append({
            "id": venue.id,
            "key": venue.key,
            "name": venue.name,
            "category": venue.category,
            "description": venue.description,
            "map_type": venue.map_type,
            "canvas_width": venue.canvas_width,
            "canvas_height": venue.canvas_height,
            "sector_count": len(venue_sectors),
            "capacity": sum(sector["capacity"] for sector in venue_sectors),
            "sectors": venue_sectors,
        })
    return templates


def create_template(db: Session, template_data: VenueTemplateCreate):
    reserved_keys = {"classic-seating", "basketball-arena", "stadium-bowl", "compact-pavilion"}
    if template_data.key in reserved_keys:
        return None
    if db.scalar(select(Venue.id).where(Venue.key == template_data.key)) is not None:
        return None

    tier_counts: dict[str, int] = {}
    for group in template_data.sector_groups:
        tier_counts[group.tier] = tier_counts.get(group.tier, 0) + group.count

    venue = Venue(
        key=template_data.key,
        name=template_data.name,
        category=template_data.category,
        description=template_data.description,
        map_type=template_data.map_type,
        canvas_width=template_data.canvas_width,
        canvas_height=template_data.canvas_height,
        court_geometry={"shape": "basketball-court" if "basketball" in template_data.map_type else "field"},
    )

    try:
        db.add(venue)
        db.flush()

        tier_seen = {tier: 0 for tier in tier_counts}
        sort_order = 0
        for group in template_data.sector_groups:
            tier_total = tier_counts[group.tier]
            ring_radius, sector_width, sector_height = _TIER_LAYOUT[group.tier]
            for group_index in range(group.count):
                ring_index = tier_seen[group.tier]
                tier_seen[group.tier] += 1
                sort_order += 1
                angle = -90 + 360 * (ring_index + 0.5) / tier_total
                radians = math.radians(angle)
                sector = VenueSector(
                    venue_id=venue.id,
                    code=f"{group.code_prefix}{group_index + 1:02d}",
                    name=(
                        f"{group.name_prefix} {group_index + 1:02d}"
                        if group.count > 1
                        else group.name_prefix
                    ),
                    tier=group.tier,
                    sort_order=sort_order,
                    default_price_cents=group.price_cents,
                    geometry={
                        "cx": round(600 + math.cos(radians) * ring_radius, 2),
                        "cy": round(450 + math.sin(radians) * ring_radius * 0.72, 2),
                        "width": sector_width,
                        "height": sector_height,
                        "rotation": angle + 90,
                        "ring": group.tier,
                        "ring_count": tier_total,
                        "ring_index": ring_index,
                        "shape": "arc",
                    },
                )
                db.add(sector)
                db.flush()

                for row_index in range(group.row_count):
                    row_label = chr(ord("A") + row_index)
                    row_radius = 0.22 + row_index * (0.58 / max(group.row_count, 1))
                    for seat_number in range(1, group.seats_per_row + 1):
                        seat_angle = (seat_number - (group.seats_per_row + 1) / 2) * 0.045
                        db.add(VenueSeat(
                            venue_sector_id=sector.id,
                            row=row_label,
                            number=seat_number,
                            geometry={
                                "angle": round(seat_angle, 4),
                                "radius": round(row_radius, 4),
                                "row_depth": row_index,
                            },
                        ))

        db.commit()
        db.refresh(venue)
        return venue
    except Exception:
        db.rollback()
        raise


def _template_sector_definitions(groups) -> list[dict]:
    tier_counts: dict[str, int] = {}
    for group in groups:
        tier_counts[group.tier] = tier_counts.get(group.tier, 0) + group.count

    tier_seen = {tier: 0 for tier in tier_counts}
    definitions = []
    sort_order = 0
    for group in groups:
        tier_total = tier_counts[group.tier]
        ring_radius, sector_width, sector_height = _TIER_LAYOUT[group.tier]
        for group_index in range(group.count):
            ring_index = tier_seen[group.tier]
            tier_seen[group.tier] += 1
            sort_order += 1
            angle = -90 + 360 * (ring_index + 0.5) / tier_total
            radians = math.radians(angle)
            definitions.append({
                "code": f"{group.code_prefix}{group_index + 1:02d}",
                "name": f"{group.name_prefix} {group_index + 1:02d}" if group.count > 1 else group.name_prefix,
                "tier": group.tier,
                "sort_order": sort_order,
                "price_cents": group.price_cents,
                "row_count": group.row_count,
                "seats_per_row": group.seats_per_row,
                "geometry": {
                    "cx": round(600 + math.cos(radians) * ring_radius, 2),
                    "cy": round(450 + math.sin(radians) * ring_radius * 0.72, 2),
                    "width": sector_width,
                    "height": sector_height,
                    "rotation": angle + 90,
                    "ring": group.tier,
                    "ring_count": tier_total,
                    "ring_index": ring_index,
                    "shape": "arc",
                },
            })
    return definitions


def _insert_template_sectors(db: Session, venue: Venue, definitions: list[dict]) -> None:
    for definition in definitions:
        sector = VenueSector(
            venue_id=venue.id,
            code=definition["code"],
            name=definition["name"],
            tier=definition["tier"],
            sort_order=definition["sort_order"],
            default_price_cents=definition["price_cents"],
            geometry=definition["geometry"],
        )
        db.add(sector)
        db.flush()
        for row_index in range(definition["row_count"]):
            row = chr(ord("A") + row_index)
            row_radius = 0.22 + row_index * (0.58 / max(definition["row_count"], 1))
            for number in range(1, definition["seats_per_row"] + 1):
                angle = (number - (definition["seats_per_row"] + 1) / 2) * 0.045
                db.add(VenueSeat(
                    venue_sector_id=sector.id,
                    row=row,
                    number=number,
                    geometry={
                        "angle": round(angle, 4),
                        "radius": round(row_radius, 4),
                        "row_depth": row_index,
                    },
                ))


def update_template(db: Session, venue_id: int, template_data: VenueTemplateCreate):
    venue = db.get(Venue, venue_id)
    if venue is None or venue.key != template_data.key:
        return None

    definitions = _template_sector_definitions(template_data.sector_groups)
    current_sectors = db.scalars(
        select(VenueSector).where(VenueSector.venue_id == venue.id)
    ).all()
    current_by_code = {sector.code: sector for sector in current_sectors}
    requested_by_code = {item["code"]: item for item in definitions}
    current_shapes = {
        sector_id: (row_count, seats_per_row)
        for sector_id, row_count, seats_per_row in db.execute(
            select(
                VenueSeat.venue_sector_id,
                func.count(func.distinct(VenueSeat.row)),
                func.max(VenueSeat.number),
            )
            .join(VenueSector, VenueSector.id == VenueSeat.venue_sector_id)
            .where(VenueSector.venue_id == venue.id)
            .group_by(VenueSeat.venue_sector_id)
        ).all()
    }
    structure_changed = set(current_by_code) != set(requested_by_code)
    if not structure_changed:
        structure_changed = any(
            current_shapes.get(current_by_code[code].id, (0, 0))
            != (definition["row_count"], definition["seats_per_row"])
            for code, definition in requested_by_code.items()
        )

    template_is_used = db.scalar(
        select(EventSeat.id)
        .join(VenueSeat, VenueSeat.id == EventSeat.venue_seat_id)
        .join(VenueSector, VenueSector.id == VenueSeat.venue_sector_id)
        .where(VenueSector.venue_id == venue.id)
        .limit(1)
    ) is not None
    if structure_changed and template_is_used:
        return False

    try:
        venue.name = template_data.name
        venue.category = template_data.category
        venue.description = template_data.description
        venue.map_type = template_data.map_type
        venue.canvas_width = template_data.canvas_width
        venue.canvas_height = template_data.canvas_height
        venue.court_geometry = {
            "shape": "basketball-court" if "basketball" in template_data.map_type else "field"
        }

        if structure_changed:
            sector_ids = select(VenueSector.id).where(VenueSector.venue_id == venue.id)
            db.execute(delete(VenueSeat).where(VenueSeat.venue_sector_id.in_(sector_ids)))
            db.execute(delete(VenueSector).where(VenueSector.venue_id == venue.id))
            db.flush()
            _insert_template_sectors(db, venue, definitions)
        else:
            for definition in definitions:
                sector = current_by_code[definition["code"]]
                sector.name = definition["name"]
                sector.tier = definition["tier"]
                sector.sort_order = definition["sort_order"]
                sector.default_price_cents = definition["price_cents"]
                sector.geometry = definition["geometry"]

        db.commit()
        db.refresh(venue)
        return venue
    except Exception:
        db.rollback()
        raise
