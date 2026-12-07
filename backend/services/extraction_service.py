"""Deterministic, rule-based visiting card field extraction & multi-image merging.

No paid external AI APIs are used. Extraction relies on regex patterns,
configurable keyword dictionaries, spatial/font-height heuristics, and
conflict-aware front/back merging.
"""

from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.services.ocr_service import OCRLine


# ---------------- Configurable Dictionaries ----------------

DESIGNATION_KEYWORDS: Tuple[str, ...] = (
    "managing director",
    "executive director",
    "director",
    "chief executive officer",
    "ceo",
    "cto",
    "cfo",
    "coo",
    "cmo",
    "founder",
    "co-founder",
    "cofounder",
    "managing partner",
    "partner",
    "proprietor",
    "owner",
    "chairman",
    "chairperson",
    "vice president",
    "vp",
    "president",
    "general manager",
    "assistant general manager",
    "agm",
    "dgm",
    "senior manager",
    "project manager",
    "sales manager",
    "marketing manager",
    "operations manager",
    "branch manager",
    "area manager",
    "regional manager",
    "manager",
    "assistant manager",
    "team lead",
    "tech lead",
    "lead engineer",
    "senior engineer",
    "software engineer",
    "engineer",
    "architect",
    "principal",
    "consultant",
    "advisor",
    "advocate",
    "chartered accountant",
    "company secretary",
    "physician",
    "surgeon",
    "dentist",
    "specialist",
    "head of",
    "business development",
    "sales executive",
    "marketing executive",
    "accountant",
    "coordinator",
    "supervisor",
    "officer",
    "authorized dealer",
    "distributor",
    "freelancer",
    "designer",
    "developer",
)

COMPANY_SUFFIXES: Tuple[str, ...] = (
    "pvt. ltd.",
    "pvt ltd",
    "pvt.ltd.",
    "private limited",
    "p. ltd.",
    "ltd.",
    "limited",
    "llp",
    "l.l.p.",
    "inc.",
    "inc",
    "corp.",
    "corporation",
    "llc",
    "gmbh",
    "technologies",
    "technology",
    "solutions",
    "solution",
    "systems",
    "system",
    "services",
    "service",
    "enterprises",
    "enterprise",
    "industries",
    "industry",
    "traders",
    "trading",
    "associates",
    "consultants",
    "consultant",
    "consultancy",
    "exports",
    "export",
    "imports",
    "import",
    "logistics",
    "infrastructures",
    "infra",
    "builders",
    "developers",
    "constructions",
    "studio",
    "studios",
    "agency",
    "agencies",
    "works",
    "group",
    "holdings",
    "pharma",
    "healthcare",
    "hospital",
    "clinic",
    "motors",
    "automobiles",
    "jewellers",
    "textiles",
    "electronics",
    "electricals",
    "engineering",
    "engineers",
    "hardware",
    "machinery",
    "packaging",
    "communications",
    "digital",
    "ventures",
    "labs",
    "laboratory",
    "& co.",
    "& co",
    "& sons",
    "brothers",
)

NON_PERSON_KEYWORDS: Tuple[str, ...] = (
    "security",
    "camera",
    "cctv",
    "computer",
    "laptop",
    "server",
    "network",
    "nertwork",
    "attendance",
    "machine",
    "intruder",
    "alarm",
    "alaram",
    "pa system",
    "home",
    "office",
    "laser",
    "printer",
    "all type",
    "all types",
    "since",
    "estd",
    "established",
    "sales",
    "support",
    "repair",
    "repairs",
    "spare",
    "spares",
    "parts",
    "product",
    "products",
    "supply",
    "supplier",
    "suppliers",
    "wholesale",
    "retail",
    "store",
    "shop",
    "mart",
    "center",
    "centre",
    "hub",
    "zone",
    "point",
    "world",
    "care",
    "print",
    "printing",
    "graphics",
    "design",
    "designs",
    "interior",
    "interiors",
    "software",
    "electrical",
    "electronic",
    "authorized",
    "authorised",
    "specialist",
    "specialists",
    "available",
    "certified",
    "quality",
    "welcome",
    "thank you",
    "visiting card",
    "business card",
    "contact us",
    "scan me",
)

