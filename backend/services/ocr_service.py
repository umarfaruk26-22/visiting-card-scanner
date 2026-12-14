"""Singleton PaddleOCR 3.8.0 service for visiting card OCR and multi-image aggregation."""

from dataclasses import dataclass, field
from difflib import SequenceMatcher
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, List, Optional

import cv2

from backend.config import get_settings


@dataclass
class OCRLine:
    """Single recognized OCR line with geometry and confidence."""

    text: str
    confidence: float
    box: List[List[float]]  # 4-point polygon [[x1,y1], ...]
    bbox: List[float]       # [x_min, y_min, x_max, y_max]
    height: float
    y_center: float
    x_min: float
    side: str = "front"
    image_id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "box": self.box,
            "bbox": self.bbox,
            "height": round(float(self.height), 2),
            "side": self.side,
            "image_id": self.image_id,
        }


@dataclass
class SingleImageOCRResult:
    """OCR result for a single card image."""

    image_id: int
    side: str
    lines: List[OCRLine] = field(default_factory=list)
    full_text: str = ""
    avg_confidence: float = 0.0
    processing_ms: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "image_id": self.image_id,
            "side": self.side,
            "full_text": self.full_text,
            "avg_confidence": round(self.avg_confidence, 4),
            "processing_ms": self.processing_ms,
            "line_count": len(self.lines),
            "error": self.error,
            "lines": [line.to_dict() for line in self.lines],
        }


def _normalize_line_for_dedupe(text: str) -> str:
    """Normalize text carefully to detect accidental exact/whitespace duplicates."""
    return re.sub(r"\s+", " ", text.strip().lower())


def _dedupe_overlapping_lines(lines: List[OCRLine]) -> List[OCRLine]:
    """Drop partial duplicate detections fully overlapping a larger enclosing text box."""
    if len(lines) < 2:
        return lines

    keep = [True] * len(lines)
    for i, a in enumerate(lines):
        if not keep[i]:
            continue
        ax1, ay1, ax2, ay2 = a.bbox
        a_w = max(1.0, ax2 - ax1)
        a_h = max(1.0, ay2 - ay1)
        a_norm = _normalize_line_for_dedupe(a.text)
        for j, b in enumerate(lines):
            if i == j or not keep[j]:
                continue
            bx1, by1, bx2, by2 = b.bbox
            b_w = max(1.0, bx2 - bx1)
            b_h = max(1.0, by2 - by1)
            b_norm = _normalize_line_for_dedupe(b.text)
            if not b_norm or len(b_norm) >= len(a_norm):
                continue
            inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
            inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
            if (inter_w / b_w) >= 0.70 and (inter_h / b_h) >= 0.55 and (
                b_norm in a_norm.split() or (b_w < a_w * 0.90 and b_norm in a_norm)
            ):
                keep[j] = False

    return [l for idx, l in enumerate(lines) if keep[idx]]


