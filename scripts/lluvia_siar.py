#!/usr/bin/env python3
"""Lluvia del SiAR para las fichas de /lluvias-en-espana/ (fuera de Galicia).

Va en el repo PUBLICO (temperaturas-mar-espana): scripts/lluvia_siar.py

QUE HACE
  Para cada ficha de lluvia busca el pluviometro del SiAR (red agroclimatica
  del Ministerio de Agricultura) mas cercano. Si esta claramente mas cerca que
  el de AEMET que usa hoy la ficha, prepara para ella la lluvia de ese
  pluviometro: ayer, 7 dias, un ano dia a dia, el ultimo episodio, el ano
  hidrologico y los mayores aguaceros medidos. Misma regla y mismo formato de
  bloque que lluvia_meteogalicia.py.

  No toca ningun fichero existente. Escribe:
    docs/lluvia_siar/index.json      resumen y asignacion ficha -> pluviometro
    docs/lluvia_siar/p<NN>.json      lo que pinta la web, un fichero por provincia INE
    archivo/lluvia_siar/<ano>.json.gz  serie diaria de cada pluviometro usado
    archivo/lluvia_siar/estado.json    hasta donde llega el relleno historico
    archivo/lluvia_siar/estaciones.json  catalogo del SiAR (cache)

LO QUE EL SIAR NO DA
  El dato diario llega al dia siguiente: NO hay lluvia de hoy. Por eso cada
  bloque termina en el ultimo dia con dato ("hasta") y "hoy.mm" va vacio.

LIMITES DE LA CUENTA (22-12-2026)
  100 registros por minuto y 10.000 al dia; 1.000 accesos al dia. Cada pasada:
    1) ultimos dias de todos los pluviometros usados
    2) relleno hacia atras, por turnos, con lo que quede del presupuesto
  Un ano de un pluviometro son 365 registros: el historico se completa poco a
  poco. Una ficha solo pasa al SiAR ("usa_siar") cuando su pluviometro tiene
  ya la serie desde el 1 de octubre y dato de los ultimos dias.

FUENTE Y LICENCIA
  SiAR. Sistema de Informacion Agroclimatica para el Regadio. Ministerio de
  Agricultura, Pesca y Alimentacion. Uso y reproduccion citando la fuente.
  Datos: https://servicio.mapa.gob.es/siarapi (token en el secreto SIAR_TOKEN)
  Catalogo con coordenadas: servicio publico de la web del SiAR (sin token).

ENTORNO
  SIAR_TOKEN          token de la API (secreto)
  AEMET_API_KEY       solo para el inventario de estaciones AEMET (cache 30 dias)
  SIAR_MAX_REGISTROS  registros que puede gastar la pasada (6500)
  CG_DOCS, CG_ARCHIVO carpetas docs y archivo
"""

import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lluvia_meteogalicia as mg                                   # noqa: E402
from siar_sonda import TOKEN, campo, filas, limpiar, mensaje       # noqa: E402
import siar_sonda2 as ritmo                                        # noqa: E402

VERSION = "1.0.0"
CATALOGO_URL = "https://servicio.mapa.gob.es/siarweb/consultaDatos/cargarEstaciones"
KM_MAX = 15.0
MEJORA_MIN_KM = 1.0
GALICIA = ("15", "27", "32", "36")   # ya las cubre MeteoGalicia
NO_VALEN = re.compile(r"invernadero|pl[aá]stico|malla|inactiva", re.I)
RECIENTES_DIAS = 4
LOTE_RECIENTES = 20                  # estaciones por consulta (20 x 4 dias = 80 registros)
TRAMO_DIAS = 88                      # dias por consulta de relleno (< 90 registros)
ANIO_MIN = 1999
MAX_REGISTROS = int(os.environ.get("SIAR_MAX_REGISTROS", "6500"))
MAX_DIAS_SIN_DATO = 5                # mas viejo que esto, la ficha no usa el SiAR

DOCS = os.environ.get("CG_DOCS", "docs")
ARCHIVO = os.environ.get("CG_ARCHIVO", "archivo")
SALIDA_DIR = os.path.join(DOCS, "lluvia_siar")
SERIE_DIR = os.path.join(ARCHIVO, "lluvia_siar")
ESTADO = os.path.join(SERIE_DIR, "estado.json")
CACHE_CAT = os.path.join(SERIE_DIR, "estaciones.json")
FUENTE = ("SiAR. Sistema de Información Agroclimática para el Regadío. "
          "Ministerio de Agricultura, Pesca y Alimentación")

gastados = 0


def log(*a):
    print(limpiar(" ".join(str(x) for x in a)), flush=True)


