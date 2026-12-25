#!/usr/bin/env python3
"""«El año del clima»: anuario de un año natural, nacional y provincia a provincia (/anuario-<año>/).

Solo usa lo que ya está en el repositorio (nada de APIs ni claves):
  · archivo/aemet_diario/<ide>.csv.gz   diarios validados de AEMET de las estaciones con serie larga
  · archivo/balance/obs/<año>-<mes>.json observación horaria de los últimos días (solo temperatura), la misma
                                         que usa el balance del mes, para llegar hasta ayer
  · docs/tu-capital/<slug>.json         media anual, estimación de cierre y puesto: la misma cifra de «Tu capital»
  · docs/records-anio/<año>.json        extremos de toda la red por provincia: los mismos de /records/
Escribe docs/anuario/<año>.json (nacional + 52 provincias, con titulares y notas), <año>.csv e indice.json.

Mientras el año no ha terminado, cada cifra se compara con los mismos días de los demás años, y se dice.
Del 1 al 31 de enero calcula el año anterior; después lo deja cerrado.

Versión 1.0.0 · 25-12-2026.
Uso: python scripts/anuario.py [--anio 2026]     Variable: ANUARIO_HOY=AAAA-MM-DD (ensayos)
Licencia de los datos publicados: CC BY 4.0 (la información de partida es de AEMET).
"""
from __future__ import annotations
import argparse, csv, gzip, io, json, os, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from balance_mensual import ARCH, DOCS, ESTACIONES, PROVINCIA, SIN_SERIE, NORMAL, Historia  # noqa: E402

VERSION = "1.0.0"
DIARIO = ARCH / "aemet_diario"
OBS = ARCH / "balance" / "obs"
SALIDA = DOCS / "anuario"
PAGES = "https://davidbebow.github.io/temperaturas-mar-espana/anuario/"
FUENTE = "AEMET (valores diarios y mensuales de cada estación) · cálculo propio de calentamientoglobal.es"
HOY = date.fromisoformat(os.environ["ANUARIO_HOY"]) if os.environ.get("ANUARIO_HOY") else datetime.now(timezone.utc).date()
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
COB = 0.95            # parte de los días de la ventana con dato para que un año cuente
MIN_PREVIOS = 30      # años previos para hablar de récord de un día del calendario
MARGEN = 0.2          # un récord de media exige superar en 0,2 °C (regla del balance)
REF_ANTIGUA = (1961, 1990)
SLUG = {"01": "alava", "02": "albacete", "03": "alicante", "04": "almeria", "05": "avila", "06": "badajoz", "07": "baleares",
        "08": "barcelona", "09": "burgos", "10": "caceres", "11": "cadiz", "12": "castellon", "13": "ciudad-real", "14": "cordoba",
        "15": "a-coruna", "16": "cuenca", "17": "girona", "18": "granada", "19": "guadalajara", "20": "gipuzkoa", "21": "huelva",
        "22": "huesca", "23": "jaen", "24": "leon", "25": "lleida", "26": "la-rioja", "27": "lugo", "28": "madrid", "29": "malaga",
        "30": "murcia", "31": "navarra", "32": "ourense", "33": "asturias", "34": "palencia", "35": "las-palmas", "36": "pontevedra",
        "37": "salamanca", "38": "santa-cruz-de-tenerife", "39": "cantabria", "40": "segovia", "41": "sevilla", "42": "soria",
        "43": "tarragona", "44": "teruel", "45": "toledo", "46": "valencia", "47": "valladolid", "48": "bizkaia", "49": "zamora",
        "50": "zaragoza", "51": "ceuta", "52": "melilla"}
SLUG_RECORDS = {"07": "illes-balears"}      # /records/ usa otro slug para Baleares
NOMBRE = dict(PROVINCIA); NOMBRE["07"] = "Baleares"
CAPITAL_SIN_SERIE = {"19": "Guadalajara", "33": "Oviedo", "34": "Palencia", "39": "Santander", "51": "Ceuta"}

# ---------------------------------------------------------------------------- utilidades
def r1(v):
    if v is None: return None
    s = 1 if v >= 0 else -1
    return s * int(abs(v) * 10 + 0.5 + 1e-9) / 10
def f1(v, signo=False):
    if v is None: return "—"
    v = r1(v); t = f"{abs(v):.1f}".replace(".", ",")
    if v < 0: return "−" + t
    return ("+" if signo and v > 0 else "") + t
def miles(n):
    return f"{int(round(n)):,}".replace(",", ".") if abs(n) >= 10000 or abs(n) >= 1000 else str(int(round(n)))
def ent(v):
    """Entero si lo es; si no, una décima con coma."""
    return miles(v) if abs(v) >= 10 or abs(v - round(v)) < 0.05 else f1(v)
def num(s):
    try: return float(s) if s not in (None, "") else None
    except ValueError: return None
def fecha_txt(iso, anio=False):
    d = date.fromisoformat(iso); return f"{d.day} de {MESES[d.month-1]}" + (f" de {d.year}" if anio else "")
def media(xs):
    xs = [x for x in xs if x is not None]; return sum(xs) / len(xs) if xs else None
def mediana(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs: return None
    n = len(xs); return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
def cuantil(xs, q):
    xs = sorted(xs); pos = (len(xs) - 1) * q; lo = int(pos); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)
def ordinal(n, fem=False): return f"{n}.{'ª' if fem else 'º'}"
def lista_y(xs):
    xs = list(xs)
    if not xs: return ""
    if len(xs) == 1: return xs[0]
    ult = xs[-1]; y = "e" if ult.lower().startswith(("i", "hi")) and not ult.lower().startswith("hie") else "y"
    return ", ".join(xs[:-1]) + f" {y} " + ult
