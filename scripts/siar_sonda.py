#!/usr/bin/env python3
"""Sonda de la API del SiAR (Ministerio de Agricultura) · prueba puntual.

Va en el repo PUBLICO (temperaturas-mar-espana): scripts/siar_sonda.py

QUE HACE
  Comprueba, con el token guardado en el secreto SIAR_TOKEN, que la API del
  SiAR responde y que da lo que hace falta para usar sus pluviometros en las
  fichas de /lluvias-en-espana/:
    1. Info/ACCESOS     cuantas peticiones y registros deja la cuenta
    2. Info/ESTACIONES  catalogo de estaciones con coordenadas
    3. Datos/Diarios    lluvia diaria de 3 estaciones, ultimos 10 dias

  NO toca ningun dato publicado. Solo escribe:
    docs/lluvia_siar/sonda.json   informe (limites, resultado de cada prueba)
    docs/lluvia_siar/sonda.md     resumen
    docs/lluvia_siar/estaciones.json  catalogo: codigo, nombre, lat, lon, altitud

SEGURIDAD
  El token no se escribe nunca: ni en los ficheros ni en el registro. Cualquier
  texto que salga pasa antes por limpiar(), que lo sustituye por ***.

FUENTE
  SiAR, Sistema de Informacion Agroclimatica para el Regadio. Ministerio de
  Agricultura, Pesca y Alimentacion. https://servicio.mapa.gob.es/siarapi
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

VERSION = "1.0.0"
BASE = "https://servicio.mapa.gob.es/siarapi/API/V1"
TOKEN = (os.environ.get("SIAR_TOKEN") or "").strip()
DOCS = os.environ.get("CG_DOCS", "docs")
DIR = os.path.join(DOCS, "lluvia_siar")


def limpiar(txt):
    txt = str(txt)
    if TOKEN:
        txt = txt.replace(TOKEN, "***").replace(urllib.parse.quote(TOKEN, safe=""), "***")
    txt = re.sub(r"token=[^&\s\"']+", "token=***", txt)
    # por si la API devuelve datos del titular de la cuenta: fuera NIF y correos
    txt = re.sub(r"\b[0-9XYZxyz]\d{7}[A-Za-z]\b", "***", txt)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "***", txt)


def log(*a):
    print(limpiar(" ".join(str(x) for x in a)), flush=True)


def pedir(ruta, params=None):
    """Devuelve (estado_http, json_o_None, texto_corto)."""
    q = [("token", TOKEN)] + list(params or [])
    url = BASE + ruta + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "calentamientoglobal.es sonda SiAR/" + VERSION,
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            cuerpo = r.read().decode("utf-8", "replace")
            estado = r.status
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")
        estado = e.code
    except Exception as e:  # red, tiempo de espera
        return 0, None, limpiar(type(e).__name__ + ": " + str(e))[:300]
    try:
        datos = json.loads(cuerpo)
    except ValueError:
        datos = None
    return estado, datos, limpiar(cuerpo)[:300]


def filas(datos):
    """La API envuelve las filas en {"Datos": [...]} o {"datos": [...]}."""
    if isinstance(datos, list):
        return datos
    if isinstance(datos, dict):
        for k in ("Datos", "datos", "Data", "data"):
            if isinstance(datos.get(k), list):
                return datos[k]
    return []


def mensaje(datos):
    if isinstance(datos, dict):
        for k in ("MensajeRespuesta", "mensajeRespuesta", "Mensaje", "mensaje", "Message"):
            if datos.get(k):
                return limpiar(datos[k])[:300]
    return ""


def grados(v):
    """Coordenada del SiAR a grados decimales. Acepta numero, '37.5',
    '374512000N' / '0012345000W' (GGMMSSmmm + letra) y '37º 45' 12" N'."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().upper().replace(",", ".")
    if not s:
        return None
    signo = -1 if (s.endswith(("W", "O", "S")) or s.startswith("-")) else 1
    try:
        x = float(s)
        return x
    except ValueError:
        pass
    nums = re.findall(r"\d+(?:\.\d+)?", s)
    if len(nums) >= 3:
        g, m, sg = float(nums[0]), float(nums[1]), float(nums[2])
        return round(signo * (g + m / 60 + sg / 3600), 5)
    d = re.sub(r"\D", "", s)
    if len(d) >= 6:
        # GGMMSSmmm (latitud) o GGGMMSSmmm (longitud): los milisegundos son los 3 ultimos
        if len(d) >= 9:
            ms = int(d[-3:]) / 1000.0
            d = d[:-3]
        else:
            ms = 0.0
        sg = int(d[-2:]) + ms
        m = int(d[-4:-2])
        g = int(d[:-4] or 0)
        return round(signo * (g + m / 60 + sg / 3600), 5)
    return None


def campo(f, *nombres):
    for n in nombres:
        for k in f:
            if k.lower() == n.lower():
                return f[k]
    return None


