#!/usr/bin/env python3
"""Deny Everything: a golden retriever sits proudly in the wreckage of an
exploded sofa cushion, one paw raised in solemn oath, fluff on its nose,
insisting it saw nothing. Pure stdlib, deterministic, no network.
Writes /output/entry.png (1024x1024), local fallback beside this file.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2


def hx(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        row = y * self.w * 3
        self.px[row + x0 * 3: row + (x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def poly(self, pts, col):
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, math.ceil(nodes[i] - 0.5),
                          math.floor(nodes[i + 1] - 0.5), col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0, a0=0.0, a1=360.0):
        steps = max(28, int(abs(a1 - a0) / 4))
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        pts = [(cx, cy)] if abs(a1 - a0) < 359 else []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def rrect(self, cx, cy, w, h, r, col, rot=0.0):
        pts = []
        for ccx, ccy, start in ((w/2-r, -h/2+r, -90), (w/2-r, h/2-r, 0),
                                (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180)):
            for i in range(9):
                t = math.radians(start + 90 * i / 8)
                pts.append((ccx + r * math.cos(t), ccy + r * math.sin(t)))
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        self.poly([(cx + x * cr - y * sr, cy + x * sr + y * cr)
                   for x, y in pts], col)

    def capsule(self, x1, y1, x2, y2, r, col):
        ang = math.atan2(y2 - y1, x2 - x1)
        pts = []
        for cx, cy, base in ((x2, y2, ang - math.pi / 2),
                             (x1, y1, ang + math.pi / 2)):
            for i in range(13):
                t = base + math.pi * i / 12
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        self.poly(pts, col)

    def line(self, pts, r, col):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], r, col)
        for x, y in pts:
            self.circle(x, y, r, col)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, rot=0.0):
        steps = max(14, int(abs(a1 - a0) / 5))
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.line(pts, r, col)

    def blob(self, cx, cy, rx, ry, col, seed=1, wobble=0.18, rot=0.0):
        rng = random.Random(seed)
        harm = [(rng.uniform(0.4, 1.0), rng.uniform(0, 6.28), k)
                for k in (2, 3, 5, 7)]
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        pts = []
        for i in range(80):
            t = 2 * math.pi * i / 80
            f = 1.0 + wobble * sum(a * math.sin(k * t + p)
                                   for a, p, k in harm) / 2.4
            ex, ey = rx * f * math.cos(t), ry * f * math.sin(t)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, col)
        return pts

    def text(self, x, y, s, size, col, bold=3):
        """Tiny 5x7 block font, enough for a speech bubble."""
        glyphs = FONT
        cx = x
        for ch in s.upper():
            rows = glyphs.get(ch, glyphs[" "])
            for ry, row in enumerate(rows):
                for rx, bit in enumerate(row):
                    if bit == "#":
                        self.rrect(cx + rx * size, y + ry * size,
                                   size + bold, size + bold, size * 0.32, col)
            cx += 6 * size
        return cx - x

    def downscale_png(self):
        s, w, h = self.ss, self.w // self.ss, self.h // self.ss
        raw = bytearray()
        src, stride = self.px, self.w * 3
        for y in range(h):
            raw.append(0)
            rows = [src[(y*s+d)*stride:(y*s+d)*stride + self.w*3]
                    for d in range(s)]
            for x in range(w):
                for ch in range(3):
                    total = 0
                    for d in range(s):
                        base = x * s * 3 + ch
                        for dx in range(s):
                            total += rows[d][base + dx * 3]
                    raw.append(total // (s * s))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))
        ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


FONT = {
    " ": ["     "] * 7,
    "I": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "W": ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "G": [" ####", "#    ", "#    ", "#  ##", "#   #", "#   #", " ####"],
    ".": ["     ", "     ", "     ", "     ", "     ", "     ", "  #  "],
    "!": ["  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "     ", "  #  "],
}


# Palette: teal sofa against golden dog, white fluff, warm room.
INK = hx("3a2a20"); WALL = hx("f6dfba"); WALL2 = hx("eecfa3")
FLOOR = hx("b07a45"); FLOOR_D = hx("8a5a30"); RUG = hx("c94f42")
RUG_D = hx("a83c32"); TEAL = hx("2e7f86"); TEAL_D = hx("1f5c63")
TEAL_L = hx("4aa3a8"); TEAL_XD = hx("17454b")
GOLD = hx("e8a83e"); GOLD_D = hx("c47f24"); GOLD_L = hx("f7c96b")
CREAM_FUR = hx("fbe3ae"); EAR = hx("b96f1e")
FLUFF = hx("ffffff"); FLUFF_SH = hx("e8e2d4"); FLUFF_MD = hx("f4efe2")
NOSE = hx("2b211c"); TONGUE = hx("f28b82"); CHEEK = hx("f2a65a")
RED = hx("d64541")


def fluff_puff(c, cx, cy, r, seed):
    """One cloud of cushion stuffing with a soft shadow underside."""
    c.blob(cx, cy + r * 0.22, r, r * 0.72, FLUFF_SH, seed=seed, wobble=0.26)
    c.blob(cx, cy, r, r * 0.74, FLUFF, seed=seed, wobble=0.26)
    c.blob(cx - r * 0.28, cy - r * 0.3, r * 0.5, r * 0.34, FLUFF,
           seed=seed + 50, wobble=0.3)
    c.arc(cx - r * 0.1, cy + r * 0.18, r * 0.55, r * 0.34, 15, 150, 3,
          FLUFF_SH)


def torn_flap(c, pts, seed):
    """A ripped cushion-fabric flap: teal outside, pale lining edge."""
    c.poly([(x, y + 7) for x, y in pts], TEAL_XD)
    c.poly(pts, TEAL)
    inner = [(pts[0][0] * 0.72 + pts[-1][0] * 0.28,
              pts[0][1] * 0.72 + pts[-1][1] * 0.28)]
    c.line(pts[:2], 5, hx("f2e7c8"))


def draw():
    c = Canvas(W, H, SS)
    rng = random.Random(20261215)

    # Warm wall with a big pale arch of light behind the crime scene.
    for y in range(0, H, 4):
        c.rrect(512, y + 2, W + 8, 6, 0, mix(WALL, WALL2, y / H))
    c.rrect(512, 470, 880, 940, 400, hx("fceecb"))
    c.rrect(512, 470, 800, 880, 360, hx("fff6dc"))
    # Picture frames, one knocked crooked by the blast.
    for fx, fy, rot, col in ((118, 168, -9, RED), (906, 150, 4, TEAL)):
        c.rrect(fx, fy, 128, 158, 10, INK, rot=rot)
        c.rrect(fx, fy, 110, 140, 6, hx("fdf6e3"), rot=rot)
        c.circle(fx, fy - 18, 26, GOLD_L)
        c.ellipse(fx, fy + 42, 42, 20, col, rot=rot)
    c.line([(84, 96), (118, 88)], 4, INK)

    # Floor and rug.
    c.rrect(512, 952, 1100, 170, 0, FLOOR)
    c.rrect(512, 884, 1100, 24, 8, mix(FLOOR, WALL, 0.35))
    for x in range(40, 1024, 150):
        c.capsule(x, 920, x - 30, 1024, 3, FLOOR_D)
    c.ellipse(512, 918, 470, 92, RUG_D)
    c.ellipse(512, 910, 470, 92, RUG)
    c.ellipse(512, 910, 392, 68, hx("d96a58"))
    c.arc(512, 910, 430, 80, 0, 360, 5, hx("f2c894"))

    # ---- The sofa: broad teal, back cushions, rolled arms ----
    c.ellipse(512, 862, 440, 40, mix(FLOOR, INK, 0.4))
    # Back
    c.rrect(512, 512, 856, 430, 90, TEAL_XD)
    c.rrect(512, 500, 856, 430, 90, TEAL)
    c.rrect(512, 452, 790, 330, 80, TEAL_L)
    # Back cushion seams and buttons (left intact, right slumped)
    for bx in (300, 724):
        c.rrect(bx, 478, 360, 300, 62, TEAL)
        c.rrect(bx, 462, 330, 262, 54, mix(TEAL, TEAL_L, 0.45))
    c.capsule(512, 340, 512, 620, 6, TEAL_D)
    for bx, by in ((300, 470), (724, 470)):
        for dx in (-90, 0, 90):
            for dy in (-62, 30):
                c.circle(bx + dx, by + dy, 9, TEAL_D)
                c.circle(bx + dx - 2, by + dy - 2, 4, TEAL_L)
    # A rip in the right back cushion, fluff escaping
    c.poly([(800, 400), (862, 452), (826, 470), (868, 528), (792, 520),
            (818, 462)], hx("f2e7c8"))
    fluff_puff(c, 838, 468, 44, 71)
    fluff_puff(c, 884, 522, 34, 72)

    # Seat base
    c.rrect(512, 726, 880, 190, 56, TEAL_XD)
    c.rrect(512, 712, 880, 190, 56, TEAL_D)
    c.rrect(512, 688, 840, 120, 46, TEAL)
    # Left seat cushion: the survivor, smugly intact
    c.rrect(272, 668, 380, 118, 44, TEAL_L)
    c.rrect(272, 656, 356, 96, 40, mix(TEAL_L, hx("ffffff"), 0.14))
    c.capsule(112, 690, 432, 690, 5, TEAL_D)
    # Right/centre seat cushion: exploded. Dark hollow, torn flaps.
    c.rrect(700, 676, 420, 128, 44, hx("123a40"))
    c.blob(700, 668, 196, 58, hx("f2e7c8"), seed=81, wobble=0.14)
    c.blob(700, 662, 178, 50, FLUFF_MD, seed=82, wobble=0.2)
    torn_flap(c, [(512, 640), (596, 560), (640, 646), (566, 676)], 1)
    torn_flap(c, [(858, 632), (946, 556), (922, 676), (838, 690)], 2)
    torn_flap(c, [(640, 716), (724, 790), (800, 712), (716, 690)], 3)
    # Springs poking out of the wreck, classic cartoon evidence
    for sx in (612, 782):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + 26 * math.sin(t * 18.8), 668 - 78 * t))
        c.line(pts, 6, hx("8d99a6"))
        c.line(pts, 3, hx("c7d2dc"))

    # Rolled arms over the seat ends
    for ax in (96, 928):
        c.rrect(ax, 620, 150, 330, 66, TEAL_XD)
        c.rrect(ax, 606, 150, 330, 66, TEAL)
        c.ellipse(ax, 462, 78, 62, TEAL_L)
        c.ellipse(ax, 456, 56, 42, mix(TEAL_L, hx("ffffff"), 0.18))
        c.arc(ax, 462, 40, 28, 0, 360, 6, TEAL_D)
    # Short wooden feet
    for fx in (150, 874):
        c.rrect(fx, 836, 44, 62, 10, hx("6e4525"))
    # Fluff already drifting on the arms and left cushion
    fluff_puff(c, 104, 430, 36, 91)
    fluff_puff(c, 238, 622, 40, 92)
    fluff_puff(c, 928, 424, 30, 93)

    # ---- The accused: planted dead centre in the wreckage ----
    # Tail thumping happily off to the right, feathered and unrepentant
    c.line([(668, 790), (812, 806), (902, 756)], 44, GOLD_D)
    c.line([(668, 782), (812, 796), (902, 746)], 36, GOLD)
    c.blob(908, 742, 58, 40, GOLD_L, seed=101, wobble=0.3, rot=-28)
    c.blob(838, 790, 62, 30, CREAM_FUR, seed=102, wobble=0.3, rot=-12)

    # Haunches splayed wide, sitting like it owns the crater
    c.ellipse(340, 764, 128, 118, GOLD_D, rot=18)
    c.ellipse(684, 764, 128, 118, GOLD_D, rot=-18)
    c.ellipse(336, 750, 122, 112, GOLD, rot=18)
    c.ellipse(688, 750, 122, 112, GOLD, rot=-18)
    c.blob(300, 700, 70, 84, GOLD_L, seed=103, wobble=0.16, rot=20)
    c.blob(724, 700, 70, 84, GOLD_L, seed=104, wobble=0.16, rot=-20)
    # Hind paws poking out front, toes up
    for px, rot in ((300, -14), (724, 14)):
        c.ellipse(px, 862, 86, 42, GOLD_D, rot=rot)
        c.ellipse(px, 852, 86, 42, GOLD_L, rot=rot)
        for dx in (-42, -14, 14, 42):
            c.capsule(px + dx, 832, px + dx, 862, 5, GOLD_D)
            c.ellipse(px + dx, 838, 13, 10, hx("e8a0a0"), rot=rot)

    # Torso: chest out, proud as a statue unveiling
    c.poly([(512, 420), (648, 500), (676, 720), (620, 856), (404, 856),
            (348, 720), (376, 500)], GOLD_D)
    c.poly([(512, 406), (644, 492), (670, 714), (614, 846), (410, 846),
            (354, 714), (380, 492)], GOLD)
    c.blob(512, 640, 158, 216, GOLD_L, seed=105, wobble=0.1)
    # Cream chest ruff, zigzag feathering
    ruff = [(512, 470)]
    for i in range(7):
        yy = 520 + i * 46
        ruff.append((512 - 104 + (i % 2) * 26, yy))
        ruff.append((512 - 44, yy + 24))
    ruff.append((512, 838))
    for i in range(6, -1, -1):
        yy = 520 + i * 46
        ruff.append((512 + 44, yy + 24))
        ruff.append((512 + 104 - (i % 2) * 26, yy))
    c.poly(ruff, CREAM_FUR)
    c.blob(512, 560, 84, 110, hx("fff3d4"), seed=106, wobble=0.14)
    # Red collar with a gold tag: a respectable citizen, clearly
    c.arc(512, 452, 118, 62, 18, 162, 26, RED)
    c.arc(512, 446, 118, 62, 18, 162, 10, hx("e86a5e"))
    c.circle(512, 528, 27, hx("c98d2e"))
    c.circle(512, 524, 23, hx("e9b44c"))
    c.circle(512, 524, 7, hx("fff3d4"))

    # Left front leg planted straight and formal
    c.line([(420, 640), (414, 806)], 46, GOLD_D)
    c.line([(420, 634), (414, 800)], 38, GOLD)
    c.ellipse(414, 838, 58, 34, GOLD_D)
    c.ellipse(414, 830, 58, 34, GOLD_L)
    for dx in (-30, 0, 30):
        c.capsule(414 + dx, 812, 414 + dx, 842, 5, GOLD_D)

    # Right front leg raised high in solemn oath, clear of the ear
    c.line([(612, 600), (738, 526), (812, 408)], 48, GOLD_D)
    c.line([(612, 592), (738, 518), (812, 402)], 40, GOLD)
    c.blob(736, 512, 46, 74, GOLD_L, seed=107, wobble=0.18, rot=38)
    # The oath paw, pads to the viewer
    c.ellipse(822, 356, 60, 72, GOLD_D, rot=8)
    c.ellipse(822, 348, 60, 72, GOLD_L, rot=8)
    c.ellipse(822, 372, 31, 35, hx("d98c8c"), rot=8)
    for dx, dy in ((-40, 310), (-14, 296), (14, 296), (40, 310)):
        c.ellipse(822 + dx, dy, 15, 19, hx("e8a0a0"), rot=dx * 0.4)
    for dx in (-40, -14, 14, 40):
        c.capsule(822 + dx, 322, 822 + dx, 336, 4, GOLD_D)

    # ---- Head held high, chin up, conscience spotless ----
    # Long floppy ears framing the face
    c.blob(356, 356, 72, 148, EAR, seed=111, wobble=0.14, rot=12)
    c.blob(668, 356, 72, 148, EAR, seed=112, wobble=0.14, rot=-12)
    c.blob(348, 340, 50, 118, GOLD_D, seed=113, wobble=0.16, rot=12)
    c.blob(676, 340, 50, 118, GOLD_D, seed=114, wobble=0.16, rot=-12)
    for ex, sgn in ((348, 1), (676, -1)):
        for i in range(4):
            c.arc(ex + sgn * 6, 280 + i * 52, 30, 44, 100, 260, 5,
                  mix(EAR, GOLD_L, 0.35), rot=sgn * 10)
    # Skull
    c.ellipse(512, 330, 172, 158, GOLD_D)
    c.ellipse(512, 318, 172, 158, GOLD)
    c.blob(512, 212, 128, 62, GOLD_L, seed=115, wobble=0.18)
    # Forehead tuft, one rebellious cowlick
    c.poly([(470, 196), (512, 128), (536, 188), (576, 140), (578, 206),
            (512, 176)], GOLD_L)
    c.poly([(496, 188), (524, 142), (540, 190)], hx("fff3d4"))
    # Cheek fluff
    c.blob(382, 420, 66, 58, GOLD_L, seed=116, wobble=0.2, rot=18)
    c.blob(642, 420, 66, 58, GOLD_L, seed=117, wobble=0.2, rot=-18)
    c.ellipse(398, 404, 34, 20, CHEEK, rot=-12)
    c.ellipse(626, 404, 34, 20, CHEEK, rot=12)

    # Muzzle: broad, cream, nose in the air
    c.ellipse(512, 428, 112, 82, GOLD_D)
    c.ellipse(512, 418, 112, 82, CREAM_FUR)
    c.blob(512, 392, 76, 48, hx("fff3d4"), seed=118, wobble=0.12)
    # Nose
    c.ellipse(512, 382, 46, 34, NOSE)
    c.ellipse(496, 370, 18, 11, hx("6b5a52"), rot=-18)
    c.circle(490, 366, 6, hx("ffffff"))
    for dx in (-20, 20):
        c.ellipse(512 + dx, 392, 10, 7, hx("000000"), rot=dx * 0.6)
    # THE fluff on the nose: exhibit A, worn with pride
    fluff_puff(c, 562, 370, 22, 121)
    fluff_puff(c, 458, 366, 14, 122)
    # Mouth: a flat, innocent line curling into a smirk on one side
    c.capsule(512, 412, 512, 436, 6, INK)
    c.arc(478, 428, 36, 22, 8, 96, 7, INK)
    c.arc(548, 424, 40, 26, 84, 196, 8, INK)
    c.circle(586, 442, 7, INK)  # smirk dimple
    # One tiny tooth of defiance
    c.poly([(528, 448), (546, 448), (537, 470)], hx("ffffff"))
    # Whisker dots
    for dx, dy in ((-64, 420), (-48, 438), (64, 420), (48, 438)):
        c.circle(512 + dx, dy, 4, GOLD_D)

    # Eyes: half-lidded, glancing sideways away from the wreck.
    # The wreck is everywhere, so the glance goes up and to the left.
    for ex in (436, 588):
        c.ellipse(ex, 312, 40, 44, hx("ffffff"))
        c.ellipse(ex, 312, 40, 44, hx("ffffff"))
        c.circle(ex - 16, 300, 21, hx("5a3a1a"))   # iris, averted
        c.circle(ex - 16, 300, 12, NOSE)
        c.circle(ex - 22, 292, 6, hx("ffffff"))
        # Heavy smug eyelid lowered across the top third
        c.ellipse(ex, 292, 44, 34, GOLD, a0=180, a1=360)
        c.arc(ex, 314, 42, 38, 198, 342, 8, INK)
        c.arc(ex, 352, 34, 18, 25, 155, 5, GOLD_D)
    # Raised innocent brows, arched high
    c.arc(436, 248, 48, 24, 195, 345, 11, EAR)
    c.arc(588, 248, 48, 24, 195, 345, 11, EAR)
    # Halo of pure innocence, tilted, slightly too small
    c.arc(512, 138, 92, 26, 0, 360, 13, hx("e9b44c"), rot=-6)
    c.arc(512, 134, 92, 26, 0, 360, 6, hx("ffd75e"), rot=-6)

    # ---- The evidence: fluff absolutely everywhere ----
    # Big drifts banked around the dog's seat and spilling to the floor
    drifts = [(196, 800, 92), (330, 862, 104), (512, 896, 118),
              (700, 862, 104), (842, 800, 92), (120, 712, 62),
              (908, 706, 64), (252, 724, 70), (776, 728, 72),
              (420, 796, 66), (612, 796, 66)]
    for i, (dx, dy, r) in enumerate(drifts):
        fluff_puff(c, dx, dy, r, 200 + i)
    # A second, brighter layer so the pile reads deep
    for i, (dx, dy, r) in enumerate(((268, 828, 62), (452, 866, 70),
                                     (640, 850, 64), (800, 820, 58),
                                     (512, 826, 60))):
        fluff_puff(c, dx, dy, r, 240 + i)
    # Fluff stuck in the dog's own fur, unnoticed by the defendant
    for i, (dx, dy, r) in enumerate(((398, 560, 30), (640, 640, 34),
                                     (356, 690, 28), (668, 452, 26),
                                     (512, 740, 30))):
        fluff_puff(c, dx, dy, r, 260 + i)
    # Airborne puffs still settling from the explosion
    airborne = [(150, 300, 40), (210, 470, 34), (128, 560, 30),
                (886, 300, 42), (824, 470, 32), (910, 580, 30),
                (300, 190, 32), (716, 196, 28), (180, 150, 26),
                (860, 140, 26), (262, 330, 26), (768, 330, 24)]
    for i, (dx, dy, r) in enumerate(airborne):
        fluff_puff(c, dx, dy, r, 300 + i)
    # Loose fibres and tiny bits across the whole frame
    for _ in range(150):
        x = rng.uniform(30, 994); y = rng.uniform(40, 990)
        if 360 < x < 664 and 150 < y < 520:
            continue  # keep the face clear
        r = rng.uniform(3, 9)
        c.circle(x, y, r, FLUFF if rng.random() < 0.7 else FLUFF_SH)
    for _ in range(46):
        x = rng.uniform(50, 974); y = rng.uniform(80, 950)
        if 360 < x < 664 and 150 < y < 520:
            continue
        a = rng.uniform(0, 6.28); ln = rng.uniform(14, 30)
        c.capsule(x, y, x + ln * math.cos(a), y + ln * math.sin(a), 3,
                  FLUFF_SH)
    # A few heroic feathers of stuffing near the raised paw
    for i, (dx, dy) in enumerate(((664, 300), (892, 252), (796, 452))):
        fluff_puff(c, dx, dy, 24, 340 + i)
    # Second spring escaping on the left, beside the haunch
    pts = []
    for i in range(25):
        t = i / 24
        pts.append((262 + 24 * math.sin(t * 18.8), 700 - 84 * t))
    c.line(pts, 6, hx("8d99a6"))
    c.line(pts, 3, hx("c7d2dc"))
    # Planted front paw resting formally on top of the fluff pile
    c.ellipse(414, 806, 62, 36, GOLD_D)
    c.ellipse(414, 798, 62, 36, GOLD_L)
    for dx in (-32, 0, 32):
        c.capsule(414 + dx, 778, 414 + dx, 806, 5, GOLD_D)
        c.ellipse(414 + dx, 784, 13, 10, hx("e8a0a0"))

    # ---- Speech bubble: the official statement ----
    bx, by = 252, 118
    c.poly([(bx + 96, by + 52), (bx + 196, by + 118), (bx + 150, by + 40)],
           INK)
    c.poly([(bx + 96, by + 48), (bx + 188, by + 112), (bx + 148, by + 38)],
           hx("ffffff"))
    c.ellipse(bx, by + 6, 196, 86, INK)
    c.ellipse(bx, by, 196, 86, hx("ffffff"))
    # "I SAW" / "NOTHING!" centred in the bubble
    c.text(bx - 88, by - 52, "I SAW", 7, INK, bold=2)
    c.text(bx - 144, by + 4, "NOTHING!", 7, INK, bold=2)
    return c


def main():
    png = draw().downscale_png()
    out = "/output/entry.png"
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(png)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "entry.png")
        with open(out, "wb") as fh:
            fh.write(png)
    print(out, len(png))


if __name__ == "__main__":
    main()
