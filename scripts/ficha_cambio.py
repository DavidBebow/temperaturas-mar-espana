#!/usr/bin/env python3
"""Ficha de noticia de la familia «generaciones» (G1-G5) · 29-11-2026.

Convierte las piezas de `docs/prensa/almacen/generaciones.json` (las escribe el detector) en historias en el MISMO formato que las de
`redaccion_prensa.py` (`docs/prensa/noticias/historias/<id>.json`), para que `cg-sala-prensa-portada` 7.7.0 las pinte como ficha en
`/prensa/noticia/<id>/` y `/prensa/noticia/<id>/<estacion>/`. No calcula ninguna cifra: usa la que ya publica el detector; solo lee de las
referencias (`referencias/generaciones.json.gz`) las series año a año que la pieza no lleva.

Escribe, por pieza nacional:
  docs/prensa/noticias/historias/<fecha>-cambio-<regla>.json
  docs/prensa/noticias/graficos/<fecha>-cambio-<regla>.svg|.csv      (gráfico con título, dato de hoy resaltado y fuente DENTRO del SVG)
  docs/prensa/noticias/graficos/<fecha>-cambio-<regla>-<estacion>.svg (uno por estación: su posición en el ranking)
Campos nuevos que entiende el plugin (opcionales; si faltan, usa hechos/cifras como las demás historias): `desarrollo` (tres datos, uno con `matiz`),
`tabla` (columnas de la tabla por estación), `cita`, `provisional`, `ambito_txt`.
Uso: python scripts/ficha_cambio.py [raiz_del_repo]   (sin red; falla en silencio por pieza: una pieza rota no tumba a las demás)."""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
import unicodedata
from datetime import date
from html import escape
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generaciones_almacen as GA  # noqa: E402

CALOR, CALOR_SUAVE, FRIO, TINTA, SUAVE, RAYA = "#E8731A", "#F2C9A4", "#14517A", "#1D1408", "#6B5C4B", "#ECE3D8"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
PROV = {"01": "Álava", "02": "Albacete", "03": "Alicante", "04": "Almería", "05": "Ávila", "06": "Badajoz", "07": "Illes Balears", "08": "Barcelona",
        "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castellón", "13": "Ciudad Real", "14": "Córdoba", "15": "A Coruña", "16": "Cuenca",
        "17": "Girona", "18": "Granada", "19": "Guadalajara", "20": "Gipuzkoa", "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León", "25": "Lleida",
        "26": "La Rioja", "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia", "31": "Navarra", "32": "Ourense", "33": "Asturias", "34": "Palencia",
        "35": "Las Palmas", "36": "Pontevedra", "37": "Salamanca", "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla",
        "42": "Soria", "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia", "47": "Valladolid", "48": "Bizkaia", "49": "Zamora",
        "50": "Zaragoza", "51": "Ceuta", "52": "Melilla"}
ETIQ = {"G1": ("Calor", "calor"), "G2": ("Calor", "calor"), "G3": ("Calor", "calor"), "G4": ("Calor", "calor"), "G5": ("Calor", "calor")}
LICENCIA = "Observatorio climático de calentamientoglobal.es, con datos de AEMET. Licencia CC BY 4.0."


def n_es(x, nd=1) -> str:
    """Número a la española, con redondeo «de colegio» (mismo criterio que generaciones_almacen)."""
    from decimal import ROUND_HALF_UP, Decimal
    d = Decimal(str(x)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    s = f"{d:,.{nd}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return s


def n1(x) -> str:
    return n_es(x, 1).removesuffix(",0")


def mayuscula(s: str) -> str:
    """Primera letra en mayúscula sin tocar el resto (str.capitalize() convertía «20 °C» en «20 °c»)."""
    return s[:1].upper() + s[1:]


def fecha_es(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"-+", "-", re.sub(r"[^a-z]+", "-", s)).strip("-")      # las rutas del plugin solo admiten letras y guiones


def titulo_est(nombre: str) -> str:
    peq = {"de", "del", "la", "las", "el", "los", "y", "en", "a", "al", "d'"}
    ps = [("(" + w[1:].capitalize() if w.startswith("(") else w.capitalize()) for w in (nombre or "").split()]
    return " ".join(w.lower() if (i and w.lower().rstrip(",") in peq) else w for i, w in enumerate(ps))


# ------------------------------------------------------------------------------------------ SVG
def _t(x, y, s, size=13, color=TINTA, anchor="start", weight=400):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>'


def svg_base(w, h, titulo, sub, cuerpo, pie):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(titulo)}" '
            f'font-family="Inter, Arial, Helvetica, sans-serif"><rect width="{w}" height="{h}" fill="#fff"/>'
            + _t(24, 34, titulo, 19, TINTA, weight=700) + (_t(24, 56, sub, 13, SUAVE) if sub else "") + cuerpo
            + f'<line x1="24" x2="{w - 24}" y1="{h - 40}" y2="{h - 40}" stroke="{RAYA}"/>' + _t(24, h - 18, pie, 11.5, SUAVE) + "</svg>")


