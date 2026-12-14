#!/usr/bin/env python3
"""Lluvia de MeteoGalicia para las fichas gallegas de /lluvias-en-espana/.

Va en el repo PUBLICO (temperaturas-mar-espana): scripts/lluvia_meteogalicia.py

QUE HACE
  Para cada ficha de lluvia de Galicia (A Coruna 15, Lugo 27, Ourense 32,
  Pontevedra 36) busca el pluviometro de MeteoGalicia mas cercano. Si esta
  claramente mas cerca que el de AEMET que usa hoy la ficha, la ficha pasa a
  contar la lluvia de ese pluviometro: hoy, ayer, 7 dias, un ano dia a dia,
  el ultimo episodio, el ano hidrologico y los mayores aguaceros medidos.

  No toca ningun fichero existente. Escribe:
    docs/lluvia_mg/galicia.json      lo que pinta la web (plugins)
    archivo/lluvia_mg/<ano>.json.gz  la serie diaria de cada pluviometro usado, un
                                     fichero por ano: solo cambia el del ano en curso
    archivo/lluvia_mg/estado.json    hasta donde llega el relleno historico
    archivo/lluvia_mg/aemet.json     coordenadas de las estaciones AEMET (cache)

POR QUE
  Pueblos vecinos que comparten pluviometro de AEMET tienen fichas casi
  identicas. Con el pluviometro de MeteoGalicia del propio pueblo, las cifras
  pasan a ser suyas (prueba del 14-12-2026: Lobios/Muinos de 92 % a 24 % de
  texto comun).

FUENTE Y LICENCIA
  MeteoGalicia (Xunta de Galicia), servicios JSON publicos sin clave:
  https://www.meteogalicia.gal/web/rss-georss-json
  Reutilizacion autorizada para usos comerciales y no comerciales citando la
  fuente y sin desnaturalizar la informacion (aviso legal de la Xunta).

CODIGOS DE VALIDACION DE METEOGALICIA (lnCodigoValidacion)
  0 sin validar · 1 valido original · 2 sospechoso · 3 erroneo ·
  5 valido interpolado · 9 no registrado
  Se aceptan 0, 1 y 5. El 0 se marca como provisional.

DIA
  El dato diario de MeteoGalicia es el dia natural que da su servicio
  (datosDiariosEstacionsMeteo). No es el dia pluviometrico 07-07 UTC de AEMET:
  por eso esta serie no se mezcla nunca con la de AEMET.

ENTORNO
  AEMET_API_KEY   solo para el inventario de estaciones AEMET (una vez al mes).
                  En el workflow va la clave AEMET_API_KEY_PREDICCION: la otra
                  respondio 401 el 14-12-2026.
  CG_DOCS         carpeta docs (por defecto docs)
  CG_ARCHIVO      carpeta archivo (por defecto archivo)
  MG_MAX_LLAMADAS tope de llamadas de relleno historico por pasada (25)
"""

import gzip
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

VERSION = "1.0.1"

BASE_MG = "https://servizos.meteogalicia.gal/mgrss/observacion/"
BASE_AEMET = "https://opendata.aemet.es/opendata/api"
PARAM = "PP_SUM_1.5m"
VALIDOS = {0, 1, 5}
PROVINCIAS = ("15", "27", "32", "36")

# Reglas de asignacion
KM_MAX = 15.0          # mas lejos que esto, no se usa MeteoGalicia
MEJORA_MIN_KM = 1.0    # tiene que estar al menos 1 km mas cerca que el de AEMET

# Relleno historico
ANIO_MIN = 2000        # la red automatica de MeteoGalicia no va mas atras
GRUPO = 15             # estaciones por llamada en el relleno anual
MAX_LLAMADAS = int(os.environ.get("MG_MAX_LLAMADAS", "25"))
RECIENTES_DIAS = 15    # cada pasada vuelve a pedir los ultimos 15 dias

