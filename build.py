# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "fonttools==4.69.1",
#   "skia-pathops==0.9.2",
# ]
# ///

import math
import os
from functools import reduce
from pathlib import Path

import pathops as po
from fontTools.agl import UV2AGL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path

os.chdir(Path(__file__).resolve().parent)
family = "Silent Way"
dot_power = 4  # Try 2 for a circle or 6 for a squarer dot.


def path(d):
    if not isinstance(d, str):
        return d
    p = po.Path()
    parse_path(d, p.getPen())
    p.simplify(clockwise=True)
    return p


def union(*parts):
    return reduce(
        lambda a, b: po.op(a, b, po.PathOp.UNION, clockwise=True), map(path, parts)
    )


def minus(a, b):
    return po.op(path(a), path(b), po.PathOp.DIFFERENCE, clockwise=True)


def box(l, b, r, t):
    return path(f"M{l} {b}H{r}V{t}H{l}Z")


def dot(x=0, y=0, w=116):
    return move(superellipse(w, w, dot_power), x, y)


def move(p, x, y):
    return path(p).transform(1, 0, 0, 1, x, y)


def scale(p, x, y):
    scaled = path(p).transform(x, 0, 0, y, 0, 0)
    # A reflection flips the normal used to grow a stroke in weight_deltas.
    if x * y < 0:
        scaled.reverse()
    return scaled


def superellipse(w, h, power):
    """Fit quadratic arcs through the polar samples of a Lamé curve."""
    p = po.Path()

    def point(theta):
        x, y = math.cos(theta), math.sin(theta)
        r = (abs(x) ** power + abs(y) ** power) ** (-1 / power)
        return w * (1 + x * r) / 2, h * (1 + y * r) / 2

    step = -math.tau / 32
    a = point(0)
    p.moveTo(*a)
    for i in range(32):
        m, b = point((i + 0.5) * step), point((i + 1) * step)
        q = [2 * m[j] - (a[j] + b[j]) / 2 for j in (0, 1)]
        # Keep axis extrema and their neighboring handles exactly aligned.
        for j, limit in enumerate([w, h]):
            if min(a[j], b[j]) < 0.001:
                q[j] = 0
            if max(a[j], b[j]) > limit - 0.001:
                q[j] = limit
        p.quadTo(*q, *b)
        a = b
    p.close()
    return p


def squircle_arc(x0, y0, x1, y1, power, vertical_first=True, segs=4):
    """Fit smooth quadratic arcs along one superellipse quadrant from (x0,y0) to (x1,y1)."""
    dx, dy = x1 - x0, y1 - y0

    def pt(t):
        if vertical_first:
            u = 1.0 - (math.cos(t) ** (2.0 / power))
            v = math.sin(t) ** (2.0 / power)
        else:
            u = math.sin(t) ** (2.0 / power)
            v = 1.0 - (math.cos(t) ** (2.0 / power))
        return x0 + dx * u, y0 + dy * v

    cmds = []
    a = (x0, y0)
    for i in range(segs):
        t0 = (math.pi / 2) * (i / segs)
        t1 = (math.pi / 2) * ((i + 1) / segs)
        m = pt((t0 + t1) / 2)
        b = pt(t1)
        qx = 2 * m[0] - (a[0] + b[0]) / 2
        qy = 2 * m[1] - (a[1] + b[1]) / 2
        cmds.append(f"Q{qx:.1f} {qy:.1f} {b[0]:.1f} {b[1]:.1f}")
        a = b
    return " ".join(cmds)


def skewed_squircle(x0, y0, x1, y1, slope_dx_dy, power, vertical_first=True, segs=4):
    """Affine superellipse quadrant with C1 tangent along slope_dx_dy (dx/dy) for diagonal joins."""
    if vertical_first:
        cx, cy = x0 + slope_dx_dy * (y1 - y0), y1
    else:
        cx, cy = x1 + slope_dx_dy * (y0 - y1), y0

    def pt(t):
        s = 1.0 - (math.sin(t) ** (2.0 / power))
        c = 1.0 - (math.cos(t) ** (2.0 / power))
        return cx + (x0 - cx) * s + (x1 - cx) * c, cy + (y0 - cy) * s + (y1 - cy) * c

    cmds = []
    a = (x0, y0)
    for i in range(segs):
        t0 = (math.pi / 2) * (i / segs)
        t1 = (math.pi / 2) * ((i + 1) / segs)
        m, b = pt((t0 + t1) / 2), pt(t1)
        qx = 2 * m[0] - (a[0] + b[0]) / 2
        qy = 2 * m[1] - (a[1] + b[1]) / 2
        cmds.append(f"Q{qx:.1f} {qy:.1f} {b[0]:.1f} {b[1]:.1f}")
        a = b
    return " ".join(cmds)


def squircle_bowl(w, h, b, s=112, t=98):
    outside = superellipse(w, h, 4)
    inside = superellipse(w - 2 * s, h - 2 * t, 3)
    return move(minus(outside, move(inside, s, t)), 0, b)


def oval(w, h, r):
    return path(
        f"M0 {r}V{h - r}Q0 {h} {w / 2} {h}T{w} {h - r}V{r}Q{w} 0 {w / 2} 0T0 {r}Z"
    )


