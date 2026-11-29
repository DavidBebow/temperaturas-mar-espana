"""Familia «generaciones» (G1-G5) en el detector de GitHub: evaluador en Python puro sobre el paquete `generaciones.json.gz`.

El Air calcula las referencias (almacen/referencias.py → almacen/reglas/_generaciones.py); aquí solo se SUMAN los días nuevos del año en
curso (desde `datos_hasta` de las referencias) y se evalúan G1-G5. Sin red, sin pandas, sin series largas.

  G1 récords          por estación y día del año, máxima que supera todas las anteriores y mínima por debajo de todas (≥ 30 años previos)
  G2 días raros       % de días del año en curso por encima del percentil 90 / por debajo del 10 de 1961-1990 (ventana ± 7 días)
  G3 año frío de hoy  el año más frío de los diez últimos completos frente a los años anteriores a 1990 (≥ 25 años)
  G4 verano de 30 °C  días ≥ 30 °C y ≥ 35 °C al año; primer y último día ≥ 30 °C. Media de cada periodo
  G5 noches y heladas noches con mínima ≥ 20 °C y días con mínima ≤ 0 °C al año. Media de cada periodo

Cada cifra se calcula una vez aquí: la portada y las historias leen `docs/prensa/almacen/generaciones.json`, no recalculan.
"""
from __future__ import annotations

import gzip
import json
import statistics
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
ANT = (1961, 1990)
N_RECIENTE = 15
MIN_ANT, MIN_REC = 20, 10
MIN_DIAS = 350
PUBLICADO = {"d30": 0, "p30": 0, "u30": 0, "d35": 1, "trop": 1, "hel": 1}   # decimales con que se publica cada cifra de estación
MIN_EST_CIERRE = 15           # estaciones con dato el 31 de diciembre para dar el año por cerrado
MIN_EST_STATION_PCT = 280     # G2: días con dato para dar el porcentaje de una estación
FRAC_MIN = 2 / 3              # «lo que va de año»: solo con el año cerrado o ≥ 2/3 transcurrido (decisión de David, 25-11-2026)

LIMITES = [
    "No es una media de España: son las estaciones de AEMET con serie larga, no una muestra representativa del territorio.",
    "Las series cortas baten récords con más facilidad: por eso se dan el cociente y los años de serie de cada estación.",
    "Cambios de emplazamiento de la estación e isla de calor urbana (aeropuertos, grandes ciudades) pueden explicar parte de la diferencia.",
    "El año en curso es provisional: el dato validado de AEMET llega con retraso y puede corregirse.",
]
SERIE_TXT = "series diarias validadas de las estaciones de AEMET (archivo del observatorio); periodo antiguo 1961-1990"


# ------------------------------------------------------------------------------------------------ utilidades
def redondea(x, nd=0):
    """Redondeo «de colegio» (0,5 sube): 32,5 → 33. El de Python (par) daría 32."""
    if x is None:
        return None
    q = Decimal(1).scaleb(-nd)
    v = Decimal(str(x)).quantize(q, ROUND_HALF_UP)
    return int(v) if nd == 0 else float(v)


def n_es(x, nd=1):
    """1234,5 → «1.234,5»; con nd = 0 sin decimales."""
    if x is None:
        return "—"
    v = redondea(x, nd)
    s = f"{v:,.{nd}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return s


def md_idx(d: date) -> int:
    return date(2000, d.month, d.day).timetuple().tm_yday   # 1..366, único para cada (mes, día)