ADDRESS_KEYWORDS: Tuple[str, ...] = (
    "plot",
    "flat",
    "floor",
    "flr",
    "wing",
    "bldg",
    "building",
    "tower",
    "complex",
    "arcade",
    "plaza",
    "mall",
    "chambers",
    "house",
    "nagar",
    "colony",
    "vihar",
    "enclave",
    "extension",
    "extn",
    "phase",
    "sector",
    "block",
    "lane",
    "street",
    "st.",
    "road",
    "rd.",
    "marg",
    "avenue",
    "ave",
    "highway",
    "cross",
    "main",
    "chowk",
    "bazaar",
    "bazar",
    "market",
    "near",
    "opp.",
    "opposite",
    "behind",
    "beside",
    "above",
    "ground",
    "industrial area",
    "midc",
    "gidc",
    "estate",
    "dist.",
    "district",
    "taluka",
    "tehsil",
    "po box",
    "p.o.",
    "pin",
    "pincode",
    "zip",
    "office no",
    "shop no",
    "suite",
    "gala no",
)

INDIAN_STATES: Dict[str, str] = {
    "andhra pradesh": "Andhra Pradesh",
    "arunachal pradesh": "Arunachal Pradesh",
    "assam": "Assam",
    "bihar": "Bihar",
    "chhattisgarh": "Chhattisgarh",
    "goa": "Goa",
    "gujarat": "Gujarat",
    "haryana": "Haryana",
    "himachal pradesh": "Himachal Pradesh",
    "jharkhand": "Jharkhand",
    "karnataka": "Karnataka",
    "kerala": "Kerala",
    "madhya pradesh": "Madhya Pradesh",
    "maharashtra": "Maharashtra",
    "manipur": "Manipur",
    "meghalaya": "Meghalaya",
    "mizoram": "Mizoram",
    "nagaland": "Nagaland",
    "odisha": "Odisha",
    "orissa": "Odisha",
    "punjab": "Punjab",
    "rajasthan": "Rajasthan",
    "sikkim": "Sikkim",
    "tamil nadu": "Tamil Nadu",
    "tamilnadu": "Tamil Nadu",
    "telangana": "Telangana",
    "tripura": "Tripura",
    "uttar pradesh": "Uttar Pradesh",
    "uttarakhand": "Uttarakhand",
    "west bengal": "West Bengal",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi NCR",
    "chandigarh": "Chandigarh",
    "puducherry": "Puducherry",
    "jammu & kashmir": "Jammu & Kashmir",
    "jammu and kashmir": "Jammu & Kashmir",
    "ladakh": "Ladakh",
}

STATE_ABBR_MAP: Dict[str, str] = {
    "mh": "Maharashtra",
    "dl": "Delhi",
    "ka": "Karnataka",
    "tn": "Tamil Nadu",
    "gj": "Gujarat",
    "up": "Uttar Pradesh",
    "rj": "Rajasthan",
    "wb": "West Bengal",
    "ts": "Telangana",
    "ap": "Andhra Pradesh",
    "mp": "Madhya Pradesh",
    "hr": "Haryana",
    "pb": "Punjab",
    "kl": "Kerala",
}