def n_txt(n, uno, varios, ninguno=None):
    if n == 0 and ninguno: return ninguno
    return f"{'un' if uno.split()[0] not in ('noche', 'capital', 'helada') else 'una'} {uno}" if n == 1 else f"{miles(n)} {varios}"
def leer_json(p, defecto=None):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return defecto

def leer(ide):
    """{(año, mes, día): [tmax, tmin, prec, fuente]}"""
    p = DIARIO / f"{ide}.csv.gz"; out = {}
    if not p.exists(): return out
    for r in csv.DictReader(io.TextIOWrapper(gzip.open(p), encoding="utf-8")):
        f = r["fecha"]; out[(int(f[:4]), int(f[5:7]), int(f[8:10]))] = [num(r.get("tmax")), num(r.get("tmin")), num(r.get("prec")), "v"]
    return out

def completar_con_observacion(serie, ide, anio):
    """Los últimos días, que AEMET aún no ha validado, salen de la observación horaria (solo temperatura)."""
    n = 0
    for m in range(1, 13):
        o = ((leer_json(OBS / f"{anio}-{m:02d}.json", {}) or {}).get("estaciones") or {}).get(ide) or {}
        for f, v in o.items():
            k = (int(f[:4]), int(f[5:7]), int(f[8:10]))
            if k[0] != anio or v.get("tx") is None or v.get("tn") is None: continue
            act = serie.get(k)
            if act and act[0] is not None and act[1] is not None: continue
            serie[k] = [v["tx"], v["tn"], act[2] if act else None, "o"]; n += 1
    return n

DOY = {}
_d = date(2001, 1, 1)
while _d.year == 2001:
    DOY[(_d.month, _d.day)] = _d.timetuple().tm_yday; _d += timedelta(days=1)
DOY[(2, 29)] = 59

def por_anio(serie):
    a = {}
    for (y, m, d), v in serie.items(): a.setdefault(y, {})[(m, d)] = v
    return a

CONTADORES = {
    "d30": lambda tx, tn: tx >= 30, "d35": lambda tx, tn: tx >= 35, "d40": lambda tx, tn: tx >= 40,
    "trop": lambda tx, tn: tn >= 20, "torridas": lambda tx, tn: tn >= 25, "heladas": lambda tx, tn: tn <= 0,
}

