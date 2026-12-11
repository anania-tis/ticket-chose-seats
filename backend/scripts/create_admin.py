from getpass import getpass

from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.password import hash_password
from app.database.connection import SessionLocal
from app.modules.admins.models import Admin

def create_admin():
    db = SessionLocal()

    try:
        email = input("Email do administrador: ").strip().lower()

        try:
            email = TypeAdapter(EmailStr).validate_python(email)
        except ValidationError:
            print("Endereço de email inválido.")
            return

        existing_admin = db.scalar(
            select(Admin).where(Admin.email == email)
        )

        if existing_admin:
            print("Já existe um administrador com este email.")
            return

        password = getpass("Palavra-passe: ")
        password_confirmation = getpass("Confirmar palavra-passe: ")

        if password != password_confirmation:
            print("As palavras-passe não coincidem.")
            return

        if len(password) < 12:
            print("A palavra-passe deve ter pelo menos 12 caracteres.")
            return

        admin = Admin(
            email=email,
            hashed_password=hash_password(password),
        )

        db.add(admin)
        db.commit()

        print(f"Administrador {email} criado com sucesso.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()