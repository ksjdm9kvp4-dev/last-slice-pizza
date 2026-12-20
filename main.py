#!/usr/bin/env python3
"""The Last Slice: a tiny pure-stdlib cartoon renderer.

Draws one 1024x1024 PNG: four diners (and one cat) frozen mid-reach
around the final slice of pizza, which glows like buried treasure.
No third-party packages: shapes are scanline-filled into a bytearray
at 2x supersampling, box-downsampled, and written as a PNG with zlib.
Fully deterministic -- same bytes on every run.
"""

import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024           # output size
FW, FH = W * SS, H * SS

fb = bytearray(FW * FH * 3)

# ---------------------------------------------------------------- palette
INK = (38, 34, 31)          # outline
BG = (18, 48, 62)           # deep teal wall
BG_DARK = (11, 32, 43)
CONE = (46, 88, 92)         # lamplight cone
LAMP = (32, 38, 48)
BULB = (255, 214, 110)
TABLE = (192, 122, 62)
TABLE_RIM = (124, 69, 32)
TABLE_LINE = (168, 102, 50)
BOX = (232, 200, 144)
BOX_IN = (244, 220, 171)
BOX_LID = (223, 186, 125)
GREASE = (222, 188, 128)
GLOW1 = (246, 193, 86)
GLOW2 = (255, 214, 102)
CHEESE = (255, 181, 46)
CHEESE_D = (240, 156, 32)
CRUST = (217, 138, 61)
CRUST_D = (185, 106, 40)
PEP = (201, 59, 46)
PEP_D = (160, 40, 32)
BASIL = (62, 140, 66)
PLATE = (240, 238, 230)
PLATE_RIM = (196, 196, 190)
WHITE = (255, 255, 255)
SWEAT = (110, 200, 245)
CAT = (240, 150, 60)
CAT_D = (205, 110, 40)
PINK = (245, 160, 170)


def _span(y, x0, x1, cb):
    if y < 0 or y >= FH:
        return
    if x0 < 0:
        x0 = 0
    if x1 > FW:
        x1 = FW
    if x1 <= x0:
        return
    i = (y * FW + x0) * 3
    fb[i:i + (x1 - x0) * 3] = cb * (x1 - x0)


def ellipse(cx, cy, rx, ry, color):
    cb = bytes(color)
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry) + 1
    for y in range(y0, y1):
        t = (y + 0.5 - cy) / ry
        if -1.0 <= t <= 1.0:
            dx = rx * math.sqrt(1.0 - t * t)
            _span(y, int(cx - dx), int(cx + dx), cb)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def poly(points, color):
    """Even-odd scanline polygon fill. Points in logical 1024 space."""
    cb = bytes(color)
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys)) + 1
    n = len(pts)
    for y in range(y0, y1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(xs[i]), int(xs[i + 1]), cb)