def bowl(w, h, b, s=112, t=98, r=188):
    outer = oval(w, h, r)
    inner = move(oval(w - 2 * s, h - 2 * t, r - t), s, t)
    ring = minus(outer, inner)
    return move(ring, 0, b)


shapes = {}
bearings = {}


def g(c, *parts, l=36, r=None):
    shapes[c] = union(*parts)
    bearings[c] = l, l if r is None else r


# Lowercase
stem = box(0, 0, 112, 540)
shoulder = path(
    "M72 329 "
    "Q72 552 240 552 "
    "Q382 552 382 380 "
    "V0 H270 V352 "
    "Q270 449 199 449 "
    "Q112 449 112 337 Z"
)
# Keep the original simple two-curve shoulder for the tutorial diagram, and give
# the final lowercase arches Inter-inspired deep stem crotches with squircle outer shoulders.
arch = path(
    "M102 375 "
    "Q136 552 268 552 "
    + squircle_arc(268, 552, 404, 345, 3.8, False)
    + " V0 H292 V345 "
    + squircle_arc(292, 345, 220, 452, 2.7, True)
    + " Q112 452 112 315 Z"
)
arch_m = path(
    "M102 375 "
    "Q134 552 262 552 "
    + squircle_arc(262, 552, 396, 345, 3.8, False)
    + " V0 H284 V345 "
    + squircle_arc(284, 345, 214, 452, 2.7, True)
    + " Q112 452 112 315 Z"
)
g("n", stem, arch, l=34, r=30)
g("h", box(0, 0, 112, 740), arch, l=34, r=30)
g("m", stem, arch_m, move(arch_m, 284, 0), l=34, r=30)
g("u", move(scale(shapes["n"], -1, -1), 404, 540), l=30, r=34)
# Keep the original two-oval drawing available for the comparison.
first_o = bowl(392, 564, -12)
g("o", squircle_bowl(392, 564, -12), l=29)
# Deep Inter-inspired top and bottom crotches on the stem side; squircle tension on the outer side.
bp = path(
    "M102 385 "
    "Q136 552 256 552 "
    + squircle_arc(256, 552, 402, 346, 3.8, False)
    + " V194 "
    + squircle_arc(402, 194, 256, -12, 3.8, True)
    + " Q136 -12 102 155 "
    + "L112 190 "
    + "Q112 89 212 89 "
    + squircle_arc(212, 89, 290, 194, 2.7, False)
    + " V346 "
    + squircle_arc(290, 346, 212, 451, 2.7, True)
    + " Q112 451 112 350 Z"
)
g("b", bp, box(0, 0, 112, 740), l=38, r=28)
g("p", bp, box(0, -198, 112, 540), l=38, r=28)
for c, h in [("d", 740), ("q", 540)]:
    g(c, scale(union(bp, box(0, -198 if c == "q" else 0, 112, h)), -1, 1), l=28, r=38)
