# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "fonttools==4.69.1",
#   "uharfbuzz",
#   "pycairo",
# ]
# ///
"""Render pure-vector SVG specimens for README.md from SilentWay-Variable.ttf."""

import io
import math
from pathlib import Path

import cairo
import uharfbuzz as hb
from fontTools.pens.cairoPen import CairoPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "specimens"
OUT.mkdir(exist_ok=True)

src = TTFont(ROOT / "SilentWay-Variable.ttf")
inter_path = Path("/usr/share/fonts/inter/InterVariable.ttf")
inter_src = TTFont(inter_path) if inter_path.exists() else None

cache = {}


def face(font_src, weight):
    key = (id(font_src), weight)
    if key not in cache:
        inst = instantiateVariableFont(font_src, {"wght": weight}, inplace=False)
        buf = io.BytesIO()
        inst.save(buf)
        hfont = hb.Font(hb.Face(buf.getvalue()))
        cache[key] = (inst, inst.getGlyphSet(), inst["head"].unitsPerEm, inst.getGlyphOrder(), hfont)
    return cache[key]


def measure(text, size, weight=700, use_inter=False):
    fsrc = inter_src if (use_inter and inter_src) else src
    _, _, upm, _, hfont = face(fsrc, weight)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hfont, buf)
    return sum(p.x_advance for p in buf.glyph_positions) * (size / upm)


def draw_text(cr, text, x, y, size, color, weight=700, align=0, use_inter=False):
    fsrc = inter_src if (use_inter and inter_src) else src
    _, gs, upm, names, hfont = face(fsrc, weight)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hfont, buf)
    sc = size / upm
    adv = sum(p.x_advance for p in buf.glyph_positions) * sc
    cx = x - adv * align
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    cr.set_source_rgb(r, g, b)
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        cr.save()
        cr.translate(cx + pos.x_offset * sc, y - pos.y_offset * sc)
        cr.scale(sc, -sc)
        gs[names[info.codepoint]].draw(CairoPen(gs, cr))
        cr.fill()
        cr.restore()
        cx += pos.x_advance * sc
    return adv


def squircle_card(cr, x0, y0, w, h, c=26, power=4):
    steps = 18
    pts = []
    corners = [
        (x0 + w - c, y0 + c, 1, -1, math.pi / 2, 0),
        (x0 + w - c, y0 + h - c, 1, 1, 0, math.pi / 2),
        (x0 + c, y0 + h - c, -1, 1, math.pi / 2, 0),
        (x0 + c, y0 + c, -1, -1, 0, math.pi / 2),
    ]
    for cx, cy, sx, sy, a0, a1 in corners:
        for i in range(steps + 1):
            th = a0 + (a1 - a0) * (i / steps)
            u = (math.cos(th) ** (2 / power)) * c
            v = (math.sin(th) ** (2 / power)) * c
            pts.append((cx + sx * u, cy + sy * v))
    cr.new_sub_path()
    cr.move_to(*pts[0])
    for pt in pts[1:]:
        cr.line_to(*pt)
    cr.close_path()


def background(cr, w, h):
    squircle_card(cr, 1, 1, w - 2, h - 2, c=24, power=4)
    cr.set_source_rgb(0, 0, 0)
    cr.fill_preserve()
    cr.set_source_rgb(0.14, 0.14, 0.14)
    cr.set_line_width(1.5)
    cr.stroke()


def build_hero():
    w, h = 1200, 340
    with cairo.SVGSurface(str(OUT / "hero.svg"), w, h) as surf:
        cr = cairo.Context(surf)
        background(cr, w, h)
        draw_text(cr, "Silent Way", 64, 204, 195, "ffffff", weight=700)
        draw_text(
            cr,
            "The quick brown fox jumps over the lazy dog.",
            64,
            290,
            46,
            "b0b0b0",
            weight=400,
        )


