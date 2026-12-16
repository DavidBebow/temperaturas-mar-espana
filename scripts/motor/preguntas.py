"""Motor único de noticias · capa 3: preguntas.

La misma lista de preguntas, cada día, a cada estación. Cada respuesta es un «candidato» con un formato único:
  id, pregunta, indicador, periodo, estacion{ind, nombre}, lugar, prov, es_ref, corte, sentido, valor, comp{...},
  n_anios, desde, margen, firma (lo que tiene que cambiar para que sea novedad) y temporada (si solo vale en su época).
Aquí no se decide qué es noticia: eso es la capa de edición.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from . import indicadores as I
from .datos import Serie, casilla

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
PERIODOS_VAR = (("tmed", "calor", True, False), ("tmin", "noches", True, False), ("prec", "lluvia", True, True), ("prec", "seco", False, True))


def _cand(S: Serie, pregunta: str, indicador: str, periodo: str, corte: date, sentido: str, **k) -> dict:
    return {"id": f"{indicador}:{periodo}:{S.ind}", "pregunta": pregunta, "indicador": indicador, "periodo": periodo,
            "estacion": {"ind": S.ind, "nombre": S.nombre}, "lugar": S.lugar(), "prov": S.prov, "es_ref": S.es_ref,
            "corte": corte.isoformat(), "sentido": sentido, **k}


def periodos(S: Serie, corte: date) -> list[dict]:
    """¿Qué puesto ocupa lo que va de año y de mes? Un mes en curso solo cuenta con dos tercios transcurridos; si no, el último mes cerrado."""
    out = []
    ult = calendar.monthrange(corte.year, corte.month)[1]
    ventanas = [("anio", f"{corte.year}", (1, 1), corte, corte.month == 12 and corte.day == 31)]
    if corte.day >= round(ult * 2 / 3):
        ventanas.append(("mes", f"{corte.year}-{corte.month:02d}", (corte.month, 1), corte, corte.day == ult))
    else:
        fin = corte.replace(day=1) - timedelta(days=1)
        if fin.year == corte.year:
            ventanas.append(("mes", f"{fin.year}-{fin.month:02d}", (fin.month, 1), fin, True))
    for per, etiqueta, ini, hasta, cerrado in ventanas:
        for var, nombre, alto, suma in PERIODOS_VAR:
            r = I.puesto_periodo(S, var, ini, hasta, alto=alto, suma=suma)
            if not r:
                continue
            out.append(_cand(S, "periodo", f"{per}_{nombre}", etiqueta, hasta, nombre, valor=r["valor"], cerrado=cerrado,
                             comp={"puesto": r["puesto"], "de": r["de"], "otros": r["otros"]}, n_anios=r["de"], desde=r["desde"],
                             margen=r["margen"], firma=f"p{r['puesto']}{'c' if cerrado else ''}", unidad="mm" if suma else "°C"))
    return out


def records(S: Serie, corte: date, dias: int = 7) -> list[dict]:
    """¿Se ha batido el récord del mes en alguno de los últimos días validados?"""
    out = []
    for i in range(dias):
        d = corte - timedelta(days=i)
        for var, alto, nombre, sentido in (("tmax", True, "record_maxima", "calor"), ("tmin", True, "record_minima_alta", "noches"),
                                           ("tmin", False, "record_minima_baja", "frio"), ("prec", True, "record_lluvia_dia", "lluvia")):
            r = I.record_dia(S, var, d, alto)
            if not r or (var == "prec" and r["valor"] < 30):
                continue
            out.append(_cand(S, "record", nombre, d.isoformat(), d, sentido, valor=r["valor"], comp={"anterior": r["anterior"], "anterior_fecha": r["anterior_fecha"]},
                             n_anios=r["n_anios"], desde=r["desde"], margen=r["margen"], firma="r", unidad="mm" if var == "prec" else "°C", mes=MESES[d.month - 1]))
    return out


def racha(S: Serie, corte: date) -> list[dict]:
    r = I.racha_seca(S, corte)
    if not r:
        return []
    return [_cand(S, "racha", "racha_seca", r["inicio"], corte, "seco", valor=r["dias"], comp={"puesto": r["puesto"], "de": r["de"],
                  "mayor_para_fecha": r["mayor_para_fecha"], "mayor_serie": r["mayor_serie"]}, n_anios=r["de"], desde=r["desde"],
                  margen=r["margen"], firma=f"p{r['puesto']}", unidad="días")]


def conteos(S: Serie, corte: date) -> list[dict]:
    """¿Cuántos días de 30 °C, de 35 °C, noches de 20 °C y heladas lleva el año frente al año entero de los anteriores?"""
    out = []
    for clave, (_, _, etiqueta, sentido) in I.CONTEOS.items():
        r = I.conteo_anual(S, clave, corte)
        if not r:
            continue
        record = sentido == "calor" and r["valor"] > r["max_previo"][0]
        out.append(_cand(S, "conteo", clave, f"{corte.year}", corte, sentido, valor=r["valor"], etiqueta=etiqueta, record_seguro=record,
                         comp={"puesto": r["puesto_alto"] if sentido == "calor" else r["puesto_bajo"], "de": r["de"], "max_previo": r["max_previo"],
                               "min_previo": r["min_previo"], "media_antigua": r["media_antigua"]}, n_anios=r["de"], desde=r["desde"],
                         margen=r["margen"], firma=f"{'R' if record else 'p' + str(r['puesto_alto'])}", unidad="días", temporada="verano" if sentido == "calor" else "invierno"))
    return out


def proyeccion(S: Serie, corte: date) -> list[dict]:
    """¿Cómo va a cerrar el año?"""
    r = I.proyeccion_anual(S, "tmed", corte)
    if not r:
        return []
    estado = "seguro" if r["seguro"] else ("descartado" if r["imposible"] else "abierto")
    return [_cand(S, "proyeccion", "cierre_anio_calor", f"{corte.year}", corte, "calor", valor=r["prob_record"], estado=estado,
                  comp={"record": r["record"], "hasta_hoy": r["hasta_hoy"], "cierre_min": r["cierre_min"], "cierre_max": r["cierre_max"],
                        "cierre_mediana": r["cierre_mediana"], "escenarios": r["n_escenarios"], "de": r["de"]}, n_anios=r["de"], desde=r["desde"],
                  margen=r["cierre_min"] - r["record"][0], firma=f"{estado}:{round(r['prob_record'], 1)}", unidad="prob")]


def todas(S: Serie, corte: date) -> list[dict]:
    out = []
    for f in (periodos, records, racha, conteos, proyeccion):
        out.extend(f(S, corte))
    return out


def nacional(series: dict, corte: date) -> dict:
    """Recuentos de toda la red de series largas: récords diarios de calor y de frío del año, y días anormalmente cálidos."""
    c = casilla(corte.month, corte.day)
    rec = {"calor": 0, "frio": 0, "estaciones": 0}
    anom = {"dias": 0, "calidos": 0, "frios": 0, "estaciones": 0}
    por_anio = {}
    for S in series.values():
        if S.corte != corte:
            continue
        r = I.records_del_anio(S, corte.year, c)
        if r:
            rec["calor"] += r["calor"]; rec["frio"] += r["frio"]; rec["estaciones"] += 1
            for an in range(1980, corte.year):                         # la misma ventana de cada año, para comparar el cociente
                p = I.records_del_anio(S, an, c)
                if p:
                    a = por_anio.setdefault(an, [0, 0])
                    a[0] += p["calor"]; a[1] += p["frio"]
        a = I.dias_anomalos(S, corte.year, c)
        if a:
            for k in ("dias", "calidos", "frios"):
                anom[k] += a[k]
            anom["estaciones"] += 1
    coc = {an: (v[0] / v[1] if v[1] else None) for an, v in por_anio.items()}
    return {"records": rec, "records_cociente_previos": coc, "anomalos": anom}