# ---------------------------------------------------------------------------- una estación
def analizar(ide, anio, hist, con_obs=True):
    serie = leer(ide)
    n_obs = completar_con_observacion(serie, ide, anio) if con_obs else 0
    A = por_anio(serie); act = A.get(anio) or {}
    dias_t = sorted(k for k, v in act.items() if v[0] is not None and v[1] is not None)
    if len(dias_t) < 200: return None
    ultimo = dias_t[-1]
    ventana = [k for k in DOY if k <= ultimo and k != (2, 29)]; nvent = len(ventana)
    completo = ultimo == (12, 31)
    def iso(k): return f"{anio}-{k[0]:02d}-{k[1]:02d}"
    out = {"hasta": iso(ultimo), "dias": len(dias_t), "dias_observacion": n_obs, "completo": completo, "inicio": min(A), "anios": len(A)}
    validos = {y: [dd[k] for k in ventana if k in dd and dd[k][0] is not None and dd[k][1] is not None] for y, dd in A.items()}
    validos = {y: v for y, v in validos.items() if len(v) >= COB * nvent}
    # ---- temperatura media de los mismos días, frente a 1991-2020 y a toda la serie
    if anio in validos:
        tm = {y: sum((a + b) / 2 for a, b, *_ in v) / len(v) for y, v in validos.items()}
        nor = [tm[y] for y in range(NORMAL[0], NORMAL[1] + 1) if y in tm]
        if len(nor) >= 24:
            prev = {y: r1(v) for y, v in tm.items() if y < anio}; t = r1(tm[anio]); nrm = r1(sum(nor) / len(nor))
            mejor = max(prev.values()); amejor = max(prev, key=lambda y: (prev[y], y))
            out["temperatura"] = {"tm": t, "normal": nrm, "anomalia": r1(t - nrm), "puesto": sum(1 for v in prev.values() if v > t) + 1,
                                  "de": len(prev) + 1, "estado": "record" if t >= mejor + MARGEN - 1e-9 else ("empate" if abs(t - mejor) < MARGEN - 1e-9 else None),
                                  "mas_calido_previo": {"anio": amejor, "tm": mejor}, "fuente": "mismos días"}
    # ---- contadores frente a los mismos días de 1991-2020 y puesto en la serie
    cont = {}
    for cid, f in CONTADORES.items():
        por = {y: sum(1 for a, b, *_ in v if f(a, b)) for y, v in validos.items()}
        if anio not in por: continue
        normal = media([por[y] for y in range(NORMAL[0], NORMAL[1] + 1) if y in por])
        prev = {y: v for y, v in por.items() if y < anio}
        cont[cid] = {"n": por[anio], "normal": r1(normal) if normal is not None else None,
                     "puesto_mas": sum(1 for v in prev.values() if v > por[anio]) + 1, "empatados": sum(1 for v in prev.values() if v == por[anio]),
                     "de": len(prev) + 1, "max_previo": max(prev.values()) if prev else None,
                     "anio_max_previo": max(prev, key=lambda y: (prev[y], y)) if prev else None}
    out["contadores"] = cont
    # ---- extremos del año en la estación y récords absolutos
    tx = [(v[0], k) for k, v in act.items() if v[0] is not None]; tn = [(v[1], k) for k, v in act.items() if v[1] is not None]
    mx, mn, nc = max(tx), min(tn), max(tn)
    ptx = [(v[0], y, k) for y, dd in A.items() if y < anio for k, v in dd.items() if v[0] is not None]
    ptn = [(v[1], y, k) for y, dd in A.items() if y < anio for k, v in dd.items() if v[1] is not None]
    pmx, pmn, pnc = max(ptx), min(ptn), max(ptn)
    def pf(t): return f"{t[1]}-{t[2][0]:02d}-{t[2][1]:02d}"
    out["extremos"] = {
        "tmax": {"v": mx[0], "fecha": iso(mx[1]), "record_absoluto": mx[0] > pmx[0], "previo": pmx[0], "previo_fecha": pf(pmx)},
        "tmin": {"v": mn[0], "fecha": iso(mn[1]), "record_absoluto": mn[0] < pmn[0], "previo": pmn[0], "previo_fecha": pf(pmn)},
        "noche_calida": {"v": nc[0], "fecha": iso(nc[1]), "record_absoluto": nc[0] > pnc[0], "previo": pnc[0], "previo_fecha": pf(pnc)},
    }
    # ---- récords de cada día del calendario
    rc = rf = rnc = ev = 0
    for k in dias_t:
        px = [A[y][k][0] for y in A if y < anio and k in A[y] and A[y][k][0] is not None]
        pn = [A[y][k][1] for y in A if y < anio and k in A[y] and A[y][k][1] is not None]
        if len(px) < MIN_PREVIOS or len(pn) < MIN_PREVIOS: continue
        ev += 1; v = act[k]
        rc += v[0] > max(px); rf += v[1] < min(pn); rnc += v[1] > max(pn)
    out["records_dia"] = {"calor": rc, "frio": rf, "noche_calida": rnc, "dias_evaluados": ev, "esperados_por_azar": r1(ev / len(A))}
    # ---- días anormalmente cálidos para 1961-1990: por encima del percentil 90 de ±7 días
    ref = {}
    for y in range(REF_ANTIGUA[0], REF_ANTIGUA[1] + 1):
        for k, v in (A.get(y) or {}).items():
            if v[0] is not None: ref.setdefault(DOY[k], []).append(v[0])
    if sum(len(x) for x in ref.values()) >= 20 * 365:
        cal = fri = n = 0
        for k in dias_t:
            d0 = DOY[k]; vx = []
            for dd in range(d0 - 7, d0 + 8): vx.extend(ref.get((dd - 1) % 365 + 1, []))
            if len(vx) < 300: continue
            n += 1; cal += act[k][0] > cuantil(vx, 0.9); fri += act[k][0] < cuantil(vx, 0.1)
        if n >= 200: out["dias_raros"] = {"n": n, "pct_calidos": round(100 * cal / n), "pct_frios": round(100 * fri / n)}
    # ---- lluvia (solo días validados): total, días de lluvia, día más lluvioso, racha seca
    dias_p = sorted(k for k, v in act.items() if v[2] is not None)
    if dias_p:
        ult_p = dias_p[-1]; vp = [k for k in DOY if k <= ult_p and k != (2, 29)]
        def lluvia(dd):
            vals = [dd[k][2] for k in vp if k in dd and dd[k][2] is not None]
            return (sum(vals), sum(1 for v in vals if v >= 1.0)) if len(vals) >= 0.97 * len(vp) else None
        ll = {y: lluvia(dd) for y, dd in A.items()}; ll = {y: v for y, v in ll.items() if v}
        norm = [ll[y] for y in range(NORMAL[0], NORMAL[1] + 1) if y in ll]
        if anio in ll and len(norm) >= 24:
            nmm = media([x[0] for x in norm]); prev = {y: v[0] for y, v in ll.items() if y < anio}
            mxp = max((v[2], k) for k, v in act.items() if v[2] is not None)
            mejor = (0, None, None); n = 0; ini = None; d0 = date(anio, 1, 1); fin = date(anio, ult_p[0], ult_p[1])
            while d0 <= fin:
                v = act.get((d0.month, d0.day))
                if v is not None and v[2] is not None and v[2] < 1.0:
                    if n == 0: ini = d0
                    n += 1
                    if n > mejor[0]: mejor = (n, ini, d0)
                else: n = 0
                d0 += timedelta(days=1)
            out["lluvia"] = {"hasta": iso(ult_p), "completa": ult_p == (12, 31), "mm": r1(ll[anio][0]), "normal_mm": r1(nmm),
                             "pct": round(100 * ll[anio][0] / nmm) if nmm else None, "dias_lluvia": ll[anio][1],
                             "dias_lluvia_normal": r1(media([x[1] for x in norm])),
                             "puesto_seco": sum(1 for v in prev.values() if v < ll[anio][0]) + 1,
                             "puesto_humedo": sum(1 for v in prev.values() if v > ll[anio][0]) + 1, "de": len(prev) + 1,
                             "dia_max": {"mm": mxp[0], "fecha": iso(mxp[1])},
                             "racha_seca": {"dias": mejor[0], "desde": mejor[1].isoformat() if mejor[1] else None, "hasta": mejor[2].isoformat() if mejor[2] else None}}
    # ---- el año mes a mes (misma historia y mismas reglas que el balance mensual)
    meses = []
    for m in range(1, 13):
        cur = hist.mensual(ide, anio, m) if ide in hist.diarios else None
        if not cur: meses.append(None); continue
        pas = {y: hist.mensual(ide, y, m) for y in range(min(A), anio)}
        pas = {y: r1(v["tm"]) for y, v in pas.items() if v}
        nor = [pas[y] for y in range(NORMAL[0], NORMAL[1] + 1) if y in pas]
        if len(nor) < 24: meses.append(None); continue
        nrm = r1(sum(nor) / len(nor)); tm = r1(cur["tm"]); mejor = max(pas.values()); peor = min(pas.values())
        est = "record" if tm >= mejor + MARGEN - 1e-9 else ("empate" if abs(tm - mejor) < MARGEN - 1e-9 else ("record_frio" if tm <= peor - MARGEN + 1e-9 else None))
        meses.append({"mes": m, "tm": tm, "normal": nrm, "anomalia": r1(tm - nrm), "puesto": sum(1 for v in pas.values() if v > tm) + 1, "de": len(pas) + 1, "estado": est})
    out["meses"] = meses
    return out