# Double-story lowercase a with matching squircle corner tension on both arch and bowl.
a_arch = path(
    "M20 384 "
    + squircle_arc(20, 384, 204, 552, 3.6, True)
    + " "
    + squircle_arc(204, 552, 388, 350, 4.0, False)
    + " V0 H276 V350 "
    + squircle_arc(276, 350, 198, 458, 2.7, True)
    + " "
    + squircle_arc(198, 458, 122, 384, 2.7, False)
    + " Z"
)
a_bowl_out = path(
    "M290 328 L164 324 "
    + squircle_arc(164, 324, 0, 156, 3.8, False)
    + " "
    + squircle_arc(0, 156, 152, -12, 3.8, True)
    + " Q232 -12 284 78 L290 328 Z"
)
a_bowl_in = path(
    "M276 238 L176 234 "
    + squircle_arc(176, 234, 104, 156, 2.7, False)
    + " "
    + squircle_arc(104, 156, 174, 78, 2.7, True)
    + " Q244 78 276 140 Z"
)
g("a", minus(union(a_arch, a_bowl_out), a_bowl_in), l=30, r=43)
single_a = scale(union(bp, box(0, 0, 112, 540)), -1, 1)
g(
    "g",
    single_a,
    "M-112 50 H0 V-14 "
    + squircle_arc(0, -14, -201, -207, 3.8, True)
    + " Q-320 -207 -377 -141 L-315 -68 Q-273 -112 -203 -112 "
    + squircle_arc(-203, -112, -112, -15, 2.7, False)
    + " Z",
    l=30,
    r=43,
)
g("c", minus(shapes["o"], box(230, 193, 420, 347)), l=29, r=24)
g("e", minus(shapes["o"], box(228, 154, 410, 247)), box(65, 235, 392, 320), l=29, r=28)
g("i", stem, dot(-2, 613), l=44)
g(
    "j",
    stem,
    dot(-2, 613),
    "M0 40 H112 V-44 "
    + squircle_arc(112, -44, -29, -200, 3.8, True)
    + " H-72 V-102 H-49 "
    + squircle_arc(-49, -102, 0, -39, 2.6, False)
    + " Z",
    l=-19,
    r=43,
)
g(
    "l",
    "M0 740 H112 V150 "
    + squircle_arc(112, 150, 163, 96, 2.6, True)
    + " H178 V0 H139 "
    + squircle_arc(139, 0, 0, 145, 3.8, False)
    + " Z",
    l=43,
    r=16,
)
g(
    "t",
    "M64 675 H176 V173 "
    + squircle_arc(176, 173, 239, 98, 2.6, True)
    + " H272 V0 H208 "
    + squircle_arc(208, 0, 64, 161, 3.8, False)
    + " Z",
    box(0, 445, 269, 540),
    l=13,
    r=18,
)
g(
    "f",
    "M65 0 V555 "
    + squircle_arc(65, 555, 227, 740, 3.8, True)
    + " H284 V640 H247 "
    + squircle_arc(247, 640, 177, 557, 2.6, False)
    + " V0 Z",
    box(0, 445, 273, 540),
    l=12,
    r=4,
)
g(
    "r",
    stem,
    "M102 385 "
    "Q136 552 248 552 "
    "L288 548 "
    "V442 "
    "L244 446 "
    "Q112 446 112 315 Z",
    l=34,
    r=-4,
)
g(
    "k",
    box(0, 0, 112, 740),
    "M80 215 L268 540 H394 L238 292 L410 0 H281 L170 201 L93 97Z",
    l=43,
    r=9,
)
g("v", "M0 540 H118 L213 137 L309 540 H424 L273 0 H151Z", l=8)
g(
    "w",
    "M0 540 H110 L179 177 L258 540 H361 L440 177 L510 540 H619 L493 0 H385 L309 341 L234 0 H126Z",
    l=9,
)
g(
    "x",
    "M0 540 H125 L217 361 L310 540 H433 L281 275 L444 0 H316 L216 184 L116 0 H-7 L153 273Z",
    l=9,
)
g(
    "y",
    "M0 540 H119 L220 164 L311 540 H426 L268 -24 "
    + skewed_squircle(268, -24, 94, -197, 0.280, 3.8, True)
    + " H39 V-99 H86 "
    + skewed_squircle(86, -99, 160, -24, 0.323, 2.6, False)
    + " L167 0 Z",
    l=8,
)
g("z", "M0 540 H366 V454 L133 97 H370 V0 H-6 V87 L229 444 H0Z", l=20)
snake = path(
    "M386 406 L281 396 "
    + squircle_arc(281, 396, 194, 463, 2.5, True)
    + " "
    + squircle_arc(194, 463, 118, 404, 2.5, False)
    + " Q118 362 185 344 L259 321 Q391 282 391 178 "
    + squircle_arc(391, 178, 189, -12, 3.1, True)
    + " "
    + squircle_arc(189, -12, -4, 148, 3.1, False)
    + " L102 158 "
    + squircle_arc(102, 158, 193, 80, 2.5, True)
    + " "
    + squircle_arc(193, 80, 282, 150, 2.5, False)
    + " Q282 194 208 215 L136 239 Q10 278 10 388 "
    + squircle_arc(10, 388, 198, 552, 3.1, True)
    + " "
    + squircle_arc(198, 552, 386, 406, 3.1, False)
    + " Z"
)
g("s", snake, l=22)
# Capitals
bar = box(0, 0, 119, 720)
g("A", "M0 0 L194 720 H336 L530 0 H404 L264 581 L123 0Z", box(118, 149, 420, 250), l=9)
g(
    "V",
    move(scale(path("M0 0 L194 720 H336 L530 0 H404 L264 581 L123 0Z"), 1, -1), 0, 720),
    l=7,
)
g("H", bar, move(bar, 332, 0), box(60, 313, 400, 420), l=50)
g("I", bar, box(-83, 0, 202, 96), box(-83, 624, 202, 720), l=29)
g("L", bar, box(0, 0, 376, 106), l=50, r=12)
g("T", bar, box(-161, 614, 280, 720), l=10)
g("F", bar, box(0, 615, 378, 720), box(0, 305, 332, 410), l=50, r=18)
g("E", shapes["F"], box(0, 0, 387, 105), l=50, r=25)
g("O", squircle_bowl(464, 744, -12, 120, 106), l=34)
g("C", minus(shapes["O"], box(248, 233, 500, 485)), l=34, r=27)
g("G", minus(shapes["O"], box(243, 340, 490, 490)), box(241, 285, 464, 383), l=34, r=34)
g("Q", shapes["O"], "M223 192 H340 L506 -53 H382Z", l=34, r=-8)
g(
    "U",
    "M0 720 H119 V224 "
    + squircle_arc(119, 224, 227, 95, 2.8, True)
    + " "
    + squircle_arc(227, 95, 335, 224, 2.8, False)
    + " V720 H454 V225 "
    + squircle_arc(454, 225, 227, -12, 4.0, True)
    + " "
    + squircle_arc(227, -12, 0, 225, 4.0, False)
    + " Z",
    l=44,
)
g(
    "J",
    "M0 720 H119 V213 "
    + squircle_arc(119, 213, -91, -12, 4.0, True)
    + " "
    + squircle_arc(-91, -12, -291, 205, 4.0, False)
    + " V242 H-174 V204 "
    + squircle_arc(-174, 204, -88, 93, 2.8, True)
    + " "
    + squircle_arc(-88, 93, 0, 210, 2.8, False)
    + " Z",
    l=21,
    r=44,
)
g("K", bar, "M75 291 L319 720 H456 L269 405 L474 0 H336 L194 297 L87 131Z", l=50, r=10)
g(
    "M",
    "M0 0 V720 H149 L304 254 L457 720 H605 V0 H491 V474 L351 70 H254 L114 474 V0Z",
    l=50,
)
g("N", "M0 0 V720 H117 L351 241 V720 H465 V0 H352 L114 482 V0Z", l=50)


