"""Refine the basketball arena ring geometry so sectors do not overlap."""

from alembic import op
import sqlalchemy as sa
import math
import json


revision = "8b2e3c4d5f61"
down_revision = "7a1d2f4c8b90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT id, code, tier FROM venue_sectors "
        "WHERE venue_id = (SELECT id FROM venues WHERE key = 'basketball-arena-fedexforum') "
        "ORDER BY sort_order"
    )).mappings().all()
    counts = {"lower": 16, "middle": 16, "upper": 16, "vip": 8}
    seen = {key: 0 for key in counts}
    geometry = {
        "lower": (240, 125, 52),
        "middle": (340, 135, 52),
        "upper": (440, 145, 52),
        "vip": (540, 115, 44),
    }
    for row in rows:
        tier = row["tier"]
        index = seen[tier]
        seen[tier] += 1
        angle = (360 / counts[tier]) * index - 90
        radius, width, height = geometry[tier]
        value = {
            "cx": round(600 + math.cos(math.radians(angle)) * radius, 2),
            "cy": round(450 + math.sin(math.radians(angle)) * radius * .72, 2),
            "width": width,
            "height": height,
            "rotation": angle + 90,
            "ring": tier,
            "shape": "arc",
        }
        conn.execute(sa.text(
            "UPDATE venue_sectors SET geometry = CAST(:geometry AS jsonb) WHERE id = :id"
        ), {"id": row["id"], "geometry": json.dumps(value)})


def downgrade() -> None:
    pass
