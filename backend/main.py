"""FastAPI application entrypoint, OCR singleton lifecycle, protected media & PWA serving."""

import os

# Keep OpenMP / OpenBLAS / OpenCV thread pools bounded for shared hosting LVE limits
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import cv2
from fastapi import Depends, FastAPI, Header, HTTPException, Query

cv2.setNumThreads(1)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from backend.config import BASE_DIR, get_settings
from backend.database import get_db
from backend.dependencies import authorize_scan_session, get_optional_user
from backend.models import CardImage, User
from backend.routes import auth, contacts, dashboard, export, history, scanner
from backend.services.ocr_service import OCRService


FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load PaddleOCR model once at startup so requests reuse the warmed instance."""
    OCRService.preload()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routers
app.include_router(auth.router)
app.include_router(scanner.router)
app.include_router(contacts.router)
app.include_router(dashboard.router)
app.include_router(history.router)
app.include_router(export.router)


@app.get("/api/health")
def health_check():
    """Lightweight health check endpoint."""
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/api/files/images/{image_id}")
def get_protected_card_image(
    image_id: int,
    variant: str = Query(default="original"),
    scan_token: Optional[str] = Query(default=None),
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Serve original or processed card images ONLY to admin or matching scan session."""
    img = db.query(CardImage).filter(CardImage.id == image_id).first()
    if not img:
        if current_user is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        raise HTTPException(status_code=404, detail="Image not found")

    authorize_scan_session(img.session_id, current_user, x_scan_token or scan_token)

    target_str = (
        img.processed_path
        if variant == "processed" and img.processed_path
        else img.original_path
    )
    target_path = Path(target_str)
    if not target_path.exists():
        raise HTTPException(status_code=404, detail="Image file missing on disk")

    media_type = "image/jpeg" if variant == "processed" else img.mime_type
    return FileResponse(path=str(target_path), media_type=media_type)


# Serve PWA root files, Mobile Scanner App (/), and Admin Panel (/admin/)
if FRONTEND_DIR.exists():
    for static_sub in ("css", "js", "assets"):
        sub_dir = FRONTEND_DIR / static_sub
        if sub_dir.exists():
            app.mount(f"/{static_sub}", StaticFiles(directory=str(sub_dir)), name=static_sub)

    @app.get("/manifest.json")
    def pwa_manifest():
        return FileResponse(str(FRONTEND_DIR / "manifest.json"), media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker():
        return FileResponse(str(FRONTEND_DIR / "sw.js"), media_type="application/javascript")

    @app.get("/")
    def root_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/admin")
    @app.get("/admin/")
    def admin_root():
        return FileResponse(str(FRONTEND_DIR / "admin" / "index.html"))

    @app.get("/admin/{page_name}.html")
    def serve_admin_html_page(page_name: str):
        safe_name = Path(page_name).name
        candidate = FRONTEND_DIR / "admin" / f"{safe_name}.html"
        if not candidate.exists():
            return RedirectResponse(url="/admin/login.html")
        return FileResponse(str(candidate))

    @app.get("/admin/{page_name}")
    def serve_admin_clean_page(page_name: str):
        safe_name = Path(page_name).name
        candidate = FRONTEND_DIR / "admin" / f"{safe_name}.html"
        if candidate.exists():
            return FileResponse(str(candidate))
        return RedirectResponse(url="/admin/login.html")

    @app.get("/{page_name}.html")
    def serve_html_page(page_name: str):
        safe_name = Path(page_name).name
        root_candidate = FRONTEND_DIR / f"{safe_name}.html"
        if root_candidate.exists():
            return FileResponse(str(root_candidate))
        admin_candidate = FRONTEND_DIR / "admin" / f"{safe_name}.html"
        if admin_candidate.exists():
            return RedirectResponse(url=f"/admin/{safe_name}.html")
        return RedirectResponse(url="/")
