"""Contacts (Visiting Cards) CRUD, search/filter/pagination, and duplicate checking."""

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.dependencies import (
    authorize_scan_session,
    get_current_user,
    get_optional_user,
    resolve_system_owner_user,
)
from backend.models import CardImage, ScanHistory, ScanSession, User, VisitingCard
from backend.routes.scanner import serialize_card_image
from backend.schemas import (
    ContactListResponse,
    DuplicateCheckRequest,
    VisitingCardCreate,
    VisitingCardResponse,
    VisitingCardUpdate,
)
from backend.services.duplicate_service import find_duplicate_contacts


router = APIRouter(prefix="/api/contacts", tags=["Contacts"])

CARD_FIELDS = (
    "full_name",
    "designation",
    "company_name",
    "mobile_number",
    "alternate_number",
    "whatsapp_number",
    "email",
    "alternate_email",
    "website",
    "address",
    "city",
    "state",
    "country",
    "pincode",
    "gst_number",
    "linkedin",
    "instagram",
    "facebook",
    "other_details",
    "verification_status",
)


def serialize_visiting_card(card: VisitingCard) -> VisitingCardResponse:
    conf = {}
    if card.field_confidence_json:
        try:
            conf = json.loads(card.field_confidence_json)
        except json.JSONDecodeError:
            conf = {}

    return VisitingCardResponse(
        id=card.id,
        session_id=card.session_id,
        created_by=card.created_by,
        full_name=card.full_name,
        designation=card.designation,
        company_name=card.company_name,
        mobile_number=card.mobile_number,
        alternate_number=card.alternate_number,
        whatsapp_number=card.whatsapp_number,
        email=card.email,
        alternate_email=card.alternate_email,
        website=card.website,
        address=card.address,
        city=card.city,
        state=card.state,
        country=card.country,
        pincode=card.pincode,
        gst_number=card.gst_number,
        linkedin=card.linkedin,
        instagram=card.instagram,
        facebook=card.facebook,
        other_details=card.other_details,
        verification_status=card.verification_status,  # type: ignore[arg-type]
        raw_ocr_text=card.raw_ocr_text,
        field_confidence=conf,
        ocr_status=card.ocr_status,
        scan_date=card.scan_date,
        created_at=card.created_at,
        updated_at=card.updated_at,
        images=[serialize_card_image(img) for img in (card.images or [])],
    )


