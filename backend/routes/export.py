"""Excel (.xlsx) export routes."""

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_current_user
from backend.models import User, VisitingCard
from backend.schemas import ExportSelectedRequest
from backend.services.excel_service import build_contacts_workbook_bytes


router = APIRouter(prefix="/api/export", tags=["Excel Export"])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_response(data: bytes, filename_prefix: str) -> Response:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{filename_prefix}_{stamp}.xlsx"
    return Response(
        content=data,
        media_type=XLSX_MIME,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/excel")
def export_excel(
    scope: Literal["all", "verified", "pending", "draft", "date"] = Query(default="all"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export all, verified, pending, draft, or date-wise contacts to Excel (.xlsx)."""
    query = db.query(VisitingCard)

    if scope == "verified":
        query = query.filter(VisitingCard.verification_status == "verified")
    elif scope == "pending":
        query = query.filter(VisitingCard.verification_status == "pending_verification")
    elif scope == "draft":
        query = query.filter(VisitingCard.verification_status == "draft")

    if date_from:
        try:
            dt_from = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(VisitingCard.scan_date >= dt_from)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_from (YYYY-MM-DD)") from exc

    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d").replace(
                hour=23, minute=59, second=59
            )
            query = query.filter(VisitingCard.scan_date <= dt_to)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_to (YYYY-MM-DD)") from exc

    cards = query.order_by(desc(VisitingCard.scan_date), desc(VisitingCard.id)).all()
    xlsx_bytes = build_contacts_workbook_bytes(cards)
    return _xlsx_response(xlsx_bytes, f"visiting_cards_{scope}")


@router.post("/selected")
def export_selected_excel(
    payload: ExportSelectedRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export user-selected visiting card IDs to a formatted Excel (.xlsx) file."""
    cards = (
        db.query(VisitingCard)
        .filter(VisitingCard.id.in_(payload.card_ids))
        .order_by(desc(VisitingCard.scan_date), desc(VisitingCard.id))
        .all()
    )
    if not cards:
        raise HTTPException(status_code=404, detail="No matching contacts found for selection")

    xlsx_bytes = build_contacts_workbook_bytes(cards)
    return _xlsx_response(xlsx_bytes, "visiting_cards_selected")
