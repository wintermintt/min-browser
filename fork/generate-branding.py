#!/usr/bin/env python3
"""
Min Browser — Minimalist Branding Asset Generator
Generates all required PNG, ICO, and BMP assets in configs/branding/release/
from either the built-in geometric minimalist "M" emblem or a custom 1024x1024 PNG.

Usage:
  python fork/generate-branding.py
  python fork/generate-branding.py --source path/to/my-logo.png
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BRAND_JSON = ROOT / "fork" / "brand.json"
BRANDING_DIR = ROOT / "configs" / "branding" / "release"

PNG_SIZES = [16, 22, 24, 32, 48, 64, 128, 256, 512, 1024]
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def render_minimal_logo(
    size: int = 1024,
    bg_hex: str = "#18181B",
    fg_hex: str = "#F4F4F5",
    private: bool = False,
) -> Image.Image:
    """
    Renders a crisp, anti-aliased minimalist geometric Min Browser emblem
    at 2x supersampling then downscales with Lanczos for razor-sharp edges.
    """
    ss = 2
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(s * 0.06)
    radius = int(s * 0.24)
    bg = hex_to_rgba(bg_hex)
    fg = hex_to_rgba(fg_hex)
    ring_col = (
        (167, 139, 250, 90) if private else (255, 255, 255, 36)
    )

    # Rounded squircle-like tile
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=radius,
        fill=bg,
        outline=ring_col,
        width=max(2, int(s * 0.014)),
    )

    # Crisp geometric minimalist "M" mark (clean balanced strokes)
    left = int(s * 0.26)
    right = int(s * 0.74)
    top = int(s * 0.30)
    bottom = int(s * 0.70)
    mid_x = s // 2
    mid_y = int(s * 0.56)
    stroke = max(4, int(s * 0.072))

    # Draw continuous minimalist "M" polyline with smooth round joints
    pts = [
        (left, bottom),
        (left, top),
        (mid_x, mid_y),
        (right, top),
        (right, bottom),
    ]
    draw.line(pts, fill=fg, width=stroke, joint="curve")

    # Clean circular caps at each vertex for crisp geometry
    r = stroke / 2.0
    for px, py in pts:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=fg)

    # Subtle accent dot on private browsing emblem
    if private:
        dot_r = int(s * 0.055)
        dot_cx = int(s * 0.78)
        dot_cy = int(s * 0.22)
        draw.ellipse(
            [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
            fill=(167, 139, 250, 255),
        )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_document_icon(base_logo: Image.Image, badge_color: tuple[int, int, int, int]) -> Image.Image:
    """Renders a clean minimalist file/PDF icon with the Min emblem centered."""
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Clean page silhouette
    draw.rounded_rectangle([32, 16, 224, 240], radius=22, fill=(244, 244, 245, 255), outline=(212, 212, 216, 255), width=4)
    # Top accent bar
    draw.rounded_rectangle([32, 16, 224, 52], radius=16, fill=badge_color)
    draw.rectangle([32, 36, 224, 54], fill=badge_color)
    # Centered mini emblem
    mini = base_logo.resize((112, 112), Image.Resampling.LANCZOS)
    img.alpha_composite(mini, (72, 92))
    return img


def render_wizard_watermark(base_logo: Image.Image, bg_hex: str) -> Image.Image:
    """Renders the 164x314 Windows NSIS installer sidebar BMP."""
    w, h = 164, 314
    img = Image.new("RGB", (w, h), hex_to_rgba(bg_hex)[:3])
    mini = base_logo.resize((96, 96), Image.Resampling.LANCZOS)
    img.paste(mini, ((w - 96) // 2, 48), mini)
    return img


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Min Browser branding assets")
    parser.add_argument("--source", type=Path, default=None, help="Optional custom square PNG logo (>= 512x512)")
    args = parser.parse_args()

    brand = json.loads(BRAND_JSON.read_text(encoding="utf-8"))
    bg_hex = brand.get("backgroundColor", "#18181B")
    fg_hex = brand.get("accentColor", "#F4F4F5")
    pb_hex = brand.get("privateBackgroundColor", "#271F3A")

    BRANDING_DIR.mkdir(parents=True, exist_ok=True)

    if args.source:
        src = Image.open(args.source).convert("RGBA")
        side = max(src.size)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.alpha_composite(src, ((side - src.width) // 2, (side - src.height) // 2))
        main_logo = canvas.resize((1024, 1024), Image.Resampling.LANCZOS)
    else:
        main_logo = render_minimal_logo(1024, bg_hex=bg_hex, fg_hex=fg_hex, private=False)

    private_logo = render_minimal_logo(1024, bg_hex=pb_hex, fg_hex=fg_hex, private=True)

    # Save PNG sizes
    main_logo.save(BRANDING_DIR / "logo.png")
    main_logo.save(BRANDING_DIR / "logo-mac.png")
    for sz in PNG_SIZES:
        resized = main_logo.resize((sz, sz), Image.Resampling.LANCZOS)
        resized.save(BRANDING_DIR / f"logo{sz}.png")

    # Windows Start Tile VisualElements PNGs
    for sz in (70, 150):
        main_logo.resize((sz, sz), Image.Resampling.LANCZOS).save(BRANDING_DIR / f"VisualElements_{sz}.png")
        private_logo.resize((sz, sz), Image.Resampling.LANCZOS).save(BRANDING_DIR / f"PrivateBrowsing_{sz}.png")

    # Multi-resolution Windows .ico files
    main_logo.save(BRANDING_DIR / "firefox.ico", format="ICO", sizes=ICO_SIZES)
    main_logo.save(BRANDING_DIR / "firefox64.ico", format="ICO", sizes=ICO_SIZES)
    private_logo.save(BRANDING_DIR / "pbmode.ico", format="ICO", sizes=ICO_SIZES)

    doc_icon = render_document_icon(main_logo, (39, 39, 42, 255))
    pdf_icon = render_document_icon(main_logo, (185, 28, 28, 255))
    doc_icon.save(BRANDING_DIR / "document.ico", format="ICO", sizes=ICO_SIZES)
    pdf_icon.save(BRANDING_DIR / "document_pdf.ico", format="ICO", sizes=ICO_SIZES)

    # Windows Installer Wizard Watermark BMP (24-bit RGB)
    watermark = render_wizard_watermark(main_logo, bg_hex)
    watermark.save(BRANDING_DIR / "wizWatermark.bmp", format="BMP")

    # Content branding logos (Settings / About / Private Browsing)
    content_dir = BRANDING_DIR / "content"
    content_dir.mkdir(parents=True, exist_ok=True)
    main_logo.resize((192, 192), Image.Resampling.LANCZOS).save(content_dir / "about-logo.png")
    main_logo.resize((384, 384), Image.Resampling.LANCZOS).save(content_dir / "about-logo@2x.png")
    private_logo.resize((192, 192), Image.Resampling.LANCZOS).save(content_dir / "about-logo-private.png")
    private_logo.resize((384, 384), Image.Resampling.LANCZOS).save(content_dir / "about-logo-private@2x.png")

    def make_svg(bg: str, fg: str, is_private: bool = False) -> str:
        ring = "rgba(167,139,250,0.35)" if is_private else "rgba(255,255,255,0.14)"
        dot = '<circle cx="199" cy="56" r="14" fill="#a78bfa"/>' if is_private else ""
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
            f'  <rect x="15" y="15" width="226" height="226" rx="61" fill="{bg}" stroke="{ring}" stroke-width="4"/>\n'
            f'  <path d="M67 179V77l61 66 61-66v102" fill="none" stroke="{fg}" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>\n'
            f'  {dot}\n'
            '</svg>\n'
        )

    (content_dir / "about-logo.svg").write_text(make_svg(bg_hex, fg_hex, False), encoding="utf-8")
    (content_dir / "about-logo-private.svg").write_text(make_svg(pb_hex, fg_hex, True), encoding="utf-8")

    print(f"[min-branding] Generated all Min Browser icons in {BRANDING_DIR} and {content_dir}")


if __name__ == "__main__":
    main()
