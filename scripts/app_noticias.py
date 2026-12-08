#!/usr/bin/env python3
"""Noticias para la pestaña «Noticias» de la app (8-12-2026).

Lee lo que la sala de prensa acaba de escribir (docs/prensa/portada.json, ~750 KB) y deja un fichero ligero para el móvil:

  docs/prensa/noticias/app.json
    hoy           casillas de «Hoy» (y la pieza que abre, si la hay)
    semana        la historia de la semana
    otras         otras historias
    provincias    una noticia por provincia (slug → titular, cifra, enlace)
    mundo         hasta 5 titulares de Clima en directo (solo los publicados en español por el propio medio)

No calcula nada nuevo ni cambia portada.json. Si algo falta, esa parte sale vacía; si el fichero quedara por encima del techo,
no se escribe y se deja el anterior.

Uso: lo llama portada_prensa.py después de escribir portada.json. A mano: python3 scripts/app_noticias.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = 1
WEB = "https://calentamientoglobal.es"
PAGES = "https://davidbebow.github.io/temperaturas-mar-espana/"
TECHO_BYTES = 120_000
MAX_MUNDO = 5
MAX_POR_MEDIO = 2
HORAS_MUNDO = 36
RAIZ = Path(__file__).resolve().parent.parent


def _abs(enlace):
    if not enlace or not isinstance(enlace, str):
        return None
    if enlace.startswith("http"):
        return enlace
    return WEB + (enlace if enlace.startswith("/") else "/" + enlace)


def _corta(txt, tope=240):
    txt = (txt or "").strip()
    if len(txt) <= tope:
        return txt
    corte = txt[:tope].rsplit(" ", 1)[0].rstrip(",;:")
    return corte + "…"


def _cifra(c):
    if not isinstance(c, dict) or not c.get("n"):
        return None
    return {"n": str(c.get("n")), "l": _corta(c.get("l"), 140), "tono": c.get("tono") or None}


def _casilla(c):
    if not isinstance(c, dict) or not (c.get("valor") or c.get("texto")):
        return None
    return {"id": c.get("id"), "familia": c.get("familia"), "etiqueta": c.get("etiqueta"), "valor": c.get("valor"),
            "texto": _corta(c.get("texto"), 260), "fecha_dato": c.get("fecha_dato"), "provisional": bool(c.get("provisional")),
            "enlace": _abs(c.get("enlace"))}


def _pieza(p):
    if not isinstance(p, dict) or not p.get("titular"):
        return None
    cif = _cifra(p.get("cifra_grande")) or _cifra((p.get("cifras") or [None])[0])
    return {"id": p.get("id"), "familia": p.get("familia"), "kicker": p.get("kicker"), "titular": p.get("titular"),
            "linea": _corta(p.get("linea") or p.get("entradilla"), 240), "cifra": cif, "dato_hasta": p.get("dato_hasta"),
            "enlace": _abs(p.get("enlace") or (f"/prensa/noticia/{p['noticia_id']}/" if p.get("noticia_id") else None))}


def _semana(h):
    if not isinstance(h, dict) or not h.get("titular"):
        return None
    graf = (h.get("grafico") or {}).get("svg")
    if graf and not graf.startswith("http"):
        graf = PAGES + graf.lstrip("/")
    return {"id": h.get("id"), "titular": h.get("titular"), "entradilla": _corta(h.get("entradilla"), 320),
            "cifra": _cifra((h.get("cifras") or [None])[0]), "frase": _corta(h.get("frase_citar") if isinstance(h.get("frase_citar"), str) else "", 300) or None,
            "grafico": graf, "fuente": h.get("fuente"), "enlace": _abs(h.get("enlace"))}


def _provincia(e):
    if not isinstance(e, dict) or not e.get("titular"):
        return None
    nov = e.get("novedad") or {}
    enl = (e.get("enlaces") or {}).get("ficha") or e.get("url")
    return {"nombre": e.get("nombre"), "titular": e.get("titular"), "entradilla": _corta(e.get("entradilla"), 260),
            "cifra": _cifra((e.get("cifras") or [None])[0]), "tipo": e.get("tipo"), "dato_hasta": e.get("dato_hasta"),
            "nuevo": nov.get("tipo") == "nuevo_hoy", "enlace": _abs(enl)}


def _mundo(raiz: Path, ahora: datetime):
    p = raiz / "estado" / "clima_directo.json"
    try:
        items = json.loads(p.read_text(encoding="utf-8")).get("items") or []
    except Exception:  # noqa: BLE001
        return []
    corte = ahora - timedelta(hours=HORAS_MUNDO)
    buenos = []
    for it in items:
        # solo titulares que el medio publicó en español: las traducciones automáticas no se ponen en la app
        if it.get("o") or (it.get("lang") or "es") != "es" or not it.get("t") or not str(it.get("u") or "").startswith("http"):
            continue
        try:
            d = datetime.fromisoformat(str(it.get("d")).replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            continue
        if d < corte:
            continue
        buenos.append((d, float(it.get("s") or 0), it))
    buenos.sort(key=lambda x: (x[0], x[1]), reverse=True)
    vistos, salida, por_medio = set(), [], {}
    for d, _, it in buenos:
        clave = it["t"].strip().lower()[:80]
        medio = (it.get("m") or it.get("dom") or "").strip().lower()
        if clave in vistos or por_medio.get(medio, 0) >= MAX_POR_MEDIO:   # 8-12: como mucho 2 por medio, para que no sea todo de uno
            continue
        vistos.add(clave)
        por_medio[medio] = por_medio.get(medio, 0) + 1
        salida.append({"titular": it["t"].strip(), "medio": it.get("m"), "url": it["u"], "fecha": d.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "tema": it.get("c")})
        if len(salida) >= MAX_MUNDO:
            break
    return salida


def construir(portada: dict, raiz: Path = RAIZ, ahora: datetime | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    hoy = portada.get("hoy") or {}
    casillas = [c for c in (_casilla(x) for x in (hoy.get("casillas") or [])) if c]
    otras = [p for p in (_pieza(x) for x in ((portada.get("otras") or {}).get("piezas") or [])) if p]
    provs = {}
    for slug, e in (((portada.get("tu_provincia") or {}).get("por_slug")) or {}).items():
        p = _provincia(e)
        if p:
            provs[slug] = p
    return {"version": VERSION, "generado": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "fecha": portada.get("fecha"),
            "portada_generada": portada.get("generado"),
            "hoy": {"abre": _pieza(hoy.get("abre")), "casillas": casillas, "dato_hasta": hoy.get("dato_hasta")},
            "semana": _semana(portada.get("historia_semana")), "otras": otras, "provincias": provs,
            "mundo": _mundo(raiz, ahora),
            "enlaces": {"prensa": WEB + "/prensa/", "mundo": WEB + "/clima-en-directo/"}}


def escribir(raiz: Path = RAIZ, portada: dict | None = None) -> Path | None:
    if portada is None:
        portada = json.loads((raiz / "docs" / "prensa" / "portada.json").read_text(encoding="utf-8"))
    datos = construir(portada, raiz)
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    if len(texto.encode("utf-8")) > TECHO_BYTES:
        print(f"app_noticias: {len(texto.encode('utf-8'))} bytes, por encima del techo; se deja el anterior", file=sys.stderr)
        return None
    if not datos["provincias"] and not datos["otras"] and not datos["hoy"]["casillas"]:
        print("app_noticias: portada sin noticias; se deja el anterior", file=sys.stderr)
        return None
    destino = raiz / "docs" / "prensa" / "noticias" / "app.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".json.tmp")
    tmp.write_text(texto, encoding="utf-8")
    tmp.replace(destino)
    return destino


if __name__ == "__main__":
    r = escribir()
    print(r or "sin cambios")