# ---------------------------------------------------------------- catalogo

def catalogo():
    """{codigo: {n, municipio, lat, lon, alt, prov, alta}} de las estaciones en
    servicio al aire libre. Se refresca cada 7 dias; si la web falla, la cache."""
    cache = mg.leer_json(CACHE_CAT, {}) or {}
    hecho = cache.get("generado", "")
    if cache.get("est") and hecho and (datetime.now(timezone.utc) -
                                        datetime.fromisoformat(hecho)).days < 7:
        return cache["est"]
    try:
        req = urllib.request.Request(CATALOGO_URL, headers={
            "Accept": "application/json", "User-Agent": "calentamientoglobal.es"})
        with urllib.request.urlopen(req, timeout=90) as r:
            crudo = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        log("Catalogo del SiAR no disponible:", e)
        return cache.get("est", {})
    est = {}
    for x in crudo:
        cod, co = x.get("sestacionCorto"), x.get("coordenadas") or {}
        nombre = (x.get("sestacion") or "").strip()
        if not cod or x.get("fechaBaja") or x.get("activa") is False or NO_VALEN.search(nombre):
            continue
        try:
            lat, lon = float(co["lat"]), float(co["lng"])
        except (KeyError, TypeError, ValueError):
            continue
        alta = str(x.get("fechaInstalacion") or "")
        est[cod] = {"n": nombre or cod, "municipio": (x.get("municipio") or "").strip(),
                    "lat": round(lat, 5), "lon": round(lon, 5), "alt": x.get("altitud"),
                    "prov": "%02d" % int(x.get("idProvincia") or 0),
                    "alta": alta[6:10] + "-" + alta[3:5] + "-" + alta[0:2] if len(alta) == 10 else None}
    if est:
        mg.escribir_json(CACHE_CAT, {"generado": datetime.now(timezone.utc).isoformat(), "est": est})
        return est
    return cache.get("est", {})


# -------------------------------------------------------------- asignacion

def fichas_todas():
    mapa = mg.leer_json(os.path.join(DOCS, "municipios_mapa.json"))
    c = mapa["campos"]
    i_ine, i_n, i_r, i_la, i_lo = (c.index(x) for x in ("ine", "nombre", "ruta", "lat", "lon"))
    return {str(r[i_ine]): {"n": r[i_n], "ruta": r[i_r], "lat": r[i_la], "lon": r[i_lo]}
            for r in mapa["municipios"] if str(r[i_ine])[:2] not in GALICIA}


def asignar(fichas, est, aemet_coord, lluvias):
    ids_aemet = (lluvias or {}).get("ids", {})
    muns = (lluvias or {}).get("municipios", {})
    out = {}
    for ine, f in fichas.items():
        cod, km_s = None, 1e9
        for k, e in est.items():
            # descarte rapido: 0,25 grados son mas de 20 km
            if abs(e["lat"] - f["lat"]) > 0.25 or abs(e["lon"] - f["lon"]) > 0.35:
                continue
            d = mg.km_entre(f["lat"], f["lon"], e["lat"], e["lon"])
            if d < km_s:
                cod, km_s = k, d
        if cod is None:
            continue
        nom_a = (muns.get(ine) or {}).get("est")
        id_a = ids_aemet.get(nom_a) if nom_a else None
        km_a = None
        if id_a and id_a in aemet_coord:
            la, lo = aemet_coord[id_a]
            km_a = mg.km_entre(f["lat"], f["lon"], la, lo)
        if km_a is not None:
            usa = km_s <= KM_MAX and km_s <= km_a - MEJORA_MIN_KM
        else:
            usa = km_s <= KM_MAX and id_a is None
        out[ine] = {"siar": cod, "km_siar": round(km_s, 1),
                    "aemet": {"id": id_a, "n": nom_a, "km": None if km_a is None else round(km_a, 1)},
                    "usa": usa}
    return out


# ------------------------------------------------------------------ la API

class SinCupo(Exception):
    pass


def diarios(ids, desde, hasta):
    """{codigo: {fecha: [mm, 1]}}. None si falla. SinCupo si se acaba el dia."""
    global gastados
    par = [("Id", c) for c in ids] + [("FechaInicial", desde.isoformat()),
                                      ("FechaFinal", hasta.isoformat())]
    previstos = min(90, len(ids) * ((hasta - desde).days + 1))
    est, dat, txt, fs = ritmo.consulta("/Datos/Diarios/ESTACION", par, previstos)
    gastados += max(len(fs), 1)
    if est != 200:
        m = mensaje(dat) or txt[:160]
        if est == 403 and re.search(r"d[ií]a", m, re.I):
            raise SinCupo(m)
        log("  fallo", est, m)
        return None
    out = {c: {} for c in ids}
    for f in fs:
        cod, fecha, mm = campo(f, "Estacion"), str(campo(f, "Fecha") or "")[:10], campo(f, "Precipitacion")
        if cod and len(fecha) == 10 and mm is not None:
            out.setdefault(cod, {})[fecha] = [mm, 1]
    return out