def main():
    os.makedirs(DIR, exist_ok=True)
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    inf = {"version": VERSION, "generado": ahora, "fuente": "SiAR (MAPA)", "pruebas": {}}
    md = ["# Sonda de la API del SiAR", "", "Generado: " + ahora, ""]

    if not TOKEN:
        inf["error"] = "Falta el secreto SIAR_TOKEN"
        md.append("**Falta el secreto SIAR_TOKEN.**")
        guardar(inf, md)
        return 1

    # 1. Limites de la cuenta
    est, dat, txt = pedir("/Info/ACCESOS")
    log("ACCESOS ->", est, mensaje(dat) or txt[:200])
    inf["pruebas"]["accesos"] = {"http": est, "mensaje": mensaje(dat), "filas": filas(dat)[:5],
                                 "crudo": None if filas(dat) else txt}
    md += ["## 1. Limites de la cuenta", "", "HTTP %s. %s" % (est, mensaje(dat)), ""]
    for f in filas(dat)[:5]:
        md.append("- " + ", ".join("%s: %s" % (k, v) for k, v in f.items()))
    md.append("")
    token_ok = est == 200 and bool(filas(dat))

    # 2. Catalogo de estaciones
    est, dat, txt = pedir("/Info/ESTACIONES")
    fs = filas(dat)
    log("ESTACIONES ->", est, len(fs), "filas", mensaje(dat) or ("" if fs else txt[:200]))
    cat, sin_coord, de_baja = [], 0, 0
    for f in fs:
        lat, lon = grados(campo(f, "Latitud")), grados(campo(f, "Longitud"))
        baja = campo(f, "Fecha_Baja", "FechaBaja")
        if baja:
            de_baja += 1
        if lat is None or lon is None:
            sin_coord += 1
        cat.append({
            "cod": campo(f, "Codigo"),
            "nombre": campo(f, "Estacion", "Nombre"),
            "termino": campo(f, "Termino"),
            "lat": lat, "lon": lon,
            "lat_cruda": campo(f, "Latitud"), "lon_cruda": campo(f, "Longitud"),
            "alt": campo(f, "Altitud"),
            "xutm": campo(f, "XUTM"), "yutm": campo(f, "YUTM"), "huso": campo(f, "Huso"),
            "alta": campo(f, "Fecha_Instalacion", "FechaInstalacion"),
            "baja": baja,
        })
    inf["pruebas"]["estaciones"] = {
        "http": est, "mensaje": mensaje(dat), "total": len(fs), "de_baja": de_baja,
        "sin_coordenadas": sin_coord, "campos": sorted(fs[0].keys()) if fs else [],
        "ejemplo": fs[0] if fs else None, "crudo": None if fs else txt,
    }
    md += ["## 2. Catalogo de estaciones", "",
           "HTTP %s. %d estaciones, %d de baja, %d sin coordenadas legibles." % (est, len(fs), de_baja, sin_coord), ""]
    if fs:
        md += ["Campos: " + ", ".join(sorted(fs[0].keys())), "",
               "Ejemplo: `" + limpiar(json.dumps(fs[0], ensure_ascii=False))[:500] + "`", ""]
        with open(os.path.join(DIR, "estaciones.json"), "w", encoding="utf-8") as fh:
            json.dump({"generado": ahora, "fuente": "SiAR (MAPA)", "estaciones": cat},
                      fh, ensure_ascii=False, separators=(",", ":"))

    # 3. Lluvia diaria de 3 estaciones en activo, ultimos 10 dias
    activas = [c["cod"] for c in cat if c["cod"] and not c["baja"]]
    muestra = [activas[i] for i in (0, len(activas) // 2, len(activas) - 1)] if len(activas) >= 3 else activas
    hoy = date.today()
    par = [("Id", c) for c in muestra] + [
        ("FechaInicial", (hoy - timedelta(days=10)).isoformat()),
        ("FechaFinal", hoy.isoformat())]
    if muestra:
        est, dat, txt = pedir("/Datos/Diarios/ESTACION", par)
        fd = filas(dat)
        log("DIARIOS ->", est, len(fd), "filas", mensaje(dat) or ("" if fd else txt[:200]))
        fechas = sorted({str(campo(f, "Fecha"))[:10] for f in fd if campo(f, "Fecha")})
        inf["pruebas"]["diarios"] = {
            "http": est, "mensaje": mensaje(dat), "estaciones_pedidas": muestra, "filas": len(fd),
            "campos": sorted(fd[0].keys()) if fd else [],
            "primera_fecha": fechas[0] if fechas else None,
            "ultima_fecha": fechas[-1] if fechas else None,
            "lluvia": [{"cod": campo(f, "Estacion", "Codigo", "Id"),
                        "fecha": str(campo(f, "Fecha"))[:10],
                        "mm": campo(f, "Precipitacion")} for f in fd][:40],
            "ejemplo": fd[0] if fd else None, "crudo": None if fd else txt,
        }
        md += ["## 3. Lluvia diaria (3 estaciones, 10 dias)", "",
               "HTTP %s. %d filas, de %s a %s." % (est, len(fd), fechas[0] if fechas else "-", fechas[-1] if fechas else "-"), ""]
        if fd:
            md += ["Campos: " + ", ".join(sorted(fd[0].keys())), ""]

    # 4. Limites otra vez: cuanto ha gastado esta sonda
    est, dat, txt = pedir("/Info/ACCESOS")
    inf["pruebas"]["accesos_al_final"] = {"http": est, "filas": filas(dat)[:5]}

    inf["token_valido"] = token_ok
    md += ["## Resultado", "", "Token valido: **%s**" % ("si" if token_ok else "NO")]
    guardar(inf, md)
    return 0


def guardar(inf, md):
    with open(os.path.join(DIR, "sonda.json"), "w", encoding="utf-8") as fh:
        fh.write(limpiar(json.dumps(inf, ensure_ascii=False, indent=1)))
    texto = limpiar("\n".join(md)) + "\n"
    with open(os.path.join(DIR, "sonda.md"), "w", encoding="utf-8") as fh:
        fh.write(texto)
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as fh:
            fh.write(texto)


if __name__ == "__main__":
    sys.exit(main())
