"""Real PaddleOCR 3.8.0 benchmark tests measuring CER, WER, and field-level precision/recall/accuracy."""

from pathlib import Path

from backend.services.extraction_service import extract_fields_from_ocr_lines
from backend.services.image_service import preprocess_card_image
from backend.services.ocr_service import OCRService
from tests.card_generator import compute_cer, compute_wer, render_card_image


EVAL_FIELDS = (
    "full_name",
    "designation",
    "company_name",
    "mobile_number",
    "email",
    "website",
    "city",
    "pincode",
    "gst_number",
)


def _norm_compare(val: str | None) -> str:
    if not val:
        return ""
    return " ".join(val.lower().split())


def test_paddleocr_real_cards_and_benchmark_metrics(tmp_path: Path):
    ocr = OCRService.get_instance()

    scenarios = [
        {
            "name": "single_side_standard",
            "images": [
                (
                    "front",
                    [
                        ("ORION TECHNOLOGIES PVT. LTD.", 60, 55, 36, (15, 23, 42)),
                        ("Siddharth Verma", 60, 145, 34, (15, 23, 42)),
                        ("Managing Director", 60, 195, 24, (71, 85, 105)),
                        ("Mobile: +91 98220 55443", 60, 275, 24, (15, 23, 42)),
                        ("Email: siddharth@oriontech.in", 60, 320, 24, (15, 23, 42)),
                        ("Web: www.oriontech.in", 60, 365, 24, (15, 23, 42)),
                        ("Plot 18, Hinjewadi Phase 2, Pune 411057", 60, 420, 22, (51, 65, 85)),
                        ("GSTIN: 27AAACO1234A1Z9", 60, 465, 22, (51, 65, 85)),
                    ],
                    {"font_index": 0, "rotate_deg": 0.0, "blur_radius": 0.0},
                )
            ],
            "gt_text": "ORION TECHNOLOGIES PVT. LTD. Siddharth Verma Managing Director Mobile: +91 98220 55443 Email: siddharth@oriontech.in Web: www.oriontech.in Plot 18, Hinjewadi Phase 2, Pune 411057 GSTIN: 27AAACO1234A1Z9",
            "gt_fields": {
                "full_name": "Siddharth Verma",
                "designation": "Managing Director",
                "company_name": "ORION TECHNOLOGIES PVT. LTD.",
                "mobile_number": "+91 98220 55443",
                "email": "siddharth@oriontech.in",
                "website": "www.oriontech.in",
                "city": "Pune",
                "pincode": "411057",
                "gst_number": "27AAACO1234A1Z9",
            },
        },
        {
            "name": "front_back_different_font_small_text",
            "images": [
                (
                    "front",
                    [
                        ("KAVYA ENTERPRISES LLP", 60, 70, 34, (30, 41, 59)),
                        ("Neha Kapoor", 60, 170, 32, (15, 23, 42)),
                        ("Business Development Manager", 60, 220, 22, (71, 85, 105)),
                    ],
                    {"font_index": 2, "rotate_deg": 0.0, "blur_radius": 0.0},
                ),
                (
                    "back",
                    [
                        ("Ph: +91 98111 22334", 60, 90, 20, (15, 23, 42)),
                        ("Mail: neha@kavyaent.com", 60, 140, 20, (15, 23, 42)),
                        ("221 MG Road, Bengaluru 560001", 60, 195, 19, (51, 65, 85)),
                    ],
                    {"font_index": 1, "rotate_deg": 0.0, "blur_radius": 0.0},
                ),
            ],
            "gt_text": "KAVYA ENTERPRISES LLP Neha Kapoor Business Development Manager Ph: +91 98111 22334 Mail: neha@kavyaent.com 221 MG Road, Bengaluru 560001",
            "gt_fields": {
                "full_name": "Neha Kapoor",
                "designation": "Business Development Manager",
                "company_name": "KAVYA ENTERPRISES LLP",
                "mobile_number": "+91 98111 22334",
                "email": "neha@kavyaent.com",
                "website": None,
                "city": "Bengaluru",
                "pincode": "560001",
                "gst_number": None,
            },
        },
        {
            "name": "rotated_90_degrees_card",
            "images": [
                (
                    "front",
                    [
                        ("BRIGHTSPARK SOLUTIONS", 60, 60, 38, (15, 23, 42)),
                        ("Arjun Nair", 60, 150, 34, (15, 23, 42)),
                        ("Founder", 60, 205, 24, (71, 85, 105)),
                        ("+91 98450 66778", 60, 280, 26, (15, 23, 42)),
                        ("arjun@brightspark.in", 60, 330, 24, (15, 23, 42)),
                    ],
                    {"font_index": 0, "rotate_deg": 90.0, "blur_radius": 0.0},
                )
            ],
            "gt_text": "BRIGHTSPARK SOLUTIONS Arjun Nair Founder +91 98450 66778 arjun@brightspark.in",
            "gt_fields": {
                "full_name": "Arjun Nair",
                "designation": "Founder",
                "company_name": "BRIGHTSPARK SOLUTIONS",
                "mobile_number": "+91 98450 66778",
                "email": "arjun@brightspark.in",
                "website": None,
                "city": None,
                "pincode": None,
                "gst_number": None,
            },
        },
        {
            "name": "tilted_slightly_blurred_courier_card",
            "images": [
                (
                    "front",
                    [
                        ("CRESTLINE EXPORTS", 70, 70, 36, (20, 20, 40)),
                        ("Karan Malhotra", 70, 160, 32, (20, 20, 40)),
                        ("Director", 70, 210, 24, (60, 60, 80)),
                        ("+91 99100 44556", 70, 280, 24, (20, 20, 40)),
                        ("karan@crestline.in", 70, 330, 24, (20, 20, 40)),
                        ("Jaipur 302001", 70, 385, 22, (40, 40, 60)),
                    ],
                    {"font_index": 3, "rotate_deg": 6.0, "blur_radius": 1.1},
                )
            ],
            "gt_text": "CRESTLINE EXPORTS Karan Malhotra Director +91 99100 44556 karan@crestline.in Jaipur 302001",
            "gt_fields": {
                "full_name": "Karan Malhotra",
                "designation": "Director",
                "company_name": "CRESTLINE EXPORTS",
                "mobile_number": "+91 99100 44556",
                "email": "karan@crestline.in",
                "website": None,
                "city": "Jaipur",
                "pincode": "302001",
                "gst_number": None,
            },
        },
    ]

    cer_scores = []
    wer_scores = []
    tp = fp = fn = tn = 0

    for idx, sc in enumerate(scenarios, start=1):
        img_records = []
        for img_idx, (side, lines, opts) in enumerate(sc["images"], start=1):
            orig = tmp_path / f"{sc['name']}_{side}.png"
            proc = tmp_path / f"{sc['name']}_{side}_proc.jpg"
            render_card_image(orig, lines, **opts)
            preprocess_card_image(orig, proc)
            img_records.append(
                {
                    "id": idx * 10 + img_idx,
                    "side": side,
                    "original_path": str(orig),
                    "processed_path": str(proc),
                }
            )

        bundle = ocr.process_session_images(img_records)
        extracted = extract_fields_from_ocr_lines(bundle["combined_lines"])["fields"]

        cer = compute_cer(sc["gt_text"], bundle["combined_text"])
        wer = compute_wer(sc["gt_text"], bundle["combined_text"])
        cer_scores.append(cer)
        wer_scores.append(wer)

        for field_name in EVAL_FIELDS:
            gt_val = _norm_compare(sc["gt_fields"][field_name])
            pred_val = _norm_compare(extracted[field_name])
            if gt_val and pred_val == gt_val:
                tp += 1
            elif not gt_val and not pred_val:
                tn += 1
            elif pred_val and pred_val != gt_val:
                fp += 1
                if gt_val:
                    fn += 1
            elif gt_val and not pred_val:
                fn += 1

        print(f"[{sc['name']}] CER={cer:.3f}, WER={wer:.3f}, extracted={extracted}")

    avg_cer = sum(cer_scores) / len(cer_scores)
    avg_wer = sum(wer_scores) / len(wer_scores)
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    field_accuracy = (tp + tn) / max(1, len(scenarios) * len(EVAL_FIELDS))

    print(
        f"OVERALL BENCHMARK -> Avg CER: {avg_cer:.3f}, Avg WER: {avg_wer:.3f}, "
        f"Field Accuracy: {field_accuracy:.3f}, Precision: {precision:.3f}, Recall: {recall:.3f}"
    )

    assert avg_cer < 0.25
    assert avg_wer < 0.35
    assert field_accuracy >= 0.75