def cargar_serie():
    estado = mg.leer_json(ESTADO, {}) or {}
    serie = {"est": {}, "desde": estado.get("desde", {}), "completo": estado.get("completo", {}),
             "_tocados": set()}
    if os.path.isdir(SERIE_DIR):
        for nombre in sorted(os.listdir(SERIE_DIR)):
            if nombre[:4].isdigit() and nombre.endswith(".json.gz"):
                for k, dias in (mg.leer_json(os.path.join(SERIE_DIR, nombre), {}) or {}).items():
                    serie["est"].setdefault(k, {}).update(dias)
    return serie


def guardar_serie(serie):
    for anio in sorted(serie["_tocados"]):
        pref, datos = str(anio), {}
        for k, dias in serie["est"].items():
            sel = {f: v for f, v in dias.items() if f[:4] == pref}
            if sel:
                datos[k] = sel
        ruta = os.path.join(SERIE_DIR, f"{anio}.json.gz")
        if datos != (mg.leer_json(ruta, {}) or {}):
            mg.escribir_json(ruta, datos, comprimir=True)
    mg.escribir_json(ESTADO, {"desde": serie["desde"], "completo": serie["completo"],
                              "version": VERSION})


def anotar(serie, k, dias):
    serie["est"].setdefault(k, {}).update(dias)
    serie["_tocados"].update(int(f[:4]) for f in dias)


def actualizar_serie(serie, usadas, est, hoy):
    """1) lo reciente de todas; 2) relleno hacia atras por turnos."""
    desde, fin = serie["desde"], serie["completo"]
    ayer = hoy - timedelta(days=1)
    try:
        ini = hoy - timedelta(days=RECIENTES_DIAS)
        for i in range(0, len(usadas), LOTE_RECIENTES):
            lote = usadas[i:i + LOTE_RECIENTES]
            r = diarios(lote, ini, ayer)
            if r is None:
                continue
            for k in lote:
                anotar(serie, k, r.get(k) or {})
                desde.setdefault(k, ini.isoformat())
        log(f"Recientes: {gastados} registros")

        # Relleno: siempre el pluviometro con menos historia. Asi todos tienen
        # primero el ano hidrologico, despues el ano entero y luego lo antiguo.
        while gastados + TRAMO_DIAS <= MAX_REGISTROS:
            pend = [k for k in usadas if not fin.get(k)]
            if not pend:
                break
            k = max(pend, key=lambda x: desde.get(x, hoy.isoformat()))
            tope = date.fromisoformat(desde.get(k, hoy.isoformat())) - timedelta(days=1)
            alta = est[k].get("alta")
            suelo = max(date(ANIO_MIN, 1, 1), date.fromisoformat(alta) if alta else date(ANIO_MIN, 1, 1))
            if tope < suelo:
                fin[k] = True
                continue
            d0 = max(suelo, tope - timedelta(days=TRAMO_DIAS - 1))
            r = diarios([k], d0, tope)
            if r is None:
                break
            anotar(serie, k, r.get(k) or {})
            desde[k] = d0.isoformat()
    except SinCupo as e:
        log("Cupo diario agotado:", e)
    return gastados


def serie_valida(dias):
    out = {}
    for f, (v, _cod) in dias.items():
        try:
            mm = float(v)
        except (TypeError, ValueError):
            continue
        if 0 <= mm < 1000:
            out[f] = (round(mm, 1), False)
    return out


# ------------------------------------------------------------------ principal

