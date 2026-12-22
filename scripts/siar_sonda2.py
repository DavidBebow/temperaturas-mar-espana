#!/usr/bin/env python3
"""Sonda 2 de la API del SiAR · lluvia diaria provincia a provincia.

Va en el repo PUBLICO (temperaturas-mar-espana): scripts/siar_sonda2.py

POR QUE
  La cuenta admite 100 registros por minuto y 10.000 al dia, y el catalogo de
  estaciones (Info/ESTACIONES, unas 520) no cabe en una consulta. Esta sonda
  comprueba el camino que si cabe:
    1. Info/PROVINCIAS  (52 filas)
    2. Datos/Diarios/PROVINCIA de AYER, una provincia cada vez, sin pasar de
       90 registros por minuto: da los codigos de estacion y la lluvia del dia
    3. Datos/Diarios/ESTACION de una estacion, 10 dias: con cuanto retraso llega

  NO toca ningun dato publicado. Solo escribe docs/lluvia_siar/sonda2.json y
  sonda2.md. El token no se escribe en ningun sitio (limpiar()).

GASTO: unos 600 registros y 60 accesos de los 10.000 y 1.000 diarios.
"""

import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from siar_sonda import DIR, TOKEN, campo, filas, limpiar, log, mensaje, pedir  # noqa: E402

VERSION = "1.0.0"
POR_MINUTO = 90          # margen bajo el tope de 100 registros por minuto
ventana = []             # (momento, registros) de las consultas del ultimo minuto


def esperar_hueco(previstos):
    """Espera hasta que quepan `previstos` registros en el minuto en curso."""
    while True:
        ahora = time.time()
        ventana[:] = [(t, n) for t, n in ventana if ahora - t < 62]
        if sum(n for _, n in ventana) + previstos <= POR_MINUTO or not ventana:
            return
        time.sleep(max(1.0, 62 - (ahora - ventana[0][0])))


def consulta(ruta, params, previstos):
    """Pide respetando el ritmo; si aun asi responde 403 por limite, espera y repite una vez."""
    for intento in (1, 2):
        esperar_hueco(previstos)
        est, dat, txt = pedir(ruta, params)
        fs = filas(dat)
        ventana.append((time.time(), max(len(fs), 1)))
        if est == 403 and intento == 1:
            log("  403:", mensaje(dat) or txt[:120], "-> espero 65 s")
            time.sleep(65)
            ventana.clear()
            continue
        return est, dat, txt, fs
    return est, dat, txt, fs


def main():
    os.makedirs(DIR, exist_ok=True)
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    ayer = (date.today() - timedelta(days=1)).isoformat()
    inf = {"version": VERSION, "generado": ahora, "fuente": "SiAR (MAPA)", "dia": ayer,
           "provincias": [], "estaciones": []}
    if not TOKEN:
        inf["error"] = "Falta el secreto SIAR_TOKEN"
        return guardar(inf)

    est, dat, txt, provs = consulta("/Info/PROVINCIAS", None, 52)
    log("PROVINCIAS ->", est, len(provs), mensaje(dat) or ("" if provs else txt[:200]))
    inf["info_provincias"] = {"http": est, "mensaje": mensaje(dat), "total": len(provs),
                              "campos": sorted(provs[0].keys()) if provs else [],
                              "ejemplo": provs[0] if provs else None,
                              "crudo": None if provs else txt}
    if not provs:
        return guardar(inf)

    campos_dia, ejemplo = [], None
    for p in provs:
        cod = campo(p, "Codigo", "Codigo_Provincia", "Id")
        nom = campo(p, "Provincia", "Nombre")
        if not cod:
            continue
        est, dat, txt, fs = consulta("/Datos/Diarios/PROVINCIA",
                                     [("Id", cod), ("FechaInicial", ayer), ("FechaFinal", ayer)], 45)
        log("  %s %s -> %s, %d filas %s" % (cod, nom, est, len(fs), mensaje(dat) if not fs else ""))
        inf["provincias"].append({"cod": cod, "nombre": nom, "http": est, "filas": len(fs),
                                  "mensaje": mensaje(dat) if not fs else ""})
        for f in fs:
            if ejemplo is None:
                ejemplo, campos_dia = f, sorted(f.keys())
            inf["estaciones"].append({"prov": cod,
                                      "cod": campo(f, "Estacion", "Codigo", "IdEstacion", "Id"),
                                      "fecha": str(campo(f, "Fecha"))[:10],
                                      "mm": campo(f, "Precipitacion")})
    inf["campos_diarios"] = campos_dia
    inf["ejemplo_diario"] = ejemplo

    # Retraso: una estacion, 10 dias
    con_cod = [e["cod"] for e in inf["estaciones"] if e["cod"]]
    if con_cod:
        hoy = date.today()
        est, dat, txt, fs = consulta("/Datos/Diarios/ESTACION",
                                     [("Id", con_cod[0]),
                                      ("FechaInicial", (hoy - timedelta(days=10)).isoformat()),
                                      ("FechaFinal", hoy.isoformat())], 11)
        fechas = sorted(str(campo(f, "Fecha"))[:10] for f in fs if campo(f, "Fecha"))
        inf["diez_dias"] = {"http": est, "estacion": con_cod[0], "filas": len(fs),
                            "primera": fechas[0] if fechas else None,
                            "ultima": fechas[-1] if fechas else None,
                            "mensaje": mensaje(dat) if not fs else ""}
        log("10 dias de", con_cod[0], "->", est, len(fs), "filas, ultima", fechas[-1] if fechas else "-")

    est, dat, txt = pedir("/Info/ACCESOS")
    inf["accesos_al_final"] = filas(dat)[:1]
    return guardar(inf)


def guardar(inf):
    es = inf.get("estaciones", [])
    con_dato = [e for e in es if e.get("mm") is not None]
    md = ["# Sonda 2 del SiAR: lluvia diaria por provincia", "",
          "Generado: %s · dia pedido: %s" % (inf["generado"], inf["dia"]), "",
          "- Provincias con respuesta: %d de %d" % (
              sum(1 for p in inf.get("provincias", []) if p["filas"]), len(inf.get("provincias", []))),
          "- Estaciones con fila ese dia: %d (%d con dato de lluvia)" % (len(es), len(con_dato)),
          "- Campos del dato diario: " + ", ".join(inf.get("campos_diarios") or []),
          "- Diez dias de una estacion: " + json.dumps(inf.get("diez_dias"), ensure_ascii=False),
          "- Gasto al final: " + json.dumps(inf.get("accesos_al_final"), ensure_ascii=False), ""]
    if inf.get("error"):
        md.append("**" + inf["error"] + "**")
    with open(os.path.join(DIR, "sonda2.json"), "w", encoding="utf-8") as fh:
        fh.write(limpiar(json.dumps(inf, ensure_ascii=False, indent=1)))
    texto = limpiar("\n".join(md)) + "\n"
    with open(os.path.join(DIR, "sonda2.md"), "w", encoding="utf-8") as fh:
        fh.write(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
