"""Dashboard stats and persistent application settings routes."""

from datetime import datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.dependencies import get_current_user
from backend.models import AppSetting, ScanHistory, ScanSession, User, VisitingCard
from backend.schemas import AppSettingsPayload, DashboardStatsResponse


router = APIRouter(tags=["Dashboard & Settings"])


@router.get("/api/dashboard/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return CRM dashboard overview counts."""
    today_start = datetime.combine(datetime.now().date(), time.min)

    total_cards = db.query(VisitingCard).count()
    verified_contacts = (
        db.query(VisitingCard)
        .filter(VisitingCard.verification_status == "verified")
        .count()
    )
    pending_verification = (
        db.query(VisitingCard)
        .filter(VisitingCard.verification_status == "pending_verification")
        .count()
    )
    draft_contacts = (
        db.query(VisitingCard)
        .filter(VisitingCard.verification_status == "draft")
        .count()
    )
    todays_scans = (
        db.query(ScanSession)
        .filter(ScanSession.created_at >= today_start, ScanSession.image_count > 0)
        .count()
    )
    failed_ocr_scans = (
        db.query(ScanHistory)
        .filter(ScanHistory.ocr_status == "failed")
        .count()
    )

    return DashboardStatsResponse(
        total_cards=total_cards,
        verified_contacts=verified_contacts,
        pending_verification=pending_verification,
        draft_contacts=draft_contacts,
        todays_scans=todays_scans,
        failed_ocr_scans=failed_ocr_scans,
    )


@router.get("/api/settings", response_model=AppSettingsPayload)
def get_app_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return persisted scanner & application settings."""
    defaults = get_settings()
    rows = {r.setting_key: r.setting_value for r in db.query(AppSetting).all()}
    return AppSettingsPayload(
        blur_threshold=float(rows.get("blur_threshold", defaults.BLUR_THRESHOLD)),
        min_image_width=int(rows.get("min_image_width", defaults.MIN_IMAGE_WIDTH)),
        min_image_height=int(rows.get("min_image_height", defaults.MIN_IMAGE_HEIGHT)),
        default_country=rows.get("default_country", "India"),
        auto_compress_client=rows.get("auto_compress_client", "true").lower() == "true",
        low_confidence_threshold=float(rows.get("low_confidence_threshold", "0.78")),
    )


@router.put("/api/settings", response_model=AppSettingsPayload)
def update_app_settings(
    payload: AppSettingsPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update persistent scanner & application settings."""
    updates = {
        "blur_threshold": str(payload.blur_threshold),
        "min_image_width": str(payload.min_image_width),
        "min_image_height": str(payload.min_image_height),
        "default_country": payload.default_country,
        "auto_compress_client": "true" if payload.auto_compress_client else "false",
        "low_confidence_threshold": str(payload.low_confidence_threshold),
    }
    for key, val in updates.items():
        row = db.query(AppSetting).filter(AppSetting.setting_key == key).first()
        if row:
            row.setting_value = val
        else:
            db.add(AppSetting(setting_key=key, setting_value=val))
    db.commit()
    return payload
