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
    "technician",
    "ac technician",
    "mechanic",
    "electrician",
    "plumber",
    "contractor",
    "interior designer",
    "graphic designer",
    "web developer",
    "photographer",
    "videographer",
    "manufacturer",
    "wholesaler",
    "exporter",
    "importer",
    "stockist",
    "tax consultant",
    "gst consultant",
    "trainer",
    "coach",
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
    "prints",
    "multiprints",
    "printers",
    "press",
    "graphics",
    "creation",
    "creations",
    "realtors",
    "realty",
    "jewels",
    "gems",
    "impex",
    "medicals",
    "pharmacy",
    "foods",
    "steels",
    "metals",
    "plastic",
    "plastics",
    "polymers",
    "chemicals",
    "garments",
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
    "bag",
    "bags",
    "box",
    "boxes",
    "plastic",
    "paper",
    "jute",
    "nonwoven",
    "laminated",
    "stiching",
    "stitching",
    "courier",
    "sticker",
    "stickers",
    "potli",
    "carry",
    "range",
    "largest",
    "refilling",
    "cleaning",
    "maintenance",
    "gas",
    "air",
    "cooling",
    "hawa",
    "thandi",
    "behtareen",
    "reasonable",
    "charges",
    "satisfaction",
    "reliable",
    "experienced",
    "fast",
    "technician",
    "technicians",
    "service",
    "services",
    "item",
    "items",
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
    "nr.",
    "opp.",
    "opp",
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
    "centre",
    "center",
    "circle",
    "square",
    "park",
    "layout",
    "society",
    "soc.",
    "apartments",
    "residency",
    "chowki",
    "gali",
    "baug",
    "pura",
    "peth",
    "ganj",
    "cross road",
    "ring road",
    "bypass",
    "char rasta",
    "char vaat",
    "gate",
    "darwaja",
    "masjid",
    "mandir",
    "temple",
    "church",
    "station",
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
    "baroda": ("Vadodara", "Gujarat"),
    "rajkot": ("Rajkot", "Gujarat"),
    "gandhinagar": ("Gandhinagar", "Gujarat"),
    "bhavnagar": ("Bhavnagar", "Gujarat"),
    "jamnagar": ("Jamnagar", "Gujarat"),
    "junagadh": ("Junagadh", "Gujarat"),
    "anand": ("Anand", "Gujarat"),
    "vapi": ("Vapi", "Gujarat"),
    "ankleshwar": ("Ankleshwar", "Gujarat"),
    "bharuch": ("Bharuch", "Gujarat"),
    "mehsana": ("Mehsana", "Gujarat"),
    "morbi": ("Morbi", "Gujarat"),
    "gandhidham": ("Gandhidham", "Gujarat"),
    "kalyan": ("Kalyan", "Maharashtra"),
    "dombivli": ("Dombivli", "Maharashtra"),
    "bhiwandi": ("Bhiwandi", "Maharashtra"),
    "panvel": ("Panvel", "Maharashtra"),
    "vasai": ("Vasai", "Maharashtra"),
    "virar": ("Virar", "Maharashtra"),
    "kolhapur": ("Kolhapur", "Maharashtra"),
    "solapur": ("Solapur", "Maharashtra"),
    "amravati": ("Amravati", "Maharashtra"),
    "jalgaon": ("Jalgaon", "Maharashtra"),
    "sangli": ("Sangli", "Maharashtra"),
    "satara": ("Satara", "Maharashtra"),
    "chhatrapati sambhajinagar": ("Chhatrapati Sambhajinagar", "Maharashtra"),
    "pimpri": ("Pimpri-Chinchwad", "Maharashtra"),
    "chinchwad": ("Pimpri-Chinchwad", "Maharashtra"),
    "kota": ("Kota", "Rajasthan"),
    "ajmer": ("Ajmer", "Rajasthan"),
    "bikaner": ("Bikaner", "Rajasthan"),
    "jalandhar": ("Jalandhar", "Punjab"),
    "patiala": ("Patiala", "Punjab"),
    "mohali": ("Mohali", "Punjab"),
    "panchkula": ("Panchkula", "Haryana"),
    "ambala": ("Ambala", "Haryana"),
    "panipat": ("Panipat", "Haryana"),
    "karnal": ("Karnal", "Haryana"),
    "sonipat": ("Sonipat", "Haryana"),
    "rohtak": ("Rohtak", "Haryana"),
    "meerut": ("Meerut", "Uttar Pradesh"),
    "moradabad": ("Moradabad", "Uttar Pradesh"),
    "bareilly": ("Bareilly", "Uttar Pradesh"),
    "aligarh": ("Aligarh", "Uttar Pradesh"),
    "gorakhpur": ("Gorakhpur", "Uttar Pradesh"),
    "prayagraj": ("Prayagraj", "Uttar Pradesh"),
    "allahabad": ("Prayagraj", "Uttar Pradesh"),
    "jabalpur": ("Jabalpur", "Madhya Pradesh"),
    "gwalior": ("Gwalior", "Madhya Pradesh"),
    "ujjain": ("Ujjain", "Madhya Pradesh"),
    "bilaspur": ("Bilaspur", "Chhattisgarh"),
    "jamshedpur": ("Jamshedpur", "Jharkhand"),
    "dhanbad": ("Dhanbad", "Jharkhand"),
    "bokaro": ("Bokaro", "Jharkhand"),
    "siliguri": ("Siliguri", "West Bengal"),
    "howrah": ("Howrah", "West Bengal"),
    "durgapur": ("Durgapur", "West Bengal"),
    "asansol": ("Asansol", "West Bengal"),
    "tiruchirappalli": ("Tiruchirappalli", "Tamil Nadu"),
    "trichy": ("Tiruchirappalli", "Tamil Nadu"),
    "salem": ("Salem", "Tamil Nadu"),
    "erode": ("Erode", "Tamil Nadu"),
    "tiruppur": ("Tiruppur", "Tamil Nadu"),
    "vellore": ("Vellore", "Tamil Nadu"),
    "hubli": ("Hubballi", "Karnataka"),
    "hubballi": ("Hubballi", "Karnataka"),
    "belagavi": ("Belagavi", "Karnataka"),
    "belgaum": ("Belagavi", "Karnataka"),
    "warangal": ("Warangal", "Telangana"),
    "guntur": ("Guntur", "Andhra Pradesh"),
    "tirupati": ("Tirupati", "Andhra Pradesh"),
    "kozhikode": ("Kozhikode", "Kerala"),
    "calicut": ("Kozhikode", "Kerala"),
    "thrissur": ("Thrissur", "Kerala"),
    "ernakulam": ("Ernakulam", "Kerala"),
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
SLOGAN_STARTERS = {
    "where", "your", "our", "we", "the", "all", "best", "one", "since",
    "making", "creating", "building", "delivering", "discover", "experience",
    "welcome", "thank", "serving", "connecting", "bringing",
}
SLOGAN_WORDS = {
    "precision", "artistry", "excellence", "innovation", "innovative", "creative",
    "creativity", "promise", "passion", "dream", "dreams", "future", "success",
    "believe", "trust", "trusted", "reliable", "affordable", "leading", "premier",
    "complete", "ultimate", "perfect", "craftsmanship", "perfection", "satisfaction",
    "commitment", "integrity", "vision", "mission", "meets", "beyond", "guaranteed",
    "quality", "behtareen", "reasonable", "experienced", "thandi", "hawa", "largest",
}
CATALOG_HEADER_RE = re.compile(
    r"^(?:our\s+)?(?:products|services|specialties|specialists\s+in|deals\s+in|we\s+deal\s+in|range\s+of)\b",
    re.IGNORECASE,
)
LANDMARK_STATE_SCRUB_RE = re.compile(
    r"\b(?:delhi\s+darwaja|delhi\s+gate|agra\s+road|mumbai\s+road|mumbai\s+highway|pune\s+road|jaipur\s+road)\b",
    re.IGNORECASE,
)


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
    r"(?:(?:\+|00)\d{1,3}[\s\-.]?)?"
    r"(?:\(?\d{2,5}\)?[\s\-.]?)?"
    r"(?:\d{2}(?:[\s\-.]\d{2}){4}|\d{3,5}(?:[\s\-.]?\d{2,5}){1,3})"
)
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s,;<>\"')]+|"
    r"\b(?:[a-zA-Z0-9\-]+\.)+(?:com|in|co\.in|co\.uk|org|net|io|ai|biz|info|co|edu|gov|org\.in|net\.in|tech|online|store|shop|app|dev|me|us|ae|uk|agency|design|studio|cloud|pro)\b(?:/[^\s,;<>\"')]*)?",
    re.IGNORECASE,
)
DEGREE_TOKEN_RE = re.compile(
    r"^(?:b\.com|m\.com|b\.tech|m\.tech|b\.ed|m\.ed|b\.sc|m\.sc|b\.a|m\.a|b\.e|m\.e|ph\.d|ll\.b|ll\.m)$",
    re.IGNORECASE,
)
DEGREE_SUFFIX_RE = re.compile(
    r"(?:\s*,\s*|\s*\(\s*)(?:b\.?com|m\.?com|b\.?tech|m\.?tech|b\.?ed|m\.?ed|b\.?sc|m\.?sc|b\.?a|m\.?a|b\.?e|m\.?e|m\.?b\.?a|b\.?b\.?a|ph\.?d|ll\.?b|ll\.?m)\s*\)?$",
    re.IGNORECASE,
)
INSTA_HANDLE_RE = re.compile(
    r"\b(?:instagram|insta|ig)\b[:.\-\s]*@?([a-zA-Z0-9._]{3,30})",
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
    # Reject identical repeated digit garbage (e.g. 0000000000), while allowing VIP numbers like 99999 88888
    if len(set(digits_only)) == 1:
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


def _has_street_or_pincode(text: str) -> bool:
    """Return True if text has a pincode or explicit street/building address marker (not just a city/state name)."""
    if PINCODE_RE.search(text):
        return True
    low = f" {text.lower().strip()} "
    if any(re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", low) for kw in ADDRESS_KEYWORDS):
        return True
    if text.count(",") >= 2 and re.search(r"\d", text):
        return True
    return False


def _is_address_line(text: str) -> bool:
    low = f" {text.lower().strip()} "
    if _has_street_or_pincode(text):
        return True
    # A company name containing a city/state (e.g. "Vapi Polymers Pvt. Ltd.") is a company, not an address
    if _is_company_line(text):
        return False
    if any(re.search(rf"(?<![a-z]){re.escape(st)}(?![a-z])", low) for st in INDIAN_STATES):
        return True
    if any(re.search(rf"(?<![a-z]){re.escape(ct)}(?![a-z])", low) for ct in MAJOR_CITIES):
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
    low_for_state = LANDMARK_STATE_SCRUB_RE.sub(" ", low_joined)

    # Check explicit PIN code (avoid picking numbers from phone lines unless labeled)
    for line in lines_text:
        if PHONE_RE.search(line) and not (
            "pin" in line.lower()
            or "," in line
            or any(st in line.lower() for st in INDIAN_STATES)
            or any(ct in line.lower() for ct in MAJOR_CITIES)
        ):
            # Might be a phone line; skip raw 6-digit match unless clearly pin/address
            if _normalize_phone(line):
                continue
        # Remove phone/GST segments before searching for 6-digit PIN
        scrubbed = GSTIN_RE.sub(" ", line)
        scrubbed = re.sub(r"(?:\+91[\s\-]?)?\b[6-9]\d{4}[\s\-]?\d{5}\b", " ", scrubbed)
        scrubbed = re.sub(r"(?:\+91[\s\-]?)?\b\d{2}(?:[\s\-.]\d{2}){4}\b", " ", scrubbed)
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
        if re.search(rf"\b{re.escape(st_key)}\b", low_for_state):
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


def _has_nearby_designation(
    line: OCRLine,
    designation_lines: Optional[List[OCRLine]],
    max_dist_mult: float = 2.4,
) -> bool:
    """Return True if a designation line sits immediately above/below `line` on the same image."""
    if not designation_lines:
        return False
    for dl in designation_lines:
        if dl.image_id == line.image_id and abs(dl.y_center - line.y_center) <= max(
            60.0, line.height * max_dist_mult
        ):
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
    # Quoted lines are almost always slogans / taglines, not person names
    if (text.startswith(('"', "'", "\u201c", "\u2018")) or text.endswith(('"', "'", "\u201d", "\u2019"))):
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

    low_clean = re.sub(r"\s+", " ", text.lower())
    if low_clean in INDIAN_STATES or low_clean in MAJOR_CITIES or low_clean in COUNTRIES:
        return -1.0

    words = [w for w in re.split(r"\s+", text) if w]
    if len(words) < 1 or len(words) > 5:
        return -1.0

    low_words = [w.lower().strip(".,;:") for w in words]
    if low_words[0] in SLOGAN_STARTERS or any(lw in SLOGAN_WORDS for lw in low_words):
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
    if _has_nearby_designation(line, designation_lines):
        score += 0.16

    if line.side == "front":
        score += 0.06

    return min(0.98, score)


def _detect_catalog_item_indices(lines: List[OCRLine]) -> set[int]:
    """Identify bullet/catalog items stacked below headings like 'Our Products' or 'Services'."""
    catalog: set[int] = set()
    for idx, hdr in enumerate(lines):
        htext = hdr.text.strip()
        if not CATALOG_HEADER_RE.search(htext):
            continue
        catalog.add(idx)
        hx1, hy1, hx2, hy2 = hdr.bbox
        for j, other in enumerate(lines):
            if j == idx or other.image_id != hdr.image_id:
                continue
            otext = other.text.strip()
            if not otext or other.y_center <= hdr.y_center:
                continue
            if (
                EMAIL_RE.search(otext)
                or URL_RE.search(otext)
                or GSTIN_RE.search(otext)
                or _normalize_phone(otext)
                or _is_address_line(otext)
                or _is_designation_line(otext)
            ):
                continue
            ox1, oy1, ox2, oy2 = other.bbox
            if (
                ox1 >= hx1 - 80
                and ox1 <= hx2 + 120
                and len(otext.split()) <= 5
                and other.height <= max(hdr.height * 1.15, 75.0)
            ):
                catalog.add(j)
    return catalog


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
                or len(otext) > 28
                or otext.endswith(",")
                or "!" in otext
                or EMAIL_RE.search(otext)
                or URL_RE.search(otext)
                or _normalize_phone(otext)
                or _is_address_line(otext)
            ):
                continue
            if re.search(r"\bsince\s+\d{4}\b", otext.lower()):
                continue
            low_sub_words = [w.lower().strip(".,;:") for w in otext.split()]
            if any(w in SLOGAN_WORDS for w in low_sub_words):
                continue
            if otext.lower() in text.lower().split():
                continue

            ox1, oy1, ox2, oy2 = other.bbox
            oy_center = (oy1 + oy2) / 2.0
            ly_center = (ly1 + ly2) / 2.0
            # Skip multi-item horizontal tag rows under the logo (3+ separate small boxes on the same row)
            max_logo_x2 = max(lx2 + line.height * 2.5, lx1 + line.height * 5.5)
            same_row_count = sum(
                1
                for k, peer in enumerate(lines)
                if peer.image_id == line.image_id
                and peer.bbox[0] >= lx1 - 40
                and peer.bbox[2] <= max_logo_x2
                and abs(((peer.bbox[1] + peer.bbox[3]) / 2.0) - oy_center) <= max(14.0, other.height * 0.6)
                and peer.height <= line.height * 0.65
            )
            if same_row_count >= 3:
                continue

            if (
                oy_center > ly_center + line.height * 0.22
                and oy1 <= ly2 + line.height * 0.48
                and ox1 >= lx1 - 40
                and ox2 <= max_logo_x2
                and other.height <= line.height * 0.65
                and not (otext.startswith(('"', "'", "\u201c")) and len(otext.split()) >= 3)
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

    # Also pair a short brand word immediately above/left of a single-word company suffix (e.g. "surati" + vertical "multiprints")
    for idx, line in enumerate(lines):
        if idx in consumed or line.side != "front":
            continue
        text = line.text.strip()
        words = text.split()
        if (
            not text
            or len(words) > 2
            or text.startswith(('"', "'", "\u201c"))
            or _is_company_line(text)
            or _is_designation_line(text)
            or _is_address_line(text)
            or EMAIL_RE.search(text)
            or URL_RE.search(text)
            or _normalize_phone(text)
        ):
            continue

        lx1, ly1, lx2, ly2 = line.bbox
        for j, other in enumerate(lines):
            if j == idx or j in consumed or other.image_id != line.image_id:
                continue
            otext = other.text.strip()
            if len(otext.split()) != 1 or not _is_company_line(otext):
                continue
            ox1, oy1, ox2, oy2 = other.bbox
            horiz_close = (ox1 >= lx1 - 40) and (ox1 <= lx2 + max(80.0, line.height * 2.5))
            vert_close = (oy1 >= ly1 - 10) and (oy1 <= ly2 + max(80.0, line.height * 2.5))
            if horiz_close and vert_close:
                candidates.append(
                    CandidateItem(
                        f"{text} {otext}",
                        min(0.94, float(min(line.confidence, other.confidence))),
                        line.side,
                    )
                )
                consumed.add(idx)
                consumed.add(j)
                break

    return candidates, consumed


def _score_company_candidate(
    line: OCRLine,
    median_height: float,
    designation_lines: Optional[List[OCRLine]] = None,
) -> float:
    text = line.text.strip()
    if not text or len(text) < 2:
        return -1.0
    if text.startswith(('"', "'", "\u201c", "\u2018")) or text.endswith(('"', "'", "\u201d", "\u2019")):
        return -1.0
    if text.endswith((",", ";", "!", "?")):
        return -1.0
    if EMAIL_RE.search(text) or URL_RE.search(text):
        return -1.0
    if _normalize_phone(text) and not _is_company_line(text):
        return -1.0

    has_legal_suffix = any(
        re.search(rf"(?<![a-z]){re.escape(s)}(?![a-z])", f" {text.lower()} ")
        for s in ("pvt", "ltd", "limited", "llp", "inc", "corp", "enterprises", "industries", "technologies")
    )
    low_words = [w.lower().strip(".,;:!") for w in text.split()]
    if not has_legal_suffix and any(w in SLOGAN_WORDS for w in low_words):
        return -1.0

    # Small/body-sized bullet lines describing products/services (e.g. "Home Security Solution",
    # "All Type Laser Printer Solution") should not masquerade as company headers
    is_prominent = median_height > 0 and line.height >= median_height * 1.25
    if _contains_non_person_keyword(text) and not is_prominent and not has_legal_suffix:
        return -1.0

    has_company_kw = _is_company_line(text)
    words = text.split()
    # Long multi-item service taglines (6+ words without legal suffix) are descriptions, not company names
    if not has_legal_suffix and len(words) >= 6:
        return -1.0
    # An ALL-CAPS person name sitting directly next to a designation (e.g. "RIDVAN SURATI" / "Proprietor")
    # must not be misclassified as the company name unless it has an explicit company keyword.
    if (
        not has_company_kw
        and 2 <= len(words) <= 4
        and _has_nearby_designation(line, designation_lines, max_dist_mult=2.2)
    ):
        return -1.0

    score = 0.0
    if has_company_kw:
        score += 0.72
    elif text.isupper() and 1 <= len(words) <= 5 and not re.search(r"\d", text):
        # Uppercase brand header without person prefixes
        first = words[0].lower()
        if first not in NAME_PREFIXES:
            score += 0.52
    elif (
        line.side == "front"
        and median_height > 0
        and line.height >= max(45.0, median_height * 1.65)
        and 1 <= len(words) <= 4
        and not re.search(r"\d", text)
        and not _has_nearby_designation(line, designation_lines, max_dist_mult=2.2)
    ):
        # Oversized prominent front-card brand/logo header (even in Title Case)
        score += 0.62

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

    # Identify logo+subtitle combined company headers, catalog items, and designation lines first
    logo_company_candidates, logo_consumed = _extract_logo_company_headers(lines, median_height)
    catalog_indices = _detect_catalog_item_indices(lines)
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
    address_entries: List[Tuple[int, OCRLine, str]] = []
    other_entries: List[Tuple[int, OCRLine, str]] = []
    other_lines: List[str] = []

    consumed_indices: set[int] = set(logo_consumed)

    for idx, line in enumerate(lines):
        raw_text = line.text.strip()
        if not raw_text:
            continue

        line_conf = float(line.confidence)
        line_consumed = False
        remainder_text = raw_text

        # 1. GSTIN extraction
        gst_matches = GSTIN_RE.findall(raw_text)
        if gst_matches:
            for gm in gst_matches:
                gst_candidates.append((gm.upper(), min(0.99, line_conf)))
            remainder_text = GSTIN_RE.sub(" ", remainder_text)
            remainder_text = GST_LABEL_RE.sub(" ", remainder_text)
            line_consumed = True

        # 2. Email extraction (heal accidental OCR whitespace around @ or before TLD)
        email_scan_text = re.sub(
            r"([a-zA-Z0-9._%+\-]+)\s*@\s*([a-zA-Z0-9.\-]+)",
            r"\1@\2",
            raw_text,
        )
        email_scan_text = re.sub(
            r"(@[a-zA-Z0-9.\-]+?)\s*\.\s*(com|in|co\.in|org|net|io|ai)\b",
            r"\1.\2",
            email_scan_text,
            flags=re.IGNORECASE,
        )
        email_matches = EMAIL_RE.findall(email_scan_text)
        if email_matches:
            for em in email_matches:
                em_clean = em.strip().lower()
                if em_clean not in seen_emails:
                    seen_emails.add(em_clean)
                    email_entries.append((em_clean, min(0.99, line_conf)))
            remainder_text = EMAIL_RE.sub(" ", email_scan_text)
            remainder_text = EMAIL_LABEL_RE.sub(" ", remainder_text)
            line_consumed = True

        # 3. Social media & Website extraction (skip domains belonging to emails and degree abbreviations)
        text_without_emails = EMAIL_RE.sub(" ", email_scan_text)
        text_without_emails = re.sub(r"\b(https?://|www\.)\s+", r"\1", text_without_emails, flags=re.IGNORECASE)
        url_matches = URL_RE.findall(text_without_emails)
        if url_matches:
            matched_any_url = False
            for um in url_matches:
                u_clean = _clean_url(um)
                u_low = u_clean.lower()
                if DEGREE_TOKEN_RE.match(u_low):
                    continue
                matched_any_url = True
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
                remainder_text = remainder_text.replace(um, " ")
            if matched_any_url:
                remainder_text = WEB_LABEL_RE.sub(" ", remainder_text)
                line_consumed = True

        # Handle explicit Instagram handles like "Insta: @brand_name"
        if not fields["instagram"]:
            ig_m = INSTA_HANDLE_RE.search(raw_text)
            if ig_m:
                handle = ig_m.group(1).strip(".")
                if handle and not handle.lower().endswith((".com", ".in", ".org", ".net", ".io")):
                    fields["instagram"] = f"@{handle}"
                    field_confidence["instagram"] = round(min(0.92, line_conf), 3)
                    remainder_text = INSTA_HANDLE_RE.sub(" ", remainder_text)
                    line_consumed = True

        # 4. Phone & WhatsApp extraction
        scrubbed_for_phone = GSTIN_RE.sub(" ", text_without_emails)
        scrubbed_for_phone = URL_RE.sub(" ", scrubbed_for_phone)
        is_wa_line = bool(WHATSAPP_HINT_RE.search(raw_text))
        is_addr_hint = _is_address_line(raw_text)
        has_phone_hint = bool(PHONE_LABEL_RE.search(raw_text)) or is_wa_line

        # Split multiple phones on one line separated by '/', '|', ','
        segments = re.split(r"[/|;,]", scrubbed_for_phone)
        has_segment_labels = len(segments) > 1 and any(
            WHATSAPP_HINT_RE.search(s) or PHONE_LABEL_RE.search(s) for s in segments
        )
        found_phone_on_line = False
        for seg in segments:
            seg_is_wa = (
                bool(WHATSAPP_HINT_RE.search(seg))
                if has_segment_labels
                else (is_wa_line or bool(WHATSAPP_HINT_RE.search(seg)))
            )
            for pm in PHONE_RE.finditer(seg):
                raw_match = pm.group(0)
                match_digits = re.sub(r"\D", "", raw_match)
                # Avoid misreading "Plot 12 380009" (house no + 6-digit pincode) on address lines
                if is_addr_hint and not has_phone_hint and len(match_digits) < 10:
                    continue
                norm_p = _normalize_phone(raw_match)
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
                remainder_text = remainder_text.replace(raw_match, " ")
                found_phone_on_line = True
        if found_phone_on_line:
            remainder_text = PHONE_LABEL_RE.sub(" ", remainder_text)
            remainder_text = WHATSAPP_HINT_RE.sub(" ", remainder_text)
            line_consumed = True

        # If phone/email/URL left meaningful text on the same line, inspect the remainder
        working_line = line
        working_text = raw_text
        if line_consumed and idx not in logo_consumed:
            cleaned_rem = re.sub(r"^[\s|:;/\-–—,&]+|[\s|:;/\-–—,&]+$", "", remainder_text)
            cleaned_rem = re.sub(r"\s{2,}", " ", cleaned_rem).strip()
            if len(cleaned_rem) >= 3 and re.search(r"[A-Za-z]{2,}", cleaned_rem):
                working_text = cleaned_rem
                working_line = OCRLine(
                    text=cleaned_rem,
                    confidence=line.confidence,
                    box=line.box,
                    bbox=line.bbox,
                    height=line.height,
                    y_center=line.y_center,
                    x_min=line.x_min,
                    side=line.side,
                    image_id=line.image_id,
                )
                line_consumed = False

        # Handle combined "Name - Designation" or "Name | Designation"
        if not line_consumed and re.search(r"\s[-|–—]\s", working_text):
            parts = [p.strip() for p in re.split(r"\s[-|–—]\s", working_text, maxsplit=1)]
            if len(parts) == 2 and _is_designation_line(parts[1]) and not _is_company_line(parts[0]):
                sub_line = OCRLine(
                    text=parts[0],
                    confidence=working_line.confidence,
                    box=working_line.box,
                    bbox=working_line.bbox,
                    height=working_line.height,
                    y_center=working_line.y_center,
                    x_min=working_line.x_min,
                    side=working_line.side,
                    image_id=working_line.image_id,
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
        if _is_designation_line(working_text) and len(working_text) <= 80 and not _is_address_line(working_text):
            designation_candidates.append(
                CandidateItem(working_text, min(0.92, line_conf), line.side)
            )
            consumed_indices.add(idx)
            continue

        # 6. Address detection (check before company/name so address lines with "Road/Complex" aren't confused)
        if _is_address_line(working_text):
            address_entries.append((idx, working_line, working_text))
            consumed_indices.add(idx)
            continue

        # Skip catalog/product list items from company/name scoring
        if idx in catalog_indices:
            other_lines.append(working_text)
            continue

        # 7. Company name detection (exclude bullet/service lines ending in comma)
        comp_score = (
            -1.0
            if working_text.endswith(",")
            else _score_company_candidate(working_line, median_height, designation_lines)
        )
        if comp_score > 0:
            company_candidates.append(
                CandidateItem(working_text, min(comp_score, line_conf), line.side)
            )

        # 8. Person name candidate scoring
        name_text = DEGREE_SUFFIX_RE.sub("", working_text).strip()
        name_line = working_line if name_text == working_text else OCRLine(
            text=name_text,
            confidence=working_line.confidence,
            box=working_line.box,
            bbox=working_line.bbox,
            height=working_line.height,
            y_center=working_line.y_center,
            x_min=working_line.x_min,
            side=working_line.side,
            image_id=working_line.image_id,
        )
        name_score = _score_name_candidate(name_line, median_height, designation_lines)
        if name_score > 0:
            name_candidates.append(
                CandidateItem(name_text, min(name_score, line_conf), line.side)
            )

        if comp_score <= 0 and name_score <= 0:
            other_entries.append((idx, working_line, working_text))
            other_lines.append(working_text)

    # Spatial address-block continuation: capture middle/continuation lines (e.g. "bawahir hall char vaat,", "Dariyapur,")
    if address_entries and other_entries:
        picked_lower = {
            c.value.lower()
            for c in (name_candidates + company_candidates + designation_candidates)
        }
        promoted_texts: set[str] = set()
        for idx_o, ol, otext in other_entries:
            if idx_o in catalog_indices or otext.lower() in picked_lower:
                continue
            if (
                "!" in otext
                or otext.startswith(('"', "'", "\u201c"))
                or re.search(r"\bsince\s+\d{4}\b", otext.lower())
                or not re.search(r"[A-Za-z]{3,}", otext)
            ):
                continue
            low_w = [w.lower().strip(".,;:") for w in otext.split()]
            if any(w in SLOGAN_WORDS for w in low_w):
                continue

            same_img_addrs = [al for _, al, _ in address_entries if al.image_id == ol.image_id]
            if not same_img_addrs:
                continue
            aligned_addrs = [
                al
                for al in same_img_addrs
                if abs(ol.x_min - al.x_min) <= 130.0
                or (min(ol.bbox[2], al.bbox[2]) - max(ol.bbox[0], al.bbox[0])) > 30.0
            ]
            if not aligned_addrs:
                continue
            min_y = min(al.y_center for al in aligned_addrs)
            max_y = max(al.y_center for al in aligned_addrs)
            sandwiched = min_y <= ol.y_center <= max_y
            adjacent = any(
                abs(ol.y_center - al.y_center) <= max(45.0, al.height * 1.65)
                for al in aligned_addrs
            )
            if sandwiched or (adjacent and (otext.endswith(",") or abs(ol.x_min - aligned_addrs[0].x_min) <= 90.0)):
                address_entries.append((idx_o, ol, otext))
                promoted_texts.add(otext)

        if promoted_texts:
            address_entries.sort(key=lambda item: item[0])
            other_lines = [t for t in other_lines if t not in promoted_texts]

    address_lines = [txt for _, _, txt in address_entries]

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
