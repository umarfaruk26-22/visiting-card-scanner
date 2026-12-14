"""OpenCV image preprocessing, card boundary/perspective correction, and quality assessment."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps


@dataclass
class ImageProcessResult:
    """Result of preprocessing and quality analysis for a single card image."""

    width: int
    height: int
    blur_score: float
    brightness: float
    contrast: float
    quality_status: str  # "good", "warning", "poor"
    quality_message: Optional[str]
    perspective_corrected: bool
    deskew_angle: float
    processed_path: str


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Order 4 points as top-left, top-right, bottom-right, bottom-left."""
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def _detect_and_warp_card(img: np.ndarray) -> Tuple[np.ndarray, bool]:
    """Attempt card boundary detection and 4-point perspective correction.

    Returns (warped_or_original_img, was_corrected).
    """
    h, w = img.shape[:2]
    img_area = float(h * w)
    if img_area <= 0:
        return img, False

    # Work on a downscaled copy for stable edge detection
    scale = 1.0
    max_dim = max(h, w)
    if max_dim > 900:
        scale = 900.0 / max_dim
    small = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(edged, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img, False

    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
    small_area = float(small.shape[0] * small.shape[1])

    for cnt in contours:
        area = cv2.contourArea(cnt)
        # Only warp if detected quadrilateral is clearly a card inside a larger background
        if area < small_area * 0.35 or area > small_area * 0.90:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = (approx.reshape(4, 2).astype("float32")) / scale
            rect = _order_quad_points(pts)
            (tl, tr, br, bl) = rect

            width_a = np.linalg.norm(br - bl)
            width_b = np.linalg.norm(tr - tl)
            max_w = int(max(width_a, width_b))

            height_a = np.linalg.norm(tr - br)
            height_b = np.linalg.norm(tl - bl)
            max_h = int(max(height_a, height_b))

            if max_w < 200 or max_h < 120:
                continue

            # Standard visiting card proportions (~1.15:1 to 2.4:1); avoid cropping inner banners/strips
            aspect = max(max_w, max_h) / max(1, min(max_w, max_h))
            if aspect < 1.15 or aspect > 2.4:
                continue

            # Ensure contour genuinely fills its bounding rect (reject irregular interior shapes)
            rect_area = max(1.0, float(max_w * max_h) * (scale * scale))
            if (area / rect_area) < 0.78:
                continue

            dst = np.array(
                [
                    [0, 0],
                    [max_w - 1, 0],
                    [max_w - 1, max_h - 1],
                    [0, max_h - 1],
                ],
                dtype="float32",
            )
            matrix = cv2.getPerspectiveTransform(rect, dst)
            warped = cv2.warpPerspective(
                img, matrix, (max_w, max_h), flags=cv2.INTER_CUBIC
            )
            return warped, True

    return img, False


def _estimate_small_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-12 to +12 degrees) from text/card edges."""
    edges = cv2.Canny(gray, 60, 180, apertureSize=3)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=80,
        minLineLength=max(40, gray.shape[1] // 8),
        maxLineGap=12,
    )
    if lines is None or len(lines) == 0:
        return 0.0

    angles = []
    for line in lines[:80]:
        x1, y1, x2, y2 = line[0]
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) < 10:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if -12.0 <= angle <= 12.0:
            angles.append(angle)

    if len(angles) < 3:
        return 0.0

    median_angle = float(np.median(angles))
    if abs(median_angle) < 0.8:
        return 0.0
    return median_angle


def _rotate_bound(img: np.ndarray, angle: float) -> np.ndarray:
    """Rotate image around center without clipping corners."""
    (h, w) = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos = abs(matrix[0, 0])
    sin = abs(matrix[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))
    matrix[0, 2] += (new_w / 2.0) - center[0]
    matrix[1, 2] += (new_h / 2.0) - center[1]
    return cv2.warpAffine(
        img,
        matrix,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def assess_image_quality(
    img: np.ndarray,
    blur_threshold: float = 85.0,
    min_width: int = 400,
    min_height: int = 250,
) -> Tuple[float, float, float, str, Optional[str]]:
    """Compute blur score (Laplacian variance), brightness, contrast, and status."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Normalize size for blur evaluation so high-res photos aren't penalized unfairly
    eval_gray = gray
    if max(h, w) > 1200:
        scale = 1200.0 / max(h, w)
        eval_gray = cv2.resize(
            gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA
        )

    blur_score = float(cv2.Laplacian(eval_gray, cv2.CV_64F).var())
    brightness = float(np.mean(eval_gray))
    contrast = float(np.std(eval_gray))

    warnings = []
    is_poor = False

    if w < min_width or h < min_height:
        is_poor = True
        warnings.append(
            f"Low image resolution ({w}x{h}). Recommended at least {min_width}x{min_height}."
        )

    if blur_score < blur_threshold * 0.5:
        is_poor = True
        warnings.append(
            f"Image appears very blurry (sharpness {blur_score:.1f}). Please retake in steady light."
        )
    elif blur_score < blur_threshold:
        warnings.append(
            f"Image is slightly blurry (sharpness {blur_score:.1f}); OCR accuracy may be reduced."
        )

    if brightness < 45.0:
        is_poor = True
        warnings.append("Image is too dark. Please capture in brighter lighting.")
    elif brightness > 248.0 and contrast < 22.0:
        warnings.append("Image may be overexposed / washed out.")

    if contrast < 20.0:
        is_poor = True
        warnings.append("Very low text contrast detected.")

    if is_poor:
        status = "poor"
    elif warnings:
        status = "warning"
    else:
        status = "good"

    message = " ".join(warnings) if warnings else None
    return blur_score, brightness, contrast, status, message