def fecha_es(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


def cargar(ruta: Path) -> dict:
    with gzip.open(ruta, "rt", encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------------------------------------ sumar los días nuevos
def acumular(ref: dict, D: dict, corte: date | None = None) -> tuple[dict, date | None]:
    """Acumulados por estación del año en curso: los de las referencias (hasta `datos_hasta`) más los días de D posteriores,
    hasta `corte` si se da. D = {ent: {fecha: (tmax, tmin, prec)}}. Devuelve (acc, último día sumado)."""
    yc = ref["anio_curso"]
    ref_hasta = date.fromisoformat(ref["datos_hasta"])
    acc = {e: {"g1": list(x.get("g1_curso") or [0, 0, 0]), "g2": list(x.get("g2_curso") or [0] * 6),
               "c": list(x.get("curso") or [0, 0, 0, 0.0, 0, 0, 0, 0, None, None])} for e, x in ref["estaciones"].items()}
    ultimo = None
    for ent, dias in D.items():
        x = ref["estaciones"].get(ent)
        if not x:
            continue
        a = acc[ent]
        for d, (tx, tn, _p) in sorted(dias.items()):
            if d <= ref_hasta or d.year != yc or (corte and d > corte):
                continue
            ultimo = d if ultimo is None or d > ultimo else ultimo
            doy = d.timetuple().tm_yday
            rmax = x.get("rmax")
            if rmax:
                i = md_idx(d)
                if rmax[i] is not None:
                    a["g1"][2] += 1
                    if tx is not None and tx > rmax[i]:
                        a["g1"][0] += 1
                    if tn is not None and x["rmin"][i] is not None and tn < x["rmin"][i]:
                        a["g1"][1] += 1
            p90 = x.get("p90")
            if p90 and tx is not None and p90[doy] is not None:
                g = a["g2"]
                g[0] += 1
                g[1] += tx > p90[doy]
                g[2] += tx < x["p10"][doy]
                if tn is not None and x["n90"][doy] is not None:
                    g[3] += 1
                    g[4] += tn > x["n90"][doy]
                    g[5] += tn < x["n10"][doy]
            c = a["c"]
            if tx is not None:
                c[0] += 1
                if tx >= 30:
                    c[4] += 1
                    c[8] = doy if c[8] is None else min(c[8], doy)
                    c[9] = doy if c[9] is None else max(c[9], doy)
                if tx >= 35:
                    c[5] += 1
            if tn is not None:
                c[1] += 1
                c[6] += tn >= 20
                c[7] += tn <= 0
            if tx is not None and tn is not None:
                c[2] += 1
                c[3] += (tx + tn) / 2
    return acc, ultimo


def anio_cerrado_por_dias(ref: dict, D: dict) -> tuple[bool, date | None]:
    """¿Han llegado los días que cierran el año en curso (31 de diciembre en ≥ 15 estaciones)? → (cerrado, fecha del 31-12)."""
    yc = ref["anio_curso"]
    fin = date(yc, 12, 31)
    n = sum(1 for dias in D.values() if fin in dias)
    return n >= MIN_EST_CIERRE, fin


# ------------------------------------------------------------------------------------------------ G1 y G2 (lo que va de año)
def g1(ref: dict, acc: dict) -> dict:
    cal = sum(a["g1"][0] for a in acc.values())
    fri = sum(a["g1"][1] for a in acc.values())
    est = sum(1 for a in acc.values() if a["g1"][2] > 0)
    hist = {int(y): v for y, v in ref["g1_historico"].items()}
    por_est = {}
    for e, a in acc.items():
        if a["g1"][2] > 0:
            x = ref["estaciones"][e]
            por_est[e] = {"cal": a["g1"][0], "fri": a["g1"][1], "serie_anios": (x.get("serie") or [None])[0], "desde": (x.get("serie") or [None, None])[1]}
    return {"anio": ref["anio_curso"], "cal": cal, "fri": fri, "est": est, "cociente": redondea(cal / fri, 1) if fri else None,
            "historico": {y: {"cal": v[0], "fri": v[1], "est": v[2], "cociente": redondea(v[0] / v[1], 1) if v[1] else None} for y, v in sorted(hist.items())},
            "estaciones": por_est}


def g2(ref: dict, acc: dict) -> dict:
    t = [0] * 6
    est = 0
    por_est = {}
    for e, a in acc.items():
        g = a["g2"]
        if g[0] > 0:
            est += 1
            for i in range(6):
                t[i] += g[i]
        if g[0] >= MIN_EST_STATION_PCT:
            por_est[e] = {"dias": g[0], "cal": redondea(100 * g[1] / g[0], 0), "fri": redondea(100 * g[2] / g[0], 0),
                          "serie_anios": (ref["estaciones"][e].get("serie") or [None])[0]}
    p = lambda a, b: (100 * a / b) if b else None   # noqa: E731
    return {"anio": ref["anio_curso"], "est": est, "dias": t[0], "cal": redondea(p(t[1], t[0]), 1), "fri": redondea(p(t[2], t[0]), 1),
            "noches_cal": redondea(p(t[4], t[3]), 1), "noches_fri": redondea(p(t[5], t[3]), 1),
            "historico": {int(y): {"cal": v[0], "fri": v[1], "noches_cal": v[2], "noches_fri": v[3], "est": v[4]} for y, v in sorted(ref["g2_historico"].items())},
            "estaciones": dict(sorted(por_est.items(), key=lambda kv: -kv[1]["cal"]))}


# ------------------------------------------------------------------------------------------------ G3, G4, G5 (año cerrado)
def tablas_anuales(ref: dict, acc: dict | None, cerrar_anio: int | None) -> dict:
    """{ent: {año: [tm, d30, d35, trop, hel, p30, u30]}} de los años válidos de las referencias, más el año en curso si se da por cerrado
    (y tiene ≥ 350 días de máxima y de mínima)."""
    out = {}
    for e, x in ref["estaciones"].items():
        t = {int(y): v for y, v in (x.get("anual") or {}).items()}
        if cerrar_anio and acc and e in acc:
            c = acc[e]["c"]
            if c[0] >= MIN_DIAS and c[1] >= MIN_DIAS and c[2] > 0:
                t[cerrar_anio] = [c[3] / c[2], c[4], c[5], c[6], c[7], c[8], c[9]]
        if t:
            out[e] = t
    return out


def g3(tablas: dict, anio_c: int) -> dict:
    filas = []
    for e, t in tablas.items():
        dec = {y: v[0] for y, v in t.items() if anio_c - 9 <= y <= anio_c}
        if len(dec) < 9:
            continue
        y_frio = min(dec, key=lambda y: dec[y])
        frio = dec[y_frio]
        viejos = {y: v[0] for y, v in t.items() if y < 1990}
        if len(viejos) < 25:
            continue
        filas.append({"ent": e, "anio_frio": y_frio, "frio": frio, "n_pre1990": len(viejos), "mas_calidos": sum(1 for v in viejos.values() if v >= frio),
                      "anio_max_pre1990": max(viejos, key=lambda y: viejos[y]), "max_pre1990": max(viejos.values())})
    filas.sort(key=lambda f: (f["mas_calidos"], -f["n_pre1990"]))
    return {"anio_cerrado": anio_c, "n": len(filas), "ninguno": sum(1 for f in filas if f["mas_calidos"] == 0),
            "uno": sum(1 for f in filas if f["mas_calidos"] == 1), "estaciones": {f["ent"]: f for f in filas}}


def g45(tablas: dict, anio_c: int) -> dict:
    """G4 y G5: medias de cada periodo en las estaciones con ≥ 20 años válidos en 1961-1990 y ≥ 10 en los 15 últimos completos."""
    r0 = anio_c - N_RECIENTE + 1
    est = {}
    for e, t in tablas.items():
        ant = [v for y, v in t.items() if ANT[0] <= y <= ANT[1]]
        rec = [v for y, v in t.items() if r0 <= y <= anio_c]
        if len(ant) < MIN_ANT or len(rec) < MIN_REC:
            continue
        def m(vs, i):
            xs = [v[i] for v in vs if v[i] is not None]
            return sum(xs) / len(xs) if xs else None
        est[e] = {"ant": {k: m(ant, i) for k, i in (("tm", 0), ("d30", 1), ("d35", 2), ("trop", 3), ("hel", 4), ("p30", 5), ("u30", 6))},
                  "rec": {k: m(rec, i) for k, i in (("tm", 0), ("d30", 1), ("d35", 2), ("trop", 3), ("hel", 4), ("p30", 5), ("u30", 6))},
                  "n_ant": len(ant), "n_rec": len(rec)}
    # mediana de las cifras que publica cada estación (días enteros; noches y heladas con un decimal): control del 29-11 (33 → 56, 19 días antes)
    med = lambda k, p: statistics.median(redondea(x[p][k], PUBLICADO[k]) for x in est.values() if x[p][k] is not None)   # noqa: E731
    out = {"anio_cerrado": anio_c, "periodo_reciente": [r0, anio_c], "n": len(est), "estaciones": est}
    if est:
        for k in ("d30", "d35", "p30", "u30", "trop", "hel"):
            out[k] = (med(k, "ant"), med(k, "rec"))
    return out


# ------------------------------------------------------------------------------------------------ piezas (texto)
def _pcod(ref, e):
    return (ref["estaciones"].get(e) or {}).get("nombre", e)


def piezas(ref: dict, acc: dict, hasta_datos: date, cierre: dict | None) -> list[dict]:
    """Piezas de la familia (nacionales y por estación) con su texto, cifra y límites. `cierre` = {"anio": Y, "tablas": …, "fecha": date} cuando hay un año cerrado
    evaluable (G3-G5); si no, solo salen G1 y G2. Cada pieza: regla, ambito, ent, titular, frase, cifra, fecha_dato, clave (la cifra publicada)."""
    out = []
    G1, G2 = g1(ref, acc), g2(ref, acc)
    yc = ref["anio_curso"]
    hasta_t = f"hasta el {fecha_es(hasta_datos)} de {hasta_datos.year}"
    prev = [G1["historico"][y] for y in (yc - 3, yc - 2, yc - 1) if y in G1["historico"]]
    if G1["cociente"] is not None:
        txt_prev = ", ".join(f"{y}: {n_es(G1['historico'][y]['cociente'])}" for y in (yc - 3, yc - 2, yc - 1) if y in G1["historico"])
        out.append({"regla": "G1", "ambito": "nacional", "ent": "pais:es", "fecha_dato": str(hasta_datos), "clave": n_es(G1["cociente"]),
                    "titular": f"En {yc} las estaciones de AEMET llevan {n_es(G1['cociente'])} récords diarios de calor por cada uno de frío",
                    "frase": (f"{hasta_t.capitalize()}, {n_es(G1['cal'], 0)} máximas superan todas las anteriores de su día del año frente a {n_es(G1['fri'], 0)} mínimas "
                              f"por debajo de todas las anteriores, en {G1['est']} estaciones con al menos 30 años previos. Cociente en años anteriores — {txt_prev}."),
                    "cifra": {"cociente": G1["cociente"], "calor": G1["cal"], "frio": G1["fri"], "estaciones": G1["est"], "anio": yc},
                    "serie": G1["historico"]})
        for e, v in G1["estaciones"].items():
            if v["cal"] + v["fri"] == 0:
                continue
            out.append({"regla": "G1", "ambito": "estacion", "ent": e, "fecha_dato": str(hasta_datos), "clave": f"{v['cal']}-{v['fri']}",
                        "titular": f"{_pcod(ref, e).title()}: {v['cal']} récords diarios de calor y {v['fri']} de frío en {yc}",
                        "frase": (f"La estación de AEMET de {_pcod(ref, e).title()} suma {v['cal']} días en que la máxima supera todas las anteriores de su día del año y {v['fri']} en que la "
                                  f"mínima queda por debajo de todas, {hasta_t}. Serie de {v['serie_anios']} años (desde {v['desde']}): una serie más corta bate récords con más facilidad."),
                        "cifra": {"calor": v["cal"], "frio": v["fri"], "serie_anios": v["serie_anios"], "anio": yc}})
    if G2["cal"] is not None:
        out.append({"regla": "G2", "ambito": "nacional", "ent": "pais:es", "fecha_dato": str(hasta_datos), "clave": str(redondea(G2["cal"], 0)),
                    "titular": f"El {n_es(G2['cal'], 0)} % de los días de {yc} habría sido «anormalmente cálido» para 1961-1990",
                    "frase": (f"Por definición, solo el 10 % de los días de 1961-1990 superaba el percentil 90 de la máxima de su día del año (ventana de ± 7 días). {hasta_t.capitalize()}, "
                              f"lo hace el {n_es(G2['cal'])} % de los días de {yc} en {G2['est']} estaciones de AEMET; por debajo del percentil 10 queda el {n_es(G2['fri'])} %."),
                    "cifra": {"calidos_pct": G2["cal"], "frios_pct": G2["fri"], "noches_calidas_pct": G2["noches_cal"], "noches_frias_pct": G2["noches_fri"],
                              "estaciones": G2["est"], "anio": yc}, "serie": G2["historico"]})
        for e, v in G2["estaciones"].items():
            out.append({"regla": "G2", "ambito": "estacion", "ent": e, "fecha_dato": str(hasta_datos), "clave": str(v["cal"]),
                        "titular": f"{_pcod(ref, e).title()}: el {v['cal']} % de los días de {yc} supera el percentil 90 de 1961-1990",
                        "frase": (f"En la estación de AEMET de {_pcod(ref, e).title()}, el {v['cal']} % de los {v['dias']} días con dato de {yc} tiene una máxima por encima del percentil 90 "
                                  f"de su día del año en 1961-1990 (lo esperable por definición sería el 10 %); por debajo del percentil 10, el {v['fri']} %."),
                        "cifra": {"calidos_pct": v["cal"], "frios_pct": v["fri"], "dias": v["dias"], "anio": yc}})
    if cierre:
        Y, fecha = cierre["anio"], cierre["fecha"]
        T = cierre["tablas"]
        G3, G45 = g3(T, Y), g45(T, Y)
        if G3["n"]:
            out.append({"regla": "G3", "ambito": "nacional", "ent": "pais:es", "fecha_dato": str(fecha), "clave": f"{G3['ninguno']}-{G3['n']}-{Y}",
                        "titular": f"En {G3['ninguno']} de {G3['n']} estaciones, el año más frío de la última década habría sido el más cálido conocido antes de 1990",
                        "frase": (f"En {G3['ninguno']} de las {G3['n']} estaciones de AEMET con al menos 25 años anteriores a 1990, el año más frío de los diez últimos completos ({Y - 9}-{Y}) "
                                  f"es más cálido que cualquiera de esos años; en otras {G3['uno']} solo lo supera uno."),
                        "cifra": {"ninguno": G3["ninguno"], "total": G3["n"], "uno": G3["uno"], "anio_cerrado": Y}})
            for e, f in G3["estaciones"].items():
                out.append({"regla": "G3", "ambito": "estacion", "ent": e, "fecha_dato": str(fecha), "clave": f"{f['mas_calidos']}-{f['n_pre1990']}-{Y}",
                            "titular": (f"{_pcod(ref, e).title()}: su año más frío de la última década ({f['anio_frio']}) supera a todos los anteriores a 1990" if f["mas_calidos"] == 0 else
                                        f"{_pcod(ref, e).title()}: su año más frío de la última década ({f['anio_frio']}) solo lo superan {f['mas_calidos']} de {f['n_pre1990']} años anteriores a 1990"),
                            "frase": (f"Temperatura media de {n_es(f['frio'], 2)} °C en {f['anio_frio']}, el más frío de {Y - 9}-{Y}. Entre los {f['n_pre1990']} años anteriores a 1990 de la serie, "
                                      f"{f['mas_calidos']} fueron igual de cálidos o más; el máximo fue {n_es(f['max_pre1990'], 2)} °C en {f['anio_max_pre1990']}."),
                            "cifra": {"mas_calidos": f["mas_calidos"], "anios_previos": f["n_pre1990"], "anio_frio": f["anio_frio"], "anio_cerrado": Y}})
        if G45["n"]:
            r0 = G45["periodo_reciente"][0]
            a, b = G45["d30"]
            dp, up = G45["p30"], G45["u30"]
            out.append({"regla": "G4", "ambito": "nacional", "ent": "pais:es", "fecha_dato": str(fecha), "clave": f"{redondea(a)}-{redondea(b)}-{Y}",
                        "titular": f"El verano de 30 °C pasa de {redondea(a)} a {redondea(b)} días al año",
                        "frase": (f"Mediana de {G45['n']} estaciones de AEMET: de {redondea(a)} días al año con máxima de 30 °C o más en 1961-1990 a {redondea(b)} en {r0}-{Y}. "
                                  f"El primero llega {redondea(dp[0] - dp[1])} días antes y el último {redondea(up[1] - up[0])} después; los días de 35 °C pasan de {n_es(G45['d35'][0])} a {n_es(G45['d35'][1])}."),
                        "cifra": {"d30_antes": redondea(a), "d30_ahora": redondea(b), "d35_antes": redondea(G45["d35"][0], 1), "d35_ahora": redondea(G45["d35"][1], 1),
                                  "primero_dias_antes": redondea(dp[0] - dp[1]), "ultimo_dias_despues": redondea(up[1] - up[0]), "estaciones": G45["n"], "anio_cerrado": Y}})
            a5, b5 = G45["trop"]
            h5a, h5b = G45["hel"]
            out.append({"regla": "G5", "ambito": "nacional", "ent": "pais:es", "fecha_dato": str(fecha), "clave": f"{n_es(a5)}-{n_es(b5)}-{Y}",
                        "titular": f"Las noches de 20 °C o más pasan de {n_es(a5)} a {n_es(b5)} al año y las heladas bajan de {n_es(h5a)} a {n_es(h5b)} días",
                        "frase": (f"Mediana de {G45['n']} estaciones de AEMET: noches con mínima de 20 °C o más, de {n_es(a5)} al año en 1961-1990 a {n_es(b5)} en {r0}-{Y}; "
                                  f"días con mínima de 0 °C o menos, de {n_es(h5a)} a {n_es(h5b)}."),
                        "cifra": {"noches_antes": redondea(a5, 1), "noches_ahora": redondea(b5, 1), "heladas_antes": redondea(h5a, 1), "heladas_ahora": redondea(h5b, 1),
                                  "estaciones": G45["n"], "anio_cerrado": Y}})
            for e, v in G45["estaciones"].items():
                nom = _pcod(ref, e).title()
                out.append({"regla": "G4", "ambito": "estacion", "ent": e, "fecha_dato": str(fecha), "clave": f"{redondea(v['ant']['d30'])}-{redondea(v['rec']['d30'])}-{Y}",
                            "titular": f"{nom}: de {redondea(v['ant']['d30'])} a {redondea(v['rec']['d30'])} días al año de 30 °C o más",
                            "frase": (f"Media de la estación de AEMET de {nom}: {redondea(v['ant']['d30'])} días al año con máxima de 30 °C o más en 1961-1990 ({v['n_ant']} años válidos) y "
                                      f"{redondea(v['rec']['d30'])} en {r0}-{Y} ({v['n_rec']} años válidos); de 35 °C o más, de {n_es(v['ant']['d35'])} a {n_es(v['rec']['d35'])}."),
                            "cifra": {"d30_antes": redondea(v["ant"]["d30"]), "d30_ahora": redondea(v["rec"]["d30"]), "d35_antes": redondea(v["ant"]["d35"], 1),
                                      "d35_ahora": redondea(v["rec"]["d35"], 1), "anio_cerrado": Y}})
                out.append({"regla": "G5", "ambito": "estacion", "ent": e, "fecha_dato": str(fecha), "clave": f"{n_es(v['ant']['trop'])}-{n_es(v['rec']['trop'])}-{Y}",
                            "titular": f"{nom}: de {n_es(v['ant']['trop'])} a {n_es(v['rec']['trop'])} noches de 20 °C o más al año",
                            "frase": (f"Media de la estación de AEMET de {nom}: {n_es(v['ant']['trop'])} noches al año con mínima de 20 °C o más en 1961-1990 y {n_es(v['rec']['trop'])} en {r0}-{Y}; "
                                      f"días con mínima de 0 °C o menos, de {n_es(v['ant']['hel'])} a {n_es(v['rec']['hel'])}."),
                            "cifra": {"noches_antes": redondea(v["ant"]["trop"], 1), "noches_ahora": redondea(v["rec"]["trop"], 1),
                                      "heladas_antes": redondea(v["ant"]["hel"], 1), "heladas_ahora": redondea(v["rec"]["hel"], 1), "anio_cerrado": Y}})
    for p in out:
        p["limites"] = list(LIMITES)
        p["serie_txt"] = SERIE_TXT
    return out