def main():
    try:
        from zoneinfo import ZoneInfo
        hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    except Exception:  # noqa: BLE001
        hoy = datetime.now(timezone.utc).date()
    if not TOKEN:
        log("Falta el secreto SIAR_TOKEN: no se hace nada.")
        return 0

    fichas = fichas_todas()
    est = catalogo()
    if not est:
        log("Sin catalogo del SiAR: no se publica nada.")
        return 0
    log(f"Fichas (sin Galicia): {len(fichas)} · estaciones SiAR validas: {len(est)}")
    lluvias = mg.leer_json(os.path.join(DOCS, "lluvias_municipios.json"), {})
    asig = asignar(fichas, est, mg.coordenadas_aemet(), lluvias)
    usadas = sorted({a["siar"] for a in asig.values() if a["usa"]})
    log(f"Fichas candidatas al SiAR: {sum(a['usa'] for a in asig.values())} · estaciones: {len(usadas)}")

    serie = cargar_serie()
    actualizar_serie(serie, usadas, est, hoy)
    guardar_serie(serie)
    log(f"Registros gastados en la pasada: {gastados} de {MAX_REGISTROS}")

    validas = {k: serie_valida(serie["est"].get(k, {})) for k in usadas}
    # ultimo dia con dato en la red: el dia de referencia de todos los bloques
    ultimos = [max(sv) for sv in validas.values() if sv]
    if not ultimos:
        log("Sin datos todavia: no se publica nada.")
        return 0
    ref = min(date.fromisoformat(max(ultimos)), hoy - timedelta(days=1))
    hidro = date(ref.year if ref.month >= 10 else ref.year - 1, 10, 1)

    ests = {}
    for k in usadas:
        sv = validas.get(k) or {}
        if not sv:
            continue
        b = mg.bloque(sv, ref, None)
        b["hasta"] = ref.isoformat()
        b["ayer"] = {"fecha": ref.isoformat(), "mm": b["hoy"]["mm"]}
        b["hoy"] = {"fecha": hoy.isoformat(), "mm": None, "lectura_utc": None, "provisional": True}
        pedido_desde = serie["desde"].get(k, hoy.isoformat())
        b.update({"n": est[k]["n"], "municipio": est[k]["municipio"], "concello": est[k]["municipio"],
                  "alt": est[k]["alt"], "lat": est[k]["lat"], "lon": est[k]["lon"],
                  "serie_desde": min(sv), "serie_hasta": max(sv), "pedido_desde": pedido_desde,
                  "listo": (pedido_desde <= hidro.isoformat()
                            and (ref - date.fromisoformat(max(sv))).days <= MAX_DIAS_SIN_DATO),
                  "anio_entero": pedido_desde <= (ref - timedelta(days=364)).isoformat(),
                  "historico_completo": bool(serie["completo"].get(k))})
        ests[k] = b

    muns, por_prov = {}, {}
    for ine, a in sorted(asig.items()):
        f, k = fichas[ine], a["siar"]
        reg = {"n": f["n"], "ruta": f["ruta"], "est": k, "km": a["km_siar"], "aemet": a["aemet"],
               "usa_siar": bool(a["usa"] and k in ests and ests[k]["listo"])}
        if a["usa"] and not reg["usa_siar"]:
            reg["motivo"] = "sin serie todavia" if k not in ests else "serie incompleta o sin dato reciente"
        if a["usa"]:
            muns[ine] = reg
            por_prov.setdefault(ine[:2], {})[ine] = reg

    comun = {
        "version": VERSION, "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hoy": hoy.isoformat(), "hasta": ref.isoformat(), "sin_hoy": True,
        "fuente": FUENTE, "fuente_url": "https://servicio.mapa.gob.es/siarweb/",
        "dia": "dia natural del SiAR; el dato llega al dia siguiente (no hay lluvia de hoy)",
        "reglas": {"km_max": KM_MAX, "mejora_min_km": MEJORA_MIN_KM},
    }
    for prov, ms in por_prov.items():
        cods = sorted({m["est"] for m in ms.values() if m["est"] in ests})
        mg.escribir_json(os.path.join(SALIDA_DIR, f"p{prov}.json"),
                         dict(comun, provincia=prov, estaciones={c: ests[c] for c in cods}, municipios=ms))
    resumen = {"fichas_candidatas": len(muns),
               "usan_siar": sum(1 for m in muns.values() if m["usa_siar"]),
               "estaciones": len(usadas), "estaciones_con_serie": len(ests),
               "estaciones_listas": sum(1 for e in ests.values() if e["listo"]),
               "estaciones_anio_entero": sum(1 for e in ests.values() if e["anio_entero"]),
               "estaciones_historico_completo": sum(1 for e in ests.values() if e["historico_completo"]),
               "registros_gastados": gastados}
    mg.escribir_json(os.path.join(SALIDA_DIR, "index.json"),
                     dict(comun, resumen=resumen, provincias=sorted(por_prov),
                          municipios={i: {"est": m["est"], "km": m["km"], "usa_siar": m["usa_siar"]}
                                      for i, m in muns.items()}))
    log("Publicado docs/lluvia_siar:", resumen)
    paso = os.environ.get("GITHUB_STEP_SUMMARY")
    if paso:
        with open(paso, "a", encoding="utf-8") as fh:
            fh.write("## SiAR\n\n" + "\n".join(f"- {k}: {v}" for k, v in resumen.items()) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