def load_image_with_exif(raw_bytes: bytes) -> np.ndarray:
    """Decode image bytes honoring EXIF orientation into BGR OpenCV ndarray."""
    with Image.open(BytesIO(raw_bytes)) as pil_img:
        transposed = ImageOps.exif_transpose(pil_img)
        rgb = transposed.convert("RGB")
        arr = np.array(rgb)
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def preprocess_card_image(
    original_path: Path,
    processed_path: Path,
    blur_threshold: float = 85.0,
    min_width: int = 400,
    min_height: int = 250,
) -> ImageProcessResult:
    """Read original image, assess quality, apply OCR enhancement, and write processed image.

    Preserves `original_path` untouched and writes OCR-ready image to `processed_path`.
    """
    raw_bytes = original_path.read_bytes()
    bgr = load_image_with_exif(raw_bytes)
    orig_h, orig_w = bgr.shape[:2]

    # 1. Assess quality on the original oriented image
    blur_score, brightness, contrast, quality_status, quality_message = assess_image_quality(
        bgr,
        blur_threshold=blur_threshold,
        min_width=min_width,
        min_height=min_height,
    )

    # 2. Perspective correction if clear card contour found
    work_img, perspective_corrected = _detect_and_warp_card(bgr)

    # 3. Small-angle deskew
    work_gray = cv2.cvtColor(work_img, cv2.COLOR_BGR2GRAY)
    skew_angle = _estimate_small_skew_angle(work_gray)
    if abs(skew_angle) >= 0.8:
        work_img = _rotate_bound(work_img, skew_angle)

    # 4. Smart resizing for OCR (upscale small cards, cap massive photos)
    h, w = work_img.shape[:2]
    max_dim = max(h, w)
    if max_dim < 1000:
        scale = 1200.0 / max(1, max_dim)
        work_img = cv2.resize(
            work_img,
            (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_CUBIC,
        )
    elif max_dim > 2200:
        scale = 2200.0 / max_dim
        work_img = cv2.resize(
            work_img,
            (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_AREA,
        )

    # 5. Gentle bilateral denoise (preserves text edges)
    denoised = cv2.bilateralFilter(work_img, d=5, sigmaColor=40, sigmaSpace=40)

    # 6. Contrast enhancement via CLAHE on luminance channel
    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    cl = clahe.apply(l_ch)
    enhanced_lab = cv2.merge((cl, a_ch, b_ch))
    contrast_bgr = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)

    # 7. Mild unsharp masking to sharpen small card text
    gaussian = cv2.GaussianBlur(contrast_bgr, (0, 0), sigmaX=1.2)
    sharpened = cv2.addWeighted(contrast_bgr, 1.25, gaussian, -0.25, 0)

    # 8. If extremely low contrast or uneven lighting, blend subtle grayscale luminance
    if contrast < 35.0:
        gray_3ch = cv2.cvtColor(
            cv2.cvtColor(sharpened, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR
        )
        final_img = cv2.addWeighted(sharpened, 0.5, gray_3ch, 0.5, 0)
    else:
        final_img = sharpened

    # 9. Add clean neutral margin using median border color so edge-touching text isn't clipped or smeared
    border_pixels = np.concatenate(
        [final_img[0, :], final_img[-1, :], final_img[:, 0], final_img[:, -1]],
        axis=0,
    )
    pad_color = [int(v) for v in np.median(border_pixels, axis=0)]
    final_img = cv2.copyMakeBorder(
        final_img, 36, 36, 36, 36, borderType=cv2.BORDER_CONSTANT, value=pad_color
    )

    processed_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(processed_path), final_img, [cv2.IMWRITE_JPEG_QUALITY, 95])

    return ImageProcessResult(
        width=orig_w,
        height=orig_h,
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        quality_status=quality_status,
        quality_message=quality_message,
        perspective_corrected=perspective_corrected,
        deskew_angle=round(skew_angle, 2),
        processed_path=str(processed_path),
    )
