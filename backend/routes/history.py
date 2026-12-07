"""Scan history routes."""

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_current_user
from backend.models import CardImage, ScanHistory, ScanSession, User
from backend.routes.scanner import serialize_card_image
from backend.schemas import ScanHistoryItemResponse, ScanHistoryListResponse


router = APIRouter(prefix="/api/history", tags=["History"])


def _serialize_history(item: ScanHistory) -> ScanHistoryItemResponse:
    details = {}
    if item.details_json:
        try:
            details = json.loads(item.details_json)
        except json.JSONDecodeError:
            details = {}
    return ScanHistoryItemResponse(
        id=item.id,
        session_id=item.session_id,
        card_id=item.card_id,
        user_id=item.user_id,
        action=item.action,
        ocr_status=item.ocr_status,
        avg_confidence=item.avg_confidence,
        processing_ms=item.processing_ms,
        error_message=item.error_message,
        details=details,
        created_at=item.created_at,
    )


@router.get("", response_model=ScanHistoryListResponse)
def list_history(
    ocr_status: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List paginated OCR and scan session history."""
    query = db.query(ScanHistory)
    if ocr_status and ocr_status != "all":
        query = query.filter(ScanHistory.ocr_status == ocr_status)
    if action and action != "all":
        query = query.filter(ScanHistory.action == action)

    total = query.count()
    rows = (
        query.order_by(desc(ScanHistory.created_at), desc(ScanHistory.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ScanHistoryListResponse(
        items=[_serialize_history(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{history_id}")
def get_history_detail(
    history_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get detailed scan history log along with session images and OCR debug data."""
    item = db.query(ScanHistory).filter(ScanHistory.id == history_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="History record not found")

    session = db.query(ScanSession).filter(ScanSession.id == item.session_id).first()
    images = (
        db.query(CardImage)
        .filter(CardImage.session_id == item.session_id)
        .order_by(CardImage.id.asc())
        .all()
    )
    raw_ocr = {}
    if session and session.raw_ocr_json:
        try:
            raw_ocr = json.loads(session.raw_ocr_json)
        except json.JSONDecodeError:
            raw_ocr = {}

    return {
        "history": _serialize_history(item),
        "session_status": session.status if session else None,
        "images": [serialize_card_image(img) for img in images],
        "raw_ocr_text": raw_ocr.get("combined_text", ""),
        "image_ocr_details": raw_ocr.get("image_results", []),
    }
