"""Erzeugt die Texturen für das SuperTuxKart-Kart „Katieca“.

Aufruf:  python stk_katieca/make_textures.py          -> alle Texturen
         python stk_katieca/make_textures.py icons    -> Icon + Minimap-Icon aus assets/katieca_portrait.png
Ergebnis: stk_katieca/textures/*.png
"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HIER = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HIER, "textures")
BANNER = os.path.join(HIER, "..", "KatieCAD_Banner.png")
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------------------
# Farbpalette: 8x8 Zellen à 32 px. Reihenfolge = Index in build_katieca.py
PALETTE = [
    ("schwarz",      (24, 18, 30)),
    ("dunkelviolett", (48, 30, 72)),
    ("violett",      (110, 66, 190)),
    ("lavendel",     (185, 128, 248)),   # CAD-Farbe aus dem Banner
    ("hell_lavendel", (220, 196, 255)),
    ("weiss",        (246, 242, 252)),
    ("haut",         (255, 228, 214)),
    ("haut_schatten", (240, 196, 186)),
    ("reifen",       (34, 32, 38)),
    ("metall",       (150, 146, 160)),
    ("papier",       (236, 240, 250)),
    ("blaupause",    (70, 110, 200)),
    ("haar",         (46, 26, 70)),
    ("haar_spitze",  (160, 112, 230)),
    ("hoodie",       (36, 32, 46)),
    ("sitz",         (70, 44, 110)),
    ("chrom",        (205, 200, 215)),
    ("rueckleuchte", (255, 60, 110)),
    ("nase",         (230, 170, 175)),
    ("haar_mitte",   (92, 56, 140)),
    ("hoodie_dunkel", (20, 17, 26)),
    ("holz",         (236, 200, 150)),
    ("mine",         (60, 58, 70)),
    ("radierer",     (240, 160, 200)),
    ("stift",        (40, 26, 60)),
    ("pfote_ballen", (246, 178, 196)),
    ("lampenglas",   (255, 232, 160)),
    ("lampenglas_hell", (255, 252, 236)),
    ("reifen_flanke", (52, 48, 60)),
    ("holz_dunkel",  (168, 118, 76)),
]
CELL = 32
GRID = 8


def make_palette():
    img = Image.new("RGBA", (CELL * GRID, CELL * GRID), (255, 0, 255, 255))
    d = ImageDraw.Draw(img)
    for i, (_, rgb) in enumerate(PALETTE):
        cx, cy = i % GRID, i // GRID
        d.rectangle([cx * CELL, cy * CELL, cx * CELL + CELL - 1, cy * CELL + CELL - 1], fill=rgb + (255,))
    img.save(os.path.join(OUT, "katieca_palette.png"))


# ---------------------------------------------------------------------------
# Gesicht: equirektangulär (u = Längengrad, v = Breitengrad), Front bei u=0.5
FW, FH = 1024, 512
SKIN = (255, 228, 214)


def lonlat_to_px(lon_deg, lat_deg):
    x = (0.5 + lon_deg / 360.0) * FW
    y = (0.5 - lat_deg / 180.0) * FH
    return x, y


def ellipse_lonlat(d, lon, lat, rlon, rlat, **kw):
    # Breitengrad-Verzerrung ausgleichen, damit Formen rund wirken
    k = 1.0 / max(0.35, math.cos(math.radians(lat)))
    x0, y0 = lonlat_to_px(lon - rlon * k, lat + rlat)
    x1, y1 = lonlat_to_px(lon + rlon * k, lat - rlat)
    d.ellipse([x0, y0, x1, y1], **kw)


def make_face():
    s = 2  # Supersampling
    img = Image.new("RGBA", (FW * s, FH * s), SKIN + (255,))
    big = ImageDraw.Draw(img)

    class D:  # skaliert Koordinaten
        def ellipse(self, box, **kw):
            big.ellipse([v * s for v in box], **kw)

        def line(self, pts, **kw):
            kw["width"] = kw.get("width", 1) * s
            big.line([v * s for v in pts], **kw)

        def polygon(self, pts, **kw):
            big.polygon([v * s for v in pts], **kw)

    d = D()

    def P(lon, lat):
        x, y = lonlat_to_px(lon, lat)
        return (x * s, y * s)

    for side in (-1, 1):
        c, lat0 = side * 25.0, -3.0
        RX, RT, RB = 15.0, 15.0, 18.0          # Breite, Oberkante, Unterkante

        def edge(a):
            lon = c + side * RX * math.cos(a)  # a=0: außen, a=pi: innen
            lat = lat0 + (RT if math.sin(a) > 0 else RB) * math.sin(a) - 0.8 * math.cos(a)
            return lon, lat
        outline = [P(*edge(2 * math.pi * i / 72)) for i in range(72)]
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).polygon(outline, fill=255)

        layer = Image.new("RGBA", img.size, (250, 248, 255, 255))
        ld = ImageDraw.Draw(layer)

        def ell(lon, lat, rl, rb, fill):
            x0, y0 = P(lon - rl, lat + rb)
            x1, y1 = P(lon + rl, lat - rb)
            ld.ellipse([x0, y0, x1, y1], fill=fill)
        ic = c - side * 1.0
        ell(ic, -5.5, 11.5, 17.5, (62, 30, 118))
        ell(ic, -10.5, 9.2, 11.0, (112, 70, 196))
        ell(ic, -14.5, 7.0, 6.0, (165, 122, 240))
        ell(ic, -17.5, 4.0, 2.5, (205, 175, 252))
        ell(ic, -4.5, 3.9, 9.0, (24, 10, 40))
        # Schatten des Oberlids
        top = [P(*edge(math.pi * i / 36)) for i in range(37)]
        shade = top + [P(lon, lat - 3.0) for lon, lat in (edge(math.pi * (36 - i) / 36) for i in range(37))]
        ld.polygon(shade, fill=(70, 38, 120))
        # Glanzlichter (Licht von links oben, bei beiden Augen gleich)
        ell(ic - 4.3, 3.0, 4.4, 5.4, (255, 255, 255))
        ell(ic + 4.2, -13.0, 2.4, 2.4, (255, 255, 255))
        img.paste(layer, (0, 0), mask)

        # Oberlid: Linie, nach außen etwas kräftiger, mit kleinem Schwung
        lid_top, lid_bot = [], []
        for i in range(37):
            a = math.pi * i / 36
            lon, lat = edge(a)
            outer = (math.cos(a) + 1) / 2
            t = 1.3 + 2.2 * outer
            lid_bot.append(P(lon, lat - 0.6))
            lid_top.append(P(lon, lat + t))
        big.polygon(lid_top + lid_bot[::-1], fill=(26, 12, 38))
        ox, oy = edge(0.0)
        big.polygon([P(ox - side * 2.0, oy + 3.5), P(ox + side * 5.0, oy + 3.5),
                     P(ox + side * 1.0, oy - 1.0)], fill=(26, 12, 38))
        # Unterlid: feiner Strich außen
        low = [P(*edge(-math.pi * i / 36)) for i in range(0, 14)]
        big.line(low, fill=(60, 30, 80), width=3 * s)
        # Wangenröte mit kleinen Strichen
        ellipse_lonlat(d, side * 33.0, -25.0, 9.0, 4.0, fill=(250, 184, 196))
        for k in range(3):
            x0, y0 = P(side * (29.0 + k * 3.0), -23.5)
            x1, y1 = P(side * (30.5 + k * 3.0), -26.5)
            big.line([x0, y0, x1, y1], fill=(240, 160, 175), width=2 * s)

    # Nase: kleiner Punkt
    ellipse_lonlat(d, 0.0, -18.0, 1.4, 1.2, fill=(220, 160, 165))
    # Mund ":3"
    pts = []
    for i in range(13):
        t = i / 12.0
        lon = -7.0 + 14.0 * t
        lat = -27.0 - 2.6 * abs(math.sin(t * 2 * math.pi))
        pts += list(lonlat_to_px(lon, lat))
    d.line(pts, fill=(70, 30, 60), width=4)

    img = img.resize((FW, FH), Image.LANCZOS)
    img.save(os.path.join(OUT, "katieca_face.png"))


# ---------------------------------------------------------------------------
# Banner-Schild: dunkles Violett, abgerundeter lavendelfarbener Rand, Banner mittig
def make_banner_plate():
    W, H = 2048, 512
    img = Image.new("RGBA", (W, H), (24, 18, 30, 255))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(a + (b - a) * t) for a, b in zip((52, 32, 80), (22, 16, 30)))
        d.line([(0, y), (W, y)], fill=c + (255,))
    d.rounded_rectangle([14, 14, W - 15, H - 15], radius=60, outline=(185, 128, 248, 255), width=14)
    banner = Image.open(BANNER).convert("RGBA")
    banner = banner.crop(banner.getbbox())
    tw = int(W * 0.84)
    th = int(banner.height * tw / banner.width)
    if th > H * 0.62:
        th = int(H * 0.62)
        tw = int(banner.width * th / banner.height)
    banner = banner.resize((tw, th), Image.LANCZOS)
    # Leuchten hinter dem Schriftzug
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow.paste((185, 128, 248, 255), ((W - tw) // 2, (H - th) // 2), banner)
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    glow.putalpha(glow.getchannel("A").point(lambda v: int(v * 0.55)))
    img = Image.alpha_composite(img, glow)
    img.alpha_composite(banner, ((W - tw) // 2, (H - th) // 2))
    img = img.resize((1024, 256), Image.LANCZOS)
    img.save(os.path.join(OUT, "katieca_banner.png"))


# ---------------------------------------------------------------------------
# Geodreieck (Heckspoiler): Hypotenuse unten, Spitze oben in der Mitte
def make_geodreieck():
    W, H = 1024, 512
    img = Image.new("RGBA", (W, H), (150, 96, 232, 255))
    d = ImageDraw.Draw(img)
    line = (250, 246, 255)
    dark = (70, 36, 130)
    for y in range(H):
        t = 1 - y / (H - 1)
        d.line([(0, y), (W, y)], fill=(int(150 + 30 * t), int(96 + 30 * t), int(232 + 15 * t), 255))
    m = 14
    d.line([(m * 2, H - m), (W - m * 2, H - m), (W // 2, m * 2), (m * 2, H - m)], fill=line, width=5)
    cx = W // 2
    step = 12  # px pro mm
    try:
        font = ImageFont.load_default(size=22)
    except TypeError:
        font = ImageFont.load_default()
    for i in range(-38, 39):
        x = cx + i * step
        ln = 34 if i % 10 == 0 else (22 if i % 5 == 0 else 12)
        d.line([(x, H - m - 4), (x, H - m - 4 - ln)], fill=line, width=3 if i % 10 == 0 else 2)
        if i % 10 == 0:
            txt = str(abs(i) // 10)
            tw = d.textlength(txt, font=font)
            d.text((x - tw / 2, H - m - 66), txt, fill=line, font=font)
    for r, wdt in ((330, 3), (230, 2)):
        d.arc([cx - r, H - m - r, cx + r, H - m + r], 180, 360, fill=line, width=wdt)
    for a in range(0, 181, 5):
        rad = math.radians(a)
        r0 = 330 - (26 if a % 10 == 0 else 14)
        x0, y0 = cx + r0 * math.cos(rad), H - m - r0 * math.sin(rad)
        x1, y1 = cx + 330 * math.cos(rad), H - m - 330 * math.sin(rad)
        d.line([(x0, y0), (x1, y1)], fill=line, width=2)
    d.line([(cx, H - m), (cx, H - m - 330)], fill=line, width=2)
    d.ellipse([cx - 10, H - m - 10, cx + 10, H - m + 10], outline=dark, width=4)
    banner = Image.open(BANNER).convert("RGBA")
    banner = banner.crop(banner.getbbox())
    bw = 300
    banner = banner.resize((bw, int(banner.height * bw / banner.width)), Image.LANCZOS)
    img.alpha_composite(banner, (cx - bw // 2, H - m - 200))
    img.save(os.path.join(OUT, "katieca_geodreieck.png"))


# ---------------------------------------------------------------------------
# Angespitztes Holz: Maserung zur Spitze hin, unten gewellter Lackrand (6 Facetten)
def make_wood():
    rnd = random.Random(3)
    W, H = 512, 256
    img = Image.new("RGBA", (W, H), (236, 202, 152, 255))
    d = ImageDraw.Draw(img)
    for k in range(46):
        x0 = rnd.uniform(0, W)
        col = rnd.choice([(214, 172, 118), (200, 156, 102), (222, 186, 134), (190, 146, 96)])
        w = rnd.choice([2, 2, 3, 4])
        pts = []
        for y in range(H, -1, -8):
            pts.append((x0 + 6 * math.sin(y / 23.0 + k) + rnd.uniform(-1, 1), y))
        d.line(pts, fill=col, width=w)
    for k in range(10):
        cx = rnd.uniform(0, W)
        cy = rnd.uniform(60, H)
        r = rnd.uniform(20, 60)
        d.arc([cx - r, cy - r * 2.5, cx + r, cy + r * 2.5], 200, 340, fill=(196, 150, 98), width=2)
    paint = (40, 26, 60)
    poly = [(0, H)]
    for x in range(W + 1):
        f = (x / W * 6.0) % 1.0
        edge = abs(math.cos(math.pi * f))
        poly.append((x, H - (H * (0.10 + 0.22 * edge))))
    poly.append((W, H))
    d.polygon(poly, fill=paint)
    img = img.filter(ImageFilter.SMOOTH)
    img.save(os.path.join(OUT, "katieca_wood.png"))


# ---------------------------------------------------------------------------
# Frontscheibe: leicht violett getönt, halbdurchsichtig, mit Glanzstreifen
def make_glass():
    W, H = 256, 128
    img = Image.new("RGBA", (W, H), (200, 180, 255, 70))
    d = ImageDraw.Draw(img)
    for off, a in ((40, 120), (78, 70)):
        d.polygon([(off, H), (off + 26, H), (off + 26 + 60, 0), (off + 60, 0)], fill=(255, 255, 255, a))
    img = img.filter(ImageFilter.GaussianBlur(2))
    img.save(os.path.join(OUT, "katieca_glass.png"))


# Scheinwerferglas: rosa, mit Reflektor-Ringen, wird „unlit“ (leuchtend) dargestellt
def make_lamp():
    S = 128
    img = Image.new("RGBA", (S, S), (255, 150, 205, 255))
    d = ImageDraw.Draw(img)
    c = S / 2
    for r, col in ((62, (240, 120, 190)), (52, (255, 160, 215)), (40, (255, 185, 228)),
                   (28, (255, 210, 238)), (16, (255, 240, 250)), (8, (255, 255, 255))):
        d.ellipse([c - r, c - r, c + r, c + r], fill=col)
    for r in (58, 46, 34):
        d.ellipse([c - r, c - r, c + r, c + r], outline=(225, 105, 175), width=2)
    d.ellipse([c - 30, c - 34, c - 14, c - 22], fill=(255, 255, 255))      # Glanzpunkt
    img = img.filter(ImageFilter.SMOOTH)
    img.save(os.path.join(OUT, "katieca_lamp.png"))


# ---------------------------------------------------------------------------
# Blaupause auf dem Klemmbrett (Auswahlbildschirm): Kart-Skizze, Bemaßung, Schriftfeld
def make_plan():
    """Große Blaupause (A0-Format) mit Katieca-Kart in drei Ansichten, Bemaßung und Schriftfeld."""
    W, H = 1024, 724
    img = Image.new("RGBA", (W, H), (34, 72, 158, 255))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 24):
        d.line([(x, 0), (x, H)], fill=(58, 98, 182), width=1)
    for y in range(0, H, 24):
        d.line([(0, y), (W, y)], fill=(58, 98, 182), width=1)
    wl = (236, 244, 255)
    d.rectangle([14, 14, W - 15, H - 15], outline=wl, width=4)
    d.rectangle([26, 26, W - 27, H - 27], outline=wl, width=2)

    def kart_side(ox, oy, s):
        P = lambda x, y: (ox + x * s, oy + y * s)
        d.polygon([P(0, 60), P(250, 60), P(285, 42), P(205, 32), P(120, 32), P(102, 0), P(62, 0), P(48, 32), P(0, 36)],
                  outline=wl, width=3)
        for cx in (48, 214):
            d.ellipse([*P(cx - 26, 40), *P(cx + 26, 92)], outline=wl, width=3)
            d.ellipse([*P(cx - 9, 57), *P(cx + 9, 75)], outline=wl, width=2)
        d.polygon([P(250, 60), P(300, 56), P(250, 50)], outline=wl, width=2)
        d.line([P(-10, 0), P(40, 0)], fill=wl, width=3)                           # Spoiler
        d.line([P(0, 112), P(285, 112)], fill=wl, width=2)                       # Bemaßung
        for x in (0, 285):
            d.line([P(x, 104), P(x, 120)], fill=wl, width=2)

    def kart_top(ox, oy, s):
        P = lambda x, y: (ox + x * s, oy + y * s)
        d.rectangle([*P(0, 20), *P(250, 80)], outline=wl, width=3)
        d.polygon([P(250, 30), P(300, 50), P(250, 70)], outline=wl, width=3)
        for x in (48, 214):
            d.rectangle([*P(x - 24, 0), *P(x + 24, 14)], outline=wl, width=2)
            d.rectangle([*P(x - 24, 86), *P(x + 24, 100)], outline=wl, width=2)
        d.polygon([P(-20, 50), P(40, 15), P(40, 85)], outline=wl, width=2)       # Geodreieck

    kart_side(70, 90, 1.25)
    kart_top(70, 330, 1.25)
    # Vorderansicht: Rad, Nase, Lampen
    d.ellipse([560, 110, 640, 190], outline=wl, width=3)
    d.ellipse([760, 110, 840, 190], outline=wl, width=3)
    d.rectangle([630, 120, 770, 210], outline=wl, width=3)
    d.rectangle([665, 160, 735, 205], outline=wl, width=2)
    for x in range(672, 732, 10):
        d.line([(x, 162), (x, 203)], fill=wl, width=2)
    d.ellipse([612, 92, 652, 132], outline=wl, width=3)
    d.ellipse([748, 92, 788, 132], outline=wl, width=3)
    # Detailkreis
    d.ellipse([600, 300, 760, 460], outline=wl, width=2)
    d.line([(680, 300), (680, 460)], fill=wl, width=1)
    d.line([(600, 380), (760, 380)], fill=wl, width=1)
    for a in range(0, 360, 72):
        r = math.radians(a)
        d.line([(680, 380), (680 + 70 * math.cos(r), 380 + 70 * math.sin(r))], fill=wl, width=3)
    # Schriftfeld mit KatieCAD-Logo
    d.rectangle([W - 330, H - 140, W - 30, H - 30], outline=wl, width=3)
    d.line([(W - 330, H - 85), (W - 30, H - 85)], fill=wl, width=2)
    d.line([(W - 180, H - 85), (W - 180, H - 30)], fill=wl, width=2)
    banner = Image.open(BANNER).convert("RGBA")
    banner = banner.crop(banner.getbbox())
    bw = 240
    banner = banner.resize((bw, int(banner.height * bw / banner.width)), Image.LANCZOS)
    img.alpha_composite(banner, (W - 180 - bw // 2, H - 113 - banner.height // 2))
    try:
        font = ImageFont.load_default(size=26)
    except TypeError:
        font = ImageFont.load_default()
    d.text((W - 318, H - 72), "KATIECA", fill=wl, font=font)
    d.text((W - 168, H - 72), "A0  1:10", fill=wl, font=font)
    # handschriftliche Notizen in Lavendel (wird gerade geschrieben)
    lav = (205, 165, 255)
    for row, (x0, y0, n) in enumerate(((560, 520, 30), (560, 552, 24), (560, 584, 16))):
        pts = [(x0 + i * 7, y0 + 7 * math.sin(i * 1.1 + row)) for i in range(n)]
        d.line(pts, fill=lav, width=4)
    d.ellipse([500, 270, 860, 480], outline=lav, width=4)                  # Kringel um das Detail
    img = img.rotate(90, expand=True)                                        # Blatt hochkant
    img.save(os.path.join(OUT, "katieca_plan.png"))


# ---------------------------------------------------------------------------
def make_shadow():
    S = 512
    a = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(a)
    d.rounded_rectangle([130, 45, 382, 460], radius=70, fill=130)
    a = a.filter(ImageFilter.GaussianBlur(22))
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.putalpha(a)
    img.save(os.path.join(OUT, "katieca_shadow.png"))


def make_icons(raw):
    """raw: Bild mit transparentem Hintergrund (Porträt)."""
    im = Image.open(raw).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(im, ((side - im.width) // 2, (side - im.height) // 2))
    sq.resize((128, 128), Image.LANCZOS).save(os.path.join(OUT, "katieca_icon.png"))
    # Minimap: runder lavendelfarbener Rahmen
    m = sq.resize((112, 112), Image.LANCZOS)
    mm = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    dd = ImageDraw.Draw(mm)
    dd.ellipse([2, 2, 125, 125], fill=(36, 24, 52, 255), outline=(185, 128, 248, 255), width=6)
    mask = Image.new("L", (128, 128), 0)
    ImageDraw.Draw(mask).ellipse([8, 8, 119, 119], fill=255)
    inner = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    inner.alpha_composite(m, (8, 8))
    inner.putalpha(Image.composite(inner.getchannel("A"), Image.new("L", (128, 128), 0), mask))
    mm.alpha_composite(inner)
    mm.save(os.path.join(OUT, "katieca_map_icon.png"))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "icons":
        make_icons(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HIER, "assets", "katieca_portrait.png"))
        raise SystemExit
    make_shadow()
    make_palette()
    make_face()
    make_banner_plate()
    make_geodreieck()
    make_wood()
    make_lamp()
    make_plan()
    print("Texturen geschrieben nach", OUT)
