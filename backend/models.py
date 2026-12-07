"""SQLAlchemy ORM models matching database/schema.sql."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.mysql import INTEGER as MYSQL_INT
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


UNSIGNED_INT = Integer().with_variant(MYSQL_INT(unsigned=True), "mysql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(UNSIGNED_INT, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="admin")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ScanSession(Base):
    __tablename__ = "scan_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        UNSIGNED_INT, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="created")
    ocr_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    image_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_warnings: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    raw_ocr_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    extracted_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    conflicts_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    images: Mapped[list["CardImage"]] = relationship(
        "CardImage", back_populates="session", cascade="all, delete-orphan"
    )


class VisitingCard(Base):
    __tablename__ = "visiting_cards"

    id: Mapped[int] = mapped_column(UNSIGNED_INT, primary_key=True, autoincrement=True)
    session_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("scan_sessions.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    created_by: Mapped[int] = mapped_column(
        UNSIGNED_INT, ForeignKey("users.id", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False
    )

    # Personal Information
    full_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    designation: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    company_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    # Contact Information (VARCHAR to preserve +91 and leading zeros)
    mobile_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    alternate_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    whatsapp_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    alternate_email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)

    # Business Information
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    pincode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    gst_number: Mapped[Optional[str]] = mapped_column(String(25), nullable=True)

    # Social Media
    linkedin: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    instagram: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    facebook: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Additional & System Information
    other_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_ocr_text: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    field_confidence_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_verification"
    )
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    scan_date: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    images: Mapped[list["CardImage"]] = relationship(
        "CardImage", back_populates="card"
    )

    __table_args__ = (
        Index("idx_vc_full_name", "full_name"),
        Index("idx_vc_company_name", "company_name"),
        Index("idx_vc_mobile_number", "mobile_number"),
        Index("idx_vc_email", "email"),
        Index("idx_vc_verification_status", "verification_status"),
        Index("idx_vc_scan_date", "scan_date"),
    )


class CardImage(Base):
    __tablename__ = "card_images"

    id: Mapped[int] = mapped_column(UNSIGNED_INT, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("scan_sessions.id", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    card_id: Mapped[Optional[int]] = mapped_column(
        UNSIGNED_INT,
        ForeignKey("visiting_cards.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    side: Mapped[str] = mapped_column(String(24), nullable=False, default="front")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_path: Mapped[str] = mapped_column(String(500), nullable=False)
    processed_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(UNSIGNED_INT, nullable=False, default=0)
    width: Mapped[int] = mapped_column(UNSIGNED_INT, nullable=False, default=0)
    height: Mapped[int] = mapped_column(UNSIGNED_INT, nullable=False, default=0)
    blur_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    quality_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_text: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ocr_boxes_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    session: Mapped["ScanSession"] = relationship("ScanSession", back_populates="images")
    card: Mapped[Optional["VisitingCard"]] = relationship("VisitingCard", back_populates="images")


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id: Mapped[int] = mapped_column(UNSIGNED_INT, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("scan_sessions.id", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    card_id: Mapped[Optional[int]] = mapped_column(
        UNSIGNED_INT,
        ForeignKey("visiting_cards.id", ondelete="SET NULL", onupdate="CASCADE"),
        nullable=True,
    )
    user_id: Mapped[int] = mapped_column(
        UNSIGNED_INT, ForeignKey("users.id", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False)
    avg_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    processing_ms: Mapped[Optional[int]] = mapped_column(UNSIGNED_INT, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details_json: Mapped[Optional[str]] = mapped_column(
        Text().with_variant(LONGTEXT, "mysql"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class AppSetting(Base):
    __tablename__ = "app_settings"

    setting_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
