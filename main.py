#!/usr/bin/env python3
"""THE WORLD IN ONE DAY — mid-day edition, Friday 4 December 2026.

Renders a one-page 1024x1024 news poster to MAKEFUN_OUTPUT_DIR/entry.png.
Python standard library only. Glyph atlases (PNG) and metrics (JSON) ship
in ./assets and are decoded here with zlib/struct/json.
"""
import binascii
import json
import math
import os
import struct
import zlib

W = 1024
H = 1024
BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets")

PAPER = (247, 242, 231)
INK = (26, 23, 18)
RED = (179, 35, 27)
DARKRED = (142, 27, 20)
NAVY = (20, 38, 74)
GOLD = (242, 193, 78)
GRAY = (107, 100, 89)
RULE = (120, 110, 92)
PANEL = (239, 231, 214)
PANEL_LINE = (201, 188, 158)
BLUE = (46, 109, 164)
TEAL = (31, 122, 109)
GREEN = (46, 125, 50)
ORANGE = (224, 123, 36)
SKY = (220, 232, 242)
MINT = (221, 235, 211)
SAND = (243, 229, 200)
ROSE = (246, 220, 214)
LILAC = (228, 222, 240)


# ---------------------------------------------------------------- PNG decode
def decode_png_gray(path):
    """Decode an 8-bit grayscale PNG (color type 0) to (w, h, bytes)."""
    with open(path, "rb") as fh:
        data = fh.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad png signature"
    pos = 8
    width = height = None
    idat = bytearray()
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", chunk[:10])
            assert depth == 8 and color == 0, "atlas must be gray8"
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
        pos += 12 + length
    raw = zlib.decompress(bytes(idat))
    stride = width + 1
    out = bytearray(width * height)
    prev = bytearray(width)
    for row in range(height):
        ftype = raw[row * stride]
        line = bytearray(raw[row * stride + 1:(row + 1) * stride])
        if ftype == 1:
            for i in range(1, width):
                line[i] = (line[i] + line[i - 1]) & 0xFF
        elif ftype == 2:
            for i in range(width):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(width):
                left = line[i - 1] if i else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(width):
                a = line[i - 1] if i else 0
                b = prev[i]
                c = prev[i - 1] if i else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        out[row * width:(row + 1) * width] = line
        prev = line
    return width, height, bytes(out)


