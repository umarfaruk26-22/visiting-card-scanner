"""Pydantic validation schemas for API requests and responses."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


def _clean_optional_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


# ---------------- Auth ----------------

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ---------------- Scanner ----------------

class ScanSessionCreateResponse(BaseModel):
    session_id: str
    session_token: str
    status: str
    created_at: datetime


class CardImageResponse(BaseModel):
    id: int
    session_id: str
    card_id: Optional[int] = None
    side: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    width: int
    height: int
    blur_score: Optional[float] = None
    quality_status: str
    quality_message: Optional[str] = None
    ocr_text: Optional[str] = None
    ocr_confidence: Optional[float] = None
    image_url: str
    processed_image_url: Optional[str] = None
    created_at: datetime


class ScanProcessRequest(BaseModel):
    session_id: str = Field(..., min_length=8, max_length=36)


class ScanSessionDetailResponse(BaseModel):
    session_id: str
    status: str
    ocr_status: str
    image_count: int
    quality_warnings: List[Dict[str, Any]] = []
    images: List[CardImageResponse] = []
    extracted_fields: Dict[str, Optional[str]] = {}
    field_confidence: Dict[str, float] = {}
    conflicts: Dict[str, List[str]] = {}
    raw_ocr_text: str = ""
    image_ocr_details: List[Dict[str, Any]] = []
    created_at: datetime
    updated_at: datetime


# ---------------- Contacts / Visiting Cards ----------------

class VisitingCardBase(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=160)
    designation: Optional[str] = Field(default=None, max_length=160)
    company_name: Optional[str] = Field(default=None, max_length=200)
    mobile_number: Optional[str] = Field(default=None, max_length=32)
    alternate_number: Optional[str] = Field(default=None, max_length=32)
    whatsapp_number: Optional[str] = Field(default=None, max_length=32)
    email: Optional[str] = Field(default=None, max_length=180)
    alternate_email: Optional[str] = Field(default=None, max_length=180)
    website: Optional[str] = Field(default=None, max_length=255)
    address: Optional[str] = None
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    country: Optional[str] = Field(default=None, max_length=100)
    pincode: Optional[str] = Field(default=None, max_length=20)
    gst_number: Optional[str] = Field(default=None, max_length=25)
    linkedin: Optional[str] = Field(default=None, max_length=255)
    instagram: Optional[str] = Field(default=None, max_length=255)
    facebook: Optional[str] = Field(default=None, max_length=255)
    other_details: Optional[str] = None
    verification_status: Literal["pending_verification", "verified", "draft"] = "verified"

    @field_validator("*", mode="before")
    @classmethod
    def strip_strings(cls, v: Any) -> Any:
        if isinstance(v, str):
            return _clean_optional_str(v)
        return v


class VisitingCardCreate(VisitingCardBase):
    session_id: Optional[str] = Field(default=None, max_length=36)
    raw_ocr_text: Optional[str] = None
    field_confidence: Optional[Dict[str, float]] = None
    ocr_status: str = "success"
    force_create: bool = False
    update_existing_id: Optional[int] = None


class VisitingCardUpdate(VisitingCardBase):
    verification_status: Optional[Literal["pending_verification", "verified", "draft"]] = None


class DuplicateMatch(BaseModel):
    id: int
    full_name: Optional[str] = None
    company_name: Optional[str] = None
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    verification_status: str
    match_reasons: List[str]


class DuplicateCheckRequest(BaseModel):
    full_name: Optional[str] = None
    company_name: Optional[str] = None
    mobile_number: Optional[str] = None
    alternate_number: Optional[str] = None
    whatsapp_number: Optional[str] = None
    email: Optional[str] = None
    alternate_email: Optional[str] = None
    exclude_id: Optional[int] = None


class VisitingCardResponse(VisitingCardBase):
    id: int
    session_id: Optional[str] = None
    created_by: int
    raw_ocr_text: Optional[str] = None
    field_confidence: Dict[str, float] = {}
    ocr_status: str
    scan_date: datetime
    created_at: datetime
    updated_at: datetime
    images: List[CardImageResponse] = []


class ContactListResponse(BaseModel):
    items: List[VisitingCardResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------- Dashboard & History & Export & Settings ----------------

class DashboardStatsResponse(BaseModel):
    total_cards: int
    verified_contacts: int
    pending_verification: int
    draft_contacts: int
    todays_scans: int
    failed_ocr_scans: int


class ScanHistoryItemResponse(BaseModel):
    id: int
    session_id: str
    card_id: Optional[int] = None
    user_id: int
    action: str
    ocr_status: str
    avg_confidence: Optional[float] = None
    processing_ms: Optional[int] = None
    error_message: Optional[str] = None
    details: Dict[str, Any] = {}
    created_at: datetime


class ScanHistoryListResponse(BaseModel):
    items: List[ScanHistoryItemResponse]
    total: int
    page: int
    page_size: int


class ExportSelectedRequest(BaseModel):
    card_ids: List[int] = Field(..., min_length=1)


class AppSettingsPayload(BaseModel):
    blur_threshold: float = Field(default=85.0, ge=10.0, le=500.0)
    min_image_width: int = Field(default=400, ge=100, le=4000)
    min_image_height: int = Field(default=250, ge=100, le=4000)
    default_country: str = Field(default="India", max_length=80)
    auto_compress_client: bool = True
    low_confidence_threshold: float = Field(default=0.78, ge=0.1, le=0.99)
