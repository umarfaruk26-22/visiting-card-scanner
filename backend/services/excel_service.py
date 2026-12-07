"""OpenPyXL (.xlsx) and strict fixed-column CSV export service for visiting card contacts."""

import csv
from io import BytesIO, StringIO
from typing import Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from backend.models import VisitingCard


EXCEL_COLUMNS = [
    ("Contact ID", "id", "int"),
    ("Full Name", "full_name", "str"),
    ("Designation", "designation", "str"),
    ("Company Name", "company_name", "str"),
    ("Mobile Number", "mobile_number", "text"),
    ("Alternate Number", "alternate_number", "text"),
    ("WhatsApp Number", "whatsapp_number", "text"),
    ("Email", "email", "str"),
    ("Alternate Email", "alternate_email", "str"),
    ("Website", "website", "str"),
    ("Address", "address", "str"),
    ("City", "city", "str"),
    ("State", "state", "str"),
    ("Country", "country", "str"),
    ("PIN Code", "pincode", "text"),
    ("GST Number", "gst_number", "text"),
    ("LinkedIn", "linkedin", "str"),
    ("Instagram", "instagram", "str"),
    ("Facebook", "facebook", "str"),
    ("Other Details", "other_details", "str"),
    ("Verification Status", "verification_status", "str"),
    ("OCR Status", "ocr_status", "str"),
    ("Scan Date", "scan_date", "date"),
    ("Created At", "created_at", "date"),
]


def _flatten_text(value: object, attr_name: str) -> str:
    """Normalize multiline/tabbed text so every contact remains strictly in one row and column."""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    if "\n" in text:
        if attr_name == "address":
            parts = [part.strip(" ,") for part in text.split("\n") if part.strip(" ,")]
            text = ", ".join(parts)
        else:
            parts = [part.strip() for part in text.split("\n") if part.strip()]
            text = " | ".join(parts)
    return text.strip()


def build_contacts_workbook_bytes(cards: Sequence[VisitingCard]) -> bytes:
    """Generate a formatted .xlsx workbook with strict fixed columns (one contact per row)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Visiting Cards"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_align = Alignment(horizontal="left", vertical="center", wrap_text=False)
    body_font = Font(name="Calibri", size=10, color="111827")
    body_align = Alignment(horizontal="left", vertical="center", wrap_text=False)

    # Fixed Header row
    ws.row_dimensions[1].height = 24
    for col_idx, (heading, _, _) in enumerate(EXCEL_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=heading)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    # Data rows — always write every fixed column 1..N so values never shift columns
    for row_idx, card in enumerate(cards, start=2):
        ws.row_dimensions[row_idx].height = 20
        for col_idx, (_, attr_name, fmt_type) in enumerate(EXCEL_COLUMNS, start=1):
            raw_val = getattr(card, attr_name, None)
            if raw_val is None or raw_val == "":
                cell = ws.cell(row=row_idx, column=col_idx, value=None)
                cell.font = body_font
                continue

            if fmt_type == "date":
                cell = ws.cell(row=row_idx, column=col_idx, value=raw_val)
                cell.number_format = "yyyy-mm-dd hh:mm"
            elif fmt_type == "text":
                # Explicitly store as text so +91 and leading zeros are preserved
                cell = ws.cell(row=row_idx, column=col_idx, value=_flatten_text(raw_val, attr_name))
                cell.number_format = "@"
                cell.data_type = "s"
            elif fmt_type == "int":
                cell = ws.cell(row=row_idx, column=col_idx, value=int(raw_val))
            else:
                cell = ws.cell(row=row_idx, column=col_idx, value=_flatten_text(raw_val, attr_name))

            cell.font = body_font
            cell.alignment = body_align

    # Freeze top row and add Excel AutoFilter
    ws.freeze_panes = "A2"
    last_col_letter = get_column_letter(len(EXCEL_COLUMNS))
    last_row = max(1, len(cards) + 1)
    ws.auto_filter.ref = f"A1:{last_col_letter}{last_row}"

    # Auto-adjust column widths with sensible bounds
    for col_idx, (heading, _, fmt_type) in enumerate(EXCEL_COLUMNS, start=1):
        max_len = len(heading)
        for row_idx in range(2, last_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                text_val = (
                    val.strftime("%Y-%m-%d %H:%M")
                    if hasattr(val, "strftime")
                    else str(val)
                )
                first_line = text_val.split("\n")[0]
                if len(first_line) > max_len:
                    max_len = len(first_line)
        width = min(max(max_len + 4, 12), 45)
        if fmt_type == "date":
            width = max(width, 19)
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def build_contacts_csv_bytes(cards: Sequence[VisitingCard]) -> bytes:
    """Generate a UTF-8 BOM CSV with strict fixed columns and quoted cells (no shifting)."""
    buf = StringIO()
    writer = csv.writer(buf, delimiter=",", quotechar='"', quoting=csv.QUOTE_ALL, lineterminator="\r\n")

    # Exact fixed header row matching EXCEL_COLUMNS
    writer.writerow([heading for heading, _, _ in EXCEL_COLUMNS])

    for card in cards:
        row = []
        for _, attr_name, fmt_type in EXCEL_COLUMNS:
            raw_val = getattr(card, attr_name, None)
            if raw_val is None or raw_val == "":
                row.append("")
                continue
            if fmt_type == "date":
                row.append(
                    raw_val.strftime("%Y-%m-%d %H:%M")
                    if hasattr(raw_val, "strftime")
                    else str(raw_val)
                )
            elif fmt_type == "int":
                row.append(str(int(raw_val)))
            else:
                row.append(_flatten_text(raw_val, attr_name))
        writer.writerow(row)

    # UTF-8 with BOM ensures Excel opens UTF-8 characters cleanly
    return buf.getvalue().encode("utf-8-sig")
