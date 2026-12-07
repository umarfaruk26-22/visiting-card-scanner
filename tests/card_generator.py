"""Synthetic visiting card generator with ground-truth annotations for tests & OCR benchmarks."""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


WINDOWS_FONTS = [
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\cour.ttf",
]


def load_font(size: int, font_index: int = 0) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for idx in range(len(WINDOWS_FONTS)):
        candidate = WINDOWS_FONTS[(font_index + idx) % len(WINDOWS_FONTS)]
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_card_image(
    path: Path,
    lines: List[Tuple[str, int, int, int, Tuple[int, int, int]]],
    width: int = 1050,
    height: int = 600,
    bg_color: Tuple[int, int, int] = (252, 252, 253),
    font_index: int = 0,
    rotate_deg: float = 0.0,
    blur_radius: float = 0.0,
) -> Path:
    """Render a realistic synthetic visiting card image and save to disk."""
    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Subtle accent bar like real visiting cards
    draw.rectangle([0, 0, width, 16], fill=(37, 99, 235))

    for text, x, y, font_size, color in lines:
        font = load_font(font_size, font_index=font_index)
        draw.text((x, y), text, fill=color, font=font)

    if rotate_deg != 0.0:
        img = img.rotate(rotate_deg, expand=True, fillcolor=bg_color)

    if blur_radius > 0.0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def levenshtein_distance(seq_a, seq_b) -> int:
    """Compute Levenshtein edit distance between two sequences."""
    len_a, len_b = len(seq_a), len(seq_b)
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a

    dp = list(range(len_b + 1))
    for i in range(1, len_a + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, len_b + 1):
            temp = dp[j]
            cost = 0 if seq_a[i - 1] == seq_b[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return dp[len_b]


def compute_cer(reference: str, hypothesis: str) -> float:
    ref = " ".join(reference.split())
    hyp = " ".join(hypothesis.split())
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein_distance(ref, hyp) / len(ref)


def compute_wer(reference: str, hypothesis: str) -> float:
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return levenshtein_distance(ref_words, hyp_words) / len(ref_words)
