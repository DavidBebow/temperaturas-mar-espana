#!/usr/bin/env python3
"""Imagen destacada de «La noticia, con nuestros datos» (10-12-2026).

1200 × 630 (sirve también para compartir en redes): la cifra principal de NUESTROS datos en grande, su etiqueta, el título
y la fuente. Paleta de la web (ember/gold sobre fondo oscuro) y Poppins (OFL, en scripts/sala/fuentes/).
Nunca se usa la foto del medio: no es nuestra.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FUENTES = Path(__file__).resolve().parent / "fuentes"
W, H = 1200, 630
FONDO = (20, 16, 13)
EMBER = (204, 68, 22)
GOLD = (201, 138, 43)
BLANCO = (245, 240, 234)
GRIS = (168, 158, 148)
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _f(peso: str, tam: int):
    try:
        return ImageFont.truetype(str(FUENTES / f"Poppins-{peso}.ttf"), tam)
    except OSError:
        return ImageFont.load_default(tam)


def _lineas(d: ImageDraw.ImageDraw, texto: str, fuente, ancho: int) -> list[str]:
    out, cur = [], ""
    for p in str(texto or "").split():
        prueba = (cur + " " + p).strip()
        if d.textlength(prueba, font=fuente) <= ancho or not cur:
            cur = prueba
        else:
            out.append(cur)
            cur = p
    if cur:
        out.append(cur)
    return out


def _ajustar(d, texto, peso, tams, ancho, max_lineas):
    """El tamaño más grande con el que el texto cabe en max_lineas; si ni el menor cabe, se corta con «…»."""
    for t in tams:
        f = _f(peso, t)
        ls = _lineas(d, texto, f, ancho)
        if len(ls) <= max_lineas:
            return f, ls
    ls = ls[:max_lineas]
    while ls and d.textlength(ls[-1] + "…", font=f) > ancho:
        ls[-1] = ls[-1].rsplit(" ", 1)[0]
    ls[-1] += "…"
    return f, ls


def cifra_principal(o: dict) -> dict | None:
    for h in o.get("_hechos") or []:
        c = h.get("cifra") if isinstance(h.get("cifra"), dict) else None
        if c and c.get("n") and c.get("l") and len(str(c["n"])) <= 16:
            return {"n": str(c["n"]), "l": str(c["l"]), "fuente": h.get("fuente")}
    return None


def generar(o: dict, ruta: Path, fecha: datetime | None = None) -> Path:
    fecha = (fecha or datetime.now(ZoneInfo("Europe/Madrid"))).astimezone(ZoneInfo("Europe/Madrid"))
    img = Image.new("RGB", (W, H), FONDO)
    # luz cálida de fondo, abajo a la derecha (difuminada para que no se vean anillos)
    luz = Image.new("RGB", (W, H), FONDO)
    ImageDraw.Draw(luz).ellipse((W - 640, H - 460, W + 120, H + 260), fill=(58, 30, 16))
    img = luz.filter(ImageFilter.GaussianBlur(140))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 14, H), fill=EMBER)
    x, ancho = 72, W - 144
    d.text((x, 54), "LA NOTICIA, CON NUESTROS DATOS", font=_f("SemiBold", 22), fill=GOLD)

    c = cifra_principal(o)
    y = 104
    if c:
        fn, _ = _ajustar(d, c["n"], "Bold", (150, 132, 116, 100, 86), ancho, 1)
        d.text((x - 4, y - 18), c["n"], font=fn, fill=EMBER)
        y += fn.size + 4
        fl, ls = _ajustar(d, c["l"], "SemiBold", (34, 30), ancho, 1)
        d.text((x, y - 10), ls[0], font=fl, fill=GOLD)
        y += fl.size + 34
        ft, lt = _ajustar(d, o.get("titulo") or "", "SemiBold", (44, 40, 36, 32), ancho, 3)
    else:
        y += 20
        ft, lt = _ajustar(d, o.get("titulo") or "", "Bold", (66, 58, 50, 44), ancho, 4)
    for l in lt:
        d.text((x, y), l, font=ft, fill=BLANCO)
        y += int(ft.size * 1.22)

    pie = f"calentamientoglobal.es · {fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"
    fuente = (c or {}).get("fuente") or ""
    fp = _f("Regular", 22)
    d.line((x, H - 86, W - 72, H - 86), fill=(60, 50, 44), width=2)
    d.text((x, H - 66), pie, font=_f("SemiBold", 22), fill=BLANCO)
    if fuente:
        f_txt = "Datos: " + fuente
        while d.textlength(f_txt, font=fp) > 520 and len(f_txt) > 10:
            f_txt = f_txt[:-2].rstrip() + "…"
        d.text((W - 72 - d.textlength(f_txt, font=fp), H - 66), f_txt, font=fp, fill=GRIS)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    img.save(ruta, "PNG", optimize=True)
    return ruta


def texto_alt(o: dict) -> str:
    c = cifra_principal(o)
    base = o.get("titulo") or ""
    return (f"{c['n']} · {c['l']}. {base}" if c else base)[:250]
