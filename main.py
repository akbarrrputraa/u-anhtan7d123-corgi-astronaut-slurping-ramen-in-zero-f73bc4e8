#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure-stdlib procedural illustration: a tiny supersampling rasterizer draws
the whole scene (porthole, Earth, corgi in a bubble helmet, floating ramen)
and writes a deterministic 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024
CW, CH = W * S, H * S
px = bytearray(CW * CH * 3)

INK = (38, 42, 74)         # soft navy outline
CREAM = (255, 248, 235)


def blend(x, y, color, a=1.0):
    if 0 <= x < CW and 0 <= y < CH and a > 0:
        i = (y * CW + x) * 3
        if a >= 1.0:
            px[i], px[i + 1], px[i + 2] = color
        else:
            b = 1.0 - a
            px[i] = int(px[i] * b + color[0] * a)
            px[i + 1] = int(px[i + 1] * b + color[1] * a)
            px[i + 2] = int(px[i + 2] * b + color[2] * a)


def ellipse(cx, cy, rx, ry, color, a=1.0, rot=0.0, clip=None):
    """Filled ellipse via per-row spans (solves the rotated quadratic)."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.hypot(rx, ry) + 2
    # u=(dx*cr+dy*sr)/rx, v=(-dx*sr+dy*cr)/ry, u^2+v^2<=1
    qa = (cr / rx) ** 2 + (sr / ry) ** 2
    for y in range(max(0, int(cy - ext)), min(CH, int(cy + ext) + 1)):
        dy = y - cy
        qb = 2 * dy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
        qc = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1.0
        disc = qb * qb - 4 * qa * qc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        x0 = max(0, int(cx + (-qb - root) / (2 * qa)))
        x1 = min(CW - 1, int(cx + (-qb + root) / (2 * qa)))
        if clip is not None:
            kx, ky, kr = clip[0] * S, clip[1] * S, clip[2] * S
            rem = kr * kr - (y - ky) ** 2
            if rem < 0:
                continue
            half = math.sqrt(rem)
            x0 = max(x0, int(kx - half))
            x1 = min(x1, int(kx + half))
        for x in range(x0, x1 + 1):
            blend(x, y, color, a)


def circle(cx, cy, r, color, a=1.0, clip=None):
    ellipse(cx, cy, r, r, color, a, 0.0, clip)


def poly(points, color, a=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(CH, int(max(ys)) + 1)):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            for x in range(max(0, int(nodes[i])), min(CW, int(nodes[i + 1]) + 1)):
                blend(x, y, color, a)


def seg_dist(px_, py_, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    t = 0.0 if vx == vy == 0 else max(0.0, min(1.0, ((px_ - ax) * vx + (py_ - ay) * vy) / (vx * vx + vy * vy)))
    return math.hypot(px_ - (ax + t * vx), py_ - (ay + t * vy))


def stroke(points, width, color, a=1.0):
    """Thick polyline with round caps/joins."""
    pts = [(x * S, y * S) for x, y in points]
    r = width * S / 2
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        x0, x1 = int(min(ax, bx) - r - 1), int(max(ax, bx) + r + 2)
        y0, y1 = int(min(ay, by) - r - 1), int(max(ay, by) + r + 2)
        for y in range(max(0, y0), min(CH, y1)):
            for x in range(max(0, x0), min(CW, x1)):
                if seg_dist(x, y, ax, ay, bx, by) <= r:
                    blend(x, y, color, a)


def arc(cx, cy, r, width, a0, a1, color, a=1.0):
    pts = []
    steps = max(8, int(abs(a1 - a0) * r / 6))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    stroke(pts, width, color, a)


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def outlined_ellipse(cx, cy, rx, ry, fill, rot=0.0, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK, 1.0, rot)
    ellipse(cx, cy, rx, ry, fill, 1.0, rot)


FONT = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'G': ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    'I': ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    '0': ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    '-': ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    ' ': ["00000"] * 7,
}


def text(cx, cy, s, scale, color):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        glyph = FONT.get(ch, FONT[' '])
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == '1':
                    ellipse(x + col * scale + scale / 2, cy + row * scale,
                            scale * 0.62, scale * 0.62, color)
        x += 6 * scale


def background():
    top, mid, bot = (10, 14, 48), (26, 36, 92), (12, 16, 54)
    for y in range(CH):
        t = y / CH
        c = tuple(int((top[i] if t < 0.55 else mid[i]) * (1 - (t / 0.55 if t < 0.55 else (t - 0.55) / 0.45))
                      + (mid[i] if t < 0.55 else bot[i]) * (t / 0.55 if t < 0.55 else (t - 0.55) / 0.45))
                  for i in range(3))
        row = bytes(c) * CW
        px[y * CW * 3:(y + 1) * CW * 3] = row
    # nebula washes
    ellipse(180, 150, 320, 170, (88, 60, 170), 0.20, -0.4)
    ellipse(900, 860, 360, 200, (30, 110, 170), 0.18, 0.3)
    ellipse(120, 880, 260, 150, (170, 60, 130), 0.12, 0.2)
    # deterministic stars
    seed = 1234567
    for _ in range(340):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % W
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % H
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        r = 1 + (seed % 3)
        circle(x, y, r * 0.9, (255, 255, 240), 0.35 + 0.2 * r)
    for x, y in [(96, 120), (905, 96), (150, 560), (950, 700), (70, 330)]:
        stroke([(x - 13, y), (x + 13, y)], 3, (255, 240, 190), 0.8)
        stroke([(x, y - 13), (x, y + 13)], 3, (255, 240, 190), 0.8)
        circle(x, y, 4, (255, 250, 220))


def porthole():
    cx, cy, r_out, r_in = 735, 320, 305, 262
    # wall panel hints
    stroke([(620, 700), (1010, 700)], 4, (70, 90, 160), 0.35)
    stroke([(640, 740), (1010, 740)], 4, (70, 90, 160), 0.22)
    circle(cx + 10, cy + 16, r_out, (6, 8, 30), 0.45)          # drop shadow
    circle(cx, cy, r_out, (150, 165, 195))                      # rim
    circle(cx, cy, r_out - 16, (105, 120, 155))
    circle(cx, cy, r_in + 8, (70, 82, 118))
    circle(cx, cy, r_in, (8, 12, 44))                           # space inside
    clip = (cx, cy, r_in)
    seed = 987654
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = cx - r_in + seed % (2 * r_in)
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = cy - r_in + seed % (2 * r_in)
        circle(x, y, 1.6, (255, 255, 240), 0.8, clip)
    # Earth, low in the window, horizon curving across it
    ex, ey, er = 815, 640, 345
    circle(ex, ey, er + 10, (110, 200, 255), 0.35, clip)        # atmosphere glow
    circle(ex, ey, er, (30, 96, 196), 1.0, clip)
    circle(ex - 90, ey - 120, er - 60, (58, 140, 228), 0.55, clip)
    # continents: irregular clusters, not single blobs
    land = [(690, 420, 62, 40, -0.5), (745, 455, 48, 34, 0.3), (650, 475, 40, 30, 0.7),
             (880, 385, 55, 36, 0.4), (930, 435, 44, 30, -0.3), (835, 440, 36, 26, 0.9),
             (735, 545, 52, 32, -0.2), (660, 560, 34, 24, 0.5), (945, 530, 48, 30, 0.2),
             (790, 330, 34, 20, 0.2), (590, 500, 30, 22, -0.6)]
    for bx, by, brx, bry, rot in land:
        ellipse(bx, by, brx, bry, (46, 152, 102), 0.95, rot, clip)
        ellipse(bx + brx * 0.7, by + bry * 0.5, brx * 0.42, bry * 0.42,
                (46, 152, 102), 0.9, rot + 0.6, clip)
    for bx, by, brx, bry, rot in land[::2]:
        ellipse(bx - 10, by - 10, brx * 0.5, bry * 0.5, (122, 205, 128), 0.75, rot, clip)
    # soft cloud swirls
    for bx, by, brx, bry, rot in [(680, 365, 85, 17, -0.25), (760, 395, 60, 13, 0.1),
                                  (900, 470, 95, 18, 0.12), (720, 505, 70, 14, -0.08),
                                  (610, 445, 55, 12, 0.3), (860, 320, 65, 14, -0.15),
                                  (800, 575, 90, 16, 0.05)]:
        ellipse(bx, by, brx, bry, (255, 255, 255), 0.55, rot, clip)
    circle(ex + 170, ey + 80, er - 40, (8, 16, 60), 0.32, clip)  # terminator
    arc(ex, ey, er - 3, 7, math.pi * 1.12, math.pi * 1.62, (190, 232, 255), 0.8)
    arc(cx, cy, r_in - 4, 10, math.pi * 0.9, math.pi * 1.55, (170, 220, 255), 0.35)
    # rim rivets + shine
    for i in range(12):
        t = i * math.pi / 6 + 0.26
        x, y = cx + (r_out - 22) * math.cos(t), cy + (r_out - 22) * math.sin(t)
        circle(x, y, 10, (82, 96, 132))
        circle(x - 3, y - 3, 4, (210, 222, 245))
    arc(cx, cy, r_out - 8, 7, math.pi * 1.05, math.pi * 1.5, (235, 242, 255), 0.8)
    # tiny moon
    circle(565, 150, 26, (225, 230, 240), 1.0, clip)
    circle(556, 142, 6, (190, 198, 214), 1.0, clip)
    circle(574, 160, 4, (190, 198, 214), 1.0, clip)


def corgi():
    suit, suit_sh = (246, 248, 252), (198, 208, 228)
    orange, orange_d = (240, 150, 62), (214, 116, 40)
    # backpack + tanks (behind body, left)
    poly([(215, 520), (300, 480), (330, 700), (245, 745)], INK)
    poly([(228, 528), (296, 494), (322, 692), (252, 732)], (168, 182, 208))
    outlined_ellipse(255, 560, 30, 62, (120, 200, 235), 0.25)
    outlined_ellipse(292, 600, 26, 54, (255, 190, 90), 0.25)
    circle(252, 512, 13, (230, 70, 80))
    # kicked-up leg (comedy) + planted leg, short corgi legs in suit
    stroke([(470, 745), (560, 800), (625, 770)], 74, INK)
    stroke([(470, 745), (560, 800), (625, 770)], 60, suit)
    outlined_ellipse(648, 762, 52, 34, (240, 110, 60), -0.5)   # boot
    ellipse(648, 762, 52, 13, (255, 205, 120), 1.0, -0.5)
    stroke([(345, 760), (320, 855), (360, 905)], 74, INK)
    stroke([(345, 760), (320, 855), (360, 905)], 60, suit)
    outlined_ellipse(382, 912, 54, 32, (240, 110, 60), 0.15)   # boot
    ellipse(382, 912, 54, 12, (255, 205, 120), 1.0, 0.15)
    # tail nub poking out of suit
    outlined_ellipse(232, 690, 34, 28, orange, -0.6)
    # body
    outlined_ellipse(405, 640, 185, 152, suit, -0.28)
    ellipse(455, 700, 140, 95, suit_sh, 0.45, -0.28)
    ellipse(400, 655, 118, 100, CREAM, 0.9, -0.28)              # belly
    arc(405, 640, 168, 16, math.pi * 0.15, math.pi * 0.75, (240, 110, 60))  # belt
    stroke([(300, 700), (520, 660)], 5, suit_sh, 0.7)           # suit seam
    # chest control panel
    poly([(330, 560), (445, 535), (460, 625), (345, 652)], INK)
    poly([(340, 568), (438, 546), (450, 616), (352, 640)], (52, 64, 104))
    for i, c in enumerate([(255, 90, 90), (255, 205, 80), (90, 220, 150), (100, 190, 255)]):
        circle(368 + i * 24, 585 - i * 2, 9, c)
    stroke([(362, 616), (438, 600)], 8, (140, 230, 255))
    # mission patch
    circle(505, 575, 34, INK)
    circle(505, 575, 29, (36, 70, 150))
    circle(505, 568, 15, (90, 180, 240))
    ellipse(500, 562, 9, 5, (90, 210, 140), 1.0, -0.4)
    arc(505, 575, 24, 5, -0.4, 2.6, (255, 205, 80))
    # left arm waving / reaching for a floating egg
    stroke([(285, 600), (185, 545), (140, 460)], 66, INK)
    stroke([(285, 600), (185, 545), (140, 460)], 52, suit)
    outlined_ellipse(132, 438, 36, 32, orange, -0.4)            # paw
    for dx, dy in [(-24, -18), (-6, -28), (14, -24)]:
        circle(132 + dx, 438 + dy, 11, orange)
        circle(132 + dx, 438 + dy, 11, INK, 0.0)
    # right arm reaching toward the cup
    stroke([(545, 640), (640, 640), (700, 600)], 66, INK)
    stroke([(545, 640), (640, 640), (700, 600)], 52, suit)
    # ears (behind head)
    for ex, rot, flip in [(330, -0.35, -1), (538, 0.35, 1)]:
        poly([(ex - 50 * flip, 335), (ex + 4 * flip, 195), (ex + 62 * flip, 322)], INK)
        poly([(ex - 40 * flip, 327), (ex + 3 * flip, 215), (ex + 51 * flip, 316)], orange)
        poly([(ex - 18 * flip, 312), (ex + 3 * flip, 245), (ex + 30 * flip, 304)], (255, 170, 175))
    # head
    outlined_ellipse(433, 398, 168, 142, orange, -0.06)
    ellipse(433, 330, 120, 62, (250, 175, 92), 0.8, -0.06)      # forehead light
    ellipse(433, 452, 118, 82, CREAM, 1.0, -0.04)               # muzzle/cheeks
    ellipse(433, 372, 34, 66, CREAM, 0.95)                      # blaze
    ellipse(330, 462, 42, 26, (255, 150, 140), 0.55, -0.3)     # blush
    ellipse(540, 455, 42, 26, (255, 150, 140), 0.55, 0.3)
    # happy raised brows
    arc(368, 352, 34, 9, math.pi * 1.15, math.pi * 1.8, (120, 64, 30))
    arc(500, 345, 34, 9, math.pi * 1.2, math.pi * 1.85, (120, 64, 30))
    # eyes, pupils glancing right at the noodles
    for ex, ey in [(368, 388), (500, 382)]:
        ellipse(ex, ey, 27, 34, (255, 255, 255))
        ellipse(ex + 7, ey + 3, 17, 23, (46, 30, 26))
        circle(ex + 13, ey - 6, 7, (255, 255, 255))
        circle(ex + 2, ey + 12, 3.5, (255, 255, 255), 0.9)
    # nose + open slurping mouth + tongue
    outlined_ellipse(438, 440, 30, 21, (52, 36, 40), 0.0, 4)
    ellipse(428, 433, 10, 6, (255, 255, 255), 0.75, -0.4)
    ellipse(452, 505, 52, 40, (122, 44, 52), 1.0, -0.15)        # mouth
    ellipse(452, 505, 52, 40, INK, 0.0)
    arc(452, 505, 50, 7, math.pi * 0.05, math.pi * 0.95, INK)
    ellipse(462, 528, 30, 18, (255, 130, 150), 1.0, -0.2)       # tongue
    ellipse(462, 522, 16, 7, (255, 175, 190), 1.0, -0.2)
    # little fang
    poly([(418, 478), (434, 478), (426, 498)], (255, 255, 255))


def ramen_and_noodles():
    noodle, noodle_d = (255, 214, 110), (206, 150, 52)
    # noodle strands: cup -> lazy zero-g S-curves -> mouth (452,505).
    # Three wavy strands read as noodles; more reads as a cage.
    strands = [
        bezier((695, 585), (610, 470), (700, 400), (640, 320)) +
        bezier((640, 320), (585, 250), (500, 330), (468, 490))[1:],
        bezier((730, 590), (760, 480), (660, 445), (690, 360)) +
        bezier((690, 360), (715, 285), (545, 345), (484, 496))[1:],
        bezier((672, 592), (585, 530), (600, 455), (500, 502)),
    ]
    for pts in strands:
        stroke(pts, 14, noodle_d)
    for pts in strands:
        stroke(pts, 8.5, noodle)
    # a bundle draped over the chopstick tips, dripping back to the cup
    drape = bezier((745, 592), (830, 560), (845, 500), (858, 462)) + \
        bezier((858, 462), (870, 520), (825, 575), (790, 590))[1:]
    stroke(drape, 13, noodle_d)
    stroke(drape, 8, noodle)
    # one strand escaped toward the helmet rim, narutomaki on the end
    esc = bezier((720, 580), (845, 500), (760, 300), (640, 258))
    stroke(esc, 12, noodle_d)
    stroke(esc, 7.5, noodle)
    # cup (tilted, floating)
    poly([(618, 600), (812, 575), (782, 745), (648, 762)], INK)
    poly([(630, 606), (800, 583), (774, 736), (656, 750)], (238, 74, 66))
    poly([(642, 652), (792, 632), (784, 688), (650, 704)], CREAM)
    poly([(650, 712), (780, 696), (774, 736), (656, 750)], (255, 176, 66))
    text(738, 658, "RAMEN", 3.2, (200, 52, 48))
    # broth + noodle mound
    ellipse(715, 592, 98, 30, INK, 1.0, -0.06)
    ellipse(715, 590, 92, 26, (255, 176, 84), 1.0, -0.06)
    for i in range(5):
        arc(660 + i * 28, 588, 20, 8, math.pi, math.pi * 2, noodle)
    circle(668, 584, 13, (255, 240, 200))                       # egg in cup
    circle(668, 584, 7, (255, 170, 40))
    # chopsticks lifting the draped bundle; paw grips their lower ends
    stroke([(700, 632), (852, 458)], 13, (120, 72, 36))
    stroke([(700, 632), (852, 458)], 8, (196, 132, 70))
    stroke([(716, 648), (878, 492)], 13, (120, 72, 36))
    stroke([(716, 648), (878, 492)], 8, (196, 132, 70))
    outlined_ellipse(698, 640, 30, 27, (240, 150, 62), 0.3)     # gripping paw
    for dx, dy in [(-14, 15), (3, 20), (19, 12)]:
        circle(698 + dx, 640 + dy, 9, (240, 150, 62))
    # steam blobs curling in zero-g
    for pts in [bezier((660, 545), (630, 500), (680, 470), (650, 425)),
                bezier((770, 540), (800, 495), (750, 465), (782, 420))]:
        stroke(pts, 12, (255, 255, 255), 0.35)


def floating_bits():
    # narutomaki at the end of the escaped strand
    circle(632, 254, 29, INK)
    circle(632, 254, 25, (255, 250, 242))
    arc(632, 254, 14, 8, 0.3, 4.6, (255, 120, 160))
    arc(632, 254, 6.5, 6, 2.2, 7.2, (255, 120, 160))
    # halved egg drifting toward the waving paw
    outlined_ellipse(105, 352, 34, 42, (255, 250, 238), 0.5)
    circle(108, 356, 17, (255, 176, 44))
    circle(102, 349, 6, (255, 214, 120))
    # broth droplets + green onion rings escaping
    for x, y, r in [(840, 640, 13), (878, 585, 9), (815, 705, 8), (205, 300, 10),
                    (160, 640, 9), (905, 430, 10), (255, 180, 8)]:
        circle(x, y, r, (255, 176, 84))
        circle(x - r * 0.35, y - r * 0.35, r * 0.35, (255, 230, 180))
    for x, y in [(862, 330), (920, 790)]:
        arc(x, y, 11, 6, 0, math.pi * 2, (90, 205, 110))
        arc(x, y, 4.5, 4, 0, math.pi * 2, (170, 240, 170))
    # motion arcs showing the float
    arc(405, 640, 255, 6, math.pi * 0.75, math.pi * 1.05, (170, 210, 255), 0.5)
    arc(405, 640, 285, 6, math.pi * 1.6, math.pi * 1.85, (170, 210, 255), 0.4)
    arc(715, 670, 150, 6, math.pi * 1.15, math.pi * 1.45, (255, 220, 160), 0.45)


def helmet():
    cx, cy, r = 433, 392, 228
    circle(cx, cy, r, (170, 220, 255), 0.10)                    # glass tint
    arc(cx, cy, r, 13, 0, math.pi * 2, (210, 226, 248), 0.85)   # rim
    arc(cx, cy, r - 10, 5, math.pi * 0.95, math.pi * 1.6, (255, 255, 255), 0.9)
    arc(cx, cy, r - 34, 16, math.pi * 1.08, math.pi * 1.42, (255, 255, 255), 0.35)
    ellipse(300, 235, 58, 20, (255, 255, 255), 0.30, -0.7)      # reflection
    # collar ring: flattened ellipse arc low on the chest, clear of the face
    collar = [(cx + 215 * math.cos(math.pi * (0.30 + 0.40 * i / 24)),
               cy + 78 + 148 * math.sin(math.pi * (0.30 + 0.40 * i / 24)))
              for i in range(25)]
    stroke(collar, 34, INK)
    stroke(collar, 26, (168, 182, 208))
    for i in range(5):
        t = math.pi * (0.36 + i * 0.07)
        circle(cx + 215 * math.cos(t), cy + 78 + 148 * math.sin(t), 8, (240, 110, 60))


def sign():
    # little floating diner sign, top-left
    poly([(44, 66), (356, 46), (364, 128), (52, 148)], INK)
    poly([(52, 72), (349, 54), (356, 121), (59, 139)], (255, 246, 226))
    text(205, 74, "ZERO-G RAMEN", 4.1, (200, 52, 48))
    circle(70, 88, 6, (255, 176, 66))
    circle(340, 74, 6, (255, 176, 66))


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 3
            for c in range(3):
                total = 0
                for dy in range(S):
                    base = ((y * S + dy) * CW + x * S) * 3 + c
                    for dx in range(S):
                        total += px[base + dx * 3]
                out[i + c] = total // (S * S)
    return out


def write_png(path, rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    porthole()
    sign()
    corgi()
    ramen_and_noodles()
    floating_bits()
    helmet()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    size = write_png(out, downsample())
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
