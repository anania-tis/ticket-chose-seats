from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.database.connection import get_db
from app.modules.admins import controller
from app.modules.admins.schemas import AdminLogin, TokenResponse


router = APIRouter(
    prefix="/api/admins",
    tags=["Admins"]
)


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: AdminLogin,
    db: Session = Depends(get_db)
):
    admin = controller.authenticate_admin(
        db,
        credentials.email,
        credentials.password
    )

    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou palavra-passe incorrectos",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = create_access_token(str(admin.id))

    return TokenResponse(access_token=access_token)