def svg_serie(titulo, sub, anios, valores, resaltado, etiquetas, unidad, pie, ref_y=None):
    """Barras año a año; el último (dato de hoy) resaltado y con su cifra; las demás, atenuadas."""
    w, h, x0, x1, y0, y1 = 760, 440, 54, 736, 84, 360
    vm = max(v for v in valores if v is not None)
    paso_v = next(p for p in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000) if vm / p <= 5)
    vmax = paso_v * (int(vm / paso_v) + 1)
    paso = (x1 - x0) / len(anios)
    cu = []
    for k in range(int(vmax / paso_v) + 1):
        y = y1 - (y1 - y0) * k * paso_v / vmax
        cu.append(f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{RAYA}"/>' + _t(x0 - 8, y + 4, n_es(k * paso_v, 0), 11, SUAVE, "end"))
    for i, (a, v) in enumerate(zip(anios, valores)):
        if v is None:
            continue
        hh = (y1 - y0) * v / vmax
        x = x0 + i * paso + paso * 0.14
        ult = (a == resaltado)
        cu.append(f'<rect x="{x:.1f}" y="{y1 - hh:.1f}" width="{paso * 0.72:.1f}" height="{hh:.1f}" fill="{CALOR if ult else CALOR_SUAVE}"' + (f' stroke="{TINTA}" stroke-width="1.2"' if ult else "") + "/>")
        if ult or a in etiquetas:
            cu.append(_t(x + paso * 0.36, y1 - hh - 6, n_es(v, 1 if v < 100 else 0), 12 if ult else 10.5, TINTA, "middle", 700 if ult else 500))
        if a % 10 == 0 or a == resaltado:
            cu.append(_t(x + paso * 0.36, y1 + 18, a, 11, TINTA if a == resaltado else SUAVE, "middle", 700 if a == resaltado else 400))
    cu.append(f'<line x1="{x0}" x2="{x1}" y1="{y1}" y2="{y1}" stroke="{TINTA}" stroke-width="1.4"/>')
    cu.append(_t(x0, y1 + 40, unidad, 12, SUAVE))
    cu.append(f'<rect x="{x1 - 188}" y="{y1 + 28}" width="12" height="12" fill="{CALOR}" stroke="{TINTA}"/>' + _t(x1 - 170, y1 + 39, f"{resaltado}, dato provisional", 12, TINTA))
    return svg_base(w, h, titulo, sub, "".join(cu), pie)


def _doy_txt(d: int) -> str:
    """Día del año (año no bisiesto) → «20 may»."""
    from datetime import date as _d, timedelta as _t
    f = _d(2025, 1, 1) + _t(days=int(round(d)) - 1)
    return f"{f.day} {MESES[f.month - 1][:3]}"


def svg_calendario(titulo, sub, filas, pie):
    """Dos barras sobre el calendario del año (enero-diciembre). filas: [(etiqueta, primer_dia, ultimo_dia, color, texto_derecha)]; días del año."""
    w, h = 760, 300
    x0, x1 = 54, 736
    px = lambda d: x0 + (x1 - x0) * (d - 1) / 365   # noqa: E731
    cu = []
    acum = 0
    for i, m in enumerate(MESES):
        dm = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[i]
        cu.append(f'<line x1="{px(acum + 1):.1f}" x2="{px(acum + 1):.1f}" y1="92" y2="226" stroke="{RAYA}"/>' + _t((px(acum + 1) + px(acum + dm + 1)) / 2, 244, m[:3], 11, SUAVE, "middle"))
        acum += dm
    for j, (et, a, b, col, dcha) in enumerate(filas):
        y = 104 + j * 62
        cu.append(_t(x0, y - 6, et, 12.5, TINTA, weight=600))
        cu.append(f'<rect x="{px(a):.1f}" y="{y}" width="{px(b) - px(a):.1f}" height="30" fill="{col}"/>')
        cu.append(_t(px(a) - 6, y + 20, _doy_txt(a), 12, TINTA, "end", 700))
        cu.append(_t(px(b) + 6, y + 20, f"{_doy_txt(b)} · {dcha}", 12, TINTA, "start", 700))
    cu.append(f'<line x1="{x0}" x2="{x1}" y1="228" y2="228" stroke="{TINTA}" stroke-width="1.4"/>')
    return svg_base(w, h, titulo, sub, "".join(cu), pie)


def svg_antes_ahora(titulo, sub, filas, pie):
    """filas: [(etiqueta, antes, ahora, unidad)] — dos barras por fila: antes (azul oscuro) y ahora (naranja)."""
    w, h = 760, 130 + 74 * len(filas)
    vmax = max(max(a, b) for _, a, b, _ in filas) * 1.15 or 1
    cu = [f'<rect x="24" y="68" width="12" height="12" fill="{FRIO}"/>' + _t(42, 79, "1961-1990", 12), f'<rect x="132" y="68" width="12" height="12" fill="{CALOR}"/>' + _t(150, 79, "Periodo reciente", 12)]
    for i, (et, a, b, u) in enumerate(filas):
        y = 104 + i * 74
        cu.append(_t(24, y, et, 13, TINTA, weight=600))
        for j, (v, col) in enumerate(((a, FRIO), (b, CALOR))):
            ww = 520 * v / vmax
            cu.append(f'<rect x="24" y="{y + 8 + j * 26}" width="{ww:.1f}" height="20" fill="{col}"/>' + _t(24 + ww + 8, y + 24 + j * 26, f"{n_es(v, 1)} {u}", 12.5, TINTA, weight=700 if j else 500))
    return svg_base(w, h, titulo, sub, "".join(cu), pie)


def svg_ranking(titulo, sub, filas, actual, unidad, pie):
    """Ranking de estaciones: las 10 primeras y, si no está, la actual; la actual resaltada."""
    filas = sorted(filas, key=lambda x: -x[1])
    top = filas[:10]
    if actual not in [f[0] for f in top]:
        top = top[:9] + [f for f in filas if f[0] == actual][:1]
    w, h = 760, 130 + 30 * len(top)
    vmax = max(v for _, v in top) * 1.1 or 1
    cu = []
    for i, (n, v) in enumerate(top):
        y = 84 + i * 30
        a = (n == actual)
        ww = 440 * v / vmax
        cu.append(_t(24, y + 15, n, 12.5, TINTA, weight=700 if a else 400) + f'<rect x="230" y="{y}" width="{ww:.1f}" height="20" fill="{CALOR if a else CALOR_SUAVE}"' + (f' stroke="{TINTA}" stroke-width="1.2"' if a else "") + "/>"
                  + _t(230 + ww + 8, y + 15, f"{n_es(v, 0)}", 12.5, TINTA, weight=700 if a else 500))
    cu.append(_t(230, 84 + 30 * len(top) + 8, unidad, 11.5, SUAVE))
    return svg_base(w, h, titulo, sub, "".join(cu), pie)


# ------------------------------------------------------------------------------------------ historias
def _valor_est(p):
    c = p["cifra"]
    return {"G1": c.get("calor"), "G2": c.get("calidos_pct"), "G3": c.get("mas_calidos"), "G4": c.get("d30_ahora"), "G5": c.get("noches_ahora")}.get(p["regla"])


UNIDAD = {"G1": "récords diarios de calor en lo que va de año", "G2": "% de días por encima del percentil 90 de 1961-1990", "G3": "años anteriores a 1990 igual de cálidos o más",
          "G4": "días al año con 30 °C o más (periodo reciente)", "G5": "noches al año de 20 °C o más (periodo reciente)"}
TABLA = {
    "G1": (["Estación", "Calor", "Frío", "Años"], ["", "calor", "frio", ""], lambda c: [c.get("calor"), c.get("frio"), c.get("serie_anios")]),
    "G2": (["Estación", "Cálidos %", "Fríos %", "Días"], ["", "calor", "frio", ""], lambda c: [c.get("calidos_pct"), c.get("frios_pct"), c.get("dias")]),
    "G3": (["Estación", "Años ≥", "De", "Año frío"], ["", "", "", ""], lambda c: [c.get("mas_calidos"), c.get("anios_previos"), c.get("anio_frio")]),
    "G4": (["Estación", "Antes", "Ahora", "35 °C"], ["", "", "calor", "calor"], lambda c: [c.get("d30_antes"), c.get("d30_ahora"), c.get("d35_ahora")]),
    "G5": (["Estación", "Antes", "Ahora", "Heladas"], ["", "", "calor", "frio"], lambda c: [c.get("noches_antes"), c.get("noches_ahora"), c.get("heladas_ahora")]),
}


def _nombre_est(p, ref):
    est = titulo_est(p.get("estacion") or (ref["estaciones"].get(p["ent"]) or {}).get("nombre", p["ent"]))
    cod = ((ref["estaciones"].get(p["ent"]) or {}).get("prov") or "").split(":")[-1]
    return est, (p.get("provincia") or PROV.get(cod, ""))


def _estaciones(piezas, regla, ref):
    out, usados = [], set()
    for p in piezas:
        if p["regla"] != regla or p["ambito"] != "estacion" or _valor_est(p) is None:
            continue
        est, prov = _nombre_est(p, ref)
        et = est if est.lower() == prov.lower() or not prov else f"{est}"
        s = slug(f"{prov} {est}" if prov and est.lower() != prov.lower() else est) or slug(p["ent"])
        while s in usados:
            s += "-b"
        usados.add(s)
        out.append({"p": p, "slug": s, "nombre": et, "prov": prov, "v": _valor_est(p)})
    return out


def _y(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def _desarrollo_g1(nac, ests, hist):
    c = nac["cifra"]
    ochenta = {y: v["cociente"] for y, v in hist.items() if 1980 <= y <= 1989 and v.get("cociente")}
    ymax = max(ochenta, key=ochenta.get)
    top = sorted(ests, key=lambda e: -e["p"]["cifra"]["calor"])[:3]
    d = [{"n": n_es(ochenta[ymax], 1) + " a 1", "t": f"fue la proporción más alta de los años ochenta ({ymax}). En {c['anio'] - 3}, {c['anio'] - 2} y {c['anio'] - 1} fue de "
          + _y([n_es(hist[y]["cociente"], 1) for y in (c["anio"] - 3, c["anio"] - 2, c["anio"] - 1) if y in hist]) + ".", "tono": "calor"},
         {"n": str(top[0]["p"]["cifra"]["calor"]), "t": f"récords de calor en {top[0]['nombre']}, la estación que más suma. Le siguen "
          + _y([f"{e['nombre']} ({e['p']['cifra']['calor']})" for e in top[1:]]) + ".", "tono": "calor"}]
    mas_frio = [e for e in ests if e["p"]["cifra"]["frio"] >= e["p"]["cifra"]["calor"]]
    sin_frio = sum(1 for e in ests if e["p"]["cifra"]["frio"] == 0) + max(0, c["estaciones"] - len(ests))
    if mas_frio:
        d.append({"n": str(len(mas_frio)), "t": f"de {c['estaciones']} estaciones han batido tantos o más récords de frío que de calor: " + ", ".join(e["nombre"] for e in mas_frio[:3]) + ".", "tono": "frio", "matiz": True})
    else:
        ef = max(ests, key=lambda e: e["p"]["cifra"]["frio"])
        d.append({"n": str(ef["p"]["cifra"]["frio"]), "t": f"récords de frío en {ef['nombre']}, la estación que más suma; aun así acumula {ef['p']['cifra']['calor']} de calor. "
                  f"{sin_frio} de {c['estaciones']} estaciones no han batido ninguno de frío.", "tono": "frio", "matiz": True})
    return d


def _desarrollo_g2(nac, ests, hist):
    c = nac["cifra"]
    yc = c["anio"]
    ant = [(y, hist[y]) for y in (yc - 3, yc - 2, yc - 1) if y in hist]
    alto = max(ests, key=lambda e: e["v"])
    bajo = min(ests, key=lambda e: e["v"])
    d = [{"n": f"{n1(c['noches_calidas_pct'])} %", "t": "de las noches de este año superan el percentil 90 de la mínima de 1961-1990; el 10 % es lo esperable por definición.", "tono": "calor"},
         {"n": f"{n_es(alto['v'], 0)} %", "t": f"de días cálidos en {alto['nombre']}, la estación con más. Es lo que dista más del 10 % esperable.", "tono": "calor"},
         {"n": f"{n_es(bajo['v'], 0)} %", "t": f"de días cálidos en {bajo['nombre']}, la estación con menos: también por encima del 10 % de referencia."
          if bajo["v"] > 10 else f"de días cálidos en {bajo['nombre']}, la estación con menos: es de las pocas que se queda en lo esperable.", "tono": "frio", "matiz": True}]
    if ant:
        d[0]["t"] += " En años anteriores, los días cálidos fueron " + ", ".join(f"{n1(v['cal'])} % ({y})" for y, v in ant) + "."
    return d


def _generico(p, ests):
    c = p["cifra"]
    return [{"n": str(v), "t": k.replace("_", " "), "tono": "calor"} for k, v in list(c.items())[:3] if isinstance(v, (int, float))]


def svg_reparto(titulo, sub, partes, pie):
    """Una barra horizontal partida en tramos: partes = [(etiqueta, n, color, color_texto)]. Sirve para «cuántas estaciones»."""
    w, h = 760, 300
    tot = sum(n for _, n, _, _ in partes) or 1
    x, cu = 24, []
    for et, n, col, tc in partes:
        ww = 712 * n / tot
        cu.append(f'<rect x="{x:.1f}" y="110" width="{ww:.1f}" height="64" fill="{col}" stroke="#fff" stroke-width="2"/>')
        if ww > 34:
            cu.append(_t(x + ww / 2, 150, n, 26, tc, "middle", 700))
        x += ww
    x = 24
    for i, (et, n, col, tc) in enumerate(partes):
        y = 206 + i * 22
        cu.append(f'<rect x="24" y="{y - 11}" width="12" height="12" fill="{col}"/>' + _t(44, y, f"{et}: {n} de {tot} estaciones", 12.5, TINTA))
    return svg_base(w, h, titulo, sub, "".join(cu), pie)


def _dif(ests, a, b):
    """Estaciones con ambos valores, ordenadas por (b - a) descendente: [(dif, estacion)]."""
    r = [(e["p"]["cifra"][b] - e["p"]["cifra"][a], e) for e in ests if e["p"]["cifra"].get(a) is not None and e["p"]["cifra"].get(b) is not None]
    return sorted(r, key=lambda x: -x[0])


def _desarrollo_g3(nac, ests):
    c = nac["cifra"]
    sin = sorted([e for e in ests if e["p"]["cifra"]["mas_calidos"] == 0], key=lambda e: -e["p"]["cifra"]["anios_previos"])
    con = sorted(ests, key=lambda e: -e["p"]["cifra"]["mas_calidos"])
    d = []
    if sin:
        e = sin[0]
        d.append({"n": str(e["p"]["cifra"]["anios_previos"]), "t": f"años de serie anteriores a 1990 en {e['nombre']}, la estación con más serie entre las {len(sin)} donde ninguno iguala el año más frío reciente ({e['p']['cifra']['anio_frio']}).", "tono": "calor"})
    ya = [e for e in ests if e["p"]["cifra"]["mas_calidos"] == 1]
    d.append({"n": str(c["uno"]), "t": "estaciones más donde solo un año anterior a 1990 fue igual de cálido o más. Entre ellas, " + ", ".join(e["nombre"] for e in ya[:3]) + "." if ya else
              "estaciones más donde solo un año anterior a 1990 fue igual de cálido o más.", "tono": "calor"})
    if con:
        e = con[0]
        k = e["p"]["cifra"]
        d.append({"n": f"{k['mas_calidos']} de {k['anios_previos']}", "t": f"años anteriores a 1990 fueron igual de cálidos o más que el año más frío reciente en {e['nombre']}, la estación donde más ocurre. "
                  f"En {c['total'] - c['ninguno']} de {c['total']} estaciones aún hay algún año anterior a 1990 así de cálido.", "tono": "frio", "matiz": True})
    return d


def _desarrollo_g45(regla, nac, ests):
    c = nac["cifra"]
    d = []
    if regla == "G4":
        s30 = _dif(ests, "d30_antes", "d30_ahora")
        s35 = _dif(ests, "d35_antes", "d35_ahora")
        if s30:
            dif, e = s30[0]
            d.append({"n": f"+{n_es(dif, 0)}", "t": f"días al año de 30 °C o más en {e['nombre']} ({n_es(e['p']['cifra']['d30_antes'], 0)} a {n_es(e['p']['cifra']['d30_ahora'], 0)}), el mayor aumento entre las estaciones.", "tono": "calor"})
        if s35:
            dif, e = s35[0]
            d.append({"n": f"{n_es(e['p']['cifra']['d35_antes'], 1)} a {n_es(e['p']['cifra']['d35_ahora'], 1)}", "t": f"días al año de 35 °C o más en {e['nombre']}, el mayor salto en los días muy calurosos.", "tono": "calor"})
        if s30:
            dif, e = s30[-1]
            d.append({"n": (f"+{n_es(dif, 0)}" if dif >= 0 else n_es(dif, 0)), "t": f"días al año de 30 °C o más en {e['nombre']}, la estación con menos cambio"
                      + (": aun así, no baja." if dif >= 0 else ": allí hay menos días que antes."), "tono": "frio", "matiz": True})
    else:
        sn = _dif(ests, "noches_antes", "noches_ahora")
        sh = sorted([(e["p"]["cifra"]["heladas_ahora"] - e["p"]["cifra"]["heladas_antes"], e) for e in ests if e["p"]["cifra"].get("heladas_antes") is not None and e["p"]["cifra"].get("heladas_ahora") is not None], key=lambda x: x[0])
        if sn:
            dif, e = sn[0]
            d.append({"n": f"{n_es(e['p']['cifra']['noches_antes'], 1)} a {n_es(e['p']['cifra']['noches_ahora'], 1)}", "t": f"noches al año de 20 °C o más en {e['nombre']}, el mayor aumento entre las estaciones.", "tono": "calor"})
        if sh:
            dif, e = sh[0]
            d.append({"n": f"{n_es(e['p']['cifra']['heladas_antes'], 1)} a {n_es(e['p']['cifra']['heladas_ahora'], 1)}", "t": f"días de helada al año en {e['nombre']}, la mayor bajada entre las estaciones.", "tono": "frio"})
        if sn:
            dif, e = sn[-1]
            d.append({"n": f"{n_es(e['p']['cifra']['noches_antes'], 1)} a {n_es(e['p']['cifra']['noches_ahora'], 1)}", "t": f"noches de 20 °C o más en {e['nombre']}, la estación con menos cambio: "
                      + ("allí hay menos noches cálidas que antes, al contrario que en casi todas las demás." if dif < 0 else "también sube, pero menos que en el resto."), "tono": "frio", "matiz": True})
    return d


def historia_nacional(raiz: Path, nac: dict, piezas: list, ref: dict, datos_hasta: str) -> tuple[str, dict]:
    regla = nac["regla"]
    fecha = nac["fecha_dato"][:10]
    hid = f"{fecha}-cambio-{regla.lower()}"
    ests = _estaciones(piezas, regla, ref)
    c = nac["cifra"]
    graf_dir = raiz / "docs" / "prensa" / "noticias" / "graficos"
    graf_dir.mkdir(parents=True, exist_ok=True)
    hasta = fecha_es(fecha)
    cerrado = regla in ("G3", "G4", "G5")       # 1-12-2026: comparan 1961-1990 con años cerrados; no llevan «datos hasta» ni «provisional»
    pr_ = ref.get("periodo_reciente") or [2011, 2025]
    pa_ = ref.get("periodo_antiguo") or [1961, 1990]
    periodo_txt = f"{pa_[0]}-{pa_[1]} frente a {pr_[0]}-{pr_[1]}"
    pie = (f"Fuente: calentamientoglobal.es con datos diarios validados de AEMET, {periodo_txt} · CC BY 4.0" if cerrado else
           f"Fuente: calentamientoglobal.es con datos diarios validados de AEMET, hasta el {hasta} · CC BY 4.0")
    csv_rows, cifras, tabla_unidad = [], [], UNIDAD[regla]
    sub_g = None
    if regla == "G1":
        hist = {int(y): {"cal": v[0], "fri": v[1], "est": v[2], "cociente": GA.redondea(v[0] / v[1], 1) if v[1] else None} for y, v in ref["g1_historico"].items()}
        yc = c["anio"]
        hist[yc] = {"cal": c["calor"], "fri": c["frio"], "est": c["estaciones"], "cociente": c["cociente"]}
        anios = sorted(hist)
        svg = svg_serie("Récords diarios de calor por cada récord de frío, año a año", f"Estaciones de AEMET con serie larga · {yc}: hasta el {hasta} (provisional)",
                        anios, [hist[a]["cociente"] for a in anios], yc, {1989, 2003, 2023}, "récords de calor por cada récord de frío", pie)
        csv_rows = [["anio", "records_calor", "records_frio", "estaciones", "cociente"]] + [[a, hist[a]["cal"], hist[a]["fri"], hist[a]["est"], hist[a]["cociente"]] for a in anios]
        gtit = "Récords diarios de calor por cada récord de frío, año a año"
        cifras = [{"n": f"{n_es(c['cociente'])} a 1", "l": "récords de calor por cada uno de frío", "tono": "calor"},
                  {"n": n_es(c["calor"], 0), "l": "máximas más altas para su día del año", "tono": "calor"},
                  {"n": n_es(c["frio"], 0), "l": "mínimas más bajas para su día del año", "tono": "frio"},
                  {"n": str(c["estaciones"]), "l": "estaciones de AEMET con 30 años previos", "tono": "otros"}]
        desarrollo = _desarrollo_g1(nac, ests, hist)
        metodo = ("Para cada estación de AEMET y cada día del año se compara la temperatura máxima (y la mínima) con las de todos los años anteriores de su serie. "
                  "Es récord de calor la máxima más alta de esa fecha; de frío, la mínima más baja. Solo cuentan las estaciones con al menos 30 años previos. "
                  "Se divide el total de récords de calor entre el de frío.")
    elif regla == "G2":
        hist = {int(y): {"cal": v[0], "fri": v[1], "noches_cal": v[2], "noches_fri": v[3], "est": v[4]} for y, v in ref["g2_historico"].items()}
        yc = c["anio"]
        k = "cal"
        hist[yc] = {"cal": c["calidos_pct"], "fri": c["frios_pct"], "noches_cal": c["noches_calidas_pct"], "noches_fri": c["noches_frias_pct"], "est": c["estaciones"]}
        anios = sorted(hist)
        svg = svg_serie("Días «anormalmente cálidos» respecto a 1961-1990, año a año", f"% de días por encima del percentil 90 de su día del año · {yc}: hasta el {hasta} (provisional)",
                        anios, [hist[a].get(k) for a in anios], yc, {2003, 2022}, "% de días con máxima por encima del percentil 90 de 1961-1990 (esperable: 10 %)", pie)
        csv_rows = [["anio", "pct_dias_calidos"]] + [[a, hist[a].get(k)] for a in anios]
        gtit = "Días «anormalmente cálidos» respecto a 1961-1990, año a año"
        cifras = [{"n": f"{n_es(c['calidos_pct'])} %", "l": "de los días del año supera el percentil 90 de 1961-1990", "tono": "calor"},
                  {"n": f"{n_es(c['frios_pct'])} %", "l": "de los días queda por debajo del percentil 10", "tono": "frio"},
                  {"n": str(c["estaciones"]), "l": "estaciones de AEMET", "tono": "otros"}]
        desarrollo = _desarrollo_g2(nac, ests, hist)
        metodo = ("Para cada estación y cada día del año se calcula, con 1961-1990 y una ventana de ± 7 días, el percentil 90 de la máxima y el percentil 10. "
                  "Por definición, el 10 % de los días de ese periodo queda por encima del primero. Se cuenta qué parte de los días del año en curso lo supera.")
    else:
        pr = ref.get("periodo_reciente") or [2011, 2025]
        pa = ref.get("periodo_antiguo") or [1961, 1990]
        per_rec, per_ant = f"{pr[0]}-{pr[1]}", f"{pa[0]}-{pa[1]}"
        yc = c.get("anio_cerrado")
        if regla == "G3":
            gtit = "Años de antes de 1990 que igualan al año más frío de hoy"
            sub_g = f"Estaciones de AEMET con serie larga · año más frío de los diez últimos (hasta {yc})"
            otras = c["total"] - c["ninguno"] - c["uno"]
            partes = [("Ningún año anterior a 1990 lo iguala", c["ninguno"], CALOR, "#fff"), ("Solo uno lo iguala", c["uno"], CALOR_SUAVE, TINTA), ("Dos o más lo igualan", otras, RAYA, TINTA)]
            svg = svg_reparto(gtit, sub_g, partes, pie)
            csv_rows = [["grupo", "estaciones"]] + [[a, b] for a, b, _, _ in partes]
            cifras = [{"n": f"{c['ninguno']} de {c['total']}", "l": "estaciones donde el año más frío de la última década supera a todos los anteriores a 1990", "tono": "calor"},
                      {"n": str(c["uno"]), "l": "estaciones donde solo lo iguala un año anterior a 1990", "tono": "calor"},
                      {"n": str(c["total"]), "l": "estaciones de AEMET con 25 años o más anteriores a 1990", "tono": "otros"}]
            desarrollo = _desarrollo_g3(nac, ests)
            metodo = ("Para cada estación se calcula la temperatura media de cada año como la media de (máxima + mínima) / 2, con años de al menos 350 días de datos. "
                      "Se toma el año más frío de los diez últimos años completos y se cuenta cuántos años anteriores a 1990 fueron igual de cálidos o más. Solo cuentan las estaciones con al menos 25 años anteriores a 1990.")
        else:
            if regla == "G4":
                pares = [("Días de 30 °C o más", c["d30_antes"], c["d30_ahora"], "días"), ("Días de 35 °C o más", c["d35_antes"], c["d35_ahora"], "días")]
                gtit = f"Días al año de 30 °C o más y de 35 °C o más: {per_ant} frente a {per_rec}"
                cifras = [{"n": f"{n_es(c['d30_ahora'], 0)} días", "l": f"al año con máxima de 30 °C o más en {per_rec} (en {per_ant}: {n_es(c['d30_antes'], 0)})", "tono": "calor"},
                          {"n": f"{n_es(c['primero_dias_antes'], 0)} días antes", "l": "llega el primer día de 30 °C del año", "tono": "calor"},
                          {"n": f"{n_es(c['ultimo_dias_despues'], 0)} días después", "l": "llega el último día de 30 °C del año", "tono": "calor"},
                          {"n": str(c["estaciones"]), "l": "estaciones de AEMET (mediana)", "tono": "otros"}]
                metodo = ("Para cada estación se cuentan los días de cada año con máxima de 30 °C o más (y de 35 °C o más), con años de al menos 350 días de datos, y se promedia cada periodo. "
                          "La cifra nacional es la mediana de lo que publica cada estación. El primer y el último día de 30 °C se miden en día del año.")
            else:
                pares = [("Noches de 20 °C o más", c["noches_antes"], c["noches_ahora"], "noches"), ("Días con helada", c["heladas_antes"], c["heladas_ahora"], "días")]
                gtit = f"Noches de 20 °C o más y días de helada al año: {per_ant} frente a {per_rec}"
                cifras = [{"n": f"{n_es(c['noches_ahora'], 1)} noches", "l": f"al año con mínima de 20 °C o más en {per_rec} (en {per_ant}: {n_es(c['noches_antes'], 1)})", "tono": "calor"},
                          {"n": f"{n_es(c['heladas_ahora'], 1)} días", "l": f"al año con helada (mínima de 0 °C o menos) en {per_rec} (en {per_ant}: {n_es(c['heladas_antes'], 1)})", "tono": "frio"},
                          {"n": str(c["estaciones"]), "l": "estaciones de AEMET (mediana)", "tono": "otros"}]
                metodo = ("Para cada estación se cuentan los días de cada año con mínima de 20 °C o más (noche tropical) y con mínima de 0 °C o menos (helada), con años de al menos 350 días de datos, "
                          "y se promedia cada periodo. La cifra nacional es la mediana de lo que publica cada estación.")
            svg = svg_antes_ahora(gtit, f"Mediana de {c['estaciones']} estaciones de AEMET con serie larga · {per_ant} y {per_rec}", pares, pie)
            csv_rows = [["indicador", f"antes_{per_ant}", f"periodo_{per_rec}"]] + [[a, b, d] for a, b, d, _ in pares]
            if regla == "G4":
                try:                       # gráfico de calendario: dos barras (1961-1990 y reciente) del primer al último día de 30 °C
                    g = GA.g45(GA.tablas_anuales(ref, None, None), yc)
                    (pa_, pn_), (ua_, un_) = g["p30"], g["u30"]
                    if g["n"] == c["estaciones"] and round(pa_ - pn_) == c["primero_dias_antes"] and round(un_ - ua_) == c["ultimo_dias_despues"]:
                        gtit = "La temporada de 30 °C empieza antes y acaba después"
                        sub_g = f"Mediana de {c['estaciones']} estaciones de AEMET: del primer al último día de máxima de 30 °C o más"
                        svg = svg_calendario(gtit, sub_g, [(per_ant, pa_, ua_, FRIO, f"{n_es(c['d30_antes'], 0)} días al año"), (per_rec, pn_, un_, CALOR, f"{n_es(c['d30_ahora'], 0)} días al año")], pie)
                        csv_rows = [["periodo", "primer_dia_30C_dia_del_ano", "ultimo_dia_30C_dia_del_ano", "primer_dia", "ultimo_dia", "dias_al_ano_30C"],
                                    [per_ant, round(pa_), round(ua_), _doy_txt(pa_), _doy_txt(ua_), c["d30_antes"]], [per_rec, round(pn_), round(un_), _doy_txt(pn_), _doy_txt(un_), c["d30_ahora"]]]
                except Exception as e:  # noqa: BLE001 — sin calendario, se queda el gráfico de barras de antes y ahora
                    print(f"ficha_cambio: calendario G4: {type(e).__name__}: {e}", file=sys.stderr)
            desarrollo = _desarrollo_g45(regla, nac, ests)
    (graf_dir / f"{hid}.svg").write_text(svg, encoding="utf-8")
    (graf_dir / f"{hid}.csv").write_text("\n".join(",".join(str(x) for x in r) for r in csv_rows) + "\n", encoding="utf-8")
    grafico = {"titulo": gtit, "leyenda": [], "pie": pie, "svg": f"prensa/noticias/graficos/{hid}.svg", "png": None, "ancho": 760,
               "alto": int(re.search(r'viewBox="0 0 \d+ (\d+)"', svg).group(1)), "csv": f"prensa/noticias/graficos/{hid}.csv"}
    # tabla por estación (cada fila enlaza a su versión) y una versión por estación
    cab, tonos, fcols = TABLA[regla]
    filas, provs = [], {}
    nomb = [(e["nombre"], e["v"]) for e in ests]
    for e in sorted(ests, key=lambda e: -e["v"]):
        p = e["p"]
        filas.append({"slug": e["slug"], "v": [e["nombre"]] + fcols(p["cifra"]), "sub": e["prov"]})
        gs = f"{hid}-{e['slug']}"
        (graf_dir / f"{gs}.svg").write_text(svg_ranking(f"{e['nombre']} entre las estaciones de AEMET", "Récords diarios de calor en lo que va de año" if regla == "G1" else mayuscula(UNIDAD[regla]),
                                                         nomb, e["nombre"], UNIDAD[regla], pie), encoding="utf-8")
        provs[e["slug"]] = {"provincia": e["nombre"], "territorio": e["prov"], "slug": e["slug"], "ent": p["ent"], "puntos": 0,
                            "texto": {"titular": p["titular"], "subtitulo": p["frase"], "entradilla": p["frase"], "cuerpo": [], "claves": [p["frase"]]},
                            "cifras": ([{"n": f"{c2['calor']} a {c2['frio']}", "l": "récords diarios de calor y de frío", "tono": "calor"}, {"n": str(c2["serie_anios"]), "l": f"años de serie, desde {ref['estaciones'][p['ent']]['serie'][1]}", "tono": "otros"}]
                                       if regla == "G1" and (c2 := p["cifra"]) else [{"n": n1(e["v"]) if isinstance(e["v"], (int, float)) else str(e["v"]), "l": UNIDAD[regla], "tono": "calor"}]),
                            "grafico": {"titulo": f"{e['nombre']} entre las estaciones de AEMET", "leyenda": [], "pie": pie, "svg": f"prensa/noticias/graficos/{gs}.svg", "png": None, "ancho": 760,
                                        "alto": 130 + 30 * min(10, len(ests)), "csv": None},
                            "hechos": [{"id": f"{regla.lower()}_est", "dice": p["frase"], "fuente": "AEMET, series diarias validadas"}]}
    entradilla = nac["frase"]
    if regla == "G1":
        prev = {y: v["cociente"] for y, v in hist.items() if y < c["anio"] and v.get("cociente")}
        ym = max(prev, key=prev.get)
        primera = nac["frase"].split(". Cociente")[0].rstrip(".") + "."
        entradilla = primera + (f" Supera la de cualquier año completo desde {min(prev)} (la más alta hasta ahora fue {n_es(prev[ym], 1)} a 1, en {ym})." if c["cociente"] > prev[ym]
                                else f" En {ym}, el año más alto de la serie, fue de {n_es(prev[ym], 1)} a 1.")
    if regla in ("G3", "G4", "G5") and desarrollo:
        d0 = desarrollo[0]
        seg = f"{d0['n']} {d0['t']}"
        entradilla = (nac["frase"].rstrip(".").split(". ")[0] + ".") + " " + seg[0].upper() + seg[1:]
    n_hechos = [{"id": f"{regla.lower()}_{i}", "dice": f"{d['n']} {d['t']}", "fuente": "AEMET, series diarias validadas", **({"matiz": True} if d.get("matiz") else {})} for i, d in enumerate(desarrollo)]
    n_hechos.insert(0, {"id": f"{regla.lower()}_ppal", "dice": nac["frase"], "fuente": "AEMET, series diarias validadas"})
    cita = (f"«{nac['titular']} ({periodo_txt})», según el observatorio de calentamientoglobal.es, con datos de AEMET." if cerrado else
            f"«{nac['titular']} (hasta el {hasta}, dato provisional)», según el observatorio de calentamientoglobal.es, con datos de AEMET.")
    limites = [("Son años cerrados: la comparación se revisa al cerrar cada año, cuando entra uno más en el periodo reciente."
                if (cerrado and "provisional" in x.lower()) else x) for x in nac["limites"]]
    criterios = ["solo estaciones con al menos 30 años previos", "series diarias validadas de AEMET",
                 "años cerrados: se revisa al cerrar el año" if cerrado else "dato provisional hasta cierre de año", "sin medias de España: la cifra nacional suma estaciones"]
    h = {"id": hid, "tipo": f"cambio_{regla.lower()}", "fecha": fecha, "kicker": "El cambio, en una cifra", "tono": "calor", "puntos": 0, "seccion": "planeta",
         "provisional": not cerrado, "ambito_txt": "España", "hechos": n_hechos, "cifras": cifras, "desarrollo": desarrollo, "cita": cita, "frase_citar": cita,
         "fuentes": "AEMET, series diarias validadas (archivo del observatorio)", "metodo": metodo,
         "criterios": criterios, "limites": limites,
         "pagina": "https://calentamientoglobal.es/prensa/", "tabla": {"cabecera": cab, "tonos": tonos, "filas": filas, "nota": f"{mayuscula(UNIDAD[regla])}. «Años» es la longitud de la serie de cada estación." if regla == "G1" else ""},
         "provincias": provs, "grafico": grafico, "generador": "ficha_cambio",
         "texto": {"titular": nac["titular"], "subtitulo": entradilla, "entradilla": entradilla, "cuerpo": [], "claves": [nac["frase"]]},
         "redaccion": {"modo": "plantilla", "verificado": True, "rechazos": [], "errores_plantilla": []}, "actualizada": f"{datos_hasta}T00:00:00Z"}
    if cerrado:
        h.update({"periodo": periodo_txt, "revision": "al cerrar el año", "dato_hasta": None})
    hp = raiz / "docs" / "prensa" / "noticias" / "historias"
    hp.mkdir(parents=True, exist_ok=True)
    (hp / f"{hid}.json").write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    return hid, {"noticia_id": hid, "nota": f"prensa/noticias/historias/{hid}.json", "grafico": grafico, "cifra_grande": cifras[0] if cifras else None}


def generar(raiz) -> dict:
    """Escribe la ficha de cada pieza nacional de generaciones.json y devuelve {regla: {noticia_id, nota, grafico, cifra_grande}}."""
    raiz = Path(raiz)
    f = json.loads((raiz / "docs" / "prensa" / "almacen" / "generaciones.json").read_text(encoding="utf-8"))
    with gzip.open(raiz / "docs" / "prensa" / "referencias" / "generaciones.json.gz", "rt", encoding="utf-8") as fh:
        ref = json.load(fh)
    out = {}
    for nac in (x for x in f["piezas"] if x.get("ambito") == "nacional"):
        try:
            _, d = historia_nacional(raiz, nac, f["piezas"], ref, f.get("datos_hasta") or nac["fecha_dato"])
            out[nac["regla"]] = d
        except Exception as e:  # noqa: BLE001 — una ficha rota no tumba a las demás ni a la portada
            print(f"ficha_cambio: {nac.get('regla')}: {type(e).__name__}: {e}", file=sys.stderr)
    return out


if __name__ == "__main__":
    r = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    print(json.dumps({k: v["noticia_id"] for k, v in generar(r).items()}, ensure_ascii=False))
