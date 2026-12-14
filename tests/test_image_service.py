"""Unit tests for OpenCV image preprocessing, blur detection, and original preservation."""

from pathlib import Path

import cv2
import numpy as np

from backend.services.image_service import _detect_and_warp_card, preprocess_card_image
from tests.card_generator import render_card_image


def test_good_vs_blurry_image_quality(tmp_path: Path):
    sharp_orig = tmp_path / "sharp.jpg"
    sharp_proc = tmp_path / "sharp_proc.jpg"
    render_card_image(
        sharp_orig,
        [
            ("APEX LOGISTICS PVT. LTD.", 60, 70, 38, (15, 23, 42)),
            ("Vikram Mehta", 60, 160, 34, (30, 41, 59)),
            ("Operations Manager", 60, 210, 24, (71, 85, 105)),
            ("+91 98201 11223", 60, 300, 24, (15, 23, 42)),
        ],
    )
    sharp_bytes_before = sharp_orig.read_bytes()
    res_sharp = preprocess_card_image(sharp_orig, sharp_proc, blur_threshold=85.0)
    assert sharp_proc.exists()
    assert sharp_orig.read_bytes() == sharp_bytes_before  # Original preserved untouched
    assert res_sharp.quality_status == "good"
    assert res_sharp.blur_score >= 85.0

    blur_orig = tmp_path / "blurry.jpg"
    blur_proc = tmp_path / "blurry_proc.jpg"
    render_card_image(
        blur_orig,
        [
            ("APEX LOGISTICS PVT. LTD.", 60, 70, 38, (15, 23, 42)),
            ("Vikram Mehta", 60, 160, 34, (30, 41, 59)),
        ],
        blur_radius=5.5,
    )
    res_blur = preprocess_card_image(blur_orig, blur_proc, blur_threshold=85.0)
    assert res_blur.quality_status == "poor"
    assert res_blur.blur_score < 85.0
    assert res_blur.quality_message is not None and "blurry" in res_blur.quality_message.lower()


def test_low_resolution_warning_and_upscale(tmp_path: Path):
    small_orig = tmp_path / "small.png"
    small_proc = tmp_path / "small_proc.jpg"
    render_card_image(
        small_orig,
        [("Tiny Card", 20, 30, 18, (0, 0, 0))],
        width=320,
        height=180,
    )
    res = preprocess_card_image(small_orig, small_proc, min_width=400, min_height=250)
    assert res.quality_status == "poor"
    assert "resolution" in (res.quality_message or "").lower()
    assert small_proc.exists()


def test_auto_crop_card_on_desk_without_clipping_inner_card(tmp_path: Path):
    # Create a white visiting card centered on a dark desk background (simulating mobile camera shot)
    desk = np.full((900, 1200, 3), (45, 52, 62), dtype=np.uint8)
    card_path = tmp_path / "inner_card.png"
    render_card_image(
        card_path,
        [
            ("SOLAR TECH INDUSTRIES", 50, 60, 34, (15, 23, 42)),
            ("Rohan Shah", 50, 140, 30, (15, 23, 42)),
            ("+91 98250 12345", 50, 220, 24, (15, 23, 42)),
        ],
        width=700,
        height=400,
    )
    card_bgr = cv2.imread(str(card_path))
    desk[250:650, 250:950] = card_bgr

    warped, corrected = _detect_and_warp_card(desk)
    assert corrected is True
    wh, ww = warped.shape[:2]
    assert 650 <= ww <= 760
    assert 370 <= wh <= 440

    # Ensure full-frame card with text near borders is NOT erroneously inner-cropped
    warped_full, corrected_full = _detect_and_warp_card(card_bgr)
    assert corrected_full is False
    assert warped_full.shape[:2] == card_bgr.shape[:2]

    # Textured noisy desk with smaller (~20% area) card must also auto-crop cleanly
    rng = np.random.default_rng(42)
    noisy_desk = np.clip(
        np.full((1000, 1400, 3), (120, 95, 75), dtype=np.int16)
        + rng.integers(-18, 18, size=(1000, 1400, 3), dtype=np.int16),
        0,
        255,
    ).astype(np.uint8)
    small_card_path = tmp_path / "small_card.png"
    render_card_image(
        small_card_path,
        [("APEX TECH", 40, 50, 30, (15, 23, 42)), ("9825011223", 40, 120, 24, (15, 23, 42))],
        width=520,
        height=300,
    )
    small_card = cv2.imread(str(small_card_path))
    noisy_desk[350:650, 440:960] = small_card
    warped_noisy, corrected_noisy = _detect_and_warp_card(noisy_desk)
    assert corrected_noisy is True
    nh, nw = warped_noisy.shape[:2]
    assert 490 <= nw <= 570
    assert 280 <= nh <= 340
