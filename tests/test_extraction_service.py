"""Unit tests for deterministic fixed-field extraction and front/back merging."""

from backend.services.extraction_service import extract_fields_from_ocr_lines
from backend.services.ocr_service import OCRLine


def _mk_line(text: str, y: float = 100.0, height: float = 24.0, conf: float = 0.96, side: str = "front") -> OCRLine:
    return OCRLine(
        text=text,
        confidence=conf,
        box=[[10.0, y], [300.0, y], [300.0, y + height], [10.0, y + height]],
        bbox=[10.0, y, 300.0, y + height],
        height=height,
        y_center=y + height / 2.0,
        x_min=10.0,
        side=side,
        image_id=1 if side == "front" else 2,
    )


def test_front_and_back_merge_multiple_phones_emails_and_gst():
    lines = [
        _mk_line("NEXUS DIGITAL SOLUTIONS PVT. LTD.", y=40, height=34, side="front"),
        _mk_line("Ananya Kulkarni", y=130, height=30, side="front"),
        _mk_line("Senior Product Manager", y=170, height=22, side="front"),
        _mk_line("Mob: +91 98765 43210 / 022-26541234", y=80, height=22, side="back"),
        _mk_line("WhatsApp: +91 91234 56789", y=120, height=22, side="back"),
        _mk_line("Email: ananya@nexusdigital.in, sales@nexusdigital.in", y=160, height=22, side="back"),
        _mk_line("Web: www.nexusdigital.in", y=200, height=22, side="back"),
        _mk_line("Plot 42, MIDC Andheri East, Mumbai, Maharashtra 400093", y=240, height=22, side="back"),
        _mk_line("GSTIN: 27AABCN1234F1Z5", y=280, height=22, side="back"),
        _mk_line("https://linkedin.com/in/ananya-kulkarni", y=320, height=22, side="back"),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]

    assert f["company_name"] == "NEXUS DIGITAL SOLUTIONS PVT. LTD."
    assert f["full_name"] == "Ananya Kulkarni"
    assert f["designation"] == "Senior Product Manager"
    assert f["mobile_number"] == "+91 98765 43210"
    assert f["alternate_number"] == "02226541234"
    assert f["whatsapp_number"] == "+91 91234 56789"
    assert f["email"] == "ananya@nexusdigital.in"
    assert f["alternate_email"] == "sales@nexusdigital.in"
    assert f["website"] == "www.nexusdigital.in"
    assert f["pincode"] == "400093"
    assert f["city"] == "Mumbai"
    assert f["state"] == "Maharashtra"
    assert f["country"] == "India"
    assert f["gst_number"] == "27AABCN1234F1Z5"
    assert f["linkedin"] == "https://linkedin.com/in/ananya-kulkarni"


def test_missing_fields_stay_null_and_noisy_line_not_assumed_as_name():
    lines = [
        _mk_line("123456", y=30, conf=0.62, side="front"),
        _mk_line("info@zenithworks.com", y=90, conf=0.95, side="front"),
        _mk_line("+91 99887 76655", y=130, conf=0.94, side="front"),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["full_name"] is None
    assert f["gst_number"] is None
    assert f["website"] is None
    assert f["email"] == "info@zenithworks.com"
    assert f["mobile_number"] == "+91 99887 76655"


def test_conflicting_names_flagged_between_front_and_back():
    lines = [
        _mk_line("Rohan Deshmukh", y=100, height=32, conf=0.96, side="front"),
        _mk_line("Director", y=140, height=22, conf=0.95, side="front"),
        _mk_line("Suresh Deshmukh", y=100, height=28, conf=0.92, side="back"),
    ]
    res = extract_fields_from_ocr_lines(lines)
    assert "full_name" in res["conflicts"]
    assert set(res["conflicts"]["full_name"]) == {"Rohan Deshmukh", "Suresh Deshmukh"}


def test_logo_subtitle_company_merge_and_services_not_picked_as_name():
    lines = [
        OCRLine("GALAXY", 0.98, [[60, 90], [420, 90], [420, 215], [60, 215]], [60, 90, 420, 215], 125.0, 152.5, 60.0, "front", 1),
        OCRLine("Security", 0.99, [[150, 200], [270, 200], [270, 235], [150, 235]], [150, 200, 270, 235], 35.0, 217.5, 150.0, "front", 1),
        OCRLine("Solution", 0.99, [[410, 205], [520, 205], [520, 238], [410, 238]], [410, 205, 520, 238], 33.0, 221.5, 410.0, "front", 1),
        OCRLine("CCTV Camera,", 0.99, [[620, 180], [820, 180], [820, 215], [620, 215]], [620, 180, 820, 215], 35.0, 197.5, 620.0, "front", 1),
        OCRLine("Home Security Solution", 0.99, [[620, 340], [920, 340], [920, 375], [620, 375]], [620, 340, 920, 375], 35.0, 357.5, 620.0, "front", 1),
        OCRLine("98245 37861", 0.99, [[700, 40], [900, 40], [900, 75], [700, 75]], [700, 40, 900, 75], 35.0, 57.5, 700.0, "front", 1),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["company_name"] == "GALAXY Security Solution"
    assert f["full_name"] is None
    assert f["mobile_number"] == "9824537861"
    assert res["conflicts"] == {}