def half(w, y, t):
    mid = (y + t) / 2
    return minus(
        path(
            f"M0 {y} V{t} H209 "
            + squircle_arc(209, t, w, mid, 3.8, False)
            + " "
            + squircle_arc(w, mid, 209, y, 3.8, True)
            + " Z"
        ),
        path(
            f"M119 {y + 101} V{t - 101} H207 "
            + squircle_arc(207, t - 101, w - 119, mid, 2.7, False)
            + " "
            + squircle_arc(w - 119, mid, 207, y + 101, 2.7, True)
            + " Z"
        ),
    )


g("P", bar, half(442, 271, 720), l=50, r=24)
g("R", bar, half(440, 290, 720), "M179 328 H310 L467 0 H332Z", l=50, r=15)
g("B", bar, half(432, 321, 720), half(459, 0, 423), l=50, r=31)
g(
    "D",
    minus(
        path(
            "M0 0 V720 H209 "
            + squircle_arc(209, 720, 470, 459, 4.0, False)
            + " V261 "
            + squircle_arc(470, 261, 209, 0, 4.0, True)
            + " Z"
        ),
        path(
            "M119 106 V614 H205 "
            + squircle_arc(205, 614, 350, 454, 2.8, False)
            + " V266 "
            + squircle_arc(350, 266, 205, 106, 2.8, True)
            + " Z"
        ),
    ),
    l=50,
    r=34,
)
# Give the capital its own spine. Keep the same ink box and side bearings.
# These two Y values are the old edges at the horizontal centre of the S.
trim = 20
upper = 455 - trim
lower = 292 + trim
capital_s = path(
    "M456 540 L341 528 "
    + squircle_arc(341, 528, 232, 625, 2.5, True)
    + " "
    + squircle_arc(232, 625, 130, 536, 2.5, False)
    + f" Q130 {upper + 36} 231 {upper} L311 {upper - 30} Q462 350 462 222 "
    + squircle_arc(462, 222, 226, -16, 3.1, True)
    + " "
    + squircle_arc(226, -16, 0, 196, 3.1, False)
    + " L115 208 "
    + squircle_arc(115, 208, 230, 95, 2.5, True)
    + " "
    + squircle_arc(230, 95, 345, 196, 2.5, False)
    + f" Q345 {lower - 41} 231 {lower} L155 {lower + 28} Q16 388 16 518 "
    + squircle_arc(16, 518, 236, 734, 3.1, True)
    + " "
    + squircle_arc(236, 734, 456, 540, 3.1, False)
    + " Z"
)
g("S", capital_s, l=26)
g(
    "W",
    "M0 720 H108 L206 168 L328 720 H421 L543 168 L641 720 H749 L594 0 H492 L374 532 L257 0 H155Z",
    l=10,
)
g(
    "X",
    "M0 720 H126 L259 464 L392 720 H518 L329 364 L526 0 H396 L259 258 L122 0 H-8 L189 364Z",
    l=10,
)
g("Y", "M0 720 H133 L258 420 L386 720 H516 L317 302 V0 H198 V302Z", l=6)
g("Z", "M0 720 H436 V615 L146 106 H441 V0 H-6 V105 L284 614 H0Z", l=22)
# Figures and marks
g("0", squircle_bowl(430, 744, -12, 113, 103), l=34)
g("1", "M0 594 L171 720 H265 V0 H148 V574 L53 505Z", box(28, 0, 385, 99), l=45)
g(
    "2",
    "M0 501 "
    + squircle_arc(0, 501, 213, 732, 3.6, True)
    + " "
    + squircle_arc(213, 732, 419, 533, 3.6, False)
    + " Q419 420 300 289 L139 104 H422 V0 H-3 V96 L230 370 Q301 453 301 524 "
    + squircle_arc(301, 524, 211, 630, 2.6, True)
    + " "
    + squircle_arc(211, 630, 116, 501, 2.6, False)
    + " Z",
    l=32,
)
g(
    "3",
    "M4 530 "
    + squircle_arc(4, 530, 213, 732, 3.5, True)
    + " "
    + squircle_arc(213, 732, 416, 548, 3.5, False)
    + " Q416 423 320 377 Q431 345 431 195 "
    + squircle_arc(431, 195, 213, -12, 3.6, True)
    + " "
    + squircle_arc(213, -12, -5, 200, 3.6, False)
    + " H110 "
    + squircle_arc(110, 200, 213, 91, 2.6, True)
    + " "
    + squircle_arc(213, 91, 313, 204, 2.6, False)
    + " Q313 322 199 322 H145 V419 H196 Q299 419 299 533 "
    + squircle_arc(299, 533, 209, 631, 2.6, True)
    + " "
    + squircle_arc(209, 631, 116, 530, 2.6, False)
    + " Z",
    l=30,
)
g(
    "4",
    minus(
        "M0 239 L245 720 H381 V249 H454 V149 H381 V0 H267 V149 H0Z",
        "M120 249 H267 V551Z",
    ),
    l=20,
)
g(
    "5",
    "M23 720 H410 V617 H129 L118 426 Q162 468 239 468 "
    + squircle_arc(239, 468, 432, 238, 3.8, False)
    + " "
    + squircle_arc(432, 238, 210, -12, 3.8, True)
    + " "
    + squircle_arc(210, -12, -1, 192, 3.8, False)
    + " H115 "
    + squircle_arc(115, 192, 210, 90, 2.7, True)
    + " "
    + squircle_arc(210, 90, 315, 234, 2.7, False)
    + " "
    + squircle_arc(315, 234, 219, 371, 2.7, True)
    + " Q154 371 119 311 L11 328 Z",
    l=32,
)
g(
    "6",
    squircle_bowl(430, 460, -12, 113, 98),
    "M0 216 V489 "
    + squircle_arc(0, 489, 223, 732, 3.8, True)
    + " "
    + squircle_arc(223, 732, 423, 554, 3.6, False)
    + " L310 542 "
    + squircle_arc(310, 542, 219, 632, 2.7, True)
    + " "
    + squircle_arc(219, 632, 113, 486, 2.7, False)
    + " V215 Z",
    l=33,
)
g("9", move(scale(shapes["6"], -1, -1), 430, 720), l=33)
g("7", "M0 720 H430 V628 L201 0 H74 L306 613 H0Z", l=25)
g(
    "8",
    squircle_bowl(437, 433, -12, 114, 98),
    move(squircle_bowl(398, 399, 333, 112, 98), 20, 0),
    l=30,
)
g(".", dot(), l=45)
comma = path(
    "M0 58 "
    + squircle_arc(0, 58, 58, 116, dot_power, True)
    + " "
    + squircle_arc(58, 116, 116, 58, dot_power, False)
    + " V18 Q116 -68 44 -143 H-14 Q28 -68 28 2 Q0 8 0 58 Z"
)
g(",", comma, l=23, r=45)
g(":", dot(), dot(0, 357), l=51)
g(";", shapes[","], dot(0, 357), l=29, r=51)
g("!", dot(), "M-4 720 H120 L108 187 H9Z", l=53)
g(
    "?",
    "M0 505 "
    + squircle_arc(0, 505, 208, 732, 3.6, True)
    + " "
    + squircle_arc(208, 732, 412, 538, 3.6, False)
    + " Q412 446 334 363 L284 310 Q246 272 246 186 H136 Q136 305 199 375 L253 436 Q295 484 295 531 "
    + squircle_arc(295, 531, 206, 628, 2.6, True)
    + " "
    + squircle_arc(206, 628, 114, 505, 2.6, False)
    + " Z",
    dot(132),
    l=23,
    r=30,
)
g("-", box(0, 228, 274, 324), l=37)
for c, w in [("–", 455), ("—", 810)]:
    g(c, box(0, 235, w, 317), l=37)