# ---------------------------------------------------------------------------- «Tu capital» manda en la media del año
def de_tu_capital(slug, anio, propio):
    """La media del año con la cifra de «Tu capital» si la tiene (año cerrado o año en curso); si no, la propia."""
    t = leer_json(DOCS / "tu-capital" / f"{slug}.json")
    if not t: return propio
    fila = next((s for s in t.get("serie", []) if s.get("anio") == anio and s.get("tm") is not None), None)
    prev = [s for s in t.get("serie", []) if s.get("anio") < anio and s.get("tm") is not None]
    if fila and prev:
        mejor = max(prev, key=lambda s: (s["tm"], s["anio"]))
        return {"tm": fila["tm"], "normal": t.get("normal_tm"), "anomalia": fila.get("anomalia"),
                "puesto": sum(1 for s in prev if s["tm"] > fila["tm"]) + 1, "de": len(prev) + 1,
                "estado": "record" if fila["tm"] >= mejor["tm"] + MARGEN - 1e-9 else ("empate" if abs(fila["tm"] - mejor["tm"]) < MARGEN - 1e-9 else None),
                "mas_calido_previo": {"anio": mejor["anio"], "tm": mejor["tm"]}, "fuente": "tu-capital, año cerrado", "inicio": t.get("inicio")}
    e = t.get("en_curso") or {}
    if e.get("anio") == anio and e.get("anomalia") is not None:
        mc = t.get("mas_calido") or {}
        return {"tm": None, "normal": t.get("normal_tm"), "anomalia": e["anomalia"], "estimacion_tm": e.get("estimacion_tm"),
                "puesto": e.get("puesto_si_acaba_asi"), "de": (t.get("anios_validos") or 0) + 1,
                "estado": "record" if e.get("seria_record") else ("primero" if e.get("puesto_si_acaba_asi") == 1 else None),
                "mas_calido_previo": {"anio": mc.get("anio"), "tm": mc.get("tm")}, "fuente": "tu-capital, estimación", "hasta": e.get("hasta"),
                "inicio": t.get("inicio")}
    return propio

# ---------------------------------------------------------------------------- textos
def nom_mes(m): return MESES[m - 1]