MAJOR_CITIES: Dict[str, Tuple[str, Optional[str]]] = {
    "mumbai": ("Mumbai", "Maharashtra"),
    "navi mumbai": ("Navi Mumbai", "Maharashtra"),
    "thane": ("Thane", "Maharashtra"),
    "pune": ("Pune", "Maharashtra"),
    "nagpur": ("Nagpur", "Maharashtra"),
    "nashik": ("Nashik", "Maharashtra"),
    "aurangabad": ("Aurangabad", "Maharashtra"),
    "delhi": ("Delhi", "Delhi"),
    "new delhi": ("New Delhi", "Delhi"),
    "noida": ("Noida", "Uttar Pradesh"),
    "greater noida": ("Greater Noida", "Uttar Pradesh"),
    "ghaziabad": ("Ghaziabad", "Uttar Pradesh"),
    "lucknow": ("Lucknow", "Uttar Pradesh"),
    "kanpur": ("Kanpur", "Uttar Pradesh"),
    "varanasi": ("Varanasi", "Uttar Pradesh"),
    "agra": ("Agra", "Uttar Pradesh"),
    "gurgaon": ("Gurugram", "Haryana"),
    "gurugram": ("Gurugram", "Haryana"),
    "faridabad": ("Faridabad", "Haryana"),
    "bengaluru": ("Bengaluru", "Karnataka"),
    "bangalore": ("Bengaluru", "Karnataka"),
    "mysuru": ("Mysuru", "Karnataka"),
    "mysore": ("Mysuru", "Karnataka"),
    "mangalore": ("Mangaluru", "Karnataka"),
    "hyderabad": ("Hyderabad", "Telangana"),
    "secunderabad": ("Secunderabad", "Telangana"),
    "chennai": ("Chennai", "Tamil Nadu"),
    "coimbatore": ("Coimbatore", "Tamil Nadu"),
    "madurai": ("Madurai", "Tamil Nadu"),
    "ahmedabad": ("Ahmedabad", "Gujarat"),
    "surat": ("Surat", "Gujarat"),
    "vadodara": ("Vadodara", "Gujarat"),
    "rajkot": ("Rajkot", "Gujarat"),
    "gandhinagar": ("Gandhinagar", "Gujarat"),
    "kolkata": ("Kolkata", "West Bengal"),
    "jaipur": ("Jaipur", "Rajasthan"),
    "udaipur": ("Udaipur", "Rajasthan"),
    "jodhpur": ("Jodhpur", "Rajasthan"),
    "indore": ("Indore", "Madhya Pradesh"),
    "bhopal": ("Bhopal", "Madhya Pradesh"),
    "chandigarh": ("Chandigarh", "Chandigarh"),
    "ludhiana": ("Ludhiana", "Punjab"),
    "amritsar": ("Amritsar", "Punjab"),
    "kochi": ("Kochi", "Kerala"),
    "thiruvananthapuram": ("Thiruvananthapuram", "Kerala"),
    "bhubaneswar": ("Bhubaneswar", "Odisha"),
    "patna": ("Patna", "Bihar"),
    "ranchi": ("Ranchi", "Jharkhand"),
    "raipur": ("Raipur", "Chhattisgarh"),
    "guwahati": ("Guwahati", "Assam"),
    "visakhapatnam": ("Visakhapatnam", "Andhra Pradesh"),
    "vijayawada": ("Vijayawada", "Andhra Pradesh"),
    "dehradun": ("Dehradun", "Uttarakhand"),
    "panaji": ("Panaji", "Goa"),
    "dubai": ("Dubai", None),
    "abu dhabi": ("Abu Dhabi", None),
    "singapore": ("Singapore", None),
    "london": ("London", None),
    "new york": ("New York", None),
}

COUNTRIES: Dict[str, str] = {
    "india": "India",
    "u.a.e": "UAE",
    "uae": "UAE",
    "united arab emirates": "UAE",
    "u.s.a": "USA",
    "usa": "USA",
    "united states": "USA",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "united kingdom": "United Kingdom",
    "singapore": "Singapore",
    "canada": "Canada",
    "australia": "Australia",
    "germany": "Germany",
}

NAME_PREFIXES = ("mr.", "mr", "mrs.", "mrs", "ms.", "ms", "miss", "dr.", "dr", "prof.", "er.", "ca", "adv.", "shri")


# ---------------- Regex Patterns ----------------

EMAIL_RE = re.compile(
    r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b"
)
GSTIN_RE = re.compile(
    r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b",
    re.IGNORECASE,
)
PINCODE_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
PHONE_RE = re.compile(
    r"(?:(?:\+|00)\d{1,3}[\s\-.]?)?(?:\(?\d{2,5}\)?[\s\-.]?)?\d{3,5}[\s\-.]?\d{3,5}(?:[\s\-.]?\d{2,5})?"
)
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s,;<>\"')]+|\b[a-zA-Z0-9\-]+\.(?:com|in|co\.in|org|net|io|ai|biz|info|co|edu|gov|org\.in|net\.in)\b(?:/[^\s,;<>\"')]*)?",
    re.IGNORECASE,
)
WHATSAPP_HINT_RE = re.compile(r"\b(whatsapp|whats\s*app|w/?a)\b", re.IGNORECASE)
PHONE_LABEL_RE = re.compile(
    r"\b(mob(?:ile)?|cell|ph(?:one)?|tel(?:ephone)?|call|contact|office|off|res|direct|fax)\b[:.\-\s]*",
    re.IGNORECASE,
)
EMAIL_LABEL_RE = re.compile(r"\b(e-?mail|mail)\b[:.\-\s]*", re.IGNORECASE)
WEB_LABEL_RE = re.compile(r"\b(web(?:site)?|url|visit\s*us)\b[:.\-\s]*", re.IGNORECASE)
GST_LABEL_RE = re.compile(r"\b(gst(?:in)?(?:\s*no\.?)?)\b[:.\-\s]*", re.IGNORECASE)


@dataclass
class CandidateItem:
    value: str
    confidence: float
    side: str