def build_weights():
    w, h = 1200, 580
    with cairo.SVGSurface(str(OUT / "weights.svg"), w, h) as surf:
        cr = cairo.Context(surf)
        background(cr, w, h)
        rows = [
            (300, "Light", "888888"),
            (400, "Regular", "47d4e4"),
            (500, "Medium", "6fd6b6"),
            (600, "SemiBold", "a6e3a1"),
            (700, "Bold", "f5cf6e"),
            (800, "ExtraBold", "ed69a2"),
        ]
        for idx, (wt, label, tint) in enumerate(rows):
            y = 104 + idx * 84
            cy = y - 0.36 * 72
            draw_text(cr, f"{wt}", 190, cy + 0.364 * 22, 22, tint, weight=600, use_inter=True)
            draw_text(cr, label, 254, cy + 0.364 * 20, 20, "888888", weight=450, use_inter=True)
            draw_text(cr, "Silent Screamer", 408, y, 72, "ffffff", weight=wt)


def draw_spaced(cr, text, x, y, size, color, weight=500, tracking=0.0):
    """Draw Silent Way text with clean, uniform extra tracking (in em units)."""
    _, gs, upm, names, hfont = face(src, weight)
    sc = size / upm
    extra = tracking * size
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    cr.set_source_rgb(r, g, b)
    cx = x
    for ch in text:
        buf = hb.Buffer()
        buf.add_str(ch)
        buf.guess_segment_properties()
        hb.shape(hfont, buf)
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            cr.save()
            cr.translate(cx + pos.x_offset * sc, y - pos.y_offset * sc)
            cr.scale(sc, -sc)
            gs[names[info.codepoint]].draw(CairoPen(gs, cr))
            cr.fill()
            cr.restore()
            cx += pos.x_advance * sc + extra
    return cx - x


def build_alphabet():
    w, h = 1200, 640
    with cairo.SVGSurface(str(OUT / "alphabet.svg"), w, h) as surf:
        cr = cairo.Context(surf)
        background(cr, w, h)

        lx = 76
        rx = 668

        # Left column: Uppercase & Lowercase
        draw_text(cr, "Uppercase", lx, 70, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, "ABCDEFGHIJKLM", lx, 134, 66, "ffffff", weight=500, tracking=0.045)
        draw_spaced(cr, "NOPQRSTUVWXYZ", lx, 208, 66, "ffffff", weight=500, tracking=0.045)

        draw_text(cr, "Lowercase", lx, 268, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, "abcdefghijklm", lx, 330, 66, "47d4e4", weight=500, tracking=0.055)
        draw_spaced(cr, "nopqrstuvwxyz", lx, 404, 66, "47d4e4", weight=500, tracking=0.055)

        # Right column: Figures, Punctuation & Symbols
        draw_text(cr, "Figures", rx, 70, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, "0123456789", rx, 134, 66, "f5cf6e", weight=500, tracking=0.07)

        draw_text(cr, "Punctuation", rx, 200, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, ".,:;!?…–—‘’“”'\"", rx, 258, 54, "e5e5e5", weight=500, tracking=0.11)

        draw_text(cr, "Symbols", rx, 316, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, "()[]{}<>/\\+-=*", rx, 374, 54, "ed69a2", weight=500, tracking=0.08)
        draw_spaced(cr, "#$%&@^_|`~", rx, 440, 54, "ed69a2", weight=500, tracking=0.10)

        # Bottom full-width: Diacritics
        draw_text(cr, "Diacritics", lx, 486, 16, "707070", weight=500, use_inter=True)
        draw_spaced(cr, "ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝŸ", lx, 544, 52, "a8a8a8", weight=500, tracking=0.145)
        draw_spaced(cr, "àáâãäåçèéêëìíîïñòóôõöùúûüýÿ", lx, 604, 52, "a8a8a8", weight=500, tracking=0.165)


build_hero()
build_weights()
build_alphabet()
print("Rendered specimens/hero.svg, weights.svg, alphabet.svg")
