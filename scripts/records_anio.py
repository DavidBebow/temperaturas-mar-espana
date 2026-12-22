#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
records_anio.py · los records del ano en Espana, recalculados cada dia.

Version 1.0.0 (22-12-2026) · calentamientoglobal.es

PARA QUE
La pagina /records/ reune lo mas alto y lo mas bajo del ano: temperatura, lluvia y viento de
toda la red de AEMET, mas el mar, los embalses, el fuego, los avisos, el aire y el hielo de las
herramientas del observatorio. Cuando cae un record, el fichero cambia y la pagina con el.

QUE HACE
1. Baja de AEMET OpenData los valores climatologicos diarios de TODAS las estaciones del ano,
   en trozos de 15 dias, y los guarda en archivo/records_anio/<anio>.json.gz (tmax, tmin,
   lluvia y racha). Los trozos de los ultimos 40 dias se vuelven a pedir: AEMET valida con
   retraso y corrige.
2. De esa tabla saca los records de estacion, el anterior titular de cada uno, las cinco
   maximas y la vista por provincia. Todo se recalcula entero cada vez: si AEMET corrige un
   valor, el record cambia o desaparece solo.
3. Para las herramientas (mar, embalses, focos, aire, hielo) lleva la cuenta del extremo del
   ano en docs/records-anio/estado_<anio>.json: cada dia lee el dato publicado y, si supera
   al guardado, lo sustituye y apunta a quien se lo quito. Los avisos salen de su historico.
4. Escribe docs/records-anio/<anio>.json (lo que pinta el plugin) e indice.json.

Del 1 al 20 de enero procesa tambien el ano anterior, hasta que AEMET valida diciembre;
despues lo marca como cerrado y no lo toca mas.

Sin dependencias: solo la biblioteca estandar.

Uso:  python scripts/records_anio.py            (ano en curso; necesita AEMET_API_KEY)
      python scripts/records_anio.py --anio 2026 --sin-red
      python scripts/records_anio.py --anio 2026 --carpeta-crudo RUTA   (pruebas: trozos ya bajados)
