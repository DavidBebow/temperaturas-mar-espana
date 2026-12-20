#!/usr/bin/env python3
"""«El tiempo en Navidad» (/tiempo-navidad/): Nochebuena, Navidad, Nochevieja, Año Nuevo y Reyes, capital a capital.

Cada pasada (detrás de «Actualizar modelos por municipio», dos veces al día):
  · lee docs/modelos/<prov>.json (ECMWF, GFS, ICON y ARPEGE ya interpolados en cada municipio) y saca, para la capital
    de cada provincia, la máxima, la mínima y la lluvia previstas en cada fecha señalada, con el acuerdo entre modelos;
  · las compara con el histórico de docs/navidad/historico.json: lo que ha pasado cada una de esas fechas en la
    estación de AEMET de cada capital desde que hay registros (archivo/aemet_diario; ERA5 desde 1940 en las cinco
    capitales sin serie larga). Se calcula una vez por temporada. Comprobado el 20-12-2026 contra el almacén del
    observatorio (obs_estacion_dia_archivo y obs_capital_dia): coinciden, salvo una décima de redondeo en seis valores;
  · guarda en docs/navidad/estado.json la última previsión de cada fecha (lo que queda a la vista cuando la fecha ya ha
    pasado) y cómo ha ido cambiando día a día;
  · con --publicar, escribe la página en WordPress: el contenido fijo solo si cambia y el bloque del día en la meta
    cg_ssr_html (mismo mecanismo que /heladas/). Necesita WP_USER y WP_APP_PASSWORD.
Fuera de la temporada (1 de diciembre a 10 de enero) no hace nada: la página queda como registro.

Versión 1.0.2 · 20-12-2026 · las tablas anulan los bordes y el fondo de cabecera que les pone el tema.
Versión 1.0.1 · 20-12-2026 · el bloque del día solo usa las etiquetas que admite cg-ssr-bloque (sin input, label ni sub):
los botones de fecha van en el contenido fijo y el bloque trae los paneles.
Versión 1.0.0 · 20-12-2026.
Uso: python scripts/navidad.py [--publicar] [--forzar] [--html DIR]      Ensayos: NAVIDAD_HOY=AAAA-MM-DD
"""
from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import html
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "1.0.2"
RAIZ = Path(os.environ.get("CG_RAIZ") or Path(__file__).resolve().parent.parent)
MODELOS = RAIZ / "docs" / "modelos"
DIARIO = RAIZ / "archivo" / "aemet_diario"
ERA5 = RAIZ / "archivo" / "era5"
SALIDA = RAIZ / "docs" / "navidad"
HISTORICO = SALIDA / "historico.json"
ESTADO = SALIDA / "estado.json"
PUBLICADO = SALIDA / "publicado.json"
WEB = "https://calentamientoglobal.es"
API = os.environ.get("WP_API", WEB + "/wp-json/wp/v2")
TZ = ZoneInfo("Europe/Madrid")
AHORA = datetime.now(timezone.utc)
HOY = date.fromisoformat(os.environ["NAVIDAD_HOY"]) if os.environ.get("NAVIDAD_HOY") else AHORA.astimezone(TZ).date()
PLANTILLA = "page-templates/no-wrapper.php"
ANCLA = "CGSSRSLOT"
SLUG = "tiempo-navidad"
MIN_CAPITALES = 40          # con menos capitales con previsión, una fecha no se da por cubierta
LLUVIA = 1.0                # litros por metro cuadrado para contar un día como de lluvia

