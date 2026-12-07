"""Initialize the MySQL database, tables, default settings, and admin user."""

import json
from pathlib import Path
import sys

from sqlalchemy import create_engine, text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import get_settings
from backend.database import Base, SessionLocal, engine
from backend.models import AppSetting, User
from backend.services.auth_service import hash_password


DEFAULT_APP_SETTINGS = {
    "blur_threshold": "85.0",
    "min_image_width": "400",
    "min_image_height": "250",
    "default_country": "India",
    "auto_compress_client": "true",
    "low_confidence_threshold": "0.78",
}


def init_database() -> None:
    """Create MySQL database if needed, create tables, and seed admin & defaults."""
    settings = get_settings()

    # 1. Ensure database exists (skip gracefully if managed host pre-created DB without global CREATE privilege)
    try:
        server_engine = create_engine(
            settings.server_url_without_db,
            pool_pre_ping=True,
            future=True,
        )
        with server_engine.connect() as conn:
            conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{settings.DB_NAME}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
            conn.commit()
        server_engine.dispose()
    except Exception:
        pass

    # 2. Create all ORM tables
    Base.metadata.create_all(bind=engine)

    # 3. Seed default admin user and default app settings
    with SessionLocal() as db:
        existing_admin = (
            db.query(User)
            .filter(
                (User.username == settings.DEFAULT_ADMIN_USERNAME)
                | (User.email == settings.DEFAULT_ADMIN_EMAIL)
            )
            .first()
        )
        if not existing_admin:
            admin_user = User(
                username=settings.DEFAULT_ADMIN_USERNAME,
                email=settings.DEFAULT_ADMIN_EMAIL,
                full_name=settings.DEFAULT_ADMIN_NAME,
                password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                role="admin",
                is_active=True,
            )
            db.add(admin_user)

        for key, val in DEFAULT_APP_SETTINGS.items():
            existing = db.query(AppSetting).filter(AppSetting.setting_key == key).first()
            if not existing:
                db.add(AppSetting(setting_key=key, setting_value=val))

        db.commit()

    print(
        json.dumps(
            {
                "status": "ok",
                "database": settings.DB_NAME,
                "admin_username": settings.DEFAULT_ADMIN_USERNAME,
            }
        )
    )


if __name__ == "__main__":
    init_database()
