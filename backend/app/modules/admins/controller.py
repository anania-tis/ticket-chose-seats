from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.password import verify_password
from app.modules.admins.models import Admin


def authenticate_admin(
    db: Session,
    email: str,
    password: str
) -> Admin | None:

    statement = select(Admin).where(
        Admin.email == email.strip().lower()
    )

    admin = db.scalar(statement)

    if not admin:
        return None

    if not verify_password(password, admin.hashed_password):
        return None

    if not admin.is_active:
        return None

    return admin