def textos_provincia(p, anio, cerrado):
    c = p.get("capital"); red = p.get("red") or {}; ciudad = p["ciudad"]; prov = p["nombre"]
    rr = {r["id"]: r for r in red.get("records", [])}
    def red_frase():
        a, b = rr.get("tmax"), rr.get("tmin")
        if not a or not b: return ""
        return f"En el conjunto de la provincia, la máxima del año fue de {a['texto']} °C en {a['nombre']} ({a['fecha_texto']}) y la mínima, de {b['texto']} °C en {b['nombre']} ({b['fecha_texto']})."
    if not c:
        a, b = rr.get("tmax"), rr.get("tmin")
        tit = f"{a['texto']} °C de máxima y {b['texto']} °C de mínima: los extremos de {anio} en {prov}" if a and b else f"El año del clima en {prov}"
        entr = f"{ciudad} no tiene una estación con serie larga para comparar {anio} con su historia. Estos son los extremos medidos en {'la estación' if red.get('estaciones') == 1 else 'las ' + str(red.get('estaciones') or '') + ' estaciones'} de la provincia."
        return {"titular": tit, "entradilla": entr, "frases": {}, "nota": entr + " " + red_frase()}
    t = c.get("temperatura") or {}; k = c["contadores"]; ini = c["inicio"]; hasta = fecha_txt(c["hasta"])
    pref = "" if cerrado else f"Hasta el {hasta}, "
    mrec = [m for m in c["meses"] if m and m["estado"] == "record"]
    def cont_rec(cid, minimo): return cid in k and k[cid]["n"] >= minimo and k[cid]["puesto_mas"] == 1 and k[cid]["empatados"] == 0
    an = t.get("anomalia")
    # titular: el hecho más fuerte
    if t.get("estado") == "record":
        tit = f"{anio}, el año más cálido en {ciudad} desde que hay datos" if cerrado else f"{anio} es ya el año más cálido de {ciudad} desde que hay datos"
    elif cont_rec("d35", 10): tit = f"{k['d35']['n']} días de 35 °C o más en {ciudad}, el máximo desde que hay datos"
    elif cont_rec("trop", 10): tit = f"{k['trop']['n']} noches tropicales en {ciudad}, el máximo desde que hay datos"
    elif t.get("estado") == "primero": tit = f"{ciudad} va camino de su año más cálido"
    elif t.get("estado") == "empate": tit = f"{anio} iguala al año más cálido de {ciudad}"
    elif len(mrec) >= 2: tit = f"{ {2: 'Dos', 3: 'Tres', 4: 'Cuatro', 5: 'Cinco', 6: 'Seis'}.get(len(mrec), len(mrec)) } meses de récord en {ciudad} en {anio}"
    elif cont_rec("d30", 20): tit = f"{k['d30']['n']} días de 30 °C o más en {ciudad}, el máximo desde que hay datos"
    elif an is not None and an > 0: tit = f"{anio} fue {f1(an)} °C más cálido de lo normal en {ciudad}" if cerrado else f"{anio} va {f1(an)} °C por encima de lo normal en {ciudad}"
    elif an is not None and an < 0: tit = f"{anio} fue {f1(-an)} °C más frío de lo normal en {ciudad}" if cerrado else f"{anio} va {f1(-an)} °C por debajo de lo normal en {ciudad}"
    else: tit = f"El año del clima en {ciudad}"
    # entradilla
    fr = []
    if an is not None:
        if t.get("estado") == "record":
            mc = t.get("mas_calido_previo") or {}
            fr.append(f"La temperatura media {'ha sido' if cerrado else 'va'} {f1(an)} °C por encima de lo normal (1991-2020)" + (f"; el récord anterior era de {mc['anio']}" if mc.get("anio") else "") + ".")
        elif t.get("puesto") and t["puesto"] <= 5 and an > 0:
            fr.append(f"{'Ha sido' if cerrado else 'Va camino de ser'} el {ordinal(t['puesto'])} año más cálido de su serie, {f1(an)} °C por encima de lo normal." if t["puesto"] > 1 else f"La temperatura media {'ha sido' if cerrado else 'va'} {f1(an)} °C por encima de lo normal y {'iguala' if t.get('estado') == 'empate' else 'supera'} a todos los años anteriores{'' if cerrado else ', a falta de cerrar el año'}.")
        else:
            fr.append(f"La temperatura media {'ha sido' if cerrado else 'va'} {f1(abs(an))} °C por {'encima' if an >= 0 else 'debajo'} de lo normal (1991-2020).")
    cid_tit = next((cid for cid, pal in (("d35", " días de 35"), ("trop", " noches tropicales"), ("d30", " días de 30")) if cid in k and tit.startswith(str(k[cid]["n"]) + pal)), None)
    if cid_tit and k[cid_tit]["normal"] is not None:
        fr.insert(0, f"Lo normal son {ent(k[cid_tit]['normal'])} {'noches' if cid_tit == 'trop' else 'días'}.")
    if cid_tit != "d35" and "d35" in k and k["d35"]["n"] >= 5 and k["d35"]["normal"] is not None:
        fr.append(f"Hubo {k['d35']['n']} días de 35 °C o más; lo normal son {ent(k['d35']['normal'])}.")
    if c.get("tipo") == "referencia":
        fr.append(f"Los datos son del {p['estacion']}, la serie larga más cercana a la capital." if p["estacion"].startswith(("aeropuerto", "Observatorio")) else f"Los datos son de {p['estacion']}.")
    if mrec: fr.append(f"{lista_y([nom_mes(m['mes']).capitalize() if i == 0 else nom_mes(m['mes']) for i, m in enumerate(mrec)])} {'fue el mes más cálido' if len(mrec) == 1 else 'fueron los más cálidos'} de su serie.")
    entr = " ".join(fr[:4])
    # frases de los capítulos
    frases = {}
    mm = [m for m in c["meses"] if m]
    if mm:
        cal = sum(1 for m in mm if m["anomalia"] > 0)
        frases["meses"] = (f"{ {2: 'Dos', 3: 'Tres', 4: 'Cuatro', 5: 'Cinco', 6: 'Seis'}.get(len(mrec), len(mrec)) } meses de récord" if len(mrec) >= 2 else (f"{nom_mes(mrec[0]['mes']).capitalize()} fue el más cálido de su serie" if mrec else
                           ("Ni un solo mes por debajo de lo normal" if cal == len(mm) else f"{cal} de {len(mm)} meses, más cálidos de lo normal")))
    rd = c["records_dia"]
    if rd["dias_evaluados"] >= 200:
        frases["records"] = f"{n_txt(rd['calor'], 'día de récord de calor', 'días de récord de calor', 'Ningún día de récord de calor')} y {n_txt(rd['frio'], 'de frío', 'de frío', 'ninguno de frío') if rd['frio'] != 1 else 'uno de frío'}"
        frases["records"] = frases["records"][0].upper() + frases["records"][1:]
    ll = c.get("lluvia")
    if ll and ll["pct"] is not None:
        pct = ll["pct"]
        base = (f"Un año seco: {pct} % de la lluvia normal" if pct < 75 else "Algo menos de lluvia de lo normal" if pct < 90 else
                "Un año corriente de lluvia" if pct <= 110 else "Algo más de lluvia de lo normal" if pct <= 130 else f"Un año lluvioso: {pct} % de lo normal")
        frases["lluvia"] = base + (f", y {ll['racha_seca']['dias']} días seguidos sin llover" if ll["racha_seca"]["dias"] >= 45 and pct <= 110 else "")
    # nota para la prensa
    n = [f"{pref}{'la' if pref else 'La'} estación de AEMET en {p['estacion']} registra en {anio} una temperatura media {f1(abs(an))} °C por {'encima' if an >= 0 else 'debajo'} de lo normal (1991-2020)."] if an is not None else []
    if t.get("estado") == "record": n.append(f"Es el año más cálido desde que hay datos en la estación ({ini}).")
    elif t.get("puesto"): n.append(f"Ocupa el {ordinal(t['puesto'])} puesto entre los más cálidos de {t.get('de', c['anios'])} años.")
    cs = []
    for cid, txt in (("d35", "días de 35 °C o más"), ("d40", "días de 40 °C o más"), ("trop", "noches tropicales")):
        if cid in k and k[cid]["n"] > 0 and k[cid]["normal"] is not None: cs.append(f"{k[cid]['n']} {txt} (lo normal: {ent(k[cid]['normal'])})")
    if cs: n.append("Se han contado " + lista_y(cs) + ".")
    if "heladas" in k and (k["heladas"]["normal"] or 0) >= 5: n.append(f"Heló {k['heladas']['n']} días; lo normal son {ent(k['heladas']['normal'])}.")
    if rd["dias_evaluados"] >= 200: n.append(f"{rd['calor']} días tuvieron la máxima más alta de su fecha y {'ninguno' if rd['frio'] == 0 else ('uno' if rd['frio'] == 1 else rd['frio'])}, la mínima más baja.")
    if ll and ll["pct"] is not None: n.append(f"La lluvia, {f1(ll['mm'])} l/m² hasta el {fecha_txt(ll['hasta'])}, es el {ll['pct']} % de lo normal a esa fecha.")
    rf = red_frase()
    if rf: n.append(rf)
    n.append("Fuente: AEMET; cálculo de calentamientoglobal.es." + ("" if cerrado else " Datos provisionales: el año no ha cerrado."))
    return {"titular": tit, "entradilla": entr, "frases": frases, "nota": " ".join(n)}

