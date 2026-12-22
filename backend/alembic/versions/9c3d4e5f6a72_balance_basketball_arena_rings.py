"""Balance ring spacing and sector widths for a legible basketball overview."""

from alembic import op
import sqlalchemy as sa
import math
import json


revision = "9c3d4e5f6a72"
down_revision = "8b2e3c4d5f61"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT id, tier FROM venue_sectors "
        "WHERE venue_id = (SELECT id FROM venues WHERE key = 'basketball-arena-fedexforum') "
        "ORDER BY sort_order"
    )).mappings().all()
    counts = {"lower": 16, "middle": 16, "upper": 16, "vip": 8}
    seen = {key: 0 for key in counts}
    layout = {
        "lower": (280, 78, 44),
        "middle": (390, 102, 46),
        "upper": (500, 126, 48),
        "vip": (580, 92, 36),
    }
    for row in rows:
        tier = row["tier"]
        index = seen[tier]
        seen[tier] += 1
        angle = (360 / counts[tier]) * index - 90
        radius, width, height = layout[tier]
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