g("_", box(0, -118, 478, -39), l=0)
g("+", box(0, 252, 428, 344), box(168, 83, 260, 513), l=39)
g("=", box(0, 168, 428, 253), box(0, 353, 428, 438), l=39)
g("/", "M0 -81 L275 756 H377 L101 -81Z", l=8)
g("\\", scale(shapes["/"], -1, 1), l=8)
g(
    "(",
    "M170 -165 Q0 14 0 292 Q0 571 170 750 L240 698 Q110 529 110 292 Q110 54 240 -113Z",
    l=34,
    r=13,
)
g(")", scale(shapes["("], -1, 1), l=13, r=34)
g("[", "M0 -152 V746 H203 V665 H99 V-70 H203 V-152Z", l=40, r=18)
g("]", scale(shapes["["], -1, 1), l=18, r=40)
g("'", box(0, 493, 87, 720), l=37)
g('"', shapes["'"], move(shapes["'"], 154, 0), l=37)
g("’", move(shapes[","], 0, 610), l=16, r=35)
g("‘", move(scale(shapes["’"], -1, -1), 112, 1190), l=35, r=16)
for c, a in [("“", "‘"), ("”", "’")]:
    g(c, shapes[a], move(shapes[a], 166, 0), l=24)
g("…", dot(), dot(190), dot(380), l=42)
g(
    "%",
    squircle_bowl(248, 328, 404, 84, 78),
    move(squircle_bowl(248, 328, -12, 84, 78), 362, 0),
    "M60 0 L456 720 H546 L150 0Z",
    l=25,
)
g(
    "#",
    box(0, 197, 476, 279),
    box(31, 439, 507, 521),
    "M56 0 L158 721 H249 L147 0Z",
    "M255 0 L357 721 H448 L346 0Z",
    l=28,
)
# Build the ampersand as two closed counters and a rising arm.
g(
    "&",
    "M457 0 L104 417 Q40 492 40 574 Q40 732 213 732 Q382 732 382 582 Q382 493 257 401 L162 331 Q103 285 103 205 Q103 87 225 87 Q381 87 412 324 H513 Q482 -12 222 -12 Q-5 -12 -5 198 Q-5 323 100 405 L208 485 Q277 534 277 580 Q277 642 213 642 Q145 642 145 574 Q145 532 196 468 L594 0Z",
    l=25,
)
g("$", shapes["S"], box(183, 680, 273, 809), box(183, -96, 273, 29), l=26)
g("<", "M0 251 V333 L397 551 V443 L122 293 L397 141 V35Z", l=40)
g(">", scale(shapes["<"], -1, 1), l=40)
g(
    "*",
    "M108 724 H206 L191 604 L302 660 L332 568 L212 544 L298 450 L218 394 L157 498 L96 394 L16 450 L102 544 L-18 568 L12 660 L123 604Z",
    l=24,
)
g("|", box(0, -180, 90, 766), l=70)
g("^", "M0 370 L162 720 H258 L420 370 H321 L210 609 L99 370Z", l=30)
g("`", "M0 748 H136 L216 580 H112Z", l=34)
g(
    "~",
    "M0 236 Q12 385 127 385 Q177 385 239 351 Q349 293 357 385 H439 Q428 236 312 236 Q264 236 197 271 Q94 325 82 236Z",
    l=39,
)
g(
    "{",
    "M235 -158 "
    + squircle_arc(235, -158, 58, 23, 3.6, False)
    + " V164 Q58 247 -15 247 V342 Q58 342 58 425 V562 "
    + squircle_arc(58, 562, 235, 747, 3.6, True)
    + " V663 "
    + squircle_arc(235, 663, 154, 548, 2.6, False)
    + " V410 Q154 329 96 295 Q154 260 154 180 V38 "
    + squircle_arc(154, 38, 235, -73, 2.6, True)
    + " Z",
    l=26,
    r=18,
)
g("}", scale(shapes["{"], -1, 1), l=18, r=26)
# Build @ with squircle bowls so the inner 'a' flows directly into the descending stem with no step.
at_bowl = minus(
    path(
        "M422 507 H340 "
        + squircle_arc(340, 507, 180, 356, 3.8, False)
        + " V252 "
        + squircle_arc(180, 252, 332, 102, 3.8, True)
        + " Q395 102 422 145 V507 Z"
    ),
    path(
        "M392 430 H340 "
        + squircle_arc(340, 430, 266, 346, 2.7, False)
        + " V260 "
        + squircle_arc(266, 260, 340, 176, 2.7, True)
        + " Q392 176 392 238 V430 Z"
    ),
)
g(
    "@",
    at_bowl,
    "M475 507 V246 Q475 172 526 172 "
    + squircle_arc(526, 172, 597, 354, 3.0, False)
    + " "
    + squircle_arc(597, 354, 347, 644, 3.4, True)
    + " "
    + squircle_arc(347, 644, 85, 293, 3.4, False)
    + " "
    + squircle_arc(85, 293, 356, -45, 3.4, True)
    + " Q464 -45 549 9 L590 -66 Q483 -131 352 -131 "
    + squircle_arc(352, -131, -7, 293, 3.8, False)
    + " "
    + squircle_arc(-7, 293, 349, 732, 3.8, True)
    + " "
    + squircle_arc(349, 732, 685, 356, 3.8, False)
    + " "
    + squircle_arc(685, 356, 515, 86, 3.4, True)
    + " Q392 86 392 209 V507 Z",
    l=27,
)
g(" ", po.Path(), l=222, r=0)
g(".notdef", minus(box(0, 0, 422, 720), box(70, 70, 352, 650)), l=38)


