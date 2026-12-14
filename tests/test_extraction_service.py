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


def test_allcaps_person_with_designation_spaced_phone_and_tagline_guard():
    lines = [
        OCRLine("surati", 0.95, [[700, 80], [820, 80], [820, 115], [700, 115]], [700, 80, 820, 115], 35.0, 97.5, 700.0, "front", 1),
        OCRLine("multiprints", 0.94, [[820, 150], [860, 150], [860, 290], [820, 290]], [820, 150, 860, 290], 140.0, 220.0, 820.0, "front", 1),
        OCRLine("Where Artistry Meets Precision", 0.96, [[320, 420], [720, 420], [720, 448], [320, 448]], [320, 420, 720, 448], 28.0, 434.0, 320.0, "front", 1),
        OCRLine("RIDVAN SURATI", 0.97, [[580, 160], [840, 160], [840, 196], [580, 196]], [580, 160, 840, 196], 36.0, 178.0, 580.0, "back", 2),
        OCRLine("Proprietor", 0.96, [[740, 210], [860, 210], [860, 234], [740, 234]], [740, 210, 860, 234], 24.0, 222.0, 740.0, "back", 2),
        OCRLine("93 28 22 11 51", 0.96, [[680, 330], [880, 330], [880, 358], [680, 358]], [680, 330, 880, 358], 28.0, 344.0, 680.0, "back", 2),
        OCRLine("Nutan Building, Near Tambu Chowki", 0.95, [[400, 370], [750, 370], [750, 394], [400, 394]], [400, 370, 750, 394], 24.0, 382.0, 400.0, "back", 2),
        OCRLine("Jordern Road, Dariyapur, Ahmedabad", 0.95, [[400, 410], [750, 410], [750, 434], [400, 434]], [400, 410, 750, 434], 24.0, 422.0, 400.0, "back", 2),
        OCRLine("ridvansurati@gmail.com", 0.98, [[400, 450], [650, 450], [650, 474], [400, 474]], [400, 450, 650, 474], 24.0, 462.0, 400.0, "back", 2),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["full_name"] == "RIDVAN SURATI"
    assert f["designation"] == "Proprietor"
    assert f["company_name"] == "surati multiprints"
    assert f["mobile_number"] == "9328221151"
    assert f["email"] == "ridvansurati@gmail.com"
    assert f["city"] == "Ahmedabad"
    assert f["state"] == "Gujarat"
    assert "Where Artistry Meets Precision" in (f["other_details"] or "")


def test_mixed_lines_per_segment_whatsapp_degree_filter_and_city_address():
    lines = [
        _mk_line("APEX INFRA TECH", y=40, height=34, side="front"),
        _mk_line("Karan Patel (B.Com) | +91 99999 88888", y=110, height=26, side="front"),
        _mk_line("Managing Partner", y=145, height=22, side="front"),
        _mk_line("Ph: 079-26581234 / WA: +91 98250 11223", y=190, height=22, side="front"),
        _mk_line("305, Titanium City Centre", y=230, height=22, side="front"),
        _mk_line("Satellite, Ahmedabad", y=260, height=22, side="front"),
        _mk_line("Web: apexinfra.tech | Insta: @apex_infra", y=300, height=22, side="front"),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["full_name"] == "Karan Patel"
    assert f["company_name"] == "APEX INFRA TECH"
    assert f["designation"] == "Managing Partner"
    assert f["whatsapp_number"] == "+91 98250 11223"
    assert f["mobile_number"] == "+91 99999 88888"
    assert f["alternate_number"] == "07926581234"
    assert f["website"] == "apexinfra.tech"
    assert f["instagram"] == "@apex_infra"
    assert f["city"] == "Ahmedabad"
    assert "305, Titanium City Centre" in (f["address"] or "")
    assert "Satellite, Ahmedabad" in (f["address"] or "")


def test_prime_air_logo_slogan_guard_and_spatial_address_continuation():
    def box_mk(text, bbox, conf=0.99, side="front", img_id=1):
        x1, y1, x2, y2 = bbox
        return OCRLine(
            text=text,
            confidence=conf,
            box=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            bbox=[float(x1), float(y1), float(x2), float(y2)],
            height=float(y2 - y1),
            y_center=(y1 + y2) / 2.0,
            x_min=float(x1),
            side=side,
            image_id=img_id,
        )

    lines = [
        box_mk("Thandi Hawa,", [550, 136, 796, 192]),
        box_mk("Behtareen Service!", [522, 185, 821, 231]),
        box_mk("PRIME AIR", [151, 295, 680, 372]),
        box_mk("AC SERVICE", [249, 369, 604, 407]),
        box_mk("ANIQ KADIWALA", [826, 355, 1162, 409]),
        box_mk("REPAIR", [163, 433, 242, 464]),
        box_mk("GAS REFILLING", [274, 433, 424, 462]),
        box_mk("CLEANING & MAINTENANCE", [452, 434, 702, 460]),
        box_mk("9727056592", [827, 415, 1163, 476]),
        box_mk("Opp.haji saki masjid", [893, 512, 1137, 549]),
        box_mk("bawahir hall char vaat,", [892, 539, 1159, 574]),
        box_mk("RELIABLE SERVICE", [301, 604, 458, 632]),
        box_mk("Dariyapur,", [960, 570, 1091, 600]),
        box_mk("Ahmedabad, Gujarat 380001", [876, 589, 1182, 632]),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["company_name"] == "PRIME AIR AC SERVICE"
    assert f["full_name"] == "ANIQ KADIWALA"
    assert f["mobile_number"] == "9727056592"
    assert f["city"] == "Ahmedabad"
    assert f["state"] == "Gujarat"
    assert f["pincode"] == "380001"
    assert "Opp.haji saki masjid" in (f["address"] or "")
    assert "bawahir hall char vaat" in (f["address"] or "")
    assert "Dariyapur" in (f["address"] or "")
    assert res["conflicts"].get("company_name") is None


def test_adinath_plastic_catalog_filter_opp_dot_and_delhi_darwaja_state():
    def box_mk(text, bbox, side="front", img_id=1):
        x1, y1, x2, y2 = bbox
        return OCRLine(
            text=text,
            confidence=0.99,
            box=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            bbox=[float(x1), float(y1), float(x2), float(y2)],
            height=float(y2 - y1),
            y_center=(y1 + y2) / 2.0,
            x_min=float(x1),
            side=side,
            image_id=img_id,
        )

    lines = [
        box_mk("Hardik Shah", [214, 477, 429, 532], "front", 1),
        box_mk("Maulik Shah", [627, 484, 817, 531], "front", 1),
        box_mk("9723440532", [179, 540, 438, 589], "front", 1),
        box_mk("9998466680", [588, 538, 820, 584], "front", 1),
        box_mk("Adinath Plastic", [153, 701, 810, 825], "front", 1),
        box_mk("Quality, Service & Satisfaction", [208, 890, 790, 929], "front", 1),
        box_mk("D-1, G.F, Lilamani Trade Center,", [257, 957, 739, 1001], "front", 1),
        box_mk("Opp. Sarkari Litho Press,", [256, 1005, 640, 1053], "front", 1),
        box_mk("Delhi Darwaja, Ahmedabad-380004.", [257, 1052, 815, 1098], "front", 1),
        box_mk("Our Products", [311, 223, 680, 299], "back", 2),
        box_mk("Plastic Bags", [327, 302, 593, 356], "back", 2),
        box_mk("Nonwoven Bags", [327, 351, 659, 404], "back", 2),
        box_mk("Paper Bags", [326, 447, 572, 501], "back", 2),
        box_mk("Box Bag", [325, 493, 502, 549], "back", 2),
        box_mk("adinathplastic@gmail.com", [276, 788, 767, 846], "back", 2),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["company_name"] == "Adinath Plastic"
    assert f["full_name"] == "Hardik Shah"
    assert f["city"] == "Ahmedabad"
    assert f["state"] == "Gujarat"
    assert f["pincode"] == "380004"
    assert "Opp. Sarkari Litho Press" in (f["address"] or "")
    assert res["conflicts"].get("full_name") == ["Hardik Shah", "Maulik Shah"]


def test_email_url_whitespace_healing_and_extended_cities():
    lines = [
        _mk_line("VAPI POLYMERS PVT. LTD.", y=40, height=34, side="front"),
        _mk_line("Suresh Desai", y=110, height=28, side="front"),
        _mk_line("Email: suresh @vapipolymers. com", y=160, height=22, side="front"),
        _mk_line("Web: www. vapipolymers.com", y=200, height=22, side="front"),
        _mk_line("Plot 9, GIDC Phase II, Vapi 396195", y=240, height=22, side="front"),
    ]
    res = extract_fields_from_ocr_lines(lines)
    f = res["fields"]
    assert f["company_name"] == "VAPI POLYMERS PVT. LTD."
    assert f["full_name"] == "Suresh Desai"
    assert f["email"] == "suresh@vapipolymers.com"
    assert f["website"] == "www.vapipolymers.com"
    assert f["city"] == "Vapi"
    assert f["state"] == "Gujarat"
    assert f["pincode"] == "396195"