"""
import argparse
import gzip
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VERSION = "1.0.0"
RAIZ = Path(os.environ.get("RECORDS_RAIZ") or Path(__file__).resolve().parent.parent)
DIR_ARCH = RAIZ / "archivo" / "records_anio"
DIR_DOCS = RAIZ / "docs" / "records-anio"
DOCS = RAIZ / "docs"
INVENTARIO = RAIZ / "archivo" / "lluvia_diaria" / "estado.json"
BASE_AEMET = "https://opendata.aemet.es/opendata/api"

PASO = 15
RECIENTES = 40
RENOVAR_H = float(os.environ.get("RECORDS_RENOVAR_H", "20"))
TOPE_MIN = float(os.environ.get("RECORDS_TOPE_MIN", "40"))
PAUSA = float(os.environ.get("RECORDS_PAUSA", "3.0"))
CIERRE_DIA = 20            # hasta el 20 de enero se sigue refrescando el ano anterior
MIN_EST_CONJUNTO = 500     # estaciones minimas para la media nacional de un dia
T0 = time.time()

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
PROV = {  # nombre de AEMET -> (nombre que se muestra, slug)
    "A CORUÑA": "A Coruña", "ALBACETE": "Albacete", "ALICANTE": "Alicante", "ALMERIA": "Almería",
    "ARABA/ALAVA": "Álava", "ASTURIAS": "Asturias", "AVILA": "Ávila", "BADAJOZ": "Badajoz",
    "BALEARES": "Illes Balears", "ILLES BALEARS": "Illes Balears", "BARCELONA": "Barcelona",
    "BIZKAIA": "Bizkaia", "BURGOS": "Burgos", "CACERES": "Cáceres", "CADIZ": "Cádiz",
    "CANTABRIA": "Cantabria", "CASTELLON": "Castellón", "CEUTA": "Ceuta", "CIUDAD REAL": "Ciudad Real",
    "CORDOBA": "Córdoba", "CUENCA": "Cuenca", "GIPUZKOA": "Gipuzkoa", "GIRONA": "Girona",
    "GRANADA": "Granada", "GUADALAJARA": "Guadalajara", "HUELVA": "Huelva", "HUESCA": "Huesca",
    "JAEN": "Jaén", "LA RIOJA": "La Rioja", "LAS PALMAS": "Las Palmas", "LEON": "León",
    "LLEIDA": "Lleida", "LUGO": "Lugo", "MADRID": "Madrid", "MALAGA": "Málaga", "MELILLA": "Melilla",
    "MURCIA": "Murcia", "NAVARRA": "Navarra", "OURENSE": "Ourense", "PALENCIA": "Palencia",
    "PONTEVEDRA": "Pontevedra", "SALAMANCA": "Salamanca", "SANTA CRUZ DE TENERIFE": "Santa Cruz de Tenerife",
    "STA. CRUZ DE TENERIFE": "Santa Cruz de Tenerife", "SEGOVIA": "Segovia", "SEVILLA": "Sevilla",
    "SORIA": "Soria", "TARRAGONA": "Tarragona", "TERUEL": "Teruel", "TOLEDO": "Toledo",
    "VALENCIA": "Valencia", "VALLADOLID": "Valladolid", "ZAMORA": "Zamora", "ZARAGOZA": "Zaragoza",
}
MINUSCULAS = {"de", "del", "la", "las", "el", "los", "y", "en", "do", "da", "dos", "das", "d'", "i"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def queda_tiempo():
    return (time.time() - T0) / 60 < TOPE_MIN


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def bonito(nombre):
    """'LORCA, ZARCILLA DE RAMOS' -> 'Lorca, Zarcilla de Ramos'."""
    out, tras_coma = [], True
    for p in re.split(r"(\s+|-|/)", nombre.strip().lower()):
        if not p.strip() or p in "-/":
            out.append(p)
            continue
        out.append(p if (not tras_coma and p in MINUSCULAS) else p[:1].upper() + p[1:])
        tras_coma = p.endswith((",", "(", "."))
    return "".join(out)


def fecha_larga(f):
    return "%d de %s" % (f.day, MESES[f.month - 1])


def num(x, dec=1):
    """Numero con coma decimal, punto de millar y signo menos tipografico."""
    s = ("%." + str(dec) + "f") % abs(x)
    ent, _, d = s.partition(".")
    if len(ent) > 3:
        ent = re.sub(r"(?<=\d)(?=(\d{3})+$)", ".", ent)
    return ("\u2212" if x < 0 else "") + ent + ("," + d if d else "")


# ------------------------------------------------------------------ AEMET

def _get(url, clave=None, timeout=120):
    cab = {"Accept": "application/json"}
    if clave:
        cab["api_key"] = clave
    with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=timeout) as r:
        return r.read()


def pide(ruta, clave, reintentos=6):
    """Dos pasos (metadatos con la URL de 'datos', luego los datos en ISO-8859-15).
    Devuelve la lista, [] si AEMET dice que no hay datos, o None si falla."""
    for intento in range(reintentos):
        try:
            meta = json.loads(_get(BASE_AEMET + ruta, clave).decode("utf-8", "replace"))
            est = meta.get("estado")
            if est == 404:
                return []
            if est != 200 or not meta.get("datos"):
                raise RuntimeError("estado %s: %s" % (est, meta.get("descripcion")))
            return json.loads(_get(meta["datos"]).decode("ISO-8859-15", "replace"))
        except Exception as e:  # noqa: BLE001
            espera = 10 * (intento + 1)
            log("  reintento %d en %d s (%s: %s)" % (intento + 1, espera, type(e).__name__, str(e)[:90]))
            time.sleep(espera)
    return None


def ruta_diarios(ini, fin):
    return ("/valores/climatologicos/diarios/datos/fechaini/%sT00:00:00UTC/fechafin/%sT23:59:59UTC/todasestaciones/"
            % (ini.isoformat(), fin.isoformat()))


def flo(v, lo, hi):
    if v is None:
        return None
    try:
        x = float(str(v).strip().replace(",", "."))
    except ValueError:
        return None
    return x if lo <= x <= hi else None


def mm(v):
    if v is None:
        return None
    b = str(v).strip().lower()
    if b == "ip":
        return 0.0
    if not b or b in ("acum", "varias"):
        return None
    return flo(b, 0, 1500)


# ------------------------------------------------------------- tabla del ano

def dias_anio(a):
    return (date(a + 1, 1, 1) - date(a, 1, 1)).days


def leer_tabla(a):
    p = DIR_ARCH / ("%d.json.gz" % a)
    if p.exists():
        try:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:  # noqa: BLE001
            log("  %s ilegible (%s): se rehace" % (p.name, e))
    return {"anio": a, "est": {}, "trozos": {}}


def guardar_tabla(a, t):
    DIR_ARCH.mkdir(parents=True, exist_ok=True)
    t["anio"], t["version"] = a, VERSION
    p = DIR_ARCH / ("%d.json.gz" % a)
    tmp = p.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(t, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)


def volcar(t, filas, a):
    """Mete en la tabla las filas de un trozo de AEMET. Un dia repetido pisa al anterior."""
    n = dias_anio(a)
    for r in filas:
        try:
            f = date.fromisoformat(str(r.get("fecha"))[:10])
        except ValueError:
            continue
        idema = r.get("indicativo")
        if f.year != a or not idema:
            continue
        e = t["est"].get(idema)
        if e is None:
            e = t["est"][idema] = {"n": "", "p": "", "alt": None, "tx": [None] * n, "tn": [None] * n,
                                   "pr": [None] * n, "ra": [None] * n}
        e["n"] = r.get("nombre") or e["n"]
        e["p"] = r.get("provincia") or e["p"]
        e["alt"] = flo(r.get("altitud"), -50, 4000) if r.get("altitud") is not None else e["alt"]
        i = (f - date(a, 1, 1)).days
        e["tx"][i] = flo(r.get("tmax"), -40, 50)
        e["tn"][i] = flo(r.get("tmin"), -40, 40)
        e["pr"][i] = mm(r.get("prec"))
        e["ra"][i] = flo(r.get("racha"), 0, 70)


def trozos_del_anio(a, hasta):
    out, ini = [], date(a, 1, 1)
    fin_anio = min(date(a, 12, 31), hasta)
    while ini <= fin_anio:
        f2 = min(ini + timedelta(days=PASO - 1), fin_anio)
        out.append((ini, f2))
        ini = f2 + timedelta(days=1)
    return out


def descargar(a, t, clave, hoy):
    ayer = hoy - timedelta(days=1)
    ahora = time.time()
    pedidos = fallos = 0
    for ini, fin in trozos_del_anio(a, ayer):
        k = "%s_%s" % (ini.isoformat(), fin.isoformat())
        info = t["trozos"].get(k)
        reciente = (hoy - fin).days <= RECIENTES
        if info and not (reciente and ahora - info.get("ts", 0) > RENOVAR_H * 3600):
            continue
        if not queda_tiempo():
            log("Tope de tiempo: sigue en la proxima pasada.")
            break
        filas = pide(ruta_diarios(ini, fin), clave)
        if filas is None:
            fallos += 1
            log("  %s: FALLO" % k)
            continue
        volcar(t, filas, a)
        t["trozos"][k] = {"ts": int(ahora), "n": len(filas)}
        pedidos += 1
        log("  %s: %d filas" % (k, len(filas)))
        time.sleep(PAUSA)
    # un trozo viejo que acababa antes de fin de quincena queda incluido en el siguiente
    log("Trozos pedidos: %d · fallos: %d" % (pedidos, fallos))
    return pedidos


def cargar_carpeta(a, t, carpeta):
    """Pruebas: lee trozos ya bajados (ficheros AAAA-MM-DD_AAAA-MM-DD.json)."""
    n = 0
    for p in sorted(Path(carpeta).glob("*.json")):
        if str(a) not in p.stem:
            continue
        volcar(t, json.loads(p.read_text(encoding="utf-8")), a)
        t["trozos"][p.stem] = {"ts": int(time.time()), "n": 0}
        n += 1
    log("Trozos leidos de la carpeta: %d" % n)


# ------------------------------------------------------------- estaciones

def cargar_inventario():
    try:
        return json.loads(INVENTARIO.read_text(encoding="utf-8")).get("inventario", {})
    except Exception:  # noqa: BLE001
        return {}


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


class Red:
    def __init__(self, t, a):
        self.a, self.est, self.inv = a, t["est"], cargar_inventario()
        self.n = dias_anio(a)
        ult = -1
        for e in self.est.values():
            for i in range(self.n - 1, ult, -1):
                if e["tx"][i] is not None or e["pr"][i] is not None:
                    ult = i
                    break
        self.ultimo = ult                       # ultimo dia (indice) con algun dato

    def f(self, i):
        return date(self.a, 1, 1) + timedelta(days=i)

    def nombre(self, idema):
        nom = (self.inv.get(idema) or {}).get("nom")
        return bonito(nom) if nom else bonito(self.est[idema]["n"])

    def prov(self, idema):
        p = self.est[idema]["p"]
        return PROV.get(p, bonito(p))

    def alt(self, idema):
        v = (self.inv.get(idema) or {}).get("alt")
        return v if v is not None else self.est[idema]["alt"]

    def xy(self, idema):
        v = self.inv.get(idema) or {}
        return (v["lat"], v["lon"]) if "lat" in v and "lon" in v else None

    def lugar(self, idema):
        return {"estacion": idema, "nombre": self.nombre(idema), "provincia": self.prov(idema),
                "prov_slug": slug(self.prov(idema)), "altitud_m": self.alt(idema)}

    def vecinas_apoyan(self, idema, i, campo, valor):
        """True si alguna estacion cercana mide algo parecido ese dia; None si no hay con quien comparar."""
        yo = self.xy(idema)
        if not yo:
            return None
        radio = 60
        hay = False
        if campo == "pr":       # un episodio de varios dias en la misma estacion tambien cuenta
            pr = self.est[idema]["pr"]
            for j in (i - 1, i + 1):
                if 0 <= j < self.n and pr[j] is not None and pr[j] >= 0.2 * valor:
                    return True
        for o, e in self.est.items():
            if o == idema or e[campo][i] is None:
                continue
            xy = self.xy(o)
            if not xy or km(yo, xy) > radio:
                continue
            if campo != "pr" and abs((self.alt(o) or 0) - (self.alt(idema) or 0)) > 400:
                continue
            hay = True
            v = e[campo][i]
            if (campo == "pr" and v >= 0.25 * valor) or (campo != "pr" and abs(v - valor) <= 6):
                return True
        return False if hay else None


def extremo(red, campo, mayor, hasta=None, valor_de=None, prov=None):
    """Mejor (valor, estacion, dia) de un campo diario. hasta = solo dias anteriores a ese indice."""
    mejor = None
    for idema, e in red.est.items():
        if prov and PROV.get(e["p"], bonito(e["p"])) != prov:
            continue
        serie = valor_de(e) if valor_de else e[campo]
        tope = red.n if hasta is None else hasta
        for i in range(tope):
            v = serie[i]
            if v is None:
                continue
            if mejor is None or (v > mejor[0] if mayor else v < mejor[0]):
                mejor = (v, idema, i)
    return mejor


def rec_dia(red, rid, grupo, titulo, campo, mayor, unidad, dec=1, factor=1.0, valor_de=None,
            comprobar=None, tono="neutro", prov=None, con_anterior=True):
    m = extremo(red, campo, mayor, valor_de=valor_de, prov=prov)
    if not m:
        return None
    v, idema, i = m
    r = {"id": rid, "grupo": grupo, "titulo": titulo, "valor": round(v * factor, dec),
         "texto": num(v * factor, dec), "unidad": unidad, "tono": tono,
         "fecha": red.f(i).isoformat(), "fecha_texto": fecha_larga(red.f(i)), "estado": "provisional"}
    r.update(red.lugar(idema))
    if comprobar and red.vecinas_apoyan(idema, i, comprobar, v) is False:
        r["estado"] = "en_comprobacion"
    if con_anterior:
        a = extremo(red, campo, mayor, hasta=i, valor_de=valor_de, prov=prov)
        if a and a[1] != idema:
            r["anterior"] = {"texto": num(a[0] * factor, dec), "nombre": red.nombre(a[1]),
                             "provincia": red.prov(a[1]), "fecha_texto": fecha_larga(red.f(a[2]))}
    return r


def rec_cuenta(red, rid, grupo, titulo, cond, unidad, tono, campo, prov=None):
    """Estacion con mas dias que cumplen una condicion."""
    mejor = segundo = None
    for idema, e in red.est.items():
        if prov and PROV.get(e["p"], bonito(e["p"])) != prov:
            continue
        c = sum(1 for v in e[campo] if v is not None and cond(v))
        if mejor is None or c > mejor[0]:
            mejor, segundo = (c, idema), mejor
        elif segundo is None or c > segundo[0]:
            segundo = (c, idema)
    if not mejor or mejor[0] == 0:
        return None
    r = {"id": rid, "grupo": grupo, "titulo": titulo, "valor": mejor[0], "texto": num(mejor[0], 0),
         "unidad": unidad, "tono": tono, "estado": "provisional",
         "parte_del_anio": round(mejor[0] / red.n, 3)}
    r.update(red.lugar(mejor[1]))
    if segundo and segundo[0]:
        r["segundo"] = {"texto": num(segundo[0], 0), "nombre": red.nombre(segundo[1])}
    return r


def acumulados(red):
    """Lluvia del ano por estacion: (total, estacion, dias con dato, completa?). Completa = con dato
    en el 90 % de los dias transcurridos; la mas seca solo se elige entre las completas."""
    minimo = 0.9 * (red.ultimo + 1)
    out = []
    for idema, e in red.est.items():
        vals = [v for v in e["pr"][:red.ultimo + 1] if v is not None]
        if vals:
            out.append((sum(vals), idema, len(vals), len(vals) >= minimo))
    return sorted(out)


def racha_seca(red):
    mejor = None
    for idema, e in red.est.items():
        r = 0
        for i in range(red.ultimo + 1):
            v = e["pr"][i]
            r = r + 1 if (v is not None and v < 1) else 0
            if r and (mejor is None or r > mejor[0]):
                mejor = (r, idema, i)
    return mejor


def conjunto(red, campo, mayor):
    """Dia con la media nacional mas alta (o mas baja) de un campo."""
    mejor = None
    for i in range(red.ultimo + 1):
        vals = [e[campo][i] for e in red.est.values() if e[campo][i] is not None]
        if len(vals) < MIN_EST_CONJUNTO:
            continue
        m = sum(vals) / len(vals)
        if mejor is None or (m > mejor[0] if mayor else m < mejor[0]):
            mejor = (m, i, len(vals))
    return mejor


def records_estacion(red):
    salto = lambda e: [None if (a is None or b is None) else a - b for a, b in zip(e["tx"], e["tn"])]  # noqa: E731
    R = [
        rec_dia(red, "tmax", "temperatura", "La temperatura más alta", "tx", True, "°C", comprobar="tx", tono="calor"),
        rec_dia(red, "tmin", "temperatura", "La temperatura más baja", "tn", False, "°C", comprobar="tn", tono="frio"),
        rec_dia(red, "noche_calida", "temperatura", "La noche más cálida", "tn", True, "°C", comprobar="tn", tono="calor"),
        rec_dia(red, "salto", "temperatura", "El mayor salto en un día", "tx", True, "°C", valor_de=salto,
                con_anterior=False),
        rec_cuenta(red, "dias40", "temperatura", "Más días de 40 °C o más", lambda v: v >= 40, "días", "calor", "tx"),
        rec_cuenta(red, "tropicales", "temperatura", "Más noches tropicales", lambda v: v >= 20, "noches", "calor", "tn"),
        rec_cuenta(red, "heladas", "temperatura", "Más días de helada", lambda v: v <= 0, "días", "frio", "tn"),
        rec_dia(red, "lluvia_dia", "lluvia", "Más lluvia en un día", "pr", True, "mm", comprobar="pr", tono="agua"),
        rec_dia(red, "racha", "lluvia", "La racha de viento más fuerte", "ra", True, "km/h", dec=0, factor=3.6),
    ]
    s = next((r for r in R if r and r["id"] == "salto"), None)
    if s:
        e = red.est[s["estacion"]]
        i = (date.fromisoformat(s["fecha"]) - date(red.a, 1, 1)).days
        s["de"], s["a"] = num(e["tn"][i]), num(e["tx"][i])
    ac = acumulados(red)
    completas = [x for x in ac if x[3]]
    if ac and completas:
        for rid, titulo, (v, idema, n, ok), tono in (("lluvia_mas", "Donde más ha llovido", ac[-1], "agua"),
                                                     ("lluvia_menos", "Donde menos ha llovido", completas[0], "calor")):
            r = {"id": rid, "grupo": "lluvia", "titulo": titulo, "valor": round(v, 1), "texto": num(v, 0),
                 "unidad": "mm", "tono": tono, "estado": "provisional", "dias_con_dato": n, "incompleto": not ok}
            r.update(red.lugar(idema))
            R.append(r)
    rs = racha_seca(red)
    if rs:
        r = {"id": "racha_seca", "grupo": "lluvia", "titulo": "La racha más larga sin llover", "valor": rs[0],
             "texto": num(rs[0], 0), "unidad": "días", "tono": "calor", "estado": "provisional",
             "fecha": red.f(rs[2]).isoformat(),
             "fecha_texto": "del %s al %s" % (fecha_larga(red.f(rs[2] - rs[0] + 1)), fecha_larga(red.f(rs[2])))}
        r.update(red.lugar(rs[1]))
        R.append(r)
    for rid, titulo, campo, mayor, tono, que in (
            ("dia_caluroso", "El día más caluroso en conjunto", "tx", True, "calor", "Media de las máximas de España"),
            ("dia_frio", "El día más frío en conjunto", "tn", False, "frio", "Media de las mínimas de España")):
        c = conjunto(red, campo, mayor)
        if c:
            R.append({"id": rid, "grupo": "temperatura", "titulo": titulo, "valor": round(c[0], 1),
                      "texto": num(c[0]), "unidad": "°C", "tono": tono, "estado": "provisional", "nombre": que,
                      "fecha": red.f(c[1]).isoformat(), "fecha_texto": fecha_larga(red.f(c[1])), "estaciones": c[2]})
    return [r for r in R if r]


def top_maximas(red, n=5):
    mejores = []
    for idema, e in red.est.items():
        vals = [(v, i) for i, v in enumerate(e["tx"]) if v is not None]
        if vals:
            v, i = max(vals)
            mejores.append((v, idema, i))
    out = []
    for v, idema, i in sorted(mejores, reverse=True)[:n]:
        out.append({"texto": num(v), "valor": v, "nombre": red.nombre(idema), "provincia": red.prov(idema),
                    "fecha_texto": fecha_larga(red.f(i))})
    return out


def por_provincia(red):
    out = {}
    provs = sorted({PROV.get(e["p"], bonito(e["p"])) for e in red.est.values() if e["p"]})
    for p in provs:
        R = [
            rec_dia(red, "tmax", "", "Máxima", "tx", True, "°C", tono="calor", prov=p, con_anterior=False),
            rec_dia(red, "tmin", "", "Mínima", "tn", False, "°C", tono="frio", prov=p, con_anterior=False),
            rec_dia(red, "lluvia_dia", "", "Lluvia en un día", "pr", True, "mm", tono="agua", prov=p, con_anterior=False),
            rec_dia(red, "racha", "", "Racha de viento", "ra", True, "km/h", dec=0, factor=3.6, prov=p, con_anterior=False),
            rec_dia(red, "noche_calida", "", "Noche más cálida", "tn", True, "°C", tono="calor", prov=p, con_anterior=False),
            rec_cuenta(red, "dias40", "", "Más días de 40 °C", lambda v: v >= 40, "días", "calor", "tx", prov=p),
        ]
        n = sum(1 for e in red.est.values() if PROV.get(e["p"], bonito(e["p"])) == p)
        out[slug(p)] = {"nombre": p, "estaciones": n, "records": [
            {k: r[k] for k in ("id", "titulo", "texto", "unidad", "tono", "nombre", "fecha_texto") if k in r}
            for r in R if r]}
    return out


# ------------------------------------------------------------- herramientas

def leer_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def candidatos_herramientas(a):
    """Lo que publican hoy las herramientas: {id: (valor, lugar, fecha_iso)}; solo datos del ano a."""
    c = {}
    d = leer_json(DOCS / "datos.json")
    if d:
        pts = [(p.get("temperatura_actual"), p.get("nombre"), str(p.get("fecha_dato") or d.get("fecha_dato"))[:10])
               for p in d.get("puntos", []) if isinstance(p.get("temperatura_actual"), (int, float))]
        pts = [p for p in pts if p[2][:4] == str(a)]
        if pts:
            c["mar_max"], c["mar_min"] = max(pts), min(pts)
    e = leer_json(DOCS / "embalses_nacional.json")
    if e and isinstance((e.get("nacional") or {}).get("pct"), (int, float)) and str(e.get("boletin_fecha"))[:4] == str(a):
        c["embalses_min"] = c["embalses_max"] = (e["nacional"]["pct"], "Reserva de España", str(e["boletin_fecha"])[:10])
    i = leer_json(DOCS / "incendios.json")
    if i and i.get("datos_ok") and str(i.get("ultima_actualizacion"))[:4] == str(a):
        c["focos_max"] = (i.get("total_focos_espana") or 0, "España", str(i["ultima_actualizacion"])[:10])
    q = leer_json(DOCS / "calidad_aire.json")
    if q and str(q.get("ultima_actualizacion"))[:4] == str(a):
        cs = [(x.get("pm10"), x.get("nombre")) for x in q.get("ciudades", []) if isinstance(x.get("pm10"), (int, float))]
        if cs:
            v, n = max(cs)
            c["pm10_max"] = (v, n, str(q["ultima_actualizacion"])[:10])
    h = leer_json(DOCS / "deshielo.json")
    for k, rid, n in (("arctic", "hielo_artico_min", "Océano Ártico"), ("antarctic", "hielo_antartico_min", "Océano Antártico")):
        x = (h or {}).get(k) or {}
        if isinstance(x.get("ext"), (int, float)) and str(x.get("fecha"))[:4] == str(a):
            c[rid] = (x["ext"], n, str(x["fecha"])[:10])
    return c


HERR = {  # id: (grupo, titulo, unidad, decimales, mayor?, tono)
    "mar_max": ("mar", "El mar más caliente", "°C", 1, True, "calor"),
    "mar_min": ("mar", "El mar más frío", "°C", 1, False, "frio"),
    "embalses_min": ("mar", "Embalses, en su punto más bajo", "%", 1, False, "neutro"),
    "embalses_max": ("mar", "Embalses, en su punto más alto", "%", 1, True, "agua"),
    "focos_max": ("fuego", "El día con más focos de fuego", "focos", 0, True, "calor"),
    "pm10_max": ("fuego", "El peor día de polvo en el aire", "µg/m³", 0, True, "neutro"),
    "hielo_artico_min": ("hielo", "Mínimo del hielo del Ártico", "M km²", 2, False, "frio"),
    "hielo_antartico_min": ("hielo", "Mínimo del hielo de la Antártida", "M km²", 2, False, "frio"),
}


def records_herramientas(a, hoy):
    """Extremo del ano de cada herramienta, llevado dia a dia en estado_<anio>.json."""
    p = DIR_DOCS / ("estado_%d.json" % a)
    est = leer_json(p) or {}
    cambios = False
    if a == hoy.year:
        for rid, (v, lugar, f) in candidatos_herramientas(a).items():
            mayor = HERR[rid][4]
            act = est.get(rid)
            if act is None or (v > act["valor"] if mayor else v < act["valor"]):
                nuevo = {"valor": v, "nombre": lugar, "fecha": f}
                if act:
                    nuevo["anterior"] = {"valor": act["valor"], "nombre": act.get("nombre"), "fecha": act.get("fecha")}
                    nuevo["desde"] = act.get("desde")
                else:
                    nuevo["desde"] = f
                if act and act.get("nota"):
                    nuevo["nota"] = act["nota"]
                est[rid] = nuevo
                cambios = True
        if cambios:
            DIR_DOCS.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(est, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    R = []
    for rid, (grupo, titulo, unidad, dec, _mayor, tono) in HERR.items():
        x = est.get(rid)
        if not x:
            continue
        f = date.fromisoformat(x["fecha"])
        r = {"id": rid, "grupo": grupo, "titulo": titulo, "valor": x["valor"], "texto": num(x["valor"], dec),
             "unidad": unidad, "tono": tono, "estado": "provisional", "nombre": x.get("nombre"),
             "fecha": x["fecha"], "fecha_texto": fecha_larga(f)}
        for k in ("nota", "detalle", "desde"):
            if x.get(k):
                r[k] = x[k]
        ant = x.get("anterior")
        if ant and ant.get("fecha"):
            r["anterior"] = {"texto": num(ant["valor"], dec), "nombre": ant.get("nombre"),
                             "fecha_texto": fecha_larga(date.fromisoformat(ant["fecha"]))}
        R.append(r)
    # avisos: del historico, que guarda todos los dias desde que existe la herramienta
    hist = (leer_json(DOCS / "avisos_historico.json") or {})
    dias = {k: v for k, v in (hist.get("dias") or {}).items() if k[:4] == str(a)}
    for rid, clave, titulo in (("avisos_rojos", "rojo", "El día con más avisos rojos"),
                               ("avisos_total", "total", "El día con más avisos de AEMET")):
        serie = sorted((v.get(clave) or 0, k) for k, v in dias.items())
        if not serie or serie[-1][0] == 0:
            continue
        v = serie[-1][0]
        fechas = sorted(k for x, k in serie if x == v)
        r = {"id": rid, "grupo": "fuego", "titulo": titulo, "valor": v, "texto": num(v, 0), "unidad": "avisos",
             "tono": "calor", "estado": "provisional", "nombre": "AEMET", "fecha": fechas[0],
             "fecha_texto": " y ".join(fecha_larga(date.fromisoformat(x)) for x in fechas[:2])}
        antes = [(x, k) for x, k in serie if k < fechas[0]]
        if antes and max(antes)[0] > 0:
            x, k = max(antes)
            r["anterior"] = {"texto": num(x, 0), "nombre": "AEMET", "fecha_texto": fecha_larga(date.fromisoformat(k))}
        if hist.get("desde", "")[:4] == str(a):
            r["nota"] = "Avisos por zona · Dato desde el %s" % fecha_larga(date.fromisoformat(hist["desde"][:10]))
        R.append(r)
    return R


# ------------------------------------------------------------- salida

def frase_cambio(r):
    generico = r.get("nombre") in (None, "", "AEMET", "España", "Reserva de España")
    quien = "" if generico else r["nombre"] + (" (%s)" % r["provincia"] if r.get("provincia") else "") + ", "
    s = "%s%s %s." % (quien, r["texto"], r["unidad"])
    a = r.get("anterior")
    if a:
        donde = "" if a.get("nombre") in (None, "", "AEMET", "España", "Reserva de España") else a["nombre"] + ", "
        s += " Antes: %s %s (%s%s)." % (a["texto"], r["unidad"], donde, a["fecha_texto"])
    return s


def construir(a, t, hoy, cerrado=False):
    red = Red(t, a)
    recs = records_estacion(red) + records_herramientas(a, hoy)
    eventos = [r for r in recs if r.get("fecha") and r.get("anterior")]
    eventos.sort(key=lambda r: r["fecha"], reverse=True)
    cambios = [{"id": r["id"], "fecha": r["fecha"], "fecha_texto": r["fecha_texto"], "titulo": r["titulo"],
                "texto": frase_cambio(r), "valor_texto": "%s %s" % (r["texto"], r["unidad"])} for r in eventos[:6]]
    fin = date(a, 12, 31)
    ref = min(hoy, fin)
    return {
        "anio": a, "version": VERSION, "cerrado": cerrado,
        "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dia_del_anio": (ref - date(a, 1, 1)).days + 1, "dias_del_anio": dias_anio(a),
        "datos_hasta": {"aemet": red.f(red.ultimo).isoformat() if red.ultimo >= 0 else None,
                        "aemet_texto": fecha_larga(red.f(red.ultimo)) if red.ultimo >= 0 else None},
        "estaciones": len(red.est),
        "records": recs, "top_maximas": top_maximas(red), "cambios": cambios,
        "provincias": por_provincia(red),
    }


def escribir(a, salida):
    DIR_DOCS.mkdir(parents=True, exist_ok=True)
    p = DIR_DOCS / ("%d.json" % a)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, p)
    anios = sorted(int(x.stem) for x in DIR_DOCS.glob("[0-9][0-9][0-9][0-9].json"))
    (DIR_DOCS / "indice.json").write_text(json.dumps(
        {"anios": anios, "en_curso": date.today().year, "version": VERSION,
         "generado": salida["generado"]}, separators=(",", ":")), encoding="utf-8")
    log("Escrito %s: %d records, %d provincias, AEMET hasta %s"
        % (p.name, len(salida["records"]), len(salida["provincias"]), salida["datos_hasta"]["aemet"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anio", type=int)
    ap.add_argument("--sin-red", action="store_true")
    ap.add_argument("--carpeta-crudo")
    ap.add_argument("--hoy", help="AAAA-MM-DD, para pruebas")
    args = ap.parse_args()
    hoy = date.fromisoformat(args.hoy) if args.hoy else datetime.now(timezone.utc).date()
    anios = [args.anio] if args.anio else [hoy.year]
    if not args.anio and hoy.month == 1 and hoy.day <= CIERRE_DIA:
        anios.insert(0, hoy.year - 1)
    clave = os.environ.get("AEMET_API_KEY", "").strip()
    for a in anios:
        log("== Ano %d ==" % a)
        previo = leer_json(DIR_DOCS / ("%d.json" % a)) or {}
        if previo.get("cerrado") and not args.anio:
            log("Cerrado: no se toca.")
            continue
        t = leer_tabla(a)
        if args.carpeta_crudo:
            cargar_carpeta(a, t, args.carpeta_crudo)
            guardar_tabla(a, t)
        elif not args.sin_red:
            if not clave:
                log("Falta AEMET_API_KEY.")
                return 1
            if descargar(a, t, clave, hoy):
                guardar_tabla(a, t)
        if not t["est"] and a == hoy.year and (hoy - date(a, 1, 1)).days < 10:
            log("Ano recien empezado y AEMET aun sin datos: se escribe el fichero vacio.")
        cerrado = a < hoy.year and not (hoy.month == 1 and hoy.day <= CIERRE_DIA)
        escribir(a, construir(a, t, hoy, cerrado=cerrado))
    return 0


if __name__ == "__main__":
    sys.exit(main())