# The same outlines can carry different marks. Center on the ink,
# then keep the original advance width, including on a narrow i.
acute = path("M-91 0 L-2 131 H124 L-5 0Z")
grave = scale(acute, -1, 1)
tilde = path(
    "M-158 0 Q-148 136 -54 136 Q-12 136 36 105 Q78 78 82 136 H162 Q158 0 64 0 Q18 0 -32 32 Q-74 59 -78 0Z"
)
dieresis = union(dot(-111, 2, 90), dot(21, 2, 90))
circumflex = path("M-154 0 L-52 128 H52 L154 0 H53 L0 63 L-53 0Z")
ring_mark = move(
    minus(superellipse(168, 168, 2), move(superellipse(44, 44, 2), 62, 62)), -84, -14
)
cedilla = path(
    "M-38 24 H48 V-32 Q114 -34 114 -110 Q114 -212 -26 -212 Q-66 -212 -90 -198 L-74 -124 Q-52 -130 -26 -130 Q30 -130 30 -108 Q30 -88 -38 -88 Z"
)


def accent(letter, base, mark):
    original = shapes[base]
    left, _, right, _ = original.bounds
    center = (left + right) / 2
    height = 782 if base.isupper() else 610
    if mark is cedilla:
        height = 0
    if base == "i":
        original = stem
        mark = scale(mark, 0.76, 1)
    combined = union(original, move(mark, center, height))
    x0, _, x1, _ = combined.bounds
    a, b = bearings[base]
    g(letter, combined, l=round(a + x0 - left), r=round(b + right - x1))