def _normalize_phone(raw: str) -> Optional[str]:
    """Validate and format a candidate phone number while keeping +91 or leading 0."""
    cleaned = re.sub(r"[^\d+]", "", raw.strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    digits_only = re.sub(r"\D", "", cleaned)
    # Reject unlikely short/long numeric tokens (e.g. years, pin codes, GST digits)
    if len(digits_only) < 8 or len(digits_only) > 15:
        return None
    # Reject 6-digit pincode or consecutive repeated garbage
    if len(set(digits_only)) <= 2:
        return None

    # Format Indian numbers neatly while preserving +91 or leading 0
    if cleaned.startswith("+91") and len(digits_only) == 12:
        return f"+91 {digits_only[2:7]} {digits_only[7:]}"
    if digits_only.startswith("91") and len(digits_only) == 12 and "+" in raw:
        return f"+91 {digits_only[2:7]} {digits_only[7:]}"
    if cleaned.startswith("+"):
        return cleaned
    if len(digits_only) == 10 and digits_only[0] in "6789":
        return digits_only
    if len(digits_only) == 11 and digits_only.startswith("0"):
        return digits_only
    # Landline or formatted number
    return re.sub(r"\s+", " ", raw.strip())


def _phone_dedupe_key(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def _clean_url(raw: str) -> str:
    url = raw.strip().rstrip(".,;:|)")
    if url.lower().startswith("http://") or url.lower().startswith("https://"):
        return url
    return url


def _is_designation_line(text: str) -> bool:
    low = f" {text.lower().strip()} "
    for kw in DESIGNATION_KEYWORDS:
        if re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", low):
            return True
    return False


def _is_company_line(text: str) -> bool:
    low = f" {text.lower().strip()} "
    for suf in COMPANY_SUFFIXES:
        if re.search(rf"(?<![a-z]){re.escape(suf)}(?![a-z])", low):
            return True
    return False


def _is_address_line(text: str) -> bool:
    low = text.lower()
    if PINCODE_RE.search(text):
        return True
    if any(re.search(rf"\b{re.escape(kw)}\b", low) for kw in ADDRESS_KEYWORDS):
        return True
    if any(re.search(rf"\b{re.escape(st)}\b", low) for st in INDIAN_STATES):
        return True
    # Multiple comma-separated address segments with digits
    if text.count(",") >= 2 and re.search(r"\d", text):
        return True
    return False


def _extract_location_from_text(
    lines_text: List[str],
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Extract (pincode, city, state, country) from address/card lines."""
    pincode: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None

    joined = " \n ".join(lines_text)
    low_joined = joined.lower()

    # Check explicit PIN code (avoid picking numbers from phone lines unless labeled)
    for line in lines_text:
        if PHONE_RE.search(line) and not (
            "pin" in line.lower() or "," in line or any(st in line.lower() for st in INDIAN_STATES)
        ):
            # Might be a phone line; skip raw 6-digit match unless clearly pin/address
            if _normalize_phone(line):
                continue
        # Remove phone/GST segments before searching for 6-digit PIN
        scrubbed = GSTIN_RE.sub(" ", line)
        scrubbed = re.sub(r"(?:\+91[\s\-]?)?\b[6-9]\d{4}[\s\-]?\d{5}\b", " ", scrubbed)
        # Also handle spaced PIN codes like "400 001"
        spaced_pin = re.search(r"(?<!\d)([1-9]\d{2})\s(\d{3})(?!\d)", scrubbed)
        if spaced_pin:
            pincode = f"{spaced_pin.group(1)}{spaced_pin.group(2)}"
            break
        m = PINCODE_RE.search(scrubbed)
        if m:
            pincode = m.group(1)
            break

    for c_key, c_val in COUNTRIES.items():
        if re.search(rf"\b{re.escape(c_key)}\b", low_joined):
            country = c_val
            break

    for st_key, st_val in sorted(INDIAN_STATES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(st_key)}\b", low_joined):
            state = st_val
            if not country:
                country = "India"
            break

    if not state:
        # Check uppercase state codes near pincode, e.g. "Mumbai - 400001 (MH)"
        for abbr, st_val in STATE_ABBR_MAP.items():
            if re.search(rf"\b{abbr.upper()}\b", joined):
                state = st_val
                if not country:
                    country = "India"
                break

    for city_key, (city_val, inferred_state) in sorted(
        MAJOR_CITIES.items(), key=lambda kv: -len(kv[0])
    ):
        if re.search(rf"\b{re.escape(city_key)}\b", low_joined):
            city = city_val
            if not state and inferred_state:
                state = inferred_state
            if inferred_state and not country:
                country = "India"
            break

    if pincode and not country:
        country = "India"

    return pincode, city, state, country


def _contains_non_person_keyword(text: str) -> bool:
    low = f" {text.lower().strip()} "
    for kw in NON_PERSON_KEYWORDS:
        if re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", low):
            return True
    return False


def _score_name_candidate(
    line: OCRLine,
    median_height: float,
    designation_lines: Optional[List[OCRLine]] = None,
) -> float:
    """Score how likely a clean line is to be a person's full name."""
    text = line.text.strip()
    if not text or len(text) < 3 or len(text) > 50:
        return -1.0
    # Service/bullet lines ending in comma or containing slashes/ampersands are not person names
    if text.endswith(",") or text.endswith(";") or "/" in text or "&" in text:
        return -1.0
    if re.search(r"[@\d/\\]", text):
        return -1.0
    if (
        _is_company_line(text)
        or _is_designation_line(text)
        or _is_address_line(text)
        or _contains_non_person_keyword(text)
    ):
        return -1.0
    if URL_RE.search(text) or EMAIL_RE.search(text):
        return -1.0

    words = [w for w in re.split(r"\s+", text) if w]
    if len(words) < 1 or len(words) > 5:
        return -1.0

    score = 0.42
    if 2 <= len(words) <= 4:
        score += 0.24
    elif len(words) == 1:
        score -= 0.18

    # Prefix boost (Mr., Dr., CA, etc.)
    first_clean = words[0].lower().rstrip(".")
    if words[0].lower() in NAME_PREFIXES or first_clean in NAME_PREFIXES:
        score += 0.22

    # Title Case or clean ALL CAPS personal name boost
    alpha_words = [w for w in words if re.match(r"^[A-Za-z.\-']+$", w)]
    if len(alpha_words) == len(words):
        score += 0.15
    else:
        return -1.0

    if text.istitle():
        score += 0.10

    # Larger font height relative to median card text often marks Name/Company
    if median_height > 0 and line.height >= median_height * 1.15:
        score += 0.08

    # Proximity to a designation line on the same image is a strong signal for a real person's name
    if designation_lines:
        for dl in designation_lines:
            if dl.image_id == line.image_id and abs(dl.y_center - line.y_center) <= max(60.0, line.height * 2.4):
                score += 0.14
                break

    if line.side == "front":
        score += 0.06

    return min(0.98, score)


def _extract_logo_company_headers(
    lines: List[OCRLine], median_height: float
) -> Tuple[List[CandidateItem], set[int]]:
    """Combine oversized brand/logo lines with subtitle words directly below them."""
    candidates: List[CandidateItem] = []
    consumed: set[int] = set()

    for idx, line in enumerate(lines):
        if line.height < max(45.0, median_height * 1.8):
            continue
        text = line.text.strip()
        if (
            not text
            or EMAIL_RE.search(text)
            or URL_RE.search(text)
            or _normalize_phone(text)
        ):
            continue

        lx1, ly1, lx2, ly2 = line.bbox
        sub_indices: List[int] = []
        sub_lines: List[OCRLine] = []

        for j, other in enumerate(lines):
            if j == idx or other.image_id != line.image_id:
                continue
            otext = other.text.strip()
            if (
                not otext
                or len(otext) > 35
                or otext.endswith(",")
                or EMAIL_RE.search(otext)
                or URL_RE.search(otext)
                or _normalize_phone(otext)
                or _is_address_line(otext)
            ):
                continue
            if re.search(r"\bsince\s+\d{4}\b", otext.lower()):
                continue

            ox1, oy1, ox2, oy2 = other.bbox
            oy_center = (oy1 + oy2) / 2.0
            ly_center = (ly1 + ly2) / 2.0
            if (
                oy_center > ly_center + line.height * 0.22
                and oy1 <= ly2 + line.height * 1.35
                and ox1 >= lx1 - 40
                and ox2 <= max(lx2 + line.height * 1.5, lx1 + line.height * 4.5)
                and other.height <= line.height * 0.65
            ):
                sub_indices.append(j)
                sub_lines.append(other)

        if sub_lines:
            sub_lines.sort(key=lambda s: s.x_min)
            combined_company = f"{text} " + " ".join(s.text.strip() for s in sub_lines)
            candidates.append(
                CandidateItem(
                    combined_company,
                    min(0.95, float(line.confidence)),
                    line.side,
                )
            )
            consumed.add(idx)
            consumed.update(sub_indices)

    return candidates, consumed


def _score_company_candidate(line: OCRLine, median_height: float) -> float:
    text = line.text.strip()
    if not text or len(text) < 2:
        return -1.0
    if text.endswith(",") or text.endswith(";"):
        return -1.0
    if EMAIL_RE.search(text) or URL_RE.search(text):
        return -1.0
    if _normalize_phone(text) and not _is_company_line(text):
        return -1.0

    # Small/body-sized bullet lines describing products/services (e.g. "Home Security Solution",
    # "All Type Laser Printer Solution") should not masquerade as company headers
    is_prominent = median_height > 0 and line.height >= median_height * 1.25
    if _contains_non_person_keyword(text) and not is_prominent:
        if not any(
            s in text.lower()
            for s in ("pvt", "ltd", "limited", "llp", "inc", "corp", "enterprises", "industries", "technologies")
        ):
            return -1.0

    score = 0.0
    if _is_company_line(text):
        score += 0.72
    elif text.isupper() and 1 <= len(text.split()) <= 5 and not re.search(r"\d", text):
        # Uppercase brand header without person prefixes
        first = text.split()[0].lower()
        if first not in NAME_PREFIXES:
            score += 0.52

    if score <= 0.0:
        return -1.0

    if is_prominent:
        score += 0.15
    if line.side == "front":
        score += 0.05

    return min(0.98, score)


def extract_fields_from_ocr_lines(lines: List[OCRLine]) -> Dict[str, Any]:
    """Classify OCR lines into fixed visiting card fields with confidence and conflicts."""
    fields: Dict[str, Optional[str]] = {
        "full_name": None,
        "designation": None,
        "company_name": None,
        "mobile_number": None,
        "alternate_number": None,
        "whatsapp_number": None,
        "email": None,
        "alternate_email": None,
        "website": None,
        "address": None,
        "city": None,
        "state": None,
        "country": None,
        "pincode": None,
        "gst_number": None,
        "linkedin": None,
        "instagram": None,
        "facebook": None,
        "other_details": None,
    }
    field_confidence: Dict[str, float] = {}
    conflicts: Dict[str, List[str]] = {}

    if not lines:
        return {
            "fields": fields,
            "field_confidence": field_confidence,
            "conflicts": conflicts,
        }

    heights = sorted(max(1.0, l.height) for l in lines)
    median_height = heights[len(heights) // 2]

    # Identify logo+subtitle combined company headers and designation lines first
    logo_company_candidates, logo_consumed = _extract_logo_company_headers(lines, median_height)
    designation_lines = [
        l for l in lines if _is_designation_line(l.text.strip()) and not _is_address_line(l.text.strip())
    ]

    phone_entries: List[Tuple[str, bool, float]] = []  # (number, is_whatsapp, conf)
    seen_phone_keys: set[str] = set()
    email_entries: List[Tuple[str, float]] = []
    seen_emails: set[str] = set()
    website_candidates: List[Tuple[str, float]] = []
    gst_candidates: List[Tuple[str, float]] = []
    name_candidates: List[CandidateItem] = []
    company_candidates: List[CandidateItem] = list(logo_company_candidates)
    designation_candidates: List[CandidateItem] = []
    address_lines: List[str] = []
    other_lines: List[str] = []

    consumed_indices: set[int] = set(logo_consumed)

    for idx, line in enumerate(lines):
        raw_text = line.text.strip()
        if not raw_text:
            continue

        line_conf = float(line.confidence)
        line_consumed = False

        # 1. GSTIN extraction
        gst_matches = GSTIN_RE.findall(raw_text)
        if gst_matches:
            for gm in gst_matches:
                gst_candidates.append((gm.upper(), min(0.99, line_conf)))
            line_consumed = True

        # 2. Email extraction
        email_matches = EMAIL_RE.findall(raw_text)
        if email_matches:
            for em in email_matches:
                em_clean = em.strip().lower()
                if em_clean not in seen_emails:
                    seen_emails.add(em_clean)
                    email_entries.append((em_clean, min(0.99, line_conf)))
            line_consumed = True

        # 3. Social media & Website extraction (skip domains belonging to emails)
        text_without_emails = EMAIL_RE.sub(" ", raw_text)
        url_matches = URL_RE.findall(text_without_emails)
        if url_matches:
            for um in url_matches:
                u_clean = _clean_url(um)
                u_low = u_clean.lower()
                if "linkedin.com" in u_low:
                    if not fields["linkedin"]:
                        fields["linkedin"] = u_clean
                        field_confidence["linkedin"] = round(min(0.98, line_conf), 3)
                elif "instagram.com" in u_low:
                    if not fields["instagram"]:
                        fields["instagram"] = u_clean
                        field_confidence["instagram"] = round(min(0.98, line_conf), 3)
                elif "facebook.com" in u_low or "fb.com" in u_low:
                    if not fields["facebook"]:
                        fields["facebook"] = u_clean
                        field_confidence["facebook"] = round(min(0.98, line_conf), 3)
                else:
                    website_candidates.append((u_clean, min(0.97, line_conf)))
            line_consumed = True

        # 4. Phone & WhatsApp extraction
        scrubbed_for_phone = GSTIN_RE.sub(" ", text_without_emails)
        scrubbed_for_phone = URL_RE.sub(" ", scrubbed_for_phone)
        is_wa_line = bool(WHATSAPP_HINT_RE.search(raw_text))

        # Split multiple phones on one line separated by '/', '|', ','
        segments = re.split(r"[/|;,]", scrubbed_for_phone)
        found_phone_on_line = False
        for seg in segments:
            seg_is_wa = is_wa_line or bool(WHATSAPP_HINT_RE.search(seg))
            for pm in PHONE_RE.finditer(seg):
                norm_p = _normalize_phone(pm.group(0))
                if not norm_p:
                    continue
                key = _phone_dedupe_key(norm_p)
                if key not in seen_phone_keys:
                    seen_phone_keys.add(key)
                    phone_entries.append((norm_p, seg_is_wa, min(0.98, line_conf)))
                elif seg_is_wa:
                    # Upgrade existing number to WhatsApp if explicitly tagged WA
                    phone_entries = [
                        (p, True if _phone_dedupe_key(p) == key else w, c)
                        for p, w, c in phone_entries
                    ]
                found_phone_on_line = True
        if found_phone_on_line:
            line_consumed = True

        # Handle combined "Name - Designation" or "Name | Designation"
        if not line_consumed and re.search(r"\s[-|–—]\s", raw_text):
            parts = [p.strip() for p in re.split(r"\s[-|–—]\s", raw_text, maxsplit=1)]
            if len(parts) == 2 and _is_designation_line(parts[1]) and not _is_company_line(parts[0]):
                sub_line = OCRLine(
                    text=parts[0],
                    confidence=line.confidence,
                    box=line.box,
                    bbox=line.bbox,
                    height=line.height,
                    y_center=line.y_center,
                    x_min=line.x_min,
                    side=line.side,
                    image_id=line.image_id,
                )
                n_score = _score_name_candidate(sub_line, median_height, designation_lines)
                if n_score > 0:
                    name_candidates.append(
                        CandidateItem(parts[0], min(n_score, line_conf), line.side)
                    )
                designation_candidates.append(
                    CandidateItem(parts[1], min(0.92, line_conf), line.side)
                )
                line_consumed = True

        if line_consumed or idx in logo_consumed:
            consumed_indices.add(idx)
            continue

        # 5. Designation detection
        if _is_designation_line(raw_text) and len(raw_text) <= 80 and not _is_address_line(raw_text):
            designation_candidates.append(
                CandidateItem(raw_text, min(0.92, line_conf), line.side)
            )
            consumed_indices.add(idx)
            continue

        # 6. Address detection (check before company/name so address lines with "Road/Complex" aren't confused)
        if _is_address_line(raw_text):
            address_lines.append(raw_text)
            consumed_indices.add(idx)
            continue

        # 7. Company name detection (exclude bullet/service lines ending in comma)
        comp_score = -1.0 if raw_text.endswith(",") else _score_company_candidate(line, median_height)
        if comp_score > 0:
            company_candidates.append(
                CandidateItem(raw_text, min(comp_score, line_conf), line.side)
            )

        # 8. Person name candidate scoring
        name_score = _score_name_candidate(line, median_height, designation_lines)
        if name_score > 0:
            name_candidates.append(
                CandidateItem(raw_text, min(name_score, line_conf), line.side)
            )

        if comp_score <= 0 and name_score <= 0:
            other_lines.append(raw_text)

    # Assign Phones (WhatsApp -> whatsapp_number; remaining -> mobile_number, alternate_number)
    wa_phones = [(p, c) for p, is_wa, c in phone_entries if is_wa]
    regular_phones = [(p, c) for p, is_wa, c in phone_entries if not is_wa]

    if wa_phones:
        fields["whatsapp_number"] = wa_phones[0][0]
        field_confidence["whatsapp_number"] = round(wa_phones[0][1], 3)
        for extra_p, extra_c in wa_phones[1:]:
            regular_phones.append((extra_p, extra_c))

    if regular_phones:
        fields["mobile_number"] = regular_phones[0][0]
        field_confidence["mobile_number"] = round(regular_phones[0][1], 3)
        if len(regular_phones) > 1:
            fields["alternate_number"] = regular_phones[1][0]
            field_confidence["alternate_number"] = round(regular_phones[1][1], 3)
        if len(regular_phones) > 2:
            extra_nums = ", ".join(p for p, _ in regular_phones[2:])
            other_lines.append(f"Extra Phones: {extra_nums}")
    elif wa_phones:
        # Also populate mobile_number with WhatsApp if no other phone exists
        fields["mobile_number"] = wa_phones[0][0]
        field_confidence["mobile_number"] = round(wa_phones[0][1], 3)

    # Assign Emails
    if email_entries:
        fields["email"] = email_entries[0][0]
        field_confidence["email"] = round(email_entries[0][1], 3)
        if len(email_entries) > 1:
            fields["alternate_email"] = email_entries[1][0]
            field_confidence["alternate_email"] = round(email_entries[1][1], 3)
        if len(email_entries) > 2:
            other_lines.append(
                "Extra Emails: " + ", ".join(e for e, _ in email_entries[2:])
            )

    # Assign Website
    if website_candidates:
        fields["website"] = website_candidates[0][0]
        field_confidence["website"] = round(website_candidates[0][1], 3)

    # Assign GST
    if gst_candidates:
        fields["gst_number"] = gst_candidates[0][0]
        field_confidence["gst_number"] = round(gst_candidates[0][1], 3)

    # Assign Company Name & flag conflicts if distinct candidates exist
    if company_candidates:
        company_candidates.sort(key=lambda c: c.confidence, reverse=True)
        fields["company_name"] = company_candidates[0].value
        field_confidence["company_name"] = round(company_candidates[0].confidence, 3)
        distinct_comp = list(
            dict.fromkeys(
                c.value for c in company_candidates if c.confidence >= 0.75
            )
        )
        if len(distinct_comp) > 1:
            conflicts["company_name"] = distinct_comp

    # Assign Full Name (exclude whichever line was picked as company_name)
    filtered_names = [
        c
        for c in name_candidates
        if not fields["company_name"]
        or c.value.lower() != fields["company_name"].lower()
    ]
    if filtered_names:
        filtered_names.sort(key=lambda c: c.confidence, reverse=True)
        fields["full_name"] = filtered_names[0].value
        field_confidence["full_name"] = round(filtered_names[0].confidence, 3)
        distinct_names = list(
            dict.fromkeys(
                c.value for c in filtered_names if c.confidence >= 0.60
            )
        )
        if len(distinct_names) > 1:
            conflicts["full_name"] = distinct_names

    # Assign Designation
    if designation_candidates:
        designation_candidates.sort(key=lambda c: c.confidence, reverse=True)
        fields["designation"] = designation_candidates[0].value
        field_confidence["designation"] = round(designation_candidates[0].confidence, 3)
        distinct_desig = list(dict.fromkeys(c.value for c in designation_candidates))
        if len(distinct_desig) > 1:
            conflicts["designation"] = distinct_desig

    # Assign Address & Location
    if address_lines:
        clean_addr = ", ".join(dict.fromkeys(a.strip(" ,") for a in address_lines))
        fields["address"] = clean_addr
        field_confidence["address"] = 0.85

    loc_source = address_lines if address_lines else [l.text for l in lines]
    pincode, city, state, country = _extract_location_from_text(loc_source)
    if not pincode and address_lines:
        # Try scanning all lines as fallback for pincode/city/state
        pincode, city2, state2, country2 = _extract_location_from_text([l.text for l in lines])
        city = city or city2
        state = state or state2
        country = country or country2

    if pincode:
        fields["pincode"] = pincode
        field_confidence["pincode"] = 0.92
    if city:
        fields["city"] = city
        field_confidence["city"] = 0.90
    if state:
        fields["state"] = state
        field_confidence["state"] = 0.90
    if country:
        fields["country"] = country
        field_confidence["country"] = 0.88

    # Remaining unclassified meaningful lines (excluding picked company/name)
    picked_values = {
        v.lower()
        for v in [fields["full_name"], fields["company_name"], fields["designation"]]
        if v
    }
    remaining = [
        txt
        for txt in dict.fromkeys(other_lines)
        if txt.lower() not in picked_values
    ]
    if remaining:
        fields["other_details"] = "\n".join(remaining)

    return {
        "fields": fields,
        "field_confidence": field_confidence,
        "conflicts": conflicts,
    }
