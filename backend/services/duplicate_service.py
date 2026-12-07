"""Duplicate contact detection across mobile numbers, emails, and name + company."""

import re
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.models import VisitingCard
from backend.schemas import DuplicateMatch


def _norm_phone_digits(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) >= 10:
        return digits[-10:]
    return digits if len(digits) >= 7 else None


def _norm_str(val: Optional[str]) -> Optional[str]:
    if not val:
        return None
    cleaned = re.sub(r"\s+", " ", val.strip().lower())
    return cleaned if cleaned else None


def find_duplicate_contacts(
    db: Session,
    full_name: Optional[str] = None,
    company_name: Optional[str] = None,
    mobile_number: Optional[str] = None,
    alternate_number: Optional[str] = None,
    whatsapp_number: Optional[str] = None,
    email: Optional[str] = None,
    alternate_email: Optional[str] = None,
    exclude_id: Optional[int] = None,
) -> List[DuplicateMatch]:
    """Return matching existing contacts with explicit match reasons."""
    target_phones = {
        k
        for k in (
            _norm_phone_digits(mobile_number),
            _norm_phone_digits(alternate_number),
            _norm_phone_digits(whatsapp_number),
        )
        if k
    }
    target_emails = {
        e
        for e in (_norm_str(email), _norm_str(alternate_email))
        if e
    }
    target_name = _norm_str(full_name)
    target_company = _norm_str(company_name)

    if not target_phones and not target_emails and not (target_name and target_company):
        return []

    query = db.query(VisitingCard)
    if exclude_id is not None:
        query = query.filter(VisitingCard.id != exclude_id)

    matches: List[DuplicateMatch] = []
    for card in query.all():
        reasons: List[str] = []

        card_phones = {
            k
            for k in (
                _norm_phone_digits(card.mobile_number),
                _norm_phone_digits(card.alternate_number),
                _norm_phone_digits(card.whatsapp_number),
            )
            if k
        }
        if target_phones & card_phones:
            reasons.append("Matching phone number")

        card_emails = {
            e
            for e in (_norm_str(card.email), _norm_str(card.alternate_email))
            if e
        }
        if target_emails & card_emails:
            reasons.append("Matching email address")

        if (
            target_name
            and target_company
            and _norm_str(card.full_name) == target_name
            and _norm_str(card.company_name) == target_company
        ):
            reasons.append("Matching full name and company name")

        if reasons:
            matches.append(
                DuplicateMatch(
                    id=card.id,
                    full_name=card.full_name,
                    company_name=card.company_name,
                    mobile_number=card.mobile_number,
                    email=card.email,
                    verification_status=card.verification_status,
                    match_reasons=reasons,
                )
            )

    return matches