# ---------------------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anio", type=int, default=HOY.year - 1 if HOY.month == 1 else HOY.year)
    ap.add_argument("--salida", default=str(SALIDA)); a = ap.parse_args(); anio = a.anio
    salida = Path(a.salida); salida.mkdir(parents=True, exist_ok=True)
    if HOY.year > anio and HOY.month > 1:
        previo = leer_json(salida / f"{anio}.json")
        if previo and previo.get("estado") == "cerrado": print(f"{anio} ya está cerrado: nada que hacer"); return
    hist = Historia()
    rec = leer_json(DOCS / "records-anio" / f"{anio}.json", {}) or {}
    rec_prov = rec.get("provincias") or {}
    provs = {}; caps = {}
    for cod in sorted(PROVINCIA):
        slug = SLUG[cod]; red = rec_prov.get(SLUG_RECORDS.get(cod, slug)) or {}
        p = {"cod": cod, "slug": slug, "nombre": NOMBRE[cod], "slug_records": SLUG_RECORDS.get(cod, slug),
             "red": {"estaciones": red.get("estaciones"), "records": red.get("records") or []}}
        if cod in ESTACIONES:
            ide, ciudad, estacion, tipo = ESTACIONES[cod]
            c = analizar(ide, anio, hist)
            p.update({"ciudad": ciudad, "estacion": estacion, "indicativo": ide, "tipo": tipo})
            if c:
                c["tipo"] = tipo
                c["temperatura_propia"] = c.get("temperatura")
                c["temperatura"] = de_tu_capital(slug, anio, c.get("temperatura"))
                p["capital"] = c; caps[cod] = c
        else:
            p.update({"ciudad": CAPITAL_SIN_SERIE.get(cod, NOMBRE[cod]), "estacion": None, "sin_serie": SIN_SERIE.get(cod)})
        provs[slug] = p
    # otras estaciones con serie larga, solo para el recuento nacional de récords
    usados = {v[0] for v in ESTACIONES.values()}; extra = []
    for f in sorted(DIARIO.glob("*.csv.gz")):
        ide = f.name.split(".")[0]
        if ide in usados: continue
        try: r = analizar(ide, anio, hist, con_obs=False)
        except Exception as e: print("extra", ide, e, file=sys.stderr); r = None
        if r: extra.append(r)
    C = list(caps.values())
    if len(C) < 30: print(f"Solo {len(C)} capitales con datos de {anio}: todavía no se escribe el anuario"); return
    hastas = sorted(c["hasta"] for c in C); hasta = hastas[len(hastas) // 2]            # la fecha a la que llega la capital típica
    completo = sum(1 for c in C if c["completo"]) >= 0.9 * len(C)
    ll_completa = sum(1 for c in C if (c.get("lluvia") or {}).get("completa")) >= 0.9 * sum(1 for c in C if c.get("lluvia"))
    cerrado = completo and ll_completa and HOY >= date(anio + 1, 1, 15)
    estado = "cerrado" if cerrado else ("año completo, en validación" if completo else "provisional")
    for p in provs.values(): p.update(textos_provincia(p, anio, completo))
    # ---- nacional
    T = [(p, p["capital"]["temperatura"]) for p in provs.values() if p.get("capital") and p["capital"].get("temperatura") and p["capital"]["temperatura"].get("anomalia") is not None]
    an = [t["anomalia"] for _, t in T]
    n_rec = sum(1 for _, t in T if t.get("estado") == "record"); n_uno = sum(1 for _, t in T if t.get("puesto") == 1)
    n_calidas = sum(1 for x in an if x > 0)
    lista_caps = sorted(({"slug": p["slug"], "ciudad": p["ciudad"], "anomalia": t["anomalia"], "puesto": t.get("puesto"), "estado": t.get("estado")} for p, t in T),
                        key=lambda x: (-x["anomalia"], x["ciudad"]))
    def suma(cid):
        v = [c["contadores"][cid] for c in C if cid in c["contadores"] and c["contadores"][cid]["normal"] is not None]
        return {"n": sum(x["n"] for x in v), "normal": round(sum(x["normal"] for x in v)), "capitales": len(v),
                "record_en": sum(1 for x in v if x["puesto_mas"] == 1 and x["empatados"] == 0 and x["n"] > 0)}
    cont = {cid: suma(cid) for cid in CONTADORES}
    rc = sum(c["records_dia"]["calor"] for c in C); rf = sum(c["records_dia"]["frio"] for c in C)
    azar = round(sum(c["records_dia"]["esperados_por_azar"] for c in C))
    todas = C + extra
    raros = [c["dias_raros"] for c in C if "dias_raros" in c]
    meses = []
    for m in range(12):
        v = [c["meses"][m] for c in C if c["meses"][m]]
        meses.append({"mes": m + 1, "anomalia": r1(sum(x["anomalia"] for x in v) / len(v)), "capitales": len(v), "calidas": sum(1 for x in v if x["anomalia"] > 0),
                      "records": sum(1 for x in v if x["estado"] == "record"), "records_frio": sum(1 for x in v if x["estado"] == "record_frio")} if len(v) >= 30 else None)
    LL = [(p, p["capital"]["lluvia"]) for p in provs.values() if p.get("capital") and p["capital"].get("lluvia") and p["capital"]["lluvia"]["pct"] is not None]
    ll_orden = sorted(LL, key=lambda x: x[1]["pct"])
    def ll_item(x): return {"slug": x[0]["slug"], "ciudad": x[0]["ciudad"], "pct": x[1]["pct"], "mm": x[1]["mm"], "puesto_seco": x[1]["puesto_seco"], "puesto_humedo": x[1]["puesto_humedo"], "de": x[1]["de"]}
    ll_hasta = sorted(l["hasta"] for _, l in LL)[len(LL) // 2] if LL else None
    noches_rec = [{"ciudad": p["ciudad"], "v": p["capital"]["extremos"]["noche_calida"]["v"], "fecha": p["capital"]["extremos"]["noche_calida"]["fecha"]}
                  for p in provs.values() if p.get("capital") and p["capital"]["extremos"]["noche_calida"]["record_absoluto"]]
    max_rec = [{"ciudad": p["ciudad"], "estacion": p["estacion"], "v": p["capital"]["extremos"]["tmax"]["v"], "fecha": p["capital"]["extremos"]["tmax"]["fecha"]}
               for p in provs.values() if p.get("capital") and p["capital"]["extremos"]["tmax"]["record_absoluto"]]
    N = len(T); ratio = round(rc / rf) if rf else None
    mm = [m for m in meses if m]
    pref = "" if completo else f"Hasta el {fecha_txt(hasta)}, "
    if completo: tit = f"{anio} fue el año más cálido en {n_uno} de {N} capitales" if n_uno >= N / 3 else f"{anio} fue {f1(media(an))} °C más cálido de lo normal en las capitales"
    else: tit = f"{anio}, camino de ser el año más cálido en {n_uno} de {N} capitales" if n_uno >= N / 3 else f"{anio} va {f1(media(an))} °C por encima de lo normal en las capitales"
    e = []
    if n_rec and not completo: e.append(f"En {n_rec} de ellas el récord ya es seguro, pase lo que pase en los días que quedan.")
    elif n_rec and n_rec != n_uno: e.append(f"En {n_rec} el récord supera con claridad al anterior; en el resto es un empate técnico.")
    e.append("Ninguna capital ha quedado por debajo de lo normal." if n_calidas == N else f"{n_calidas} de {N} capitales han quedado por encima de lo normal.")
    med_ll = mediana([l["pct"] for _, l in LL]) if LL else None
    frases = {
        "meses": "Ni un solo mes por debajo de lo normal" if all(m["anomalia"] > 0 for m in mm) else f"{sum(1 for m in mm if m['anomalia'] > 0)} de {len(mm)} meses, más cálidos de lo normal",
        "records": f"{ratio} récords de calor por cada uno de frío" if ratio and ratio >= 2 else f"{miles(rc)} récords de calor y {miles(rf)} de frío",
        "capitales": "Dónde se ha notado más",
        "lluvia": (("Un año seco" if med_ll < 85 else "Un año corriente de lluvia" if med_ll <= 115 else "Un año lluvioso") +
                   (", muy mal repartida" if 85 <= med_ll <= 115 and ll_orden[-1][1]["pct"] - ll_orden[0][1]["pct"] >= 50 else "")) if med_ll is not None else None,
    }
    top_m = sorted([m for m in mm if m["records"] >= 5], key=lambda m: -m["records"])[:3]
    frase_meses = (lista_y([f"{nom_mes(m['mes']).capitalize() if i == 0 else nom_mes(m['mes'])} {'fue el más cálido de su serie ' if i == 0 else ''}en {m['records']}{' capitales' if i == 0 else ''}" for i, m in enumerate(top_m)]) + ".") if top_m else ""
    nota = [f"{pref}{'las' if pref else 'Las'} {N} capitales de provincia con serie larga de AEMET registran en {anio} una temperatura media {f1(media(an))} °C superior a la normal (1991-2020).",
            f"En {n_uno} es el año más cálido de su serie" + (f" ({n_rec} con el récord ya seguro)." if not completo and n_rec else "."),
            f"Se han contado {miles(rc)} récords diarios de calor y {miles(rf)} de frío en {len(C)} capitales; en un clima estable serían unos {azar} de cada tipo.",
            f"Los días de 35 °C o más suman {miles(cont['d35']['n'])} (lo normal: {miles(cont['d35']['normal'])}) y las heladas, {miles(cont['heladas']['n'])} (lo normal: {miles(cont['heladas']['normal'])}).",
            frase_meses, "Fuente: AEMET; cálculo de calentamientoglobal.es." + ("" if completo else " Datos provisionales: el año no ha cerrado.")]
    nacional = {
        "titular": tit, "entradilla": " ".join(e), "frases": frases, "frase_meses": frase_meses, "nota": " ".join(x for x in nota if x),
        "capitales_con_dato": N, "anomalia_media": r1(media(an)), "primeras": n_uno, "record_seguro": n_rec, "por_encima": n_calidas,
        "capitales": lista_caps, "contadores": cont,
        "records_dia": {"calor": rc, "frio": rf, "ratio": ratio, "esperados_por_azar": azar, "capitales": len(C),
                        "sin_record_de_frio": sum(1 for c in C if c["records_dia"]["frio"] == 0),
                        "todas": {"estaciones": len(todas), "calor": sum(c["records_dia"]["calor"] for c in todas), "frio": sum(c["records_dia"]["frio"] for c in todas)}},
        "dias_raros": {"capitales": len(raros), "pct_calidos": round(media([x["pct_calidos"] for x in raros])), "pct_frios": round(media([x["pct_frios"] for x in raros]))} if len(raros) >= 15 else None,
        "meses": meses, "noches_record_absoluto": sorted(noches_rec, key=lambda x: -x["v"]), "maximas_record_absoluto": max_rec,
        "lluvia": {"capitales": len(LL), "hasta": ll_hasta, "mediana_pct": round(med_ll) if med_ll is not None else None,
                   "mas": [ll_item(x) for x in ll_orden[::-1][:3]], "menos": [ll_item(x) for x in ll_orden[:4]],
                   "anio_mas_seco_en": [x[0]["ciudad"] for x in LL if x[1]["puesto_seco"] == 1], "anio_mas_lluvioso_en": [x[0]["ciudad"] for x in LL if x[1]["puesto_humedo"] == 1]} if LL else None,
        "extremos": [r for r in (rec.get("records") or []) if r.get("id") in ("tmax", "tmin", "lluvia_dia", "racha")],
        "sin_serie": [CAPITAL_SIN_SERIE[c] for c in sorted(CAPITAL_SIN_SERIE)],
    }
    generado = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    doc = {"anio": anio, "version": VERSION, "generado": generado, "estado": estado, "completo": completo, "cerrado": cerrado,
           "hasta": hasta, "hasta_texto": fecha_txt(hasta), "dias_de_observacion": sum(c["dias_observacion"] for c in C),
           "fuente": FUENTE, "licencia": "CC BY 4.0", "red_estaciones": rec.get("estaciones"),
           "metodo": ("Diarios validados de AEMET de una estación con serie larga por provincia; los últimos días, aún sin validar, salen de la observación horaria. "
                      "Mientras el año no cierra, cada cifra se compara con los mismos días de los demás años. Lo normal es la media de 1991-2020. "
                      "Un récord de media exige superar en 0,2 °C al mejor año anterior. Los extremos de cada provincia salen de todas las estaciones de la red de AEMET."),
           "urls": {"json": PAGES + f"{anio}.json", "csv": PAGES + f"{anio}.csv", "pagina": f"https://calentamientoglobal.es/anuario-{anio}/"},
           "nacional": nacional, "provincias": provs}
    json.dump(doc, open(salida / f"{anio}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    with open(salida / f"{anio}.csv", "w", encoding="utf-8", newline="") as fh:
        fh.write(f"# Fuente: AEMET, cálculo de calentamientoglobal.es, CC BY 4.0, https://calentamientoglobal.es/anuario-{anio}/ · estado: {estado} · datos hasta {hasta}\n")
        w = csv.writer(fh)
        w.writerow(["provincia", "ciudad", "estacion", "indicativo", "datos_hasta", "anomalia_c", "puesto_mas_calido", "anios_serie", "dias_35", "dias_35_normal", "dias_40", "noches_tropicales",
                    "noches_tropicales_normal", "heladas", "heladas_normal", "records_dia_calor", "records_dia_frio", "lluvia_l_m2", "lluvia_pct_normal", "tmax_c", "tmax_fecha", "tmin_c", "tmin_fecha"])
        for p in provs.values():
            c = p.get("capital")
            if not c: continue
            t = c.get("temperatura") or {}; k = c["contadores"]; ll = c.get("lluvia") or {}; g = lambda cid, f: (k.get(cid) or {}).get(f)
            w.writerow([p["nombre"], p["ciudad"], p["estacion"], p["indicativo"], c["hasta"], t.get("anomalia"), t.get("puesto"), t.get("de"), g("d35", "n"), g("d35", "normal"), g("d40", "n"),
                        g("trop", "n"), g("trop", "normal"), g("heladas", "n"), g("heladas", "normal"), c["records_dia"]["calor"], c["records_dia"]["frio"], ll.get("mm"), ll.get("pct"),
                        c["extremos"]["tmax"]["v"], c["extremos"]["tmax"]["fecha"], c["extremos"]["tmin"]["v"], c["extremos"]["tmin"]["fecha"]])
    ind = leer_json(salida / "indice.json", {}) or {}
    anios = sorted(set((ind.get("anios") or []) + [anio]))
    json.dump({"anios": anios, "ultimo": max(anios), "generado": generado}, open(salida / "indice.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"Anuario {anio}: {estado} · datos hasta {hasta} · {N} capitales · titular: {tit}")

if __name__ == "__main__":
    main()