def thick_line(p1, p2, width, color):
    """Capsule: quad plus round caps."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * width / 2, dx / ln * width / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2, color)
    circle(x2, y2, width / 2, color)


def polyline(points, width, color):
    for a, b in zip(points, points[1:]):
        thick_line(a, b, width, color)


def arc_points(cx, cy, rx, ry, a0, a1, steps=40):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
             cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
            for i in range(steps + 1)]


def ring(cx, cy, r, width, color):
    polyline(arc_points(cx, cy, r, r, 0, 2 * math.pi, 48), width, color)


def rot_ellipse(cx, cy, rx, ry, angle, color):
    pts = []
    ca, sa = math.cos(angle), math.sin(angle)
    for i in range(48):
        t = 2 * math.pi * i / 48
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    poly(pts, color)


def sparkle(cx, cy, r, color):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.28
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    poly(pts, color)


def sweat_drop(cx, cy, s):
    poly([(cx, cy - s), (cx - s * 0.55, cy + s * 0.35),
          (cx + s * 0.55, cy + s * 0.35)], INK)
    circle(cx, cy + s * 0.35, s * 0.58, INK)
    poly([(cx, cy - s * 0.78), (cx - s * 0.4, cy + s * 0.32),
          (cx + s * 0.4, cy + s * 0.32)], SWEAT)
    circle(cx, cy + s * 0.35, s * 0.44, SWEAT)
    circle(cx - s * 0.16, cy + s * 0.22, s * 0.13, WHITE)


# ------------------------------------------------------------------- parts
def hand(wrist, angle, skin, scale=1.0, fork=False):
    """A reaching hand: palm + spread fingers pointing along `angle`."""
    dx, dy = math.cos(angle), math.sin(angle)
    px, py = wrist[0] + dx * 34 * scale, wrist[1] + dy * 34 * scale
    # fingers first (ink underlay, then skin)
    fingers = [(-0.52, 46), (-0.18, 62), (0.16, 66), (0.48, 52)]
    for spread, length in fingers:
        a = angle + spread
        base = (px + math.cos(a) * 16 * scale, py + math.sin(a) * 16 * scale)
        tip = (px + math.cos(a) * (16 + length) * scale,
               py + math.sin(a) * (16 + length) * scale)
        thick_line(base, tip, 21 * scale, INK)
    # thumb
    ta = angle + 1.15
    tbase = (px - dx * 6 * scale, py - dy * 6 * scale)
    ttip = (tbase[0] + math.cos(ta) * 44 * scale,
            tbase[1] + math.sin(ta) * 44 * scale)
    thick_line(tbase, ttip, 21 * scale, INK)
    rot_ellipse(px, py, 40 * scale, 34 * scale, angle, INK)
    for spread, length in fingers:
        a = angle + spread
        base = (px + math.cos(a) * 16 * scale, py + math.sin(a) * 16 * scale)
        tip = (px + math.cos(a) * (16 + length) * scale,
               py + math.sin(a) * (16 + length) * scale)
        thick_line(base, tip, 14 * scale, skin)
    thick_line(tbase, ttip, 14 * scale, skin)
    rot_ellipse(px, py, 34 * scale, 28 * scale, angle, skin)
    if fork:
        # a fork gripped like a spear, tines toward the slice
        hx, hy = px - dx * 14 * scale, py - dy * 14 * scale
        tx, ty = px + dx * 118 * scale, py + dy * 118 * scale
        thick_line((hx, hy), (tx, ty), 13 * scale, INK)
        thick_line((hx, hy), (tx, ty), 7 * scale, (205, 210, 216))
        for off in (-13, 0, 13):
            ox, oy = -dy * off * scale, dx * off * scale
            thick_line((tx + ox * 0.4, ty + oy * 0.4),
                       (tx + dx * 34 * scale + ox, ty + dy * 34 * scale + oy),
                       10 * scale, INK)
            thick_line((tx + ox * 0.4, ty + oy * 0.4),
                       (tx + dx * 34 * scale + ox, ty + dy * 34 * scale + oy),
                       5 * scale, (205, 210, 216))


def arm(shoulder, wrist, sleeve, skin, angle, scale=1.0, fork=False):
    """Sleeve then forearm, both with ink outline, ending in a hand."""
    mx = shoulder[0] + (wrist[0] - shoulder[0]) * 0.45
    my = shoulder[1] + (wrist[1] - shoulder[1]) * 0.45
    thick_line(shoulder, (mx, my), 92 * scale, INK)
    thick_line((mx, my), wrist, 62 * scale, INK)
    thick_line(shoulder, (mx, my), 78 * scale, sleeve)
    thick_line((mx, my), wrist, 48 * scale, skin)
    hand(wrist, angle, skin, scale, fork)


def eye(cx, cy, look_x, look_y, r=17):
    ellipse(cx, cy, r + 4, r * 1.15 + 4, INK)
    ellipse(cx, cy, r, r * 1.15, WHITE)
    circle(cx + look_x, cy + look_y, r * 0.48, INK)
    circle(cx + look_x + 3, cy + look_y - 4, r * 0.16, WHITE)


def brow(cx, cy, angle, length=42):
    dx, dy = math.cos(angle) * length / 2, math.sin(angle) * length / 2
    thick_line((cx - dx, cy - dy), (cx + dx, cy + dy), 11, INK)


def head_base(cx, cy, r, skin, shirt):
    # shoulders / torso
    ellipse(cx, cy + r * 1.55, r * 1.45, r * 1.05, INK)
    ellipse(cx, cy + r * 1.55, r * 1.38, r * 0.98, shirt)
    # face
    circle(cx, cy, r + 7, INK)
    circle(cx, cy, r, skin)
    # ears
    circle(cx - r, cy + 6, 20, INK)
    circle(cx + r, cy + 6, 20, INK)
    circle(cx - r, cy + 6, 14, skin)
    circle(cx + r, cy + 6, 14, skin)
    # cheeks
    ellipse(cx - r * 0.55, cy + r * 0.38, 20, 13, PINK)
    ellipse(cx + r * 0.55, cy + r * 0.38, 20, 13, PINK)


# ------------------------------------------------------------------- scene
def draw():
    # wall + vignette
    poly([(0, 0), (1024, 0), (1024, 1024), (0, 1024)], BG_DARK)
    ellipse(512, 470, 760, 620, BG)

    # lamplight cone + lamp
    poly([(468, 96), (556, 96), (790, 800), (234, 800)], CONE)
    thick_line((512, 0), (512, 46), 10, INK)
    poly([(428, 108), (596, 108), (552, 40), (472, 40)], INK)
    poly([(438, 100), (586, 100), (548, 48), (476, 48)], LAMP)
    circle(512, 112, 30, BULB)
    circle(512, 112, 19, (255, 240, 190))

    # ---- back diners (behind the table) ----
    # top-left: grandma, grey bun, glasses, sweet smile, lethal eyes
    gx, gy, gr = 188, 228, 112
    head_base(gx, gy, gr, (242, 196, 155), (122, 79, 163))
    circle(gx, gy - gr - 16, 44, INK)
    circle(gx, gy - gr - 16, 37, (205, 205, 210))
    poly(arc_points(gx, gy - 6, gr + 4, gr + 4, math.pi, 2 * math.pi) +
         [(gx + gr * 0.72, gy - gr * 0.52), (gx + gr * 0.4, gy - gr * 0.72),
          (gx, gy - gr * 0.58), (gx - gr * 0.4, gy - gr * 0.72),
          (gx - gr * 0.72, gy - gr * 0.52)], (205, 205, 210))
    eye(gx - 42, gy + 8, 9, 6)
    eye(gx + 42, gy + 8, 9, 6)
    ring(gx - 42, gy + 8, 34, 7, INK)
    ring(gx + 42, gy + 8, 34, 7, INK)
    thick_line((gx - 8, gy + 2), (gx + 8, gy + 2), 7, INK)
    brow(gx - 42, gy - 40, 0.35)
    brow(gx + 42, gy - 40, -0.35)
    polyline(arc_points(gx, gy + 34, 34, 26, 0.25, math.pi - 0.25, 20), 8, INK)
    sweat_drop(gx + gr + 30, gy - 62, 32)

    # top-right: cap backwards, beard, gritted teeth, locked stare
    mx, my, mr = 836, 228, 112
    head_base(mx, my, mr, (198, 134, 66), (46, 139, 139))
    ellipse(mx, my + mr * 0.52, mr * 0.86, mr * 0.62, (70, 48, 36))  # beard
    ellipse(mx, my + mr * 0.30, mr * 0.62, mr * 0.42, (198, 134, 66))
    poly(arc_points(mx, my - 14, mr + 6, mr * 0.92, math.pi, 2 * math.pi) +
         [(mx + mr, my - 14), (mx - mr, my - 14)], INK)
    poly(arc_points(mx, my - 14, mr, mr * 0.86, math.pi, 2 * math.pi) +
         [(mx + mr * 0.94, my - 14), (mx - mr * 0.94, my - 14)], (214, 69, 65))
    poly([(mx + mr * 0.7, my - mr * 0.72), (mx + mr * 1.42, my - mr * 0.55),
          (mx + mr * 1.36, my - mr * 0.30), (mx + mr * 0.72, my - mr * 0.38)],
         INK)  # backwards brim
    poly([(mx + mr * 0.72, my - mr * 0.66), (mx + mr * 1.34, my - mr * 0.52),
          (mx + mr * 1.29, my - mr * 0.35), (mx + mr * 0.74, my - mr * 0.42)],
         (214, 69, 65))
    eye(mx - 42, my + 6, -10, 7)
    eye(mx + 42, my + 6, -10, 7)
    brow(mx - 42, my - 34, -0.45)
    brow(mx + 42, my - 34, 0.45)
    # gritted teeth
    poly([(mx - 36, my + 52), (mx + 36, my + 52), (mx + 32, my + 82),
          (mx - 32, my + 82)], INK)
    poly([(mx - 31, my + 57), (mx + 31, my + 57), (mx + 28, my + 77),
          (mx - 28, my + 77)], WHITE)
    for i in range(-2, 3):
        thick_line((mx + i * 13, my + 57), (mx + i * 12, my + 77), 4, INK)
    thick_line((mx - 31, my + 67), (mx + 31, my + 67), 4, INK)
    sweat_drop(mx - mr - 30, my - 56, 32)
    sweat_drop(mx + mr + 14, my - 96, 20)

    # ---- table ----
    ellipse(512, 578, 462, 338, INK)
    ellipse(512, 570, 455, 331, TABLE_RIM)
    ellipse(512, 562, 438, 315, TABLE)
    for rx, ry in ((360, 252), (262, 180)):
        polyline(arc_points(512, 562, rx, ry, 0.15, math.pi - 0.15, 48),
                 5, TABLE_LINE)

    # empty plates with crumbs, one per diner
    for px, py in ((238, 452), (786, 452), (242, 742), (782, 742)):
        ellipse(px, py + 5, 66, 30, INK)
        ellipse(px, py, 63, 28, PLATE)
        ellipse(px, py, 44, 18, PLATE_RIM)
        ellipse(px, py - 2, 40, 16, PLATE)
        for cxx, cyy in ((-18, -3), (6, 4), (20, -5), (-2, -8)):
            circle(px + cxx, py + cyy, 4, CRUST_D)

    # ---- pizza box, lid open behind ----
    poly([(352, 436), (672, 436), (640, 292), (384, 292)], INK)
    poly([(360, 430), (664, 430), (634, 300), (390, 300)], BOX_LID)
    poly([(376, 418), (648, 418), (624, 316), (400, 316)], BOX_IN)
    circle(512, 368, 44, PEP)          # plain red roundel on the lid
    circle(512, 368, 44 - 9, BOX_IN)
    poly([(512, 392), (488, 352), (536, 352)], CHEESE)   # little slice mark
    polyline(arc_points(512, 352, 24, 10, math.pi, 2 * math.pi, 16), 9, CRUST)

    poly([(330, 430), (694, 430), (742, 752), (282, 752)], INK)
    poly([(338, 438), (686, 438), (732, 744), (292, 744)], BOX)
    poly([(362, 456), (662, 456), (700, 722), (324, 722)], BOX_IN)
    # grease ghosts of slices past
    for px, py, pr in ((420, 520, 52), (606, 520, 52), (512, 668, 58),
                       (408, 656, 44), (618, 656, 44)):
        ellipse(px, py, pr, pr * 0.72, GREASE)

    # treasure glow around the slice
    ellipse(512, 584, 192, 160, GLOW1)
    ellipse(512, 584, 158, 130, GLOW2)

    # ---- THE slice: crust up, tip toward the viewer ----
    tip = (512, 716)
    left = (384, 472)
    right = (640, 472)
    # ink silhouette, slightly larger
    poly([(512, 728), (368, 464)] +
         arc_points(512, 464, 144, 56, math.pi, 2 * math.pi, 32) +
         [(656, 464)], INK)
    # cheese body
    poly([tip, left] +
         arc_points(512, 472, 128, 48, math.pi, 2 * math.pi, 32) +
         [right], CHEESE)
    # melted cheese shading along the edges
    polyline([left, (470, 640), tip], 16, CHEESE_D)
    polyline([right, (554, 640), tip], 16, CHEESE_D)
    # crust band
    poly(arc_points(512, 472, 128, 48, math.pi, 2 * math.pi, 32) +
         arc_points(512, 486, 112, 40, 2 * math.pi, math.pi, 32), CRUST)
    polyline(arc_points(512, 458, 122, 44, math.pi + 0.25,
                        2 * math.pi - 0.25, 32), 10, CRUST_D)
    # a cheese drip off the tip
    thick_line((512, 704), (512, 734), 25, INK)
    thick_line((512, 704), (512, 732), 17, CHEESE)
    circle(512, 740, 14, INK)
    circle(512, 740, 10, CHEESE)
    # pepperoni + basil
    for px, py, pr in ((512, 540, 34), (452, 606, 27), (574, 606, 27),
                       (512, 648, 22)):
        circle(px, py, pr, PEP_D)
        circle(px, py, pr - 6, PEP)
        circle(px - pr * 0.3, py - pr * 0.3, pr * 0.22, (226, 110, 96))
    for px, py in ((470, 556), (556, 560), (512, 600), (488, 676)):
        ellipse(px, py, 13, 8, BASIL)

    # sparkles + tension ticks around the prize
    for px, py, pr in ((330, 392, 30), (694, 392, 30), (300, 596, 24),
                       (724, 596, 24)):
        sparkle(px, py, pr, WHITE)
    for ang in (0.5, 1.1, 2.0, 2.6, 3.6, 4.2, 5.1, 5.7):
        x1 = 512 + 262 * math.cos(ang)
        y1 = 584 + 216 * math.sin(ang)
        x2 = 512 + 296 * math.cos(ang)
        y2 = 584 + 244 * math.sin(ang)
        thick_line((x1, y1), (x2, y2), 9, WHITE)

    # ---- front diners ----
    # bottom-left: kid with a napkin bib, armed with a fork
    kx, ky, kr = 172, 858, 118
    head_base(kx, ky, kr, (141, 85, 36), (242, 194, 48))
    for hx, hy, hr in ((-78, -70, 42), (-30, -96, 48), (28, -96, 48),
                       (78, -68, 42), (-96, -28, 36), (96, -28, 36)):
        circle(kx + hx, ky + hy, hr, INK)
    for hx, hy, hr in ((-78, -70, 42), (-30, -96, 48), (28, -96, 48),
                       (78, -68, 42), (-96, -28, 36), (96, -28, 36)):
        circle(kx + hx, ky + hy, hr - 7, (36, 30, 28))
    eye(kx - 44, ky - 6, 10, -8, 19)
    eye(kx + 44, ky - 6, 10, -8, 19)
    brow(kx - 44, ky - 46, 0.5)
    brow(kx + 44, ky - 46, -0.5)
    ellipse(kx, ky + 58, 30, 24, INK)          # open, outraged mouth
    ellipse(kx, ky + 58, 23, 17, (122, 42, 42))
    ellipse(kx, ky + 68, 14, 8, (214, 110, 110))
    # napkin bib
    poly([(kx - 58, ky + 96), (kx + 58, ky + 96), (kx + 42, ky + 200),
          (kx - 42, ky + 200)], INK)
    poly([(kx - 50, ky + 102), (kx + 50, ky + 102), (kx + 36, ky + 192),
          (kx - 36, ky + 192)], WHITE)
    sweat_drop(kx + kr + 28, ky - 88, 30)

    # bottom-right: whistling, eyes elsewhere, hand creeping anyway
    wx, wy, wr = 852, 858, 118
    ellipse(wx, wy + 26, wr + 26, wr + 44, INK)     # bob hair mass
    ellipse(wx, wy + 26, wr + 18, wr + 36, (52, 40, 44))
    head_base(wx, wy, wr, (255, 219, 172), (63, 158, 77))
    poly(arc_points(wx, wy - 10, wr + 2, wr + 2, math.pi, 2 * math.pi) +
         [(wx + wr * 0.8, wy - wr * 0.42), (wx + wr * 0.35, wy - wr * 0.66),
          (wx - wr * 0.1, wy - wr * 0.5), (wx - wr * 0.55, wy - wr * 0.68),
          (wx - wr * 0.85, wy - wr * 0.4)], (52, 40, 44))
    eye(wx - 44, wy - 2, 11, -9)       # looking away, very casual
    eye(wx + 44, wy - 2, 11, -9)
    brow(wx - 44, wy - 44, -0.12)
    brow(wx + 44, wy - 44, -0.12)
    circle(wx + 6, wy + 56, 17, INK)   # puckered whistle lips
    circle(wx + 6, wy + 56, 11, (214, 110, 110))
    circle(wx + 6, wy + 56, 5, (122, 42, 42))
    # a musical note drifting from the whistle
    nx, ny = wx + 96, wy - 128
    ellipse(nx, ny, 17, 12, WHITE)
    thick_line((nx + 15, ny - 2), (nx + 15, ny - 58), 8, WHITE)
    poly([(nx + 15, ny - 58), (nx + 44, ny - 46), (nx + 44, ny - 24),
          (nx + 15, ny - 36)], WHITE)

    # ---- four arms, frozen inches from the prize ----
    arm((224, 362), (330, 452), (122, 79, 163), (242, 196, 155),
        math.atan2(540 - 452, 470 - 330))                    # grandma
    arm((800, 362), (694, 452), (46, 139, 139), (198, 134, 66),
        math.atan2(540 - 452, 554 - 694))                    # cap man
    arm((205, 884), (338, 682), (242, 194, 48), (141, 85, 36),
        math.atan2(620 - 682, 462 - 338), fork=True)         # kid + fork
    arm((810, 880), (694, 688), (63, 158, 77), (255, 219, 172),
        math.atan2(620 - 688, 562 - 694))                    # whistler

    # ---- fifth contestant: the cat, ears and one paw from below ----
    for ex in (448, 576):
        poly([(ex - 44, 1006), (ex, 902), (ex + 44, 1006)], INK)
        poly([(ex - 34, 1000), (ex, 918), (ex + 34, 1000)], CAT)
        poly([(ex - 17, 998), (ex, 942), (ex + 17, 998)], PINK)
    ellipse(512, 1056, 126, 100, INK)
    ellipse(512, 1056, 118, 92, CAT)
    for sx in (-54, 0, 54):
        thick_line((512 + sx, 976), (512 + sx, 1004), 11, CAT_D)
    eye(466, 1012, 0, -8, 19)         # eyes locked on the slice, from below
    eye(558, 1012, 0, -8, 19)
    # paw reaching up toward the tip, toe beans showing
    thick_line((624, 1024), (604, 884), 72, INK)
    thick_line((624, 1024), (604, 884), 58, CAT)
    for off in (-40, -13, 13, 40):
        circle(604 + off, 842 - abs(off) * 0.3, 25, INK)
    for off in (-40, -13, 13, 40):
        circle(604 + off, 842 - abs(off) * 0.3, 18, CAT)
        ellipse(604 + off, 838 - abs(off) * 0.3, 8, 10, PINK)
    ellipse(604, 888, 52, 46, INK)
    ellipse(604, 888, 45, 39, CAT)
    ellipse(604, 896, 20, 16, PINK)


# ------------------------------------------------------------------- output
def downsample():
    """2x2 box average from the supersampled framebuffer."""
    out = bytearray(W * H * 3)
    src = fb
    row = FW * 3
    for y in range(H):
        a = (2 * y) * row
        b = a + row
        o = y * W * 3
        for x in range(W):
            i = a + x * 6
            j = b + x * 6
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] +
                          src[j + 4] + 2) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] +
                          src[j + 5] + 2) >> 2
            o += 3
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not out_dir:
        out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    print("wrote %s (%d bytes, %dx%d)" % (path, len(data), W, H))


if __name__ == "__main__":
    main()
