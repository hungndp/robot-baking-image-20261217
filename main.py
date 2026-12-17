#!/usr/bin/env python3
"""A tiny flour-dusted kitchen robot proudly holds a lopsided sourdough loaf.

Pure-stdlib procedural renderer: every shape below is drawn analytically
(scanline ellipses/polygons/capsules) into an RGB buffer and encoded as a
PNG with zlib/struct. No image assets, no third-party libraries.
Deterministic: the only pseudo-randomness is a fixed-seed LCG used for
flour dust, crust speckles and paper grain, so reruns are byte-identical.
"""
import math
import os
import struct
import zlib

W = H = 1024


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            for i in range(base, base + n * 3, 3):
                self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0), int(y1) + 1):
            self.span(y, x0, x1, color, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        for y in range(int(y0), int(y1) + 1):
            t = (y - y0) / max(1, (y1 - y0))
            self.span(y, x0, x1, lerp(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, cx - dx, cx + dx, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=255):
        self.rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color, alpha)

    def poly(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if y_a == y_b:
                    continue
                if min(y_a, y_b) <= y < max(y_a, y_b):
                    nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], color, alpha)

    def capsule(self, x0, y0, x1, y1, r, color, alpha=255):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(2.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, color, alpha)

    def curve(self, pts, r, color, alpha=255):
        # Catmull-Rom through pts, stamped with discs of radius r.
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            for s in range(25):
                t = s / 25.0
                x = 0.5 * ((2 * p[i + 1][0]) + (-p[i][0] + p[i + 2][0]) * t
                           + (2 * p[i][0] - 5 * p[i + 1][0] + 4 * p[i + 2][0] - p[i + 3][0]) * t * t
                           + (-p[i][0] + 3 * p[i + 1][0] - 3 * p[i + 2][0] + p[i + 3][0]) * t ** 3)
                y = 0.5 * ((2 * p[i + 1][1]) + (-p[i][1] + p[i + 2][1]) * t
                           + (2 * p[i][1] - 5 * p[i + 1][1] + 4 * p[i + 2][1] - p[i + 3][1]) * t * t
                           + (-p[i][1] + 3 * p[i + 1][1] - 3 * p[i + 2][1] + p[i + 3][1]) * t ** 3)
                self.circle(x, y, r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(2.0, r * 0.5)))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + rx * math.cos(a), cy + ry * math.sin(a), r, color, alpha)

    def blob(self, cx, cy, rx, ry, wobble, phase, color, alpha=255):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            k = 1.0 + sum(w * math.sin(n * a + phase + j) for j, (n, w) in enumerate(wobble))
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        self.poly(pts, color, alpha)
        return pts


