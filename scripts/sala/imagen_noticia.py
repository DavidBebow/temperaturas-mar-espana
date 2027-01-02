#!/usr/bin/env python3
"""Imagen destacada de las noticias (rediseño del 20-12-2026, línea «escena ilustrada» elegida por David).

1600 × 900 (16:9, lo que pide Google Discover), JPEG de como mucho 100 KB. Un paisaje plano por capas según el
asunto de la noticia (riada, incendio, tormenta, hielo, sequía, embalse, mar, bosque, ciudad con calor u horizonte),
con el título arriba a la izquierda. La escena se elige por las palabras del título; la etiqueta, por el tema.
Sin grano ni texturas: el ruido es lo que hacía pesar 300 KB a la imagen anterior (disco con grano, calidad 90).
Poppins (OFL) en scripts/sala/fuentes/. Solo necesita Pillow y numpy. Nunca se usa la foto del medio.
"""
from __future__ import annotations

import io
import math
import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

FUENTES = Path(__file__).resolve().parent / "fuentes"
W, H, S = 1600, 900, 2
TINTA = (26, 21, 18)
CREMA = (255, 250, 240)
PESO_MAX = 100_000          # bytes: se baja la calidad hasta caber
CALIDADES = (84, 80, 76, 72, 68, 62)

T = {   # etiqueta y color por tema (el tema lo fija el tipo de noticia o el título, como hasta ahora)
    "calor": dict(rotulo="Calor", acento=(196, 50, 16), escena="ciudad"),
    "lluvia": dict(rotulo="Lluvia", acento=(28, 92, 190), escena="tormenta"),
    "agua": dict(rotulo="Agua y embalses", acento=(12, 120, 112), escena="embalse"),
    "fauna": dict(rotulo="Fauna y clima", acento=(30, 112, 66), escena="bosque"),
    "planeta": dict(rotulo="El clima en el mundo", acento=(78, 70, 190), escena="horizonte"),
    "mar": dict(rotulo="Mar", acento=(16, 96, 160), escena="mar"),
}


def _f(peso, tam):
    return ImageFont.truetype(str(FUENTES / f"Poppins-{peso}.ttf"), tam)


def _lineas(d, texto, fuente, ancho):
    out, cur = [], ""
    for p in texto.split():
        pr = (cur + " " + p).strip()
        if d.textlength(pr, font=fuente) <= ancho or not cur:
            cur = pr
        else:
            out.append(cur)
            cur = p
    return out + ([cur] if cur else [])


# ------------------------------------------------------------------ lienzo: formas planas con borde suave (se dibuja al doble)
class Lienzo:
    def __init__(self):
        self.img = Image.new("RGB", (W * S, H * S), (250, 244, 234))
        self.d = ImageDraw.Draw(self.img)

    def cielo(self, paradas):
        ys = np.linspace(0, 1, H * S)
        col = np.stack([np.interp(ys, [p for p, _ in paradas], [c[i] for _, c in paradas]) for i in range(3)], 1)
        self.img.paste(Image.fromarray(col.astype(np.uint8)[:, None, :]).resize((W * S, H * S)))
        self.d = ImageDraw.Draw(self.img)

    def _forma(self, caja, pintar, col, a, recorte):
        """Pinta una forma con transparencia o recortada, trabajando solo en su caja."""
        x0, y0 = max(0, int(caja[0] * S) - 2), max(0, int(caja[1] * S) - 2)
        x1, y1 = min(W * S, int(caja[2] * S) + 3), min(H * S, int(caja[3] * S) + 3)
        if x1 <= x0 or y1 <= y0:
            return
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        pintar(ImageDraw.Draw(m), x0, y0, int(255 * a))
        if recorte is not None:
            m = ImageChops.multiply(m, recorte.crop((x0, y0, x1, y1)))
        self.img.paste(tuple(int(v) for v in col), (x0, y0), m)

    def poli(self, pts, col, a=1.0, recorte=None):
        if a >= 1 and recorte is None:
            self.d.polygon([(x * S, y * S) for x, y in pts], fill=tuple(int(v) for v in col))
            return
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self._forma((min(xs), min(ys), max(xs), max(ys)),
                    lambda d, ox, oy, f: d.polygon([(x * S - ox, y * S - oy) for x, y in pts], fill=f), col, a, recorte)

    def circ(self, x, y, r, col, a=1.0, recorte=None):
        if a >= 1 and recorte is None:
            self.d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=tuple(int(v) for v in col))
            return
        self._forma((x - r, y - r, x + r, y + r),
                    lambda d, ox, oy, f: d.ellipse(((x - r) * S - ox, (y - r) * S - oy, (x + r) * S - ox, (y + r) * S - oy), fill=f), col, a, recorte)

    def rect(self, x0, y0, x1, y1, col, a=1.0, recorte=None, radio=0):
        if a >= 1 and recorte is None:
            self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=radio * S, fill=tuple(int(v) for v in col))
            return
        self._forma((x0, y0, x1, y1),
                    lambda d, ox, oy, f: d.rounded_rectangle((x0 * S - ox, y0 * S - oy, x1 * S - ox, y1 * S - oy), radius=radio * S, fill=f), col, a, recorte)

    def linea(self, pts, col, ancho, a=1.0):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        g = ancho * S

        def pintar(d, ox, oy, f):
            q = [(x * S - ox, y * S - oy) for x, y in pts]
            d.line(q, fill=f, width=max(1, int(round(g))), joint="curve")
            for x, y in (q[0], q[-1]):
                d.ellipse((x - g / 2, y - g / 2, x + g / 2, y + g / 2), fill=f)
        self._forma((min(xs) - ancho, min(ys) - ancho, max(xs) + ancho, max(ys) + ancho), pintar, col, a, None)

    def mascara(self, pts=None, circulo=None):
        m = Image.new("L", (W * S, H * S), 0)
        d = ImageDraw.Draw(m)
        if pts:
            d.polygon([(x * S, y * S) for x, y in pts], fill=255)
        if circulo:
            x, y, r = circulo
            d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=255)
        return m

    def circ_degradado(self, x, y, r, paradas):
        n = int(2 * r * S)
        ys = np.linspace(0, 1, n)
        col = np.stack([np.interp(ys, [p for p, _ in paradas], [c[i] for _, c in paradas]) for i in range(3)], 1)
        g = Image.fromarray(col.astype(np.uint8)[:, None, :]).resize((n, n))
        m = Image.new("L", (n, n), 0)
        ImageDraw.Draw(m).ellipse((0, 0, n - 1, n - 1), fill=255)
        self.img.paste(g, (int((x - r) * S), int((y - r) * S)), m)

    def fin(self):
        return self.img.resize((W, H), Image.LANCZOS)


def _ola(y, amp, largo, fase, x0=0, x1=W, paso=8):
    pts, x = [], x0
    while x <= x1 + paso:
        pts.append((x, y + amp * math.sin(x / largo + fase) + 0.35 * amp * math.sin(x / (largo * 0.43) + 2 * fase)))
        x += paso
    return pts


def _agua(L, bandas, amp=13, largo=74, cresta=0.55):
    """Bandas de agua: [(y, color, fase)], de la más lejana a la más cercana."""
    for y, col, fase in bandas:
        o = _ola(y, amp, largo, fase)
        L.poli(o + [(W + 8, H), (0, H)], col)
        if cresta:
            L.linea(o, (255, 255, 255), 2.6, cresta)


def _loma(L, f, col, x0=0, x1=W, paso=8):
    pts, x = [], x0
    while x <= x1 + paso:
        pts.append((x, f(x)))
        x += paso
    L.poli(pts + [(x1 + 8, H), (x0, H)], col)
    return pts


def _sol(L, x, y, r, col=(255, 250, 240), halos=((1.67, 0.16), (1.33, 0.22))):
    for k, a in halos:
        L.circ(x, y, r * k, (255, 250, 238), a)
    L.circ(x, y, r, col)


def _sube(x, x0=150, ancho=950):
    """0 a la izquierda (donde va el título) y 1 a la derecha: el paisaje crece hacia la derecha."""
    u = min(1.0, max(0.0, (x - x0) / ancho))
    return u * u * (3 - 2 * u)


def _abeto(L, x, y, h, col):
    for k in range(3):
        w = h * (0.22 + 0.11 * k)
        y0 = y - h + k * h * 0.26
        L.poli([(x, y0), (x + w, y0 + h * 0.46), (x - w, y0 + h * 0.46)], col)
    L.rect(x - h * 0.035, y - h * 0.1, x + h * 0.035, y + 6, col)