def encode_png_rgb(buf, width, height):
    """Encode an RGB bytearray as PNG bytes (filter 0, fixed zlib level)."""
    raw = bytearray()
    row_bytes = width * 3
    for r in range(height):
        raw.append(0)
        raw.extend(buf[r * row_bytes:(r + 1) * row_bytes])
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, payload):
        return (struct.pack(">I", len(payload)) + ctype + payload
                + struct.pack(">I", binascii.crc32(ctype + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", comp) + chunk(b"IEND", b"")


# ------------------------------------------------------------------- fonts
class Font:
    def __init__(self, meta):
        self.size = meta["size"]
        self.ascent = meta["ascent"]
        self.descent = meta["descent"]
        aw, ah, pixels = decode_png_gray(os.path.join(ASSETS, meta["file"]))
        self.aw = aw
        self.glyphs = {}
        for code, g in meta["glyphs"].items():
            runs = []
            gw, gh, gx, gy = g["w"], g["h"], g["x"], g["y"]
            for dy in range(gh):
                base = (gy + dy) * aw + gx
                row = pixels[base:base + gw]
                start = None
                for dx in range(gw):
                    if row[dx]:
                        if start is None:
                            start = dx
                    elif start is not None:
                        runs.append((dy, start, row[start:dx]))
                        start = None
                if start is not None:
                    runs.append((dy, start, row[start:gw]))
            self.glyphs[int(code)] = (g["ox"], g["oy"], g["adv"], runs)
        self.space_adv = self.glyphs[32][2]

    def glyph(self, ch):
        return self.glyphs.get(ord(ch)) or self.glyphs[ord("?")]

    def width(self, text):
        return sum(self.glyph(c)[2] for c in text)


def load_fonts():
    with open(os.path.join(ASSETS, "fonts.json"), encoding="utf-8") as fh:
        metrics = json.load(fh)
    return {key: Font(meta) for key, meta in metrics.items()}


# ------------------------------------------------------------------ canvas
class Canvas:
    def __init__(self):
        self.buf = bytearray(bytes(PAPER) * (W * H))

    def _blend(self, x, y, color, alpha):
        if 0 <= x < W and 0 <= y < H and alpha:
            i = (y * W + x) * 3
            if alpha == 255:
                self.buf[i] = color[0]
                self.buf[i + 1] = color[1]
                self.buf[i + 2] = color[2]
            else:
                inv = 255 - alpha
                self.buf[i] = (color[0] * alpha + self.buf[i] * inv) // 255
                self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * inv) // 255
                self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * inv) // 255

    def fill_rect(self, x, y, w, h, color):
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(W, int(x + w)), min(H, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * W + x0) * 3
            self.buf[i:i + len(row)] = row

    def rect_border(self, x, y, w, h, color, t=1):
        self.fill_rect(x, y, w, t, color)
        self.fill_rect(x, y + h - t, w, t, color)
        self.fill_rect(x, y, t, h, color)
        self.fill_rect(x + w - t, y, t, h, color)

    def hline(self, x, y, w, color, t=1):
        self.fill_rect(x, y, w, t, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        half = t // 2
        while True:
            if t == 1:
                self._blend(x0, y0, color, 255)
            else:
                self.fill_rect(x0 - half, y0 - half, t, t, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def polyline(self, pts, color, t=2):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], color, t)

    def circle_fill(self, cx, cy, r, color):
        cx, cy, r = int(round(cx)), int(round(cy)), int(round(r))
        for yy in range(cy - r, cy + r + 1):
            span = int(math.sqrt(max(0, r * r - (yy - cy) ** 2)))
            self.fill_rect(cx - span, yy, 2 * span + 1, 1, color)

    def circle_ring(self, cx, cy, r, color, t=2):
        cx, cy, r = int(round(cx)), int(round(cy)), int(round(r))
        for yy in range(cy - r - t, cy + r + t + 1):
            for xx in range(cx - r - t, cx + r + t + 1):
                d = math.hypot(xx - cx, yy - cy)
                if r - t / 2 <= d <= r + t / 2:
                    self._blend(xx, yy, color, 255)

    def ellipse_fill(self, cx, cy, rx, ry, color):
        cx, cy = int(round(cx)), int(round(cy))
        for yy in range(cy - int(ry), cy + int(ry) + 1):
            frac = 1 - ((yy - cy) / ry) ** 2
            if frac < 0:
                continue
            span = int(rx * math.sqrt(frac))
            self.fill_rect(cx - span, yy, 2 * span + 1, 1, color)

    def polygon_fill(self, pts, color):
        ys = [p[1] for p in pts]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= yy < y_b) or (y_b <= yy < y_a):
                    nodes.append(x_a + (yy - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.fill_rect(int(math.ceil(nodes[i])), yy,
                               int(math.floor(nodes[i + 1])) - int(math.ceil(nodes[i])) + 1, 1, color)

    def triangle(self, p0, p1, p2, color):
        self.polygon_fill([p0, p1, p2], color)

    def arrow(self, x0, y0, x1, y1, color, t=2, head=6):
        self.line(x0, y0, x1, y1, color, t)
        ang = math.atan2(y1 - y0, x1 - x0)
        for s in (2.6, -2.6):
            self.line(x1, y1, x1 + head * math.cos(ang + s), y1 + head * math.sin(ang + s), color, t)

    def star_burst(self, cx, cy, r, color):
        for k in range(8):
            a = k * math.pi / 4
            self.line(cx, cy, cx + r * math.cos(a), cy + r * math.sin(a), color, 2)
        self.circle_fill(cx, cy, 3, color)

    # text -----------------------------------------------------------------
    def text(self, x, baseline, s, font, color, align="left"):
        if align == "center":
            x -= font.width(s) / 2
        elif align == "right":
            x -= font.width(s)
        cx = float(x)
        for ch in s:
            ox, oy, adv, runs = font.glyph(ch)
            gx = int(round(cx + ox))
            gy = int(round(baseline + oy))
            for dy, dx, alphas in runs:
                yy = gy + dy
                if 0 <= yy < H:
                    base_i = (yy * W + gx + dx) * 3
                    for j, a in enumerate(alphas):
                        xx = gx + dx + j
                        if 0 <= xx < W and a:
                            i = base_i + j * 3
                            if a == 255:
                                self.buf[i] = color[0]
                                self.buf[i + 1] = color[1]
                                self.buf[i + 2] = color[2]
                            else:
                                inv = 255 - a
                                self.buf[i] = (color[0] * a + self.buf[i] * inv) // 255
                                self.buf[i + 1] = (color[1] * a + self.buf[i + 1] * inv) // 255
                                self.buf[i + 2] = (color[2] * a + self.buf[i + 2] * inv) // 255
            cx += adv
        return cx

    def wrap(self, s, font, width):
        lines = []
        cur = ""
        for word in s.split():
            trial = (cur + " " + word).strip()
            if font.width(trial) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    def wrapped(self, x, baseline, s, font, color, width, leading, align="left"):
        lines = self.wrap(s, font, width)
        for i, ln in enumerate(lines):
            self.text(x, baseline + i * leading, ln, font, color, align)
        return len(lines)

    def seg_wrap(self, segs, width):
        """segs: list of (text, font, color). Returns lines of (text,font,color)."""
        words = []
        for text, font, color in segs:
            for w in text.split():
                words.append((w, font, color))
        lines = []
        cur = []
        cur_w = 0.0
        for w, font, color in words:
            ww = font.width(w)
            add = ww if not cur else cur_w + font.space_adv + ww
            if add <= width or not cur:
                cur.append((w, font, color))
                cur_w = add
            else:
                lines.append(cur)
                cur = [(w, font, color)]
                cur_w = ww
        if cur:
            lines.append(cur)
        return lines

    def seg_lines(self, x, baseline, segs, width, leading):
        lines = self.seg_wrap(segs, width)
        for li, line in enumerate(lines):
            cx = float(x)
            for w, font, color in line:
                cx = self.text(cx, baseline + li * leading, w, font, color)
                cx += font.space_adv
        return len(lines)

    def badge(self, cx, cy, r, num, font):
        self.circle_fill(cx, cy, r + 1, (255, 255, 255))
        self.circle_fill(cx, cy, r, RED)
        self.text(cx, cy + font.size * 0.36, str(num), font, (255, 255, 255), "center")


# ----------------------------------------------------------------- content
STATS = [
    ("−12%", "BITCOIN THURSDAY CLOSE"),
    ("+3.6°C", "PACIFIC HEAT ANOMALY"),
    ("5,366", "NEPAL FLOOD TOLL"),
    ("177–65", "WOMEN'S QUOTA VOTE"),
    ("423/773", "AMAZON TOWNS W/ GANGS"),
    ("$19.7tn", "BILLIONAIRE WEALTH"),
]

LEADS = [
    {
        "num": 1, "kicker": "KYIV, UKRAINE — WAR",
        "headline": "Kyiv Mourns After Third-Day Strikes",
        "body": ("A Russian missile hit Kyiv's Oasis mall in Obolon on 3 December, killing four "
                 "and wounding 12; another civilian died in Kyiv. Strikes a day earlier killed 24 "
                 "across Ukraine. Mayor Klitschko put Kyiv's two-day toll at 13; 4 December is a "
                 "day of mourning. Germany summoned Russia's ambassador, pledged IRIS-T missiles "
                 "after a drone damaged its embassy, and Moscow said no proof was provided."),
        "source": "AP · REUTERS · AFP — CONFIRMED",
    },
    {
        "num": 2, "kicker": "GENEVA, SWITZERLAND — CLIMATE",
        "headline": "Strongest El Niño Since 1950",
        "body": ("The WMO said on 3 December that this El Niño is the strongest since 1950, "
                 "peaking in December–January with a near-100% chance of lasting through March "
                 "2027. Central/eastern Pacific seas are forecast at a record +3.6°C for "
                 "December–February, subsurface waters over 8°C warmer. 49 million more people "
                 "could face acute food insecurity by end-2027; 55,000 Fijians faced water "
                 "shortages by 20 November."),
        "source": "REUTERS · WMO — CONFIRMED",
    },
    {
        "num": 3, "kicker": "FORT MEADE, USA — AI / CRYPTO",
        "headline": "AI Encryption Warning Crashes Bitcoin",
        "body": ("Bitcoin closed $52,452 on 3 December, down 12%, nearly 60% below October 2025's "
                 "peak above $126,000, after the NSA urged immediate post-quantum migration, "
                 "citing undisclosed AI discoveries. $170 billion left crypto in 24 hours. "
                 "Cloudflare rose 13%; Palo Alto Networks and CrowdStrike gained 14% each. No "
                 "public evidence Bitcoin's cryptography was broken, and agencies see no "
                 "immediate widespread threat."),
        "source": "WSJ · REUTERS · COINDESK — CONFIRMED / REPORTED",
    },
]

GRID = [
    (4, "NEW DELHI — PARLIAMENT", "India Expands Parliament, Reserves Women's Seats",
     "Rajya Sabha passed the women's-quota bill 177–65, after a 363–166 Lok Sabha vote. "
     "The ceiling rises to 850 seats; 33% go to women from 2029, if half the 28 states ratify."),
    (5, "WASHINGTON — TECH", "Senators Grill Nvidia's Huang",
     "Jensen Huang faced three hours of bipartisan Senate questions on China chips and "
     "alleged spy Alice Huang. Denying lying, he conceded smuggling; Nvidia fell 0.8%, "
     "and a subpoena for Lutnick passed."),
    (6, "JERUSALEM — POLITICS", "Eisenkot Coalition Bid Revives",
     "Bennett's six faction partners broke with him to negotiate with Eisenkot. "
     "Eisenkot's bloc holds 48 of 120 Knesset seats, Netanyahu's 46; the deadline to "
     "form a government is 6 December."),
    (7, "NEW YORK — MARKETS", "Wall Street Mixed, Asia Opens Higher",
     "S&P 500 rose 0.06% to 7,405.98; Nasdaq +0.34% to 24,773.02; Dow fell 100.45 "
     "(−0.20%), ending a 7-session streak. Early 4 December: Nikkei +0.4%, KOSPI +1.7%, "
     "ASX 200 +0.6%; S&P futures −0.2%."),
    (8, "KATHMANDU — DISASTER", "Nepal Flood Toll Reaches 5,366",
     "Nepal declared 3,915 missing since August's glacial floods dead, among them 623 "
     "foreigners (19 countries). The toll is 5,366, with over 70,000 displaced; "
     "rebuilding is put at $5 billion over a decade-plus."),
    (9, "MANILA — IMPEACHMENT", "Duterte Takes Stand Today",
     "VP Duterte testifies today at the Senate impeachment trial on Article II, "
     "unexplained wealth. Verdict may come before Congress adjourns 18 December; "
     "father Rodrigo's Hague ICC trial began days ago."),
    (10, "BEIJING — DIPLOMACY", "Kim Ends First China State Visit",
     "Kim Jong Un ended a 1–3 December state visit, the first by a North Korean leader "
     "since 1982 and his eighth meeting with Xi. After touring Tianjin's port and "
     "planning hall, he left by armoured train."),
    (11, "PARIS — DEFENCE", "Denmark Joins French Nuclear Umbrella",
     "Denmark signed a nuclear-deterrence declaration with France, joining about a "
     "dozen allies in Macron's 'forward deterrence'. No nuclear arms on Danish soil; "
     "France alone decides their use."),
    (12, "MANAUS — AMAZON CRIME", "Gangs Now in Half Amazon Towns",
     "Criminal groups are present in 423 of 773 Brazilian Amazon towns (54.7%), up "
     "from 178 in 2023. The Red Command alone reaches 346 towns; together they cover "
     "25 million people, 86% of the region."),
    (13, "ZURICH — WEALTH", "Billionaire Wealth Hits $19.7 Trillion",
     "Billionaire wealth rose about 25% in 2026 to a record $19.7 trillion, the count "
     "passing 3,000 for the first time to reach 3,302. 440 'moonshot' holders own "
     "$5.6 trillion; women billionaires up 20% to 447."),
]

WIRES = [
    (14, "Seoul", "EV plan — 2m units by 2030, >90% core parts"),
    (15, "Taipei", "Japan pact due next week; CPTPP stalled 5 yrs"),
    (16, "Kuala Lumpur", "420,828 resit 5 SPM papers 11–21 Jan; 3 teachers held"),
    (17, "Dhaka", "ADB $350m for 21m pupils, 852,000 teachers"),
    (18, "Mumbai", "250,000 strike over IDBI sale, Rs 52,878 crore"),
    (19, "Iskilip", "M5.5 quake felt in Ankara + 5 provinces"),
    (20, "Oslo", "Trump calls Nobel panel 'politically controlled'; chair Frydnes dropped — first in 125 years"),
    (21, "London", "Asylum overhaul — 1.4m reviews, £992m/10 yrs"),
    (22, "Beirut", "France probes Hassan over 2013 Ghouta sarin"),
    (23, "Khartoum", "UAE quits Sudan peace Quad; aid role only"),
    (24, "Pretoria", "R4.5m bribery verdict delayed to 29 Jan 2027"),
    (25, "Johannesburg", "Current-account gap R1.5bn, ~0% GDP"),
    (26, "Mogadishu", "Guterres: famine 'flashing red', $2.8bn gap"),
    (27, "Washington", "ISM services 55.8; claims fall to 181,000"),
    (28, "San Francisco", "Salesforce −4.93% at $182.88"),
    (29, "Sacramento", "Kings sack Christie (2–19); Woodson interim"),
    (30, "Geneva", "Sindarov draws Game 8; 2.5 pts to beat Gukesh"),
    (31, "Newcastle", "Barnes double beats Man Utd 2–1; 3rd loss"),
    (32, "Barcelona", "Yamal hamstring injury — out for 2026"),
    (33, "Sydney", "Court rules 12 Woolworths tickets misleading"),
    (34, "Tokyo", "Rapidus: top AI chips after 2028, standard 2027"),
    (35, "Jakarta", "Anti-corruption day events in five provinces"),
    (36, "Strait of Hormuz", "Brent toward $96 on US–Iran clashes"),
]

PINS = [
    (1, "Kyiv", 50.45, 30.52), (2, "Geneva", 46.20, 6.14), (3, "Fort Meade", 39.11, -76.77),
    (4, "New Delhi", 28.61, 77.21), (5, "Washington", 38.90, -77.04), (6, "Jerusalem", 31.77, 35.21),
    (7, "New York", 40.71, -74.01), (8, "Kathmandu", 27.71, 85.32), (9, "Manila", 14.60, 120.98),
    (10, "Beijing", 39.90, 116.40), (11, "Paris", 48.85, 2.35), (12, "Manaus", -3.12, -60.02),
    (13, "Zurich", 47.37, 8.54),
]

SOURCES = ("Sources: Reuters · AP · AFP · WSJ · USA Today · CNN · Guardian · CoinDesk · WMO · ISM · "
           "Finnhub · InvestingLive · Hindu BusinessLine · CNA · Straits Times · ADB · AFAD · "
           "Élysée · UBS · Moneycontrol · News24 · SABC · MyKhel · Hindustan Times · Taiwan News · "
           "Korea News · Kalkine. Cut-off ~01:30 UTC, Friday 4 December 2026.")

LAND = [
    [(-168, 66), (-140, 70), (-125, 71), (-110, 68), (-95, 69), (-85, 66), (-80, 62), (-78, 58),
     (-70, 55), (-65, 50), (-60, 46), (-66, 44), (-70, 42), (-74, 40), (-76, 37), (-80, 32),
     (-81, 26), (-84, 30), (-89, 30), (-94, 29), (-97, 26), (-97, 22), (-94, 18), (-90, 15),
     (-83, 9), (-79, 9), (-83, 15), (-87, 21), (-90, 21), (-97, 16), (-105, 20), (-110, 24),
     (-114, 29), (-117, 33), (-122, 37), (-124, 42), (-124, 48), (-130, 54), (-140, 60), (-155, 60), (-162, 62)],
    [(-45, 60), (-30, 68), (-22, 70), (-25, 76), (-40, 80), (-55, 76), (-53, 66)],
    [(-79, 9), (-72, 12), (-64, 10), (-52, 5), (-50, 0), (-44, -3), (-35, -8), (-39, -13),
     (-40, -20), (-48, -26), (-52, -33), (-58, -39), (-65, -45), (-68, -50), (-68, -55),
     (-71, -54), (-73, -46), (-73, -37), (-71, -30), (-70, -20), (-70, -15), (-75, -10),
     (-79, -5), (-80, 1), (-77, 4)],
    [(-17, 15), (-10, 29), (-6, 34), (0, 36), (10, 37), (11, 34), (20, 32), (30, 31), (32, 31),
     (35, 28), (38, 22), (40, 15), (43, 12), (48, 11), (51, 12), (48, 5), (42, -2), (40, -10),
     (36, -18), (33, -26), (28, -33), (20, -35), (17, -32), (14, -22), (13, -12), (9, -1),
     (9, 4), (4, 6), (-2, 5), (-8, 5), (-13, 8)],
    [(44, -16), (49, -14), (50, -20), (47, -24), (45, -25), (44, -20)],
    [(-9, 43), (-9, 37), (-6, 36), (0, 38), (3, 42), (7, 44), (10, 44), (12, 46), (18, 40),
     (16, 38), (22, 37), (23, 36), (26, 38), (28, 41), (30, 46), (28, 48), (23, 50), (19, 54),
     (18, 56), (21, 60), (25, 60), (28, 66), (30, 70), (40, 66), (45, 68), (50, 65), (40, 60),
     (35, 55), (30, 52), (24, 50), (20, 48), (14, 48), (8, 47), (5, 50), (0, 49), (-2, 50),
     (-5, 48), (-2, 44)],
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (0, 53), (1, 51)],
    [(30, 46), (40, 47), (48, 47), (50, 44), (54, 38), (48, 30), (50, 25), (55, 24), (59, 22),
     (61, 25), (66, 25), (72, 20), (76, 10), (80, 13), (80, 16), (85, 19), (88, 22), (92, 21),
     (94, 17), (98, 16), (100, 8), (103, 2), (104, 8), (107, 12), (109, 15), (106, 20),
     (110, 20), (114, 22), (118, 25), (121, 28), (122, 31), (120, 34), (122, 37), (126, 38),
     (126, 41), (130, 42), (132, 43), (136, 45), (140, 48), (141, 52), (142, 56), (150, 60),
     (156, 52), (160, 55), (162, 60), (170, 66), (178, 65), (178, 69), (160, 70), (140, 72),
     (120, 73), (100, 77), (80, 73), (65, 69), (50, 68), (45, 68), (40, 64), (35, 58), (30, 52)],
    [(35, 28), (38, 22), (43, 12), (48, 14), (55, 17), (59, 22), (55, 24), (50, 26), (48, 30),
     (42, 32), (36, 36)],
    [(95, 5), (100, 0), (104, -3), (106, -6), (102, -4), (97, 2)],
    [(109, 1), (113, 4), (117, 6), (119, 1), (117, -2), (112, -3)],
    [(106, -6), (112, -7), (114, -8), (108, -8)],
    [(131, -1), (138, -2), (146, -6), (150, -9), (143, -8), (136, -4)],
    [(119, 0), (121, 1), (120, -2), (119, -1)],
    [(120, 18), (122, 16), (121, 12), (122, 8), (120, 10), (119, 14)],
    [(130, 31), (133, 34), (137, 35), (140, 37), (141, 40), (142, 44), (140, 42), (138, 38),
     (135, 34), (131, 33)],
    [(114, -22), (113, -26), (115, -33), (118, -35), (124, -33), (129, -32), (132, -32),
     (135, -35), (138, -35), (140, -38), (145, -38), (147, -38), (150, -37), (153, -30),
     (153, -25), (151, -22), (149, -20), (146, -19), (143, -15), (142, -11), (142, -14),
     (141, -17), (139, -18), (136, -15), (135, -12), (132, -11), (130, -12), (126, -14),
     (122, -17), (118, -20)],
    [(167, -46), (172, -41), (174, -37), (176, -38), (174, -41), (169, -46)],
]


def in_land(lon, lat):
    for poly in LAND:
        inside = False
        n = len(poly)
        for i in range(n):
            xa, ya = poly[i]
            xb, yb = poly[(i + 1) % n]
            if (ya <= lat < yb) or (yb <= lat < ya):
                if lon < xa + (lat - ya) * (xb - xa) / (yb - ya):
                    inside = not inside
        if inside:
            return True
    return False


# ------------------------------------------------------------- illustrations
def panel(cv, x, y, w, h, tint):
    cv.fill_rect(x, y, w, h, tint)
    cv.rect_border(x, y, w, h, PANEL_LINE, 1)


def illus_lead1(cv, F, x, y, w, h):
    panel(cv, x, y, w, h, (240, 234, 220))
    nb11, nb16 = F["nb11"], F["nb16"]
    # mall cross-section: three floors, escalators, metro tunnel below
    bx, bw = x + 30, 104
    roof = y + 8
    floor_h = 8
    for i in range(3):
        fy = roof + i * floor_h
        cv.fill_rect(bx, fy, bw, floor_h - 1, (214, 203, 178))
        cv.rect_border(bx, fy, bw, floor_h - 1, INK, 1)
        for wx in range(int(bx + 8), int(bx + bw - 6), 16):
            cv.fill_rect(wx, fy + 2, 8, 3, BLUE)
    cv.line(bx + 14, roof + 3 * floor_h - 2, bx + 52, roof + 2, INK, 2)
    cv.line(bx + 62, roof + 3 * floor_h - 2, bx + 100, roof + 2, INK, 2)
    cv.star_burst(bx + 76, roof - 1, 8, RED)
    metro_y = roof + 3 * floor_h + 1
    cv.fill_rect(bx, metro_y, bw, 6, NAVY)
    cv.fill_rect(bx + 30, metro_y + 1, 34, 4, GOLD)
    cv.text(bx + bw / 2, y + h - 2, "Oasis mall · metro below", nb11, INK, "center")
    # death-toll bars
    base = y + h - 14
    cv.line(x + 150, base, x + w - 8, base, INK, 1)
    cv.fill_rect(x + 168, base - 30, 34, 30, RED)
    cv.fill_rect(x + 239, base - 7, 34, 7, ORANGE)
    cv.text(x + 185, base - 19, "24", nb16, (255, 255, 255), "center")
    cv.text(x + 277, base - 1, "5", nb16, ORANGE)
    cv.text(x + 185, y + h - 2, "2 Dec Ukraine", nb11, INK, "center")
    cv.text(x + 256, y + h - 2, "3 Dec Kyiv", nb11, INK, "center")
    cv.fill_rect(x + 216, y + 4, 104, 14, RED)
    cv.text(x + 268, y + 14, "13 in two days", nb11, (255, 255, 255), "center")


def illus_lead2(cv, F, x, y, w, h):
    panel(cv, x, y, w, h, SKY)
    nb11, nb16 = F["nb11"], F["nb16"]
    # Pacific warm-anomaly bands
    mx, mw = x + 8, 138
    bands = [(BLUE, 6), (TEAL, 6), (ORANGE, 7), (RED, 8), (ORANGE, 6), (TEAL, 5)]
    by = y + 4
    for color, bh in bands:
        cv.fill_rect(mx, by, mw, bh, color)
        by += bh
    cv.rect_border(mx, y + 4, mw, by - y - 4, INK, 1)
    cv.text(mx + mw / 2, y + 26, "+3.6°C", nb16, (255, 255, 255), "center")
    cv.text(mx + mw / 2, y + h - 2, "Pacific warm band", nb11, INK, "center")
    # anomaly bars + persistence odds
    bx = x + 160
    cv.text(bx, y + 11, "+3.6°C forecast", nb11, RED)
    cv.fill_rect(bx, y + 13, 108, 7, RED)
    cv.text(bx, y + 28, "+2.6°C in 2015–16", nb11, INK)
    cv.fill_rect(bx, y + 30, 78, 7, BLUE)
    cv.text(bx, y + h - 2, "Chance: 100% → 90% → 80%", nb11, INK)


def illus_lead3(cv, F, x, y, w, h):
    panel(cv, x, y, w, h, (30, 34, 48))
    nb11 = F["nb11"]
    white = (240, 240, 235)
    # bitcoin price line: Oct 2025 peak to 3 Dec close
    pts = [(x + 16, y + 10), (x + 96, y + 30), (x + 150, y + 38), (x + 192, y + 33)]
    cv.line(x + 12, y + 6, x + 12, y + h - 6, (120, 128, 150), 1)
    cv.polyline(pts, GOLD, 2)
    for px, py in pts:
        cv.circle_fill(px, py, 3, (255, 255, 255))
    cv.text(x + 34, y + 13, ">126k Oct 25", nb11, white)
    cv.text(x + 88, y + 42, "59.3k", nb11, white)
    cv.text(x + 134, y + h - 2, "50.8k low", nb11, (255, 160, 140))
    cv.text(x + 196, y + 24, "52,452", nb11, GOLD, "center")
    # paired move bars
    mid = y + 25
    cv.line(x + 222, mid, x + w - 8, mid, (120, 128, 150), 1)
    cv.fill_rect(x + 238, mid, 22, 14, RED)
    cv.fill_rect(x + 282, mid - 14, 22, 14, GREEN)
    cv.text(x + 249, y + h - 2, "BTC −12%", nb11, (255, 160, 140), "center")
    cv.text(x + 293, y + 10, "Cyber +14%", nb11, (150, 230, 150), "center")


def scene_grid(cv, F, num, x, y, w, h):
    nb11, nb12 = F["nb11"], F["nb12"]
    tints = {4: SAND, 5: SKY, 6: LILAC, 7: MINT, 8: SKY, 9: ROSE, 10: SAND, 11: SKY, 12: MINT, 13: SAND}
    panel(cv, x, y, w, h, tints[num])
    mid = y + h / 2
    if num == 4:
        bx, bw = x + 26, w - 36
        total = 850.0
        w550 = bw * 550 / total
        cv.fill_rect(bx, y + 12, w550, 9, BLUE)
        cv.fill_rect(bx + w550, y + 12, bw - w550, 9, (170, 195, 220))
        slice_w = bw * 0.33
        cv.fill_rect(bx + bw - slice_w, y + 12, slice_w, 9, RED)
        cv.rect_border(bx, y + 12, bw, 9, INK, 1)
        cv.text(bx + 14, y + 19, "550", nb11, (255, 255, 255))
        cv.text(bx + bw - slice_w / 2, y + 19, "33%", nb11, (255, 255, 255), "center")
        cv.text(bx + bw, y + 10, "850 seats", nb11, INK, "right")
    elif num == 5:
        cx, cy = x + 52, mid
        cv.fill_rect(cx - 8, cy - 8, 16, 16, INK)
        cv.fill_rect(cx - 4, cy - 4, 8, 8, GOLD)
        for d in (-5, 0, 5):
            cv.line(cx - 12, cy + d, cx - 8, cy + d, INK, 2)
            cv.line(cx + 8, cy + d, cx + 12, cy + d, INK, 2)
            cv.line(cx + d, cy - 12, cx + d, cy - 8, INK, 2)
            cv.line(cx + d, cy + 8, cx + d, cy + 12, INK, 2)
        cv.arrow(x + 88, y + 6, x + 118, y + 6, RED, 2, 5)
        cv.arrow(x + 118, y + h - 6, x + 88, y + h - 6, BLUE, 2, 5)
        cv.text(x + 103, mid + 4, "chips", nb11, INK, "center")
        kx = x + w - 30
        cv.circle_ring(kx, mid, 10, INK, 2)
        cv.line(kx, mid, kx, mid - 7, INK, 2)
        cv.line(kx, mid, kx + 5, mid + 2, INK, 2)
        cv.text(kx, y + h - 1, "3h", nb11, RED, "center")
    elif num == 6:
        bx, bw = x + 26, w - 62
        parts = [(48, BLUE, "48"), (46, RED, "46"), (19, (150, 150, 150), "19"), (7, GOLD, "7")]
        cx = bx
        for val, color, lab in parts:
            pw = bw * val / 120
            cv.fill_rect(cx, y + 7, pw, 8, color)
            tc = INK if color == GOLD else (255, 255, 255)
            if pw > 14:
                cv.text(cx + pw / 2, y + 14, lab, nb11, tc, "center")
            cx += pw
        cv.rect_border(bx, y + 7, bw, 8, INK, 1)
        cv.text(bx + bw + 4, y + 14, "=120", nb11, INK)
        cv.text(bx + 2, y + 23, "Eisenkot", nb11, BLUE)
        cv.text(bx + 66, y + 23, "Netanyahu", nb11, RED)
    elif num == 7:
        cells = [("S&P +0.06", GREEN, 1), ("Nasdaq +0.34", GREEN, 1),
                 ("Dow −0.20", RED, -1), ("Asia opens up", GREEN, 1)]
        for i, (lab, color, up) in enumerate(cells):
            cx = x + 28 + (i % 2) * 84
            cy = y + 4 + (i // 2) * 11
            if up > 0:
                cv.triangle((cx, cy + 7), (cx + 4, cy), (cx + 8, cy + 7), color)
            else:
                cv.triangle((cx, cy), (cx + 8, cy), (cx + 4, cy + 7), color)
            cv.text(cx + 11, cy + 8, lab, nb11, INK)
    elif num == 8:
        cv.triangle((x + 28, y + h - 3), (x + 58, y + 3), (x + 88, y + h - 3), (120, 140, 165))
        cv.triangle((x + 48, y + 10), (x + 58, y + 3), (x + 68, y + 10), (255, 255, 255))
        cv.polyline([(x + 70, y + h - 8), (x + 84, y + h - 12), (x + 98, y + h - 8)], BLUE, 2)
        bx = x + 104
        cv.fill_rect(bx, y + 12, 20, 8, ORANGE)
        cv.fill_rect(bx + 20, y + 12, 56, 8, RED)
        cv.rect_border(bx, y + 12, 76, 8, INK, 1)
        cv.text(bx - 2, y + 11, "1,451+3,915=5,366", nb11, RED)
    elif num == 9:
        cv.circle_fill(x + 48, y + 5, 4, INK)
        cv.line(x + 48, y + 9, x + 48, y + 13, INK, 2)
        cv.fill_rect(x + 30, y + 13, 36, 9, (140, 100, 60))
        cv.fill_rect(x + 27, y + 10, 42, 4, (110, 78, 45))
        cv.line(x + 60, y + 10, x + 68, y + 4, INK, 2)
        cv.circle_fill(x + 69, y + 4, 2, INK)
        kx = x + 96
        cv.circle_ring(kx, mid, 10, INK, 2)
        cv.line(kx, mid, kx, mid - 7, INK, 2)
        cv.line(kx, mid, kx - 6, mid, INK, 2)
        cv.text(kx, y + h - 1, "10:00", nb11, RED, "center")
        cv.fill_rect(x + 122, y + 7, 62, 13, RED)
        cv.text(x + 153, y + 17, "Article II", nb11, (255, 255, 255), "center")
    elif num == 10:
        pts = [(x + 52, mid - 1), (x + 108, mid - 5), (x + 158, mid - 2)]
        cv.polyline(pts, INK, 2)
        for px, py in pts:
            cv.circle_fill(px, py, 4, RED)
            cv.circle_fill(px, py, 2, (255, 255, 255))
        cv.fill_rect(x + 66, mid - 12, 30, 8, NAVY)
        cv.fill_rect(x + 70, mid - 10, 6, 3, GOLD)
        cv.fill_rect(x + 80, mid - 10, 6, 3, GOLD)
        cv.text(pts[0][0], y + h - 1, "Pyongyang", nb11, INK, "center")
        cv.text(pts[1][0], y + h - 1, "Beijing", nb11, INK, "center")
        cv.text(pts[2][0], y + h - 1, "Tianjin", nb11, INK, "center")
    elif num == 11:
        cx, cy = x + 52, y + 10
        cv.ellipse_fill(cx, cy + 4, 26, 8, RED)
        cv.fill_rect(cx - 26, cy + 4, 52, 6, SKY)
        cv.line(cx, cy - 4, cx, y + h - 5, INK, 2)
        cv.line(cx, y + h - 5, cx + 6, y + h - 5, INK, 2)
        for k in range(3):
            cv.line(cx + 24, cy + 1, x + 150 + k * 8, y + 5 + k * 3, BLUE, 1)
        cv.circle_fill(x + 170, y + 9, 4, BLUE)
        cv.text(x + w - 4, y + h - 1, "Copenhagen", nb11, INK, "right")
        cv.text(cx - 4, y + h - 1, "Paris", nb11, INK, "right")
        cv.text(x + 96, y + 21, "≈12 allies", nb12, RED, "center")
    elif num == 12:
        sa = [(x + 34, y + 4), (x + 52, y + 3), (x + 66, y + 8), (x + 70, y + 14),
              (x + 60, y + 20), (x + 48, y + 23), (x + 40, y + 16), (x + 32, y + 10)]
        cv.polygon_fill(sa, (90, 140, 90))
        for dx, dy in [(42, 8), (54, 10), (48, 14), (60, 14), (44, 17), (56, 18)]:
            cv.circle_fill(x + dx, y + dy, 2, RED)
        cv.text(x + 96, y + 11, "178 → 423 towns", nb11, RED)
        cv.fill_rect(x + 96, y + 13, 26, 7, (170, 195, 220))
        cv.fill_rect(x + 96, y + 13, 62, 3, RED)
        cv.rect_border(x + 96, y + 13, 62, 7, INK, 1)
    elif num == 13:
        bx, bw = x + 26, w - 90
        cv.fill_rect(bx, y + 10, bw, 6, GOLD)
        tick = bx + bw * 3000 / 3302
        cv.line(tick, y + 7, tick, y + 18, RED, 2)
        cv.text(tick, y + 24, "3,000", nb11, RED, "center")
        cv.text(bx + bw, y + 9, "3,302", nb11, INK, "right")
        cv.text(x + w - 4, mid + 4, "$19.7tn", nb12, RED, "right")


# ---------------------------------------------------------------------- map
def draw_map(cv, F, x, y, w, h):
    nb11, nb12, nb13 = F["nb11"], F["nb12"], F["nb13"]
    cv.text(x, y + 11, "WHERE IT HAPPENED", nb13, RED)
    my = y + 15
    cv.fill_rect(x, my, w, h, (237, 242, 233))
    cv.rect_border(x, my, w, h, PANEL_LINE, 1)
    lat_top, lat_bot = 80.0, -60.0

    def proj(lon, lat):
        return (x + (lon + 180) / 360 * w, my + (lat_top - lat) / (lat_top - lat_bot) * h)

    lon = -178.0
    while lon <= 178:
        lat = -58.0
        while lat <= 78:
            if in_land(lon, lat):
                px, py = proj(lon, lat)
                cv.fill_rect(px - 1, py - 1, 2, 2, (122, 138, 105))
            lat += 2.3
        lon += 2.3

    anchors = {num: proj(lon, lat) for num, _n, lat, lon in PINS}

    def disc(cx, cy, r, num):
        cv.circle_fill(cx, cy, r + 1.5, (255, 255, 255))
        cv.circle_fill(cx, cy, r, RED)
        cv.text(cx, cy + 4.3, str(num), nb12, (255, 255, 255), "center")

    def anchor_dot(num):
        ax, ay = anchors[num]
        cv.circle_fill(ax, ay, 3.5, (255, 255, 255))
        cv.circle_fill(ax, ay, 2.5, RED)

    # anchors + leader lines first, then boxes, then every disc on top
    offsets = {4: (-16, -32), 8: (-4, 28), 6: (26, 10)}
    for num, (dx, dy) in offsets.items():
        ax, ay = anchors[num]
        anchor_dot(num)
        cv.line(ax, ay, ax + dx, ay + dy, INK, 1)
    # Europe callout (2, 11, 13)
    ex, ey, ew, eh = x + 118, my + 68, 92, 32
    for num in (2, 11, 13):
        anchor_dot(num)
        ax, ay = anchors[num]
        cv.line(ax, ay, ex + 16 + (num % 3) * 30, ey, INK, 1)
    # US East Coast callout (3, 5, 7)
    ux, uy, uw, uh = x + 14, my + 86, 92, 32
    for i, num in enumerate((3, 5, 7)):
        anchor_dot(num)
        ax, ay = anchors[num]
        cv.line(ax, ay, ux + 17 + i * 30, uy, INK, 1)
    cv.fill_rect(ex, ey, ew, eh, PAPER)
    cv.rect_border(ex, ey, ew, eh, INK, 1)
    cv.fill_rect(ux, uy, uw, uh, PAPER)
    cv.rect_border(ux, uy, uw, uh, INK, 1)
    # discs: direct at true positions, offset discs beside their anchors
    disc(*anchors[1], 13, 1)
    disc(*anchors[10], 12, 10)
    disc(*anchors[9], 12, 9)
    disc(*anchors[12], 13, 12)
    for num, (dx, dy) in offsets.items():
        ax, ay = anchors[num]
        disc(ax + dx, ay + dy, 12 if num == 6 else 13, num)
    for i, num in enumerate((11, 2, 13)):
        disc(ex + 17 + i * 30, ey + 16, 13, num)
    for i, num in enumerate((3, 5, 7)):
        disc(ux + 17 + i * 30, uy + 16, 13, num)
    # legend
    legend = ("1 Kyiv · 2 Geneva · 3 Fort Meade · 4 New Delhi · 5 Washington · 6 Jerusalem · "
              "7 New York · 8 Kathmandu · 9 Manila · 10 Beijing · 11 Paris · 12 Manaus · 13 Zurich")
    n = cv.wrapped(x, my + h + 12, legend, F["nr11"], INK, w, 12.0)
    return my + h + 12 + (n - 1) * 12.0 + 3


# ------------------------------------------------------------------- layout
def render():
    F = load_fonts()
    cv = Canvas()
    MX = 14
    CW = W - 2 * MX
    nb11, nb12, nb13 = F["nb11"], F["nb12"], F["nb13"]
    nr11, nr12 = F["nr11"], F["nr12"]

    # top bar
    cv.text(MX, 17, "THE WORLD IN ONE DAY — MID-DAY EDITION", nb11, INK)
    cv.text(W - MX, 17, "36 STORIES · 6 REGIONS · FRIDAY 4 DECEMBER 2026", nb11, INK, "right")
    cv.hline(MX, 21, CW, INK, 2)

    # masthead + sub-deck
    cv.text(W / 2, 60, "Friday 4 December 2026", F["sb56"], INK, "center")
    cv.text(W / 2, 77, "Kyiv mourns after third-day strikes — Strongest El Niño since 1950 — "
            "AI encryption warning crashes Bitcoin", F["si15"], RED, "center")
    cv.hline(MX, 83, CW, INK, 1)

    # stat strip
    sw = CW / 6
    for i, (num, cap) in enumerate(STATS):
        cx = MX + i * sw + sw / 2
        cv.text(cx, 108, num, F["sb26"], RED, "center")
        cv.text(cx, 121, cap, nb11, INK, "center")
        if i:
            cv.line(MX + i * sw, 89, MX + i * sw, 123, RULE, 1)

    # timeline
    cv.fill_rect(MX, 127, CW, 28, NAVY)
    tl1 = [("THE DAY IN UTC   ", nb11, GOLD), ("THU 3 DEC  ", nb11, GOLD),
           ("11:24 ", nb11, (255, 255, 255)), ("WMO El Niño warning · ", nr11, (235, 238, 245)),
           ("12:01 ", nb11, (255, 255, 255)), ("M5.5 quake, Türkiye · ", nr11, (235, 238, 245)),
           ("13:30 ", nb11, (255, 255, 255)), ("US claims 181,000 · ", nr11, (235, 238, 245)),
           ("15:00 ", nb11, (255, 255, 255)), ("ISM 55.8, Nvidia hearing", nr11, (235, 238, 245))]
    tl2 = [("20:47 ", nb11, (255, 255, 255)), ("Berlin summons envoy · ", nr11, (235, 238, 245)),
           ("21:00 ", nb11, (255, 255, 255)), ("Wall St closes, Bitcoin $52,452 · ", nr11, (235, 238, 245)),
           ("FRI 4 DEC  ", nb11, GOLD), ("00:00 ", nb11, (255, 255, 255)),
           ("Tokyo opens higher", nr11, (235, 238, 245))]
    for li, segs in enumerate((tl1, tl2)):
        cx = MX + 10
        for text, font, color in segs:
            cx = cv.text(cx, 140 + li * 12.5, text, font, color)

    # leads
    y = 152
    col_w = (CW - 24) / 3
    illus_h = 50
    illus_fns = [illus_lead1, illus_lead2, illus_lead3]
    head_lines = [cv.wrap(lead["headline"], F["sb19"], col_w) for lead in LEADS]
    body_lines = [cv.wrap(lead["body"], F["sr12"], col_w) for lead in LEADS]
    max_head = max(len(v) for v in head_lines)
    max_body = max(len(v) for v in body_lines)
    for i, lead in enumerate(LEADS):
        cx = MX + i * (col_w + 12)
        illus_fns[i](cv, F, cx, y, col_w, illus_h)
        cv.badge(cx + 11, y + 11, 10, lead["num"], nb12)
        cv.text(cx, y + illus_h + 11, lead["kicker"], nb11, RED)
        for li, ln in enumerate(head_lines[i]):
            cv.text(cx, y + illus_h + 29 + li * 18, ln, F["sb19"], INK)
        body_base = y + illus_h + 29 + max_head * 18 + 1
        for li, ln in enumerate(body_lines[i]):
            cv.text(cx, body_base + li * 12.2, ln, F["sr12"], INK)
        cv.text(cx, body_base + max_body * 12.2 + 2, lead["source"], nr11, GRAY)
    y = y + illus_h + 29 + max_head * 18 + 1 + max_body * 12.2 + 2 + 3

    # grid
    cv.text(MX, y + 11, "MORE TOP STORIES", nb13, RED)
    y += 14
    gw = (CW - 4 * 6) / 5
    scene_h = 24
    for row in range(2):
        cards = GRID[row * 5:(row + 1) * 5]
        g_heads = [cv.wrap(c[2], F["sb14"], gw) for c in cards]
        g_bodies = [cv.wrap(c[3], nr12, gw) for c in cards]
        mh = max(len(v) for v in g_heads)
        mb = max(len(v) for v in g_bodies)
        for i, card in enumerate(cards):
            cx = MX + i * (gw + 6)
            scene_grid(cv, F, card[0], cx, y, gw, scene_h)
            cv.badge(cx + 10, y + 10, 9, card[0], nb11)
            cv.text(cx, y + scene_h + 11, card[1], nb11, RED)
            for li, ln in enumerate(g_heads[i]):
                cv.text(cx, y + scene_h + 24 + li * 14.0, ln, F["sb14"], INK)
            bbase = y + scene_h + 24 + mh * 14.0 + 1
            for li, ln in enumerate(g_bodies[i]):
                cv.text(cx, bbase + li * 12.1, ln, nr12, INK)
        y += scene_h + 24 + mh * 14.0 + 1 + mb * 12.1 + 2

    # wires + map
    cv.text(MX, y + 11, "ALSO IN FRIDAY'S MID-DAY WIRES — 23 MORE STORIES", nb13, RED)
    y += 14
    wire_col_w = 330
    col1 = WIRES[:12]
    col2 = WIRES[12:]
    wy = y + 10
    for i in range(12):
        row_h = 13.2
        for ci, col in enumerate((col1, col2)):
            if i >= len(col):
                continue
            num, city, clause = col[i]
            segs = [(f"{num} {city}:", nb12, RED), (clause, nr12, INK)]
            lines = cv.seg_wrap(segs, wire_col_w)
            row_h = max(row_h, 13.2 + (len(lines) - 1) * 12.2)
            for li, line in enumerate(lines):
                cx = MX + ci * (wire_col_w + 10)
                for wtext, font, color in line:
                    cx = cv.text(cx, wy + li * 12.2, wtext, font, color)
                    cx += font.space_adv
        wy += row_h
    map_bottom = draw_map(cv, F, MX + 2 * (wire_col_w + 10) - 10 + 24, y, 316, 132)
    y = max(wy, map_bottom) + 4

    # date check
    dc_lines = [
        [("NOW INCLUDED: ", nb11, RED),
         ("Kyiv day of mourning (4 Dec); Asia-Pacific open (4 Dec); Duterte testimony due "
          "02:00 UTC today; Sydney Woolworths judgment (4 Dec); Seoul EV plan + Jakarta "
          "anti-corruption day (4 Dec); overnight 3-Dec-UTC news in 4-Dec Asia editions: Kyiv "
          "strike, El Niño warning, Nvidia hearing, Bitcoin crash, India vote, Nepal toll, "
          "Eisenkot, Kim visit, Denmark–France pact, Amazon + UBS reports, US close.", nr11, INK)],
        [("LEFT OUT (fallout only): ", nb11, RED),
         ("2 Dec Kyiv strikes (24 killed); 2 Dec NSA advisory; 2 Dec UAE Quad exit; 1–2 Dec "
          "Kim–Xi talks; 2 Dec Nobel chair decision; Aug 2026 Nepal floods; 2013 Ghouta attack.", nr11, INK)],
        [("STILL TO COME: ", nb11, RED),
         ("02:00 UTC Duterte testimony, Manila · 13:30 UTC US November payrolls (consensus "
          "+90,000, 4.1%) · 14:00 UTC Chess Game 9, Geneva · 6 Dec Eisenkot deadline · "
          "10 Dec Nobel ceremony, Oslo · 17 Dec Lutnick hearing.", nr11, INK)],
    ]
    dc_h = 13
    dc_wrapped = [cv.seg_wrap(segs, CW - 16) for segs in dc_lines]
    dc_h += sum(len(v) for v in dc_wrapped) * 11.1 + 5
    cv.rect_border(MX, y, CW, dc_h, RED, 2)
    cv.text(MX + 8, y + 13, "DATE CHECK — MID-DAY EDITION · Cut-off ~01:30 UTC, Friday 4 December 2026",
            nb12, RED)
    ly = y + 23
    for lines in dc_wrapped:
        for line in lines:
            cx = MX + 8
            for wtext, font, color in line:
                cx = cv.text(cx, ly, wtext, font, color)
                cx += font.space_adv
            ly += 11.1
    y += dc_h + 3

    # sources + footer
    n = cv.wrapped(MX, y + 10, SOURCES, nr11, GRAY, CW, 12.2)
    y += 10 + (n - 1) * 12.2 + 4
    foot_y = H - 22
    assert y <= foot_y, f"layout overflow: content ends {y}, footer at {foot_y}"
    cv.fill_rect(0, foot_y, W, 22, NAVY)
    cv.text(MX, foot_y + 15, "THE WORLD IN ONE DAY", nb11, (255, 255, 255))
    cv.text(W - MX, foot_y + 15, "FRIDAY 4 DECEMBER 2026 · ONE PAGE", nb11, (255, 255, 255), "right")
    return cv.buf


def main():
    buf = render()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(encode_png_rgb(buf, W, H))


if __name__ == "__main__":
    main()
