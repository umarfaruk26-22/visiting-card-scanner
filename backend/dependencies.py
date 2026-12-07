"""FastAPI dependencies for authentication and secure upload validation."""

from io import BytesIO
from pathlib import Path
from typing import Optional, Tuple
import uuid

from fastapi import Cookie, Depends, Header, HTTPException, UploadFile, status
from PIL import Image
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.models import User
from backend.services.auth_service import decode_access_token, verify_scan_session_token


ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
PIL_FORMAT_TO_EXT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


def _extract_token(
    authorization: Optional[str] = Header(default=None),
    access_token_cookie: Optional[str] = Cookie(default=None, alias="access_token"),
) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if access_token_cookie:
        return access_token_cookie.strip()
    return None


def get_optional_user(
    token: Optional[str] = Depends(_extract_token),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Return authenticated active User if valid token is present, else None."""
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "uid" not in payload:
        return None
    user = db.query(User).filter(User.id == int(payload["uid"])).first()
    if not user or not user.is_active:
        return None
    return user


def get_current_user(
    token: Optional[str] = Depends(_extract_token),
    db: Session = Depends(get_db),
) -> User:
    """Resolve authenticated active user or raise 401."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if not payload or "uid" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == int(payload["uid"])).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
        )
    return user


def resolve_system_owner_user(db: Session) -> User:
    """Return the active admin/owner user for public mobile scanner session records."""
    user = db.query(User).filter(User.is_active == True).order_by(User.id.asc()).first()  # noqa: E712
    if not user:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="System owner account not initialized",
        )
    return user


def authorize_scan_session(
    session_id: str,
    current_user: Optional[User],
    scan_token: Optional[str],
) -> None:
    """Allow either an authenticated admin user or a matching signed scan_token."""
    if current_user is not None:
        return
    if verify_scan_session_token(scan_token, session_id):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Valid scan session token or admin login required",
    )


async def validate_and_read_image_upload(
    upload: UploadFile,
) -> Tuple[bytes, str, str, str]:
    """Validate uploaded image extension, MIME type, size, and real image header.

    Returns (raw_bytes, safe_original_name, normalized_ext, verified_mime).
    """
    settings = get_settings()
    original_name = Path(upload.filename or "card.jpg").name
    ext = Path(original_name).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: JPG, JPEG, PNG, WEBP.",
        )

    content_type = (upload.content_type or "").lower()
    if content_type and content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type '{content_type}'. Allowed: JPEG, PNG, WEBP.",
        )

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    raw_bytes = await upload.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{original_name}' is empty.",
        )
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File '{original_name}' exceeds maximum size of {settings.MAX_UPLOAD_MB} MB.",
        )

    # Verify image binary integrity with Pillow
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
            detected_format = (img.format or "").upper()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{original_name}' is not a valid image: {exc}",
        ) from exc

    if detected_format not in PIL_FORMAT_TO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image content format '{detected_format}'.",
        )

    normalized_ext = PIL_FORMAT_TO_EXT[detected_format]
    verified_mime = f"image/{detected_format.lower()}"
    return raw_bytes, original_name, normalized_ext, verified_mime


def generate_safe_filename(ext: str) -> str:
    """Return a non-guessable UUID-based filename."""
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    return f"{uuid.uuid4().hex}{clean_ext.lower()}"