class Rng:
    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def next(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def between(self, lo, hi):
        return lo + (hi - lo) * self.next()


# palette -----------------------------------------------------------------
INK = (58, 38, 34)
CREAM = (252, 240, 214)
WALL_T, WALL_B = (250, 226, 178), (244, 190, 138)
TEAL, TEAL_D, TEAL_L = (64, 168, 164), (38, 116, 118), (140, 216, 205)
CORAL, CORAL_D = (240, 110, 88), (196, 72, 62)
CRUST, CRUST_D, CRUST_L = (198, 124, 58), (150, 84, 36), (232, 170, 96)
CRUMB = (250, 226, 176)
WOOD, WOOD_D = (168, 106, 66), (128, 76, 44)
WHITE = (255, 252, 244)


def draw(c):
    rng = Rng(20261217)
    # --- kitchen backdrop -------------------------------------------------
    c.vgrad(0, 0, W - 1, 760, WALL_T, WALL_B)
    # sun glow, upper left
    for r, a in ((330, 26), (250, 34), (175, 44)):
        c.circle(150, 150, r, (255, 244, 196), a)
    # window with morning sky, left
    c.rrect(56, 84, 300, 392, 26, WOOD_D)
    c.rrect(74, 102, 282, 374, 18, (168, 216, 228))
    c.circle(140, 168, 44, (255, 220, 120))
    c.ellipse(216, 150, 48, 22, WHITE, 220)
    c.ellipse(138, 292, 52, 24, WHITE, 200)
    c.ellipse(232, 318, 40, 18, WHITE, 190)
    c.rect(172, 102, 184, 374, WOOD_D)
    c.rect(74, 228, 282, 240, WOOD_D)
    # gingham curtain valance
    for i in range(7):
        c.ellipse(86 + i * 34, 96, 20, 30, CORAL if i % 2 else (250, 170, 150))
    c.rect(56, 70, 300, 92, CORAL_D)
    # shelf with jars, right
    c.rect(716, 238, 972, 258, WOOD)
    c.rect(716, 258, 972, 268, WOOD_D)
    for jx, jh, jc in ((748, 92, (214, 90, 70)), (812, 118, (240, 190, 90)),
                       (884, 84, (120, 180, 120)), (938, 106, (240, 240, 230))):
        c.rrect(jx - 24, 238 - jh, jx + 24, 238, 12, jc)
        c.rrect(jx - 27, 238 - jh - 16, jx + 27, 238 - jh + 2, 7, WOOD_D)
        c.ellipse(jx - 9, 238 - jh + 34, 7, 22, WHITE, 110)
    # hanging utensils under the shelf
    for ux, kind in ((756, "spoon"), (820, "whisk"), (892, "ladle")):
        c.capsule(ux, 268, ux, 330, 5, (120, 124, 130))
        if kind == "whisk":
            for k in (-16, -8, 0, 8, 16):
                c.curve([(ux, 330), (ux + k, 372), (ux + k * 0.4, 404)], 4, (150, 154, 160))
        else:
            c.ellipse(ux, 362, 20, 30, (176, 180, 186))
            c.ellipse(ux, 362, 12, 21, (140, 146, 152))
    # wall clock, far right top
    c.circle(920, 112, 54, WOOD_D); c.circle(920, 112, 46, CREAM)
    c.capsule(920, 112, 920, 82, 5, INK); c.capsule(920, 112, 944, 124, 5, INK)
    c.circle(920, 112, 7, CORAL_D)
    # bunting across the top
    c.curve([(330, 40), (512, 92), (700, 36)], 4, WOOD_D)
    for i, bx in enumerate((392, 462, 532, 602)):
        by = 66 - abs(i - 1.5) * 9
        c.poly([(bx - 24, by), (bx + 24, by - 4), (bx + 2, by + 46)],
               (CORAL, TEAL, (244, 196, 92), (150, 196, 130))[i])

    # soften the backdrop so the robot + loaf own the silhouette
    c.rect(0, 0, W - 1, 742, (250, 232, 196), 96)
    # --- counter + floor --------------------------------------------------
    c.vgrad(0, 742, W - 1, 806, (206, 150, 100), (178, 120, 74))
    c.rect(0, 742, W - 1, 752, (226, 176, 122))
    for gx in range(40, W, 128):  # counter wood grain
        c.curve([(gx, 762), (gx + 60, 774), (gx + 116, 764)], 3, WOOD_D, 90)
    c.vgrad(0, 806, W - 1, H - 1, (196, 132, 92), (160, 100, 66))
    for i in range(9):  # floor boards converging
        c.capsule(512 + (i - 4) * 90, 806, 512 + (i - 4) * 190, 1024, 4, WOOD_D, 110)
    c.rect(0, 880, W - 1, 886, WOOD_D, 70)
    c.rect(0, 956, W - 1, 962, WOOD_D, 70)

    # oven, right background, glowing
    c.rrect(768, 470, 986, 742, 18, (96, 100, 112))
    c.rrect(768, 470, 986, 522, 18, (70, 74, 86))
    for kx in (806, 856, 906, 952):
        c.circle(kx, 496, 13, (190, 194, 200)); c.circle(kx, 496, 5, INK)
    c.rrect(796, 548, 958, 700, 14, (44, 34, 40))
    c.rrect(808, 560, 946, 688, 12, (246, 140, 60))
    c.ellipse(877, 664, 62, 26, (255, 196, 92))
    c.ellipse(850, 640, 34, 16, (255, 224, 150))
    for fx in range(824, 940, 18):  # rack lines
        c.rect(fx, 560, fx + 5, 688, (120, 60, 40), 120)
    c.capsule(790, 534, 964, 534, 7, (190, 194, 200))
    # striped oven mitt hanging on the oven handle
    c.rrect(918, 540, 968, 626, 20, CORAL)
    for my in (566, 590, 614):
        c.rect(918, my, 968, my + 9, CREAM)

    # mixing bowl + flour sack, left on the counter
    c.ellipse(176, 756, 118, 20, INK, 60)
    c.poly([(72, 668), (280, 668), (244, 752), (108, 752)], CORAL)
    c.ellipse(176, 668, 104, 26, CORAL_D)
    c.ellipse(176, 664, 92, 20, (250, 238, 214))
    c.blob(176, 656, 62, 22, [(2, 0.10), (3, 0.07)], 1.2, (252, 246, 228))
    c.capsule(232, 600, 196, 668, 9, WOOD)          # wooden spoon
    c.ellipse(240, 590, 17, 24, WOOD)
    c.ellipse(240, 590, 10, 16, WOOD_D)
    for sx in (96, 150, 210):                        # bowl stripes
        c.curve([(sx, 690), (sx + 6, 720), (sx + 2, 746)], 6, CREAM, 200)
    c.blob(330, 706, 52, 48, [(2, 0.08), (5, 0.05)], 0.4, (238, 224, 196))  # flour sack
    c.rrect(306, 646, 354, 676, 10, (222, 204, 168))
    c.ellipse(330, 714, 26, 20, CORAL)
    c.ellipse(330, 714, 17, 12, CREAM)
    # scattered flour + wheat stalks on the counter
    for _ in range(90):
        fx, fy = rng.between(40, 700), rng.between(716, 796)
        c.circle(fx, fy, rng.between(2, 6), WHITE, 150)
    # rolling pin resting on the counter
    c.capsule(648, 780, 756, 766, 17, (222, 182, 130))
    c.capsule(648, 780, 622, 786, 9, WOOD_D)
    c.capsule(756, 766, 782, 760, 9, WOOD_D)
    c.capsule(664, 772, 742, 760, 5, (240, 208, 160))

    # --- the lopsided loaf (held high, huge) ------------------------------
    # soft shadow of loaf+robot on the counter
    c.ellipse(512, 952, 300, 44, INK, 70)
    # loaf body: polar blob, left shoulder towers, right side slumps down
    loaf_pts = []
    for i in range(96):
        a = 2 * math.pi * i / 96
        k = (1.0 + 0.22 * math.sin(a - 0.9)          # lopsided bulge
             + 0.08 * math.sin(2 * a + 1.4)
             + 0.045 * math.sin(3 * a + 0.3)
             - 0.16 * max(0.0, math.cos(a)) ** 3)    # drooping right flank
        loaf_pts.append((500 + 264 * k * math.cos(a),
                         300 + 190 * k * math.sin(a) + 74 * max(0.0, math.cos(a)) ** 2))
    c.poly([(x, y + 14) for x, y in loaf_pts], CRUST_D)          # crust shadow rim
    c.poly(loaf_pts, CRUST)
    # the slump: a heavy lobe sagging off the right underside, plus a torn ear
    c.ellipse(718, 442, 86, 66, CRUST)
    c.ellipse(700, 416, 52, 32, CRUST_L, 140)
    c.curve([(648, 478), (712, 500), (776, 478)], 9, CRUST_D, 160)
    # baked gradient: lighter crown, darker base, via clipped ellipses
    c.ellipse(452, 266, 178, 70, CRUST_L, 110)
    c.ellipse(414, 238, 104, 42, (244, 196, 122), 110)
    c.ellipse(500, 436, 216, 36, CRUST_D, 110)
    c.ellipse(742, 392, 74, 62, CRUST_D, 110)                    # slumped side shade
    # flour dusting patches on the crust
    for fx, fy, fr in ((372, 252, 54), (520, 196, 66), (640, 262, 44), (452, 330, 40)):
        c.blob(fx, fy, fr, fr * 0.55, [(2, 0.16), (3, 0.10)], fx * 0.01, WHITE, 78)
    # sourdough scoring: one proud ear slash + two smaller cuts
    c.curve([(338, 306), (448, 226), (596, 204)], 12, CRUMB)
    c.curve([(338, 306), (448, 226), (596, 204)], 5, (255, 244, 210))
    c.curve([(366, 364), (468, 304), (574, 294)], 9, CRUMB)
    c.curve([(636, 344), (700, 318), (748, 338)], 8, CRUMB)
    # crust crackle + toasted speckles (texture)
    for _ in range(420):
        a, rr = rng.between(0, 6.283), math.sqrt(rng.next())
        sx, sy = 512 + 272 * rr * math.cos(a), 318 + 152 * rr * math.sin(a)
        c.circle(sx, sy, rng.between(1.5, 4.5),
                 CRUST_D if rng.next() < 0.6 else CRUST_L, 150)
    for _ in range(26):  # little cracks
        sx, sy = rng.between(280, 740), rng.between(190, 440)
        c.capsule(sx, sy, sx + rng.between(-26, 26), sy + rng.between(-8, 14),
                  2.5, CRUST_D, 130)
    # two faint heat wisps above the crust
    for sx, ph in ((430, 0.0), (590, 3.1)):
        pts = [(sx + 11 * math.sin(ph + t * 2.6), 168 - t * 46) for t in
               (i / 8 for i in range(9))]
        c.curve(pts, 4, WHITE, 55)

    # --- the tiny robot ----------------------------------------------------
    # legs: one planted, one tiptoe-kicked back in triumph
    c.capsule(468, 856, 452, 922, 21, TEAL_D)
    c.ellipse(446, 934, 40, 17, CORAL_D)                          # shoe
    c.ellipse(446, 928, 40, 13, CORAL)
    c.capsule(556, 856, 612, 896, 21, TEAL_D)
    c.ellipse(634, 884, 38, 16, CORAL_D)
    c.ellipse(634, 878, 38, 12, CORAL)
    # arms raised, straining under the loaf (drawn before body joints)
    c.capsule(414, 742, 318, 540, 24, TEAL_D)
    c.capsule(318, 540, 306, 442, 22, TEAL)
    c.capsule(612, 742, 706, 566, 24, TEAL_D)
    c.capsule(706, 566, 716, 464, 22, TEAL)
    # body: round teal belly with apron
    c.ellipse(512, 782, 128, 118, TEAL_D)
    c.ellipse(512, 772, 128, 118, TEAL)
    c.ellipse(462, 716, 52, 40, TEAL_L, 160)
    c.poly([(438, 706), (586, 706), (606, 884), (418, 884)], CREAM)   # apron
    c.poly([(438, 706), (586, 706), (592, 752), (432, 752)], (244, 226, 192))
    c.capsule(462, 706, 478, 664, 10, CREAM)                      # apron straps
    c.capsule(562, 706, 546, 664, 10, CREAM)
    c.rrect(470, 806, 554, 866, 12, (244, 226, 192))              # apron pocket
    c.rrect(470, 806, 554, 866, 12, CORAL, 0)
    c.curve([(470, 820), (512, 834), (554, 820)], 5, CORAL)
    c.circle(512, 762, 17, CORAL)                                 # heart-ish button
    c.circle(504, 756, 9, CORAL); c.circle(520, 756, 9, CORAL)
    c.poly([(496, 762), (528, 762), (512, 788)], CORAL)
    # neck + head
    c.rect(488, 640, 536, 684, TEAL_D)
    c.ellipse(512, 566, 168, 138, TEAL_D)                         # head shade rim
    c.ellipse(512, 556, 168, 138, TEAL)
    c.ellipse(512, 566, 140, 112, (226, 246, 240))                # face screen
    c.ellipse(452, 492, 58, 30, WHITE, 130)                       # screen gloss
    # ear caps / side dials
    c.circle(342, 566, 34, CORAL_D); c.circle(342, 566, 24, CORAL)
    c.circle(342, 566, 9, CREAM)
    c.circle(682, 566, 34, CORAL_D); c.circle(682, 566, 24, CORAL)
    c.circle(682, 566, 9, CREAM)
    # robot hardware cues: elbow joints, neck rings, body rivets, vent slots
    for jx, jy in ((318, 540), (706, 566)):
        c.circle(jx, jy, 20, TEAL_D); c.circle(jx, jy, 12, (190, 198, 202))
        c.circle(jx, jy, 5, TEAL_D)
    for ry in (648, 662, 676):
        c.rect(486, ry, 538, ry + 6, (150, 160, 166))
    for rx, ry in ((404, 742), (620, 742), (396, 812), (628, 812)):
        c.circle(rx, ry, 8, TEAL_D); c.circle(rx - 2, ry - 2, 3, TEAL_L)
    for vx in range(3):
        c.capsule(356 + vx * 16, 640, 356 + vx * 16, 664, 4, TEAL_D)
    # tilted chef hat, squashed on one side
    c.ellipse(438, 446, 118, 44, (226, 220, 204))
    c.blob(404, 408, 92, 62, [(2, 0.10), (3, 0.08)], 0.7, WHITE)
    c.blob(478, 392, 78, 54, [(2, 0.12), (4, 0.06)], 2.1, WHITE)
    c.blob(448, 356, 62, 44, [(3, 0.10)], 4.0, (255, 255, 250))
    c.ellipse(420, 392, 40, 24, (238, 234, 220), 200)
    c.rrect(356, 428, 532, 474, 18, (244, 240, 228))
    c.rrect(356, 458, 532, 474, 8, (222, 214, 194))
    # cherry pin on the hat band (a baker's badge, not a stray antenna)
    c.circle(392, 450, 15, CORAL_D); c.circle(392, 450, 12, CORAL)
    c.circle(387, 444, 4, WHITE, 220)
    # face: huge earnest eyes looking UP at the loaf, proud open smile
    for ex in (452, 572):
        c.ellipse(ex, 552, 40, 50, WHITE)
        c.ellipse(ex, 538, 26, 34, INK)                           # pupils raised
        c.circle(ex - 9, 522, 10, WHITE)
        c.circle(ex + 10, 548, 5, WHITE, 230)
        c.arc(ex, 540, 42, 52, math.pi * 1.08, math.pi * 1.92, 7, INK)  # upper lash
    c.curve([(404, 486), (444, 468), (484, 482)], 8, INK)         # raised brows
    c.curve([(540, 482), (580, 468), (620, 486)], 8, INK)
    c.ellipse(408, 618, 30, 17, (250, 150, 140), 200)             # blush
    c.ellipse(616, 618, 30, 17, (250, 150, 140), 200)
    # open proud grin
    c.poly([(468, 612), (556, 612), (540, 662), (484, 662)], (122, 52, 48))
    c.ellipse(512, 614, 44, 12, (122, 52, 48))
    c.ellipse(512, 652, 26, 11, (240, 130, 130))                  # tongue
    c.rrect(478, 606, 546, 626, 8, WHITE)                         # top teeth
    c.curve([(468, 612), (512, 626), (556, 612)], 6, INK)
    # flour dust all over the robot: hat, face, apron, arms
    for _ in range(170):
        a, rr = rng.between(0, 6.283), math.sqrt(rng.next())
        fx, fy = 512 + 170 * rr * math.cos(a), 540 + 190 * rr * math.sin(a)
        c.circle(fx, fy, rng.between(1.5, 4.5), WHITE, 130)
    c.blob(430, 500, 44, 20, [(2, 0.2)], 1.0, WHITE, 110)         # flour smudge
    c.blob(596, 640, 38, 18, [(3, 0.2)], 2.6, WHITE, 105)
    c.blob(512, 830, 60, 26, [(2, 0.18)], 0.2, WHITE, 100)
    # hands gripping the loaf underside (over the crust, fingers splayed)
    for hx, hy in ((306, 440), (716, 462)):
        c.circle(hx, hy, 34, TEAL_D); c.circle(hx, hy, 29, TEAL)
        for f in range(4):
            c.capsule(hx + (f - 1.5) * 17, hy - 8,
                      hx + (f - 1.5) * 25, hy - 58 + abs(f - 1.5) * 8, 10, TEAL)
            c.circle(hx + (f - 1.5) * 25, hy - 58 + abs(f - 1.5) * 8, 10, TEAL_L)
    # effort sparkles + a sweat drop flying off
    for sx, sy, sr in ((238, 470, 20), (792, 420, 24), (700, 250, 16), (300, 250, 15)):
        c.poly([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28), (sx + sr, sy),
                (sx + sr * 0.28, sy + sr * 0.28), (sx, sy + sr),
                (sx - sr * 0.28, sy + sr * 0.28), (sx - sr, sy),
                (sx - sr * 0.28, sy - sr * 0.28)], (255, 214, 92))
    c.blob(700, 520, 13, 20, [(2, 0.06)], 0.0, (150, 210, 240))
    c.circle(695, 514, 4, WHITE, 220)
    # vignette corners for warmth
    for vx, vy in ((0, 0), (W, 0), (0, H), (W, H)):
        for r in range(340, 60, -40):
            c.circle(vx, vy, r, (120, 70, 40), 10)
    return c


def grain(c):
    """Deterministic paper grain: keeps flat areas from looking sterile and
    gives the PNG a rich, print-like texture."""
    rng = Rng(777001)
    px = c.px
    for i in range(0, len(px), 3):
        n = int(rng.next() * 7) - 3
        px[i] = min(255, max(0, px[i] + n))
        px[i + 1] = min(255, max(0, px[i + 1] + n))
        px[i + 2] = min(255, max(0, px[i + 2] + n))


def write_png(c, path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    canvas = draw(Canvas())
    grain(canvas)
    size = write_png(canvas, os.path.join(out_dir, "entry.png"))
    print(f"entry.png {W}x{H} {size} bytes -> {out_dir}")


if __name__ == "__main__":
    main()