def _ave(L, x, y, s, col=(30, 54, 40)):
    def bez(p0, p1, p2, p3, n=10):
        return [tuple((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * p1[i] + 3 * (1 - t) * t * t * p2[i] + t ** 3 * p3[i] for i in (0, 1))
                for t in (k / n for k in range(n + 1))]
    pts = bez((x - s, y - s * 0.15), (x - s * 0.6, y - s * 0.6), (x - s * 0.2, y - s * 0.35), (x, y))
    pts += bez((x, y), (x + s * 0.2, y - s * 0.4), (x + s * 0.65, y - s * 0.7), (x + s * 1.05, y - s * 0.3))[1:]
    L.linea(pts, col, max(2.2, s * 0.12))


def _nube(L, x, y, s, col, a=1.0):
    for dx, dy, r in ((0, 0, 1.0), (1.1, -0.35, 1.3), (2.4, -0.1, 1.1), (3.4, 0.15, 0.8)):
        L.circ(x + dx * s, y + dy * s, r * s, col, a)
    L.rect(x - s * 0.2, y, x + 3.6 * s, y + s, col, a, radio=s * 0.5)


# ------------------------------------------------------------------ escenas
def _cordillera(L, picos, col, sombra, nieve=None, alto_nieve=70):
    """Sierra de aristas rectas con una cara en sombra y, si se pide, nieve en las cumbres."""
    contorno = [(picos[0][0], H)] + list(picos) + [(picos[-1][0], H)]
    L.poli(contorno, col)
    rec = L.mascara(contorno)
    cumbres = [i for i in range(1, len(picos) - 1) if picos[i][1] < picos[i - 1][1] and picos[i][1] < picos[i + 1][1]]
    for i in cumbres:
        (px, py), (vx, vy) = picos[i], picos[i + 1]
        L.poli([(px, py), (px + 26, py + 80), (px - 6, py + 150), (px + 34, py + 240), (px + 4, py + 330), (px + 40, H), (vx + 60, H), (vx, vy)], sombra, recorte=rec)
    if nieve:
        for i in cumbres:
            (lx, ly), (px, py), (vx, vy) = picos[i - 1], picos[i], picos[i + 1]
            t = alto_nieve / max(60, min(ly, vy) - py) * (1.5 if py < 330 else 1.0)
            izq = (px + (lx - px) * t, py + (ly - py) * t)
            der = (px + (vx - px) * t, py + (vy - py) * t)
            z = [izq, (px, py), der]
            for k in range(1, 6):
                u = k / 6
                z.append((der[0] + (izq[0] - der[0]) * u, der[1] + (izq[1] - der[1]) * u + (34 if k % 2 else -22) * (0.5 + 0.5 * t)))
            L.poli(z, nieve)
            cara = L.mascara([(px, py), (px + 26, py + 80), (px - 6, py + 150), (px + 34, py + 240), (vx + 300, py + 240), (vx + 300, py)])
            L.poli(z, (226, 220, 232), recorte=cara)


def escena_riada(L, rng, n):
    L.cielo([(0, (252, 240, 222)), (0.55, (250, 214, 184)), (1, (236, 170, 160))])
    _sol(L, 1190, 330, 150)
    _cordillera(L, [(560, 900), (700, 640), (790, 700), (960, 430), (1060, 520), (1180, 400), (1320, 560), (1450, 380), (1600, 520), (1700, 900)],
                (222, 176, 186), (206, 158, 176))
    _cordillera(L, [(760, 900), (900, 620), (1010, 500), (1090, 590), (1280, 250), (1420, 470), (1500, 400), (1640, 560), (1700, 900)],
                (146, 124, 176), (116, 98, 156), nieve=(255, 250, 246))
    _cordillera(L, [(380, 900), (560, 730), (680, 780), (860, 610), (980, 720), (1130, 640), (1260, 760), (1420, 600), (1600, 700), (1700, 900)],
                (74, 66, 128), (56, 50, 108))
    _agua(L, [(742, (52, 108, 178), 0.4), (792, (34, 82, 152), 1.9), (846, (22, 56, 118), 3.1)])


def escena_bosque(L, rng, n):
    L.cielo([(0, (246, 244, 222)), (0.6, (226, 238, 196)), (1, (190, 222, 170))])
    _sol(L, 1250, 300, 130, (255, 252, 226), ((1.77, 0.22), (1.38, 0.3)))
    for y, amp, largo, fase, col, copa, r in ((600, 22, 210, 0.3, (168, 208, 140), (150, 196, 128), 36),
                                              (668, 26, 170, 1.7, (104, 176, 104), (84, 160, 94), 48),
                                              (744, 22, 230, 2.6, (46, 132, 82), (36, 116, 74), 62)):
        def yy(x, y=y, amp=amp, largo=largo, fase=fase):
            return y + 190 * (1 - _sube(x)) + amp * math.sin(x / largo + fase)
        x = -20
        while x < W + 60:
            rr = r * rng.uniform(0.75, 1.25)
            cx, cy = x, yy(x) + rr * 0.5 - rr * 0.6
            L.circ(cx, cy, rr, copa)
            L.circ(cx + rr * 0.55, cy + rr * 0.25, rr, (0, 30, 20), 0.16, recorte=None if rr < 1 else _recorte_circ(L, cx, cy, rr))
            x += rr * rng.uniform(1.1, 1.9)
        _loma(L, yy, col)
    _loma(L, lambda x: 858 - 0.03 * x + 10 * math.sin(x / 190 + 1), (16, 70, 52))
    for x in (990, 1075, 1150, 1262, 1340, 1432, 1505, 1570):
        _abeto(L, x, 858 - 0.03 * x + 14, rng.uniform(120, 210), (16, 70, 52))
    for x, y, s in ((930, 250, 30), (1000, 205, 22), (1030, 290, 18), (1085, 170, 26), (1440, 170, 20), (1490, 215, 15)):
        _ave(L, x, y, s)


def _recorte_circ(L, x, y, r):
    """Máscara de un círculo, solo del tamaño que hace falta (se devuelve a tamaño de lienzo perezoso)."""
    class _M:   # imita Image.crop sobre una máscara completa sin crearla entera
        def crop(self, caja):
            x0, y0, x1, y1 = caja
            m = Image.new("L", (x1 - x0, y1 - y0), 0)
            ImageDraw.Draw(m).ellipse(((x - r) * S - x0, (y - r) * S - y0, (x + r) * S - x0, (y + r) * S - y0), fill=255)
            return m
    return _M()


def escena_ciudad(L, rng, n):
    L.cielo([(0, (255, 236, 196)), (0.5, (255, 196, 120)), (1, (246, 132, 70))])
    cx, cy, r = 1180, 420, 300
    for k, a in ((r + 170, 0.10), (r + 110, 0.13), (r + 55, 0.17)):
        L.circ(cx, cy, k, (255, 247, 220), a)
    L.circ_degradado(cx, cy, r, [(0, (255, 238, 170)), (0.55, (255, 150, 60)), (1, (222, 70, 28))])
    rec = _recorte_circ(L, cx, cy, r)
    y, k = cy + 10, 0
    while y < cy + r:                                   # el sol cortado en franjas: el aire que tiembla
        g = 7 + k * 5.5
        L.rect(cx - r, y, cx + r, y + g, (252, 170, 100), recorte=rec)
        y += g + max(40 - k * 4, 16)
        k += 1
    for base, col, alt in ((716, (206, 86, 44), (60, 200)), (772, (150, 46, 30), (40, 150))):
        x = -10
        while x < W:
            w = rng.uniform(46, 110)
            h = rng.uniform(*alt) * (0.12 + 0.88 * min(1, max(0, (x - 250) / 700)) ** 1.2)
            L.rect(x, base - h, x + w + 1, H, col)
            if rng.uniform() < 0.3:
                L.rect(x + w * 0.42, base - h - min(34, h * 0.4), x + w * 0.42 + 5, base - h + 2, col)
            x += w
    _loma(L, lambda x: 842 - 0.045 * x + 8 * math.sin(x / 230), (92, 22, 20))


def escena_horizonte(L, rng, n):
    L.cielo([(0, (252, 240, 222)), (0.55, (250, 214, 184)), (1, (236, 170, 160))])
    _sol(L, 1190, 350, 150)
    _nube(L, 1010, 215, 30, (255, 250, 240), 0.75)
    _nube(L, 1390, 150, 24, (255, 250, 240), 0.6)
    capas = ((560, 30, 260, 0.6, (226, 182, 190)), (622, 26, 200, 2.0, (184, 150, 186)), (690, 24, 240, 3.4, (128, 108, 168)),
             (760, 20, 210, 1.1, (82, 72, 134)), (836, 12, 260, 2.5, (46, 42, 98)))
    for i, (y, amp, largo, fase, col) in enumerate(capas):
        def yy(x, y=y, amp=amp, largo=largo, fase=fase, i=i):
            return y + (200 - 34 * i) * (1 - _sube(x)) * (1 if i < 4 else 0.25) + amp * math.sin(x / largo + fase)
        if i == 3:                                     # tres aerogeneradores sobre la tercera loma
            for x, h in ((1250, 170), (1385, 210), (1500, 150)):
                b = capas[2][0] + capas[2][1] * math.sin(x / capas[2][2] + capas[2][3]) + (200 - 68) * (1 - _sube(x)) + 10
                L.poli([(x - 4, b), (x + 4, b), (x + 2, b - h), (x - 2, b - h)], (255, 250, 244))
                for k in range(3):
                    an = math.radians(-90 + 120 * k + 18 * (x % 7))
                    L.linea([(x, b - h), (x + h * 0.42 * math.cos(an), b - h + h * 0.42 * math.sin(an))], (255, 250, 244), 5)
                L.circ(x, b - h, 6, (255, 250, 244))
        _loma(L, yy, col)


def escena_mar(L, rng, n):
    L.cielo([(0, (238, 246, 240)), (0.42, (252, 230, 200)), (0.72, (250, 192, 150)), (1, (250, 192, 150))])
    _sol(L, 1210, 560, 140, (255, 246, 224))
    L.poli([(1020, 650), (1100, 618), (1190, 604), (1290, 628), (1350, 650)], (206, 170, 180))
    L.poli([(1260, 650), (1330, 592), (1420, 572), (1490, 536), (1560, 548), (1600, 520), (1600, 650)], (150, 130, 172))
    L.rect(0, 640, W, H, (72, 152, 176))
    for k in range(7):                                  # el reflejo del sol
        w = 150 - k * 17
        L.rect(1210 - w, 650 + k * 15, 1210 + w, 656 + k * 15, (255, 240, 214), 0.75, radio=3)
    if re.search(r"barco|buque|navier|naval|carguero|flota|puerto|petroler", n):
        x, y = 880, 668
        for i, (dx, r) in enumerate(((0, 14), (20, 19), (48, 24), (84, 30))):      # humo de la chimenea
            L.circ(x + 62 + dx, y - 108 - i * 24, r, (120, 110, 130), 0.5)
        L.poli([(x, y - 30), (x + 330, y - 30), (x + 300, y + 8), (x + 22, y + 8)], (34, 40, 86))
        L.rect(x + 34, y - 74, x + 92, y - 30, (250, 244, 236))
        L.rect(x + 54, y - 100, x + 72, y - 74, (206, 70, 40))
        for i, col in enumerate(((214, 84, 44), (236, 170, 70), (40, 140, 150), (214, 84, 44), (60, 100, 170), (236, 170, 70))):
            L.rect(x + 108 + i * 34, y - 52 - (14 if i % 2 else 0), x + 138 + i * 34, y - 30, col)
    else:
        for x, y, s in ((880, 380, 26), (950, 330, 20), (1010, 410, 16)):
            _ave(L, x, y, s, (60, 70, 110))
    _agua(L, [(692, (48, 124, 162), 0.4), (742, (32, 98, 148), 1.9), (798, (20, 72, 126), 3.1), (852, (14, 50, 102), 0.9)], amp=11)


def escena_incendio(L, rng, n):
    L.cielo([(0, (255, 240, 206)), (0.5, (255, 200, 126)), (0.8, (246, 130, 66)), (1, (206, 66, 38))])
    _sol(L, 1150, 300, 105, (255, 226, 170), ((1.6, 0.18), (1.3, 0.24)))
    for t in np.linspace(0, 1, 16):                     # la columna de humo, que se abre hacia arriba
        x = 1230 + 330 * t + rng.uniform(-26, 26)
        y = 610 - 500 * t ** 0.85 + rng.uniform(-18, 18)
        r = 58 + 130 * t
        L.circ(x + r * 0.5, y + r * 0.2, r, (120, 84, 84), 0.5)
        L.circ(x, y, r * 0.86, (172, 132, 122), 0.55)

    def cresta(x):
        return 640 + 170 * (1 - _sube(x)) + 18 * math.sin(x / 150 + 0.7)
    x = 820
    while x < W + 40:                                   # llamas tras la cresta
        h, w = rng.uniform(70, 170), rng.uniform(30, 52)
        y = cresta(x) + 16
        for esc, col in ((1.0, (250, 120, 30)), (0.62, (255, 190, 70)), (0.3, (255, 236, 150))):
            hh, ww = h * esc, w * esc
            L.poli([(x - ww, y), (x - ww * 0.75, y - hh * 0.45), (x - ww * 0.1, y - hh), (x + ww * 0.25, y - hh * 0.6), (x + ww * 0.75, y - hh * 0.72), (x + ww, y)], col)
        x += w * rng.uniform(1.0, 1.7)
    _loma(L, cresta, (150, 40, 26))

    def media(x):
        return 730 + 110 * (1 - _sube(x)) + 14 * math.sin(x / 210 + 2)
    for x in np.arange(700, W + 40, 46):
        _abeto(L, x + rng.uniform(-10, 10), media(x) + 12, rng.uniform(70, 130), (98, 24, 22))
    _loma(L, media, (98, 24, 22))
    _loma(L, lambda x: 846 - 0.02 * x + 8 * math.sin(x / 260), (52, 12, 16))
    for x, h in ((1010, 150), (1100, 230), (1215, 180), (1330, 260), (1455, 200), (1550, 240)):
        _abeto(L, x, 846 - 0.02 * x + 10, h, (52, 12, 16))
    for _ in range(26):                                 # pavesas
        L.circ(rng.uniform(900, 1580), rng.uniform(300, 620), rng.uniform(2.2, 4.6), (255, 214, 110), 0.85)


def escena_tormenta(L, rng, n):
    L.cielo([(0, (238, 242, 248)), (0.6, (204, 214, 232)), (1, (160, 176, 208))])
    for dx, dy, col in ((-46, -30, (150, 160, 196)), (0, 0, (60, 68, 112))):         # nubarrón en dos capas
        for x, y, r in ((1040, 262, 92), (1160, 212, 132), (1322, 176, 156), (1480, 206, 142), (1600, 250, 124)):
            L.circ(x + dx, y + dy, r, col)
        L.rect(960 + dx, 250 + dy, W + 60, 352 + dy, col, radio=50)
    for _ in range(64):                                 # la lluvia
        x, y = rng.uniform(980, 1640), rng.uniform(372, 640)
        lon = rng.uniform(38, 84)
        L.linea([(x, y), (x - 0.34 * lon, y + lon)], (70, 92, 150), 3.6, rng.uniform(0.45, 0.85))
    L.poli([(1318, 350), (1240, 478), (1288, 478), (1226, 610), (1350, 448), (1298, 448), (1366, 350)], (255, 216, 96))
    _agua(L, [(672, (72, 98, 150), 0.4), (724, (52, 76, 128), 1.9), (782, (34, 54, 102), 3.1), (844, (20, 34, 76), 0.9)], amp=20, largo=92, cresta=0.5)


def escena_embalse(L, rng, n):
    L.cielo([(0, (240, 246, 236)), (0.6, (218, 238, 226)), (1, (188, 224, 214))])
    _sol(L, 1130, 250, 110, (255, 252, 232), ((1.7, 0.2), (1.35, 0.28)))
    _loma(L, lambda x: 520 + 150 * (1 - _sube(x)) + 26 * math.sin(x / 170 + 0.4), (164, 204, 184))
    # la presa, de frente, entre dos laderas: muro de hormigón con contrafuertes y compuertas
    L.rect(880, 536, 1500, 800, (234, 228, 214))
    L.rect(880, 536, 1500, 556, (206, 198, 182))
    for k in range(9):
        x = 930 + k * 64
        L.poli([(x, 556), (x + 14, 556), (x + 24, 800), (x - 10, 800)], (214, 206, 192))
    for k in range(4):
        x = 1078 + k * 64 * 1.5
        L.rect(x, 580, x + 34, 632, (70, 96, 104), radio=4)
    L.rect(880, 690, 1500, 800, (198, 184, 162))                                       # la marca del agua que hubo
    izq = _loma(L, lambda x: 790 - 270 * math.exp(-((x - 850) / 190) ** 2) + 10 * math.sin(x / 90), (88, 164, 132), x1=1100)
    _loma(L, lambda x: 770 - 420 * _sube(x, 1330, 300) + 12 * math.sin(x / 110 + 1.2), (60, 140, 116), x0=1300)
    for x in (1440, 1492, 1546, 1592):
        _abeto(L, x, 770 - 420 * _sube(x, 1330, 300) + 26, rng.uniform(84, 124), (36, 104, 88))
    for x in (770, 836, 905):
        _abeto(L, x, 790 - 270 * math.exp(-((x - 850) / 190) ** 2) + 22, rng.uniform(64, 92), (52, 124, 100))
    _agua(L, [(748, (44, 150, 152), 0.4), (790, (26, 122, 132), 1.9), (836, (14, 94, 110), 3.1), (876, (8, 68, 88), 0.9)], amp=8, largo=88, cresta=0.5)


def escena_hielo(L, rng, n):
    L.cielo([(0, (242, 247, 250)), (0.6, (216, 234, 246)), (1, (188, 216, 238))])
    _sol(L, 1220, 280, 120, (255, 251, 238), ((1.7, 0.3), (1.35, 0.4)))
    L.poli([(620, 650), (700, 618), (860, 606), (980, 622), (1100, 600), (1300, 612), (1460, 596), (W, 606), (W, 650)], (226, 240, 250))
    L.poli([(980, 622), (1100, 600), (1130, 650), (1000, 650)], (198, 220, 240))
    L.poli([(1460, 596), (W, 606), (W, 650), (1490, 650)], (198, 220, 240))
    L.rect(0, 640, W, H, (64, 134, 174))

    def tempano(pts, base, sombras):
        L.poli([(x, 2 * base - y) for x, y in pts], (150, 200, 226), 0.55)          # el reflejo
        L.poli(pts, (250, 252, 255))
        rec = L.mascara(pts)
        for s in sombras:
            L.poli(s, (190, 216, 238), recorte=rec)
    tempano([(1010, 672), (1056, 540), (1124, 574), (1206, 404), (1296, 474), (1356, 372), (1452, 520), (1522, 498), (1572, 672)], 672,
            [[(1206, 404), (1236, 480), (1210, 560), (1250, 672), (1340, 672), (1296, 474)],
             [(1356, 372), (1388, 470), (1366, 560), (1400, 672), (1572, 672), (1522, 498), (1452, 520)],
             [(1056, 540), (1080, 600), (1066, 672), (1150, 672), (1124, 574)]])
    tempano([(690, 700), (724, 640), (770, 662), (820, 626), (872, 700)], 700, [[(820, 626), (836, 662), (826, 700), (872, 700)]])
    _agua(L, [(716, (40, 104, 152), 1.9), (772, (24, 78, 128), 3.1), (836, (12, 54, 100), 0.9)], amp=9, largo=96, cresta=0.5)


def escena_sequia(L, rng, n):
    L.cielo([(0, (255, 244, 214)), (0.6, (255, 222, 160)), (1, (246, 186, 110))])
    _sol(L, 1180, 330, 170, (255, 247, 218), ((1.55, 0.2), (1.27, 0.28)))
    _loma(L, lambda x: 590 + 150 * (1 - _sube(x)) + 30 * math.sin(x / 230 + 0.5), (236, 176, 104))
    _loma(L, lambda x: 660 + 110 * (1 - _sube(x)) + 22 * math.sin(x / 170 + 2.4), (212, 142, 78))
    L.poli([(0, 772), (W, 720), (W, H), (0, H)], (156, 88, 48))
    filas = 6                                            # tierra cuarteada: una malla irregular en perspectiva
    malla = []
    for j in range(filas + 1):
        v = (j / filas) ** 1.7
        cols = 9 + j * 2
        fila = []
        for i in range(cols + 1):
            x = -60 + (W + 120) * i / cols + rng.uniform(-0.3, 0.3) * (W / cols)
            y = (772 - 52 * x / W) + (H + 30 - 772) * v + rng.uniform(-0.25, 0.25) * 30 * (0.4 + v)
            fila.append((x, y))
        malla.append(fila)
    for j, fila in enumerate(malla):
        if j:
            L.linea(fila, (98, 48, 28), 2 + 2.4 * j / filas)
        if j < filas:
            sig = malla[j + 1]
            for i, p in enumerate(fila):
                q = sig[min(len(sig) - 1, int(round(i * (len(sig) - 1) / (len(fila) - 1))))]
                L.linea([p, ((p[0] + q[0]) / 2 + rng.uniform(-14, 14), (p[1] + q[1]) / 2), q], (98, 48, 28), 2 + 2.4 * j / filas)
    tx, ty, col = 1400, 760, (84, 42, 30)               # un árbol seco
    L.poli([(tx - 16, ty), (tx + 16, ty), (tx + 7, ty - 250), (tx - 7, ty - 250)], col)
    for y0, dx, dy, g in ((120, -120, -110, 9), (160, 130, -120, 9), (210, -80, -120, 7), (236, 96, -100, 6), (250, -10, -100, 6)):
        fin = (tx + dx, ty - y0 + dy)
        L.linea([(tx, ty - y0), (tx + dx * 0.55, ty - y0 + dy * 0.45), fin], col, g)
        L.linea([(tx + dx * 0.55, ty - y0 + dy * 0.45), (tx + dx * 0.62, ty - y0 + dy * 1.05)], col, g * 0.6)


# 22-12 (David): «me gustaría que estuviesen más relacionadas con cada tema… sale un sol con aves volando, parece una
# imagen alegre cuando en verdad es muy triste». Tres escenas más, sin sol amable: vertido de petróleo, mina y planeta.
def _arao(L, x, y, s, col=(24, 22, 26)):
    """Un ave marina posada, de pie y encogida (silueta de arao): cuerpo, cabeza gacha, pico y patas."""
    L.poli([(x - s * 0.30, y), (x - s * 0.36, y - s * 0.75), (x - s * 0.20, y - s * 1.30), (x + s * 0.10, y - s * 1.36),
            (x + s * 0.30, y - s * 0.95), (x + s * 0.34, y - s * 0.30), (x + s * 0.20, y)], col)
    L.circ(x + s * 0.10, y - s * 1.42, s * 0.25, col)
    L.poli([(x + s * 0.28, y - s * 1.46), (x + s * 0.72, y - s * 1.20), (x + s * 0.26, y - s * 1.30)], col)     # pico, hacia abajo
    L.poli([(x - s * 0.34, y - s * 0.70), (x - s * 0.62, y - s * 0.05), (x - s * 0.28, y - s * 0.20)], col)     # ala caída
    L.rect(x - s * 0.12, y - 2, x - s * 0.04, y + s * 0.16, col)
    L.rect(x + s * 0.08, y - 2, x + s * 0.16, y + s * 0.16, col)


def escena_vertido(L, rng, n):
    L.cielo([(0, (236, 238, 236)), (0.40, (222, 224, 222)), (0.70, (196, 198, 200)), (1, (196, 198, 200))])
    for x, y, s, a in ((930, 250, 46, 0.55), (1180, 170, 62, 0.6), (1400, 300, 50, 0.5)):                 # cielo cerrado, sin sol
        _nube(L, x, y, s, (168, 170, 176), a)
    L.poli([(1180, 650), (1290, 600), (1400, 584), (1500, 556), (1600, 566), (1600, 650)], (132, 136, 146))   # cabo lejano
    L.rect(0, 640, W, H, (96, 124, 134))
    x, y = 930, 676                                                                                           # el carguero, hundiéndose de popa
    L.poli([(x, y + 30), (x + 250, y - 122), (x + 292, y - 96), (x + 120, y + 30)], (70, 44, 40))
    L.poli([(x + 250, y - 122), (x + 292, y - 96), (x + 272, y - 84), (x + 232, y - 110)], (150, 60, 44))
    L.poli([(x + 96, y - 20), (x + 150, y - 54), (x + 176, y - 22), (x + 128, y + 8)], (210, 204, 196))        # el puente
    L.poli([(x + 150, y - 54), (x + 168, y - 96), (x + 186, y - 86), (x + 172, y - 44)], (120, 50, 40))        # la chimenea
    _agua(L, [(690, (78, 106, 118), 0.4), (742, (58, 84, 98), 1.9)], amp=10, cresta=0.35)
    for cx, cy, rx, ry in ((1030, 762, 250, 34), (1290, 800, 230, 30), (840, 812, 170, 22), (1160, 848, 300, 30)):   # la mancha
        pts = [(cx + rx * math.cos(t) * (1 + 0.16 * math.sin(3 * t + cx)), cy + ry * math.sin(t) * (1 + 0.2 * math.cos(2 * t + cy)))
               for t in (k * math.tau / 40 for k in range(40))]
        L.poli([(a + 5, b + 5) for a, b in pts], (150, 120, 160), 0.55)                                        # irisación del borde
        L.poli([(a - 4, b - 3) for a, b in pts], (190, 160, 90), 0.45)
        L.poli(pts, (20, 18, 22))
    _agua(L, [(872, (34, 52, 66), 3.1)], amp=9, cresta=0.25)
    L.poli([(1330, H), (1350, 800), (1420, 770), (1500, 778), (1560, 760), (1600, 772), (1600, H)], (54, 50, 56))   # la roca
    L.poli([(1350, 800), (1420, 770), (1500, 778), (1470, 800), (1400, 812)], (84, 78, 86))
    _arao(L, 1470, 772, 74)
    for dx, dy in ((-14, 14), (8, 26), (-30, 34)):                                                             # el fuel gotea del ave
        L.circ(1470 + dx, 772 + dy, 6, (20, 18, 22))


def escena_mina(L, rng, n):
    L.cielo([(0, (240, 238, 228)), (0.45, (236, 222, 200)), (0.75, (224, 200, 176)), (1, (224, 200, 176))])
    _cordillera(L, [(700, 720), (900, 520), (980, 580), (1130, 360), (1250, 500), (1380, 400), (1500, 540), (1600, 480), (1600, 720)],
                (150, 138, 150), (120, 108, 126), nieve=(250, 248, 244), alto_nieve=60)
    _loma(L, lambda x: 690 - 70 * _sube(x, 300, 900) + 10 * math.sin(x / 130), (134, 112, 98))                # la ladera
    cx, cy = 1300, 690                                                                                        # el tajo, en bancos
    for k, col in enumerate(((204, 156, 108), (182, 132, 88), (158, 110, 72), (132, 88, 58), (104, 66, 46))):
        rx, ry = 270 - k * 46, 74 - k * 12
        L.poli([(cx + rx * math.cos(t), cy + k * 15 + ry * math.sin(t)) for t in (j * math.tau / 60 for j in range(60))], col)
    for x, h in ((1000, 40), (1040, 56)):                                                                     # la planta
        L.rect(x, 668 - h, x + 30, 676, (60, 54, 64))
    L.rect(1084, 590, 1096, 676, (60, 54, 64))
    for i, (dx, r) in enumerate(((0, 14), (16, 20), (40, 26))):
        L.circ(1090 + dx, 574 - i * 28, r, (150, 146, 150), 0.55)
    eje = [(1160 - 190 * t + 42 * math.sin(6.2 * t), 746 + 166 * t) for t in (k / 28 for k in range(29))]   # el río, teñido, ensanchándose
    def cauce(ancho0, ancho1):
        izq = [(x - (ancho0 + (ancho1 - ancho0) * k / (len(eje) - 1)), y) for k, (x, y) in enumerate(eje)]
        der = [(x + (ancho0 + (ancho1 - ancho0) * k / (len(eje) - 1)), y) for k, (x, y) in enumerate(eje)]
        return izq + der[::-1]
    L.poli(cauce(16, 150), (150, 66, 28))
    L.poli(cauce(9, 110), (220, 122, 38))
    L.poli(cauce(3, 50), (246, 190, 92), 0.85)
    L.linea([(1250, 720), (1200, 734), (1160, 746)], (150, 66, 28), 14)                                       # el reguero que baja del tajo
    L.linea([(1250, 720), (1200, 734), (1160, 746)], (220, 122, 38), 7)
    _loma(L, lambda x: 884 - 20 * _sube(x, 1100, 400) + 6 * math.sin(x / 70 + 1), (84, 68, 66), x0=1180)     # orilla en primer término


def escena_planeta(L, rng, n):
    L.cielo([(0, (250, 240, 226)), (0.40, (250, 214, 176)), (0.75, (240, 150, 104)), (1, (214, 96, 70))])
    cx, cy, r = 1230, 520, 300
    for k, a in ((1.42, 0.10), (1.26, 0.16), (1.12, 0.24)):                                                   # el halo de calor
        L.circ(cx, cy, r * k, (255, 236, 200), a)
    L.circ_degradado(cx, cy, r, [(0, (238, 120, 60)), (0.5, (206, 70, 48)), (1, (140, 40, 50))])
    rec = L.mascara(circulo=(cx, cy, r))
    for pts in ([(1010, 330), (1100, 300), (1170, 340), (1190, 420), (1140, 470), (1150, 540), (1090, 620), (1040, 560), (1050, 470), (990, 410)],
                [(1260, 300), (1350, 280), (1440, 330), (1480, 420), (1430, 450), (1380, 420), (1330, 450), (1290, 400), (1240, 380)],
                [(1300, 520), (1390, 500), (1450, 560), (1440, 660), (1380, 740), (1330, 700), (1340, 620), (1290, 580)],
                [(1120, 700), (1190, 680), (1230, 730), (1190, 790), (1130, 770)]):
        L.poli(pts, (96, 28, 44), 0.85, recorte=rec)
    for y in (400, 520, 640):                                                                                 # paralelos
        L.linea([(cx - r + 6, y), (cx + r - 6, y)], (255, 226, 190), 2, 0.25)
    for i in range(5):                                                                                        # calima que sube
        x = 980 + i * 126
        L.linea([(x + 16 * math.sin(k / 3 + i), 150 - k * 9) for k in range(12)], (255, 246, 230), 5, 0.5)
    _loma(L, lambda x: 860 - 30 * _sube(x, 300, 1000), (120, 36, 50))


# 22-12 (noche): dos escenas más para que la imagen cuente la noticia: tala (bosque arrasado) y reciclaje (botellas y laboratorio).
def _acacia(L, x, y, h, copa=(86, 116, 70), tronco=(84, 60, 44)):
    """Acacia de copa plana, la silueta del Sahel."""
    L.poli([(x - h * 0.03, y), (x - h * 0.02, y - h * 0.62), (x - h * 0.30, y - h * 0.80), (x - h * 0.26, y - h * 0.84),
            (x, y - h * 0.70), (x + h * 0.28, y - h * 0.86), (x + h * 0.32, y - h * 0.82), (x + h * 0.03, y - h * 0.60), (x + h * 0.04, y)], tronco)
    L.rect(x - h * 0.62, y - h * 1.0, x + h * 0.62, y - h * 0.80, copa, radio=h * 0.10)
    L.rect(x - h * 0.40, y - h * 1.08, x + h * 0.30, y - h * 0.92, copa, radio=h * 0.08)


def _tocon(L, x, y, r):
    L.rect(x - r, y - r * 0.9, x + r, y, (104, 74, 54))
    L.poli([(x + r * math.cos(t), y - r * 0.9 + r * 0.38 * math.sin(t)) for t in (k * math.tau / 30 for k in range(30))], (222, 190, 140))
    for k in (0.62, 0.3):
        L.linea([(x + r * k * math.cos(t), y - r * 0.9 + r * 0.38 * k * math.sin(t)) for t in (j * math.tau / 30 for j in range(31))], (176, 136, 92), 2)


def escena_tala(L, rng, n):
    L.cielo([(0, (240, 238, 226)), (0.45, (238, 226, 200)), (0.75, (230, 206, 172)), (1, (230, 206, 172))])
    L.poli([(1040, 680), (1120, 560), (1190, 520), (1250, 560), (1300, 500), (1380, 470), (1450, 540), (1520, 520), (1600, 600), (1600, 680)],
           (176, 156, 160))                                                                                   # los montes, al fondo
    _loma(L, lambda x: 680 - 50 * _sube(x, 300, 900) + 8 * math.sin(x / 150), (206, 170, 120))
    for x, y, h in ((1500, 640, 150), (1360, 648, 96)):                                                       # lo poco que queda en pie
        _acacia(L, x, y, h)
    _loma(L, lambda x: 760 - 30 * _sube(x, 200, 900) + 10 * math.sin(x / 110 + 2), (184, 142, 96))
    for x, y, r in ((960, 760, 26), (1110, 744, 34), (1250, 770, 28), (1420, 752, 38), (1040, 836, 40), (1300, 850, 46), (1500, 836, 34), (860, 842, 30)):
        _tocon(L, x, y, r)
    for x, y, l, g in ((1150, 812, 230, 24), (1380, 800, 170, 20)):                                           # troncos apilados
        L.rect(x, y - g, x + l, y + g, (120, 86, 62), radio=g)
        L.circ(x + l, y, g, (222, 190, 140))
        L.circ(x + l, y, g * 0.5, (176, 136, 92))
    _loma(L, lambda x: 880 - 14 * _sube(x, 400, 900), (140, 104, 72))


def _botella(L, x, y, h, col, a=0.9):
    w = h * 0.30
    L.rect(x - w, y - h * 0.72, x + w, y, col, a, radio=w * 0.5)
    L.poli([(x - w, y - h * 0.66), (x - w * 0.42, y - h * 0.90), (x + w * 0.42, y - h * 0.90), (x + w, y - h * 0.66)], col, a)
    L.rect(x - w * 0.42, y - h * 0.97, x + w * 0.42, y - h * 0.88, col, a)
    L.rect(x - w * 0.5, y - h * 1.04, x + w * 0.5, y - h * 0.96, (40, 110, 150))                              # el tapón
    L.rect(x - w, y - h * 0.50, x + w, y - h * 0.30, (255, 255, 255), 0.55)                                   # la etiqueta


def escena_reciclaje(L, rng, n):
    L.cielo([(0, (238, 246, 240)), (0.45, (222, 240, 232)), (0.78, (190, 226, 214)), (1, (190, 226, 214))])
    L.circ(1240, 430, 250, (255, 255, 255), 0.35)
    for x, h, col in ((960, 250, (120, 196, 200)), (1060, 300, (150, 210, 190)), (1170, 230, (110, 180, 210))):   # las botellas
        _botella(L, x, 760, h, col)
    x, y = 1390, 760                                                                                          # el matraz
    L.poli([(x - 34, y - 330), (x + 34, y - 330), (x + 34, y - 210), (x + 130, y - 20), (x + 110, y), (x - 110, y), (x - 130, y - 20), (x - 34, y - 210)],
           (255, 255, 255), 0.6)
    L.poli([(x - 86, y - 110), (x + 86, y - 110), (x + 126, y - 22), (x + 108, y - 4), (x - 108, y - 4), (x - 126, y - 22)], (40, 150, 140))
    L.rect(x - 44, y - 346, x + 44, y - 326, (60, 120, 130), radio=6)
    for dx, dy, r in ((-30, -150, 12), (24, -190, 9), (-6, -240, 7), (40, -120, 8)):                          # burbujas
        L.circ(x + dx, y + dy, r, (40, 150, 140), 0.7)
    L.linea([(1232, 600), (1262, 600), (1292, 600)], (40, 110, 110), 6)                                       # botellas → matraz
    L.poli([(1292, 584), (1322, 600), (1292, 616)], (40, 110, 110))
    L.rect(0, 760, W, H, (60, 132, 128))
    L.rect(0, 760, W, 774, (40, 104, 104))


# 23-12 (David, por la extinción del zarapito esquimal): «no corresponde el tono alegre de la foto con la tristeza de la
# noticia». Escena «ausencia» para extinciones y muertes de fauna: anochecer apagado, marisma vacía y el hueco del ave.
def _zarapito(L, x, y, s, col):
    """Silueta de limícola (zarapito): cuerpo ovalado, cola, cuello, pico largo y curvo hacia abajo y patas finas."""
    cx, cy, rx, ry, g = x - s * 0.10, y - s * 0.58, s * 0.62, s * 0.30, -0.18
    L.poli([(cx + rx * math.cos(t) * math.cos(g) - ry * math.sin(t) * math.sin(g), cy + rx * math.cos(t) * math.sin(g) + ry * math.sin(t) * math.cos(g))
            for t in (k * math.tau / 48 for k in range(48))], col)
    L.poli([(x - s * 0.50, y - s * 0.62), (x - s * 1.02, y - s * 0.40), (x - s * 0.52, y - s * 0.36)], col)                    # cola
    L.poli([(x + s * 0.22, y - s * 0.78), (x + s * 0.44, y - s * 1.30), (x + s * 0.64, y - s * 1.30), (x + s * 0.52, y - s * 0.62)], col)   # cuello
    L.circ(x + s * 0.56, y - s * 1.36, s * 0.15, col)
    L.linea([(x + s * 0.66, y - s * 1.38), (x + s * 0.96, y - s * 1.35), (x + s * 1.20, y - s * 1.23), (x + s * 1.36, y - s * 1.02)], col, max(4, int(s * 0.05)))
    for dx in (-0.16, 0.10):
        L.linea([(x + s * dx, y - s * 0.34), (x + s * (dx + 0.03), y)], col, max(4, int(s * 0.04)))


def escena_ausencia(L, rng, n):
    L.cielo([(0, (236, 234, 238)), (0.40, (222, 218, 228)), (0.70, (196, 190, 208)), (1, (170, 164, 188))])
    L.circ(1300, 330, 96, (246, 244, 248), 0.55)                                                               # luna baja, velada
    L.circ(1300, 330, 150, (246, 244, 248), 0.14)
    L.poli([(760, 640), (900, 606), (1080, 622), (1240, 596), (1420, 612), (1600, 588), (1600, 660), (760, 660)], (138, 132, 158))   # tundra lejana
    L.rect(0, 650, W, H, (150, 152, 176))                                                                      # la marisma, quieta
    _agua(L, [(700, (132, 134, 162), 0.6), (790, (108, 110, 142), 1.7)], amp=5, cresta=0.2)
    L.poli([(820, H), (900, 842), (1080, 820), (1300, 826), (1500, 812), (1600, 820), (1600, H)], (74, 72, 98))        # el limo de la orilla
    if re.search(r"ballena|cetaceo|delfin|cachalote|orca|tiburon|foca|\bpez\b|peces|marin", n or ""):               # fauna del mar: la cola que se sumerge
        x, y, c = 1120, 742, (190, 188, 210)
        L.poli([(x - 40, y), (x - 24, y - 104), (x - 66, y - 150), (x - 176, y - 172), (x - 158, y - 206), (x - 66, y - 204), (x, y - 172),
                (x + 66, y - 204), (x + 158, y - 206), (x + 176, y - 172), (x + 66, y - 150), (x + 24, y - 104), (x + 40, y)], c)
        _agua(L, [(752, (108, 110, 142), 1.2)], amp=6, cresta=0.3)
        return
    _zarapito(L, 1180, 828, 160, (190, 188, 210))                                                              # el hueco del ave, casi borrado
    for k in range(7):                                                                                         # las huellas, hacia ninguna parte
        x = 1290 + k * 44
        for dx, dy in ((-9, -7), (0, -11), (9, -7)):
            L.linea([(x, 842 + (k % 2) * 8), (x + dx, 842 + (k % 2) * 8 + dy)], (120, 116, 146), 3, 0.8)
    for x, h in ((1470, 150), (1488, 190), (1508, 130), (1530, 170), (1552, 120), (880, 110), (898, 140)):     # juncos
        L.linea([(x, 850), (x + 6, 850 - h)], (58, 56, 80), 4)
        L.rect(x + 1, 850 - h - 26, x + 11, 850 - h + 2, (58, 56, 80), radio=5)


# 23-12 (David, tarde): «que salga un arroyo y anguilas». Escena «arroyo»: el cauce seco, la última poza y las anguilas.
def _anguila(L, pts, grosor, col=(58, 66, 52), vientre=(120, 126, 96)):
    """Una anguila sobre una línea de puntos: cuerpo que se afina hacia la cola, vientre claro, cabeza y ojo."""
    n = len(pts)
    for k, (x, y) in enumerate(pts):
        L.circ(x, y, max(3, grosor * (1 - 0.72 * k / (n - 1))), col)
    for k, (x, y) in enumerate(pts[: int(n * 0.8)]):
        L.circ(x, y + grosor * 0.28 * (1 - 0.7 * k / n), max(1.5, grosor * 0.34 * (1 - 0.72 * k / (n - 1))), vientre, 0.55)
    (x0, y0), (x1, y1) = pts[0], pts[3]
    d = math.hypot(x0 - x1, y0 - y1) or 1
    hx, hy = x0 + (x0 - x1) / d * grosor * 0.9, y0 + (y0 - y1) / d * grosor * 0.9
    L.circ(hx, hy, grosor * 0.86, col)                                                                         # el morro
    L.circ(x0 + (x0 - x1) / d * grosor * 0.5, y0 + (y0 - y1) / d * grosor * 0.5 - grosor * 0.38, max(2, grosor * 0.2), (232, 226, 200))


def _curva(x, y, largo, ang, onda, fase, n=46):
    """Línea ondulada de n puntos que arranca en (x, y) y avanza «largo» en la dirección «ang» (radianes)."""
    out = []
    for k in range(n):
        t = k / (n - 1)
        a, o = t * largo, onda * math.sin(fase + t * 7.5) * (0.35 + 0.65 * t)
        out.append((x + a * math.cos(ang) - o * math.sin(ang), y + a * math.sin(ang) + o * math.cos(ang)))
    return out


def escena_arroyo(L, rng, n):
    L.cielo([(0, (244, 240, 228)), (0.42, (240, 228, 204)), (0.72, (228, 206, 176)), (1, (228, 206, 176))])
    L.circ(1330, 300, 110, (252, 246, 232), 0.55)                                                              # sol velado
    L.circ(1330, 300, 170, (252, 246, 232), 0.16)
    L.poli([(820, 640), (960, 580), (1120, 604), (1290, 566), (1460, 592), (1600, 570), (1600, 660), (820, 660)], (196, 170, 150))   # lomas
    _loma(L, lambda x: 648 - 30 * _sube(x, 300, 900) + 6 * math.sin(x / 140), (190, 158, 112))                # las riberas, secas
    eje = [(1290 - 70 * t + 46 * math.sin(3.0 * t + 0.3) * (1 - t), 640 + 262 * t) for t in (k / 30 for k in range(31))]   # el cauce
    def banda(a0, a1):
        return [(x - (a0 + (a1 - a0) * (k / 30) ** 1.5), y) for k, (x, y) in enumerate(eje)] + \
               [(x + (a0 + (a1 - a0) * (k / 30) ** 1.5), y) for k, (x, y) in enumerate(eje)][::-1]
    L.poli(banda(26, 520), (146, 120, 92))                                                                     # talud
    L.poli(banda(14, 450), (172, 152, 128))                                                                    # lecho de barro seco
    for k in range(40):                                                                                        # grietas del barro
        t = 0.22 + 0.76 * rng.random()
        x, y = eje[int(t * 30)]
        x += (rng.random() - 0.5) * 2 * (14 + 436 * t ** 1.5) * 0.88
        a, r = rng.random() * math.tau, 18 + 44 * t
        L.linea([(x, y), (x + r * math.cos(a), y + r * 0.42 * math.sin(a)), (x + r * 1.7 * math.cos(a + 0.6), y + r * 0.75 * math.sin(a + 0.6))],
                (132, 110, 88), 3, 0.75)
    for x, y, r in ((1262, 690, 6), (1330, 716, 8), (1150, 742, 10), (1420, 760, 11), (980, 870, 15), (1548, 846, 14)):   # cantos del lecho
        L.circ(x, y, r, (204, 192, 174))
        L.circ(x + r * 0.2, y + r * 0.3, r * 0.7, (184, 170, 150))
    px, py = 1330, 800                                                                                         # la última poza
    for rx, ry, col in ((250, 58, (122, 104, 84)), (228, 48, (96, 124, 134)), (196, 38, (126, 156, 164))):
        L.poli([(px + rx * math.cos(t) * (1 + 0.07 * math.sin(3 * t)), py + ry * math.sin(t)) for t in (k * math.tau / 48 for k in range(48))], col)
    _anguila(L, _curva(1480, 806, 300, 3.24, 20, 1.2, 60), 17, (40, 58, 60), (96, 124, 122))                   # la que aún aguanta en la poza
    _anguila(L, _curva(1500, 716, 210, 2.90, 16, 2.2), 11)                                                     # varadas en el barro
    _anguila(L, _curva(1130, 730, 160, 0.34, 13, 4.0), 9, (86, 88, 72), (140, 140, 112))
    _anguila(L, _curva(900, 862, 380, -0.06, 30, 0.6, 70), 21)                                                 # en primer término
    for x, h in ((880, 70), (898, 96), (918, 56), (1556, 80), (1576, 108)):                                    # hierba seca en la orilla
        L.linea([(x, 668), (x + 8, 668 - h)], (150, 118, 70), 4)


def escena_nieve(L, rng, n):
    """Montaña nevada (25-12, pedida por David): abetos con nieve o, si el título habla de Australia, eucaliptos de las nieves."""
    L.cielo([(0, (236, 240, 246)), (0.55, (212, 222, 236)), (1, (190, 204, 224))])
    _nube(L, 1010, 190, 38, (250, 251, 253), 0.8)
    _nube(L, 1330, 130, 46, (250, 251, 253), 0.7)
    _cordillera(L, [(520, 900), (720, 640), (860, 560), (960, 600), (1130, 430), (1260, 520), (1400, 400), (1520, 480), (1700, 900)],
                (176, 190, 212), (156, 172, 198), nieve=(246, 249, 253), alto_nieve=60)
    _cordillera(L, [(620, 900), (860, 640), (980, 520), (1070, 590), (1250, 300), (1400, 480), (1490, 420), (1640, 600), (1720, 900)],
                (104, 120, 152), (82, 98, 132), nieve=(255, 255, 255), alto_nieve=105)

    def suelo(x):
        return 650 + 170 * (1 - _sube(x)) + 14 * math.sin(x / 170 + 0.6)
    _loma(L, suelo, (222, 231, 243))
    blanco = (248, 251, 255)
    if "australia" in n:
        for x, h in ((1000, 95), (1085, 120), (1410, 115), (1510, 140)):
            y = suelo(x) + 15
            for q in ([(0, 0), (-0.05, -0.3), (0.03, -0.5), (-0.2, -0.78)], [(0.03, -0.42), (0.14, -0.6), (0.25, -0.8)]):
                L.linea([(x + a * h, y + b * h) for a, b in q], (120, 104, 104), h * 0.055)
            for a, b, g in ((-0.26, -0.82, 0.21), (0.27, -0.84, 0.2), (0.0, -1.0, 0.24)):
                L.circ(x + a * h, y + b * h, g * h, (74, 100, 96))
                L.circ(x + a * h, y + (b - 0.07) * h, g * h * 0.93, blanco, recorte=_recorte_circ(L, x + a * h, y + b * h - g * h * 0.62, g * h * 0.95))
    else:
        for x, h in ((1000, 120), (1062, 160), (1128, 110), (1412, 140), (1480, 185), (1552, 130)):
            y = suelo(x) + 14
            _abeto(L, x, y, h, (52, 78, 84))
            for k in range(3):                         # la nieve sobre cada piso de ramas, sin tapar la punta
                w = h * (0.22 + 0.11 * k)
                b = y - h + k * h * 0.26 + h * 0.46
                L.poli([(x - w, b), (x - w * 0.62, b - h * 0.175), (x - w * 0.18, b - h * 0.12), (x + w * 0.1, b - h * 0.17), (x + w * 0.05, b - h * 0.07),
                        (x - w * 0.4, b - h * 0.05)], blanco)
    _loma(L, lambda x: 745 + 70 * (1 - _sube(x)) + 12 * math.sin(x / 210 + 2), (196, 210, 230))
    _loma(L, lambda x: 815 + 12 * math.sin(x / 240 + 1), (62, 84, 120))
    for _ in range(85):
        L.circ(rng.uniform(880, W), rng.uniform(40, 800), rng.uniform(2.5, 6), (255, 255, 255), rng.uniform(0.6, 0.95))


# 25-12 (David, noche): «¿Puedes hacer una portada más acorde a la noticia?» (un pingüino fósil de cuando la Antártida
# tenía bosques, y había salido el glaciar con icebergs). Escena «pinguino»: costa verde, mar frío y pingüinos en la orilla.
def _elipse(x, y, rx, ry, giro=0.0, n=40):
    c, s = math.cos(giro), math.sin(giro)
    return [(x + rx * math.cos(a) * c - ry * math.sin(a) * s, y + rx * math.cos(a) * s + ry * math.sin(a) * c)
            for a in (2 * math.pi * k / n for k in range(n))]


def _pinguino(L, x, y, h, mira=1, lomo=(30, 38, 52), panza=(248, 246, 236), pico=(214, 150, 62)):
    """Un pingüino de pie; (x, y) son los pies y h la altura. mira: 1 a la derecha, -1 a la izquierda."""
    m = mira
    L.poli(_elipse(x - m * h * 0.10, y - 2, h * 0.11, h * 0.035), pico)                          # patas
    L.poli(_elipse(x + m * h * 0.06, y - 2, h * 0.11, h * 0.035), pico)
    L.poli(_elipse(x, y - h * 0.44, h * 0.25, h * 0.44), lomo)                                   # cuerpo
    L.poli(_elipse(x + m * h * 0.07, y - h * 0.40, h * 0.155, h * 0.35), panza)                  # panza
    L.poli(_elipse(x - m * h * 0.20, y - h * 0.46, h * 0.07, h * 0.27, giro=m * 0.16), lomo)     # aleta de atrás
    L.poli(_elipse(x + m * h * 0.03, y - h * 0.86, h * 0.15, h * 0.14), lomo)                    # cabeza
    L.poli([(x + m * h * 0.13, y - h * 0.90), (x + m * h * 0.36, y - h * 0.845), (x + m * h * 0.13, y - h * 0.815)], pico)   # pico, largo
    L.circ(x + m * h * 0.075, y - h * 0.885, h * 0.02, panza)                                    # ojo


def escena_pinguino(L, rng, n):
    L.cielo([(0, (240, 246, 244)), (0.55, (220, 238, 232)), (1, (196, 226, 222))])
    _sol(L, 1240, 270, 118, (255, 252, 232), ((1.7, 0.2), (1.35, 0.28)))
    _cordillera(L, [(620, 640), (760, 520), (880, 590), (1010, 470), (1150, 570), (1290, 500), (1450, 580), (W, 520), (W, 640)],
                (170, 198, 188), (150, 182, 174))                                                # sierras lejanas, sin hielo
    for y, amp, largo, fase, col, copa, r in ((628, 16, 200, 0.4, (132, 186, 138), (112, 172, 124), 30),
                                              (676, 18, 170, 1.9, (70, 148, 104), (56, 132, 92), 40)):   # el bosque de hayas del sur
        def yy(x, y=y, amp=amp, largo=largo, fase=fase):
            return y + 120 * (1 - _sube(x)) + amp * math.sin(x / largo + fase)
        x = 200
        while x < W + 60:
            rr = r * rng.uniform(0.75, 1.25)
            L.circ(x, yy(x) - rr * 0.1, rr, copa)
            x += rr * rng.uniform(1.1, 1.8)
        _loma(L, yy, col)
    L.rect(0, 716, W, H, (52, 126, 150))                                                         # el mar
    _agua(L, [(744, (40, 108, 138), 0.7), (800, (28, 88, 122), 2.2), (858, (18, 68, 104), 1.1)], amp=8, largo=92, cresta=0.45)
    L.poli([(930, H), (1000, 846), (1110, 812), (1230, 800), (1360, 778), (1480, 786), (1560, 760), (W, 770), (W, H)], (92, 96, 100))   # la orilla de roca
    L.poli([(1230, 800), (1360, 778), (1400, 830), (1290, 850)], (112, 116, 120))
    L.poli([(1480, 786), (1560, 760), (W, 770), (W, 830), (1520, 836)], (112, 116, 120))
    L.poli([(930, H), (1000, 846), (1110, 812), (1150, 860), (1090, H)], (74, 78, 84))
    _pinguino(L, 1330, 792, 250, mira=-1)                                                        # el protagonista, mirando al mar
    _pinguino(L, 1505, 782, 150, mira=-1)
    _pinguino(L, 1105, 818, 120, mira=1)
    for x, y, s in ((960, 250, 24), (1020, 210, 18), (1470, 190, 20)):
        _ave(L, x, y, s, (60, 84, 92))


# 26-12-2026: David pidió una imagen más acorde para la noticia del ciervo itálico (había salido el bosque genérico, sin
# ningún ciervo). Escena «ciervo»: claro de un bosque de montaña con un macho, una hembra y una cría.
def _ciervo(L, x, y, h, mira=1, cuerna=True, pelo=(150, 96, 58), sombra=(118, 72, 44), claro=(226, 204, 170), asta=(96, 70, 50)):
    """Un ciervo de pie, de perfil; (x, y) es el suelo bajo el cuerpo y h la altura a la cruz. mira: 1 derecha, -1 izquierda."""
    m = mira
    g = h * 0.075
    for dx in (-0.34, 0.30):                                                                     # patas del lado de atrás, más oscuras
        L.linea([(x + m * h * dx, y - h * 0.55), (x + m * h * (dx + 0.04), y - h * 0.27), (x + m * h * (dx + 0.02), y)], sombra, g)
    L.poli(_elipse(x, y - h * 0.72, h * 0.50, h * 0.26), pelo)                                   # cuerpo
    L.poli(_elipse(x - m * h * 0.34, y - h * 0.75, h * 0.23, h * 0.27), pelo)                    # grupa
    L.poli(_elipse(x + m * h * 0.30, y - h * 0.76, h * 0.24, h * 0.28), pelo)                    # pecho
    L.poli(_elipse(x - m * h * 0.54, y - h * 0.78, h * 0.05, h * 0.12), claro)                   # escudo y cola
    for dx in (-0.42, 0.38):                                                                     # patas de delante
        L.linea([(x + m * h * dx, y - h * 0.60), (x + m * h * (dx - 0.02), y - h * 0.27), (x + m * h * dx, y)], pelo, g)
        L.linea([(x + m * h * dx, y - h * 0.05), (x + m * h * dx, y)], asta, g * 1.05)           # pezuña
    L.poli([(x + m * h * 0.20, y - h * 0.90), (x + m * h * 0.50, y - h * 1.26), (x + m * h * 0.74, y - h * 1.16),
            (x + m * h * 0.54, y - h * 0.60)], pelo)                                             # cuello, robusto
    L.poli(_elipse(x + m * h * 0.70, y - h * 1.24, h * 0.19, h * 0.115, giro=m * 0.28), pelo)    # cabeza
    L.poli(_elipse(x + m * h * 0.86, y - h * 1.185, h * 0.085, h * 0.07, giro=m * 0.28), sombra)  # hocico
    L.poli(_elipse(x + m * h * 0.52, y - h * 1.39, h * 0.12, h * 0.045, giro=-m * 0.8), pelo)    # oreja
    L.circ(x + m * h * 0.72, y - h * 1.275, h * 0.02, (30, 24, 20))                              # ojo
    if cuerna:
        for k, lado in enumerate((-0.07, 0.03)):
            bx, by = x + m * h * (0.62 + lado), y - h * 1.34
            vara = [(bx, by), (bx - m * h * 0.14, by - h * 0.24), (bx - m * h * 0.16, by - h * 0.48), (bx - m * h * 0.06, by - h * 0.70)]
            col = sombra if k == 0 else asta
            L.linea(vara, col, g * 0.55)
            for (px, py), (qx, qy) in (((bx - m * h * 0.04, by - h * 0.07), (bx + m * h * 0.16, by - h * 0.20)),
                                       ((bx - m * h * 0.14, by - h * 0.26), (bx + m * h * 0.03, by - h * 0.42)),
                                       ((bx - m * h * 0.16, by - h * 0.48), (bx - m * h * 0.30, by - h * 0.62)),
                                       ((bx - m * h * 0.12, by - h * 0.58), (bx + m * h * 0.04, by - h * 0.68))):
                L.linea([(px, py), (qx, qy)], col, g * 0.45)


def escena_ciervo(L, rng, n):
    L.cielo([(0, (246, 242, 220)), (0.6, (232, 236, 198)), (1, (206, 222, 172))])
    _sol(L, 1180, 250, 118, (255, 250, 224), ((1.75, 0.2), (1.38, 0.28)))
    _cordillera(L, [(560, 640), (720, 470), (860, 560), (1000, 420), (1160, 540), (1320, 450), (1470, 550), (W, 480), (W, 640)],
                (176, 196, 164), (158, 182, 152))                                                # las sierras de Calabria, al fondo
    for y, amp, largo, fase, col, copa, r in ((590, 20, 210, 0.3, (140, 186, 126), (122, 172, 114), 36),
                                              (650, 24, 170, 1.7, (84, 152, 96), (66, 136, 86), 50)):
        def yy(x, y=y, amp=amp, largo=largo, fase=fase):
            return y + 150 * (1 - _sube(x)) + amp * math.sin(x / largo + fase)
        x = -20
        while x < W + 60:
            rr = r * rng.uniform(0.75, 1.25)
            L.circ(x, yy(x) - rr * 0.1, rr, copa)
            x += rr * rng.uniform(1.1, 1.9)
        _loma(L, yy, col)
    for x in (880, 948, 1500, 1560):                                                             # abetos a los lados del claro
        _abeto(L, x, 742, rng.uniform(170, 240), (30, 96, 66))
    _loma(L, lambda x: 716 + 60 * (1 - _sube(x)) + 8 * math.sin(x / 210 + 0.8), (150, 190, 104))  # el claro, hierba clara
    _loma(L, lambda x: 838 + 10 * math.sin(x / 170 + 2.0), (96, 150, 84))
    _ciervo(L, 1470, 800, 120, mira=-1, cuerna=False, pelo=(164, 110, 70), sombra=(132, 84, 52))  # hembra, más lejos
    _ciervo(L, 1150, 852, 205, mira=1)                                                           # el macho, protagonista
    _ciervo(L, 955, 866, 82, mira=1, cuerna=False, pelo=(176, 122, 78), sombra=(144, 96, 60))    # la cría
    _loma(L, lambda x: 876 + 6 * math.sin(x / 120 + 1.0), (70, 124, 72))                         # hierba en primer plano
    for x, y, s in ((930, 230, 24), (990, 190, 18), (1430, 170, 20)):
        _ave(L, x, y, s)


# 26-12-2026 (David: «¿puedes poner un lince boreal en la imagen?»): escena «lince», bosque de montaña con nieve y un
# lince de perfil en primer plano (orejas con pincel, patillas, cola corta de punta negra, manto moteado).
def _lince(L, x, y, h, mira=1, pelo=(190, 146, 96), sombra=(156, 116, 74), claro=(238, 226, 204), negro=(34, 28, 26)):
    """Un lince de pie, de perfil; (x, y) es el suelo bajo el cuerpo y h la altura a la cruz. mira: 1 derecha, -1 izquierda."""
    m = mira
    g = h * 0.13
    for dx in (-0.50, 0.36):                                                                     # patas del lado de atrás
        L.linea([(x + m * h * dx, y - h * 0.55), (x + m * h * (dx + 0.03), y - h * 0.05)], sombra, g)
    L.poli(_elipse(x, y - h * 0.70, h * 0.62, h * 0.27), pelo)                                   # cuerpo
    L.poli(_elipse(x - m * h * 0.44, y - h * 0.72, h * 0.27, h * 0.30), pelo)                    # grupa
    L.poli(_elipse(x + m * h * 0.40, y - h * 0.74, h * 0.27, h * 0.30), pelo)                    # pecho
    L.linea([(x - m * h * 0.66, y - h * 0.80), (x - m * h * 0.80, y - h * 0.62)], pelo, g * 0.8)  # cola corta
    L.circ(x - m * h * 0.81, y - h * 0.60, g * 0.42, negro)                                      # punta negra
    for dx in (-0.58, 0.46):                                                                     # patas de delante, largas y gruesas
        L.linea([(x + m * h * dx, y - h * 0.58), (x + m * h * (dx - 0.01), y - h * 0.06)], pelo, g)
        L.poli(_elipse(x + m * h * (dx + 0.04), y - h * 0.035, h * 0.115, h * 0.05), pelo)       # zarpa ancha
    for a, b in ((-0.40, -0.80), (-0.22, -0.66), (-0.05, -0.82), (0.12, -0.68), (0.27, -0.84), (-0.52, -0.64), (0.38, -0.66),
                 (-0.58, -0.36), (0.46, -0.34), (-0.12, -0.60), (0.02, -0.72)):                  # motas del manto
        L.circ(x + m * h * a, y + h * b, h * 0.022, sombra)
    cx, cy = x + m * h * 0.70, y - h * 1.02
    L.poli([(x + m * h * 0.42, y - h * 0.92), (cx - m * h * 0.10, cy - h * 0.10), (cx + m * h * 0.10, cy + h * 0.12),
            (x + m * h * 0.60, y - h * 0.60)], pelo)                                             # cuello
    L.poli([(cx - m * h * 0.12, cy + h * 0.02), (cx + m * h * 0.06, cy + h * 0.30), (cx + m * h * 0.20, cy + h * 0.06)], claro)   # patilla
    for dx in (-0.12, 0.06):                                                                     # orejas con pincel negro
        L.poli([(cx + m * h * (dx - 0.07), cy - h * 0.10), (cx + m * h * dx, cy - h * 0.36), (cx + m * h * (dx + 0.08), cy - h * 0.10)], pelo)
        L.linea([(cx + m * h * dx, cy - h * 0.34), (cx + m * h * (dx - 0.012), cy - h * 0.42)], negro, h * 0.024)
    L.poli(_elipse(cx, cy, h * 0.20, h * 0.175), pelo)                                           # cabeza
    L.poli(_elipse(cx + m * h * 0.15, cy + h * 0.055, h * 0.10, h * 0.085), claro)               # hocico
    L.circ(cx + m * h * 0.235, cy + h * 0.03, h * 0.022, negro)                                  # nariz
    L.circ(cx + m * h * 0.07, cy - h * 0.045, h * 0.026, negro)                                  # ojo


def escena_lince(L, rng, n):
    L.cielo([(0, (238, 242, 244)), (0.55, (220, 230, 234)), (1, (200, 214, 222))])
    _sol(L, 1220, 250, 104, (255, 252, 240), ((1.7, 0.18), (1.35, 0.26)))
    _cordillera(L, [(540, 660), (700, 520), (860, 580), (1020, 470), (1180, 560), (1340, 480), (1480, 560), (W, 500), (W, 660)],
                (170, 186, 198), (152, 170, 186), nieve=(246, 249, 252), alto_nieve=46)          # los Vosgos, lomas suaves con algo de nieve
    for y, col, alto in ((640, (112, 140, 138), (90, 150)), (700, (58, 92, 92), (120, 200))):    # dos filas de abetos
        def yy(x, y=y):
            return y + 120 * (1 - _sube(x)) + 10 * math.sin(x / 180 + y)
        x = 300
        while x < W + 40:
            hh = rng.uniform(*alto)
            _abeto(L, x, yy(x) + 10, hh, col)
            x += hh * rng.uniform(0.42, 0.62)
        _loma(L, yy, col)
    _loma(L, lambda x: 742 + 80 * (1 - _sube(x)) + 9 * math.sin(x / 200 + 1.2), (232, 239, 246))   # claro nevado
    _loma(L, lambda x: 838 + 8 * math.sin(x / 170 + 0.4), (208, 220, 234))
    L.poli([(1010, 862), (1070, 826), (1210, 812), (1390, 818), (1470, 846), (1500, 880), (1000, 880)], (118, 124, 132))   # la roca
    L.poli([(1070, 826), (1210, 812), (1390, 818), (1440, 834), (1330, 830), (1180, 828), (1090, 838)], (244, 248, 252))   # nieve encima
    _lince(L, 1240, 822, 190, mira=-1)
    _loma(L, lambda x: 874 + 6 * math.sin(x / 130 + 2.0), (176, 192, 212))
    for x, y, s in ((940, 240, 22), (1000, 200, 17), (1460, 180, 19)):
        _ave(L, x, y, s, (70, 88, 96))


# 27-12-2026 (David: «que la imagen tenga que ver con los orangutanes»): escena «orangutan», selva tropical con un
# orangután colgado de una rama y una cría agarrada a una liana.
def _orangutan(L, x, y, h, pelo=(196, 98, 44), sombra=(158, 74, 34), cara=(92, 70, 62), claro=(214, 150, 110)):
    """Un orangután colgado: (x, y) es la mano que agarra la rama y h la altura del cuerpo colgando."""
    g = h * 0.12
    hx, hy = x + h * 0.02, y + h * 0.62                                                          # hombros
    L.linea([(x, y), (x - h * 0.04, y + h * 0.30), (hx - h * 0.10, hy)], pelo, g)                # brazo que cuelga de la rama
    L.linea([(hx + h * 0.16, hy + h * 0.02), (hx + h * 0.40, hy + h * 0.30), (hx + h * 0.36, hy + h * 0.62)], sombra, g)   # el otro brazo, suelto
    L.poli(_elipse(hx + h * 0.03, hy + h * 0.30, h * 0.25, h * 0.36), pelo)                      # cuerpo
    L.poli(_elipse(hx + h * 0.05, hy + h * 0.44, h * 0.21, h * 0.22), sombra, 0.55)              # barriga, más oscura
    for dx, k in ((-0.12, -1), (0.18, 1)):                                                       # patas cortas, recogidas
        L.linea([(hx + h * dx, hy + h * 0.56), (hx + h * (dx + 0.10 * k), hy + h * 0.80), (hx + h * (dx - 0.02 * k), hy + h * 0.94)], pelo, g * 0.9)
    for a in range(9):                                                                           # flecos del pelo largo
        fx = hx - h * 0.20 + a * h * 0.055
        L.linea([(fx, hy + h * 0.10), (fx - h * 0.015, hy + h * 0.24)], sombra, h * 0.012)
    cx, cy = hx + h * 0.04, hy - h * 0.10
    L.poli(_elipse(cx, cy, h * 0.19, h * 0.20), pelo)                                            # cabeza
    L.poli(_elipse(cx, cy + h * 0.035, h * 0.135, h * 0.145), cara)                              # cara
    L.poli(_elipse(cx, cy + h * 0.095, h * 0.085, h * 0.062), claro)                             # hocico claro
    for dx in (-0.05, 0.05):
        L.circ(cx + h * dx, cy - h * 0.005, h * 0.016, (24, 18, 16))                             # ojos
    L.linea([(cx - h * 0.035, cy + h * 0.11), (cx + h * 0.035, cy + h * 0.11)], (70, 44, 36), h * 0.01)   # boca
    L.poli(_elipse(x, y, g * 0.75, g * 0.6), sombra)                                             # la mano en la rama


def escena_orangutan(L, rng, n):
    L.cielo([(0, (250, 246, 214)), (0.55, (228, 240, 196)), (1, (188, 222, 170))])
    _sol(L, 1150, 230, 120, (255, 251, 222), ((1.8, 0.2), (1.4, 0.28)))
    for y, col, r in ((560, (150, 198, 132), 62), (640, (96, 166, 100), 78), (730, (48, 128, 82), 92)):   # tres planos de copas
        x = 520 - r
        while x < W + r:
            rr = r * rng.uniform(0.8, 1.25)
            L.circ(x, y + 150 * (1 - _sube(x)) + rng.uniform(-18, 18), rr, col)
            x += rr * rng.uniform(0.9, 1.4)
        _loma(L, lambda xx, y=y: y + 40 + 150 * (1 - _sube(xx)), col)
    tronco, corteza = (104, 76, 56), (84, 60, 44)
    L.poli([(1470, 900), (1486, 0), (1570, 0), (1600, 900)], tronco)                             # el árbol grande, a la derecha
    L.poli([(1548, 900), (1540, 0), (1570, 0), (1600, 900)], corteza)
    L.poli([(1490, 250), (1210, 318), (930, 300), (900, 314), (1210, 356), (1500, 330)], tronco)  # la rama
    for x0 in (980, 1090, 1380):                                                                 # lianas
        L.linea([(x0, 318), (x0 - 10, 470), (x0 + 6, 600)], (70, 120, 70), 7)
    for cx, cy, r in ((1560, 70, 150), (1400, 110, 120), (1250, 150, 96), (1010, 216, 78), (900, 262, 60), (1130, 200, 70)):   # hojas sobre la rama
        L.circ(cx, cy, r, (40, 118, 72))
        L.circ(cx - r * 0.3, cy + r * 0.25, r * 0.6, (58, 140, 84))
    _orangutan(L, 1240, 338, 330)                                                                # la protagonista
    _orangutan(L, 1094, 560, 150, pelo=(214, 118, 54), sombra=(176, 92, 42))                     # la cría, en la liana
    _loma(L, lambda x: 846 + 10 * math.sin(x / 150 + 1.0), (30, 96, 64))                         # maleza en primer plano
    for x in range(900, W, 70):
        for k in (-1, 0, 1):
            L.poli([(x, 880), (x + k * 34 + 8, 790 + abs(k) * 22), (x + 22, 880)], (44, 122, 78))
    for x, y, s in ((930, 200, 22), (1000, 160, 17)):
        _ave(L, x, y, s)


# 27-12-2026 (David, por la Navidad de lluvia récord en Sídney): escena «ciudad_inundada», una ciudad bajo la lluvia con
# la calle anegada, un coche con el agua por las ventanillas y una farola. Sin rayo y sin montañas.
def escena_ciudad_inundada(L, rng, n):
    L.cielo([(0, (226, 232, 242)), (0.55, (198, 208, 226)), (1, (166, 180, 206))])
    for dx, dy, col in ((-40, -26, (150, 160, 192)), (0, 0, (84, 94, 132))):                      # nubarrón, dos capas
        for x, y, r in ((1010, 170, 80), (1130, 128, 118), (1290, 100, 140), (1450, 124, 128), (1590, 160, 112)):
            L.circ(x + dx, y + dy, r, col)
        L.rect(940 + dx, 160 + dy, W + 60, 246 + dy, col, radio=44)
    for alto_col in (((120, 132, 166), 0.9, 0), ((70, 82, 122), 1.0, 1)):                         # dos filas de edificios
        col, a, fila = alto_col
        x = 860 + fila * 30
        while x < W:
            ancho = rng.uniform(70, 130)
            alto = rng.uniform(150, 300) if fila == 0 else rng.uniform(110, 230)
            y0 = 700 - alto
            L.rect(x, y0, x + ancho, 720, col, a)
            if fila:                                                                              # ventanas encendidas
                for vy in range(int(y0) + 18, 690, 34):
                    for vx in range(int(x) + 12, int(x + ancho) - 14, 26):
                        if rng.uniform(0, 1) < 0.55:
                            L.rect(vx, vy, vx + 12, vy + 16, (250, 222, 140), 0.9)
            x += ancho + rng.uniform(6, 22)
    L.linea([(1012, 720), (1012, 500), (1058, 486)], (40, 48, 78), 9)                             # farola
    L.circ(1064, 492, 15, (252, 228, 150))
    L.circ(1064, 492, 34, (252, 228, 150), 0.28)
    for _ in range(90):                                                                           # la lluvia
        x, y = rng.uniform(900, 1640), rng.uniform(262, 690)
        lon = rng.uniform(34, 76)
        L.linea([(x, y), (x - 0.3 * lon, y + lon)], (236, 240, 250), 3.2, rng.uniform(0.35, 0.7))
    # el coche, con el agua por las ventanillas
    cx, cy = 1300, 716
    L.rect(cx - 150, cy - 40, cx + 150, cy + 40, (196, 70, 62), radio=22)                         # carrocería
    L.poli([(cx - 96, cy - 38), (cx - 62, cy - 96), (cx + 58, cy - 96), (cx + 100, cy - 38)], (196, 70, 62))   # techo
    L.poli([(cx - 76, cy - 42), (cx - 52, cy - 84), (cx - 6, cy - 84), (cx - 6, cy - 42)], (206, 226, 240))    # ventanillas
    L.poli([(cx + 6, cy - 42), (cx + 6, cy - 84), (cx + 50, cy - 84), (cx + 78, cy - 42)], (206, 226, 240))
    L.circ(cx + 140, cy - 14, 9, (252, 232, 160))                                                 # faro
    _agua(L, [(706, (96, 122, 168), 0.4), (752, (72, 98, 150), 1.9), (804, (50, 74, 126), 3.1), (856, (32, 50, 98), 0.9)],
          amp=11, largo=96, cresta=0.5)
    for x0, an in ((1036, 60), (1250, 110), (1440, 70)):                                          # reflejos en el agua
        L.rect(x0, 742, x0 + an, 748, (250, 228, 160), 0.35, radio=3)


# 27-12-2026 (David: «con una imagen acorde a la noticia», los castores y las lenguas urálicas): escena «castor», un
# río de bosque con una presa de troncos y un castor encima, con su cola plana.
def _castor(L, x, y, h, mira=1, pelo=(134, 88, 56), sombra=(104, 66, 42), claro=(176, 128, 88), negro=(34, 26, 22)):
    """Un castor sentado de perfil; (x, y) es el suelo bajo el cuerpo y h su altura."""
    m = mira
    L.poli(_elipse(x - m * h * 0.62, y - h * 0.07, h * 0.36, h * 0.085, giro=-m * 0.10), (70, 58, 54))      # cola plana, apoyada
    for k in range(4):                                                                                    # escamas de la cola
        L.linea([(x - m * h * (0.40 + k * 0.13), y - h * 0.13), (x - m * h * (0.44 + k * 0.13), y - h * 0.02)], (52, 42, 40), h * 0.012)
    L.poli(_elipse(x, y - h * 0.42, h * 0.40, h * 0.44), pelo)                                            # cuerpo rechoncho
    L.poli(_elipse(x + m * h * 0.10, y - h * 0.34, h * 0.24, h * 0.30), claro, 0.55)                      # barriga
    L.poli(_elipse(x + m * h * 0.20, y - h * 0.86, h * 0.26, h * 0.22), pelo)                             # cabeza
    L.poli(_elipse(x + m * h * 0.40, y - h * 0.80, h * 0.13, h * 0.11), claro)                            # hocico
    L.circ(x + m * h * 0.50, y - h * 0.84, h * 0.035, negro)                                              # nariz
    L.circ(x + m * h * 0.24, y - h * 0.92, h * 0.028, negro)                                              # ojo
    L.circ(x + m * h * 0.02, y - h * 1.02, h * 0.06, sombra)                                              # oreja
    L.rect(x + m * h * 0.40 - h * 0.03, y - h * 0.74, x + m * h * 0.40 + h * 0.03, y - h * 0.64, (238, 150, 60))   # incisivos naranjas
    L.linea([(x + m * h * 0.18, y - h * 0.50), (x + m * h * 0.40, y - h * 0.44)], sombra, h * 0.08)        # patas delanteras
    L.linea([(x + m * h * 0.20, y - h * 0.62), (x + m * h * 0.70, y - h * 0.34)], (150, 112, 74), h * 0.07)   # la rama que sujeta
    L.poli(_elipse(x + m * h * 0.14, y - h * 0.05, h * 0.20, h * 0.07), sombra)                           # pata trasera


def escena_castor(L, rng, n):
    L.cielo([(0, (246, 244, 222)), (0.6, (226, 238, 208)), (1, (196, 222, 190))])
    _sol(L, 1180, 240, 112, (255, 251, 226), ((1.75, 0.2), (1.38, 0.28)))
    for y, col, alto in ((600, (132, 176, 140), (90, 150)), (668, (70, 126, 100), (130, 210))):            # bosque de ribera
        def yy(x, y=y):
            return y + 130 * (1 - _sube(x)) + 9 * math.sin(x / 170 + y)
        x = 320
        while x < W + 40:
            hh = rng.uniform(*alto)
            _abeto(L, x, yy(x) + 10, hh, col)
            x += hh * rng.uniform(0.44, 0.66)
        _loma(L, yy, col)
    _loma(L, lambda x: 716 + 70 * (1 - _sube(x)) + 8 * math.sin(x / 190 + 0.6), (146, 188, 112))            # orilla de hierba
    _agua(L, [(752, (110, 168, 196), 0.5), (792, (84, 142, 180), 1.7), (836, (58, 112, 158), 2.9), (872, (40, 84, 128), 0.8)],
          amp=8, largo=110, cresta=0.4)                                                                    # el estanque
    palo = ((150, 112, 74), (124, 90, 58), (170, 132, 90))
    for i in range(46):                                                                                    # la presa: un montón de troncos
        cx = rng.uniform(1040, 1500)
        f = 1 - abs(cx - 1270) / 250
        cy = 800 - f * rng.uniform(0, 78)
        lon, ang = rng.uniform(60, 130), rng.uniform(-0.5, 0.5)
        L.linea([(cx - lon * math.cos(ang) / 2, cy - lon * math.sin(ang) / 2), (cx + lon * math.cos(ang) / 2, cy + lon * math.sin(ang) / 2)],
                palo[i % 3], rng.uniform(9, 16))
    _castor(L, 1280, 728, 150, mira=-1)
    L.linea([(1020, 812), (1520, 812)], (232, 244, 250), 5, 0.55)                                          # el agua lamiendo la presa
    for x in (930, 965, 1560, 1588):                                                                       # juncos
        L.linea([(x, 800), (x + rng.uniform(-10, 10), 700)], (60, 120, 70), 6)
    for x, y, s in ((940, 220, 22), (1010, 180, 17), (1450, 170, 19)):
        _ave(L, x, y, s)


# 28-12-2026 (tiburón de puntas negras visto vivo por primera vez en vídeos de pescadores): escena «tiburon», aguas
# claras y poco profundas sobre fondo de arena, con tiburones de puntas negras nadando en grupo.
def _tiburon(L, x, y, l, mira=1, lomo=(112, 132, 138), vientre=(232, 236, 228), negro=(30, 34, 40), a=1.0):
    """Un tiburón de puntas negras de perfil; (x, y) es el centro del cuerpo y l su largo."""
    m = mira
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    L.poli([p(-0.36, -0.01), p(-0.50, -0.20), p(-0.455, -0.215), p(-0.40, -0.06), p(-0.47, 0.11), p(-0.44, 0.115), p(-0.34, 0.02)], lomo, a)  # cola
    L.poli([p(-0.50, -0.20), p(-0.455, -0.215), p(-0.435, -0.15), p(-0.47, -0.13)], negro, a)                 # banda negra en lo alto de la cola
    L.poli([p(-0.47, 0.11), p(-0.44, 0.115), p(-0.43, 0.085)], negro, a)
    cuerpo = [p(0.50, 0.005), p(0.44, -0.035), p(0.30, -0.075), p(0.10, -0.092), p(-0.10, -0.075), p(-0.28, -0.035), p(-0.38, -0.012),
              p(-0.38, 0.016), p(-0.26, 0.035), p(-0.06, 0.07), p(0.16, 0.078), p(0.34, 0.058), p(0.46, 0.03)]
    L.poli(cuerpo, lomo, a)
    L.poli([p(0.47, 0.022), p(0.34, 0.012), p(0.10, 0.02), p(-0.20, 0.02), p(-0.26, 0.035), p(-0.06, 0.07), p(0.16, 0.078), p(0.34, 0.058),
            p(0.46, 0.03)], vientre, a)                                                                          # vientre claro
    L.poli([p(0.14, -0.088), p(0.03, -0.215), p(-0.02, -0.20), p(-0.04, -0.082)], lomo, a)                    # aleta dorsal
    L.poli([p(0.03, -0.215), p(-0.02, -0.20), p(-0.012, -0.165), p(0.045, -0.178)], negro, a)                 # su punta negra
    L.poli([p(-0.22, -0.05), p(-0.27, -0.085), p(-0.29, -0.035)], lomo, a)                                    # segunda dorsal
    L.poli([p(-0.27, -0.085), p(-0.285, -0.062), p(-0.258, -0.068)], negro, a)
    L.poli([p(0.20, 0.06), p(0.06, 0.20), p(0.03, 0.185), p(0.08, 0.066)], lomo, a)                           # aleta pectoral
    L.poli([p(0.06, 0.20), p(0.03, 0.185), p(0.045, 0.15), p(0.085, 0.165)], negro, a)
    L.poli([p(-0.12, 0.062), p(-0.19, 0.105), p(-0.20, 0.05)], lomo, a)                                       # pélvica
    L.poli([p(-0.19, 0.105), p(-0.198, 0.082), p(-0.168, 0.088)], negro, a)
    L.circ(*p(0.385, -0.018), l * 0.011, negro, a)                                                             # ojo
    for k in range(4):                                                                                         # hendiduras branquiales
        L.linea([p(0.265 - k * 0.022, -0.02), p(0.26 - k * 0.022, 0.03)], (86, 104, 112), l * 0.006, a)


def escena_tiburon(L, rng, n):
    L.cielo([(0, (206, 240, 236)), (0.35, (120, 208, 214)), (0.72, (58, 162, 190)), (1, (36, 118, 160))])     # agua clara, de arriba abajo
    for k in range(7):                                                                                         # rayos de luz que entran
        x0 = 180 + k * 215 + rng.uniform(-40, 40)
        w = rng.uniform(40, 90)
        L.poli([(x0, 0), (x0 + w, 0), (x0 + w - 260, 760), (x0 - 300, 760)], (236, 252, 246), 0.10)
    for k in range(9):                                                                                         # el brillo de la superficie
        x0 = rng.uniform(0, W)
        L.rect(x0, 14 + rng.uniform(0, 26), x0 + rng.uniform(90, 220), 22 + rng.uniform(0, 26), (246, 254, 250), 0.5, radio=4)
    _loma(L, lambda x: 770 + 26 * math.sin(x / 260 + 0.4) + 10 * math.sin(x / 90), (226, 206, 160))            # fondo de arena
    _loma(L, lambda x: 822 + 18 * math.sin(x / 200 + 2.0), (206, 184, 138))
    for k in range(26):                                                                                        # ondas de la arena
        x0, y0 = rng.uniform(0, W), rng.uniform(800, 890)
        L.linea([(x0, y0), (x0 + rng.uniform(50, 120), y0 + rng.uniform(-4, 4))], (186, 164, 120), 3, 0.7)
    for x0 in (1180, 1250, 1500):                                                                              # unas rocas con coral
        L.circ(x0, 800, rng.uniform(34, 58), (150, 120, 120))
        L.circ(x0 + 30, 790, rng.uniform(20, 34), (214, 128, 110))
    _tiburon(L, 1300, 300, 250, mira=-1, lomo=(96, 150, 168), vientre=(170, 206, 212), negro=(52, 84, 104))    # dos al fondo
    _tiburon(L, 960, 620, 300, mira=-1, lomo=(100, 146, 160), vientre=(184, 212, 214), negro=(46, 74, 92))
    _tiburon(L, 1170, 470, 640, mira=-1)                                                                       # el protagonista
    for x0, y0, s in ((1040, 250, 9), (1075, 232, 7), (1100, 262, 8), (1500, 600, 9), (1532, 620, 7)):         # pececillos
        L.poli(_elipse(x0, y0, s * 2, s), (240, 214, 120))


# 28-12-2026 (las tortugas bobas colonizan las playas españolas): escena «tortuga», una playa al atardecer con una
# tortuga marina subiendo por la arena y el rastro que deja desde la orilla.
def _tortuga(L, x, y, l, mira=1, a=1.0):
    """Una tortuga boba vista de tres cuartos sobre la arena; (x, y) es el centro del caparazón y l su largo."""
    m = mira
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    piel, piel2, concha, placa, borde = (196, 150, 92), (168, 122, 70), (150, 86, 44), (176, 106, 54), (112, 62, 34)
    L.poli([p(0.20, 0.02), p(0.52, 0.20), p(0.60, 0.30), p(0.50, 0.31), p(0.30, 0.20), p(0.10, 0.12)], piel2, a)          # aleta delantera lejana
    L.poli([p(-0.36, 0.06), p(-0.56, 0.20), p(-0.50, 0.25), p(-0.30, 0.15)], piel2, a)                                # aleta trasera
    L.poli(_elipse(*p(0.0, 0.0), l * 0.46, l * 0.25), borde, a)                                                       # caparazón
    L.poli(_elipse(*p(0.0, -0.02), l * 0.43, l * 0.22), concha, a)
    for dx, dy, rx, ry in ((-0.24, -0.04, 0.10, 0.09), (-0.02, -0.07, 0.11, 0.10), (0.20, -0.05, 0.10, 0.09),
                           (-0.13, 0.09, 0.09, 0.06), (0.10, 0.09, 0.09, 0.06)):
        L.poli(_elipse(*p(dx, dy), l * rx, l * ry), placa, a)                                                         # placas
    L.poli(_elipse(*p(0.0, 0.17), l * 0.40, l * 0.06), (226, 196, 130), a)                                            # el borde claro del vientre
    L.poli([p(0.40, -0.06), p(0.52, -0.14), p(0.66, -0.13), p(0.71, -0.05), p(0.66, 0.03), p(0.52, 0.06), p(0.40, 0.04)], piel, a)  # cabeza grande
    L.poli([p(0.52, -0.14), p(0.66, -0.13), p(0.69, -0.08), p(0.54, -0.08)], piel2, a)
    L.circ(*p(0.60, -0.065), l * 0.016, (30, 26, 24), a)
    L.linea([p(0.71, -0.03), p(0.62, 0.0)], (120, 84, 50), l * 0.008, a)
    L.poli([p(0.24, 0.10), p(0.36, 0.30), p(0.52, 0.40), p(0.40, 0.42), p(0.22, 0.32), p(0.08, 0.16)], piel, a)           # aleta delantera cercana
    for dx, dy in ((0.30, 0.26), (0.36, 0.33), (0.26, 0.31), (0.42, 0.38)):
        L.circ(*p(dx, dy), l * 0.014, piel2, a)


def escena_tortuga(L, rng, n):
    L.cielo([(0, (58, 70, 124)), (0.34, (196, 118, 132)), (0.50, (250, 178, 116)), (0.56, (252, 208, 150))])     # atardecer
    _sol(L, 1240, 470, 74, (255, 232, 176))
    L.rect(0, 496, W, 660, (74, 122, 168))                                                                        # el mar
    L.rect(0, 496, W, 520, (232, 170, 132), 0.55)
    for k in range(16):                                                                                           # el reflejo del sol
        y0 = 506 + k * 9
        L.rect(1240 - 150 + k * 5 + rng.uniform(-30, 30), y0, 1240 + 150 - k * 5 + rng.uniform(-30, 30), y0 + 4, (255, 224, 170), 0.6, radio=2)
    L.poli([(0, 640), (W, 618), (W, 670), (0, 690)], (236, 240, 236), 0.9)                                        # la espuma de la orilla
    L.poli([(0, 676), (W, 656), (W, H), (0, H)], (232, 200, 150))                                                 # arena
    L.poli([(0, 676), (W, 656), (W, 700), (0, 722)], (206, 172, 124))                                             # arena mojada
    _loma(L, lambda x: 800 + 30 * math.sin(x / 300 + 1.0), (240, 212, 164))                                       # una duna suave
    for k in range(30):
        x0, y0 = rng.uniform(0, W), rng.uniform(720, 890)
        L.linea([(x0, y0), (x0 + rng.uniform(30, 90), y0 + rng.uniform(-3, 3))], (212, 180, 132), 3, 0.7)
    for k in range(13):                                                                                           # el rastro desde la orilla
        u = k / 12
        cx, cy = 1560 - 330 * u, 690 + 80 * u
        for s in (-1, 1):
            L.poli(_elipse(cx + 6 * s, cy + 26 * s, 22, 8), (196, 160, 112), 0.9)
    _tortuga(L, 1130, 745, 390, mira=-1)


# 29-12-2026 (nueva especie de pepino de mar de 5 mm en Canarias): escena «pepino_mar», fondo rocoso con algas rojas y,
# dentro de una lupa, el animal: alargado como un gusano, anaranjado y con su corona de tentáculos.
def escena_pepino_mar(L, rng, n):
    L.cielo([(0, (150, 220, 226)), (0.45, (62, 158, 190)), (1, (26, 92, 138))])                                  # agua
    for k in range(6):
        x0 = 120 + k * 270 + rng.uniform(-40, 40)
        L.poli([(x0, 0), (x0 + 70, 0), (x0 - 190, 700), (x0 - 300, 700)], (232, 250, 246), 0.09)
    _loma(L, lambda x: 700 + 40 * math.sin(x / 210) + 22 * math.sin(x / 70 + 1), (58, 66, 84))                   # roca volcánica
    _loma(L, lambda x: 780 + 26 * math.sin(x / 160 + 2), (44, 50, 66))
    for k in range(34):                                                                                           # algas rojas
        x0 = rng.uniform(0, W)
        y0 = 705 + 40 * math.sin(x0 / 210) + rng.uniform(0, 150)
        alto = rng.uniform(40, 110)
        col = ((176, 46, 70), (204, 70, 88), (150, 34, 62))[k % 3]
        L.poli([(x0 - 9, y0), (x0 - 16 + rng.uniform(-14, 14), y0 - alto), (x0 + rng.uniform(-10, 10), y0 - alto * 0.55),
                (x0 + 16 + rng.uniform(-14, 14), y0 - alto * 0.95), (x0 + 9, y0)], col, 0.95)
    cx, cy, r = 1180, 440, 270                                                                                    # la lupa
    L.linea([(cx + r * 0.72, cy + r * 0.72), (cx + r * 1.22, cy + r * 1.22)], (40, 46, 58), 46)
    L.circ(cx, cy, r + 16, (40, 46, 58))
    L.circ(cx, cy, r, (214, 240, 240))
    pts = [(cx - 220 + 340 * u, cy + 20 + 50 * math.sin(u * 3.4 + 0.3)) for u in [k / 30 for k in range(31)]]     # el cuerpo, como un gusano
    L.linea(pts, (188, 96, 52), 78)
    L.linea(pts, (244, 150, 96), 64)
    L.linea([(x, y - 12) for x, y in pts[2:-2]], (252, 196, 150), 14, 0.8)
    for k in range(3, 29, 2):                                                                                     # manchas rojizas y papilas
        x, y = pts[k]
        L.circ(x + rng.uniform(-8, 8), y + rng.uniform(-14, 18), rng.uniform(4, 7), (208, 84, 62))
    bx, by = pts[-1]
    for k in range(10):                                                                                           # la corona de tentáculos
        ang = -1.25 + k * 0.28
        ex, ey = bx + 74 * math.cos(ang), by + 74 * math.sin(ang)
        L.linea([(bx + 10, by), (ex, ey)], (250, 176, 122), 9)
        for s in (-0.5, 0.5):
            L.linea([(ex, ey), (ex + 18 * math.cos(ang + s), ey + 18 * math.sin(ang + s))], (250, 176, 122), 5)
    L.circ(cx - r * 0.45, cy - r * 0.5, 34, (255, 255, 255), 0.45)                                                # el brillo del cristal


# 29-12-2026 (rana diminuta nueva de los bosques de caliza de Samar): escena «rana», suelo de bosque con roca caliza y
# hojarasca, y una rana pequeña y parda sobre la piedra.
def _rana(L, x, y, l, mira=1, a=1.0):
    m = mira
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    piel, osc, clara = (176, 142, 96), (128, 98, 62), (224, 204, 160)
    L.poli([p(-0.30, 0.02), p(-0.52, -0.10), p(-0.60, 0.10), p(-0.44, 0.22), p(-0.20, 0.20)], osc, a)                    # muslo trasero
    L.poli([p(-0.44, 0.22), p(-0.66, 0.26), p(-0.70, 0.32), p(-0.40, 0.32)], piel, a)                                 # pie trasero
    L.poli(_elipse(*p(-0.05, 0.02), l * 0.40, l * 0.22), piel, a)                                                     # cuerpo
    L.poli(_elipse(*p(0.0, 0.12), l * 0.30, l * 0.10), clara, a)
    L.poli([p(0.22, -0.16), p(0.44, -0.14), p(0.56, -0.02), p(0.52, 0.10), p(0.30, 0.14), p(0.16, 0.04)], piel, a)        # cabeza
    L.circ(*p(0.34, -0.15), l * 0.075, osc, a)                                                                        # ojo saltón
    L.circ(*p(0.345, -0.15), l * 0.05, (236, 196, 90), a)
    L.poli(_elipse(*p(0.35, -0.15), l * 0.035, l * 0.016), (26, 22, 18), a)
    L.linea([p(0.56, 0.02), p(0.36, 0.06)], osc, l * 0.012, a)                                                        # boca
    L.poli([p(0.16, 0.12), p(0.24, 0.30), p(0.36, 0.33), p(0.38, 0.29), p(0.28, 0.24), p(0.26, 0.10)], osc, a)           # pata delantera
    for dx, dy, r in ((-0.20, -0.08, 0.035), (-0.02, -0.12, 0.03), (0.10, -0.06, 0.028), (-0.32, 0.0, 0.03), (0.02, 0.0, 0.024)):
        L.circ(*p(dx, dy), l * r, osc, a)                                                                             # manchas de camuflaje


def escena_rana(L, rng, n):
    L.cielo([(0, (222, 240, 212)), (0.5, (182, 220, 178)), (1, (132, 186, 130))])                                  # claro de selva, con bruma
    for k in range(7):                                                                                             # troncos al fondo
        x0 = 80 + k * 240 + rng.uniform(-50, 50)
        w = rng.uniform(30, 70)
        L.rect(x0, 0, x0 + w, 700, (120, 168, 132), 0.45)
    for k in range(5):
        x0 = 200 + k * 300 + rng.uniform(-60, 60)
        L.poli([(x0, 0), (x0 + 80, 0), (x0 - 120, 680), (x0 - 240, 680)], (250, 252, 230), 0.22)                   # luz entre las copas
    for k in range(16):                                                                                            # helechos
        x0, y0 = rng.uniform(0, W), rng.uniform(640, 720)
        for s in (-1, 0, 1):
            L.poli([(x0, y0), (x0 + s * 60 + rng.uniform(-10, 10), y0 - rng.uniform(70, 130)), (x0 + s * 26, y0 - 20)], (52, 122, 72), 0.9)
    _loma(L, lambda x: 700 + 20 * math.sin(x / 180), (70, 60, 44))                                                 # suelo
    L.poli([(760, 900), (800, 640), (930, 560), (1180, 540), (1420, 590), (1540, 700), (1600, 760), (1600, 900)], (198, 196, 184))   # roca caliza
    L.poli([(930, 560), (1180, 540), (1420, 590), (1300, 640), (1000, 630)], (224, 222, 210))
    for a1, b1, a2, b2 in ((900, 700, 980, 860), (1120, 660, 1100, 840), (1340, 680, 1420, 880)):
        L.linea([(a1, b1), (a2, b2)], (150, 148, 138), 6)                                                          # grietas de la caliza
    for k in range(22):                                                                                            # hojarasca
        x0, y0 = rng.uniform(0, 760), rng.uniform(740, 880)
        L.poli(_elipse(x0, y0, rng.uniform(22, 40), rng.uniform(8, 14)), ((150, 96, 48), (176, 124, 60), (120, 82, 44))[k % 3], 0.95)
    for x0 in (860, 1480):                                                                                         # musgo
        L.poli(_elipse(x0, 640 if x0 < 1000 else 690, 70, 22), (86, 140, 70))
    _rana(L, 1180, 520, 330, mira=-1)


# 29-12-2026 (el último árbol de la isla de Sable): escena «duna_caballo», dunas con hierba junto al mar, un tronco
# seco y retorcido de poco más de un metro y un caballo salvaje a su lado. Serena, sin dramatismo.
def _caballo(L, x, y, l, mira=1, col=(96, 62, 40), crin=(52, 34, 24), a=1.0):
    """Un caballo de perfil, de pie; (x, y) es el centro del tronco y l el largo del cuerpo."""
    m = mira
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    for dx in (-0.34, -0.24, 0.24, 0.33):                                                                        # patas
        L.poli([p(dx - 0.035, 0.10), p(dx + 0.035, 0.10), p(dx + 0.025, 0.60), p(dx - 0.025, 0.60)], col if dx in (-0.24, 0.33) else crin, a)
    L.poli(_elipse(*p(0.0, 0.0), l * 0.44, l * 0.20), col, a)                                                    # cuerpo
    L.poli([p(0.28, -0.14), p(0.50, -0.46), p(0.62, -0.44), p(0.44, 0.02)], col, a)                              # cuello
    L.poli([p(0.50, -0.46), p(0.60, -0.52), p(0.78, -0.34), p(0.76, -0.27), p(0.60, -0.32)], col, a)             # cabeza
    L.poli([p(0.55, -0.50), p(0.57, -0.60), p(0.61, -0.51)], col, a)                                             # oreja
    L.poli([p(0.30, -0.18), p(0.50, -0.50), p(0.44, -0.50), p(0.24, -0.16)], crin, a)                            # crin
    L.poli([p(-0.42, -0.08), p(-0.58, 0.02), p(-0.60, 0.34), p(-0.52, 0.36), p(-0.46, 0.06)], crin, a)           # cola
    L.circ(*p(0.66, -0.40), l * 0.012, (20, 16, 14), a)


def escena_duna_caballo(L, rng, n):
    L.cielo([(0, (150, 188, 214)), (0.40, (206, 224, 228)), (0.56, (236, 234, 220))])
    for k in range(5):                                                                                            # nubes largas
        x0, y0 = rng.uniform(0, W), rng.uniform(80, 300)
        L.rect(x0, y0, x0 + rng.uniform(260, 520), y0 + 26, (246, 248, 246), 0.6, radio=13)
    L.rect(0, 500, W, 600, (88, 132, 158))                                                                        # el Atlántico
    for k in range(10):
        x0, y0 = rng.uniform(0, W), rng.uniform(510, 590)
        L.rect(x0, y0, x0 + rng.uniform(80, 200), y0 + 5, (226, 238, 240), 0.6, radio=2)
    _loma(L, lambda x: 590 + 46 * math.sin(x / 330 + 0.6) + 14 * math.sin(x / 110), (228, 210, 168))              # dunas
    _loma(L, lambda x: 680 + 38 * math.sin(x / 260 + 2.2), (150, 170, 104))                                       # hierba de duna
    _loma(L, lambda x: 770 + 22 * math.sin(x / 200 + 1.0), (120, 148, 86))
    for k in range(130):                                                                                          # briznas al viento
        x0 = rng.uniform(0, W)
        y0 = 690 + 38 * math.sin(x0 / 260 + 2.2) + rng.uniform(0, 200)
        h0 = rng.uniform(22, 50)
        L.linea([(x0, y0), (x0 + h0 * 0.55, y0 - h0)], ((176, 190, 120), (132, 158, 92), (200, 204, 140))[k % 3], 3, 0.9)
    bx, by = 1010, 770                                                                                            # el tronco seco
    gris, gris2 = (150, 140, 128), (112, 104, 96)
    L.linea([(bx, by), (bx - 10, by - 80), (bx + 24, by - 150), (bx + 8, by - 210)], gris2, 30)
    L.linea([(bx, by), (bx - 10, by - 80), (bx + 24, by - 150), (bx + 8, by - 210)], gris, 20)
    for pts in ([(bx + 14, by - 120), (bx + 90, by - 170), (bx + 130, by - 160)], [(bx - 4, by - 90), (bx - 70, by - 140)],
                [(bx + 12, by - 200), (bx + 50, by - 250)]):
        L.linea(pts, gris2, 13)
        L.linea(pts, gris, 8)
    _caballo(L, 1330, 640, 380, mira=-1)                                                                          # el caballo, junto al tronco


# 29-12-2026 (las mujeres tacanas que leen las señales del bosque): escena «ave_selva», selva al anochecer con luna y
# un ave nocturna posada, erguida, en la punta de un tronco, como el guajojó.
def escena_ave_selva(L, rng, n):
    L.cielo([(0, (236, 208, 160)), (0.45, (206, 186, 150)), (1, (120, 150, 120))])                               # anochecer cálido
    L.circ(1210, 250, 120, (252, 244, 214))                                                                       # la luna, baja y grande
    L.circ(1210, 250, 150, (252, 244, 214), 0.25)
    for k, (col, base) in enumerate((((120, 158, 122), 560), ((78, 124, 92), 640), ((46, 92, 66), 730))):         # tres planos de copas
        _loma(L, lambda x, k=k, base=base: base + 34 * math.sin(x / (150 + 40 * k) + k) + 18 * math.sin(x / 47 + 2 * k), col)
    for k in range(9):                                                                                            # palmeras a contraluz
        x0 = rng.uniform(0, W)
        y0 = 650 + rng.uniform(-20, 40)
        L.linea([(x0, y0 + 160), (x0 + rng.uniform(-14, 14), y0)], (40, 78, 58), 8)
        for ang in (-2.6, -2.1, -1.57, -1.0, -0.5):
            L.linea([(x0, y0), (x0 + 70 * math.cos(ang), y0 + 70 * math.sin(ang) + 18)], (40, 78, 58), 7)
    tx = 1200                                                                                                     # el tronco tronchado
    L.poli([(tx - 44, 900), (tx - 34, 520), (tx - 10, 470), (tx + 22, 500), (tx + 36, 520), (tx + 48, 900)], (62, 50, 40))
    L.poli([(tx - 34, 520), (tx - 10, 470), (tx + 4, 520), (tx - 6, 900), (tx - 44, 900)], (84, 68, 54))
    cx, cy = tx - 4, 380                                                                                          # el ave: erguida, como una prolongación del tronco
    L.poli([(cx - 40, cy + 110), (cx - 46, cy - 10), (cx - 30, cy - 86), (cx + 6, cy - 110), (cx + 36, cy - 84), (cx + 44, cy - 6),
            (cx + 34, cy + 110)], (128, 106, 84))
    L.poli([(cx - 20, cy + 100), (cx - 6, cy + 190), (cx + 14, cy + 190), (cx + 24, cy + 100)], (104, 86, 68))    # cola
    for k in range(14):                                                                                           # plumaje moteado
        L.circ(cx + rng.uniform(-32, 30), cy + rng.uniform(-50, 100), rng.uniform(4, 8), (88, 72, 58))
    for s in (-1, 1):                                                                                             # ojos grandes
        L.circ(cx + s * 20 + 2, cy - 62, 17, (240, 200, 80))
        L.circ(cx + s * 20 + 2, cy - 62, 9, (26, 22, 18))
    L.poli([(cx - 6, cy - 44), (cx + 2, cy - 30), (cx + 10, cy - 44)], (60, 48, 40))                              # pico corto


# 30-12-2026 (el ibis crestado que vuelve a criar en libertad en China): escena «ibis», arrozal inundado entre lomas con
# pinos y dos ibis blancos de cara roja y pico largo y curvo.
def _ibis(L, x, y, l, mira=1):
    m = mira
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    for dx in (-0.12, 0.16):                                                                                      # patas rojas
        L.linea([p(dx, 0.25), p(dx + 0.03, 1.0)], (206, 70, 60), max(3, l * 0.05))
    L.poli([p(-1.0, 0.1), p(-0.55, -0.32), p(0.1, -0.42), p(0.55, -0.25), p(0.62, 0.1), p(0.25, 0.4), p(-0.4, 0.38)], (250, 246, 240))   # cuerpo
    L.poli([p(-1.0, 0.1), p(-0.5, 0.0), p(0.1, 0.12), p(-0.4, 0.38)], (244, 222, 214))                             # ala, con un punto rosado
    L.poli([p(0.3, -0.3), p(0.55, -0.95), p(0.78, -0.98), p(0.62, 0.0)], (250, 246, 240))                          # cuello
    for k in range(5):                                                                                            # la cresta, hacia atrás
        L.linea([p(0.56, -1.05), p(0.18 - k * 0.03, -1.0 + k * 0.11)], (250, 246, 240), max(3, l * 0.05))
    L.circ(*p(0.68, -1.05), l * 0.19, (250, 246, 240))
    L.circ(*p(0.76, -1.03), l * 0.13, (214, 62, 52))                                                               # la cara roja
    L.circ(*p(0.76, -1.06), l * 0.035, (30, 26, 24))
    pico = [p(0.86 + 0.75 * u, -1.0 + 0.62 * u * u) for u in [k / 12 for k in range(13)]]                          # pico largo y curvo
    L.linea(pico, (40, 38, 40), max(4, l * 0.08))
    L.circ(*pico[-1], max(3, l * 0.05), (206, 70, 60))


def escena_ibis(L, rng, n):
    L.cielo([(0, (236, 238, 226)), (0.5, (214, 230, 222)), (1, (176, 208, 196))])                                  # mañana clara
    _sol(L, 1260, 190, 70, (252, 240, 200))
    for k, (col, base) in enumerate((((168, 196, 184), 430), ((122, 164, 140), 500), ((84, 132, 104), 560))):     # lomas de las Qinling
        _loma(L, lambda x, k=k, base=base: base + 40 * math.sin(x / (190 + 50 * k) + k * 1.7) + 16 * math.sin(x / 60 + k), col)
    for k in range(16):                                                                                           # pinos en la ladera
        _abeto(L, rng.uniform(700, W), 560 + rng.uniform(-10, 30), rng.uniform(50, 90), (52, 96, 74))
    L.rect(0, 600, W, H, (150, 196, 196))                                                                          # el arrozal inundado
    for k in range(5):                                                                                            # caballones
        y0 = 640 + k * 62
        L.linea([(0, y0 + 10 * math.sin(k)), (W, y0 - 14 + 8 * math.cos(k))], (112, 148, 104), 10 + 2 * k)
    for k in range(260):                                                                                          # matas de arroz
        x0, y0 = rng.uniform(0, W), rng.uniform(615, H)
        t = 10 + (y0 - 600) / 14
        L.linea([(x0, y0), (x0 + rng.uniform(-4, 4), y0 - t)], (96, 160, 92), 3)
    _ibis(L, 1120, 660, 150, 1)
    _ibis(L, 760, 640, 96, -1)
    L.poli([(1040, 812), (1200, 806), (1210, 818), (1050, 824)], (120, 170, 172), 0.6)                             # reflejo


# 30-12-2026 (los arrecifes de esponjas de cristal de la Columbia Británica): escena «esponjas», fondo marino con
# esponjas en forma de copa y de dedos, pálidas y anaranjadas, y peces de roca entre ellas.
def _esponja(L, rng, x, y, alto, col, borde):
    a = alto
    L.poli([(x - a * 0.16, y), (x - a * 0.42, y - a * 0.95), (x - a * 0.2, y - a * 1.02), (x + a * 0.22, y - a * 1.0),
            (x + a * 0.44, y - a * 0.92), (x + a * 0.18, y)], col)
    L.poli([(x - a * 0.42, y - a * 0.95), (x - a * 0.2, y - a * 1.02), (x + a * 0.22, y - a * 1.0), (x + a * 0.44, y - a * 0.92),
            (x + a * 0.2, y - a * 0.84), (x - a * 0.2, y - a * 0.86)], borde)                                      # la boca de la copa
    for k in range(int(a / 9)):                                                                                   # poros
        L.circ(x + rng.uniform(-0.22, 0.24) * a, y - rng.uniform(0.1, 0.8) * a, rng.uniform(2, 5), borde, 0.8)


def escena_esponjas(L, rng, n):
    L.cielo([(0, (190, 230, 226)), (0.55, (128, 198, 206)), (1, (40, 104, 136))])                                     # agua, más oscura al fondo
    for k in range(5):
        x0 = 200 + k * 300 + rng.uniform(-40, 40)
        L.poli([(x0, 0), (x0 + 60, 0), (x0 - 160, 620), (x0 - 250, 620)], (232, 250, 246), 0.07)
    _loma(L, lambda x: 690 + 50 * math.sin(x / 260 + 1) + 20 * math.sin(x / 80), (40, 78, 100))                    # el montículo del arrecife
    _loma(L, lambda x: 770 + 30 * math.sin(x / 170 + 2), (28, 58, 80))
    cols = (((246, 226, 170), (206, 170, 104)), ((244, 196, 128), (204, 136, 70)), ((250, 240, 214), (214, 196, 150)))
    lista = []
    for k in range(20):                                                                                           # las esponjas, de lejos a cerca
        x0 = rng.uniform(40, W - 40)
        y0 = 705 + 50 * math.sin(x0 / 260 + 1) + rng.uniform(0, 150)
        lista.append((y0, x0, rng.uniform(70, 130) + (y0 - 700) * 0.45, k))
    for y0, x0, alto, k in sorted(lista):
        c, b = cols[k % 3]
        if k % 4 == 3:                                                                                            # de dedos
            for d in (-0.6, -0.2, 0.2, 0.6):
                L.linea([(x0, y0), (x0 + d * alto * 0.5, y0 - alto * (0.9 - abs(d) * 0.3))], c, alto * 0.14)
                L.circ(x0 + d * alto * 0.5, y0 - alto * (0.9 - abs(d) * 0.3), alto * 0.07, b)
        else:
            _esponja(L, rng, x0, y0, alto, c, b)
    for k in range(7):                                                                                            # peces de roca
        x0, y0, l = rng.uniform(560, W - 80), rng.uniform(330, 600), rng.uniform(34, 58)
        m = 1 if k % 2 else -1
        col = ((214, 96, 62), (188, 74, 56))[k % 2]
        L.poli([(x0 - m * l, y0), (x0 - m * l * 0.3, y0 - l * 0.42), (x0 + m * l * 0.7, y0 - l * 0.1), (x0 + m * l * 0.7, y0 + l * 0.14),
                (x0 - m * l * 0.3, y0 + l * 0.38)], col)
        L.poli([(x0 + m * l * 0.6, y0), (x0 + m * l * 1.1, y0 - l * 0.34), (x0 + m * l * 1.1, y0 + l * 0.34)], col)
        L.circ(x0 - m * l * 0.62, y0 - l * 0.06, l * 0.07, (26, 22, 18))


# 30-12-2026 (los lagos glaciares vigilados en Shimla): escena «lago_glaciar», cordillera nevada con una lengua de hielo que
# baja hasta un lago turquesa retenido por una morrena de piedras.
def escena_lago_glaciar(L, rng, n):
    L.cielo([(0, (232, 238, 246)), (0.55, (208, 222, 238)), (1, (186, 204, 226))])
    _nube(L, 1040, 170, 36, (250, 251, 253), 0.8)
    _cordillera(L, [(520, 900), (720, 560), (860, 470), (960, 520), (1130, 330), (1260, 440), (1400, 300), (1520, 400), (1700, 900)],
                (176, 190, 212), (156, 172, 198), nieve=(246, 249, 253), alto_nieve=90)
    _cordillera(L, [(700, 900), (900, 560), (1010, 430), (1100, 500), (1270, 250), (1420, 420), (1500, 360), (1640, 520), (1720, 900)],
                (112, 126, 152), (90, 104, 134), nieve=(255, 255, 255), alto_nieve=130)
    L.poli([(1235, 330), (1305, 330), (1380, 470), (1330, 560), (1250, 640), (1120, 640), (1170, 560), (1215, 450)], (232, 242, 250))   # la lengua del glaciar
    for k in range(7):                                                                                           # grietas
        y0 = 370 + k * 36
        L.linea([(1225 - k * 12, y0), (1300 + k * 8, y0 + 10)], (176, 204, 226), 4)
    L.poli([(1120, 640), (1250, 640), (1262, 664), (1110, 664)], (198, 224, 240))                                 # el frente de hielo
    _loma(L, lambda x: 640 + 150 * (1 - _sube(x, 300, 700)) + 10 * math.sin(x / 120), (150, 150, 152))           # la ladera de roca
    L.poli(_elipse(1180, 700, 300, 46), (64, 176, 186))                                                           # el lago
    L.poli(_elipse(1150, 692, 200, 22), (120, 208, 212), 0.6)
    for x0, y0, r in ((1090, 676, 12), (1230, 690, 9), (1160, 712, 7)):                                           # témpanos
        L.poli([(x0 - r, y0), (x0 - r * 0.3, y0 - r), (x0 + r, y0 - r * 0.4), (x0 + r * 0.8, y0)], (244, 250, 254))
    _loma(L, lambda x: 742 + 26 * math.sin(x / 90) + 70 * (1 - _sube(x, 500, 500)), (124, 120, 118))   # la morrena que lo retiene
    for k in range(120):                                                                                         # piedras
        x0 = rng.uniform(560, W)
        y0 = rng.uniform(760, H)
        r = rng.uniform(4, 15)
        L.poli([(x0 - r, y0), (x0 - r * 0.4, y0 - r * 0.8), (x0 + r * 0.7, y0 - r * 0.6), (x0 + r, y0)], ((150, 146, 142), (98, 96, 96), (176, 172, 168))[k % 3])


# 30-12-2026 (el día con más tornados de Alemania): escena «tornado», nube oscura de la que baja un embudo hasta un campo
# llano con un pueblo y su iglesia.
def escena_tornado(L, rng, n):
    L.cielo([(0, (232, 236, 242)), (0.6, (206, 214, 226)), (1, (184, 194, 208))])
    for x0, y0, r in ((980, 150, 150), (1160, 110, 190), (1370, 130, 200), (1540, 170, 160), (1250, 210, 170), (1080, 230, 120), (1460, 240, 130)):   # la base de la tormenta
        L.circ(x0, y0, r, (150, 160, 184))
    for x0, y0, r in ((1040, 120, 140), (1220, 70, 190), (1420, 90, 190), (1560, 130, 150), (1300, 170, 150)):
        L.circ(x0, y0, r, (70, 78, 108))
    L.rect(1040, 0, W, 90, (70, 78, 108))
    izq = [(1180 + 0, 250), (1215, 330), (1238, 410), (1250, 490), (1268, 570), (1262, 640), (1268, 700)]         # el embudo, que se estrecha y se tuerce
    der = [(1430, 250), (1372, 330), (1338, 410), (1318, 490), (1318, 570), (1302, 640), (1296, 700)]
    L.poli(izq + der[::-1], (92, 100, 128))
    L.poli([izq[0], izq[1], izq[2], (1290, 410), (1300, 330), (1310, 250)], (112, 120, 148))
    for k in range(9):                                                                                           # bandas de giro
        t = k / 9
        y0 = 270 + t * 400
        a = 1195 + t * 72
        b = 1418 - t * 118
        L.linea([(a, y0), ((a + b) / 2, y0 + 14), (b, y0 + 4)], (60, 66, 94), 4)
    _loma(L, lambda x: 700 + 60 * (1 - _sube(x, 300, 800)) + 8 * math.sin(x / 150), (170, 182, 130))               # campos
    _loma(L, lambda x: 760 + 40 * (1 - _sube(x, 300, 800)) + 6 * math.sin(x / 110 + 1), (136, 156, 104))
    for k in range(26):                                                                                          # polvo y restos al pie
        x0, y0 = 1282 + rng.uniform(-110, 110), 700 + rng.uniform(-70, 14)
        L.circ(x0, y0, rng.uniform(8, 26), (150, 140, 124), 0.5)
    for k in range(14):
        x0, y0 = 1282 + rng.uniform(-150, 150), rng.uniform(560, 690)
        L.linea([(x0, y0), (x0 + rng.uniform(-14, 14), y0 + rng.uniform(-8, 8))], (84, 76, 70), 4)
    for x0, w, h, col in ((900, 70, 50, (236, 226, 208)), (980, 60, 44, (226, 214, 198)), (1500, 76, 52, (236, 226, 208)), (1420, 56, 40, (226, 214, 198))):   # el pueblo
        y0 = 712
        L.rect(x0, y0 - h, x0 + w, y0, col)
        L.poli([(x0 - 8, y0 - h), (x0 + w / 2, y0 - h - 34), (x0 + w + 8, y0 - h)], (150, 78, 62))
    L.rect(1052, 630, 1082, 712, (236, 226, 208))                                                                 # la iglesia
    L.poli([(1046, 630), (1067, 570), (1088, 630)], (84, 92, 112))
    L.rect(1082, 668, 1150, 712, (226, 214, 198))
    L.poli([(1076, 668), (1116, 640), (1156, 668)], (150, 78, 62))


# 31-12-2026 (los guepardos reintroducidos en la India): escena «guepardo», llanura seca con acacias y una hembra de
# guepardo con dos crías.
def _guepardo(L, rng, x, y, l, mira=1, cria=False):
    m = mira
    oro, claro, osc = (208, 140, 62), (246, 228, 190), (46, 36, 30)
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    cola = [p(-1.0, -0.42), p(-1.35, -0.3), p(-1.6, -0.05), p(-1.72, 0.2), p(-1.6, 0.36)]                           # cola larga
    L.linea(cola, oro, max(5, l * 0.1))
    L.linea(cola[-2:], osc, max(5, l * 0.1))
    for dx, ex in ((-0.86, -0.96), (-0.66, -0.6), (0.5, 0.44), (0.7, 0.8)):                                        # patas finas y largas
        L.linea([p(dx, -0.1), p((dx + ex) / 2, 0.42), p(ex, 0.9)], oro, max(5, l * 0.11))
    L.poli([p(-1.05, -0.48), p(-0.6, -0.62), p(0.2, -0.6), p(0.72, -0.7), p(0.86, -0.3), p(0.6, 0.02), p(0.0, -0.12), p(-0.5, -0.02), p(-1.0, -0.1)], oro)   # cuerpo esbelto, vientre recogido
    L.poli([p(0.6, 0.02), p(0.0, -0.12), p(-0.5, -0.02), p(-0.3, -0.16), p(0.2, -0.24), p(0.66, -0.16)], claro)
    L.poli([p(0.6, -0.68), p(0.9, -1.0), p(1.1, -0.9), p(0.9, -0.36)], oro)                                         # cuello
    L.circ(*p(1.04, -1.0), l * (0.24 if cria else 0.2), oro)                                                       # cabeza pequeña
    L.circ(*p(1.2, -0.94), l * 0.11, claro)
    L.poli([p(0.9, -1.14), p(0.92, -1.3), p(1.04, -1.2)], osc)                                                      # orejas
    L.poli([p(1.06, -1.2), p(1.14, -1.32), p(1.2, -1.14)], osc)
    L.circ(*p(1.1, -1.03), l * 0.035, osc)
    L.linea([p(1.11, -1.0), p(1.16, -0.9), p(1.2, -0.84)], osc, max(3, l * 0.035))                                  # la lágrima negra
    L.circ(*p(1.3, -0.95), l * 0.035, osc)
    for k in range(int(46 * (0.6 if cria else 1))):                                                                # manchas
        dx, dy = rng.uniform(-0.98, 0.8), rng.uniform(-0.58, -0.16)
        L.circ(*p(dx, dy), l * rng.uniform(0.022, 0.04), osc)
    if cria:                                                                                                       # el manto claro del lomo de las crías
        L.linea([p(-0.9, -0.52), p(-0.2, -0.64), p(0.6, -0.7), p(0.9, -1.02)], (214, 208, 196), max(5, l * 0.1))


def escena_guepardo(L, rng, n):
    L.cielo([(0, (244, 234, 208)), (0.55, (240, 222, 180)), (1, (232, 206, 150))])
    _sol(L, 1330, 230, 80, (252, 240, 196))
    _loma(L, lambda x: 560 + 30 * math.sin(x / 300 + 1), (206, 190, 138))
    for x0, a in ((930, 150), (1500, 190), (1210, 110)):                                                           # acacias de copa plana
        L.linea([(x0, 600), (x0 + 8, 600 - a)], (92, 74, 56), 12)
        L.poli(_elipse(x0 + 8, 600 - a - 14, a * 0.8, a * 0.2), (112, 132, 84))
        L.poli(_elipse(x0 - a * 0.3, 600 - a + 4, a * 0.4, a * 0.13), (124, 144, 92))
    _loma(L, lambda x: 640 + 22 * math.sin(x / 220), (226, 206, 146))
    _loma(L, lambda x: 760 + 16 * math.sin(x / 160 + 2), (212, 188, 124))
    _guepardo(L, rng, 1130, 660, 150, 1)
    _guepardo(L, rng, 800, 720, 70, 1, cria=True)
    _guepardo(L, rng, 1420, 730, 66, -1, cria=True)
    for k in range(240):                                                                                          # hierba seca
        x0, y0 = rng.uniform(0, W), rng.uniform(700, H)
        L.linea([(x0, y0), (x0 + rng.uniform(-8, 8), y0 - rng.uniform(16, 44))], ((226, 196, 124), (188, 152, 84))[k % 2], 3)


# 31-12-2026 (los tapires que vuelven a la Mata Atlántica de Río): escena «tapir», claro de selva con un tapir adulto de
# cuerpo robusto y trompa corta, y helechos en primer plano.
def _tapir(L, x, y, l, mira=1):
    m = mira
    gris, osc, claro = (112, 98, 92), (82, 70, 66), (150, 136, 128)
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    for dx in (-0.72, -0.5, 0.42, 0.62):                                                                           # patas cortas y gruesas
        L.poli([p(dx - 0.09, 0.0), p(dx + 0.09, 0.0), p(dx + 0.08, 0.62), p(dx - 0.08, 0.62)], osc if dx in (-0.5, 0.42) else gris)
    L.poli(_elipse(x - m * 0.05 * l, y - 0.22 * l, 0.92 * l, 0.44 * l), gris)                                       # cuerpo de barril
    L.poli(_elipse(x - m * 0.7 * l, y - 0.28 * l, 0.34 * l, 0.4 * l), gris)                                         # grupa redonda
    L.poli([p(0.6, -0.56), p(1.0, -0.62), p(1.28, -0.42), p(1.42, -0.2), p(1.36, 0.0), p(1.22, -0.06), p(1.0, -0.02), p(0.7, 0.06)], gris)   # cabeza alargada
    L.poli([p(1.36, -0.24), p(1.5, -0.12), p(1.52, 0.1), p(1.42, 0.16), p(1.34, 0.0)], osc)                          # la trompa corta, hacia abajo
    L.linea([p(0.3, -0.62), p(0.62, -0.6), p(0.9, -0.6)], osc, max(4, l * 0.06))                                    # la crin corta del cuello
    L.poli([p(0.84, -0.54), p(0.88, -0.76), p(1.02, -0.58)], osc)                                                   # oreja con el borde claro
    L.linea([p(0.88, -0.76), p(1.02, -0.58)], (236, 230, 222), max(3, l * 0.03))                                   # la crin corta del cuello
    L.circ(*p(1.1, -0.36), l * 0.035, (24, 20, 18))
    L.poli(_elipse(x + m * 0.1 * l, y - 0.02 * l, 0.5 * l, 0.12 * l), claro, 0.5)


def escena_tapir(L, rng, n):
    L.cielo([(0, (226, 240, 220)), (0.5, (190, 222, 186)), (1, (130, 184, 136))])
    for k in range(6):                                                                                            # luz entre los árboles
        x0 = 150 + k * 280 + rng.uniform(-40, 40)
        L.poli([(x0, 0), (x0 + 70, 0), (x0 - 120, 640), (x0 - 220, 640)], (250, 252, 226), 0.1)
    for k in range(9):                                                                                            # troncos del fondo
        x0 = 900 + k * 84 + rng.uniform(-24, 24)
        a = rng.uniform(16, 34)
        L.rect(x0, 0, x0 + a, 640, (86, 116, 92))
    for k in range(14):                                                                                           # copas
        L.circ(rng.uniform(980, W), rng.uniform(-20, 130), rng.uniform(90, 150), (72, 132, 88), 0.9)
    _loma(L, lambda x: 640 + 14 * math.sin(x / 200), (92, 142, 86))
    _loma(L, lambda x: 720 + 12 * math.sin(x / 140 + 1), (70, 118, 70))
    _tapir(L, 1140, 650, 190, 1)
    for k in range(13):                                                                                           # helechos
        x0 = 620 + k * 82 + rng.uniform(-20, 20)
        y0 = rng.uniform(800, 880)
        for d in (-1, -0.5, 0, 0.5, 1):
            L.linea([(x0, y0), (x0 + d * 60, y0 - 90 + abs(d) * 46)], ((60, 128, 72), (44, 104, 60))[k % 2], 7)
    _loma(L, lambda x: 850 + 10 * math.sin(x / 90), (52, 98, 58))


# 31-12-2026 (los gatos monteses que crían en Inglaterra): escena «gato_montes», claro de bosque de robles con una gata
# montesa rayada, de cola gruesa y anillada, y dos crías.
def _gato_montes(L, x, y, l, mira=1, cria=False):
    m = mira
    pelo, claro, osc = (158, 138, 108), (206, 192, 164), (52, 44, 38)
    def p(dx, dy):
        return (x + m * dx * l, y + dy * l)
    cola = [p(-0.9, -0.3), p(-1.2, -0.2), p(-1.42, 0.02), p(-1.52, 0.28)]                                          # cola gruesa, de punta roma
    L.linea(cola, pelo, max(8, l * 0.2))
    for k in (0.35, 0.6, 0.85):                                                                                   # anillos negros
        a = cola[1][0] + (cola[3][0] - cola[1][0]) * k, cola[1][1] + (cola[3][1] - cola[1][1]) * k
        L.circ(a[0], a[1], max(5, l * 0.1), osc)
    L.circ(*cola[-1], max(5, l * 0.11), osc)
    for dx in (-0.72, -0.5, 0.4, 0.6):                                                                             # patas
        L.poli([p(dx - 0.1, -0.1), p(dx + 0.1, -0.1), p(dx + 0.06, 0.46), p(dx + 0.12, 0.5), p(dx - 0.06, 0.5)], pelo)
        L.linea([p(dx - 0.05, 0.2), p(dx + 0.06, 0.2)], osc, max(2, l * 0.025))
    L.poli(_elipse(x - m * 0.08 * l, y - 0.28 * l, 0.86 * l, 0.36 * l), pelo)                                       # cuerpo robusto
    L.poli(_elipse(x + m * 0.05 * l, y - 0.1 * l, 0.5 * l, 0.12 * l), claro, 0.6)
    for k in range(7):                                                                                            # rayas oscuras y nítidas
        dx = -0.7 + k * 0.2
        L.linea([p(dx, -0.56 + 0.1 * abs(k - 3) / 3), p(dx + 0.06, -0.36), p(dx + 0.01, -0.16)], osc, max(3, l * 0.03))
    r = 0.36 if cria else 0.31
    L.circ(*p(0.86, -0.66), l * r, pelo)                                                                           # cabeza ancha
    L.poli([p(0.62, -0.84), p(0.66, -1.12), p(0.86, -0.94)], pelo)                                                  # orejas
    L.poli([p(0.9, -0.94), p(1.08, -1.12), p(1.12, -0.82)], pelo)
    L.circ(*p(0.96, -0.52), l * 0.13, claro)
    for dx in (0.74, 1.0):                                                                                         # ojos ámbar
        L.circ(*p(dx, -0.7), l * 0.055, (222, 170, 60))
        L.circ(*p(dx, -0.7), l * 0.022, (20, 18, 16))
    L.poli([p(0.9, -0.56), p(0.98, -0.56), p(0.94, -0.5)], (150, 90, 84))
    for dx in (0.72, 0.84, 0.96):                                                                                  # rayas de la frente
        L.linea([p(dx, -0.96), p(dx + 0.02, -0.8)], osc, max(2, l * 0.025))


def escena_gato_montes(L, rng, n):
    L.cielo([(0, (236, 240, 216)), (0.5, (204, 222, 180)), (1, (148, 180, 124))])
    for k in range(5):                                                                                            # luz entre las ramas
        x0 = 260 + k * 300 + rng.uniform(-40, 40)
        L.poli([(x0, 0), (x0 + 60, 0), (x0 - 130, 660), (x0 - 220, 660)], (252, 250, 222), 0.1)
    for x0, a in ((1480, 70), (980, 44), (1290, 30)):                                                              # robles
        L.poli([(x0 - a, 700), (x0 - a * 0.6, 200), (x0 - a * 0.8, 0), (x0 + a * 0.8, 0), (x0 + a * 0.6, 200), (x0 + a, 700)], (96, 80, 62))
        L.linea([(x0, 260), (x0 - a * 3, 120)], (96, 80, 62), a * 0.4)
        L.linea([(x0, 320), (x0 + a * 2.6, 170)], (96, 80, 62), a * 0.36)
    for k in range(16):                                                                                           # hojas
        L.circ(rng.uniform(900, W), rng.uniform(-30, 120), rng.uniform(70, 130), (104, 146, 84), 0.85)
    _loma(L, lambda x: 660 + 16 * math.sin(x / 210), (120, 158, 92))
    _loma(L, lambda x: 740 + 12 * math.sin(x / 150 + 1), (96, 134, 76))
    _gato_montes(L, 1150, 690, 150, 1)
    _gato_montes(L, 740, 770, 64, 1, cria=True)
    _gato_montes(L, 1420, 770, 60, -1, cria=True)
    for k in range(200):                                                                                          # hierba
        x0, y0 = rng.uniform(0, W), rng.uniform(790, H)
        L.linea([(x0, y0), (x0 + rng.uniform(-6, 6), y0 - rng.uniform(14, 36))], ((84, 128, 68), (62, 104, 54))[k % 2], 3)


# 01-01-2027 (la previsión del quinto blanqueamiento mundial de corales): escena «coral», arrecife somero con corales
# ramificados y de cúpula; los de la derecha, blancos, y los demás todavía con color.
def _coral_rama(L, rng, x, y, alto, col, nivel=3, ang=-90.0):
    if nivel == 0 or alto < 10:
        L.circ(x, y, max(4, alto * 0.16), col)
        return
    x1 = x + alto * math.cos(math.radians(ang))
    y1 = y + alto * math.sin(math.radians(ang))
    L.linea([(x, y), (x1, y1)], col, max(5, alto * 0.16))
    for d in (-28, 24):
        _coral_rama(L, rng, x1, y1, alto * 0.68, col, nivel - 1, ang + d + rng.uniform(-8, 8))


def escena_coral(L, rng, n):
    L.cielo([(0, (200, 236, 236)), (0.5, (128, 208, 214)), (1, (50, 138, 162))])                                   # agua clara y poco profunda
    for k in range(6):
        x0 = 180 + k * 280 + rng.uniform(-40, 40)
        L.poli([(x0, 0), (x0 + 70, 0), (x0 - 140, 660), (x0 - 240, 660)], (244, 252, 246), 0.09)
    _loma(L, lambda x: 720 + 40 * math.sin(x / 240 + 1) + 14 * math.sin(x / 70), (190, 176, 150))                  # fondo de arena y roca
    _loma(L, lambda x: 800 + 24 * math.sin(x / 150 + 2), (160, 146, 124))
    vivos = ((232, 112, 96), (240, 164, 80), (176, 108, 168), (96, 168, 132))
    blanco, sombra = (250, 248, 240), (222, 220, 210)
    piezas = []
    for k in range(15):
        x0 = 620 + k * 66 + rng.uniform(-18, 18)
        piezas.append((740 + 40 * math.sin(x0 / 240 + 1) + rng.uniform(0, 70), x0, k))
    for y0, x0, k in sorted(piezas):
        muerto = x0 > 1090 + rng.uniform(-60, 60)                                                                  # el blanqueamiento avanza desde la derecha
        col = blanco if muerto else vivos[k % 4]
        if k % 3 == 0:                                                                                            # coral de cúpula
            r = rng.uniform(46, 76)
            L.poli([q for q in _elipse(x0, y0, r, r * 0.7) if q[1] <= y0 + 1], col)
            for j in range(5):
                L.linea([(x0 - r * 0.7 + j * r * 0.35, y0 - r * 0.1), (x0 - r * 0.6 + j * r * 0.3, y0 - r * 0.5)], sombra if muerto else (250, 240, 220), 3)
        else:
            _coral_rama(L, rng, x0, y0 + 10, rng.uniform(64, 96), col)
    for k in range(6):                                                                                            # peces, solo sobre la parte viva
        x0, y0, l = rng.uniform(640, 1040), rng.uniform(430, 640), rng.uniform(22, 34)
        m = 1 if k % 2 else -1
        col = ((250, 200, 60), (60, 120, 200))[k % 2]
        L.poli([(x0 - m * l, y0), (x0, y0 - l * 0.45), (x0 + m * l * 0.7, y0), (x0, y0 + l * 0.45)], col)
        L.poli([(x0 + m * l * 0.6, y0), (x0 + m * l * 1.1, y0 - l * 0.4), (x0 + m * l * 1.1, y0 + l * 0.4)], col)


# 01-01-2027 (el pato de alas blancas de Assam en los humedales restaurados de Nameri): escena «pato», laguna
# tranquila dentro de la selva con un pato oscuro de cabeza blanca moteada y mancha blanca en el ala.
def _pato(L, x, y, l, mira=1):
    m = mira
    oscuro, ala, blanco, pico = (46, 52, 44), (236, 236, 226), (240, 238, 228), (226, 170, 60)
    L.poli(_elipse(x, y, l * 0.5, l * 0.2), oscuro)                                                                # cuerpo sobre el agua
    L.poli([(x - m * l * 0.42, y - l * 0.1), (x - m * l * 0.66, y - l * 0.2), (x - m * l * 0.4, y + l * 0.08)], oscuro)  # cola
    L.poli(_elipse(x - m * l * 0.04, y - l * 0.06, l * 0.24, l * 0.09), ala)                                       # mancha blanca del ala
    L.poli([(x + m * l * 0.26, y - l * 0.08), (x + m * l * 0.3, y - l * 0.44), (x + m * l * 0.44, y - l * 0.44), (x + m * l * 0.44, y - l * 0.02)], blanco)  # cuello
    L.circ(x + m * l * 0.4, y - l * 0.48, l * 0.11, blanco)                                                        # cabeza
    for dx, dy in ((0.34, -0.34), (0.4, -0.24), (0.36, -0.52), (0.44, -0.4), (0.33, -0.18)):                       # motas oscuras
        L.circ(x + m * l * dx, y + l * dy, l * 0.016, oscuro)
    L.poli([(x + m * l * 0.48, y - l * 0.52), (x + m * l * 0.68, y - l * 0.46), (x + m * l * 0.48, y - l * 0.42)], pico)
    L.circ(x + m * l * 0.43, y - l * 0.5, l * 0.018, (30, 30, 30))


def escena_pato(L, rng, n):
    L.cielo([(0, (232, 240, 214)), (0.45, (196, 224, 186)), (1, (120, 176, 140))])                                # claro de selva
    _sol(L, 1240, 170, 64, (252, 244, 204))
    for k, (col, base) in enumerate((((150, 196, 150), 380), ((96, 156, 110), 450), ((56, 116, 80), 520))):       # selva al fondo
        _loma(L, lambda x, k=k, base=base: base + 34 * math.sin(x / (120 + 40 * k) + k * 2.1) + 18 * math.sin(x / 44 + k), col)
    for k in range(9):                                                                                            # troncos altos a la derecha
        x0 = 980 + k * 72 + rng.uniform(-14, 14)
        L.rect(x0, 300 + rng.uniform(0, 80), x0 + 16, 580, (70, 60, 44))
        L.circ(x0 + 8, 300 + rng.uniform(-10, 60), rng.uniform(60, 90), (44, 104, 70))
    L.rect(0, 570, W, H, (112, 168, 160))                                                                          # la laguna
    for k in range(7):
        y0 = 610 + k * 42
        L.linea([(rng.uniform(0, 300), y0), (rng.uniform(W - 500, W), y0 + rng.uniform(-6, 6))], (150, 196, 186), 3)
    for k in range(70):                                                                                           # carrizo en la orilla
        x0 = rng.uniform(900, W)
        L.linea([(x0, 580), (x0 + rng.uniform(-8, 8), 580 - rng.uniform(20, 56))], (88, 136, 76), 4)
    for k in range(6):                                                                                            # hojas flotantes
        x0, y0 = rng.uniform(620, 1500), rng.uniform(810, 870)
        L.poli(_elipse(x0, y0, rng.uniform(26, 40), 9), (86, 146, 96))
    _pato(L, 1080, 730, 300, 1)
    _pato(L, 1420, 632, 140, -1)
    for cx, cy, r in ((1080, 756, 190), (1420, 646, 90)):                                                          # ondas
        L.linea([(cx - r, cy + 16), (cx + r, cy + 16)], (170, 208, 200), 4)


# 01-01-2027 (Bélgica cierra su año más cálido desde 1833): escena «casas_calor», hilera de casas de hastial
# escalonado, como las de las plazas de Flandes y Bruselas, bajo un sol grande y una curva de temperatura que sube.
def _casa_hastial(L, x, base, ancho, alto, col, oscuro):
    L.rect(x, base - alto, x + ancho, base, col)
    pasos, cx = 4, x + ancho / 2
    for k in range(pasos):                                                                                         # el hastial en escalera
        m = ancho / 2 * (1 - (k + 1) / (pasos + 1))
        y1 = base - alto - k * 22
        L.rect(cx - m, y1 - 22, cx + m, y1, col)
    filas = max(2, int(alto // 70))
    for f in range(filas):                                                                                        # ventanas
        for c in range(3):
            wx = x + ancho * (0.16 + 0.27 * c)
            wy = base - alto + 26 + f * 64
            L.rect(wx, wy, wx + ancho * 0.14, wy + 38, oscuro)
    L.rect(cx - ancho * 0.1, base - 56, cx + ancho * 0.1, base, oscuro)                                            # puerta


def escena_casas_calor(L, rng, n):
    L.cielo([(0, (255, 240, 206)), (0.55, (253, 214, 150)), (1, (244, 168, 104))])
    _sol(L, 1330, 210, 120, (255, 226, 140))
    pts = []                                                                                                      # la temperatura, de 1833 a hoy: plana y al final hacia arriba
    for k in range(60):
        t = k / 59
        x0 = 880 + t * 680
        y0 = 500 - 30 * t - 170 * t ** 4 + 14 * math.sin(k * 1.7) * (1 - 0.5 * t)
        pts.append((x0, y0))
    L.linea(pts, (206, 70, 44), 7)
    L.circ(pts[-1][0], pts[-1][1], 15, (206, 70, 44))
    cols = (((196, 110, 70), (96, 48, 34)), ((226, 176, 110), (120, 78, 44)), ((170, 84, 60), (84, 38, 30)), ((214, 150, 92), (110, 66, 40)), ((188, 98, 64), (92, 44, 32)))
    x0 = 640
    k = 0
    while x0 < W:
        ancho, alto = rng.uniform(120, 160), rng.uniform(170, 260)
        col, oscuro = cols[k % len(cols)]
        _casa_hastial(L, x0, 800, ancho, alto, col, oscuro)
        x0 += ancho + 4
        k += 1
    L.rect(0, 800, W, H, (122, 62, 44))                                                                            # el empedrado de la plaza
    for k in range(9):
        L.linea([(0, 816 + k * 11), (W, 816 + k * 11)], (140, 76, 54), 2)


# 02-01-2027 (la rotación de la Tierra reconstruida con anillos de árboles): escena «anillos», el corte de un
# tronco con sus anillos de crecimiento delante de un bosque.
def escena_anillos(L, rng, n):
    L.cielo([(0, (236, 240, 218)), (0.6, (206, 224, 190)), (1, (150, 186, 140))])
    _loma(L, lambda x: 470 + 30 * math.sin(x / 210 + 1), (150, 190, 150))
    for k in range(11):
        x0 = 900 + k * 66 + rng.uniform(-14, 14)
        _abeto(L, x0, 560 + rng.uniform(-20, 30), rng.uniform(150, 240), (74, 122, 86))
    _loma(L, lambda x: 640 + 26 * math.sin(x / 260), (96, 140, 92))
    cx, cy, r = 1180, 520, 270
    L.poli(_elipse(cx, cy, r + 26, (r + 26) * 0.94), (96, 66, 44))                                                  # corteza
    L.poli(_elipse(cx, cy, r, r * 0.94), (232, 200, 150))                                                           # madera
    k, rr = 0, r - 12
    while rr > 10:                                                                                                # anillos, unos anchos y otros estrechos
        pts = _elipse(cx + 6 * math.sin(k), cy + 4 * math.cos(k * 1.3), rr, rr * 0.94)
        L.linea(pts + [pts[0]], (176, 128, 84) if k % 2 else (196, 152, 104), 4 if k % 5 == 0 else 2)
        rr -= rng.uniform(9, 22)
        k += 1
    L.circ(cx + 4, cy + 2, 7, (140, 96, 60))
    L.linea([(cx + 20, cy - 6), (cx + r * 0.72, cy - r * 0.3)], (150, 100, 64), 3)                                 # una grieta


# 02-01-2027 (científicos de Vigo repiten una campaña antártica de 1995): escena «buque_polar», un buque
# oceanográfico entre témpanos.
def escena_buque_polar(L, rng, n):
    L.cielo([(0, (226, 238, 246)), (0.55, (200, 222, 238)), (1, (160, 196, 222))])
    for base, col in ((520, (238, 244, 250)), (560, (214, 230, 242))):                                             # montañas heladas al fondo
        pts = [(600, 620)]
        x0 = 600
        while x0 < W:
            pts.append((x0, base - rng.uniform(40, 170)))
            x0 += rng.uniform(70, 130)
        pts += [(W, 620)]
        L.poli(pts, col)
    L.rect(0, 610, W, H, (52, 96, 140))                                                                            # el mar
    for k in range(8):
        y0 = 640 + k * 34
        L.linea([(rng.uniform(0, 200), y0), (W, y0 + rng.uniform(-5, 5))], (80, 126, 168), 3)
    for x0, y0, a in ((720, 700, 90), (1480, 760, 120), (900, 830, 60)):                                            # témpanos
        L.poli([(x0 - a, y0), (x0 - a * 0.6, y0 - a * 0.7), (x0 - a * 0.1, y0 - a * 0.45), (x0 + a * 0.3, y0 - a * 0.9), (x0 + a, y0)], (244, 250, 254))
        L.poli([(x0 - a, y0), (x0 + a, y0), (x0 + a * 0.7, y0 + a * 0.2), (x0 - a * 0.7, y0 + a * 0.2)], (190, 220, 238))
    x0, y0 = 1120, 690                                                                                             # el buque
    L.poli([(x0 - 230, y0 - 50), (x0 + 250, y0 - 50), (x0 + 200, y0 + 20), (x0 - 200, y0 + 20)], (34, 58, 96))      # casco
    L.rect(x0 - 200, y0 - 56, x0 + 236, y0 - 44, (214, 84, 60))                                                    # franja
    L.rect(x0 - 40, y0 - 130, x0 + 140, y0 - 56, (244, 246, 248))                                                  # superestructura
    L.rect(x0 + 10, y0 - 176, x0 + 110, y0 - 130, (244, 246, 248))
    for k in range(5):
        L.rect(x0 - 24 + k * 32, y0 - 110, x0 - 6 + k * 32, y0 - 92, (60, 100, 140))
    L.rect(x0 + 54, y0 - 250, x0 + 62, y0 - 176, (60, 70, 86))                                                     # mástil
    L.circ(x0 + 58, y0 - 256, 12, (244, 246, 248))
    L.linea([(x0 - 200, y0 - 56), (x0 - 130, y0 - 170), (x0 - 120, y0 - 56)], (228, 170, 60), 6)                    # pórtico de popa


# 02-01-2027 (muere el elefante de Sumatra Sogol): escena «elefante», SOBRIA: un elefante asiático de perfil, quieto,
# al atardecer en el claro de una selva. Sin colores alegres.
def escena_elefante(L, rng, n):
    L.cielo([(0, (226, 222, 210)), (0.55, (204, 200, 186)), (1, (150, 152, 140))])
    _sol(L, 1360, 300, 70, (238, 226, 196))
    for k, (col, base) in enumerate((((150, 160, 146), 470), ((112, 128, 114), 540))):
        _loma(L, lambda x, k=k, base=base: base + 30 * math.sin(x / (150 + 50 * k) + k * 1.7) + 14 * math.sin(x / 50 + k), col)
    _loma(L, lambda x: 720 + 16 * math.sin(x / 300), (84, 96, 84))
    g, o = (92, 92, 96), (72, 72, 78)
    cx, cy = 1160, 560
    L.poli(_elipse(cx, cy, 210, 130), g)                                                                           # cuerpo
    for dx in (-140, -60, 70, 140):                                                                               # patas
        L.rect(cx + dx - 28, cy + 60, cx + dx + 28, cy + 190, g if dx in (-140, 70) else o)
    L.poli(_elipse(cx - 215, cy - 40, 95, 100), g)                                                                 # cabeza (mira a la izquierda)
    L.poli(_elipse(cx - 150, cy - 30, 52, 76), o)                                                                  # oreja pequeña, asiática
    pts = [(cx - 290, cy - 30), (cx - 318, cy + 60), (cx - 312, cy + 150), (cx - 288, cy + 190), (cx - 270, cy + 186),
           (cx - 284, cy + 140), (cx - 282, cy + 60), (cx - 250, cy + 20)]
    L.poli(pts, g)                                                                                                # trompa caída
    L.poli([(cx - 268, cy + 30), (cx - 330, cy + 84), (cx - 258, cy + 52)], (232, 226, 206))                       # un solo colmillo
    L.circ(cx - 240, cy - 56, 7, (30, 30, 34))
    L.linea([(cx + 204, cy - 30), (cx + 232, cy + 40), (cx + 226, cy + 90)], o, 8)                                 # cola


# 02-01-2027 (un pico tridáctilo en una reserva junto a San Petersburgo): escena «pico», un pájaro carpintero
# blanco y negro con la coronilla amarilla, agarrado a un tronco en un bosque nevado.
def escena_pico(L, rng, n):
    L.cielo([(0, (230, 238, 244)), (0.6, (212, 226, 236)), (1, (190, 208, 222))])
    for k in range(10):
        x0 = 900 + k * 76 + rng.uniform(-16, 16)
        _abeto(L, x0, 700 + rng.uniform(-20, 20), rng.uniform(200, 320), (120, 152, 150))
    L.rect(0, 700, W, H, (150, 172, 192))                                                                          # nieve en sombra
    L.rect(0, 700, W, 716, (236, 242, 248))
    tx = 1150
    L.rect(tx - 90, 0, tx + 90, H, (110, 84, 64))                                                                  # tronco
    for k in range(26):
        y0 = rng.uniform(0, H)
        L.linea([(tx - 80 + rng.uniform(0, 150), y0), (tx - 80 + rng.uniform(0, 150), y0 + rng.uniform(30, 90))], (86, 64, 48), 4)
    L.circ(tx + 20, 560, 20, (60, 44, 34))                                                                         # agujero
    bx, by = tx - 150, 400                                                                                         # el pájaro, agarrado al lado izquierdo del tronco
    negro, blanco = (36, 38, 44), (242, 242, 238)
    L.poli(_elipse(bx, by, 62, 110), negro)                                                                        # cuerpo
    L.poli(_elipse(bx + 26, by + 6, 30, 84), blanco)                                                               # pecho y vientre
    L.poli(_elipse(bx - 26, by - 10, 14, 70), blanco)                                                              # franja blanca del dorso
    L.poli([(bx - 30, by + 90), (bx + 40, by + 200), (bx + 70, by + 190), (bx + 20, by + 80)], negro)              # cola apoyada
    L.circ(bx + 14, by - 120, 46, negro)                                                                           # cabeza
    L.poli(_elipse(bx + 10, by - 152, 34, 16), (240, 208, 64))                                                     # coronilla amarilla
    L.linea([(bx - 20, by - 112), (bx + 40, by - 128)], blanco, 8)                                                 # lista blanca
    L.poli([(bx + 52, by - 130), (bx + 110, by - 122), (bx + 52, by - 110)], (70, 70, 76))                         # pico
    L.circ(bx + 30, by - 128, 6, blanco)
    for dy in (20, 60):                                                                                           # patas agarradas
        L.linea([(bx + 40, by + dy), (tx - 90, by + dy - 6)], (70, 70, 76), 6)


# 02-01-2027 (el río Mojave inunda un parque de casas móviles en Victorville): escena «riada_casas», agua marrón
# de crecida entre casas móviles a medio cubrir, con cerros secos de desierto al fondo y cielo de temporal. SOBRIA.
def escena_riada_casas(L, rng, n):
    L.cielo([(0, (206, 208, 212)), (0.5, (188, 190, 194)), (1, (160, 160, 160))])
    for k in range(5):
        _nube(L, 760 + k * 190 + rng.uniform(-40, 40), 120 + rng.uniform(-30, 50), rng.uniform(90, 130), (150, 152, 160))
    _loma(L, lambda x: 430 + 40 * math.sin(x / 260 + 1) + 16 * math.sin(x / 70), (190, 170, 140))                   # cerros secos
    _loma(L, lambda x: 500 + 26 * math.sin(x / 180 + 2), (170, 148, 118))
    agua, agua2 = (150, 112, 78), (132, 96, 66)
    L.rect(0, 560, W, H, agua)                                                                                    # la crecida, marrón
    for k in range(3):                                                                                            # postes de la luz
        x0 = 980 + k * 250
        L.rect(x0, 380, x0 + 8, 600, (78, 66, 56))
        L.rect(x0 - 26, 396, x0 + 34, 402, (78, 66, 56))
    casas = ((900, 600, 300, (226, 222, 210)), (1270, 640, 280, (206, 214, 216)), (760, 720, 320, (232, 214, 190)), (1180, 770, 330, (214, 220, 206)))
    for x0, y0, a, col in casas:                                                                                  # casas móviles: cajas bajas y largas, con el agua por las ventanas
        L.rect(x0, y0 - 84, x0 + a, y0 + 30, col)
        L.rect(x0 - 6, y0 - 96, x0 + a + 6, y0 - 84, (120, 118, 116))                                              # tejado plano
        for c in range(3):
            wx = x0 + a * (0.14 + 0.28 * c)
            L.rect(wx, y0 - 62, wx + a * 0.14, y0 - 30, (70, 84, 96))
        L.rect(0 if False else x0 - 10, y0 - 14, x0 + a + 10, y0 + 34, agua if y0 < 700 else agua2)                 # el agua tapa la parte baja
    L.rect(0, 800, W, H, agua2)
    for k in range(16):                                                                                           # la corriente
        y0 = 585 + k * 20
        x0 = rng.uniform(0, 500)
        L.linea([(x0, y0), (x0 + rng.uniform(300, 900), y0 + rng.uniform(-6, 6))], (176, 140, 104), 3)
    for k in range(5):                                                                                            # restos flotando
        x0, y0 = rng.uniform(640, 1500), rng.uniform(830, 870)
        L.linea([(x0, y0), (x0 + rng.uniform(40, 90), y0 - rng.uniform(4, 14))], (96, 70, 48), 7)


# 02-01-2027 (segunda versión para el río Mojave): escena «rescate_riada», una lancha de rescate naranja con dos
# personas cruza el agua de la crecida; detrás, tejados que asoman y lluvia. SOBRIA.
def escena_rescate_riada(L, rng, n):
    L.cielo([(0, (196, 210, 220)), (0.5, (172, 190, 204)), (1, (140, 160, 176))])
    for k in range(70):                                                                                           # lluvia
        x0, y0 = rng.uniform(560, W), rng.uniform(0, 520)
        L.linea([(x0, y0), (x0 - 14, y0 + 44)], (214, 226, 234), 2)
    _loma(L, lambda x: 440 + 30 * math.sin(x / 240 + 1), (150, 160, 160))                                          # cerros lejanos
    agua, claro, oscuro = (176, 140, 100), (200, 168, 128), (150, 114, 80)
    for x0, a, col, tej in ((900, 170, (232, 226, 214), (150, 84, 70)), (1120, 200, (214, 222, 226), (96, 108, 124)), (1380, 180, (236, 220, 196), (140, 96, 70))):
        L.rect(x0, 470, x0 + a, 560, col)                                                                          # casas con el agua a media altura
        L.poli([(x0 - 14, 470), (x0 + a / 2, 410), (x0 + a + 14, 470)], tej)
        L.rect(x0 + a * 0.2, 490, x0 + a * 0.4, 522, (70, 84, 96))
        L.rect(x0 + a * 0.6, 490, x0 + a * 0.8, 522, (70, 84, 96))
    L.rect(0, 535, W, H, agua)                                                                                    # la crecida
    for k in range(9):                                                                                            # ondas anchas
        y0 = 580 + k * 36
        pts = [(x, y0 + 10 * math.sin(x / 90 + k * 1.3)) for x in range(0, W + 40, 40)]
        L.linea(pts, claro if k % 2 else oscuro, 4)
    bx, by = 1150, 720                                                                                            # la lancha
    nar = (236, 120, 40)
    L.poli([(bx - 210, by - 34), (bx + 190, by - 34), (bx + 250, by - 6), (bx + 200, by + 26), (bx - 210, by + 26)], nar)
    L.poli(_elipse(bx - 210, by - 4, 30, 30), nar)
    L.linea([(bx - 200, by - 4), (bx + 210, by - 4)], (250, 250, 246), 5)
    L.rect(bx - 250, by - 70, bx - 214, by - 10, (60, 64, 72))                                                     # motor
    for dx, col in ((-90, (250, 214, 60)), (40, (60, 110, 170))):                                                  # dos personas: el rescatador, de amarillo
        L.rect(bx + dx - 26, by - 110, bx + dx + 26, by - 34, col)
        L.circ(bx + dx, by - 134, 24, (226, 190, 160))
    L.poli(_elipse(bx - 90, by - 152, 26, 12), (230, 60, 50))                                                      # casco
    for k in range(5):                                                                                            # estela
        L.linea([(bx - 260 - k * 50, by + 20 + k * 6), (bx - 300 - k * 50, by + 26 + k * 6)], (236, 220, 196), 5)


ESCENAS = {"riada": escena_riada, "bosque": escena_bosque, "ciudad": escena_ciudad, "horizonte": escena_horizonte, "mar": escena_mar,
           "incendio": escena_incendio, "tormenta": escena_tormenta, "embalse": escena_embalse, "hielo": escena_hielo, "sequia": escena_sequia,
           "vertido": escena_vertido, "mina": escena_mina, "planeta": escena_planeta,
           "tala": escena_tala, "reciclaje": escena_reciclaje, "ausencia": escena_ausencia, "arroyo": escena_arroyo,
           "nieve": escena_nieve, "pinguino": escena_pinguino, "ciervo": escena_ciervo, "lince": escena_lince, "orangutan": escena_orangutan, "ciudad_inundada": escena_ciudad_inundada, "castor": escena_castor, "tiburon": escena_tiburon, "tortuga": escena_tortuga, "pepino_mar": escena_pepino_mar, "rana": escena_rana, "duna_caballo": escena_duna_caballo, "ave_selva": escena_ave_selva, "ibis": escena_ibis, "esponjas": escena_esponjas, "lago_glaciar": escena_lago_glaciar, "tornado": escena_tornado, "guepardo": escena_guepardo, "tapir": escena_tapir, "gato_montes": escena_gato_montes, "coral": escena_coral, "pato": escena_pato, "casas_calor": escena_casas_calor, "anillos": escena_anillos, "buque_polar": escena_buque_polar, "elefante": escena_elefante, "pico": escena_pico, "riada_casas": escena_riada_casas, "rescate_riada": escena_rescate_riada}
# Para que quien redacta la noticia elija escena y tono (primicias.py lo pasa al modelo): una línea por escena.
DESCRIPCION = {
    "arroyo": "cauce seco con una última poza y anguilas varadas en el barro: ríos y arroyos que se secan, peces que mueren por falta de agua",
    "ausencia": "anochecer apagado, marisma vacía y la silueta en hueco de un ave: extinciones, especies que desaparecen, muertes de fauna",
    "vertido": "mar gris sin sol, barco hundiéndose, mancha negra y ave petroleada: vertidos de petróleo, naufragios, mareas negras",
    "mina": "cordillera, mina a cielo abierto y río teñido: minería, vertidos tóxicos a ríos",
    "tala": "llano con tocones y troncos apilados: talas, deforestación, bosques arrasados",
    "incendio": "bosque en llamas y humo: incendios forestales, turberas que arden",
    "riada": "montañas y agua desbordada: inundaciones, riadas, lluvias torrenciales",
    "tormenta": "nubarrones y rayos: temporales, ciclones, huracanes, tormentas",
    "sequia": "suelo agrietado y sol duro: sequías, falta de agua, cosechas perdidas",
    "hielo": "glaciar e icebergs: deshielo, polos, glaciares",
    "pinguino": "costa verde y fría con pingüinos en la orilla, SERENA: pingüinos, fósiles y fauna antártica o subantártica sin drama",
    "ciervo": "claro de bosque de montaña con un ciervo macho, una hembra y una cría, SERENA: ciervos, corzos, gamos y renos sin drama",
    "lince": "bosque de montaña con nieve y un lince sobre una roca, SERENA: linces (boreal, ibérico), gato montés y otros felinos sin drama",
    "orangutan": "selva tropical con un orangután colgado de una rama y una cría, SERENA: orangutanes y otros grandes simios y monos sin drama",
    "ciudad_inundada": "ciudad bajo la lluvia con la calle anegada y un coche con el agua por las ventanillas: inundaciones urbanas, lluvias récord en ciudades",
    "duna_caballo": "dunas con hierba junto al mar, un tronco seco y un caballo salvaje, SERENA: islas, dunas, caballos, árboles singulares",
    "guepardo": "llanura seca con acacias y una hembra de guepardo con dos crías, SERENA: guepardos y grandes felinos de sabana",
    "tapir": "claro de selva con un tapir adulto y helechos, SERENA: tapires y grandes herbívoros de bosque tropical",
    "gato_montes": "claro de bosque de robles con una gata montesa rayada y dos crías, SERENA: gatos monteses y pequeños felinos de bosque",
    "coral": "arrecife somero con corales de colores a un lado y blancos al otro: blanqueamiento de corales, arrecifes en riesgo",
    "pato": "laguna tranquila dentro de la selva con dos patos oscuros de cabeza blanca, SERENA: patos y aves acuáticas de bosque",
    "casas_calor": "casas de hastial escalonado (Bélgica, Países Bajos, Flandes) bajo un sol grande y una curva de temperatura que sube: año más cálido en Bélgica u Holanda",
    "anillos": "corte de un tronco con sus anillos de crecimiento ante un bosque: estudios con anillos de árboles, dendrocronología",
    "buque_polar": "buque oceanográfico entre témpanos: campañas científicas en la Antártida o el Ártico, expediciones polares",
    "elefante": "elefante asiático quieto al atardecer, SOBRIA: elefantes de Sumatra o de Asia, también cuando la noticia es triste",
    "pico": "pájaro carpintero blanco y negro de coronilla amarilla en un tronco, bosque nevado: picos, pájaros carpinteros",
    "riada_casas": "agua marrón de crecida entre casas bajas a medio cubrir, cerros secos, cielo de temporal, SOBRIA: ríos desbordados que inundan viviendas, rescates",
    "rescate_riada": "lancha de rescate naranja con dos personas sobre el agua de una crecida, tejados que asoman, lluvia, SOBRIA: rescates en inundaciones",
    "ibis": "arrozal inundado entre lomas con pinos y dos ibis blancos de cara roja, SERENA: ibis y aves zancudas que se recuperan",
    "esponjas": "fondo marino con esponjas de cristal en forma de copa y peces de roca, SERENA: esponjas, arrecifes de aguas frías y fondos profundos",
    "ave_selva": "selva al anochecer con luna y un ave nocturna posada en un tronco, SERENA: saberes indígenas, aves de la Amazonía",
    "rana": "suelo de selva con roca caliza y una rana pequeña y parda, SERENA: ranas, sapos y otros anfibios, especies nuevas",
    "pepino_mar": "fondo rocoso con algas rojas y una lupa que muestra un pepino de mar diminuto, SERENA: invertebrados marinos nuevos",
    "tortuga": "playa al atardecer con una tortuga marina subiendo por la arena, SERENA: tortugas que anidan, nidos, crías",
    "tiburon": "aguas claras y poco profundas sobre arena con tiburones de puntas negras nadando, SERENA: tiburones y rayas vivos, hallazgos",
    "castor": "río de bosque con una presa de troncos y un castor encima, SERENA: castores, nutrias y fauna de río sin drama",
    "lago_glaciar": "cordillera nevada con una lengua de glaciar que baja a un lago turquesa retenido por piedras, SERENA: lagos glaciares, glaciares de montaña y su riesgo de desbordamiento",
    "tornado": "nube oscura con un embudo que baja a un campo llano con un pueblo: tornados y mangas",
    "nieve": "montaña nevada con árboles y copos: nevadas, nieve en la montaña, frío y olas de frío",
    "planeta": "la Tierra en rojo con halo de calor: temperatura global, récords mundiales, El Niño",
    "ciudad": "ciudad bajo un sol en franjas: olas de calor, calor en ciudades",
    "mar": "mar al atardecer (con carguero si el título habla de barcos): océano, temperatura del mar, noticias marinas sin drama",
    "embalse": "presa y embalse: embalses, reservas de agua",
    "reciclaje": "botellas y matraz de laboratorio: reciclaje, plásticos, residuos, química",
    "bosque": "colinas verdes con sol y pájaros, ALEGRE: solo para buenas noticias de naturaleza (recuperaciones, especies nuevas, reforestación)",
    "horizonte": "lomas con aerogeneradores, NEUTRA-OPTIMISTA: energía, acuerdos, política climática, lo que no encaje en otra",
}

_RX_ESCENA = (   # de más concreto a más general; lo que no case usa la escena del tema
    ("pinguino", r"pinguin"),
    ("lince", r"\blince"),
    ("castor", r"\bcastor"),
    ("tiburon", r"\btibur"),
    ("tortuga", r"\btortuga"),
    ("pepino_mar", r"pepino de mar|holoturia"),
    ("ibis", r"\bibis"),
    ("pato", r"\bpatos?\b"),
    ("guepardo", r"guepardo"),
    ("coral", r"\bcoral(es)?\b|blanqueamiento"),
    ("gato_montes", r"gatos? mont[eé]s"),
    ("tapir", r"\btapir"),
    ("esponjas", r"esponjas? de cristal|arrecifes? de esponjas"),
    ("rana", r"\branas?\b|\bsapos?\b|anfibio"),
    ("orangutan", r"orangutan|\bgorila|chimpance|\bgibon|\bbonobo"),
    ("ciervo", r"\bcierv|cervatill|\bcorzo|\bgamo\b|\bgamos\b|\breno\b|\brenos\b"),
    ("vertido", r"petrole|\bfuel|\bcrudo|marea negra|chapapote|naufrag|\bpecio|hidrocarbur|oleoducto|derrame de"),
    ("mina", r"\bmina\b|\bminas\b|miner|relave|\bcobre|\blitio|vertido acido|vertido toxico"),
    ("tala", r"\btala\b|\btalas\b|\btalad|deforest|motosierra|carbon vegetal|\blena\b|arrasa"),
    ("reciclaje", r"recicl|plastic|poliester|botella|\benvase|residuo|\bbasura|vertedero"),
    ("arroyo", r"anguil|(arroyo|cauce|\brio|laguna|lago)\b.{0,40}\bsec[ao]|se seca|secarse|peces muertos"),
    # 26-12: un alud o una riada con «desaparecidos» son personas, no una especie: va antes que «ausencia»
    ("ciudad_inundada", r"(barrios?|calles?|ciudad|suburbios?|metro|aeropuerto)[^.]{0,40}(inundad|anegad|bajo el agua)|(inunda|anega)[^.]{0,30}(barrios?|calles|la ciudad|suburbios)"),
    ("riada", r"\balud|aluvi|riada|inundac|avalancha|deslizamiento|corrimiento"),
    ("ausencia", r"extin|desaparecid|ultimo ejemplar|ultimos ejemplares|sin rastro|especie perdida|al borde de desaparecer"),
    ("riada", r"riada|inundac|aluvi|\balud|lodo|desbord|crecida|monzon|anega"),
    ("incendio", r"incendi|fuego|\barde|ardio|ardie|quema|\bhumo|llamas"),
    ("tormenta", r"huracan|ciclon|tifon|tormenta|borrasca|\bdana\b|temporal|lluvi|tromba|precipitac|granizo|tornado|\brayo|\bmm\b|\bl/m"),
    ("lago_glaciar", r"lagos? glaciar"),
    ("tornado", r"\btornados?\b(?! de fuego)"),
    ("nieve", r"(?<!sin )\bnieve|(?<!sierra )\bnevad|\bnieva|\bnevo\b"),
    ("hielo", r"hielo|glaciar|artico|antarti|\bpolar|nieve|nevad|iceberg|permafrost|groenlandia|helada|\bfrio|pinguin|deshielo"),
    ("sequia", r"sequia|desiert|\barid|desertific|sin agua|\bsed\b|cosecha"),
    ("embalse", r"embalse|pantano|\bpresa\b|reserva de agua|reserva hidrica|acuifero|hidrolog|\bagua\b|\bhm"),
    ("mar", r"\bmar\b|\bmares\b|mediterraneo|cantabrico|atlantico|pacifico|oceano|oceanic|marin|\bcosta|coster|coral|arrecife|barco|buque|ballena|pesca|"
            r"\bpez\b|peces|tiburon|playa|el nino|la nina|anchoa"),
    ("bosque", r"bosque|selva|arbol|manglar|amazon|forestal|\bave\b|\baves\b|abeja|insecto|especie"),
    ("planeta", r"la tierra|\bplaneta|calentamiento|preindustrial|temperatura global|temperatura mundial|\bglobal"),
    ("ciudad", r"calor|calid|temperatura|\bgrados\b|\bciudad"),
)


def _norm(s) -> str:
    n = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in n if unicodedata.category(c) != "Mn")


def escena_de(o: dict, tema: str | None = None) -> str:
    """Qué paisaje toca: por las palabras del título y, si no dicen nada, el del tema."""
    if o.get("_escena") in ESCENAS:
        return o["_escena"]
    n = _norm(o.get("titulo"))
    elegida = next((escena for escena, rx in _RX_ESCENA if re.search(rx, n)), None)
    tema = tema if tema in T else tema_de(o)
    if tema == "fauna" and elegida in (None, "bosque", "mar", "horizonte", "pinguino", "ciervo", "lince", "orangutan", "castor", "tiburon", "tortuga", "pepino_mar", "rana", "ibis", "esponjas", "guepardo", "tapir", "gato_montes", "pato", "elefante", "pico") \
            and re.search(r"\bmuer|\bmuri|mortandad|\bmata|abat|\bvarad|envenen|hambre|cadaver", n):
        return "ausencia"   # fauna que muere: nunca el bosque soleado ni el mar al atardecer
    return elegida or T[tema]["escena"]


def componer(o: dict, tema: str | None = None) -> Image.Image:
    tema = tema if tema in T else tema_de(o)
    # 17-12: Poppins no tiene subíndices (CO₂ salía con un cuadrado): se pasan a cifras normales.
    titulo = str(o.get("titulo") or "").translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
    t = T[tema]
    escena = escena_de(o, tema)
    L = Lienzo()
    ESCENAS[escena](L, np.random.default_rng(sum(map(ord, escena))), _norm(titulo))
    img = L.fin()
    d = ImageDraw.Draw(img)
    x = 96
    fr = _f("SemiBold", 26)
    an = d.textlength(t["rotulo"], font=fr)
    d.rounded_rectangle((x, 84, x + an + 44, 136), radius=26, fill=t["acento"])
    d.text((x + 22, 91), t["rotulo"], font=fr, fill=(255, 252, 246))
    for tam in (78, 72, 66, 60, 54, 50, 46, 42):
        ft = _f("Bold", tam)
        ls = _lineas(d, titulo, ft, 760)
        inter = int(tam * 1.08)
        if len(ls) <= 6 and len(ls) * inter <= 410:
            break
    y = 172
    for l in ls[:7]:
        d.text((x, y), l, font=ft, fill=TINTA)
        y += inter
    d.text((x, H - 62), "calentamientoglobal.es", font=_f("SemiBold", 26), fill=CREMA)
    return img


def generar(o: dict, ruta: Path, tema: str | None = None) -> Path:
    img = componer(o, tema)
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    for q in CALIDADES:                                  # tope de peso: se baja la calidad hasta caber en 100 KB
        b = io.BytesIO()
        img.save(b, "JPEG", quality=q, optimize=True, progressive=True)
        if b.tell() <= PESO_MAX:
            break
    ruta.write_bytes(b.getvalue())
    return ruta


# ------------------------------------------------------------------ qué etiqueta toca
_RX = {   # de más concreto a más general: «temperatura del mar» es mar, no calor
    "mar": r"\bmar\b|mediterraneo|cantabrico|atlantico|oceano|marina|\bcosta",
    "agua": r"embalse|sequia|reserva de agua|pantano|acuifero|\bagua\b|hidrolog",
    "lluvia": r"lluvi|precipitac|inundac|riada|\bdana\b|temporal|tormenta|borrasca|\bmm\b|nieve|nevad",
    "calor": r"calor|calid|temperatura|\bgrados\b|helada|\bfrio",
}


def tema_de(o: dict) -> str:
    """Tema de la imagen: primero por el título; si no dice nada, por los temas del titular de origen."""
    if o.get("_tema") in T:   # el tipo de noticia ya lo fija (fauna, planeta)
        return o["_tema"]
    n = _norm(o.get("titulo"))
    for tema, rx in _RX.items():
        if re.search(rx, n):
            return tema
    for tema in _RX:
        if tema in (o.get("_temas") or []):
            return tema
    return "calor"


def texto_alt(o: dict) -> str:
    return f"{T[tema_de(o)]['rotulo']}: {o.get('titulo') or ''}"[:250]


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        sys.exit('Uso: imagen_noticia.py "Título de la noticia" salida.jpg [tema]')
    p = generar({"titulo": sys.argv[1], "_tema": sys.argv[3] if len(sys.argv) > 3 else None}, Path(sys.argv[2]))
    print(p, p.stat().st_size, "bytes")
