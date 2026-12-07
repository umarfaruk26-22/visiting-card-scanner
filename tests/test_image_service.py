"""Unit tests for OpenCV image preprocessing, blur detection, and original preservation."""

from pathlib import Path

from backend.services.image_service import preprocess_card_image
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