accent("é", "e", acute)
accent("ñ", "n", tilde)
accent("ü", "u", dieresis)
for letters, bases, mark in [
    ("áíóúýÁÉÍÓÚÝ", "aiouyAEIOUY", acute),
    ("àèìòùÀÈÌÒÙ", "aeiouAEIOU", grave),
    ("ãõÃÑÕ", "aoANO", tilde),
    ("äëïöÿÄËÏÖÜŸ", "aeioyAEIOUY", dieresis),
    ("âêîôûÂÊÎÔÛ", "aeiouAEIOU", circumflex),
    ("åÅ", "aA", ring_mark),
    ("çÇ", "cC", cedilla),
]:
    for letter, base in zip(letters, bases, strict=True):
        accent(letter, base, mark)


def name(c):
    return c if len(c) > 1 else UV2AGL.get(ord(c), f"uni{ord(c):04X}")


fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder([".notdef"] + [name(c) for c in shapes if len(c) == 1])
cmap = {ord(c): name(c) for c in shapes if len(c) == 1}
cmap[160] = "space"
fb.setupCharacterMap(cmap)
glyphs = {}
metrics = {}
for c, p in shapes.items():
    a, b = bearings[c]
    x, _, r, _ = p.bounds
    pen = TTGlyphPen(None)
    move(p, a - x, 0).draw(pen)
    glyphs[name(c)] = pen.glyph()
    metrics[name(c)] = (round(a + r - x + b), a if c != " " else 0)
fb.setupGlyf(glyphs)
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=960, descent=-230)
fb.setupNameTable(
    {
        "familyName": family,
        "styleName": "Bold",
        "uniqueFontIdentifier": family + " Bold 1.001",
        "fullName": family + " Bold",
        "psName": family.replace(" a ", " A ").replace(" ", "") + "-Bold",
        "version": "Version 1.001",
        "copyright": "Copyright 2026 The Silent Way Project Authors",
        "licenseDescription": "SIL Open Font License, Version 1.1",
        "licenseInfoURL": "https://openfontlicense.org/",
    }
)
fb.setupOS2(
    sTypoAscender=960,
    sTypoDescender=-230,
    usWinAscent=960,
    usWinDescent=230,
    sxHeight=540,
    sCapHeight=720,
    usWeightClass=700,
    usWidthClass=4,
    fsSelection=32,
)
fb.font["head"].macStyle = 1
fb.font["head"].fontRevision = 1.001
fb.setupPost()
pairs = {
    "AV": -78,
    "VA": -78,
    "WA": -50,
    "AW": -50,
    "Yo": -48,
    "To": -49,
    "Ta": -49,
    "Te": -49,
    "Ti": -8,
    "Ty": -30,
    "AT": -56,
    "TA": -56,
    "AY": -68,
    "YA": -68,
    "LT": -60,
    "LY": -70,
    "LV": -58,
    "LA": 8,
    "Pa": -12,
    "PA": -58,
    "Fo": -19,
    "FA": -41,
    "Vo": -36,
    "Va": -35,
    "Wo": -23,
    "Wa": -22,
    "Ye": -48,
    "Ya": -48,
    "We": -23,
    "Ve": -36,
    "Tr": -36,
    "Tu": -36,
    "Tw": -35,
    "T.": -65,
    "V.": -67,
    "Y.": -74,
    "P.": -65,
    "r.": -32,
    "v.": -34,
    "y.": -33,
}
addOpenTypeFeaturesFromString(
    fb.font,
    "feature kern { "
    + "".join(f"pos {name(a)} {name(b)} {v}; " for (a, b), v in pairs.items())
    + "} kern;",
)
fb.font.recalcTimestamp = False
fb.font["head"].created = fb.font["head"].modified = 3880310400
basename = family.replace(" a ", " A ").replace(" ", "")
fb.save(basename + "-Bold.ttf")
# Vary stroke thickness along the outward normals of the contours.
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.otlLib.builder import buildStatTable


def unit(a, b):
    x, y = b[0] - a[0], b[1] - a[1]
    length = math.hypot(x, y) or 1
    return x / length, y / length


