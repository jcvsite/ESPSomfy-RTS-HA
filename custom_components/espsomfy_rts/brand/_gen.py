"""Draw the ESPSomfy RTS logo into HA brand PNGs, icon.svg and the README images.

Design (2026-12-04): a window with a half-lowered blind and a radio signal, white on
the blue tile. Redrawn from a Grok image concept so it stays sharp at small sizes.
Geometry is in a 512-unit box; PNGs are drawn at 8x and scaled down.

Run from the repo root: python custom_components/espsomfy_rts/brand/_gen.py
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent
README_IMAGES = OUT.parents[2] / "images"
BLUE = "#007AFF"
WHITE = "#FFFFFF"
S = 512
TILE_R = 112
# Window frame: outer box, stroke width, corner radius
FX0, FY0, FX1, FY1, FW, FR = 88, 178, 368, 436, 24, 24
# Blind slats: x range, first y, height, gap, count, corner radius
SX0, SX1, SY0, SH, SG, SN, SR = 128, 328, 218, 30, 16, 3, 10
# Signal: dot centre and radius, arc radii, arc stroke, arc span (0 deg = east, clockwise)
CX, CY, DOT, ARCS, AW, A0, A1 = 398, 144, 14, (40, 70), 20, 225, 315


def _draw_logo(size: int) -> Image.Image:
    k = 8 * size / S
    img = Image.new("RGBA", (round(S * k), round(S * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def p(*v: float) -> list[int]:
        return [round(x * k) for x in v]

    d.rounded_rectangle(p(0, 0, S, S), radius=round(TILE_R * k), fill=BLUE)
    # Window frame: white box with a blue opening
    d.rounded_rectangle(p(FX0, FY0, FX1, FY1), radius=round(FR * k), fill=WHITE)
    d.rounded_rectangle(
        p(FX0 + FW, FY0 + FW, FX1 - FW, FY1 - FW),
        radius=round(max(FR - FW, 4) * k),
        fill=BLUE,
    )
    # Blind slats (lowered about halfway)
    for i in range(SN):
        y = SY0 + i * (SH + SG)
        d.rounded_rectangle(p(SX0, y, SX1, y + SH), radius=round(SR * k), fill=WHITE)
    # Radio signal: dot and two arcs with round ends
    d.ellipse(p(CX - DOT, CY - DOT, CX + DOT, CY + DOT), fill=WHITE)
    for r in ARCS:
        h = AW / 2
        d.arc(p(CX - r - h, CY - r - h, CX + r + h, CY + r + h), A0, A1, fill=WHITE,
              width=round(AW * k))
        for a in (A0, A1):
            x = CX + r * math.cos(math.radians(a))
            y = CY + r * math.sin(math.radians(a))
            d.ellipse(p(x - h, y - h, x + h, y + h), fill=WHITE)
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _svg() -> str:
    def arc(r: float) -> str:
        x0 = CX + r * math.cos(math.radians(A0))
        y0 = CY + r * math.sin(math.radians(A0))
        x1 = CX + r * math.cos(math.radians(A1))
        y1 = CY + r * math.sin(math.radians(A1))
        return f"M{x0:.1f} {y0:.1f}A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}"

    ir = max(FR - FW, 4)
    ix0, iy0, ix1, iy1 = FX0 + FW, FY0 + FW, FX1 - FW, FY1 - FW
    frame = (
        f"M{FX0 + FR} {FY0}H{FX1 - FR}A{FR} {FR} 0 0 1 {FX1} {FY0 + FR}"
        f"V{FY1 - FR}A{FR} {FR} 0 0 1 {FX1 - FR} {FY1}H{FX0 + FR}"
        f"A{FR} {FR} 0 0 1 {FX0} {FY1 - FR}V{FY0 + FR}A{FR} {FR} 0 0 1 {FX0 + FR} {FY0}Z"
        f"M{ix0 + ir} {iy0}H{ix1 - ir}A{ir} {ir} 0 0 1 {ix1} {iy0 + ir}"
        f"V{iy1 - ir}A{ir} {ir} 0 0 1 {ix1 - ir} {iy1}H{ix0 + ir}"
        f"A{ir} {ir} 0 0 1 {ix0} {iy1 - ir}V{iy0 + ir}A{ir} {ir} 0 0 1 {ix0 + ir} {iy0}Z"
    )
    slats = "\n".join(
        f'    <rect x="{SX0}" y="{SY0 + i * (SH + SG)}" width="{SX1 - SX0}" '
        f'height="{SH}" rx="{SR}"/>'
        for i in range(SN)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {S} {S}">\n'
        f'  <rect width="{S}" height="{S}" rx="{TILE_R}" fill="{BLUE}"/>\n'
        f'  <g fill="{WHITE}">\n'
        f'    <path fill-rule="evenodd" d="{frame}"/>\n'
        f"{slats}\n"
        f'    <circle cx="{CX}" cy="{CY}" r="{DOT}"/>\n'
        f"  </g>\n"
        f'  <path fill="none" stroke="{WHITE}" stroke-width="{AW}" stroke-linecap="round" '
        f'd="{arc(ARCS[0])}{arc(ARCS[1])}"/>\n'
        f"</svg>\n"
    )


def main() -> None:
    icon = _draw_logo(256)
    icon2x = _draw_logo(512)
    # The blue tile reads on light and dark themes, so dark_* use the same image.
    for name in ("icon.png", "logo.png", "dark_icon.png", "dark_logo.png"):
        icon.save(OUT / name, "PNG", optimize=True)
        print(name)
    for name in ("icon@2x.png", "logo@2x.png", "dark_icon@2x.png", "dark_logo@2x.png"):
        icon2x.save(OUT / name, "PNG", optimize=True)
        print(name)
    (OUT / "icon.svg").write_text(_svg(), encoding="utf-8", newline="\n")
    print("icon.svg")
    if README_IMAGES.is_dir():
        icon.save(README_IMAGES / "icon.png", "PNG", optimize=True)
        icon2x.save(README_IMAGES / "logo.png", "PNG", optimize=True)
        print("images/icon.png, images/logo.png")


if __name__ == "__main__":
    main()
