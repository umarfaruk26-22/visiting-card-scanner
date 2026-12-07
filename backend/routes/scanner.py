"""Scanner routes: session creation, multi-image upload, OCR processing, reprocessing."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.dependencies import (
    authorize_scan_session,
    generate_safe_filename,
    get_optional_user,
    resolve_system_owner_user,
    validate_and_read_image_upload,
)
from backend.models import AppSetting, CardImage, ScanHistory, ScanSession, User
from backend.schemas import (
    CardImageResponse,
    ScanProcessRequest,
    ScanSessionCreateResponse,
    ScanSessionDetailResponse,
)
from backend.services.auth_service import create_scan_session_token
from backend.services.extraction_service import extract_fields_from_ocr_lines
from backend.services.image_service import preprocess_card_image
from backend.services.ocr_service import OCRService


router = APIRouter(prefix="/api/scan", tags=["Scanner"])


def _get_threshold_settings(db: Session) -> Dict[str, Any]:
    defaults = get_settings()
    rows = {r.setting_key: r.setting_value for r in db.query(AppSetting).all()}
    return {
        "blur_threshold": float(rows.get("blur_threshold", defaults.BLUR_THRESHOLD)),
        "min_width": int(rows.get("min_image_width", defaults.MIN_IMAGE_WIDTH)),
        "min_height": int(rows.get("min_image_height", defaults.MIN_IMAGE_HEIGHT)),
    }


def serialize_card_image(img: CardImage) -> CardImageResponse:
    return CardImageResponse(
        id=img.id,
        session_id=img.session_id,
        card_id=img.card_id,
        side=img.side,
        original_filename=img.original_filename,
        mime_type=img.mime_type,
        file_size_bytes=img.file_size_bytes,
        width=img.width,
        height=img.height,
        blur_score=img.blur_score,
        quality_status=img.quality_status,
        quality_message=img.quality_message,
        ocr_text=img.ocr_text,
        ocr_confidence=img.ocr_confidence,
        image_url=f"/api/files/images/{img.id}?variant=original",
        processed_image_url=(
            f"/api/files/images/{img.id}?variant=processed"
            if img.processed_path
            else None
        ),
        created_at=img.created_at,
    )


def _build_session_detail(session: ScanSession, db: Session) -> ScanSessionDetailResponse:
    images = (
        db.query(CardImage)
        .filter(CardImage.session_id == session.id)
        .order_by(CardImage.id.asc())
        .all()
    )
    quality_warnings = json.loads(session.quality_warnings) if session.quality_warnings else []
    raw_ocr = json.loads(session.raw_ocr_json) if session.raw_ocr_json else {}
    extracted = json.loads(session.extracted_json) if session.extracted_json else {}
    conflicts = json.loads(session.conflicts_json) if session.conflicts_json else {}

    return ScanSessionDetailResponse(
        session_id=session.id,
        status=session.status,
        ocr_status=session.ocr_status,
        image_count=len(images),
        quality_warnings=quality_warnings,
        images=[serialize_card_image(img) for img in images],
        extracted_fields=extracted.get("fields", {}),
        field_confidence=extracted.get("field_confidence", {}),
        conflicts=conflicts,
        raw_ocr_text=raw_ocr.get("combined_text", ""),
        image_ocr_details=raw_ocr.get("image_results", []),
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _get_authorized_session(
    session_id: str,
    user: Optional[User],
    scan_token: Optional[str],
    db: Session,
) -> ScanSession:
    authorize_scan_session(session_id, user, scan_token)
    session = db.query(ScanSession).filter(ScanSession.id == session_id).first()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan session not found",
        )
    if user is not None and user.role != "admin" and session.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this scan session",
        )
    return session


@router.get("/public-settings")
def get_public_scanner_settings(db: Session = Depends(get_db)):
    """Return non-sensitive UI thresholds for the mobile scanner frontend."""
    rows = {r.setting_key: r.setting_value for r in db.query(AppSetting).all()}
    return {
        "auto_compress_client": rows.get("auto_compress_client", "true").lower() == "true",
        "low_confidence_threshold": float(rows.get("low_confidence_threshold", "0.78")),
    }


@router.post("/session", response_model=ScanSessionCreateResponse, status_code=201)
def create_scan_session(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Create a unique temporary scan session for front/back/additional card images."""
    owner = current_user if current_user is not None else resolve_system_owner_user(db)
    session_id = str(uuid.uuid4())
    session = ScanSession(
        id=session_id,
        user_id=owner.id,
        status="created",
        ocr_status="pending",
        image_count=0,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ScanSessionCreateResponse(
        session_id=session.id,
        session_token=create_scan_session_token(session.id),
        status=session.status,
        created_at=session.created_at,
    )


@router.post("/upload")
async def upload_card_images(
    session_id: str = Form(...),
    sides: Optional[str] = Form(default=None),
    files: Optional[List[UploadFile]] = File(default=None),
    files_bracket: Optional[List[UploadFile]] = File(default=None, alias="files[]"),
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Upload one or more visiting card images (front/back/additional) into a session."""
    merged_files = [*(files or []), *(files_bracket or [])]
    if not merged_files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one image file is required",
        )
    files = merged_files

    session = _get_authorized_session(session_id, current_user, x_scan_token, db)
    settings = get_settings()
    thresholds = _get_threshold_settings(db)

    parsed_sides: List[str] = []
    if sides:
        try:
            loaded = json.loads(sides)
            if isinstance(loaded, list):
                parsed_sides = [str(s).lower() for s in loaded]
        except json.JSONDecodeError:
            parsed_sides = [s.strip().lower() for s in sides.split(",") if s.strip()]

    session_dir = settings.upload_path / session.id
    session_dir.mkdir(parents=True, exist_ok=True)

    uploaded_records: List[CardImage] = []
    warnings_list: List[Dict[str, Any]] = (
        json.loads(session.quality_warnings) if session.quality_warnings else []
    )

    for idx, upload in enumerate(files):
        side = parsed_sides[idx] if idx < len(parsed_sides) else ("front" if idx == 0 else "additional")
        if side not in {"front", "back", "additional"}:
            side = "additional"

        raw_bytes, orig_name, norm_ext, verified_mime = await validate_and_read_image_upload(upload)
        stored_name = generate_safe_filename(norm_ext)
        original_path = session_dir / f"orig_{stored_name}"
        processed_path = session_dir / f"proc_{Path(stored_name).stem}.jpg"

        original_path.write_bytes(raw_bytes)

        proc_res = preprocess_card_image(
            original_path=original_path,
            processed_path=processed_path,
            blur_threshold=thresholds["blur_threshold"],
            min_width=thresholds["min_width"],
            min_height=thresholds["min_height"],
        )

        card_img = CardImage(
            session_id=session.id,
            side=side,
            original_filename=orig_name[:255],
            stored_filename=stored_name,
            original_path=str(original_path),
            processed_path=str(processed_path),
            mime_type=verified_mime,
            file_size_bytes=len(raw_bytes),
            width=proc_res.width,
            height=proc_res.height,
            blur_score=proc_res.blur_score,
            quality_status=proc_res.quality_status,
            quality_message=proc_res.quality_message,
        )
        db.add(card_img)
        db.flush()
        uploaded_records.append(card_img)

        if proc_res.quality_status in {"warning", "poor"} and proc_res.quality_message:
            warnings_list.append(
                {
                    "image_id": card_img.id,
                    "side": side,
                    "filename": orig_name,
                    "quality_status": proc_res.quality_status,
                    "blur_score": proc_res.blur_score,
                    "message": proc_res.quality_message,
                }
            )

    total_imgs = db.query(CardImage).filter(CardImage.session_id == session.id).count()
    session.image_count = total_imgs
    session.status = "uploaded"
    session.quality_warnings = json.dumps(warnings_list)
    db.commit()

    return {
        "session_id": session.id,
        "status": session.status,
        "uploaded_count": len(uploaded_records),
        "total_images": total_imgs,
        "quality_warnings": warnings_list,
        "images": [serialize_card_image(img) for img in uploaded_records],
    }


def _execute_session_ocr(
    session: ScanSession,
    user: User,
    db: Session,
    action_name: str,
) -> ScanSessionDetailResponse:
    images = (
        db.query(CardImage)
        .filter(CardImage.session_id == session.id)
        .order_by(CardImage.id.asc())
        .all()
    )
    if not images:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No images uploaded for this scan session",
        )

    session.status = "processing"
    db.commit()

    ocr_service = OCRService.get_instance()
    image_dicts = [
        {
            "id": img.id,
            "side": img.side,
            "original_path": img.original_path,
            "processed_path": img.processed_path,
        }
        for img in images
    ]

    ocr_bundle = ocr_service.process_session_images(image_dicts)

    # Update per-image OCR results for debugging
    by_img_id = {r["image_id"]: r for r in ocr_bundle["image_results"]}
    for img in images:
        r = by_img_id.get(img.id)
        if r:
            img.ocr_text = r["full_text"]
            img.ocr_confidence = r["avg_confidence"]
            img.ocr_boxes_json = json.dumps(r["lines"])

    # Run deterministic fixed-field extraction & merging
    extracted = extract_fields_from_ocr_lines(ocr_bundle["combined_lines"])

    session.ocr_status = ocr_bundle["ocr_status"]
    session.status = (
        "failed" if ocr_bundle["ocr_status"] == "failed" else "ready_for_verification"
    )
    session.raw_ocr_json = json.dumps(
        {
            "combined_text": ocr_bundle["combined_text"],
            "avg_confidence": ocr_bundle["avg_confidence"],
            "processing_ms": ocr_bundle["processing_ms"],
            "image_results": ocr_bundle["image_results"],
            "errors": ocr_bundle["errors"],
        }
    )
    session.extracted_json = json.dumps(
        {
            "fields": extracted["fields"],
            "field_confidence": extracted["field_confidence"],
        }
    )
    session.conflicts_json = json.dumps(extracted["conflicts"])

    history_entry = ScanHistory(
        session_id=session.id,
        user_id=user.id,
        action=action_name,
        ocr_status=ocr_bundle["ocr_status"],
        avg_confidence=ocr_bundle["avg_confidence"],
        processing_ms=ocr_bundle["processing_ms"],
        error_message="; ".join(ocr_bundle["errors"]) if ocr_bundle["errors"] else None,
        details_json=json.dumps(
            {
                "image_count": len(images),
                "line_count": len(ocr_bundle["combined_lines"]),
                "conflicts": extracted["conflicts"],
            }
        ),
    )
    db.add(history_entry)
    db.commit()
    db.refresh(session)

    return _build_session_detail(session, db)


@router.post("/process", response_model=ScanSessionDetailResponse)
def process_scan_session(
    payload: ScanProcessRequest,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Run PaddleOCR and fixed-field extraction across all images in the session."""
    session = _get_authorized_session(payload.session_id, current_user, x_scan_token, db)
    actor = current_user if current_user is not None else resolve_system_owner_user(db)
    return _execute_session_ocr(session, actor, db, action_name="ocr_processed")


@router.get("/{session_id}", response_model=ScanSessionDetailResponse)
def get_scan_session(
    session_id: str,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Fetch scan session images, OCR results, and extracted fields for verification."""
    session = _get_authorized_session(session_id, current_user, x_scan_token, db)
    return _build_session_detail(session, db)


@router.post("/{session_id}/reprocess", response_model=ScanSessionDetailResponse)
def reprocess_scan_session(
    session_id: str,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Re-preprocess images and re-run OCR + extraction for an existing session."""
    session = _get_authorized_session(session_id, current_user, x_scan_token, db)
    actor = current_user if current_user is not None else resolve_system_owner_user(db)
    thresholds = _get_threshold_settings(db)
    images = db.query(CardImage).filter(CardImage.session_id == session.id).all()

    warnings_list: List[Dict[str, Any]] = []
    for img in images:
        orig_p = Path(img.original_path)
        proc_p = Path(img.processed_path) if img.processed_path else orig_p.with_name(f"proc_{orig_p.stem}.jpg")
        if orig_p.exists():
            proc_res = preprocess_card_image(
                original_path=orig_p,
                processed_path=proc_p,
                blur_threshold=thresholds["blur_threshold"],
                min_width=thresholds["min_width"],
                min_height=thresholds["min_height"],
            )
            img.processed_path = str(proc_p)
            img.blur_score = proc_res.blur_score
            img.quality_status = proc_res.quality_status
            img.quality_message = proc_res.quality_message
            if proc_res.quality_status in {"warning", "poor"} and proc_res.quality_message:
                warnings_list.append(
                    {
                        "image_id": img.id,
                        "side": img.side,
                        "filename": img.original_filename,
                        "quality_status": proc_res.quality_status,
                        "blur_score": proc_res.blur_score,
                        "message": proc_res.quality_message,
                    }
                )
    session.quality_warnings = json.dumps(warnings_list)
    db.commit()
    return _execute_session_ocr(session, actor, db, action_name="reprocessed")


@router.delete("/{session_id}/images/{image_id}")
def delete_session_image(
    session_id: str,
    image_id: int,
    x_scan_token: Optional[str] = Header(default=None, alias="X-Scan-Token"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Remove an uploaded image from an active scan session before saving."""
    session = _get_authorized_session(session_id, current_user, x_scan_token, db)
    img = (
        db.query(CardImage)
        .filter(CardImage.id == image_id, CardImage.session_id == session.id)
        .first()
    )
    if not img:
        raise HTTPException(status_code=404, detail="Image not found in session")

    for p_str in (img.original_path, img.processed_path):
        if p_str:
            p = Path(p_str)
            if p.exists():
                p.unlink(missing_ok=True)

    db.delete(img)
    remaining = db.query(CardImage).filter(CardImage.session_id == session.id).count()
    session.image_count = remaining
    db.commit()
    return {"status": "ok", "remaining_images": remaining}
