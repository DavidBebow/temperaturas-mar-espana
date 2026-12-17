#!/usr/bin/env python3
"""Imagen destacada de «La noticia, con nuestros datos» (10-12-2026, diseño aprobado por David).

1600 × 900 (16:9, lo que pide Google Discover), JPEG. Papel claro y un gran disco-símbolo por tema: sol (calor), lluvia,
vaso con olas (agua y embalses) y bandas de ola (mar). La plantilla es fija por tema: solo cambia el título.
Poppins (OFL) en scripts/sala/fuentes/. Solo necesita Pillow y numpy. Nunca se usa la foto del medio.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FUENTES = Path(__file__).resolve().parent / "fuentes"
W, H, S = 1600, 900, 2
PAPEL = np.array([245, 239, 229], float)
TINTA = (26, 21, 18)
CX, CY, R = 1205 * S, 452 * S, 396 * S

T = {
    "calor": dict(rotulo="Calor", acento=(205, 58, 18), anillos=6,
                  rampa=[(255, 214, 120), (255, 160, 52), (238, 96, 26), (198, 50, 16), (128, 22, 10)]),
    "lluvia": dict(rotulo="Lluvia", acento=(28, 92, 190), anillos=2,
                   rampa=[(10, 26, 66), (18, 58, 132), (32, 104, 200), (86, 160, 236), (170, 212, 250)]),
    "agua": dict(rotulo="Agua y embalses", acento=(12, 120, 112), anillos=2,
                 rampa=[(160, 236, 216), (64, 196, 176), (20, 142, 136), (10, 92, 100), (6, 50, 62)]),
    "fauna": dict(rotulo="Fauna y clima", acento=(46, 125, 62), anillos=2,
                  rampa=[(196, 232, 150), (120, 196, 96), (52, 150, 78), (22, 104, 62), (10, 62, 44)]),
    "planeta": dict(rotulo="El clima en el mundo", acento=(78, 70, 190), anillos=3,
                    rampa=[(255, 178, 96), (226, 96, 96), (140, 80, 190), (62, 66, 170), (22, 28, 92)]),
    "mar": dict(rotulo="Mar", acento=(16, 96, 160), anillos=2,
                rampa=[(255, 206, 128), (255, 160, 76), (244, 110, 62), (110, 200, 200), (50, 150, 196), (22, 100, 164), (10, 50, 108)]),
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


def rampa(cols, f):
    f = np.clip(f, 0, 1) * (len(cols) - 1)
    i = np.minimum(f.astype(int), len(cols) - 2)
    t = (f - i)[..., None]
    c = np.array(cols, dtype=float)
    return c[i] * (1 - t) + c[i + 1] * t


def ola(xx, base, amp, largo, fase):
    return base + amp * S * np.sin(xx / (largo * S) + fase) + 0.4 * amp * S * np.sin(xx / (largo * 0.41 * S) + 2.1 * fase)


def disco(tema, rng, xx, yy):
    """Color de cada píxel del disco (se recorta fuera)."""
    t = T[tema]
    if tema == "calor":
        f = np.hypot(xx - (CX - 0.30 * R), yy - (CY - 0.34 * R)) / (1.72 * R)
        col = rampa(t["rampa"], f ** 0.9)
    elif tema == "lluvia":
        col = rampa(t["rampa"], 0.04 + 0.70 * (yy - (CY - R)) / (2 * R) + 0.10 * (xx - (CX - R)) / (2 * R))
        capa = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        for _ in range(230):
            x0, y0 = rng.uniform(CX - R - 60 * S, CX + R + 160 * S), rng.uniform(CY - R - 80 * S, CY + R)
            lon, an = rng.uniform(46, 170) * S, rng.uniform(2.2, 5.4) * S
            x1, y1 = x0 - 0.36 * lon, y0 + lon
            d.line((x0, y0, x1, y1), fill=(214, 234, 255, int(rng.uniform(70, 235))), width=int(an))
            d.ellipse((x0 - an / 2, y0 - an / 2, x0 + an / 2, y0 + an / 2), fill=(214, 234, 255, 160))
            d.ellipse((x1 - an / 2, y1 - an / 2, x1 + an / 2, y1 + an / 2), fill=(214, 234, 255, 160))
        c = np.asarray(capa).astype(float)
        al = c[..., 3:4] / 255
        col = col * (1 - al) + c[..., :3] * al
    elif tema == "agua":
        col = np.empty(xx.shape + (3,))
        col[:] = (228, 236, 228)                                     # aire dentro del vaso
        capas = [(0.02, 20, 96, 0.4, 0.10), (0.11, 16, 70, 1.9, 0.34), (0.22, 13, 54, 3.3, 0.56)]
        for base, amp, largo, fase, tono in capas:
            o = ola(xx, CY + base * R, amp, largo, fase)
            m = yy > o
            prof = np.clip((yy - o) / (1.0 * R), 0, 1)
            c = rampa(t["rampa"], tono + 0.55 * prof)
            col[m] = c[m]
            cresta = np.abs(yy - o) < 1.5 * S
            col[cresta] = col[cresta] * 0.35 + 255 * 0.65
    elif tema == "fauna":   # un rastro de huellas que cruza el disco
        f = np.hypot(xx - (CX - 0.30 * R), yy - (CY - 0.34 * R)) / (1.72 * R)
        col = rampa(t["rampa"], f ** 0.9)
        capa = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa)
        n = 7
        for k in range(n):
            u = k / (n - 1)
            px = CX - 0.58 * R + u * 1.16 * R + (0.11 * R if k % 2 else -0.11 * R) * 0.6
            py = CY + 0.52 * R - u * 1.04 * R + (0.11 * R if k % 2 else -0.11 * R)
            e = R * (0.085 + 0.012 * u)
            al = int(110 + 130 * u)
            tinta = (8, 44, 32, al)
            huella = Image.new("RGBA", (int(e * 6), int(e * 6)), (0, 0, 0, 0))
            dh = ImageDraw.Draw(huella)
            c0 = e * 3
            dh.ellipse((c0 - e, c0 - 0.55 * e, c0 + e, c0 + 1.25 * e), fill=tinta)                    # almohadilla
            for dx, dy, r_ in ((-1.05, -0.95, 0.42), (-0.38, -1.55, 0.46), (0.38, -1.55, 0.46), (1.05, -0.95, 0.42)):
                dh.ellipse((c0 + dx * e - r_ * e, c0 + dy * e - r_ * 1.25 * e, c0 + dx * e + r_ * e, c0 + dy * e + r_ * 1.25 * e), fill=tinta)
            huella = huella.rotate(-48, resample=Image.BICUBIC)
            capa.alpha_composite(huella, (int(px - huella.width / 2), int(py - huella.height / 2)))
        c = np.asarray(capa).astype(float)
        al = c[..., 3:4] / 255
        col = col * (1 - al) + c[..., :3] * al
    elif tema == "planeta":   # un globo: meridianos y paralelos sobre un degradado cálido-frío
        rx, ry = (xx - CX) / R, (yy - CY) / R
        f = np.clip(0.50 + 0.42 * ry + 0.25 * rx, 0, 1)
        col = rampa(t["rampa"], f)
        lin = np.zeros(xx.shape)
        g = 1.6 * S / R
        for lat in (-0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75):                                        # paralelos, algo curvados
            yl = lat + 0.10 * (1 - lat * lat) * (1 - rx * rx)
            lin = np.maximum(lin, np.clip(1 - np.abs(ry - yl) / g, 0, 1))
        raiz = np.sqrt(np.clip(1 - ry * ry, 1e-6, 1))
        for m in (-0.85, -0.55, -0.22, 0.15, 0.5, 0.8):                                            # meridianos
            lin = np.maximum(lin, np.clip(1 - np.abs(rx - m * raiz) / g, 0, 1))
        col = col * (1 - 0.42 * lin[..., None]) + 255 * 0.42 * lin[..., None]
    else:  # mar: bandas de ola, del naranja de la superficie al azul del fondo
        n = 9
        col = np.empty(xx.shape + (3,))
        col[:] = t["rampa"][0]
        for k in range(1, n):
            o = ola(xx, CY - R + k * 2 * R / n, 15, 84 - 3 * k, 1.7 * k)
            m = yy > o
            col[m] = rampa(t["rampa"], np.array(k / (n - 1)))
            cresta = np.abs(yy - o) < 1.3 * S
            col[cresta] = col[cresta] * 0.55 + 255 * 0.45
    return col


def generar(o: dict, ruta: Path, tema: str | None = None) -> Path:
    tema = tema if tema in T else tema_de(o)
    # 17-12: Poppins no tiene subíndices (CO₂ salía con un cuadrado): se pasan a cifras normales.
    titulo = str(o.get("titulo") or "").translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
    t = T[tema]
    rng = np.random.default_rng({"calor": 3, "lluvia": 8, "agua": 5, "mar": 11, "fauna": 17, "planeta": 23}[tema])
    yy, xx = np.mgrid[0:H * S, 0:W * S].astype(float)
    r = np.hypot(xx - CX, yy - CY)
    arr = np.empty((H * S, W * S, 3))
    arr[:] = PAPEL
    # sombra del disco sobre el papel
    m_s = Image.fromarray(((np.hypot(xx - CX - 10 * S, yy - CY - 30 * S) <= R) * 255).astype(np.uint8))
    sombra = np.asarray(m_s.filter(ImageFilter.GaussianBlur(26 * S))).astype(float) / 255
    arr *= (1 - 0.26 * sombra)[..., None]
    # anillos que se desvanecen
    for k in range(1, t["anillos"] + 1):
        rr = R + k * 30 * S
        fuerza = 0.80 * (1 - k / (t["anillos"] + 1.5))
        m = np.clip(1 - np.abs(r - rr) / (1.5 * S), 0, 1)[..., None] * fuerza
        arr = arr * (1 - m) + np.array(t["acento"], float) * m
    # disco con borde suavizado
    col = disco(tema, rng, xx, yy)
    luz = np.clip(1 - np.hypot(xx - (CX - 0.38 * R), yy - (CY - 0.42 * R)) / (1.1 * R), 0, 1)[..., None] ** 2
    col = col + 26 * luz                                              # brillo suave arriba a la izquierda
    borde = np.clip((r - (R - 14 * S)) / (14 * S), 0, 1)[..., None]
    col = col * (1 - 0.16 * borde)                                    # canto algo más oscuro: volumen
    col = col + rng.normal(0, 10, col.shape[:2] + (1,))               # grano de imprenta dentro del disco
    a = np.clip((R - r) / (1.2 * S) + 0.5, 0, 1)[..., None]
    arr = arr * (1 - a) + col * a
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
    g = np.asarray(img).astype(float) + rng.normal(0, 2.6, (H, W, 1))
    img = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))

    d = ImageDraw.Draw(img)
    x, ancho = 96, 650
    for tam in (86, 80, 74, 68, 62, 56, 50):
        ft = _f("Bold", tam)
        ls = _lineas(d, titulo, ft, ancho)
        inter = int(tam * 1.06)
        if len(ls) <= 6 and len(ls) * inter <= 520:
            break
    y = H - 166 - len(ls) * inter
    # etiqueta del tema
    fr = _f("SemiBold", 26)
    an = d.textlength(t["rotulo"], font=fr)
    d.rounded_rectangle((x, y - 78, x + an + 44, y - 26), radius=26, fill=t["acento"])
    d.text((x + 22, y - 71), t["rotulo"], font=fr, fill=(255, 252, 246))
    for l in ls:
        d.text((x, y), l, font=ft, fill=TINTA)
        y += inter
    d.line((x, H - 118, x + 64, H - 118), fill=TINTA, width=3)
    d.text((x, H - 100), "calentamientoglobal.es", font=_f("SemiBold", 26), fill=TINTA)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    img.save(ruta, "JPEG", quality=90, optimize=True, progressive=True)
    return ruta


# ------------------------------------------------------------------ qué plantilla toca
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
    n = unicodedata.normalize("NFD", str(o.get("titulo") or "").lower())
    n = "".join(c for c in n if unicodedata.category(c) != "Mn")
    for tema, rx in _RX.items():
        if re.search(rx, n):
            return tema
    for tema in _RX:
        if tema in (o.get("_temas") or []):
            return tema
    return "calor"


def texto_alt(o: dict) -> str:
    return f"{T[tema_de(o)]['rotulo']}: {o.get('titulo') or ''}"[:250]