def weight_deltas(glyph, amount, gn=""):
    pts, ends, flags = glyph.getCoordinates(fb.font["glyf"])
    # Cap inward thinning on narrow strokes/marks so nothing collapses at Light 300.
    thin = {
        "comma": 0.56,
        "semicolon": 0.56,
        "quoteright": 0.56,
        "quoteleft": 0.56,
        "quotedblleft": 0.56,
        "quotedblright": 0.56,
        "percent": 0.75,
        "asterisk": 0.72,
        "at": 0.85,
        "dollar": 0.88,
        "braceleft": 0.78,
        "braceright": 0.78,
        "bracketleft": 0.78,
        "bracketright": 0.78,
        "parenleft": 0.78,
        "parenright": 0.78,
        "underscore": 0.72,
        "hyphen": 0.75,
        "endash": 0.75,
        "emdash": 0.75,
        "equal": 0.75,
        "bar": 0.75,
        "grave": 0.75,
        "asciitilde": 0.75,
    }
    g_scale = thin.get(gn, 1.0) if amount < 0 else 1.0
    out = []
    first = 0
    for end in ends:
        ring = pts[first : end + 1]
        fl = flags[first : end + 1]
        first = end + 1
        n = len(ring)
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        w_span = max(xs) - min(xs)
        h_span = max(ys) - min(ys)
        min_span = min(w_span, h_span)
        max_span = max(w_span, h_span)
        area = sum(
            ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
            for i in range(n)
        )
        # Scale squircle dots uniformly around their center so superellipse curvature stays exact across weights.
        if area < 0 and abs(w_span - h_span) <= 4 and 80 <= max_span <= 130:
            cx = (min(xs) + max(xs)) / 2
            cy = (min(ys) + max(ys)) / 2
            s = max(0.50, 1.0 + 1.8 * amount / max_span)
            if min(ys) <= 4:
                cy_t = min(ys) + (h_span * s) / 2
            elif min(ys) > 580 and max_span > 100:
                cy_t = cy - (1.0 - s) * 28
            else:
                cy_t = cy
            for pt in ring:
                nx = cx + (pt[0] - cx) * s
                ny = cy_t + (pt[1] - cy) * s
                out.append((round(nx - pt[0]), round(ny - pt[1])))
            continue
        a = amount * g_scale
        if amount < 0:
            if area < 0 and max_span < 200:
                # Protect small solid marks (dots, dieresis, period, ring outer) without affecting tall stems or letter counters.
                a = amount * min(g_scale, max(0.54, min_span / 210))
            elif area > 0 and max_span < 95:
                # Protect tiny counter holes (such as the ring on å/Å).
                a = amount * min(g_scale, 0.54)
        for j, pt in enumerate(ring):
            # Clockwise outer edges, counterclockwise counters.
            u, v = unit(ring[j - 1], pt), unit(pt, ring[(j + 1) % n])
            dot_uv = u[0] * v[0] + u[1] * v[1]
            cross = u[0] * v[1] - u[1] * v[0]
            # Keep concave stem-to-arch V-crotches locked onto the shifted stem wall and moving with the arch thickness.
            is_curve_crotch = (
                (fl[j] & 1)
                and cross > 0
                and dot_uv < -0.55
                and (not (fl[(j + 1) % n] & 1) or not (fl[j - 1] & 1))
                and (abs(u[0]) < 0.05 or abs(v[0]) < 0.05)
            )
            if is_curve_crotch:
                if abs(u[0]) < 0.05:
                    dx = -u[1] * a
                    dy = -v[1] * a * 0.88
                else:
                    dx = -v[1] * a
                    dy = u[1] * a * 0.88
            else:
                d = max(0.18, 1 + dot_uv)
                dx = -(u[1] + v[1]) * a / d
                dy = (u[0] + v[0]) * a / d
            # Maintain height at the baseline, cap line and x-height.
            if gn in ("b", "d", "h", "p", "q", "g"):
                t_y = max(-1.0, min(1.0, 2 * (pt[1] + 12) / 564 - 1))
                dy -= a * t_y
            elif glyph.yMax - glyph.yMin > 360:
                dy -= a * (
                    2 * (pt[1] - glyph.yMin) / (glyph.yMax - glyph.yMin) - 1
                )
            out.append((round(dx), round(dy)))
    return out + [(0, 0)] * 4


axis = ("wght", 300, 700, 800, "Weight")
named = [
    (300, "Light"),
    (400, "Regular"),
    (500, "Medium"),
    (600, "SemiBold"),
    (700, "Bold"),
    (800, "ExtraBold"),
]
instances = [dict(location={"wght": w}, stylename=n) for w, n in named]
fb.setupFvar([axis], instances)
deltas = {}
for gn in glyphs:
    glyph = glyphs[gn]
    if not glyph.numberOfContours:
        deltas[gn] = []
        continue
    light = weight_deltas(glyph, -32, gn)
    heavy = weight_deltas(glyph, 8, gn)
    deltas[gn] = [
        TupleVariation({"wght": (-1, -1, 0)}, light),
        TupleVariation({"wght": (0, 1, 1)}, heavy),
    ]
fb.setupGvar(deltas)
buildStatTable(
    fb.font,
    [dict(tag="wght", name="Weight", values=[dict(value=w, name=n) for w, n in named])],
)
output = basename + "-Variable.ttf"
fb.save(output)
print(output)


# Universal Font Object source for visual editors.
from types import SimpleNamespace

from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.ufoLib import UFOWriter

with UFOWriter(
    family.replace(" a ", " A ").replace(" ", "") + "-Bold.ufo", formatVersion=3
) as ufo:
    ufo.writeInfo(
        SimpleNamespace(
            familyName=family,
            styleName="Bold",
            unitsPerEm=1000,
            ascender=800,
            descender=-200,
            xHeight=540,
            capHeight=720,
            openTypeOS2WeightClass=700,
            openTypeOS2WidthClass=4,
            copyright="Copyright 2026 The Silent Way Project Authors",
            openTypeNameLicense="SIL Open Font License, Version 1.1",
        )
    )
    ufo.writeLib({"public.glyphOrder": fb.font.getGlyphOrder()})
    ufo.writeKerning({(name(a), name(b)): v for (a, b), v in pairs.items()})
    layer = ufo.getGlyphSet()
    for gn in fb.font.getGlyphOrder():
        glyph = SimpleNamespace(
            width=metrics[gn][0], unicodes=[cp for cp, n in cmap.items() if n == gn]
        )

        def draw(pointpen, gn=gn):
            glyphs[gn].draw(SegmentToPointPen(pointpen), fb.font["glyf"])

        layer.writeGlyph(gn, glyph, draw)
    layer.writeContents()
    ufo.writeLayerContents()