DOCS = os.environ.get("CG_DOCS", "docs")
ARCHIVO = os.environ.get("CG_ARCHIVO", "archivo")
SALIDA = os.path.join(DOCS, "lluvia_mg", "galicia.json")
SERIE_DIR = os.path.join(ARCHIVO, "lluvia_mg")
ESTADO = os.path.join(SERIE_DIR, "estado.json")  # hasta que ano se ha rellenado cada estacion
CACHE_AEMET = os.path.join(ARCHIVO, "lluvia_mg", "aemet.json")

FUENTE = ("MeteoGalicia. Consellería de Medio Ambiente e Cambio Climático, "
          "Xunta de Galicia")


# ---------------------------------------------------------------- utilidades

def log(*a):
    print(*a, flush=True)


def km_entre(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def leer_json(ruta, defecto=None):
    try:
        if ruta.endswith(".gz"):
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                return json.load(f)
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return defecto


def escribir_json(ruta, datos, comprimir=False):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    if comprimir:
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ruta)


def pedir(url, intentos=3, espera=4):
    """GET con reintentos. Devuelve el texto o None."""
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "calentamientoglobal.es"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            log(f"  fallo {i + 1}/{intentos}: {e} · {url[:140]}")
            time.sleep(espera * (i + 1))
    return None


def pedir_json(url):
    t = pedir(url)
    if t is None:
        return None
    try:
        return json.loads(t)
    except ValueError:
        # MeteoGalicia responde con una pagina HTML «Erro da peticion» cuando no
        # hay datos para lo pedido: no es un fallo de red.
        return {}


def dmy(d):
    return d.strftime("%d/%m/%Y")


# ------------------------------------------------------------- MeteoGalicia

def estaciones_mg():
    j = pedir_json(BASE_MG + "listaEstacionsMeteo.action")
    if not j or "listaEstacionsMeteo" not in j:
        return None
    out = {}
    for s in j["listaEstacionsMeteo"]:
        try:
            out[str(s["idEstacion"])] = {
                "n": s.get("estacion") or str(s["idEstacion"]),
                "concello": s.get("concello") or "",
                "lat": float(s["lat"]),
                "lon": float(s["lon"]),
                "alt": s.get("altitude"),
            }
        except (KeyError, TypeError, ValueError):
            continue
    return out


def diarios_mg(ids, desde, hasta):
    """{id: {fecha: [mm, codigo]}} para varias estaciones y un tramo de dias."""
    q = urllib.parse.urlencode({
        "idEst": ",".join(ids), "idParam": PARAM,
        "dataIni": dmy(desde), "dataFin": dmy(hasta),
    })
    j = pedir_json(BASE_MG + "datosDiariosEstacionsMeteo.action?" + q)
    if j is None:
        return None  # fallo de red: no se toca nada
    out = {}
    for dia in j.get("listDatosDiarios", []) or []:
        fecha = str(dia.get("data", ""))[:10]
        for e in dia.get("listaEstacions", []) or []:
            m = next((x for x in e.get("listaMedidas", []) or []
                      if str(x.get("codigoParametro", "")).startswith("PP_SUM")), None)
            if m is None:
                continue
            out.setdefault(str(e.get("idEstacion")), {})[fecha] = [m.get("valor"), m.get("lnCodigoValidacion")]
    return out


def ultima_lectura_mg(ids):
    """Hora UTC de la ultima lectura diezminutal de cada estacion."""
    out = {}
    for i in range(0, len(ids), 40):
        q = urllib.parse.urlencode({"idEst": ",".join(ids[i:i + 40]), "idParam": PARAM})
        j = pedir_json(BASE_MG + "ultimos10minEstacionsMeteo.action?" + q) or {}
        for e in j.get("listUltimos10min", []) or []:
            out[str(e.get("idEstacion"))] = str(e.get("instanteLecturaUTC", ""))[:16]
    return out


# ------------------------------------------------------------------- AEMET

def dms(s):
    """'424321N' -> 42.7225 ; '063028W' -> -6.5078"""
    s = str(s).strip()
    if not s:
        return None
    h = s[-1].upper()
    n = s[:-1]
    g, m, sec = int(n[:-4]), int(n[-4:-2]), int(n[-2:])
    v = g + m / 60 + sec / 3600
    return -v if h in "SW" else v


