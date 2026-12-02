#!/usr/bin/env python3
"""«Tu provincia»: lo más reciente que sea noticia · 1-12-2026 (chat A, datos).

Hasta hoy, 38 de las 52 provincias enseñaban la misma pieza (cambio entre generaciones, datos hasta el 15-11). Desde ahora cada provincia elige su
titular así:

  1. Reúne todas sus piezas válidas: cierre del mes y de la estación, lo que va de mes y de estación, rachas en curso (sin lluvia, noches tropicales,
     heladas), récords y hallazgos de sus estaciones, las versiones provinciales de las historias del día (lluvia de 7 días, embalses, sequía cálida,
     previsión, mar…), sequía y embalses, y las piezas de generaciones (G4, G5).
  2. Cada pieza dice si ES NOTICIA (`es_noticia`) con reglas fijas, y si no, por qué (`motivo`):
        sequía          solo nivel severo (3) o extremo (4) del Monitor de sequía
        racha en curso  solo si está entre las 3 más largas de su serie PARA ESA FECHA (la racha en curso el mismo día de cada año)
        lo que va de    mes o estación: solo puesto 1 a 3 (por calor, noches, frío, lluvia o sequedad) en ≥ 40 años de serie
        cierre          mes o estación cerrados: siempre (es el balance que esperan los medios), hasta 15 días después del cierre
        embalses        si la reserva se mueve 2 puntos o más en la semana
        lluvia 7 días   60 l/m² o más en la estación que más recoge
        pluviómetros    50 % o menos (o 200 % o más) de lo habitual en lo que va de otoño
        mar             1,5 °C o más sobre lo normal
        previsión       5 °C o más sobre o bajo la normal (lo que ya exige la historia)
        récords y hallazgos de estación: sí, si pasan la regla de rigor («el más…» solo con puesto 1) y no son reanálisis
        generaciones, tendencias, DANAs, temporadas, efemérides, reanálisis: nunca son la noticia del día (van a `contexto` o a `alternativas`)
     Un dato de más de 10 días no titula (`VIDA_NOTICIA`).
  3. Entre las que son noticia gana la de `dato_hasta` más reciente; a igualdad de fecha, la de más rango editorial (`RANGO`). Excepción: el día que
     llega el cierre de mes o de estación, esa pieza titula (es lo que esperan los medios ese día).
  4. Caducidad: una pieza no titula más de 3 días seguidos con la misma cifra; pasa a alternativas y no vuelve hasta que su cifra cambie.
  5. Si ninguna pieza es noticia, titula una pieza de respaldo (generaciones u otra comparación de periodos), con la misma caducidad, de modo que
     rota; `es_noticia: false` y `respaldo: true` lo dicen.

Cada pieza lleva `novedad` ({tipo: nuevo_hoy | actualizado | vigente_desde, desde, texto}). El estado (qué tituló cada día, desde cuándo se ve cada
pieza con su cifra, qué ha caducado) va en mesa_emitidos.json → tres_estantes → tu_provincia, y es idempotente dentro del día (el flujo corre cada 3 h).
Sin red y sin APIs de pago: solo ficheros del repositorio. Sin las dos expresiones prohibidas por la regla de rigor (PROHIBIDO).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesa_redaccion as M  # noqa: E402
import portada_bloques as B  # noqa: E402

VERSION = 2
VIDA_NOTICIA = 10            # días: un dato más viejo no titula
CIERRE_VENTANA = 15          # días después del cierre de mes o estación en que su balance sigue siendo noticia
HUELLA_VIEJO_DIAS = 3         # el titular con el dato de más de 3 días cede el puesto a una pieza de huella que sea noticia
CADUCA_SEGUIDOS = 3          # una pieza con la misma cifra no titula más de 3 días seguidos
MAX_ALTERNATIVAS = 5
HIST_DIAS = 30
FRESCO_DIAS = 7              # «sin nada fresco»: ninguna pieza con dato de menos de 7 días (lista de dónde faltan detectores)
MIN_ANIOS = B.MIN_ANIOS      # 40 años de serie para rankings y rachas
ESTACION_MAX_RETRASO = 20    # una estación cuyo último dato tiene más de 20 días no se usa (serie parada)
LLUVIA_7D_MIN = 60.0
PLUVIO_BAJO, PLUVIO_ALTO = 50.0, 200.0
MAR_MIN = 1.5
PREV_MIN = 5.0
EMBALSE_MIN = 2.0
SEQUIA_MIN_NIVEL = 3
FOCOS_MIN = 25

# rango editorial: desempata cuando dos noticias tienen el mismo dato_hasta
RANGO = {"emergencia": 100, "record": 90, "cierre": 85, "exclusiva": 80, "racha": 72, "mes": 68, "estacion": 66, "marco": 64, "lluvia": 60,
         "sequia": 56, "huella_dia": 78, "huella_30": 70, "embalses": 52, "pluviometros": 48, "mar": 46, "prevision": 44, "focos": 30, "generaciones": 20, "comparacion": 18,
         "efemeride": 10, "reanalisis": 8, "otro": 5}

MESES = M.MESES
ORD_M = {1: "primero", 2: "segundo", 3: "tercero", 4: "cuarto", 5: "quinto", 6: "sexto", 7: "séptimo", 8: "octavo", 9: "noveno", 10: "décimo"}
ORD_F = {1: "primera", 2: "segunda", 3: "tercera", 4: "cuarta", 5: "quinta", 6: "sexta", 7: "séptima", 8: "octava", 9: "novena", 10: "décima"}
ESTACIONES = {12: "invierno", 3: "primavera", 6: "verano", 9: "otoño"}
VARIABLES = {  # idx de la serie (tmax, tmin, prec): (alto, bajo, qué se mide, unidad)
    0: ("más cálido", "más frío", "media de las máximas", "°C"),
    1: ("de noches más cálidas", "de noches más frías", "media de las mínimas", "°C"),
    2: ("más lluvioso", "más seco", "lluvia acumulada", "l/m²"),
}
RACHAS = {
    "seca": (lambda v: None if v[2] is None else v[2] < 1, 10, "días seguidos sin un día de lluvia de 1 l/m²", "agua"),
    "tropical": (lambda v: None if v[1] is None else v[1] >= 20, 4, "noches seguidas con mínima de 20 °C o más", "calor"),
    "helada": (lambda v: None if v[1] is None else v[1] <= 0, 3, "días seguidos de helada (mínima de 0 °C o menos)", "frio"),
}
PROHIBIDO = re.compile(r"hist[óo]ric|sin precedentes", re.I)
REANALISIS = re.compile(r"ERA5|rean[áa]lisis", re.I)
RECORDISH = re.compile(r"r[ée]cord|\bm[áa]s (c[áa]lid|fr[íi]|lluvios|sec|alt|baj)|nunca", re.I)
FECHA_TXT = re.compile(r"hasta (?:el |las [\d:]+ del )?(?:(?:lunes|martes|miércoles|jueves|viernes|sábado|domingo) )?(\d{1,2}) de ("
                       + "|".join(MESES) + r")(?: de (\d{4}))?", re.I)

# tipos de historia de redaccion_prensa.py → (familia de rango, regla)
HISTORIA_TIPO = {
    "exclusiva": "exclusiva", "lluvia_semana": "lluvia", "sequia_calida": "sequia", "otono_pluviometros": "pluviometros", "mar_boyas": "mar",
    "prevision_calor": "prevision", "prevision_frio": "prevision", "embalses": "embalses", "focos_calor": "focos", "lluvia_sequia": "racha",
    "temporada_tropical": "comparacion", "danas_lluvia": "comparacion", "temporada": "comparacion", "torrencial": "comparacion",
    "glaciares": "comparacion", "lluvia_dia": "lluvia", "lluvia_en_curso": "lluvia", "episodio": "emergencia", "aviso": "emergencia",
}


# ----------------------------------------------------------------------------- utilidades
def num_es(x, d=1) -> str:
    s = f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return s.replace("-", "−")


def n1(x) -> str:
    return num_es(x, 1).removesuffix(",0")


def _f(x) -> float | None:
    try:
        return float(str(x).replace("−", "-").replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def primer_num(txt) -> float | None:
    m = re.search(r"[+\-−]?\d[\d.]*(?:,\d+)?", str(txt or ""))
    return _f(m.group(0)) if m else None


def fecha_es(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def dia_mes(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}"


def iso(d) -> str | None:
    return str(d)[:10] if d else None


def _d(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def cifra_hash(*x) -> str:
    return hashlib.sha1(json.dumps(x, ensure_ascii=False, default=str).encode()).hexdigest()[:10]


def nombre_bonito(s: str) -> str:
    peq = {"de", "del", "la", "las", "los", "el", "y", "d'"}
    ps = str(s or "").split()
    return " ".join(w.lower() if (i and w.lower() in peq) else w for i, w in enumerate(ps))


def pieza(**kw) -> dict:
    p = {"clave": None, "origen": None, "tipo": None, "titular": "", "entradilla": "", "dato_hasta": None, "es_noticia": False, "motivo": "",
         "rango": RANGO["otro"], "cifra": None, "cifras": [], "fuente": "", "enlace": None, "contexto": False, "cierre": False}
    p.update(kw)
    if p.get("cifra") is None:
        p["cifra"] = cifra_hash(p["titular"])
    return p


def rigor(p: dict) -> tuple[bool, str]:
    t = f"{p.get('titular', '')} {p.get('entradilla', '')}"
    if PROHIBIDO.search(t):
        return False, "expresión prohibida por la regla de rigor"
    if not p.get("no_record") and REANALISIS.search(t + " " + str(p.get("fuente") or "")) and RECORDISH.search(p.get("titular", "")):
        return False, "reanálisis presentado como récord"
    return True, ""


# ----------------------------------------------------------------------------- estación de referencia de cada provincia
def estaciones_provincia(raiz: Path, hoy: date) -> dict:
    """{cod: (indicativo, etiqueta, nombre de la estación, es_capital, n_años)}: la estación de la capital si tiene ≥ 40 años y dato de los últimos
    20 días; si no, la de serie más larga de la provincia con esas dos condiciones. Las provincias sin ninguna quedan fuera (y se dice)."""
    out = {}
    caps = M.estaciones_capital(raiz, solo_capital=False)
    try:
        m = M.maestro(raiz)
        arch = M.estaciones_archivo(raiz)
    except Exception:  # noqa: BLE001
        m, arch = {"est_prov": {}}, {}
    por_prov: dict[str, list] = {}
    for ind, (_i, nom, nest) in arch.items():
        p = (m.get("est_prov") or {}).get(f"est:{ind}", "")
        por_prov.setdefault(p.split(":")[-1], []).append((ind, nom, nest))

    def apta(ind):
        s = M.serie_diaria(ind, raiz)
        if not s:
            return None
        ult = max(s)
        n = len({d.year for d in s})
        if n < MIN_ANIOS or (hoy - ult).days > ESTACION_MAX_RETRASO:
            return None
        return n

    for cod, _slug, nombre in B.PROVINCIAS:
        c = caps.get(cod)
        if c and (n := apta(c[0])):
            out[cod] = (c[0], c[1], c[2], True, n)
            continue
        mejor = None
        for ind, nom, nest in por_prov.get(cod, []):
            n = apta(ind)
            if n and (mejor is None or n > mejor[4]):
                lugar = nombre_bonito(re.sub(r"\s*\(.*\)\s*$", "", nom))
                mejor = (ind, f"{lugar} ({nombre})", nombre_bonito(nest), False, n)
        if mejor:
            out[cod] = mejor
    return out


# ----------------------------------------------------------------------------- piezas desde la serie diaria de la estación
def _mejor_puesto(analisis: dict) -> tuple[int, str, int, dict] | None:
    """(puesto, sentido 'alto'|'bajo', idx, análisis) más extremo entre máximas, mínimas y lluvia. A igualdad, máximas > mínimas > lluvia y calor > frío."""
    mejor = None
    for idx in (0, 1, 2):
        a = analisis.get(idx)
        if not a:
            continue
        for sentido in ("alto", "bajo"):
            p = a[f"puesto_{sentido}"]
            k = (p, idx, 0 if sentido == "alto" else 1)
            if mejor is None or k < mejor[0]:
                mejor = (k, p, sentido, idx, a)
    return mejor[1:] if mejor else None


def _frase_puesto(p: int, sentido: str, idx: int, a: dict, n: int) -> str:
    adj = VARIABLES[idx][0 if sentido == "alto" else 1]
    if p == 1 and a.get(f"empate_{sentido}"):
        rec = a["alto" if sentido == "alto" else "bajo"]
        return f"empata con {rec[1]} como el {adj} en {n} años de serie de AEMET"
    if p == 1:
        return f"el {adj} en {n} años de serie de AEMET"
    if p <= 10:
        return f"el {ORD_M[p]} {adj} en {n} años de serie de AEMET"
    return f"puesto {p} de {n} ({'por calor' if idx < 2 and sentido == 'alto' else 'por frío' if idx < 2 else 'por lluvia' if sentido == 'alto' else 'por sequedad'}) en la serie de AEMET"


def _valores_txt(an: dict, n: int) -> str:
    partes = []
    for idx in (0, 1, 2):
        a = an.get(idx)
        if not a:
            continue
        _a, _b, que, u = VARIABLES[idx]
        v = num_es(a["valor"], 1)
        pos = min(a["puesto_alto"], a["puesto_bajo"])
        lado = "alto" if a["puesto_alto"] <= a["puesto_bajo"] else "bajo"
        partes.append(f"{que}, {v} {u} (puesto {pos} de {n} {'por arriba' if lado == 'alto' else 'por abajo'})")
    return "; ".join(partes)


def _analizar(s: dict, ini: date, hasta: date, per: str) -> dict:
    out = {}
    for idx in (0, 1, 2):
        try:
            a = B.analiza_periodo(s, ini, hasta, per, idx)
        except Exception:  # noqa: BLE001
            a = None
        if a:
            out[idx] = a
    return out


def _nombre_estacion_periodo(ini: date) -> str:
    e = ESTACIONES[ini.month]
    return f"{e} de {ini.year}" if ini.month != 12 else f"{e} de {ini.year}-{ini.year + 1}"


def _ini_estacion(d: date) -> date:
    m = {12: 12, 1: 12, 2: 12, 3: 3, 4: 3, 5: 3, 6: 6, 7: 6, 8: 6, 9: 9, 10: 9, 11: 9}[d.month]
    return date(d.year - (1 if d.month < 3 and m == 12 else 0), m, 1)


def piezas_periodo(est: tuple, hoy: date, raiz: Path, slug: str) -> list[dict]:
    """Cierre de mes/estación y lo que va de mes/estación en la estación de la provincia."""
    ind, lugar, nest, _cap, _n = est
    s = M.serie_diaria(ind, raiz)
    if not s:
        return []
    ult = max(s)
    out = []
    fuente = f"AEMET, serie diaria validada de la estación de {nest}"
    enlace = f"/prensa/{slug}/"
    # --- cierre: el último fin de mes que ya tiene dato completo
    fin_mes = ult if (ult + timedelta(days=1)).day == 1 else ult.replace(day=1) - timedelta(days=1)
    if (hoy - fin_mes).days <= CIERRE_VENTANA:
        ini = fin_mes.replace(day=1)
        an_m = _analizar(s, ini, fin_mes, "mes")
        mm = _mejor_puesto(an_m)
        if mm:
            p, sen, idx, a = mm
            n = a["n_anios"]
            nombre_mes = f"{MESES[ini.month - 1]} de {ini.year}"
            frase = _frase_puesto(p, sen, idx, a, n)
            tit = f"{lugar} cierra {nombre_mes}: {frase}" if p <= 10 else f"{lugar}: {nombre_mes} acaba en el {frase}"
            ent = f"Balance de {nombre_mes} en la estación de AEMET de {nest}: {_valores_txt(an_m, n)}."
            cifras = [{"n": f"{p}.º de {n}" if p > 1 else ("1.º" + (" (empate)" if a.get(f'empate_{sen}') else "") + f" de {n}"),
                       "l": f"{VARIABLES[idx][2]} de {nombre_mes} ({VARIABLES[idx][0 if sen == 'alto' else 1]})", "tono": "calor" if (idx < 2 and sen == "alto") else "frio" if idx < 2 else "lluvia",
                       "dato_hasta": iso(fin_mes)},
                      {"n": f"{num_es(a['valor'], 1)} {VARIABLES[idx][3]}", "l": f"{VARIABLES[idx][2]} en {nombre_mes} en {nest}", "tono": "otros", "dato_hasta": iso(fin_mes)}]
            clave = f"cierre:{ini:%Y-%m}"
            cifra = cifra_hash(p, sen, idx, a["valor"])
            # estación cerrada el mismo día: va en la misma pieza
            if fin_mes.month in (2, 5, 8, 11):
                ini_e = _ini_estacion(fin_mes)
                an_e = _analizar(s, ini_e, fin_mes, "estacion")
                me = _mejor_puesto(an_e)
                if me:
                    pe, se, ie, ae = me
                    ne = ae["n_anios"]
                    nom_e = _nombre_estacion_periodo(ini_e)
                    tit += f"; el {ESTACIONES[ini_e.month]}, " + re.sub(r" (en \d+ años de serie|en la serie) de AEMET$", "", _frase_puesto(pe, se, ie, ae, ne))
                    ent += f" El {nom_e}, también cerrado: {_valores_txt(an_e, ne)}."
                    cifras.insert(1, {"n": f"{pe}.º de {ne}", "l": f"{VARIABLES[ie][2]} del {nom_e} ({VARIABLES[ie][0 if se == 'alto' else 1]})", "tono": "calor" if (ie < 2 and se == "alto") else "frio" if ie < 2 else "lluvia",
                                      "dato_hasta": iso(fin_mes)})
                    clave += f"+{nom_e}"
                    cifra = cifra_hash(cifra, pe, se, ie, ae["valor"])
            ent += f" Dato validado de AEMET hasta el {fecha_es(fin_mes)}."
            out.append(pieza(clave=clave, origen="cierre", tipo="cierre_mes", titular=tit, entradilla=ent, dato_hasta=iso(fin_mes), es_noticia=True,
                             motivo="cierre de mes" + (" y de estación" if "+" in clave else ""), rango=RANGO["cierre"], cifra=cifra, cifras=cifras[:3],
                             fuente=fuente, enlace=enlace, cierre=True))
    # --- lo que va de mes (≥ 10 días) y de estación (≥ 20 días), solo si el periodo no está cerrado
    if (hoy - ult).days <= VIDA_NOTICIA + 10:
        for per, ini, minimo in (("mes", ult.replace(day=1), 10), ("estacion", _ini_estacion(ult), 20)):
            if (ult - ini).days + 1 < minimo or ult >= M.fin_periodo(ini, per):
                continue
            an = _analizar(s, ini, ult, per)
            mm = _mejor_puesto(an)
            if not mm:
                continue
            p, sen, idx, a = mm
            if p > 10:
                continue
            n = a["n_anios"]
            nom = f"{MESES[ini.month - 1]} de {ini.year}" if per == "mes" else _nombre_estacion_periodo(ini)
            tit = f"{lugar}: lo que va de {nom}, {_frase_puesto(p, sen, idx, a, n)}"
            ent = (f"Del {dia_mes(ini)} al {dia_mes(ult)}, frente al mismo tramo de los años anteriores en la estación de AEMET de {nest}: {_valores_txt(an, n)}. "
                   f"Dato validado de AEMET hasta el {fecha_es(ult)}.")
            noticia = p <= 3
            out.append(pieza(clave=f"{per}:{ini:%Y-%m}", origen=per, tipo=f"lo_que_va_{per}", titular=tit, entradilla=ent, dato_hasta=iso(ult), es_noticia=noticia,
                             motivo=f"puesto {p} de {n}" + ("" if noticia else ": solo titula del 1 al 3"), rango=RANGO[per], cifra=cifra_hash(p, sen, idx, a["valor"]),
                             cifras=[{"n": f"{p}.º de {n}", "l": f"{VARIABLES[idx][2]} de lo que va de {nom} ({VARIABLES[idx][0 if sen == 'alto' else 1]})",
                                      "tono": "calor" if (idx < 2 and sen == "alto") else "frio" if idx < 2 else "lluvia", "dato_hasta": iso(ult)},
                                     {"n": f"{num_es(a['valor'], 1)} {VARIABLES[idx][3]}", "l": f"{VARIABLES[idx][2]} en {nest}", "tono": "otros", "dato_hasta": iso(ult)}],
                             fuente=fuente, enlace=enlace))
    return out


def _racha_hacia_atras(s: dict, d: date, pred, tope: int = 400) -> int:
    n = 0
    while n < tope:
        v = s.get(d - timedelta(days=n))
        if v is None:
            break
        ok = pred(v)
        if not ok:
            break
        n += 1
    return n


def piezas_racha(est: tuple, hoy: date, raiz: Path, slug: str) -> list[dict]:
    """Rachas en curso (sin lluvia, noches tropicales, heladas) comparadas con la racha en curso EL MISMO DÍA de cada año de la serie."""
    ind, lugar, nest, _cap, _n = est
    s = M.serie_diaria(ind, raiz)
    if not s:
        return []
    d = max(s)
    if (hoy - d).days > VIDA_NOTICIA + 10:
        return []
    out = []
    for tipo, (pred, minimo, txt, tono) in RACHAS.items():
        n = _racha_hacia_atras(s, d, pred)
        if n < minimo:
            continue
        otros = {}
        for y in sorted({x.year for x in s}):
            if y >= d.year:
                continue
            try:
                dy = d.replace(year=y)
            except ValueError:
                continue
            if dy in s:
                otros[y] = _racha_hacia_atras(s, dy, pred)
        N = len(otros) + 1
        if N < MIN_ANIOS:
            continue
        mas = sum(1 for v in otros.values() if v > n)
        igual = [y for y, v in otros.items() if v == n]
        p = mas + 1
        ymax = max(otros, key=lambda y: (otros[y], y)) if otros else None
        if p == 1 and igual:
            pos = f"igual que la más larga a un {dia_mes(d)} de su serie ({max(igual)})"
        elif p == 1:
            pos = f"la más larga a un {dia_mes(d)} en {N} años de serie de AEMET"
        elif p <= 10:
            pos = f"la {ORD_F[p]} más larga a un {dia_mes(d)} en {N} años de serie de AEMET"
        else:
            pos = f"puesto {p} de {N} a un {dia_mes(d)} en la serie de AEMET"
        tit = f"{lugar} lleva {n} {txt}, {pos}"
        ent = (f"Estación de AEMET de {nest}. Se compara con la racha que había en curso el {dia_mes(d)} de cada año desde {min(otros)}"
               + (f"; la más larga a esa fecha fue de {otros[ymax]} días, en {ymax}" if ymax and otros[ymax] > n else "") + f". Dato validado hasta el {fecha_es(d)}.")
        noticia = p <= 3
        inicio = d - timedelta(days=n - 1)
        out.append(pieza(clave=f"racha:{tipo}:{inicio}", origen="racha", tipo=f"racha_{tipo}", titular=tit, entradilla=ent, dato_hasta=iso(d), es_noticia=noticia,
                         motivo=f"puesto {p} de {N} para esa fecha" + ("" if noticia else ": solo titula entre las 3 más largas"), rango=RANGO["racha"], cifra=str(n),
                         cifras=[{"n": f"{n} {'días' if tipo != 'tropical' else 'noches'}", "l": txt.replace("días seguidos ", "").replace("noches seguidas ", "") + f" en {nest}", "tono": tono, "dato_hasta": iso(d)},
                                 {"n": f"{p}.º de {N}", "l": f"entre las rachas en curso un {dia_mes(d)} desde {min(otros)}", "tono": "otros", "dato_hasta": iso(d)}],
                         fuente=f"AEMET, serie diaria validada de la estación de {nest}", enlace=f"/prensa/{slug}/"))
    return out


# ----------------------------------------------------------------------------- piezas de ficheros que ya publica la web
def piezas_sequia_embalses(raiz: Path, slug: str, nombre: str, hay_historia_embalses: bool) -> list[dict]:
    out = []
    seq = B.leer_json(raiz / "docs" / "sequia" / f"{slug}.json")
    if seq and (seq.get("textos") or {}).get("titular"):
        try:
            nivel = int(seq.get("nivel") or 0)
        except (TypeError, ValueError):
            nivel = 0
        tx = seq["textos"]
        noticia = nivel in (3, 4) and nivel >= SEQUIA_MIN_NIVEL          # 5 = «sin dato» en el Monitor
        spi = ((seq.get("spi") or {}).get("12") or {}).get("valor")
        out.append(pieza(clave="sequia", origen="sequia", tipo="sequia", titular=tx["titular"], entradilla=tx.get("resumen", ""),
                         dato_hasta=seq.get("ultimo_dia_dato") or seq.get("ultimo_mes_cerrado"), es_noticia=noticia,
                         motivo=f"nivel «{seq.get('nivel_texto') or nivel}»" + ("" if noticia else ": la sequía solo titula con nivel severo o extremo"),
                         rango=RANGO["sequia"], cifra=cifra_hash(nivel, spi), fuente=seq.get("fuente", "AEMET y MITECO"),
                         enlace=((seq.get("urls") or {}).get("pagina") or f"/sequia/{slug}/").replace("https://calentamientoglobal.es", "")))
    emb = B.leer_json(raiz / "docs" / "embalses" / f"{slug}.json")
    if emb and not hay_historia_embalses and emb.get("pct_media") is not None:
        pct, ant, med = emb.get("pct_media"), emb.get("pct_hace_1s"), emb.get("pct_media_10a")
        dif_s = round(pct - ant, 1) if ant is not None else None
        noticia = dif_s is not None and abs(dif_s) >= EMBALSE_MIN
        rel = ""
        if med is not None:
            dm = round(pct - med, 1)
            rel = f", {n1(abs(dm))} puntos {'por encima' if dm > 0 else 'por debajo'} de la media de 10 años" if dm else ", igual que la media de 10 años"
        tit = (f"Los embalses de {nombre} {'ganan' if dif_s > 0 else 'pierden'} {n1(abs(dif_s))} puntos en una semana y quedan al {n1(pct)} %"
               if noticia else f"Los embalses de {nombre} están al {n1(pct)} %{rel}")
        out.append(pieza(clave="embalses", origen="embalses", tipo="embalses", titular=tit,
                         entradilla=f"Boletín hidrológico del {B._fe(emb.get('boletin_fecha'))}; hace una semana, {n1(ant)} %." if ant is not None else "",
                         dato_hasta=emb.get("boletin_fecha"), es_noticia=noticia,
                         motivo=(f"cambio semanal de {n1(dif_s)} puntos" if dif_s is not None else "sin dato de la semana anterior") + ("" if noticia else f": titula con {n1(EMBALSE_MIN)} puntos o más"),
                         rango=RANGO["embalses"], cifra=cifra_hash(pct, emb.get("boletin_fecha")), fuente="MITECO, boletín hidrológico semanal",
                         enlace=(emb.get("url_web") or "").replace("https://calentamientoglobal.es", "") or None,
                         cifras=[{"n": f"{n1(pct)} %", "l": f"de la capacidad de los embalses de {nombre}{rel}", "tono": "agua", "dato_hasta": emb.get("boletin_fecha")}]))
    hue = B.leer_json(raiz / "docs" / "huella" / f"{slug}.json")
    media = ((((hue or {}).get("hoy") or {}).get("mes") or {}) or {}).get("media") if hue else None
    if isinstance(media, dict) and (media.get("PR") or 0) >= 1.5:
        out.append(pieza(clave="huella", origen="huella", tipo="huella", titular=(f"{hue.get('capital', nombre)}: según el reanálisis ERA5, un mes así ocurría una vez cada {num_es(media['T_antes'], 0) if media['T_antes'] >= 10 else n1(media['T_antes'])} años en 1961-1990 y ahora una vez cada {num_es(media['T_ahora'], 0) if media['T_ahora'] >= 10 else n1(media['T_ahora'])}"
                                  if media.get("T_antes") and media.get("T_ahora") else f"{hue.get('capital', nombre)}: según el reanálisis ERA5, el mes en curso es más frecuente que en 1961-1990"),
                         entradilla=media.get("frase", ""), dato_hasta=hue.get("fecha_dato"), es_noticia=False, motivo="reanálisis: contexto, no titula",
                         rango=RANGO["reanalisis"], cifra=cifra_hash(media.get("PR")), fuente=hue.get("fuente", "Reanálisis ERA5"), enlace=f"/prensa/{slug}/"))
    return out


def _dato_hasta_historia(H: dict, v: dict) -> str | None:
    """Fecha del dato de una versión provincial: la última «hasta el D de mes» que citen sus hechos o cifras (sin pasar de la fecha de la historia);
    si no cita ninguna, la fecha de la historia."""
    f = _d(H.get("fecha"))
    if not f:
        return None
    textos = [h.get("dice", "") for h in (v.get("hechos") or [])] + [c.get("l", "") for c in (v.get("cifras") or [])]
    mejor = None
    for t in textos:
        for m in FECHA_TXT.finditer(t):
            try:
                y = int(m.group(3)) if m.group(3) else f.year
                d = date(y, MESES.index(m.group(2).lower()) + 1, int(m.group(1)))
            except ValueError:
                continue
            if not m.group(3) and d > f:
                d = d.replace(year=d.year - 1)
            if d <= f and (mejor is None or d > mejor):
                mejor = d
    if mejor is None:          # «… en noviembre de 2026»: el dato es de ese mes (como mucho, su último día)
        for t in [(v.get("texto") or {}).get("titular", "")] + textos:
            m = re.search(r"\ben (" + "|".join(MESES) + r") de (\d{4})", t, re.I)
            if m:
                mm, yy = MESES.index(m.group(1).lower()) + 1, int(m.group(2))
                fin = date(yy + mm // 12, mm % 12 + 1, 1) - timedelta(days=1)
                mejor = min(fin, f)
                break
    return iso(mejor or f)


def _regla_historia(tipo: str, v: dict, raiz: Path, slug: str) -> tuple[bool, str]:
    """¿Es noticia la versión provincial de una historia del día? (True/False, motivo)."""
    t = (v.get("texto") or {}).get("titular", "")
    cifras = v.get("cifras") or []
    c0 = primer_num(cifras[0]["n"]) if cifras else None
    fam = HISTORIA_TIPO.get(tipo, "otro")
    if fam == "exclusiva":
        return True, "exclusiva del detector"
    if fam == "emergencia":
        return True, "episodio o aviso"
    if tipo == "lluvia_semana":
        ok = c0 is not None and c0 >= LLUVIA_7D_MIN
        return ok, f"{n1(c0 or 0)} l/m² en 7 días" + ("" if ok else f": titula con {n1(LLUVIA_7D_MIN)} o más")
    if tipo in ("lluvia_dia", "lluvia_en_curso"):
        return (c0 or 0) >= 40, f"{n1(c0 or 0)} l/m²" + ("" if (c0 or 0) >= 40 else ": titula con 40 o más")
    if tipo == "sequia_calida":
        ok = bool(re.search(r"sequ[íi]a (severa|extrema)", t, re.I))
        return ok, "sequía severa o extrema" if ok else "la sequía solo titula con nivel severo o extremo"
    if tipo == "otono_pluviometros":
        ok = c0 is not None and (c0 <= PLUVIO_BAJO or c0 >= PLUVIO_ALTO)
        return ok, f"{n1(c0 or 0)} % de lo habitual" + ("" if ok else f": titula con {n1(PLUVIO_BAJO)} % o menos o {n1(PLUVIO_ALTO)} % o más")
    if tipo == "mar_boyas":
        an = primer_num(cifras[1]["n"]) if len(cifras) > 1 else None
        ok = an is not None and abs(an) >= MAR_MIN
        return ok, f"{n1(an or 0)} °C sobre lo normal" + ("" if ok else f": titula con {n1(MAR_MIN)} °C o más")
    if tipo in ("prevision_calor", "prevision_frio"):
        m = re.search(r"([\d,]+) °C (más|menos) que la normal", t)
        dv = _f(m.group(1)) if m else None
        ok = dv is not None and dv >= PREV_MIN
        return ok, (f"previsión {n1(dv)} °C {m.group(2)} que la normal" if m else "previsión sin desvío legible") + ("" if ok else f": titula con {n1(PREV_MIN)} °C")
    if tipo == "embalses":
        emb = B.leer_json(raiz / "docs" / "embalses" / f"{slug}.json") or {}
        pct, ant = emb.get("pct_media"), emb.get("pct_hace_1s")
        if pct is None or ant is None:
            return False, "sin dato de la semana anterior"
        dif = round(pct - ant, 1)
        ok = abs(dif) >= EMBALSE_MIN
        return ok, f"cambio semanal de {n1(dif)} puntos" + ("" if ok else f": titula con {n1(EMBALSE_MIN)} puntos o más")
    if tipo == "focos_calor":
        ok = (c0 or 0) >= FOCOS_MIN
        return ok, f"{int(c0 or 0)} focos" + ("" if ok else f": titula con {FOCOS_MIN} o más")
    if tipo == "lluvia_sequia":
        return False, "racha de una estación sin comparación con su serie para esa fecha (la racha de la provincia sale aparte)"
    if fam == "comparacion":
        return False, "comparación de periodos: contexto, no noticia del día"
    return False, f"tipo «{tipo}» sin regla de noticia: va a alternativas"


def piezas_historias(raiz: Path, hoy_json: dict, hoy: date) -> dict:
    """{cod: [pieza]} con las versiones provinciales de las historias de noticias/hoy.json."""
    out: dict[str, list] = {}
    for x in (hoy_json or {}).get("historias") or []:
        hid = x.get("id") if isinstance(x, dict) else x
        H = B.leer_json(raiz / "docs" / "prensa" / "noticias" / "historias" / f"{hid}.json")
        if not H:
            continue
        tipo = H.get("tipo") or ""
        for cod, v in (H.get("provincias") or {}).items():
            tx = v.get("texto") or {}
            if not tx.get("titular"):
                continue
            cod2 = cod if re.fullmatch(r"\d{2}", str(cod)) else next((c for c, s, _n in B.PROVINCIAS if s == v.get("slug") or s == cod), None)
            if not cod2:
                continue
            slug = next(s for c, s, _n in B.PROVINCIAS if c == cod2)
            noticia, motivo = _regla_historia(tipo, v, raiz, slug)
            fam = HISTORIA_TIPO.get(tipo, "otro")
            cifras = [dict(c, dato_hasta=None) for c in (v.get("cifras") or [])[:2]]
            dh = _dato_hasta_historia(H, v)
            for c in cifras:
                c["dato_hasta"] = dh
            p = pieza(clave=f"historia:{tipo}", origen="historia", tipo=tipo, titular=tx["titular"], entradilla=tx.get("entradilla") or tx.get("subtitulo") or "",
                      dato_hasta=dh, es_noticia=noticia, motivo=motivo, rango=RANGO.get(fam, RANGO["otro"]),
                      cifra=cifra_hash((v.get("cifras") or [{}])[0].get("n"), tx["titular"]), cifras=cifras, fuente=H.get("fuentes") or "",
                      enlace=f"/prensa/noticia/{hid}/{v.get('slug') or slug}/", contexto=(fam == "comparacion"), noticia_id=hid)
            out.setdefault(cod2, []).append(p)
    return out


def piezas_mesa(raiz: Path, cands: list[dict], hoy: date) -> dict:
    """{cod: [pieza]} con los hallazgos y piezas de la mesa que son de una provincia (récords de estación, marcos de capital del año)."""
    cap_por_cod = {cod: v[1] for cod, v in B.capitales(raiz).items()}
    out: dict[str, list] = {}
    for c in cands or []:
        if c.get("origen") == "noticias" or c.get("ambito") == "nacional" or not c.get("puntuacion"):
            continue
        terr = c.get("territorio") or (c.get("_orig") or {}).get("territorio") or ""
        cod = next((p[0] for p in B.PROVINCIAS if p[1] == c.get("provincia_slug")), None) if c.get("provincia_slug") else None
        cod = cod or B._cap_de_territorio(terr, cap_por_cod)
        if not cod:
            continue
        t = c.get("titular") or ""
        tm = c.get("tipo_mesa") or c.get("tipo") or ""
        # lo que va de mes o de estación ya lo calcula piezas_periodo con la misma serie: no se repite
        if tm == "marco_capital" and re.search(r"lo que va de (" + "|".join(MESES) + r"|oto[ñn]o|invierno|primavera|verano)", t, re.I):
            continue
        fam = "marco" if tm.startswith("marco") else "record" if ("record" in tm or "récord" in t.lower() or "más baja" in t or "más alta" in t) else "otro"
        if c.get("rasgos", {}).get("emergencia"):
            fam = "emergencia"
        slug = next(s for cc, s, _n in B.PROVINCIAS if cc == cod)
        hid = (c.get("_orig") or {}).get("id")
        out.setdefault(cod, []).append(pieza(
            clave=f"hallazgo:{c.get('_k') or c.get('id') or cifra_hash(t)}", origen="hallazgo" if c.get("origen") == "hallazgos" else "mesa", tipo=tm or "hallazgo",
            titular=t, entradilla=c.get("entradilla") or "", dato_hasta=iso(c.get("fecha_dato")), es_noticia=fam in ("record", "marco", "emergencia"),
            motivo="récord o hallazgo de estación" if fam == "record" else "puesto en la serie de la capital" if fam == "marco" else "sin regla de noticia",
            rango=RANGO.get(fam, RANGO["otro"]), cifra=cifra_hash(json.dumps(c.get("_cifra"), sort_keys=True, default=str) if c.get("_cifra") is not None else t),
            fuente=c.get("fuente") or "AEMET", enlace=f"/prensa/noticia/{hid}/" if hid else f"/prensa/{slug}/"))
    return out


def piezas_generaciones(gen_items: list[dict]) -> list[dict]:
    """Piezas de generaciones de la provincia (ya filtradas por los mínimos de tres_estantes): contexto y respaldo. No son noticia del día."""
    out = []
    for g in gen_items:
        out.append(pieza(clave=f"gen:{g['regla']}:{g['indicador']}:{g['ent']}", origen="generaciones", tipo=f"cambio_{g['regla'].lower()}", titular=g["titular"],
                         entradilla=g["entradilla"], dato_hasta=None, es_noticia=False, motivo="comparación 1961-1990 frente al periodo reciente: contexto, no noticia del día",
                         rango=RANGO["generaciones"], cifra=cifra_hash(g["antes"], g["ahora"]), fuente=g["fuente"], enlace=g.get("ficha"), contexto=True,
                         gen=g))
    return out


# ----------------------------------------------------------------------------- estado, novedad y elección
def novedad(vistos_prov: dict, p: dict, hoy: date) -> dict:
    """Actualiza `vistos_prov` (clave → cifra, desde, primera, ult) y devuelve la novedad de la pieza. Idempotente dentro del día."""
    v = vistos_prov.get(p["clave"])
    hs = str(hoy)
    if v is None:
        # primera vez que se ve: si el dato es de antes de ayer, ya existía; la «fecha de alta» es el día siguiente al dato
        dh = _d(p.get("dato_hasta"))
        desde = hs if (dh is None or (hoy - dh).days <= 7) else str(min(hoy, dh + timedelta(days=1)))
        v = vistos_prov[p["clave"]] = {"cifra": p["cifra"], "desde": desde, "primera": desde, "ult": hs}
    elif v.get("cifra") != p["cifra"]:
        v.update(cifra=p["cifra"], desde=hs, ult=hs)
    else:
        v["ult"] = hs
    if v["desde"] == hs and v["primera"] == hs and not p.get("contexto"):
        return {"tipo": "nuevo_hoy", "desde": hs, "texto": "Nuevo hoy"}
    if v["desde"] == hs and v["primera"] != hs:
        return {"tipo": "actualizado", "desde": hs, "texto": "Actualizado"}
    d = _d(v["desde"])
    return {"tipo": "vigente_desde", "desde": v["desde"], "texto": f"Desde el {dia_mes(d)}" if d else "Vigente"}


def seguidos(dias: dict, slug: str, clave: str, cifra: str, hoy: date) -> int:
    """Días seguidos, hasta ayer, en que `clave` tituló `slug` con la misma cifra."""
    n, d = 0, hoy - timedelta(days=1)
    while True:
        e = (dias.get(str(d)) or {}).get(slug)
        if not e or e.get("clave") != clave or e.get("cifra") != cifra:
            return n
        n += 1
        d -= timedelta(days=1)


def dias_titulando(dias: dict, slug: str, clave: str, hoy: date) -> int:
    """Días seguidos que lleva `clave` de titular de `slug`, contando hoy (aunque cambie la cifra)."""
    n, d = 1, hoy - timedelta(days=1)
    while ((dias.get(str(d)) or {}).get(slug) or {}).get("clave") == clave:
        n += 1
        d -= timedelta(days=1)
    return n


def orden(p: dict, usos: dict | None = None) -> tuple:
    """Clave de orden (de mayor a menor): cierre que llega hoy, fecha del dato, el tipo de pieza menos repetido hoy en otras provincias (para que
    a igualdad de fecha no salga la misma plantilla en media España) y rango editorial."""
    dh = _d(p.get("dato_hasta")) or date(1900, 1, 1)
    return (1 if (p.get("cierre") and (p.get("novedad") or {}).get("tipo") == "nuevo_hoy") else 0, dh.toordinal(), -(usos or {}).get(p.get("tipo"), 0), p["rango"])


def ultimo_dia_titular(dias: dict, slug: str, clave: str) -> str:
    for d in sorted(dias, reverse=True):
        if ((dias[d] or {}).get(slug) or {}).get("clave") == clave:
            return d
    return "0000-00-00"


def elegir(slug: str, piezas: list[dict], hoy: date, st: dict, usados: set, usos: dict | None = None) -> tuple[dict | None, list[dict], dict]:
    """(titular, resto, info). Aplica vigencia, caducidad, noticia antes que respaldo y titulares distintos entre provincias."""
    dias = st.setdefault("dias", {})
    cad = st.setdefault("caducadas", {}).setdefault(slug, {})
    for k in [k for k, c in cad.items() if not any(p["clave"] == k and p["cifra"] == c for p in piezas)]:
        del cad[k]
    info = {"caducadas": []}
    validas = []
    for p in piezas:
        ok, mot = rigor(p)
        if not ok:
            p["es_noticia"], p["motivo"], p["fuera"] = False, mot, True
            continue
        dh = _d(p.get("dato_hasta"))
        vida = CIERRE_VENTANA if p.get("cierre") else VIDA_NOTICIA
        if p["es_noticia"] and dh and (hoy - dh).days > vida:
            p["es_noticia"], p["motivo"] = False, f"dato de hace {(hoy - dh).days} días: no titula"
        n = seguidos(dias, slug, p["clave"], p["cifra"], hoy)
        if cad.get(p["clave"]) == p["cifra"] or n >= CADUCA_SEGUIDOS:
            cad[p["clave"]] = p["cifra"]
            p["caducada"] = True
            info["caducadas"].append(p["clave"])
            continue
        validas.append(p)
    # 2-12-2026: las piezas de huella (huella_dia, huella_30) no compiten en la elección normal: solo entran por la regla añadida de abajo
    validas = [p for p in validas if not p.get("solo_regla")]
    noticias = sorted([p for p in validas if p["es_noticia"] and p["titular"] not in usados], key=lambda p: orden(p, usos), reverse=True)
    if noticias:
        tit = noticias[0]
        tit["respaldo"] = False
    else:
        # respaldo: piezas de contexto (generaciones y comparaciones), la que menos tiempo lleve sin titular; después, cualquier otra
        resp = [p for p in validas if p.get("contexto") and p["titular"] not in usados]
        resp.sort(key=lambda p: (ultimo_dia_titular(dias, slug, p["clave"]), -p["rango"], p["clave"]))
        # sin contexto: lo menos flojo antes (puestos 4-10 de su serie, embalses, lluvia…); la sequía sin nivel severo y el reanálisis, lo último
        flojo = {"sequia": 2, "huella": 3}
        otras = sorted([p for p in validas if not p.get("contexto") and p["titular"] not in usados],
                       key=lambda p: (-flojo.get(p["origen"], 0),) + orden(p), reverse=True)
        tit = (resp or otras or [None])[0]
        if tit is None:      # todo caducado: vuelve la que lleve más días sin titular
            todas = sorted([p for p in piezas if p["titular"] not in usados and not p.get("fuera")], key=lambda p: ultimo_dia_titular(dias, slug, p["clave"]))
            tit = todas[0] if todas else None
        if tit:
            tit["respaldo"] = True
    # regla añadida (2-12-2026): si la pieza que iba a titular tiene el dato de hace más de 3 días (o no tiene fecha) y hay una huella_dia o una
    # huella_30 que es noticia, titula la de huella (primero la del día). Si ninguna es noticia, se queda lo que había.
    info["huella"] = None
    if tit is not None:
        dh_t = _d(tit.get("dato_hasta"))
        viejo = dh_t is None or (hoy - dh_t).days > HUELLA_VIEJO_DIAS
        hu = [p for p in piezas if p.get("solo_regla") and p.get("es_noticia") and not p.get("fuera") and p["titular"] not in usados
              and seguidos(dias, slug, p["clave"], p["cifra"], hoy) < CADUCA_SEGUIDOS]
        hu.sort(key=lambda p: (p["tipo"] == "huella_dia", _d(p.get("dato_hasta")) or date(1900, 1, 1)), reverse=True)
        if viejo and hu:
            info["huella"] = {"sustituye": tit.get("clave"), "dato_hasta_anterior": tit.get("dato_hasta")}
            tit = hu[0]
            tit["respaldo"] = False
        elif hu:
            info["huella"] = {"sustituye": None, "motivo": f"el titular tiene el dato de hace {(hoy - dh_t).days} días (3 o menos): se queda"}
    resto = [p for p in piezas if p is not tit and not p.get("fuera")]
    resto.sort(key=lambda p: (1 if p["es_noticia"] and not p.get("caducada") else 0,) + orden(p), reverse=True)
    return tit, resto, info


def publica(p: dict, hoy: date) -> dict:
    """La pieza tal como va a portada.json (alternativas): titular, origen, dato_hasta, enlace a su ficha, novedad y si es noticia."""
    o = {"clave": p["clave"], "titular": p["titular"], "origen": p["origen"], "tipo": p["tipo"], "dato_hasta": p.get("dato_hasta"),
         "enlace": p.get("enlace"), "es_noticia": bool(p["es_noticia"]) and not p.get("caducada"), "motivo": p.get("motivo", ""), "novedad": p.get("novedad")}
    if p.get("caducada"):
        o["motivo"] = (o["motivo"] + "; " if o["motivo"] else "") + f"ya tituló {CADUCA_SEGUIDOS} días seguidos con la misma cifra"
    if p.get("ficha"):
        o["ficha"] = p["ficha"]
    if p.get("origen") == "generaciones":
        o["periodo"] = p["gen"].get("periodo")
        o["revision"] = "al cerrar el año"
    return o


def guardar_dia(st: dict, hoy: date, por_slug: dict) -> None:
    st.setdefault("dias", {})[str(hoy)] = {s: {"clave": v["clave"], "cifra": v["cifra"]} for s, v in por_slug.items() if v}
    lim = str(hoy - timedelta(days=HIST_DIAS))
    st["dias"] = {d: v for d, v in st["dias"].items() if d >= lim}
    for slug, vs in (st.get("vistos") or {}).items():
        st["vistos"][slug] = {k: v for k, v in vs.items() if v.get("ult", "") >= lim}
