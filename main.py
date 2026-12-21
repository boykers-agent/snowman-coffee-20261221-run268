#!/usr/bin/env python3
"""One image: a snowman waiting in line for hot coffee.

Stdlib-only procedural poster (the kit guarantees python3.13, not PIL).
A big, patient snowman queues behind a bear and a penguin at a cosy
coffee counter, coin ready, sniffing the steam curling from the cup
being handed over -- while quietly melting into a little puddle.
Writes /output/entry.png, 1024x1024.
"""
import math
import os
import random
import struct
import zlib

S = 2                    # supersampling factor
W = H = 1024 * S         # internal canvas
INK = (43, 38, 58)       # outline navy


def C(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            r, g, b = col
            ia = 1.0 - alpha
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * alpha + self.px[i] * ia)
                self.px[i + 1] = int(g * alpha + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * alpha + self.px[i + 2] * ia)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        for y in range(int(y0 * S), int(y1 * S) + 1):
            self.span(y, x0 * S, x1 * S, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, cx - dx, cx + dx, col, alpha)

    def circ(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, r, wdt, col, alpha=1.0):
        # thick circle outline via stamp circles
        steps = max(24, int(r * 2))
        for i in range(steps):
            a = 2 * math.pi * i / steps
            self.circ(cx + r * math.cos(a), cy + r * math.sin(a),
                      wdt / 2, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col, alpha)

    def line(self, x0, y0, x1, y1, wdt, col, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist * 2))
        for i in range(steps + 1):
            t = i / steps
            self.circ(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      wdt / 2, col, alpha)

    def curve(self, pts, wdt, col, alpha=1.0):
        # Catmull-Rom through pts, stamped as thick line segments
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            for j in range(21):
                t = j / 20
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p[i + 1][0]) +
                           (-p[i][0] + p[i + 2][0]) * t +
                           (2 * p[i][0] - 5 * p[i + 1][0] +
                            4 * p[i + 2][0] - p[i + 3][0]) * t2 +
                           (-p[i][0] + 3 * p[i + 1][0] -
                            3 * p[i + 2][0] + p[i + 3][0]) * t3)
                y = 0.5 * ((2 * p[i + 1][1]) +
                           (-p[i][1] + p[i + 2][1]) * t +
                           (2 * p[i][1] - 5 * p[i + 1][1] +
                            4 * p[i + 2][1] - p[i + 3][1]) * t2 +
                           (-p[i][1] + 3 * p[i + 1][1] -
                            3 * p[i + 2][1] + p[i + 3][1]) * t3)
                self.circ(x, y, wdt / 2, col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, col, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circ(cx, cy, r, col, alpha)

    def save(self, path):
        # box-downsample S x S, then encode PNG (stdlib zlib)
        out_w = W // S
        raw = bytearray()
        px = self.px
        for y in range(out_w):
            raw.append(0)
            for x in range(out_w):
                acc = [0, 0, 0]
                for dy in range(S):
                    base = ((y * S + dy) * W + x * S) * 3
                    for dx in range(S):
                        i = base + dx * 3
                        acc[0] += px[i]
                        acc[1] += px[i + 1]
                        acc[2] += px[i + 2]
                n = S * S
                raw += bytes((acc[0] // n, acc[1] // n, acc[2] // n))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

        png = (b"\x89PNG\r\n\x1a\n" +
               chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_w,
                                          8, 2, 0, 0, 0)) +
               chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
               chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)
        return len(png)


# 5x7 bitmap font (only the glyphs the poster needs, plus friends)
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "$": ["..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(c, cx, cy, s, scale, col):
    """Centred bitmap text; scale = pixel block size in poster units."""
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 3.5 * scale
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    c.rect(x + gx * scale, y + gy * scale,
                           x + (gx + 1) * scale - scale * 0.10,
                           y + (gy + 1) * scale - scale * 0.10, col)
        x += 6 * scale


def heart(c, cx, cy, r, col):
    c.circ(cx - r * 0.52, cy - r * 0.28, r * 0.58, col)
    c.circ(cx + r * 0.52, cy - r * 0.28, r * 0.58, col)
    c.poly([(cx - r * 1.02, cy - r * 0.05), (cx + r * 1.02, cy - r * 0.05),
            (cx, cy + r * 1.15)], col)


def cup(c, cx, cy, s, body, sleeve):
    """Takeaway coffee cup centred at (cx, cy), s = half-width."""
    c.poly([(cx - s, cy - s * 1.25), (cx + s, cy - s * 1.25),
            (cx + s * 0.72, cy + s * 1.3), (cx - s * 0.72, cy + s * 1.3)],
           body)
    c.poly([(cx - s * 0.92, cy - s * 0.35), (cx + s * 0.92, cy - s * 0.35),
            (cx + s * 0.82, cy + s * 0.55), (cx - s * 0.82, cy + s * 0.55)],
           sleeve)
    c.rrect(cx - s * 1.08, cy - s * 1.55, cx + s * 1.08, cy - s * 1.18,
            s * 0.16, INK)
    heart(c, cx, cy + s * 0.08, s * 0.34, C("#fff6e8"))


def steam(c, cx, cy, s, col=(255, 255, 255), alpha=0.85):
    for dx, ph in ((-s * 0.55, 0.0), (0.0, 1.4), (s * 0.55, 2.8)):
        pts = []
        for i in range(9):
            t = i / 8
            pts.append((cx + dx + math.sin(ph + t * 5.2) * s * 0.34,
                        cy - t * s * 2.1))
        c.curve(pts, s * 0.30, col, alpha * (1 - 0.35 * abs(dx) / s))


# ---------------------------------------------------------------- scene
def background(c):
    # warm teal wall, banded gradient
    top, bot = C("#1d5f63"), C("#2e8b84")
    for i in range(40):
        t = i / 39
        col = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        c.rect(0, i * 20, 1024, i * 20 + 21, col)
    # subtle wall dots / bunting
    rng = random.Random(7)
    for _ in range(90):
        c.circ(rng.uniform(10, 1014), rng.uniform(10, 760),
               rng.uniform(2, 4.5), (255, 255, 255), 0.10)
    cols = [C("#ffcf5c"), C("#ff7a6b"), C("#fff3d6"), C("#7fd1c0")]
    for i in range(14):
        x = 24 + i * 74
        sag = 26 * math.sin(math.pi * (i + 0.5) / 14)
        c.poly([(x, 6 + sag * 0.4), (x + 52, 6 + sag * 0.4),
                (x + 26, 52 + sag * 0.4)], cols[i % 4])
    c.curve([(0, 4), (256, 34), (512, 40), (768, 34), (1024, 4)],
            4, INK, 0.55)
    # floor: warm planks
    c.rect(0, 796, 1024, 1024, C("#a8663c"))
    for i, y in enumerate(range(796, 1024, 38)):
        c.rect(0, y, 1024, y + 19, C("#b97647") if i % 2 else C("#9d5f36"))
        c.line(0, y, 1024, y, 4, C("#7c4526"))
    for x in range(-200, 1200, 170):
        c.line(x, 796, x - 90, 1024, 4, C("#7c4526"), 0.7)
    c.rect(0, 786, 1024, 800, C("#6e3d20"))
    # queue rug
    c.rrect(56, 884, 838, 972, 34, C("#c94f4f"))
    c.rrect(76, 900, 818, 956, 26, C("#d95f57"))
    for x in range(120, 800, 64):
        c.circ(x, 928, 7, C("#ffd9a0"), 0.8)


def window_and_clock(c):
    # snowy window, top-left: where he came from
    c.rrect(38, 86, 252, 330, 18, C("#5b3a22"))
    c.rrect(54, 102, 236, 314, 12, C("#bfe6f5"))
    c.circ(196, 146, 30, C("#fff3c4"))
    c.poly([(54, 314), (120, 232), (176, 314)], C("#eaf7ff"))
    c.poly([(130, 314), (196, 248), (236, 314)], C("#ffffff"))
    rng = random.Random(11)
    for _ in range(46):
        c.circ(rng.uniform(62, 228), rng.uniform(110, 306),
               rng.uniform(2.5, 5), (255, 255, 255), 0.95)
    c.line(145, 102, 145, 314, 10, C("#5b3a22"))
    c.line(54, 208, 236, 208, 10, C("#5b3a22"))
    c.rrect(30, 326, 260, 348, 8, C("#6e452a"))
    # little "OPEN" sign hanging in the window
    c.line(104, 116, 104, 150, 3, INK)
    c.line(186, 116, 186, 150, 3, INK)
    c.rrect(92, 150, 198, 196, 10, C("#fff6e8"))
    text(c, 145, 174, "OPEN", 5.2, C("#c94f4f"))
    # wall clock: he has been waiting a while
    c.circ(322, 168, 56, INK)
    c.circ(322, 168, 47, C("#fff6e8"))
    for i in range(12):
        a = i * math.pi / 6
        c.circ(322 + 38 * math.sin(a), 168 - 38 * math.cos(a), 3.4, INK)
    c.line(322, 168, 322, 134, 7, INK)
    c.line(322, 168, 348, 182, 7, C("#c94f4f"))
    c.circ(322, 168, 6, INK)


def menu_and_counter(c):
    # chalkboard menu, top-right
    c.rrect(646, 72, 996, 330, 20, C("#5b3a22"))
    c.rrect(664, 90, 978, 312, 14, C("#26343c"))
    text(c, 821, 132, "MENU", 7.5, C("#ffd9a0"))
    text(c, 821, 192, "HOT", 10, (255, 255, 255))
    text(c, 821, 258, "COFFEE", 8.6, C("#ffcf5c"))
    # hanging lamps
    for x in (430, 600):
        c.line(x, 40, x, 108, 5, INK)
        c.ellipse(x, 196, 96, 74, C("#ffe9a8"), 0.20)
        c.poly([(x - 52, 150), (x + 52, 150), (x + 24, 104),
                (x - 24, 104)], C("#ff9e57"))
        c.circ(x, 156, 17, C("#fff3c4"))
    # counter block, right
    c.rect(842, 548, 1024, 902, C("#7c4526"))
    c.rrect(826, 522, 1024, 566, 12, C("#5b3a22"))
    for x in range(866, 1010, 48):
        c.rrect(x, 596, x + 34, 866, 10, C("#8a5130"))
    c.rect(842, 880, 1024, 902, C("#5b3a22"))
    # espresso machine on the counter
    c.rrect(956, 402, 1024, 524, 16, C("#3c4654"))
    c.rrect(956, 402, 1024, 440, 16, C("#55636f"))
    c.circ(976, 420, 8, C("#ffcf5c"))
    c.circ(1002, 420, 8, C("#7fd1c0"))
    c.rrect(972, 452, 1018, 486, 8, INK)
    c.line(995, 486, 995, 506, 9, C("#c9d4dc"))
    cup(c, 995, 522, 14, C("#fff6e8"), C("#2e8b84"))
    steam(c, 995, 494, 9, alpha=0.75)



def barista(c):
    # behind the counter, handing the penguin its cup
    c.ellipse(918, 560, 58, 66, C("#2e8b84"))          # body/apron
    c.rrect(884, 500, 952, 600, 16, C("#fff6e8"))      # apron front
    c.circ(918, 448, 44, C("#f2b183"))                 # head
    c.ellipse(918, 416, 47, 26, C("#4a2f22"))          # hair
    c.rrect(872, 398, 964, 424, 12, C("#c94f4f"))      # cap
    c.rrect(856, 416, 980, 432, 8, C("#a83e3e"))
    c.circ(902, 450, 5.5, INK)
    c.circ(934, 450, 5.5, INK)
    c.curve([(904, 468), (918, 478), (932, 468)], 5, INK)
    c.ellipse(886, 466, 10, 7, C("#ff9e8a"), 0.8)
    c.ellipse(950, 466, 10, 7, C("#ff9e8a"), 0.8)
    # arm reaching left with the steaming cup
    c.line(884, 540, 816, 592, 30, C("#2e8b84"))
    c.circ(812, 594, 16, C("#f2b183"))
    cup(c, 792, 578, 26, C("#fff6e8"), C("#c94f4f"))
    steam(c, 792, 530, 17)
    # speech bubble
    c.rrect(612, 348, 782, 424, 24, (255, 255, 255))
    c.poly([(742, 420), (782, 420), (806, 470)], (255, 255, 255))
    text(c, 697, 388, "NEXT!", 10.5, C("#c94f4f"))


def penguin(c):
    x, gy = 716, 916
    c.ellipse(x, gy + 8, 74, 14, (0, 0, 0), 0.18)
    c.ellipse(x - 34, gy - 6, 30, 12, C("#ff9e3c"))    # feet
    c.ellipse(x + 36, gy - 6, 30, 12, C("#ff9e3c"))
    c.ellipse(x, gy - 118, 72, 118, C("#2c3247"))      # body
    c.ellipse(x + 8, gy - 96, 48, 88, (255, 255, 255))  # belly
    c.circ(x + 6, gy - 228, 52, C("#2c3247"))          # head
    c.ellipse(x + 16, gy - 218, 36, 38, (255, 255, 255))
    c.circ(x + 30, gy - 238, 6.5, INK)                 # eye, on the cup
    c.poly([(x + 44, gy - 224), (x + 82, gy - 212),
            (x + 44, gy - 200)], C("#ff9e3c"))         # beak
    c.ellipse(x + 34, gy - 204, 11, 8, C("#ffb3a0"), 0.9)
    # red bobble hat
    c.ellipse(x + 2, gy - 272, 54, 24, C("#c94f4f"))
    c.circ(x + 2, gy - 298, 15, (255, 255, 255))
    # flipper reaching up for the cup, other waving happily
    c.line(x + 52, gy - 150, x + 82, gy - 262, 26, C("#2c3247"))
    c.line(x - 58, gy - 160, x - 104, gy - 236, 24, C("#2c3247"))


def bear(c):
    x, gy = 566, 922
    c.ellipse(x, gy + 8, 88, 15, (0, 0, 0), 0.18)
    c.ellipse(x - 44, gy - 8, 34, 14, C("#5b3a22"))
    c.ellipse(x + 46, gy - 8, 34, 14, C("#5b3a22"))
    c.ellipse(x, gy - 140, 86, 142, C("#8a5a34"))      # body
    c.ellipse(x + 6, gy - 116, 56, 104, C("#c99a68"))  # belly
    c.circ(x - 52, gy - 330, 27, C("#8a5a34"))         # ears
    c.circ(x + 56, gy - 330, 27, C("#8a5a34"))
    c.circ(x - 52, gy - 330, 14, C("#c99a68"))
    c.circ(x + 56, gy - 330, 14, C("#c99a68"))
    c.circ(x + 4, gy - 292, 68, C("#96653c"))          # head
    c.ellipse(x + 30, gy - 266, 38, 28, C("#e8c491"))  # muzzle
    c.ellipse(x + 56, gy - 282, 13, 10, INK)           # nose
    c.curve([(x + 34, gy - 252), (x + 50, gy - 244),
             (x + 64, gy - 254)], 5, INK)
    c.circ(x + 34, gy - 308, 7, INK)                   # eye on menu
    c.curve([(x + 18, gy - 330), (x + 36, gy - 336),
             (x + 50, gy - 330)], 6, C("#5b3a22"))     # brow
    c.ellipse(x - 34, gy - 272, 13, 9, C("#ffb3a0"), 0.7)
    # teal scarf
    c.rrect(x - 62, gy - 240, x + 70, gy - 204, 18, C("#2e8b84"))
    c.rrect(x - 58, gy - 214, x - 24, gy - 128, 12, C("#257a73"))
    for i in range(4):
        c.line(x - 54 + i * 9, gy - 128, x - 54 + i * 9, gy - 108,
               5, C("#257a73"))
    # arms: one clutching an empty cup, one scratching head (deciding)
    c.line(x + 66, gy - 176, x + 104, gy - 118, 34, C("#8a5a34"))
    cup(c, x + 112, gy - 116, 21, C("#fff6e8"), C("#2e8b84"))
    c.line(x - 68, gy - 190, x - 96, gy - 300, 32, C("#8a5a34"))
    c.circ(x - 92, gy - 308, 19, C("#8a5a34"))


def human(c):
    # bundled-up human behind the snowman, tapping a foot
    x, gy = 138, 918
    c.ellipse(x, gy + 8, 62, 13, (0, 0, 0), 0.18)
    c.rrect(x - 40, gy - 96, x - 8, gy - 8, 10, C("#3c4654"))   # legs
    c.rrect(x + 10, gy - 96, x + 42, gy - 22, 10, C("#3c4654"))
    c.ellipse(x - 22, gy - 6, 26, 11, INK)                      # boots
    c.ellipse(x + 44, gy - 20, 26, 11, INK)                     # tapping
    for i in range(3):                                          # tap marks
        c.line(x + 78, gy - 34 + i * 14, x + 98, gy - 40 + i * 14,
               5, C("#ffd9a0"))
    c.rrect(x - 56, gy - 268, x + 56, gy - 84, 30, C("#7a4fa3"))  # coat
    c.rect(x - 6, gy - 268, x + 6, gy - 84, C("#65408a"))
    for yy in (gy - 228, gy - 188, gy - 148):
        c.circ(x, yy, 6, C("#ffd9a0"))
    c.line(x - 50, gy - 240, x - 84, gy - 150, 28, C("#7a4fa3"))  # arms
    c.line(x + 50, gy - 240, x + 82, gy - 168, 28, C("#7a4fa3"))
    c.circ(x - 86, gy - 144, 15, C("#ffcf5c"))                   # mittens
    c.circ(x + 84, gy - 162, 15, C("#ffcf5c"))
    # phone in raised mitten, checking the time
    c.rrect(x + 70, gy - 216, x + 100, gy - 164, 7, INK)
    c.rrect(x + 75, gy - 210, x + 95, gy - 176, 4, C("#bfe6f5"))
    c.circ(x, gy - 316, 46, C("#f2b183"))                       # head
    c.ellipse(x, gy - 348, 50, 26, C("#ffcf5c"))                # bobble hat
    c.rrect(x - 52, gy - 344, x + 52, gy - 322, 10, C("#e8ae2e"))
    c.circ(x, gy - 378, 14, (255, 255, 255))
    c.circ(x + 20, gy - 314, 5.5, INK)                          # side-eye
    c.line(x + 6, gy - 332, x + 30, gy - 328, 6, C("#4a2f22"))   # brow
    c.line(x + 14, gy - 288, x + 34, gy - 290, 5, INK)          # flat mouth
    c.ellipse(x + 36, gy - 296, 10, 7, C("#ff9e8a"), 0.8)
    c.rrect(x - 44, gy - 282, x + 44, gy - 254, 13, C("#ff7a6b"))  # scarf


def snowman(c):
    x, gy = 372, 924
    # melt puddle + snowy footprints behind him
    c.ellipse(x + 6, gy + 14, 168, 26, C("#8fd0ee"))
    c.ellipse(x - 30, gy + 10, 110, 18, C("#b7e2f7"))
    for i, (fx, fy) in enumerate(((196, 952), (238, 930), (196, 906))):
        c.ellipse(fx, fy, 26, 10, (255, 255, 255), 0.85)
    c.ellipse(x, gy + 6, 150, 20, (0, 0, 0), 0.14)
    # twig arm behind body, waving at the human ("nearly there!")
    c.line(x - 96, gy - 318, x - 176, gy - 412, 13, C("#6e452a"))
    c.line(x - 176, gy - 412, x - 204, gy - 452, 9, C("#6e452a"))
    c.line(x - 176, gy - 412, x - 150, gy - 458, 9, C("#6e452a"))
    c.line(x - 176, gy - 412, x - 212, gy - 402, 9, C("#6e452a"))
    # three snowballs, soft blue shading
    c.ellipse(x, gy - 104, 148, 112, C("#e8f4fc"))
    c.ellipse(x - 34, gy - 140, 104, 76, (255, 255, 255))
    c.ellipse(x, gy - 272, 112, 98, C("#e8f4fc"))
    c.ellipse(x - 28, gy - 302, 78, 68, (255, 255, 255))
    c.circ(x + 6, gy - 442, 86, C("#eef7fd"))
    c.circ(x - 20, gy - 468, 62, (255, 255, 255))
    # coal buttons
    for yy in (gy - 300, gy - 252, gy - 204):
        c.circ(x + 34, yy, 10, INK)
        c.circ(x + 30, yy - 4, 3.4, (255, 255, 255))
    # front twig arm holding his coin up, ready to pay
    c.line(x + 92, gy - 300, x + 168, gy - 372, 13, C("#6e452a"))
    c.line(x + 168, gy - 372, x + 196, gy - 404, 9, C("#6e452a"))
    c.line(x + 168, gy - 372, x + 150, gy - 412, 9, C("#6e452a"))
    c.circ(x + 182, gy - 418, 27, C("#ffcf5c"))
    c.ring(x + 182, gy - 418, 21, 5, C("#d99a1f"))
    text(c, x + 182, gy - 417, "$", 6.4, C("#a8740f"))
    for sx, sy in ((x + 146, gy - 452), (x + 220, gy - 448),
                   (x + 214, gy - 384)):
        c.line(sx - 11, sy, sx + 11, sy, 5, C("#ffe9a8"))
        c.line(sx, sy - 11, sx, sy + 11, 5, C("#ffe9a8"))
    # red scarf, tail fluttering toward the counter
    c.rrect(x - 74, gy - 386, x + 86, gy - 340, 22, C("#d94f4f"))
    c.rrect(x - 74, gy - 386, x + 86, gy - 366, 18, C("#e8635c"))
    c.poly([(x - 66, gy - 352), (x - 118, gy - 300),
            (x - 88, gy - 216), (x - 40, gy - 250),
            (x - 34, gy - 348)], C("#c94f4f"))
    for i in range(4):
        c.line(x - 92 + i * 13, gy - 228 + i * 4, x - 96 + i * 13,
               gy - 202 + i * 4, 6, C("#c94f4f"))
    # face: blissful, sniffing the steam, eyes on the cup
    hx, hy = x + 6, gy - 442
    c.curve([(hx - 52, hy - 26), (hx - 34, hy - 38),
             (hx - 16, hy - 26)], 8, INK)                 # closed happy eye
    c.circ(hx + 38, hy - 30, 9, INK)                      # open eye, on cup
    c.circ(hx + 41, hy - 34, 3.2, (255, 255, 255))
    c.curve([(hx + 22, hy - 56), (hx + 40, hy - 62),
             (hx + 56, hy - 54)], 7, C("#8fb8d4"))        # raised brow
    # carrot nose pointing at the coffee
    c.poly([(hx + 34, hy - 16), (hx + 138, hy + 6),
            (hx + 36, hy + 18)], C("#ff8a3c"))
    c.line(hx + 66, hy - 8, hx + 70, hy + 10, 5, C("#d96c22"))
    c.line(hx + 94, hy - 2, hx + 97, hy + 9, 5, C("#d96c22"))
    # open, hopeful smile + tongue of anticipation
    c.ellipse(hx + 26, hy + 44, 26, 19, C("#7a2e35"))
    c.ellipse(hx + 26, hy + 54, 17, 10, C("#ff8fa3"))
    c.curve([(hx - 2, hy + 30), (hx + 26, hy + 24),
             (hx + 52, hy + 32)], 7, INK)
    c.ellipse(hx - 56, hy + 22, 17, 12, C("#ffb3a0"), 0.95)  # cheeks
    c.ellipse(hx + 62, hy + 30, 13, 9, C("#ffb3a0"), 0.8)
    # one melt drip sliding off his chin -- the clock is ticking
    c.poly([(hx + 2, hy + 66), (hx + 20, hy + 66), (hx + 11, hy + 104)],
           C("#8fd0ee"))
    c.circ(hx + 11, hy + 104, 10, C("#8fd0ee"))
    c.circ(hx + 8, hy + 100, 3.4, (255, 255, 255))
    # tilted top hat
    c.ellipse(hx - 14, hy - 82, 74, 17, INK)
    c.poly([(hx - 62, hy - 84), (hx - 52, hy - 168),
            (hx + 26, hy - 176), (hx + 34, hy - 88)], C("#333a4d"))
    c.poly([(hx - 58, hy - 108), (hx + 32, hy - 114),
            (hx + 34, hy - 88), (hx - 62, hy - 84)], C("#d94f4f"))
    # thought bubble: the coffee of his dreams
    for bx, by, br in ((hx - 112, hy - 96, 12), (hx - 146, hy - 84, 17)):
        c.circ(bx, by, br, (255, 255, 255))
    c.ellipse(hx - 216, hy - 78, 72, 58, (255, 255, 255))
    c.circ(hx - 266, hy - 96, 32, (255, 255, 255))
    c.circ(hx - 162, hy - 104, 36, (255, 255, 255))
    cup(c, hx - 216, hy - 68, 32, C("#fff6e8"), C("#c94f4f"))
    steam(c, hx - 216, hy - 122, 17, col=C("#9fc6d8"), alpha=0.95)
    heart(c, hx - 158, hy - 112, 14, C("#ff7a6b"))


def scent_trail(c):
    # steam-scent curling from the real cup to the snowman's nose
    pts = [(792, 540), (716, 500), (648, 528), (584, 486),
           (528, 512), (512, 492)]
    for i in range(len(pts) - 1):
        seg = [pts[i], ((pts[i][0] + pts[i + 1][0]) / 2,
                        (pts[i][1] + pts[i + 1][1]) / 2 - 16), pts[i + 1]]
        c.curve(seg, 6, (255, 255, 255), 0.42)
    heart(c, 648, 492, 13, C("#ff9e8a"))
    heart(c, 560, 462, 10, C("#ffb3a0"))


def queue_rope(c):
    posts = [64, 300, 560, 806]
    for x in posts:
        c.ellipse(x, 986, 30, 9, (0, 0, 0), 0.20)
        c.rrect(x - 7, 892, x + 7, 986, 6, C("#8a6a2f"))
        c.circ(x, 888, 15, C("#ffcf5c"))
        c.circ(x - 5, 882, 4.5, (255, 255, 255))
    for a, b in zip(posts, posts[1:]):
        c.curve([(a, 896), ((a + b) / 2, 946), (b, 896)], 11, C("#a83e3e"))
        c.curve([(a, 892), ((a + b) / 2, 940), (b, 892)], 4, C("#d95f57"))


def main():
    c = Canvas()
    background(c)
    window_and_clock(c)
    menu_and_counter(c)
    barista(c)
    human(c)
    snowman(c)
    bear(c)
    penguin(c)
    scent_trail(c)
    queue_rope(c)
    # soft vignette corners
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        c.ellipse(cx, cy, 300, 300, (20, 30, 40), 0.10)
    try:
        os.makedirs("/output", exist_ok=True)
        c.save("/output/entry.png")
    except OSError:
        c.save(os.path.join(os.getcwd(), "entry.png"))


if __name__ == "__main__":
    main()
