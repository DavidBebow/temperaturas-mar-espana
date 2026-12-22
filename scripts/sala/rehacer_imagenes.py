#!/usr/bin/env python3
"""Rehace con el diseño nuevo (escena ilustrada, ≤100 KB) la imagen destacada de las noticias ya creadas (20-12-2026).

Busca en la biblioteca de medios las imágenes que generó imagen_noticia.py (JPEG de 1600 × 900 cuyo texto alternativo
empieza por la etiqueta del tema), genera la nueva con el título de su entrada, la sube y la pone de imagen destacada.
La imagen antigua NO se borra: queda en la biblioteca sin uso. Se puede lanzar varias veces: lo ya rehecho se salta.

    python scripts/sala/rehacer_imagenes.py --simular     # solo enseña lo que haría
    python scripts/sala/rehacer_imagenes.py
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imagen_noticia as IMG   # noqa: E402
import noticia_con_datos as N   # noqa: E402

DESDE = "2026-12-09T00:00:00"
ROTULOS = {t["rotulo"]: k for k, t in IMG.T.items()}
SIN_PADRE = {23959: 23833, 23958: 23938}   # las dos primeras se subieron a mano, sin unir a su entrada


def candidatas() -> list[dict]:
    out, pag = [], 1
    while True:
        lote = N._wp("GET", f"media?media_type=image&mime_type=image/jpeg&per_page=100&page={pag}&after={DESDE}&orderby=date&order=asc")
        out += lote
        if len(lote) < 100:
            return out
        pag += 1


def subir(ruta: Path, nombre: str) -> dict:
    user, pwd = os.getenv("WP_USER", "").strip(), os.getenv("WP_APP_PASSWORD", "").strip()
    tok = base64.b64encode(f"{user}:{pwd}".encode()).decode()
    req = urllib.request.Request(N.WEB + "/wp-json/wp/v2/media", method="POST", data=ruta.read_bytes(),
                                 headers={"Authorization": "Basic " + tok, "Content-Type": "image/jpeg",
                                          "Content-Disposition": f'attachment; filename="{nombre}"',
                                          "User-Agent": "calentamientoglobal-sala/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def main() -> int:
    simular = "--simular" in sys.argv
    # 22-12: «--entradas 29587,29584» rehace solo la imagen de esas entradas, aunque ya sea ligera (escenas nuevas)
    solo = set()
    if "--entradas" in sys.argv:
        solo = {int(x) for x in re.findall(r"\d+", sys.argv[sys.argv.index("--entradas") + 1])}
    hechas, saltadas, fallos = [], [], []
    tmp = N.RAIZ / "estado" / "tmp"
    for m in candidatas():
        alt = str(m.get("alt_text") or "")
        rot = next((r for r in ROTULOS if alt.startswith(r + ": ")), None)
        det = m.get("media_details") or {}
        if not rot or (det.get("width"), det.get("height")) != (1600, 900):
            continue
        ident = f'{m["id"]} {Path(str(m.get("source_url"))).name}'
        if solo and (m.get("post") or SIN_PADRE.get(m["id"])) not in solo:
            continue
        if not solo and det.get("filesize") and det["filesize"] <= IMG.PESO_MAX + 2000:
            saltadas.append(f"{ident}: ya es ligera ({det['filesize'] // 1024} KB)")
            continue
        m["post"] = m.get("post") or SIN_PADRE.get(m["id"])
        if not m.get("post"):
            saltadas.append(f"{ident}: no está unida a ninguna entrada")
            continue
        try:
            p = N._wp("GET", f'posts/{m["post"]}?context=edit')
            if p.get("featured_media") != m["id"]:
                saltadas.append(f"{ident}: ya no es la imagen destacada de la entrada {p['id']}")
                continue
            titulo = html.unescape(str((p.get("title") or {}).get("raw") or alt[len(rot) + 2:]))
            o = {"titulo": titulo, "_tema": ROTULOS[rot]}
            nombre = re.sub(r"(-\d+)?\.jpe?g$", "", Path(str(m.get("source_url"))).name) + ".jpg"
            ruta = IMG.generar(o, tmp / nombre)
            kb = ruta.stat().st_size // 1024
            linea = f'{p["id"]} [{p.get("status")}] {IMG.escena_de(o, o["_tema"])} {kb} KB (antes {((det.get("filesize") or 0) // 1024) or "?"} KB) · {titulo}'
            if simular:
                hechas.append("(simulado) " + linea)
                continue
            n = subir(ruta, nombre)
            N._wp("POST", f'media/{n["id"]}', {"alt_text": IMG.texto_alt(o), "title": titulo, "caption": "", "post": p["id"]})
            N._wp("POST", f'posts/{p["id"]}', {"featured_media": n["id"]})
            hechas.append(f'{linea} · imagen {m["id"]} → {n["id"]}')
        except Exception as e:  # noqa: BLE001
            fallos.append(f"{ident}: {e}")
        finally:
            for f in tmp.glob("*.jpg") if tmp.exists() else []:
                f.unlink(missing_ok=True)
    for nombre, lista in (("REHECHAS", hechas), ("SALTADAS", saltadas), ("FALLOS", fallos)):
        print(f"\n{nombre}: {len(lista)}")
        for l in lista:
            print("  " + l)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
