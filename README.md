# Smart Visiting Card Scanner & Contact Management Web Application

A mobile-first, PWA-ready Visiting Card Scanner and CRM Contact Management web application powered by **FastAPI**, **MySQL (XAMPP)**, **OpenCV**, **PaddleOCR 3.8.0** (local cloned repository — zero paid AI APIs), and **OpenPyXL** Excel export.

---

## Features

- **Mobile-First Visiting Card Scanner & PWA:**
  - Live Browser Camera API (`facingMode: environment`) + gallery upload (`JPG`, `JPEG`, `PNG`, `WEBP`).
  - Distinct **Front Side**, **Back Side (optional)**, and **Additional Images** slots tied to a unique temporary `session_id`.
  - Preview, **Retake**, **Rotate 90°**, **Interactive Crop**, **Remove**, and client-side compression.
- **OpenCV Image Preprocessing Engine (`backend/services/image_service.py`):**
  - EXIF orientation normalization, card boundary/perspective warp, deskewing, smart upscaling, bilateral denoising, CLAHE contrast enhancement, sharpening, blur detection (Laplacian variance), and image quality warnings.
  - Preserves original images untouched alongside separate OCR-processed images.
- **Local PaddleOCR 3.8.0 Integration (`backend/services/ocr_service.py`):**
  - Singleton model loaded once at FastAPI startup (`PaddleOCR(lang="en").predict(...)`).
  - Extracts text, bounding box coordinates, confidence scores, preserves reading order, deduplicates overlapping lines, and keeps per-image debug results.
- **Deterministic Fixed-Field Extraction (`backend/services/extraction_service.py`):**
  - Regex, configurable keyword dictionaries, and spatial/font-height heuristics (no paid LLMs).
  - Extracts 19+ fields: `full_name`, `designation`, `company_name`, `mobile_number`, `alternate_number`, `whatsapp_number`, `email`, `alternate_email`, `website`, `address`, `city`, `state`, `country`, `pincode`, `gst_number`, `linkedin`, `instagram`, `facebook`, `other_details`.
  - Merges Front + Back + Additional images without overwriting non-empty values and flags conflicts for review.
- **Verification Screen & Duplicate Detection:**
  - Side-by-side original/processed card viewer, raw OCR text, low-confidence field highlights, **Confirm & Save**, **Save as Draft**, **Reprocess OCR**, and duplicate checks (mobile, email, name + company).
- **CRM Admin Dashboard, History & OpenPyXL Excel Export:**
  - KPI overview cards, searchable/filterable/sortable/paginated contacts table, scan history debug viewer, and formatted `.xlsx` exports (All, Selected, Date-wise, Verified, Pending) storing phone numbers as text (`@`) to preserve `+91` and leading zeros.
- **Security:**
  - Bcrypt password hashing, JWT (`HttpOnly` cookie + Bearer header), protected card image serving (`/api/files/images/{id}`), upload MIME/magic-byte/size validation, SQLAlchemy ORM protection.

---

## Prerequisites

- **Windows** with **XAMPP (MySQL / MariaDB)** running on port `3306`
- **Python 3.12** (already configured in `.venv`)
- Cloned `PaddleOCR/` repository (present in workspace root)

---

## Installation & Setup

1. **Ensure XAMPP MySQL is running** on port `3306`.
2. **Review `.env`** (copied from `.env.example`):
   ```env
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=
   DB_NAME=visiting_card_scanner
   SECRET_KEY=<your-random-secret>
   ```
3. **Activate virtual environment & install dependencies (if setting up fresh):**
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r backend\requirements.txt
   python -m pip install -e .\PaddleOCR
   ```
4. **Initialize the MySQL database (`visiting_card_scanner`):**
   ```powershell
   .\.venv\Scripts\python.exe database\init_db.py
   ```
   *(Alternatively, import `database/schema.sql` in phpMyAdmin and run `database/init_db.py` to seed the default admin user.)*

---

## Running Locally

Start the FastAPI backend + frontend server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

- **Desktop browser:** Open `http://localhost:8000`
- **Mobile phone (same Wi-Fi):** Open `http://<YOUR_PC_LAN_IP>:8000`
  *(Note: Live browser `getUserMedia` camera access on mobile requires `localhost` or HTTPS; over plain HTTP LAN IP, mobile browsers automatically use the native Camera/Gallery file picker.)*
- **Default login credentials** (from `.env`):
  - Username: `admin`
  - Password: `Admin@12345` *(change immediately in Settings after logging in)*

---

## Running Automated Tests & OCR Benchmarks

```powershell
.\.venv\Scripts\python.exe -m pytest -v -s tests
```