def coordenadas_aemet():
    """{indicativo: [lat, lon]}. Se refresca como mucho una vez cada 30 dias."""
    cache = leer_json(CACHE_AEMET, {})
    hecho = cache.get("generado", "")
    if cache.get("est") and hecho and (datetime.now(timezone.utc) -
                                        datetime.fromisoformat(hecho)).days < 30:
        return cache["est"]
    clave = os.environ.get("AEMET_API_KEY", "")
    if not clave:
        return cache.get("est", {})
    url = BASE_AEMET + "/valores/climatologicos/inventarioestaciones/todasestaciones"
    try:
        req = urllib.request.Request(url, headers={"api_key": clave, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            meta = json.loads(r.read().decode("utf-8", "replace"))
        with urllib.request.urlopen(meta["datos"], timeout=60) as r:
            filas = json.loads(r.read().decode("ISO-8859-15", "replace"))
        est = {}
        for f in filas:
            la, lo = dms(f.get("latitud")), dms(f.get("longitud"))
            if la is not None and lo is not None:
                est[f["indicativo"]] = [round(la, 5), round(lo, 5)]
        if est:
            escribir_json(CACHE_AEMET, {"generado": datetime.now(timezone.utc).isoformat(), "est": est})
            return est
    except Exception as e:  # noqa: BLE001
        log("Inventario AEMET no disponible:", e)
    return cache.get("est", {})


# ------------------------------------------------------------- asignacion

def fichas_galicia():
    mapa = leer_json(os.path.join(DOCS, "municipios_mapa.json"))
    c = mapa["campos"]
    i_ine, i_n, i_r, i_la, i_lo = (c.index(x) for x in ("ine", "nombre", "ruta", "lat", "lon"))
    return {r[i_ine]: {"n": r[i_n], "ruta": r[i_r], "lat": r[i_la], "lon": r[i_lo]}
            for r in mapa["municipios"] if str(r[i_ine])[:2] in PROVINCIAS}


def asignar(fichas, mg, aemet_coord, lluvias):
    ids_aemet = (lluvias or {}).get("ids", {})
    muns = (lluvias or {}).get("municipios", {})
    out = {}
    for ine, f in fichas.items():
        if not mg:
            break
        cand = min(mg.items(), key=lambda kv: km_entre(f["lat"], f["lon"], kv[1]["lat"], kv[1]["lon"]))
        km_mg = km_entre(f["lat"], f["lon"], cand[1]["lat"], cand[1]["lon"])
        nom_a = (muns.get(ine) or {}).get("est")
        id_a = ids_aemet.get(nom_a) if nom_a else None
        km_a = None
        if id_a and id_a in aemet_coord:
            la, lo = aemet_coord[id_a]
            km_a = km_entre(f["lat"], f["lon"], la, lo)
        # Sin coordenadas del pluviometro AEMET no se puede comparar: se queda con
        # AEMET. Solo pasa directamente a MeteoGalicia si la ficha no tiene AEMET.
        if km_a is not None:
            usa = km_mg <= KM_MAX and km_mg <= km_a - MEJORA_MIN_KM
        else:
            usa = km_mg <= KM_MAX and id_a is None
        out[ine] = {
            "mg": cand[0], "km_mg": round(km_mg, 1),
            "aemet": {"id": id_a, "n": nom_a, "km": None if km_a is None else round(km_a, 1)},
            "usa": usa,
        }
    return out


# ---------------------------------------------------------------- la serie

def actualizar_serie(serie, ids, hoy):
    """Pide los ultimos dias de todas y rellena hacia atras por grupos."""
    hasta = serie.setdefault("hasta_anio", {})   # primer ano ya pedido hacia atras
    fin = serie.setdefault("completo", {})
    llamadas = 0

    # 1) lo reciente, todas a la vez (por grupos de 40 para no alargar la URL)
    desde = hoy - timedelta(days=RECIENTES_DIAS)
    for i in range(0, len(ids), 40):
        r = diarios_mg(ids[i:i + 40], desde, hoy)
        llamadas += 1
        if r is None:
            continue
        for k, dias in r.items():
            anotar(serie, k, dias)

    # 2) relleno historico por anos completos, de lo reciente a lo antiguo
    pendientes = [k for k in ids if not fin.get(k)]
    anio_actual = hoy.year
    while pendientes and llamadas < MAX_LLAMADAS:
        # el ano siguiente que le toca a cada estacion
        sig = {k: (hasta.get(k) or anio_actual + 1) - 1 for k in pendientes}
        anio = max(sig.values())
        grupo = [k for k in pendientes if sig[k] == anio][:GRUPO]
        ini = date(anio, 1, 1)
        fin_t = min(date(anio, 12, 31), hoy)
        r = diarios_mg(grupo, ini, fin_t)
        llamadas += 1
        if r is None:
            break  # sin red: se sigue en la proxima pasada
        for k in grupo:
            dias = r.get(k) or {}
            anotar(serie, k, dias)
            hasta[k] = anio
            validos = [v for v in dias.values() if v[0] is not None and v[1] in VALIDOS]
            if anio <= ANIO_MIN or (not validos and anio < anio_actual - 1):
                fin[k] = True
        pendientes = [k for k in ids if not fin.get(k)]
    return llamadas


def cargar_serie():
    """{"est": {id: {fecha: [mm, cod]}}, "hasta_anio": {...}, "completo": {...}}"""
    estado = leer_json(ESTADO, {}) or {}
    serie = {"est": {}, "hasta_anio": estado.get("hasta_anio", {}),
             "completo": estado.get("completo", {}), "_tocados": set()}
    if os.path.isdir(SERIE_DIR):
        for nombre in sorted(os.listdir(SERIE_DIR)):
            if nombre[:4].isdigit() and nombre.endswith(".json.gz"):
                for k, dias in (leer_json(os.path.join(SERIE_DIR, nombre), {}) or {}).items():
                    serie["est"].setdefault(k, {}).update(dias)
    return serie


def guardar_serie(serie):
    """Reescribe solo los ficheros de los anos que han cambiado en esta pasada."""
    for anio in sorted(serie["_tocados"]):
        pref = str(anio)
        datos = {}
        for k, dias in serie["est"].items():
            sel = {f: v for f, v in dias.items() if f[:4] == pref}
            if sel:
                datos[k] = sel
        ruta = os.path.join(SERIE_DIR, f"{anio}.json.gz")
        if datos != (leer_json(ruta, {}) or {}):
            escribir_json(ruta, datos, comprimir=True)
    escribir_json(ESTADO, {"hasta_anio": serie["hasta_anio"], "completo": serie["completo"],
                           "version": VERSION})


def anotar(serie, k, dias):
    serie["est"].setdefault(k, {}).update(dias)
    serie["_tocados"].update(int(f[:4]) for f in dias)


def serie_valida(dias):
    """{fecha: (mm, provisional)} solo con codigos aceptados."""
    out = {}
    for f, (v, cod) in dias.items():
        if v is None or cod not in VALIDOS:
            continue
        try:
            mm = float(v)
        except (TypeError, ValueError):
            continue
        if mm < 0:
            continue
        out[f] = (round(mm, 1), cod == 0)
    return out


# ---------------------------------------------------------------- calculos

def rango(d0, d1):
    d = d0
    while d <= d1:
        yield d
        d += timedelta(days=1)


def episodio(serie, hoy):
    """Dias seguidos de >= 1 mm, perdonando un dia flojo. Mismo criterio que
    lluvia_fichas_extra.py: el que acaba en los ultimos 3 dias si tiene >= 5 mm;
    si no, el mayor de los ultimos 15."""
    dias = [(d, serie.get(d.isoformat(), (None, False))[0]) for d in rango(hoy - timedelta(days=60), hoy)]
    eps, cur, flojos = [], None, 0
    for d, mm in dias:
        if mm is not None and mm >= 1:
            if cur is None:
                cur = {"ini": d, "fin": d, "mm": 0.0, "max": 0.0, "max_fecha": d, "dias": 0}
            cur["fin"] = d
            cur["mm"] += mm
            cur["dias"] += 1
            if mm > cur["max"]:
                cur["max"], cur["max_fecha"] = mm, d
            flojos = 0
        else:
            if cur is not None:
                flojos += 1
                if flojos > 1 or mm is None:
                    eps.append(cur)
                    cur, flojos = None, 0
                elif mm:
                    cur["mm"] += mm
    if cur is not None:
        eps.append(cur)
    if not eps:
        return None
    recientes = [e for e in eps if (hoy - e["fin"]).days <= 2 and e["mm"] >= 5]
    if recientes:
        e = recientes[-1]
    else:
        quince = [e for e in eps if (hoy - e["fin"]).days <= 14]
        if not quince:
            return None
        e = max(quince, key=lambda x: x["mm"])
    prov = any(serie.get(d.isoformat(), (None, False))[1] for d in rango(e["ini"], e["fin"]))
    return {
        "ini": e["ini"].isoformat(), "fin": e["fin"].isoformat(), "dias": e["dias"],
        "mm": round(e["mm"], 1), "max": round(e["max"], 1), "max_fecha": e["max_fecha"].isoformat(),
        "en_curso": e["fin"] >= hoy - timedelta(days=1), "incluye_hoy": e["fin"] == hoy,
        "provisional": prov,
    }


def anio_hidrologico(serie, hoy):
    ini = date(hoy.year if hoy.month >= 10 else hoy.year - 1, 10, 1)
    mm, lluvia, faltan = 0.0, 0, 0
    for d in rango(ini, hoy):
        v = serie.get(d.isoformat())
        if v is None:
            faltan += 1
            continue
        mm += v[0]
        lluvia += v[0] >= 1
    return {
        "desde": ini.isoformat(), "etiqueta": f"{ini.year}-{str(ini.year + 1)[2:]}",
        "dias": (hoy - ini).days + 1, "mm": round(mm, 1), "dias_lluvia": lluvia,
        "dias_sin_dato": faltan, "completo": faltan <= 3,
    }


def records(serie, hoy):
    if not serie:
        return None
    fechas = sorted(serie)
    desde = fechas[0]
    # anos naturales completos (<= 3 dias sin dato), sin contar el actual
    por_anio = {}
    for f in fechas:
        por_anio[int(f[:4])] = por_anio.get(int(f[:4]), 0) + 1
    completos = [a for a, n in por_anio.items()
                 if a < hoy.year and n >= (366 if a % 4 == 0 else 365) - 3]
    top = sorted(((v[0], f, v[1]) for f, v in serie.items()), reverse=True)[:3]
    # racha seca mas larga (dias seguidos < 1 mm, cortada por huecos)
    racha_max, ini_max, cur, ini_cur, prev = 0, None, 0, None, None
    for f in fechas:
        d = date.fromisoformat(f)
        seco = serie[f][0] < 1
        if prev is not None and (d - prev).days != 1:
            cur = 0
        if seco:
            if cur == 0:
                ini_cur = f
            cur += 1
            if cur > racha_max:
                racha_max, ini_max = cur, ini_cur
        else:
            cur = 0
        prev = d
    # racha actual hasta hoy
    actual = 0
    d = hoy
    while True:
        v = serie.get(d.isoformat())
        if v is None or v[0] >= 1:
            break
        actual += 1
        d -= timedelta(days=1)
    return {
        "desde": desde, "anios_completos": len(completos),
        "top": [{"mm": mm, "fecha": f, "provisional": p} for mm, f, p in top],
        "racha_max": {"dias": racha_max, "ini": ini_max},
        "racha_actual": actual,
    }


def bloque(serie, hoy, lectura):
    def val(d):
        v = serie.get(d.isoformat())
        return None if v is None else v[0]

    cal_ini = hoy - timedelta(days=364)
    cal = [val(d) for d in rango(cal_ini, hoy)]
    sem = [val(hoy - timedelta(days=i)) for i in range(7)]
    con_dato = [x for x in sem if x is not None]
    ultimos = [x for x in cal if x is not None]
    lluvia365 = [x for x in cal if x is not None and x >= 1]
    mx = max(((x, cal_ini + timedelta(days=i)) for i, x in enumerate(cal) if x is not None),
             default=None, key=lambda t: t[0])
    return {
        "hoy": {"fecha": hoy.isoformat(), "mm": val(hoy), "lectura_utc": lectura, "provisional": True},
        "ayer": {"fecha": (hoy - timedelta(days=1)).isoformat(), "mm": val(hoy - timedelta(days=1))},
        "sem_hoy": round(sum(con_dato), 1) if con_dato else None,
        "sem_hoy_dias": len(con_dato),
        "lluvia7_hoy": sum(1 for x in con_dato if x >= 1),
        "calendario": {"ini": cal_ini.isoformat(), "v": cal},
        "ultimo_anio": {
            "dias_lluvia": len(lluvia365), "mm": round(sum(lluvia365), 1),
            "dias_con_dato": len(ultimos),
            "max": None if mx is None else {"mm": mx[0], "fecha": mx[1].isoformat()},
        },
        "episodio": episodio(serie, hoy),
        "anio": anio_hidrologico(serie, hoy),
        "records": records(serie, hoy),
    }


# ------------------------------------------------------------------ principal

def main():
    hoy = datetime.now(timezone.utc).astimezone().date()
    try:
        from zoneinfo import ZoneInfo
        hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    except Exception:  # noqa: BLE001
        pass

    fichas = fichas_galicia()
    log(f"Fichas de Galicia: {len(fichas)}")
    mg = estaciones_mg()
    if not mg:
        log("Sin lista de estaciones de MeteoGalicia: no se publica nada.")
        return 0
    log(f"Estaciones MeteoGalicia: {len(mg)}")
    lluvias = leer_json(os.path.join(DOCS, "lluvias_municipios.json"), {})
    aemet = coordenadas_aemet()
    asig = asignar(fichas, mg, aemet, lluvias)
    usadas = sorted({a["mg"] for a in asig.values() if a["usa"]})
    log(f"Fichas que pasan a MeteoGalicia: {sum(a['usa'] for a in asig.values())} · estaciones: {len(usadas)}")

    serie = cargar_serie()
    llamadas = actualizar_serie(serie, usadas, hoy)
    guardar_serie(serie)
    log(f"Llamadas a MeteoGalicia para la serie: {llamadas}")

    lect = ultima_lectura_mg(usadas)
    validas = {k: serie_valida(serie["est"].get(k, {})) for k in usadas}

    ests = {}
    for k in usadas:
        sv = validas.get(k) or {}
        if not sv:
            continue
        b = bloque(sv, hoy, lect.get(k))
        b.update({"n": mg[k]["n"], "concello": mg[k]["concello"], "alt": mg[k]["alt"],
                  "lat": mg[k]["lat"], "lon": mg[k]["lon"],
                  "serie_desde": min(sv), "serie_hasta": max(sv)})
        ests[k] = b

    muns = {}
    for ine, a in sorted(asig.items()):
        f = fichas[ine]
        reg = {"n": f["n"], "ruta": f["ruta"], "usa_mg": a["usa"] and a["mg"] in ests,
               "est": a["mg"], "km": a["km_mg"], "aemet": a["aemet"]}
        if a["usa"] and a["mg"] not in ests:
            reg["motivo"] = "sin serie todavia"
        muns[ine] = reg

    salida = {
        "version": VERSION,
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hoy": hoy.isoformat(),
        "fuente": FUENTE,
        "fuente_url": "https://www.meteogalicia.gal",
        "dia": "dia natural de MeteoGalicia (no el dia pluviometrico 07-07 UTC de AEMET)",
        "validacion": "codigos 0 (sin validar, provisional), 1 (valido) y 5 (valido interpolado)",
        "reglas": {"km_max": KM_MAX, "mejora_min_km": MEJORA_MIN_KM},
        "resumen": {"fichas": len(muns), "usan_mg": sum(1 for m in muns.values() if m["usa_mg"]),
                    "estaciones": len(usadas)},
        "estaciones": ests,
        "municipios": muns,
    }
    escribir_json(SALIDA, salida)
    log(f"Publicado {SALIDA}: {salida['resumen']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