def _sort_lines_reading_order(lines: List[OCRLine]) -> List[OCRLine]:
    """Sort OCR lines top-to-bottom, grouping horizontal neighbors into reading rows."""
    if not lines:
        return []

    heights = sorted(max(1.0, l.height) for l in lines)
    median_h = heights[len(heights) // 2]
    row_tolerance = max(8.0, median_h * 0.55)

    by_y = sorted(lines, key=lambda l: (l.y_center, l.x_min))

    rows: List[List[OCRLine]] = []
    for line in by_y:
        if not rows:
            rows.append([line])
            continue
        prev_row_y = sum(item.y_center for item in rows[-1]) / len(rows[-1])
        if abs(line.y_center - prev_row_y) <= row_tolerance:
            rows[-1].append(line)
        else:
            rows.append([line])

    ordered: List[OCRLine] = []
    for row in rows:
        row.sort(key=lambda l: l.x_min)
        ordered.extend(row)
    return ordered


class OCRService:
    """Thread-safe singleton wrapper around PaddleOCR 3.8.0."""

    _instance: Optional["OCRService"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        settings = get_settings()
        os.environ.setdefault(
            "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK",
            settings.PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK,
        )
        from paddleocr import PaddleOCR

        self._lang = settings.OCR_LANG
        self._infer_lock = threading.Lock()
        ocr_kwargs: Dict[str, Any] = {
            "lang": self._lang,
            "use_doc_orientation_classify": settings.OCR_USE_DOC_ORIENTATION,
            "use_doc_unwarping": False,
            "use_textline_orientation": settings.OCR_USE_TEXTLINE_ORIENTATION,
            "text_det_thresh": 0.25,
            "text_det_box_thresh": 0.4,
            "text_det_unclip_ratio": 1.7,
        }
        if settings.OCR_VERSION:
            ocr_kwargs["ocr_version"] = settings.OCR_VERSION

        self._ocr = PaddleOCR(**ocr_kwargs)
        # Reuse the already-loaded recognition model inside PaddleOCR instead of loading a 2nd copy in RAM
        self._text_rec_model = self._resolve_internal_text_rec_model()

    def _resolve_internal_text_rec_model(self) -> Any:
        """Safely locate PaddleOCR's internal text_rec_model to avoid duplicate RAM usage."""
        pipeline = getattr(self._ocr, "paddlex_pipeline", None)
        if pipeline is None:
            return None
        internal = getattr(pipeline, "_pipeline", pipeline)
        if hasattr(internal, "text_rec_model"):
            return getattr(internal, "text_rec_model")
        executor = getattr(internal, "_executor", None)
        pipelines = getattr(executor, "pipelines", None) if executor else None
        if pipelines:
            return getattr(pipelines[0], "text_rec_model", None)
        return None

    @classmethod
    def get_instance(cls) -> "OCRService":
        """Get or lazily create the singleton OCRService instance."""
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def preload(cls) -> "OCRService":
        """Explicitly load PaddleOCR models during FastAPI startup."""
        return cls.get_instance()

    def _recover_stylized_logo_text(
        self, image_path: Path, lines: List[OCRLine]
    ) -> None:
        """Re-recognize oversized logo bands when stylized letters (e.g. swooshes) split det boxes."""
        if len(lines) < 2 or self._text_rec_model is None:
            return

        heights = sorted(max(1.0, l.height) for l in lines)
        median_h = heights[len(heights) // 2]
        img = cv2.imread(str(image_path))
        if img is None:
            return
        img_h, img_w = img.shape[:2]

        for line in lines:
            # Only target oversized prominent brand/logo words
            if line.height < max(45.0, median_h * 1.85):
                continue
            clean_orig = re.sub(r"[^A-Za-z0-9]", "", line.text)
            if len(clean_orig) < 2 or len(clean_orig) > 18:
                continue

            lx1, ly1, lx2, ly2 = line.bbox

            # Find subtitle boxes directly below this logo to estimate full logo width
            sub_max_x = lx2
            for other in lines:
                if other is line:
                    continue
                ox1, oy1, ox2, oy2 = other.bbox
                if (
                    oy1 >= ly2 - line.height * 0.25
                    and oy1 <= ly2 + line.height * 1.25
                    and ox1 >= lx1 - 40
                    and ox2 <= lx2 + line.height * 3.2
                ):
                    if ox2 > sub_max_x:
                        sub_max_x = ox2

            # Avoid bleeding into unrelated text in the same horizontal band on the right
            right_limit = float(img_w)
            for other in lines:
                if other is line:
                    continue
                ox1, oy1, ox2, oy2 = other.bbox
                vert_overlap = min(ly2, oy2) - max(ly1, oy1)
                if vert_overlap > line.height * 0.25 and ox1 > lx2 + 10:
                    if ox1 - 10 < right_limit:
                        right_limit = ox1 - 10

            target_x2 = max(lx2, min(sub_max_x + line.height * 0.2, right_limit))
            if target_x2 <= lx2 + 20:
                target_x2 = min(lx2 + line.height * 1.35, right_limit)

            if target_x2 <= lx2 + 18:
                continue

            x1_i = max(0, int(lx1 - 10))
            y1_i = max(0, int(ly1 - 10))
            x2_i = min(img_w, int(target_x2))
            y2_i = min(img_h, int(ly2 + 10))
            if x2_i - x1_i < 20 or y2_i - y1_i < 20:
                continue

            crop = img[y1_i:y2_i, x1_i:x2_i]
            with self._infer_lock:
                rec_out = list(self._text_rec_model.predict(crop))
            if not rec_out:
                continue
            cand_text = (rec_out[0].get("rec_text") or "").strip()
            cand_score = float(rec_out[0].get("rec_score") or 0.0)
            cand_clean = re.sub(r"[^A-Za-z0-9]", "", cand_text)

            sim = SequenceMatcher(None, clean_orig.lower(), cand_clean.lower()).ratio()
            is_related = clean_orig.lower() in cand_clean.lower() or sim >= 0.65
            if (
                cand_score >= 0.80
                and len(cand_clean) >= len(clean_orig)
                and cand_clean.lower() != clean_orig.lower()
                and is_related
            ):
                line.text = cand_text
                line.confidence = max(line.confidence, cand_score)
                line.bbox = [float(x1_i), float(y1_i), float(x2_i), float(y2_i)]
                line.box = [
                    [float(x1_i), float(y1_i)],
                    [float(x2_i), float(y1_i)],
                    [float(x2_i), float(y2_i)],
                    [float(x1_i), float(y2_i)],
                ]

    def _run_predict_raw(self, image_path: Path) -> List[OCRLine]:
        """Run PaddleOCR 3.8.0 `.predict()` on one image file."""
        with self._infer_lock:
            results = self._ocr.predict(str(image_path))

        if not results:
            return []

        res = results[0]
        texts = res.get("rec_texts") or []
        scores = res.get("rec_scores") or []
        polys = res.get("rec_polys") or res.get("dt_polys") or []

        parsed: List[OCRLine] = []
        for idx, raw_text in enumerate(texts):
            text = (raw_text or "").strip()
            if not text:
                continue
            conf = float(scores[idx]) if idx < len(scores) else 0.0

            if idx < len(polys):
                poly_raw = polys[idx]
                poly = [
                    [float(pt[0]), float(pt[1])]
                    for pt in (poly_raw.tolist() if hasattr(poly_raw, "tolist") else poly_raw)
                ]
            else:
                poly = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]

            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            x_min, x_max = min(xs), max(xs)
            y_min, y_max = min(ys), max(ys)
            height = max(1.0, y_max - y_min)
            y_center = (y_min + y_max) / 2.0

            parsed.append(
                OCRLine(
                    text=text,
                    confidence=conf,
                    box=poly,
                    bbox=[x_min, y_min, x_max, y_max],
                    height=height,
                    y_center=y_center,
                    x_min=x_min,
                )
            )

        self._recover_stylized_logo_text(image_path, parsed)
        parsed = _dedupe_overlapping_lines(parsed)
        return _sort_lines_reading_order(parsed)

    def recognize_image(
        self,
        image_id: int,
        side: str,
        processed_path: Optional[Path],
        original_path: Path,
    ) -> SingleImageOCRResult:
        """Run OCR on processed image (with safe fallback to original if needed)."""
        started = time.perf_counter()
        target = processed_path if (processed_path and processed_path.exists()) else original_path

        try:
            lines = self._run_predict_raw(target)
            avg_proc_conf = (
                sum(l.confidence for l in lines) / len(lines) if lines else 0.0
            )
            # If processed image produced empty, sparse, or low-confidence text, compare against original
            if (
                target != original_path
                and original_path.exists()
                and (not lines or len(lines) < 4 or avg_proc_conf < 0.85)
            ):
                orig_lines = self._run_predict_raw(original_path)
                proc_score = sum(len(l.text) * l.confidence for l in lines)
                orig_score = sum(len(l.text) * l.confidence for l in orig_lines)
                if orig_score > proc_score * 1.05:
                    lines = orig_lines

            for line in lines:
                line.side = side
                line.image_id = image_id

            avg_conf = (
                sum(l.confidence for l in lines) / len(lines) if lines else 0.0
            )
            full_text = "\n".join(l.text for l in lines)
            elapsed_ms = int((time.perf_counter() - started) * 1000)

            return SingleImageOCRResult(
                image_id=image_id,
                side=side,
                lines=lines,
                full_text=full_text,
                avg_confidence=round(avg_conf, 4),
                processing_ms=elapsed_ms,
                error=None,
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return SingleImageOCRResult(
                image_id=image_id,
                side=side,
                lines=[],
                full_text="",
                avg_confidence=0.0,
                processing_ms=elapsed_ms,
                error=str(exc),
            )

    def process_session_images(
        self,
        image_records: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Process front, back, and additional images, combine and deduplicate carefully."""
        side_priority = {"front": 0, "back": 1, "additional": 2}
        ordered_records = sorted(
            image_records,
            key=lambda r: (side_priority.get(r["side"], 3), r["id"]),
        )

        per_image_results: List[SingleImageOCRResult] = []
        combined_lines: List[OCRLine] = []
        seen_normalized: set[str] = set()
        errors: List[str] = []

        for rec in ordered_records:
            proc_p = Path(rec["processed_path"]) if rec.get("processed_path") else None
            orig_p = Path(rec["original_path"])
            res = self.recognize_image(
                image_id=rec["id"],
                side=rec["side"],
                processed_path=proc_p,
                original_path=orig_p,
            )
            per_image_results.append(res)
            if res.error:
                errors.append(f"Image {rec['id']} ({rec['side']}): {res.error}")

            for line in res.lines:
                norm = _normalize_line_for_dedupe(line.text)
                if not norm:
                    continue
                if norm in seen_normalized:
                    continue
                seen_normalized.add(norm)
                combined_lines.append(line)

        if not combined_lines and errors:
            ocr_status = "failed"
        elif errors and combined_lines:
            ocr_status = "partial"
        elif not combined_lines:
            ocr_status = "failed"
        else:
            ocr_status = "success"

        all_confs = [l.confidence for l in combined_lines]
        avg_confidence = round(sum(all_confs) / len(all_confs), 4) if all_confs else 0.0
        total_ms = sum(r.processing_ms for r in per_image_results)

        return {
            "ocr_status": ocr_status,
            "avg_confidence": avg_confidence,
            "processing_ms": total_ms,
            "combined_lines": combined_lines,
            "combined_text": "\n".join(l.text for l in combined_lines),
            "image_results": [r.to_dict() for r in per_image_results],
            "errors": errors,
        }