@router.post("/check-duplicate")
def check_duplicate_contact(
    payload: DuplicateCheckRequest,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    x_scan_session_id: Optional[str] = Header(default=None, alias="X-Scan-Session-Id"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Check whether mobile, email, or name+company matches an existing contact."""
    if current_user is None:
        if not x_scan_session_id:
            raise HTTPException(status_code=401, detail="Authentication required")
        authorize_scan_session(x_scan_session_id, None, x_scan_token)

    matches = find_duplicate_contacts(
        db=db,
        full_name=payload.full_name,
        company_name=payload.company_name,
        mobile_number=payload.mobile_number,
        alternate_number=payload.alternate_number,
        whatsapp_number=payload.whatsapp_number,
        email=payload.email,
        alternate_email=payload.alternate_email,
        exclude_id=payload.exclude_id,
    )
    return {"has_duplicates": len(matches) > 0, "matches": [m.model_dump() for m in matches]}


@router.post("", response_model=VisitingCardResponse, status_code=201)
def create_contact(
    payload: VisitingCardCreate,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Save verified/draft/manual visiting card into MySQL with duplicate protection."""
    if current_user is None:
        if not payload.session_id:
            raise HTTPException(status_code=401, detail="Admin authentication required for manual create")
        authorize_scan_session(payload.session_id, None, x_scan_token)
        actor = resolve_system_owner_user(db)
    else:
        actor = current_user
    # Update existing contact if user explicitly chose "Update Existing"
    if payload.update_existing_id is not None:
        existing = (
            db.query(VisitingCard)
            .options(selectinload(VisitingCard.images))
            .filter(VisitingCard.id == payload.update_existing_id)
            .first()
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Target contact for update not found")

        for field_name in CARD_FIELDS:
            val = getattr(payload, field_name)
            # Do not overwrite existing non-empty value with empty unless user passed value
            if val is not None:
                setattr(existing, field_name, val)

        if payload.raw_ocr_text:
            existing.raw_ocr_text = payload.raw_ocr_text
        if payload.field_confidence:
            existing.field_confidence_json = json.dumps(payload.field_confidence)

        if payload.session_id:
            session = db.query(ScanSession).filter(ScanSession.id == payload.session_id).first()
            if session:
                session.status = (
                    "draft" if payload.verification_status == "draft" else "verified"
                )
                db.query(CardImage).filter(CardImage.session_id == session.id).update(
                    {"card_id": existing.id}
                )
                db.add(
                    ScanHistory(
                        session_id=session.id,
                        card_id=existing.id,
                        user_id=actor.id,
                        action="updated_existing",
                        ocr_status=session.ocr_status,
                    )
                )

        db.commit()
        db.refresh(existing)
        return serialize_visiting_card(existing)

    # Duplicate detection unless user confirmed force_create
    if not payload.force_create:
        matches = find_duplicate_contacts(
            db=db,
            full_name=payload.full_name,
            company_name=payload.company_name,
            mobile_number=payload.mobile_number,
            alternate_number=payload.alternate_number,
            whatsapp_number=payload.whatsapp_number,
            email=payload.email,
            alternate_email=payload.alternate_email,
        )
        if matches:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Possible duplicate contact detected",
                    "matches": [m.model_dump() for m in matches],
                },
            )

    card_data = {field_name: getattr(payload, field_name) for field_name in CARD_FIELDS}
    session = None
    if payload.session_id:
        session = db.query(ScanSession).filter(ScanSession.id == payload.session_id).first()

    card = VisitingCard(
        **card_data,
        session_id=session.id if session else None,
        created_by=actor.id,
        raw_ocr_text=payload.raw_ocr_text,
        field_confidence_json=(
            json.dumps(payload.field_confidence) if payload.field_confidence else None
        ),
        ocr_status=session.ocr_status if session else payload.ocr_status,
        scan_date=datetime.now(),
    )
    db.add(card)
    db.flush()

    if session:
        session.status = "draft" if payload.verification_status == "draft" else "verified"
        db.query(CardImage).filter(CardImage.session_id == session.id).update(
            {"card_id": card.id}
        )
        db.add(
            ScanHistory(
                session_id=session.id,
                card_id=card.id,
                user_id=actor.id,
                action="saved_draft" if payload.verification_status == "draft" else "verified",
                ocr_status=session.ocr_status,
            )
        )

    db.commit()
    created = (
        db.query(VisitingCard)
        .options(selectinload(VisitingCard.images))
        .filter(VisitingCard.id == card.id)
        .first()
    )
    return serialize_visiting_card(created)


@router.get("", response_model=ContactListResponse)
def list_contacts(
    q: Optional[str] = Query(default=None, description="Search by name, company, mobile, email"),
    verification_status: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    sort_by: str = Query(default="scan_date"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search, filter, sort, and paginate saved visiting card contacts."""
    query = db.query(VisitingCard).options(selectinload(VisitingCard.images))

    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                VisitingCard.full_name.ilike(term),
                VisitingCard.company_name.ilike(term),
                VisitingCard.mobile_number.ilike(term),
                VisitingCard.alternate_number.ilike(term),
                VisitingCard.whatsapp_number.ilike(term),
                VisitingCard.email.ilike(term),
                VisitingCard.alternate_email.ilike(term),
                VisitingCard.city.ilike(term),
            )
        )

    if verification_status and verification_status != "all":
        query = query.filter(VisitingCard.verification_status == verification_status)

    if date_from:
        try:
            dt_from = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(VisitingCard.scan_date >= dt_from)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_from format (YYYY-MM-DD)") from exc

    if date_to:
        try:
            dt_to = datetime.strptime(date_to, "%Y-%m-%d").replace(
                hour=23, minute=59, second=59
            )
            query = query.filter(VisitingCard.scan_date <= dt_to)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_to format (YYYY-MM-DD)") from exc

    sort_col_map = {
        "scan_date": VisitingCard.scan_date,
        "full_name": VisitingCard.full_name,
        "company_name": VisitingCard.company_name,
        "created_at": VisitingCard.created_at,
        "id": VisitingCard.id,
    }
    sort_col = sort_col_map.get(sort_by, VisitingCard.scan_date)
    order_expr = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size

    rows = query.order_by(order_expr, desc(VisitingCard.id)).offset(offset).limit(page_size).all()
    return ContactListResponse(
        items=[serialize_visiting_card(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{contact_id}", response_model=VisitingCardResponse)
def get_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single visiting card contact and its linked images."""
    card = (
        db.query(VisitingCard)
        .options(selectinload(VisitingCard.images))
        .filter(VisitingCard.id == contact_id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Contact not found")
    return serialize_visiting_card(card)


@router.put("/{contact_id}", response_model=VisitingCardResponse)
def update_contact(
    contact_id: int,
    payload: VisitingCardUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a visiting card's fields and verification status."""
    card = (
        db.query(VisitingCard)
        .options(selectinload(VisitingCard.images))
        .filter(VisitingCard.id == contact_id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Contact not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field_name, val in update_data.items():
        if hasattr(card, field_name):
            setattr(card, field_name, val)

    if card.session_id:
        db.add(
            ScanHistory(
                session_id=card.session_id,
                card_id=card.id,
                user_id=current_user.id,
                action="updated",
                ocr_status=card.ocr_status,
            )
        )

    db.commit()
    db.refresh(card)
    return serialize_visiting_card(card)


@router.delete("/{contact_id}")
def delete_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a contact and safely clean up unreferenced uploaded images."""
    card = (
        db.query(VisitingCard)
        .options(selectinload(VisitingCard.images))
        .filter(VisitingCard.id == contact_id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Contact not found")

    for img in list(card.images or []):
        for p_str in (img.original_path, img.processed_path):
            if p_str:
                Path(p_str).unlink(missing_ok=True)
        db.delete(img)

    db.delete(card)
    db.commit()
    return {"status": "ok", "deleted_id": contact_id}