# cod, ciudad, slug de provincia en la web, INE de la capital, indicativo AEMET (None: ERA5), estación del histórico
CAPITALES = [
    ("01", "Vitoria", "alava", "01059", "9091O", "Vitoria, aeropuerto de Foronda"),
    ("02", "Albacete", "albacete", "02003", "8175", "Albacete, base aérea"),
    ("03", "Alicante", "alicante", "03014", "8025", "Alicante"),
    ("04", "Almería", "almeria", "04013", "6325O", "Almería, aeropuerto"),
    ("05", "Ávila", "avila", "05019", "2444", "Ávila"),
    ("06", "Badajoz", "badajoz", "06015", "4452", "Badajoz, aeropuerto"),
    ("07", "Palma", "baleares", "07040", "B228", "Palma, puerto"),
    ("08", "Barcelona", "barcelona", "08019", "0076", "Barcelona, aeropuerto"),
    ("09", "Burgos", "burgos", "09059", "2331", "Burgos, aeropuerto"),
    ("10", "Cáceres", "caceres", "10037", "3469A", "Cáceres"),
    ("11", "Cádiz", "cadiz", "11012", "5973", "Cádiz"),
    ("12", "Castellón", "castellon", "12040", "8500A", "Castelló-Almassora"),
    ("13", "Ciudad Real", "ciudad-real", "13034", "4121", "Ciudad Real"),
    ("14", "Córdoba", "cordoba", "14021", "5402", "Córdoba, aeropuerto"),
    ("15", "A Coruña", "a-coruna", "15030", "1387", "A Coruña"),
    ("16", "Cuenca", "cuenca", "16078", "8096", "Cuenca"),
    ("17", "Girona", "girona", "17079", "0367", "Girona, aeropuerto"),
    ("18", "Granada", "granada", "18087", "5514", "Granada, base aérea"),
    ("19", "Guadalajara", "guadalajara", "19130", None, ""),
    ("20", "San Sebastián", "gipuzkoa", "20069", "1024E", "Donostia, Igeldo"),
    ("21", "Huelva", "huelva", "21041", "4642E", "Huelva, Ronda Este"),
    ("22", "Huesca", "huesca", "22125", "9898", "Huesca, aeropuerto"),
    ("23", "Jaén", "jaen", "23050", "5270B", "Jaén"),
    ("24", "León", "leon", "24089", "2661", "León, Virgen del Camino"),
    ("25", "Lleida", "lleida", "25120", "9771C", "Lleida"),
    ("26", "Logroño", "la-rioja", "26089", "9170", "Logroño, aeropuerto"),
    ("27", "Lugo", "lugo", "27028", "1518A", "Lugo"),
    ("28", "Madrid", "madrid", "28079", "3195", "Madrid, Retiro"),
    ("29", "Málaga", "malaga", "29067", "6155A", "Málaga, aeropuerto"),
    ("30", "Murcia", "murcia", "30030", "7178I", "Murcia"),
    ("31", "Pamplona", "navarra", "31201", "9263D", "Pamplona, aeropuerto"),
    ("32", "Ourense", "ourense", "32054", "1690A", "Ourense"),
    ("33", "Oviedo", "asturias", "33044", None, ""),
    ("34", "Palencia", "palencia", "34120", None, ""),
    ("35", "Las Palmas de Gran Canaria", "las-palmas", "35016", "C649I", "aeropuerto de Gran Canaria"),
    ("36", "Pontevedra", "pontevedra", "36038", "1495", "aeropuerto de Vigo"),
    ("37", "Salamanca", "salamanca", "37274", "2867", "Salamanca, aeropuerto"),
    ("38", "Santa Cruz de Tenerife", "santa-cruz-de-tenerife", "38038", "C449C", "Santa Cruz de Tenerife"),
    ("39", "Santander", "cantabria", "39075", None, ""),
    ("40", "Segovia", "segovia", "40194", "2465", "Segovia"),
    ("41", "Sevilla", "sevilla", "41091", "5783", "Sevilla, aeropuerto"),
    ("42", "Soria", "soria", "42173", "2030", "Soria"),
    ("43", "Tarragona", "tarragona", "43148", "9981A", "Observatorio del Ebro (Tortosa)"),
    ("44", "Teruel", "teruel", "44216", "8368U", "Teruel"),
    ("45", "Toledo", "toledo", "45168", "3260B", "Toledo"),
    ("46", "Valencia", "valencia", "46250", "8416", "València"),
    ("47", "Valladolid", "valladolid", "47186", "2422", "Valladolid"),
    ("48", "Bilbao", "bizkaia", "48020", "1082", "Bilbao, aeropuerto"),
    ("49", "Zamora", "zamora", "49275", "2614", "Zamora"),
    ("50", "Zaragoza", "zaragoza", "50297", "9434", "Zaragoza, aeropuerto"),
    ("51", "Ceuta", "ceuta", "51001", None, ""),
    ("52", "Melilla", "melilla", "52001", "6000A", "Melilla"),
]
CIUDAD = {c[0]: c[1] for c in CAPITALES}
LUGAR = dict(CIUDAD, **{"35": "Aeropuerto de Gran Canaria", "36": "Aeropuerto de Vigo", "43": "Tortosa"})
NOMBRES = {"12-24": "Nochebuena", "12-25": "Navidad", "12-31": "Nochevieja", "01-01": "Año Nuevo", "01-06": "Reyes"}
ORDEN = ["12-24", "12-25", "12-31", "01-01", "01-06"]
MOD = {"ecmwf": "ECMWF", "gfs": "GFS", "icon": "ICON", "arpege": "ARPEGE"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
TEMPORADA = HOY.year if HOY.month >= 7 else HOY.year - 1


def fecha_de(k: str) -> date:
    m, d = int(k[:2]), int(k[3:])
    return date(TEMPORADA if m == 12 else TEMPORADA + 1, m, d)


def log(m: str) -> None:
    print(time.strftime("%H:%M:%S ") + m, flush=True)


def leer_json(p: Path, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return defecto


def escribir(p: Path, texto: str) -> bool:
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() and p.read_text(encoding="utf-8") == texto:
        return False
    p.write_text(texto, encoding="utf-8")
    return True


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def f1(v) -> str:
    return f"{round(float(v) + 1e-9, 1):.1f}".replace(".", ",").replace("-", "−")


def f0(v) -> str:
    return f"{round(float(v) + 1e-9):d}".replace("-", "−")


def sig(v) -> str:
    v = round(float(v) + 1e-9, 1)
    return ("+" if v > 0 else "") + f1(v)


def dia_largo(d: date, anio: bool = False) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}" + (f" de {d.year}" if anio else "")


def dia_corto(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


def lista(xs: list) -> str:
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


# ------------------------------------------------------------------------------------------------------------ histórico
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def leer_serie(cod: str, ind: str | None) -> dict:
    """{fecha: (tmax, tmin, lluvia)} de la estación de AEMET o, sin serie larga, de ERA5 (1940-2025 más el año en curso)."""
    out = {}
    if ind:
        fuentes = [(DIARIO / f"{ind}.csv.gz", "prec")]
    else:
        fuentes = [(ERA5 / cod / "hasta_2025_era5.csv.gz", "lluvia")] + [(p, "lluvia") for p in sorted((ERA5 / cod).glob("20??.csv"))]
    for ruta, campo in fuentes:
        if not ruta.exists():
            continue
        datos = gzip.decompress(ruta.read_bytes()) if ruta.suffix == ".gz" else ruta.read_bytes()
        for f in csv.DictReader(io.StringIO(datos.decode("utf-8"))):
            try:
                d = date.fromisoformat(f["fecha"])
            except (KeyError, ValueError):
                continue
            out[d] = (_num(f.get("tmax")), _num(f.get("tmin")), _num(f.get(campo)))
    return out


def construir_historico() -> dict:
    """Lo que ha pasado en cada fecha señalada desde que hay registros. Cambia una vez al año: se guarda por temporada."""
    r1 = lambda v: None if v is None else round(float(v) + 1e-9, 1) + 0.0  # noqa: E731
    out = {"v": 1, "temporada": TEMPORADA, "generado": HOY.isoformat(), "fechas": ORDEN,
           "normal": "1991-2020 (media de la fecha y los dos días de antes y de después)", "capitales": {}}
    anual: dict = {}
    for cod, _, _, _, ind, est in CAPITALES:
        s = leer_serie(cod, ind)
        if not s:
            raise RuntimeError(f"sin serie diaria para la capital {cod}")
        cap = {"fuente": "aemet" if ind else "era5", "estacion": est, "f": {}}
        for k in ORDEN:
            m, dd = int(k[:2]), int(k[3:])
            ult_anio = TEMPORADA - 1 if m == 12 else TEMPORADA
            filas = [(d.year, *v) for d, v in s.items() if d.month == m and d.day == dd and d.year <= ult_anio]
            tx = [(v[1], v[0]) for v in filas if v[1] is not None]
            tn = [(v[2], v[0]) for v in filas if v[2] is not None]
            ll = [(v[3], v[0]) for v in filas if v[3] is not None]
            vx, vn = [], []
            for y in range(1991, 2021):
                for j in range(-2, 3):
                    v = s.get(date(y, m, dd) + timedelta(days=j))
                    if v and v[0] is not None:
                        vx.append(v[0])
                    if v and v[1] is not None:
                        vn.append(v[1])
            e = {"n": len(tx), "desde": min(y for _, y in tx) if tx else None,
                 "txn": r1(sum(vx) / len(vx)) if len(vx) >= 100 else None,
                 "tnn": r1(sum(vn) / len(vn)) if len(vn) >= 100 else None,
                 "txmax": [r1(max(tx)[0]), max(tx)[1]] if tx else None, "txmin": [r1(min(tx)[0]), min(tx)[1]] if tx else None,
                 "tnmin": [r1(min(tn)[0]), min(tn)[1]] if tn else None,
                 "nll": len(ll), "llueve": sum(1 for v, _ in ll if v >= LLUVIA),
                 "llmax": [r1(max(ll)[0]), max(ll)[1]] if ll and max(ll)[0] >= LLUVIA else None}
            u = [v for v in filas if v[0] == ult_anio]
            if u and u[0][1] is not None:
                e["ult"] = [r1(u[0][1]), r1(u[0][2]), r1(u[0][3])]
            cap["f"][k] = e
        # el cambio: máxima media del 24 y el 25 de diciembre, 1961-1990 frente a 1996-2025
        par = {}
        for y in range(1900, TEMPORADA):
            a, b = s.get(date(y, 12, 24)), s.get(date(y, 12, 25))
            if a and b and a[0] is not None and b[0] is not None:
                par[y] = (a[0] + b[0]) / 2
        d1 = [t for y, t in par.items() if 1961 <= y <= 1990]
        d2 = [t for y, t in par.items() if 1996 <= y <= 2025]
        if ind and len(d1) >= 25 and len(d2) >= 25:
            cap["cambio"] = {"antes": r1(sum(d1) / len(d1)), "ahora": r1(sum(d2) / len(d2)),
                             "dif": r1(sum(d2) / len(d2) - sum(d1) / len(d1)), "n1": len(d1), "n2": len(d2)}
            ref = [t for y, t in par.items() if 1991 <= y <= 2020]
            if len(ref) >= 25:
                base = sum(ref) / len(ref)
                for y, t in par.items():
                    if y >= 1951:
                        anual.setdefault(y, []).append(t - base)
        out["capitales"][cod] = cap
    ncap = sum(1 for v in out["capitales"].values() if "cambio" in v)
    out["nacional"] = {"capitales": ncap, "serie": [[y, r1(sum(v) / len(v)), len(v)] for y, v in sorted(anual.items())
                                                    if len(v) >= max(10, ncap * 0.6)]}
    return out


def historico() -> dict:
    h = leer_json(HISTORICO, None)
    if h and h.get("temporada") == TEMPORADA and len(h.get("capitales") or {}) == len(CAPITALES):
        return h
    log("Calculando el histórico desde archivo/aemet_diario y archivo/era5…")
    h = construir_historico()
    escribir(HISTORICO, json.dumps(h, ensure_ascii=False, separators=(",", ":")))
    return h


# ------------------------------------------------------------------------------------------------------------ previsión
def cargar_modelos() -> tuple[dict, dict]:
    """→ ({cod: {modelo: {f, tx, tn, ll}}}, {modelo: pasada})"""
    out, pasadas = {}, {}
    for cod, _, _, ine, _, _ in CAPITALES:
        d = leer_json(MODELOS / f"{cod}.json", None)
        if not d:
            continue
        for k, v in (d.get("modelos") or {}).items():
            if v.get("run") and v["run"] > pasadas.get(k, ""):
                pasadas[k] = v["run"]
        m = (d.get("municipios") or {}).get(ine)
        if m:
            out[cod] = {k: v for k, v in m.items() if k in MOD and isinstance(v, dict) and v.get("f")}
    return out, pasadas


def prevision(mods: dict, d: date) -> dict | None:
    tx, tn, ll, usados = [], [], [], []
    for k in MOD:
        v = mods.get(k)
        if not v:
            continue
        i = (d - date.fromisoformat(v["f"])).days
        try:
            a, b, c = v["tx"][i], v["tn"][i], v["ll"][i]
        except (IndexError, KeyError, TypeError):
            continue
        if i < 0 or a is None or b is None:
            continue
        tx.append(float(a)); tn.append(float(b)); ll.append(float(c or 0)); usados.append(k)  # noqa: E702
    if not tx:
        return None
    n = len(tx)
    return {"tx": round(sum(tx) / n, 1), "txlo": round(min(tx), 1), "txhi": round(max(tx), 1),
            "tn": round(sum(tn) / n, 1), "tnlo": round(min(tn), 1), "tnhi": round(max(tn), 1),
            "ll": round(sum(ll) / n, 1), "lln": sum(1 for x in ll if x >= LLUVIA), "n": n, "mods": usados}


def resumen(caps: dict, hist: dict, k: str) -> dict:
    an, lluvia, alguna, hel = [], [], [], []
    for cod, p in caps.items():
        txn = hist["capitales"][cod]["f"][k].get("txn")
        if txn is not None:
            an.append(p["tx"] - txn)
        if p["lln"] * 2 > p["n"] or (p["n"] == 1 and p["lln"] == 1):
            lluvia.append(cod)
        elif p["lln"] >= 1:
            alguna.append(cod)
        if p["tn"] <= 0:
            hel.append(cod)
    fria = min(caps, key=lambda c: caps[c]["tn"])
    calida = max(caps, key=lambda c: caps[c]["tx"])
    return {"n": len(caps), "anom": round(sum(an) / len(an), 1) if an else None, "lluvia": lluvia, "alguna": alguna,
            "heladas": hel, "fria": [fria, caps[fria]["tn"]], "calida": [calida, caps[calida]["tx"]],
            "horquilla": round(sum(p["txhi"] - p["txlo"] for p in caps.values()) / len(caps), 1),
            "modelos": max(p["n"] for p in caps.values())}


def calcular(hist: dict) -> dict:
    """Actualiza y devuelve el estado: la última previsión de cada fecha y su evolución día a día."""
    est = leer_json(ESTADO, {})
    if est.get("temporada") != TEMPORADA:
        est = {"temporada": TEMPORADA, "fechas": {}, "evolucion": {}}
    mods, pasadas = cargar_modelos()
    est["pasadas"] = pasadas
    est["actualizado"] = AHORA.astimezone(TZ).strftime("%Y-%m-%dT%H:%M")
    for k in ORDEN:
        d = fecha_de(k)
        if d < HOY:
            continue
        caps = {}
        for cod in mods:
            p = prevision(mods[cod], d)
            if p:
                caps[cod] = p
        if len(caps) < MIN_CAPITALES:
            continue
        r = resumen(caps, hist, k)
        est["fechas"][k] = {"dia": HOY.isoformat(), "caps": caps, "resumen": r}
        ev = [e for e in est["evolucion"].get(k, []) if e["dia"] != HOY.isoformat()]
        ev.append({"dia": HOY.isoformat(), "anom": r["anom"], "lluvia": len(r["lluvia"]), "alguna": len(r["alguna"]),
                   "heladas": len(r["heladas"]), "modelos": r["modelos"]})
        est["evolucion"][k] = ev
    return est


# ---------------------------------------------------------------------------------------------------------------- textos
def confianza(d: date) -> tuple[str, str]:
    n = (d - HOY).days
    if n < 0:
        return "pasada", "Ya ha pasado"
    if n <= 2:
        return "alta", "Previsión firme"
    if n <= 5:
        return "media", "Bastante fiable"
    if n <= 9:
        return "baja", "Tendencia"
    return "minima", "Primera tendencia"


def frase_temp(r: dict) -> str:
    a = r["anom"]
    if a is None:
        return ""
    if a >= 1.5:
        return f"{f1(a)} °C más cálida de lo normal"
    if a <= -1.5:
        return f"{f1(-a)} °C más fría de lo normal"
    return "temperaturas cerca de lo normal"


def frase_lluvia(r: dict) -> str:
    n, m = len(r["lluvia"]), len(r["alguna"])
    if n == 0 and m == 0:
        return "sin lluvia en ninguna capital"
    if n == 0:
        return f"sin lluvia clara (solo algún modelo la ve en {m} {'capital' if m == 1 else 'capitales'})"
    if n <= 6:
        return "lluvia en " + lista([CIUDAD[c] for c in r["lluvia"]])
    return f"lluvia en {n} de {r['n']} capitales"


def mayus(s: str) -> str:
    return s[:1].upper() + s[1:]


def cuando(d: date) -> str:
    n = (d - HOY).days
    return "hoy" if n == 0 else "mañana" if n == 1 else f"faltan {n} días" if n > 1 else "ya ha pasado"


def pasada_txt(p: dict) -> str:
    out = []
    for k in MOD:
        if p.get(k):
            t = p[k]
            out.append(f"{MOD[k]} {int(t[8:10])}-{int(t[5:7])} {t[11:13]} h UTC")
    return " · ".join(out)


# ------------------------------------------------------------------------------------------------------------------- CSS
FUENTE = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" '
          'crossorigin><link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800'
          '&amp;display=swap" rel="stylesheet">')
CSS = FUENTE + """<style>
.cgnav{--tinta:#1a2530;--gris:#5d6b78;--escarcha:#eaf3fa;--hielo:#24608f;--noche:#0f3554;--brasa:#c4471d;--linea:#e3e8ec;
--p-txt:#e8f1f8;--p-sub:#b9cddc;--p-mut:#8fa9bd;--p-cristal:#bfe6ff;--p-brasa:#ff7a45;--oro:#e8b04a;
max-width:1120px;margin:0 auto;padding:24px 20px 12px;box-sizing:border-box;background:#fff;color:var(--tinta);
font:17px/1.62 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.cgnav *{box-sizing:border-box}
.cgnav a{color:var(--hielo);text-decoration-thickness:1px;text-underline-offset:3px}.cgnav a:hover{color:var(--noche)}
.cgnav h1,.cgnav h2,.cgnav h3,.cgnav-t b,.cgnav-dato b,.cgnav-n{font-family:"Bricolage Grotesque",-apple-system,"Segoe UI",sans-serif}
.cgnav h2{font-size:30px;line-height:1.15;letter-spacing:-.015em;font-weight:720;margin:56px 0 12px;color:var(--noche)}
.cgnav h3{font-size:18px;line-height:1.35;margin:0;font-weight:700}
.cgnav p{margin:0 0 14px;max-width:70ch}
.cgnav-panel{background:radial-gradient(1100px 520px at 88% -12%,#1d4a6e 0,#0c2133 58%);color:var(--p-txt);border-radius:28px 28px 0 0;padding:40px 44px 4px}
.cgnav-dia{background:#0c2133;color:var(--p-txt);border-radius:0 0 28px 28px;padding:1px 44px 36px}
.cgnav-panel a{color:var(--p-cristal)}.cgnav-panel a:hover{color:#fff}
.cgnav-migas{font-size:14px;color:var(--p-mut);margin:0 0 16px}.cgnav-migas a{color:var(--p-mut);text-decoration:none}
.cgnav-migas span{margin:0 6px;opacity:.6}
.cgnav h1{font-size:50px;line-height:1.02;letter-spacing:-.025em;font-weight:760;margin:0 0 18px;color:#fff}
.cgnav h1 span{display:block;font-size:.5em;line-height:1.18;font-weight:560;letter-spacing:-.01em;color:#9fd2f3;margin-top:8px}
.cgnav .lede{font-size:18.5px;line-height:1.55;margin:0;color:var(--p-sub);max-width:44em}
.cgnav-hoy{margin:30px 0 0;font-size:21px;line-height:1.4;color:#fff;font-weight:600;max-width:40em}
.cgnav-act{font-size:13.5px;color:var(--p-mut);margin:10px 0 0;max-width:none}
.cgnav-ts{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:26px 0 0}
.cgnav-t{background:rgba(255,255,255,.06);border:1px solid rgba(191,230,255,.16);border-radius:20px;padding:18px 18px 16px;display:flex;flex-direction:column}
.cgnav-t small{font-size:13px;color:var(--p-mut);display:block;line-height:1.35}
.cgnav-t b{display:block;font-size:24px;line-height:1.1;color:#fff;font-weight:740;letter-spacing:-.01em;margin:0 0 2px}
.cgnav-n{font-size:44px;line-height:1;font-weight:760;letter-spacing:-.02em;margin:14px 0 2px;color:#fff}
.cgnav-n.c{color:var(--p-brasa)}.cgnav-n.f{color:var(--p-cristal)}
.cgnav-n span{display:block;font-size:13.5px;line-height:1.3;font-weight:600;letter-spacing:0;color:var(--p-sub);margin-top:6px;bottom:0}
.cgnav-t p{font-size:14.5px;line-height:1.45;color:var(--p-sub);margin:8px 0 0}
.cgnav-t ul{list-style:none;margin:10px 0 0;padding:0;font-size:13.5px;color:var(--p-sub)}
.cgnav-t li{padding:5px 0;border-top:1px solid rgba(191,230,255,.12)}
.cgnav-conf{margin-top:auto;padding-top:12px;font-size:12.5px;color:var(--p-mut);display:flex;align-items:center;gap:7px}
.cgnav-conf .b{display:inline-flex;gap:3px;flex:none}.cgnav-conf .b span{display:block;width:14px;height:5px;border-radius:3px;background:rgba(191,230,255,.2)}
.cgnav-conf .b span.on{background:var(--oro)}
.cgnav-tab{position:absolute;opacity:0;pointer-events:none}
.cgnav-flujo{display:flex;flex-direction:column}.cgnav-flujo>*{order:9}.cgnav-flujo>.cgnav-labs{order:3;margin-top:6px}
.cgnav .cg-ssr-slot{display:contents;visibility:hidden;font-size:0;line-height:0}
.cgnav .cg-ssr-slot>div{visibility:visible;font-size:17px;line-height:1.62}
.cgnav .cgnav-dia{order:1}.cgnav .cgnav-capi{order:2}.cgnav .cgnav-pans{order:4}
.cgnav-capi h2{margin-top:52px}
.cgnav-labs{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 14px}
.cgnav-labs label{cursor:pointer;border:1px solid var(--linea);border-radius:999px;padding:8px 16px;font-size:15px;font-weight:600;color:var(--gris);background:#fff}
.cgnav-labs label:hover{border-color:var(--hielo);color:var(--hielo)}
.cgnav-pan{display:none}
#cgnav-p1:checked~.cgnav-labs label[for=cgnav-p1],#cgnav-p2:checked~.cgnav-labs label[for=cgnav-p2],#cgnav-p3:checked~.cgnav-labs label[for=cgnav-p3],#cgnav-p4:checked~.cgnav-labs label[for=cgnav-p4],#cgnav-p5:checked~.cgnav-labs label[for=cgnav-p5],
#cgnav-h1:checked~.cgnav-labs label[for=cgnav-h1],#cgnav-h2:checked~.cgnav-labs label[for=cgnav-h2],#cgnav-h3:checked~.cgnav-labs label[for=cgnav-h3],#cgnav-h4:checked~.cgnav-labs label[for=cgnav-h4],#cgnav-h5:checked~.cgnav-labs label[for=cgnav-h5]{background:var(--noche);border-color:var(--noche);color:#fff}
#cgnav-p1:checked~.cg-ssr-slot .cgnav-pan.k1,#cgnav-p2:checked~.cg-ssr-slot .cgnav-pan.k2,#cgnav-p3:checked~.cg-ssr-slot .cgnav-pan.k3,#cgnav-p4:checked~.cg-ssr-slot .cgnav-pan.k4,#cgnav-p5:checked~.cg-ssr-slot .cgnav-pan.k5,
#cgnav-h1:checked~.cgnav-pan.k1,#cgnav-h2:checked~.cgnav-pan.k2,#cgnav-h3:checked~.cgnav-pan.k3,#cgnav-h4:checked~.cgnav-pan.k4,#cgnav-h5:checked~.cgnav-pan.k5{display:block}
.cgnav-tab:focus-visible~.cgnav-labs{outline:2px solid var(--brasa);outline-offset:4px;border-radius:999px}
.cgnav-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.cgnav .cgnav-tabla{width:100%;border-collapse:collapse;border:0;font-size:15.5px;margin:4px 0 8px;min-width:640px;background:transparent}
.cgnav .cgnav-tabla th,.cgnav .cgnav-tabla td{border:0;border-bottom:1px solid var(--linea);padding:10px 12px 10px 0;text-align:left;vertical-align:top;background:transparent}
.cgnav .cgnav-tabla th{font-size:13.5px;color:var(--gris);font-weight:600;line-height:1.3}
.cgnav .cgnav-tabla td a{font-weight:600}
.cgnav .cgnav-tabla tbody tr:hover td{background:var(--escarcha)}
.cgnav-tabla td small{display:block;font-size:13px;color:var(--gris);line-height:1.35}
.cgnav-tabla td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.cgnav-pill{display:inline-block;border-radius:999px;padding:2px 10px;font-size:14px;font-weight:650;font-variant-numeric:tabular-nums;background:#eef1f4;color:var(--tinta)}
.cgnav-pill.c{background:#fde9df;color:#9c3413}.cgnav-pill.f{background:#e1eefa;color:#17507c}
.cgnav-gota{color:var(--hielo);font-weight:650}.cgnav-seco{color:var(--gris)}
.cgnav-nota{font-size:14.5px;color:var(--gris);max-width:none}
.cgnav-datos{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:18px 0 6px}
.cgnav-dato{border:1px solid var(--linea);border-radius:20px;padding:18px 20px}
.cgnav-dato small{font-size:13.5px;color:var(--gris);display:block}
.cgnav-dato b{display:block;font-size:38px;line-height:1.05;font-weight:760;letter-spacing:-.02em;margin:6px 0 4px;color:var(--noche)}
.cgnav-dato b.c{color:var(--brasa)}.cgnav-dato b.f{color:var(--hielo)}
.cgnav-dato span{font-size:15px;line-height:1.45;display:block}
.cgnav-fig{margin:18px 0 6px}.cgnav-svg{display:block;width:100%;height:auto;overflow:visible}
.cgnav-svg text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.cgnav-fig figcaption{font-size:14.5px;color:var(--gris);margin-top:8px}
.cgnav-faq details{border-bottom:1px solid var(--linea);padding:14px 0}.cgnav-faq summary{cursor:pointer;list-style:none}
.cgnav-faq summary::-webkit-details-marker{display:none}.cgnav-faq summary h3{display:inline}
.cgnav-faq summary:before{content:"+";display:inline-block;width:22px;font-weight:700;color:var(--hielo)}
.cgnav-faq details[open] summary:before{content:"−"}.cgnav-faq details p{margin:10px 0 0 22px}
.cgnav-metodo{background:#f6f8fa;border-radius:20px;padding:22px 26px 10px;margin:40px 0 0;font-size:15.5px}
.cgnav-metodo h2{font-size:22px;margin:0 0 10px}.cgnav-metodo p{max-width:none}
.cgnav-mas{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 30px;padding:0;list-style:none}
.cgnav-mas a{display:inline-block;border:1px solid var(--linea);border-radius:999px;padding:8px 16px;text-decoration:none;font-size:15px;font-weight:600}
.cgnav-mas a:hover{border-color:var(--hielo)}
@media(max-width:980px){.cgnav-ts{grid-template-columns:repeat(2,minmax(0,1fr))}.cgnav-t:first-child{grid-column:1/-1}}
@media(max-width:700px){.cgnav{padding:12px 12px 8px;font-size:16.5px}.cgnav .cg-ssr-slot>div{font-size:16.5px}.cgnav-panel{padding:26px 20px 2px;border-radius:22px 22px 0 0}.cgnav-dia{padding:1px 20px 24px;border-radius:0 0 22px 22px}
.cgnav h1{font-size:36px}.cgnav h2{font-size:25px;margin-top:44px}.cgnav-hoy{font-size:18.5px}.cgnav-n{font-size:38px}
.cgnav-ts{gap:10px}.cgnav-t{padding:15px 14px}.cgnav-t b{font-size:21px}.cgnav-labs label{padding:7px 13px;font-size:14.5px}
.cgnav-dato b{font-size:32px}.cgnav-metodo{padding:18px 16px 6px}}
</style>"""


# -------------------------------------------------------------------------------------------------- el bloque del día
def tarjeta(k: str, est: dict, hist: dict) -> str:
    d = fecha_de(k)
    cab = f'<small>{esc(dia_largo(d))} · {esc(cuando(d))}</small><b>{esc(NOMBRES[k])}</b>'
    e = est["fechas"].get(k)
    if not e:
        entra = d - timedelta(days=13)
        nt = [hist["capitales"][c]["f"][k] for c in hist["capitales"]]
        ll = sum(1 for x in nt if x["nll"] and x["llueve"] / x["nll"] >= .3)
        return (f'<div class="cgnav-t">{cab}<div class="cgnav-n">—</div>'
                f'<p>Todavía fuera del alcance de los modelos: entra en la previsión hacia el {esc(dia_corto(entra))}. '
                f'En el archivo, ese día llueve al menos tres de cada diez años en {ll} de las 52 capitales.</p>'
                f'<div class="cgnav-conf">Sin previsión todavía</div></div>')
    r = e["resumen"]
    a = r["anom"] or 0
    cls = "c" if a >= 1.5 else "f" if a <= -1.5 else ""
    nivel, txt = confianza(d)
    on = {"alta": 4, "media": 3, "baja": 2, "minima": 1, "pasada": 0}[nivel]
    barras = "".join(f'<span class="{"on" if i < on else "off"}"></span>' for i in range(4))
    if nivel == "pasada":
        pie = f'<div class="cgnav-conf">Última previsión, del {esc(dia_corto(date.fromisoformat(e["dia"])))}</div>'
    else:
        pie = f'<div class="cgnav-conf"><span class="b">{barras}</span>{esc(txt)} · {r["modelos"]} {"modelo" if r["modelos"] == 1 else "modelos"}</div>'
    fr, ca = r["fria"], r["calida"]
    return (f'<div class="cgnav-t">{cab}<div class="cgnav-n {cls}">{esc(sig(a))}<span>°C de media frente a lo normal</span></div>'
            f'<p>{esc(mayus(frase_lluvia(r)))}.</p>'
            f'<ul><li>La más fría: {esc(CIUDAD[fr[0]])}, mínima de {esc(f1(fr[1]))} °C</li>'
            f'<li>La más templada: {esc(CIUDAD[ca[0]])}, máxima de {esc(f1(ca[1]))} °C</li>'
            f'<li>Mínima bajo cero en {"ninguna capital" if not r["heladas"] else "1 capital" if len(r["heladas"]) == 1 else str(len(r["heladas"])) + " capitales"}</li></ul>{pie}</div>')


def titular(est: dict) -> str:
    ks = [k for k in ("12-24", "12-25") if est["fechas"].get(k) and fecha_de(k) >= HOY]
    if not ks:
        ks = [k for k in ORDEN if est["fechas"].get(k) and fecha_de(k) >= HOY][:1]
    if not ks:
        return "Las fechas de esta Navidad ya han pasado: abajo queda la última previsión que se dio para cada una y cómo han sido desde que hay registros."
    out = []
    for k in ks:
        r = est["fechas"][k]["resumen"]
        t = frase_temp(r)
        out.append(f"{NOMBRES[k]}, {'con ' + t if t.startswith('temp') else t + ' de media en las capitales'} y {frase_lluvia(r)}")
    return ". ".join(out) + "."


def tabla_prevision(k: str, est: dict, hist: dict) -> str:
    e = est["fechas"].get(k)
    d = fecha_de(k)
    if not e:
        return (f'<p class="cgnav-nota">El {esc(dia_largo(d))} todavía queda fuera del alcance de los modelos (14-15 días). '
                f'Mientras tanto, más abajo está lo que ha pasado ese día desde que hay registros.</p>')
    filas = []
    for cod, ciudad, slug, _, _, _ in sorted(CAPITALES, key=lambda c: c[1].lower().replace("á", "a").replace("ó", "o").replace("é", "e")):
        p = e["caps"].get(cod)
        h = hist["capitales"][cod]["f"][k]
        if not p:
            continue
        an = (p["tx"] - h["txn"]) if h.get("txn") is not None else None
        pill = "—" if an is None else f'<span class="cgnav-pill {"c" if an >= 1.5 else "f" if an <= -1.5 else ""}">{esc(sig(an))} °C</span>'
        rango = f'<small>entre {esc(f1(p["txlo"]))} y {esc(f1(p["txhi"]))}</small>' if p["n"] > 1 and p["txhi"] - p["txlo"] >= 0.1 else ""
        if p["lln"] == 0:
            llu = '<span class="cgnav-seco">Sin lluvia</span>'
        else:
            llu = (f'<span class="cgnav-gota">{esc(f1(p["ll"]))} l/m²</span><small>la ve{"n" if p["lln"] > 1 else ""} {p["lln"]} de '
                   f'{p["n"]} modelos</small>')
        arch = f'{h["llueve"]} de {h["nll"]} años' if h.get("nll") else "—"
        filas.append(f'<tr><td><a href="/el-tiempo/{esc(slug)}/">{esc(ciudad)}</a></td>'
                     f'<td class="num">{esc(f1(p["tx"]))} °C{rango}</td><td class="num">{esc(f1(p["tn"]))} °C</td>'
                     f'<td class="num">{pill}<small>normal: {esc(f1(h["txn"])) if h.get("txn") is not None else "—"} °C</small></td>'
                     f'<td>{llu}</td><td class="num">{arch}</td></tr>')
    pas = f' Última previsión, del {esc(dia_corto(date.fromisoformat(e["dia"])))}.' if d < HOY else ""
    return (f'<div class="cgnav-scroll"><table class="cgnav-tabla"><thead><tr><th>Capital</th><th>Máxima prevista</th><th>Mínima prevista</th>'
            f'<th>Máxima frente a lo normal</th><th>Lluvia prevista</th><th>Llovió ese día en…</th></tr></thead><tbody>'
            + "".join(filas) + f'</tbody></table></div><p class="cgnav-nota">{esc(NOMBRES[k])}, {esc(dia_largo(d, True))}.{pas} '
            f'Máxima y mínima: media de los modelos que alcanzan ese día, con el valor más bajo y el más alto debajo. '
            f'Lluvia: 1 l/m² o más en el día. Lo normal: 1991-2020.</p>')


def ssr(est: dict, hist: dict) -> str:
    act = datetime.fromisoformat(est["actualizado"])
    cab = ('<div class="cgnav-dia">' f'<p class="cgnav-hoy">{esc(titular(est))}</p>'
           f'<p class="cgnav-act">Actualizado el {esc(dia_corto(act.date()))} de {act.year} a las {act:%H:%M} · '
           f'pasadas: {esc(pasada_txt(est.get("pasadas") or {}))}</p>'
           '<div class="cgnav-ts">' + "".join(tarjeta(k, est, hist) for k in ORDEN) + "</div>")
    pans = "".join(f'<div class="cgnav-pan k{i + 1}">{tabla_prevision(k, est, hist)}</div>' for i, k in enumerate(ORDEN))
    return (cab + "</div>" + '<div class="cgnav-capi"><h2 id="capitales">La previsión de cada fecha, capital a capital</h2>'
            '<p>Pulsa en una fecha para ver sus 52 capitales, y en una capital para ir a la previsión de todos los '
            'municipios de su provincia.</p></div>' + '<div class="cgnav-pans">' + pans + "</div>")


def proxima(est: dict) -> int:
    """Índice de la fecha que sale abierta: la primera que queda por llegar y tiene previsión."""
    return next((i for i, k in enumerate(ORDEN) if fecha_de(k) >= HOY and est["fechas"].get(k)), 0)


# ------------------------------------------------------------------------------------------------- el contenido fijo
def svg_serie(serie: list) -> str:
    w, hh, ml, mr, mt, mb = 1000, 320, 44, 8, 14, 30
    tope = max(4.0, max(abs(v) for _, v, _ in serie))
    tope = float(int(tope) + 1)
    y0 = mt + (hh - mt - mb) / 2
    esc_y = (hh - mt - mb) / 2 / tope
    n = len(serie)
    paso = (w - ml - mr) / n
    s = [f'<svg class="cgnav-svg" viewBox="0 0 {w} {hh}" role="img" aria-label="Máxima del 24 y 25 de diciembre frente a lo normal, '
         f'año a año desde {serie[0][0]}">']
    for g in range(-int(tope), int(tope) + 1, 2):
        y = y0 - g * esc_y
        s.append(f'<line x1="{ml}" x2="{w - mr}" y1="{y:.1f}" y2="{y:.1f}" stroke="{"#9aa7b3" if g == 0 else "#e3e8ec"}" stroke-width="1"/>'
                 f'<text x="{ml - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12" fill="#5d6b78">{("+" if g > 0 else "") + str(g).replace("-", "−")}</text>')
    for i, (y, v, _) in enumerate(serie):
        x = ml + i * paso + 1
        alto = abs(v) * esc_y
        s.append(f'<rect x="{x:.1f}" y="{(y0 - alto if v >= 0 else y0):.1f}" width="{paso - 2:.1f}" height="{max(alto, .6):.1f}" rx="1.5" '
                 f'fill="{"#c4471d" if v >= 0 else "#24608f"}"><title>{y}: {sig(v)} °C</title></rect>')
        if y % 10 == 0:
            s.append(f'<text x="{x + paso / 2 - 1:.1f}" y="{hh - 8}" text-anchor="middle" font-size="12" fill="#5d6b78">{y}</text>')
    s.append("</svg>")
    return "".join(s)


def extremos(hist: dict, k: str) -> dict:
    cs = hist["capitales"]
    am = [c for c in cs if cs[c]["fuente"] == "aemet"]
    fr = min((c for c in am if cs[c]["f"][k].get("tnmin")), key=lambda c: cs[c]["f"][k]["tnmin"][0])
    ca = max((c for c in am if cs[c]["f"][k].get("txmax")), key=lambda c: cs[c]["f"][k]["txmax"][0])
    ll = max((c for c in am if cs[c]["f"][k].get("llmax")), key=lambda c: cs[c]["f"][k]["llmax"][0])
    return {"fria": (fr, *cs[fr]["f"][k]["tnmin"]), "calida": (ca, *cs[ca]["f"][k]["txmax"]), "lluvia": (ll, *cs[ll]["f"][k]["llmax"])}


def tabla_historico(k: str, hist: dict) -> str:
    filas = []
    ult = TEMPORADA - 1 if k.startswith("12") else TEMPORADA
    for cod, ciudad, slug, _, ind, estn in sorted(CAPITALES, key=lambda c: c[1].lower().replace("á", "a").replace("ó", "o").replace("é", "e")):
        c = hist["capitales"][cod]
        h = c["f"][k]
        serie = (f'<span title="{esc(estn)}">AEMET, desde {h["desde"]}</span>' if c["fuente"] == "aemet"
                 else f'<span title="Reanálisis ERA5 en el punto de la ciudad">ERA5, desde {h["desde"]}</span>')
        u = h.get("ult")
        filas.append(
            f'<tr><td><a href="/el-tiempo/{esc(slug)}/">{esc(ciudad)}</a><small>{serie}</small></td>'
            f'<td class="num">{esc(f1(h["txn"])) if h.get("txn") is not None else "—"} / {esc(f1(h["tnn"])) if h.get("tnn") is not None else "—"} °C</td>'
            f'<td class="num">{h["llueve"]} de {h["nll"]}<small>{round(100 * h["llueve"] / h["nll"]) if h["nll"] else 0} % de los años</small></td>'
            f'<td class="num">{esc(f1(h["txmax"][0]))} °C<small>{h["txmax"][1]}</small></td>'
            f'<td class="num">{esc(f1(h["tnmin"][0]))} °C<small>{h["tnmin"][1]}</small></td>'
            f'<td class="num">{(esc(f1(h["llmax"][0])) + " l/m²<small>" + str(h["llmax"][1]) + "</small>") if h.get("llmax") else "—"}</td>'
            f'<td class="num">{(esc(f1(u[0])) + " / " + esc(f1(u[1])) + " °C") if u else "—"}'
            f'{("<small>" + (esc(f1(u[2])) + " l/m²" if u[2] and u[2] >= 0.1 else "sin lluvia") + "</small>") if u and u[2] is not None else ""}</td></tr>')
    return ('<div class="cgnav-scroll"><table class="cgnav-tabla"><thead><tr><th>Capital y serie</th><th>Lo normal (máx. / mín.)</th>'
            '<th>Años con lluvia</th><th>La más cálida</th><th>La más fría</th><th>La más lluviosa</th>'
            f'<th>La última ({ult})</th></tr></thead><tbody>' + "".join(filas) + "</tbody></table></div>")


def contenido(hist: dict, prox: int = 0) -> str:
    cs = hist["capitales"]
    primer = min(cs[c]["f"]["12-25"]["desde"] for c in cs if cs[c]["fuente"] == "aemet")
    naemet = sum(1 for c in cs if cs[c]["fuente"] == "aemet")
    camb = {c: cs[c]["cambio"] for c in cs if cs[c].get("cambio")}
    antes = round(sum(v["antes"] for v in camb.values()) / len(camb) + 1e-9, 1)
    ahora = round(sum(v["ahora"] for v in camb.values()) / len(camb) + 1e-9, 1)
    media = ahora - antes
    suben = sum(1 for v in camb.values() if v["dif"] > 0)
    mas = sorted(camb, key=lambda c: -camb[c]["dif"])[:3]
    menos = sorted(camb, key=lambda c: camb[c]["dif"])[:3]
    serie = hist["nacional"]["serie"]
    calidas = sorted(serie, key=lambda x: -x[1])[:3]
    frias = sorted(serie, key=lambda x: x[1])[:3]
    ex = extremos(hist, "12-25")
    exn = extremos(hist, "12-24")
    frec = sorted((c for c in cs if cs[c]["f"]["12-25"]["nll"] >= 30), key=lambda c: -cs[c]["f"]["12-25"]["llueve"] / cs[c]["f"]["12-25"]["nll"])
    pct = lambda c: round(100 * cs[c]["f"]["12-25"]["llueve"] / cs[c]["f"]["12-25"]["nll"])  # noqa: E731
    a1, a2 = TEMPORADA, TEMPORADA + 1
    out = [CSS, '<div class="cgnav">', '<div class="cgnav-panel">',
           '<div class="cgnav-migas"><a href="/">Inicio</a><span>/</span><a href="/el-tiempo/">El tiempo</a><span>/</span>Navidad</div>',
           f'<h1>El tiempo en Navidad {a1}:<span> Nochebuena, Navidad, Nochevieja, Año Nuevo y Reyes, capital a capital</span></h1>',
           f'<p class="lede">Qué tiempo hará en cada fecha señalada en las 52 capitales, según cuatro modelos de previsión que se '
           f'actualizan dos veces al día, y cómo han sido esas mismas fechas desde que hay registros: datos de AEMET desde {primer}.</p>',
           "</div>",
           '<div class="cgnav-flujo">'
           + "".join(f'<input class="cgnav-tab" type="radio" name="cgnav-p" id="cgnav-p{i + 1}"{" checked" if i == prox else ""}>' for i in range(5))
           + '<div class="cgnav-labs">' + "".join(f'<label for="cgnav-p{i + 1}">{esc(NOMBRES[k])}</label>' for i, k in enumerate(ORDEN)) + "</div>"
           + f'<div class="cg-ssr-slot">{ANCLA}</div></div>',
           '<h2 id="historico">Cómo han sido las Navidades desde que hay registros</h2>',
           f'<p>Lo que ha pasado cada 24, 25 y 31 de diciembre, cada 1 y cada 6 de enero en la estación de AEMET de cada capital, '
           f'desde el primer año con dato ({primer} en Madrid) hasta la Navidad pasada. En las cinco capitales sin serie larga '
           f'(Guadalajara, Oviedo, Palencia, Santander y Ceuta) se usa el reanálisis ERA5, desde 1940.</p>',
           '<div class="cgnav-datos">',
           f'<div class="cgnav-dato"><small>El día de Navidad más frío en una capital</small><b class="f">{esc(f1(ex["fria"][1]))} °C</b>'
           f'<span>{esc(LUGAR[ex["fria"][0]])}, 25 de diciembre de {ex["fria"][2]}</span></div>',
           f'<div class="cgnav-dato"><small>El día de Navidad más cálido</small><b class="c">{esc(f1(ex["calida"][1]))} °C</b>'
           f'<span>{esc(LUGAR[ex["calida"][0]])}, 25 de diciembre de {ex["calida"][2]}</span></div>',
           f'<div class="cgnav-dato"><small>El día de Navidad más lluvioso</small><b>{esc(f1(ex["lluvia"][1]))} l/m²</b>'
           f'<span>{esc(LUGAR[ex["lluvia"][0]])}, 25 de diciembre de {ex["lluvia"][2]}</span></div>',
           f'<div class="cgnav-dato"><small>La Nochebuena más fría</small><b class="f">{esc(f1(exn["fria"][1]))} °C</b>'
           f'<span>{esc(LUGAR[exn["fria"][0]])}, 24 de diciembre de {exn["fria"][2]}</span></div>',
           "</div>",
           '<div class="cgnav-tabs">'
           + "".join(f'<input class="cgnav-tab" type="radio" name="cgnav-h" id="cgnav-h{i + 1}"{" checked" if i == 1 else ""}>' for i in range(5))
           + '<div class="cgnav-labs">' + "".join(f'<label for="cgnav-h{i + 1}">{esc(NOMBRES[k])}</label>' for i, k in enumerate(ORDEN)) + "</div>"
           + "".join(f'<div class="cgnav-pan k{i + 1}">{tabla_historico(k, hist)}</div>' for i, k in enumerate(ORDEN)) + "</div>",
           '<p class="cgnav-nota">Lo normal: media de 1991-2020 de la fecha y de los dos días de antes y de después. Año con lluvia: '
           '1 l/m² o más en el día. Las temperaturas extremas son la máxima más alta y la mínima más baja medidas ese día. Al pasar '
           'el cursor por la serie se ve la estación.</p>',
           '<h2 id="cambio">La Navidad es ahora más templada que hace medio siglo</h2>',
           f'<p>En las {len(camb)} capitales con estación de AEMET y al menos 25 años de datos en cada periodo, la máxima media del 24 y '
           f'el 25 de diciembre ha pasado de {esc(f1(antes))} °C en 1961-1990 a {esc(f1(ahora))} °C en 1996-2025: '
           f'{esc(f1(media))} °C más. Sube en {"las " + str(len(camb)) if suben == len(camb) else str(suben) + " de las " + str(len(camb))}. '
           f'Donde más, en {esc(lista([CIUDAD[c] + " (" + sig(camb[c]["dif"]) + ")" for c in mas]))}; donde menos, en '
           f'{esc(lista([CIUDAD[c] + " (" + sig(camb[c]["dif"]) + ")" for c in menos]))}.</p>',
           '<figure class="cgnav-fig">' + svg_serie(serie)
           + f'<figcaption>Máxima del 24 y 25 de diciembre frente a la media de 1991-2020, promedio de esas capitales, de {serie[0][0]} '
           f'a {serie[-1][0]}. Las Navidades más cálidas de la serie: {esc(lista([str(y) + " (" + sig(v) + " °C)" for y, v, _ in calidas]))}. '
           f'Las más frías: {esc(lista([str(y) + " (" + sig(v) + " °C)" for y, v, _ in frias]))}.</figcaption></figure>',
           '<h2 id="lluvia">Dónde llueve más el día de Navidad</h2>',
           f'<p>El 25 de diciembre ha llovido (1 l/m² o más) en {esc(lista([CIUDAD[c] + " el " + str(pct(c)) + " % de los años" for c in frec[:4]]))}. '
           f'En el otro extremo, en {esc(lista([CIUDAD[c] + " (" + str(pct(c)) + " %)" for c in frec[-4:][::-1]]))} es raro que llueva ese día.</p>',
           '<div class="cgnav-faq"><h2>Preguntas frecuentes</h2>',
           '<details open><summary><h3>¿Desde cuándo es fiable la previsión de Nochebuena y Navidad?</h3></summary><p>Los modelos '
           'alcanzan hasta 14 o 15 días, pero a esa distancia solo marcan una tendencia y cambian de una pasada a otra. A partir de '
           'unos cinco días antes la temperatura ya suele estar bien encaminada, y la lluvia, a dos o tres días. Por eso cada fecha '
           'lleva aquí su nivel de confianza y el valor más bajo y el más alto que dan los modelos.</p></details>',
           f'<details><summary><h3>¿Suele llover en Navidad en España?</h3></summary><p>Depende mucho de la ciudad: en '
           f'{esc(CIUDAD[frec[0]])} ha llovido el {pct(frec[0])} % de los 25 de diciembre con registro y en {esc(CIUDAD[frec[-1]])}, el '
           f'{pct(frec[-1])} %. En Madrid, {cs["28"]["f"]["12-25"]["llueve"]} de {cs["28"]["f"]["12-25"]["nll"]} años desde '
           f'{cs["28"]["f"]["12-25"]["desde"]}.</p></details>',
           f'<details><summary><h3>¿Hace ahora más calor en Navidad que antes?</h3></summary><p>Sí. La máxima del 24 y 25 de diciembre '
           f'es {esc(f1(media))} °C más alta de media en 1996-2025 que en 1961-1990 en las {len(camb)} capitales con serie larga de '
           f'AEMET. Eso no impide Navidades frías: la de {frias[0][0]} fue la más fría de la serie y la de {serie[-1][0]} quedó '
           f'{esc(f1(abs(serie[-1][1])))} °C por {"debajo" if serie[-1][1] < 0 else "encima"} de lo normal.</p></details>',
           "</div>",
           '<div class="cgnav-metodo"><h2>De dónde salen los datos</h2>',
           '<p><strong>Previsión.</strong> Última pasada de cuatro modelos abiertos: ECMWF (Centro Europeo, hasta 14 días), GFS (NOAA, '
           'hasta 15), ICON (servicio alemán, 5) y ARPEGE (Météo-France, 4), interpolados en las coordenadas de cada capital. La cifra '
           'es la media de los que alcanzan cada fecha. La página se rehace dos veces al día, por la mañana y por la noche.</p>',
           f'<p><strong>Histórico.</strong> Valores climatológicos diarios de AEMET en la estación de referencia de {naemet} capitales, '
           f'validados, desde el primer año disponible de cada una. En Las Palmas de Gran Canaria, Pontevedra y Tarragona la serie larga '
           f'es la del aeropuerto de Gran Canaria, la del aeropuerto de Vigo y la del Observatorio del Ebro, en Tortosa. Varias '
           f'estaciones están en el aeropuerto, a las afueras, donde las mínimas son más bajas que en el centro. Las cinco capitales '
           f'sin serie larga usan el reanálisis ERA5 (Copernicus), que es un modelo y no una medida.</p>',
           '<p><strong>Límites.</strong> La previsión es de modelos sin corregir: en ciudades con relieve o junto al mar puede '
           'desviarse uno o dos grados de la que da AEMET. No se incluye nieve. Información elaborada a partir de datos de la Agencia '
           'Estatal de Meteorología (AEMET), ECMWF, NOAA, DWD y Météo-France.</p></div>',
           '<ul class="cgnav-mas"><li><a href="/el-tiempo/">El tiempo, municipio a municipio</a></li>'
           '<li><a href="/cuando-empieza-el-invierno/">Cuándo empieza el invierno</a></li><li><a href="/heladas/">Heladas</a></li>'
           '<li><a href="/nieve/">Nieve</a></li><li><a href="/lugar-mas-frio-de-espana/">El lugar más frío de España</a></li>'
           '<li><a href="/lluvias/">Lluvias</a></li></ul>',
           "</div>"]
    return "\n".join(out)


# ----------------------------------------------------------------------------------------------------------- WordPress
class WP:
    def __init__(self, usuario: str, clave: str):
        self.aut = "Basic " + base64.b64encode(f"{usuario}:{clave}".encode()).decode()

    def pedir(self, metodo: str, ruta: str, datos: dict | None = None, intentos: int = 4):
        url = ruta if ruta.startswith("http") else API + ruta
        cuerpo = json.dumps(datos).encode() if datos is not None else None
        for i in range(intentos):
            req = urllib.request.Request(url, data=cuerpo, method=metodo, headers={
                "Authorization": self.aut, "Content-Type": "application/json", "Accept": "application/json",
                "User-Agent": "calentamientoglobal.es/navidad"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    return json.loads(r.read().decode("utf-8") or "null")
            except urllib.error.HTTPError as e:
                txt = e.read().decode("utf-8", "replace")[:400]
                if e.code in (429, 500, 502, 503, 504) and i < intentos - 1:
                    time.sleep(10 * (i + 1))
                    continue
                raise RuntimeError(f"{metodo} {url} → HTTP {e.code}: {txt}") from None
            except Exception as e:  # noqa: BLE001
                if i < intentos - 1:
                    time.sleep(10 * (i + 1))
                    continue
                raise RuntimeError(f"{metodo} {url} → {type(e).__name__}: {e}") from None


def hh(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def publicar(cont: str, bloque: str, forzar: bool) -> None:
    usuario, clave = os.environ.get("WP_USER"), os.environ.get("WP_APP_PASSWORD")
    if not usuario or not clave:
        log("Faltan WP_USER / WP_APP_PASSWORD: no se publica")
        sys.exit(1)
    wp = WP(usuario, clave)
    reg = leer_json(PUBLICADO, {})
    pid = reg.get("id")
    if not pid:
        r = wp.pedir("GET", f"/pages?slug={SLUG}&parent=0&status=publish,draft,private,pending&context=edit&_fields=id,slug")
        pid = r[0]["id"] if r else None
    titulo = f"El tiempo en Navidad {TEMPORADA}: Nochebuena, Navidad, Nochevieja y Reyes"
    metas = {"rank_math_title": f"Tiempo en Navidad {TEMPORADA}: previsión de Nochebuena a Reyes",
             "rank_math_description": "Qué tiempo hará en Nochebuena, Navidad, Nochevieja, Año Nuevo y Reyes en las 52 capitales, "
                                      "actualizado dos veces al día, y cómo han sido esas fechas desde que hay registros."}
    jsonld = json.dumps({"@context": "https://schema.org", "@type": "Dataset",
                         "name": "El tiempo en Navidad en las capitales de España",
                         "description": "Previsión de Nochebuena, Navidad, Nochevieja, Año Nuevo y Reyes en las 52 capitales y "
                                        "registro histórico de esas fechas con datos diarios de AEMET.",
                         "url": f"{WEB}/{SLUG}/", "license": "https://creativecommons.org/licenses/by/4.0/",
                         "creator": {"@type": "Organization", "name": "calentamientoglobal.es", "url": WEB + "/"}},
                        ensure_ascii=False)
    hc, hs = hh(titulo + cont + json.dumps(metas, sort_keys=True) + jsonld), hh(bloque)
    datos: dict = {}
    if forzar or not pid or reg.get("hc") != hc:
        datos.update({"title": titulo, "content": cont, "status": "publish", "parent": 0, "slug": SLUG, "template": PLANTILLA,
                      "comment_status": "closed", "ping_status": "closed"})
        datos["meta"] = {"cg_ssr_anchor": ANCLA, "cg_ssr_jsonld": jsonld, **metas}
    if forzar or not pid or reg.get("hs") != hs or datos:
        datos.setdefault("meta", {})["cg_ssr_html"] = bloque
    if not datos:
        log("WordPress: sin cambios")
        return
    ruta = f"/pages/{pid}" if pid else "/pages"
    try:
        res = wp.pedir("POST", ruta, datos)
    except RuntimeError as e:
        if "rank_math" in str(e) and "meta" in datos:
            for k in list(datos["meta"]):
                if k.startswith("rank_math"):
                    datos["meta"].pop(k)
            res = wp.pedir("POST", ruta, datos)
        else:
            raise
    if not ((res.get("meta") or {}).get("cg_ssr_html") or ""):
        log("AVISO: el bloque del día no se ha guardado (¿snippet cg-ssr-bloque activo?)")
    reg = {"id": res["id"], "hc": hc if "content" in datos else reg.get("hc"), "hs": hs, "link": res.get("link"),
           "actualizado": AHORA.isoformat()}
    escribir(PUBLICADO, json.dumps(reg, ensure_ascii=False, indent=1, sort_keys=True))
    log(f"WordPress: {'contenido y bloque' if 'content' in datos else 'bloque del día'} → {res.get('link')}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--publicar", action="store_true")
    ap.add_argument("--forzar", action="store_true")
    ap.add_argument("--html", help="carpeta donde dejar una vista previa")
    a = ap.parse_args()
    if not (date(TEMPORADA, 12, 1) <= HOY <= date(TEMPORADA + 1, 1, 10)) and not a.forzar:
        log(f"Fuera de temporada ({HOY}): no se hace nada")
        return
    hist = historico()
    est = calcular(hist)
    if not est["fechas"]:
        log("Ninguna fecha con previsión suficiente: no se toca nada")
        sys.exit(1)
    escribir(ESTADO, json.dumps(est, ensure_ascii=False, separators=(",", ":")))
    for k in ORDEN:
        e = est["fechas"].get(k)
        log(f"  {NOMBRES[k]:<11} " + (f"{e['resumen']['n']} capitales · {sig(e['resumen']['anom'])} °C · lluvia en "
                                      f"{len(e['resumen']['lluvia'])} · del {e['dia']}" if e else "sin previsión"))
    cont, bloque = contenido(hist, proxima(est)), ssr(est, hist)
    if a.html:
        d = Path(a.html)
        d.mkdir(parents=True, exist_ok=True)
        (d / "tiempo-navidad.html").write_text('<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                               + cont.replace(ANCLA, bloque), encoding="utf-8")
    if a.publicar:
        publicar(cont, bloque, a.forzar)


if __name__ == "__main__":
    main()
