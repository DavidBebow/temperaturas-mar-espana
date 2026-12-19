#!/usr/bin/env python3
"""
Portada de tres estantes · generador (30-11-2026, chat A «Datos»).

La portada deja de ser 17 bloques y pasa a lo que David aprobó en la maqueta «nueva portada de /prensa/»:
  hoy              franja de 3-4 casillas con lo del día (previsión que se desvía, extremos de ayer, mayor lluvia de 7 días, mar) y, si hay una
                   pieza con sello Excepcional, esa pieza abre la página. Nunca marcos de año, estación o mes.
  historia_semana  una pieza de fondo, la misma de lunes a domingo (G4, G3, G5, G2, G1 y vuelta a empezar), con la ficha completa.
  otras            hasta cuatro piezas, una por familia, sin repetir la familia de la historia de la semana salvo el avance «próxima semana».
  tu_provincia     titular de cada provincia a partir de sus piezas G1-G5 por estación (con mínimos) y cuatro cifras.

No cambia ninguna clave anterior de portada.json: todo lo nuevo va en claves nuevas (`hoy`, `historia_semana`, `otras`, `tu_provincia`) y en
`familia` de cada pieza. Sin red, sin APIs de pago: solo ficheros del repositorio. Nada de «histórico» ni «sin precedentes».

Estado (mesa_emitidos.json → `tres_estantes`): rueda de la historia de la semana, semana en curso y su regla, y qué familia abrió `hoy` y encabezó
`otras` cada día (la regla de variedad: la misma familia no abre ni encabeza dos veces en siete días, salvo sello Excepcional).
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesa_redaccion as M  # noqa: E402
import portada_bloques as B  # noqa: E402

RAIZ = M.RAIZ
VERSION = 1
URL_BASE = "https://calentamientoglobal.es"
FAMILIAS = ("marco", "records", "generaciones", "agua", "mar", "planeta", "emergencia", "prevision")
VENTANA_DIAS = 7                                     # una familia no abre `hoy` ni encabeza `otras` dos veces en siete días (salvo Excepcional)
MAX_OTRAS = 4
EDAD_MAX_OTRAS = 12                                  # días: una tarjeta de «otras historias» no enseña un dato más viejo
HISTORIAL_DIAS = 30
CALENDARIO = ["G4", "G3", "G5", "G2", "G1"]          # rueda de la historia de la semana (decisión de David, 30-11-2026)
ANCLA_LUNES = date(2026, 11, 30)                     # el primer lunes de la rueda: G4
MIN_PROV = 5.0                                       # titular de provincia: el valor antiguo o el reciente ≥ 5 y la diferencia ≥ 5
SPI_MIN_NIVEL = 3                                    # el SPI solo titula con sequía severa (3) o extrema (4)

# ----------------------------------------------------------------------------- familias
TIPO_FAMILIA = {
    # marco: el puesto de un periodo (año, estación, mes) en su serie, calor y noches; y su traducción en frecuencia (antes_raro)
    "marco_nacional": "marco", "marco_capital": "marco", "marco": "marco", "antes_raro": "marco", "temporada": "marco",
    "temporada_tropical": "marco", "temporadas": "marco",
    # records: récords de día, de mes y de estación, y rachas de temperatura
    "record_mes": "records", "record_fecha": "records", "record_absoluto": "records", "record": "records", "anomalia_fuerte": "records",
    "dias32": "records", "racha": "records",
    # generaciones: el cambio entre 1961-1990 y hoy (G1-G5)
    "cambio_g1": "generaciones", "cambio_g2": "generaciones", "cambio_g3": "generaciones", "cambio_g4": "generaciones", "cambio_g5": "generaciones",
    # agua: lluvia, sequía, embalses y caudales
    "exclusiva": "agua", "lluvia_dia": "agua", "lluvia_en_curso": "agua", "lluvia_semana": "agua", "lluvia_sequia": "agua",
    "otono_pluviometros": "agua", "embalses": "agua", "caudal": "agua", "sequia": "agua", "episodio": "agua", "sequia_calida": "agua",
    "torrencial": "agua", "danas_lluvia": "agua", "dana_largo": "agua", "lluvia": "agua", "carrera_lluvia": "agua",
    # mar
    "mediterraneo": "mar", "boyas": "mar", "mar_y_dana": "mar", "sst": "mar",
    # planeta
    "temperatura_global": "planeta", "hielo_marino": "planeta", "glaciares": "planeta", "planeta": "planeta", "nivel_mar": "planeta",
    "emisiones": "planeta",
    # emergencia y previsión
    "emergencia": "emergencia", "aviso": "emergencia", "aviso_rojo": "emergencia", "prevision": "prevision",
}
SERIE_FAMILIA = {"mediterraneo": "mar", "boyas": "mar", "embalses": "agua", "sequia": "agua", "caudal": "agua", "temperatura_global": "planeta",
                 "planeta": "planeta", "huella": "marco", "temporadas": "marco", "danas": "agua"}


def familia_de(c: dict) -> str:
    """Familia de una pieza (candidato de la mesa o elemento de portada.json). Siempre devuelve una de FAMILIAS."""
    if c.get("familia") in FAMILIAS:
        return c["familia"]
    r = c.get("rasgos") or {}
    tm, tipo, serie = c.get("tipo_mesa"), c.get("tipo"), c.get("serie")
    if r.get("emergencia") or c.get("emergencia") or tm == "emergencia" or tipo in ("aviso", "aviso_rojo"):
        return "emergencia"
    cid = str(c.get("id") or (c.get("_orig") or {}).get("id") or "")
    if c.get("regla") in ("G1", "G2", "G3", "G4", "G5") or cid.startswith("almacen-g") or str(tipo or "").startswith("cambio_") or (c.get("origen") == "almacen" and str(c.get("regla", "")).startswith("G")):
        return "generaciones"
    if tm in TIPO_FAMILIA:
        return TIPO_FAMILIA[tm]
    if tipo == "racha":
        txt = (c.get("titular") or "").lower()
        return "agua" if ("lluvia" in txt or "precipita" in txt) else "records"
    if tipo == "puesto_extremo" or tipo == "compuesto":
        if serie in SERIE_FAMILIA:
            return SERIE_FAMILIA[serie]
        txt = (c.get("titular") or "").lower()
        if "mediterráneo" in txt or "mar " in txt:
            return "mar"
        return "records" if tipo == "puesto_extremo" else "marco"
    if serie in SERIE_FAMILIA and tipo not in TIPO_FAMILIA:
        return SERIE_FAMILIA[serie]
    if tipo in TIPO_FAMILIA:
        return TIPO_FAMILIA[tipo]
    kick = ((c.get("kicker") or (c.get("_orig") or {}).get("kicker") or "") + " " + (c.get("titular") or "")).lower()
    for pal, fam in (("lluvia", "agua"), ("embalse", "agua"), ("sequ", "agua"), ("mediterr", "mar"), ("planeta", "planeta"), ("previs", "prevision"),
                     ("récord", "records"), ("record", "records")):
        if pal in kick:
            return fam
    return "marco"


# ----------------------------------------------------------------------------- utilidades
def _num_es(x, d=1) -> str:
    s = f"{x:.{d}f}".replace(".", ",")
    return s.replace("-", "−")


def _sig(x, d=1) -> str:
    return ("+" if x > 0 else "") + _num_es(x, d)


def _fecha_iso(x) -> str | None:
    s = str(x or "")[:10]
    return s if re.match(r"\d{4}-\d{2}-\d{2}$", s) else None


def _dia(iso: str) -> str:
    return B._fe(iso)


def lunes_de(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _leer(p: Path, defecto=None):
    return B.leer_json(p, defecto)


def _primera_frase(txt: str, tope: int = 170) -> str:
    t = re.sub(r"\s+", " ", str(txt or "")).strip()
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    f = m.group(1) if m else t
    return f if len(f) <= tope else f[: tope - 1].rstrip(" ,;:") + "…"


def _cifra_grande(c: dict) -> dict:
    """{n, l, tono} de la cifra destacada de una pieza: la primera de sus cifras, o la primera cifra con unidad del titular."""
    if c.get("fundida") and c.get("marco"):
        m = c["marco"]
        return {"n": f"{m['n_primeros']} de {m['total']}", "l": "capitales con serie de AEMET de 40 años o más en primer puesto de su serie", "tono": "calor"}
    cf = c.get("cifras") or (c.get("_orig") or {}).get("cifras")
    if cf and isinstance(cf, list) and isinstance(cf[0], dict) and cf[0].get("n"):
        return {"n": cf[0]["n"], "l": cf[0].get("l", ""), "tono": cf[0].get("tono", "otros")}
    try:
        import portada_prensa as P
        cs = P._cifras(c)
        if cs:
            return {"n": cs[0]["n"], "l": cs[0].get("l", ""), "tono": cs[0].get("tono", "otros")}
    except Exception:  # noqa: BLE001
        pass
    m = re.search(r"\d[\d.,]*\s?(?:%|°C|l/m²|mm|hm³|km²|días|litros|noches)", c.get("titular") or "")
    return {"n": (m.group(0).strip() if m else ""), "l": "", "tono": "otros"}


def _fecha_dato(c: dict):
    return _fecha_iso(c.get("fecha_dato") or c.get("corte") or (c.get("_orig") or {}).get("fecha"))


def _puntos(c: dict) -> float:
    p = c.get("puntuacion") or {}
    return float(p.get("puntos") if p.get("puntos") is not None else (c.get("puntos") or 0))


def _id_de(c: dict) -> str:
    try:
        import portada_prensa as P
        return P.ident(c)
    except Exception:  # noqa: BLE001
        return M._slug(c.get("id") or c.get("titular") or "pieza")[:70]


# ----------------------------------------------------------------------------- fundir los marcos
ORDEN_COLAS = ["calor", "noches", "lluvioso", "seco"]
ADJ = {"calor": "más cálido", "noches": "de noches más cálidas", "lluvioso": "más lluvioso", "seco": "más seco"}
SUJ = {"anio": ("{y} va como el año {adj}", "{y} ha sido el año {adj}"), "estacion": ("{est} va como la estación {adj}", "{est} ha sido la estación {adj}"),
       "mes": ("{mes} va como el mes {adj}", "{mes} ha sido el mes {adj}")}


def _adj_en_sujeto(cola: str) -> str:
    # «el año más cálido», «el año de noches más cálidas», «el año más lluvioso», «el año más seco»
    return ADJ[cola]


def _periodo_texto(c: dict) -> tuple[str, str]:
    """(«2026», «el año») / («el otoño de 2026», «la estación») / («noviembre de 2026», «el mes») para el titular fundido."""
    per = c.get("periodo") or (c.get("marco") or {}).get("periodo")
    ini = _fecha_iso((c.get("clave") or {}).get("periodo")) or str(c.get("fecha_dato"))[:10]
    d = date.fromisoformat(ini)
    if per == "anio":
        return str(d.year), "año"
    if per == "estacion":
        est = M.ESTACION_TXT[d.month]
        return f"el {est} de {d.year}", "estación"
    return f"{M.MESES[d.month - 1]} de {d.year}", "mes"


def titular_fundido(lider: dict, otras: list[dict]) -> str:
    """«2026 va como el año más cálido en 24 de 39 capitales; en 29, también el de noches más cálidas»."""
    per, tipo = _periodo_texto(lider)
    cola = lider["cola"]
    cerrado = bool((lider.get("marco") or {}).get("cerrado"))
    m = lider["marco"]
    # sujeto
    adj = ADJ[cola]
    if tipo == "año":
        sujeto = f"{per} {'ha sido' if cerrado else 'va como'} el año {adj}"
    elif tipo == "estación":
        sujeto = f"{per[0].upper() + per[1:]} {'ha sido' if cerrado else 'va como'} el más {adj.replace('más ', '')}" if cola in ("calor", "lluvioso", "seco") else \
            f"{per[0].upper() + per[1:]} {'ha sido' if cerrado else 'va como'} el {adj}"
    else:
        sujeto = f"{per[0].upper() + per[1:]} {'ha sido' if cerrado else 'va como'} el mes {adj}"
    t = f"{sujeto} en {m['n_primeros']} de {m['total']} capitales"
    ext = []
    for o in otras:
        mo = o["marco"]
        det = f"el {ADJ[o['cola']]}" if o["cola"] != "noches" else "el de noches más cálidas"
        ext.append(f"en {mo['n_primeros']}{'' if mo['total'] == m['total'] else ' de ' + str(mo['total'])}, también {det}")
    if ext:
        t += "; " + "; ".join(ext)
    return t


def fundir_marcos(cands: list[dict]) -> list[dict]:
    """Los marcos nacionales de un mismo periodo (calor y noches del año, de la estación o del mes) se emiten como una sola pieza; las variantes
    quedan como `miembros`. Se hace sobre candidatos ya puntuados, sin tocar la lista original: el resto (marcos de una capital, hallazgos,
    noticias) pasa tal cual."""
    grupos: dict[tuple, list[dict]] = {}
    resto = []
    for c in cands:
        if c.get("tipo_mesa") == "marco_nacional" and c.get("marco"):
            grupos.setdefault((c["marco"].get("periodo"), (c.get("clave") or {}).get("periodo")), []).append(c)
        else:
            resto.append(c)
    fundidas = []
    for _k, g in grupos.items():
        g = sorted(g, key=lambda c: ORDEN_COLAS.index(c["cola"]) if c.get("cola") in ORDEN_COLAS else 9)
        lider = g[0]
        if len(g) == 1:
            x = dict(lider)
            x.update({"fundida": False, "miembros_marco": [], "familia": "marco"})
            fundidas.append(x)
            continue
        x = dict(lider)
        x["titular"] = titular_fundido(lider, g[1:])
        x["fundida"] = True
        x["familia"] = "marco"
        x["miembros_marco"] = [{"cola": c["cola"], "n_primeros": c["marco"]["n_primeros"], "total": c["marco"]["total"], "id": _id_de(c),
                                "titular": c["titular"], "puntos": _puntos(c)} for c in g]
        x["puntuacion"] = max((c["puntuacion"] for c in g), key=lambda p: p["puntos"])
        x["_miembros_fundidos"] = g
        fundidas.append(x)
    return resto + fundidas


# ----------------------------------------------------------------------------- sello Excepcional
RECORDS_TIPOS = ("record_mes", "record_fecha", "record_absoluto", "record", "racha")


def motivo_excepcional(c: dict) -> str | None:
    """Sello Excepcional: el mismo criterio que `portada_prensa.sello_de` (emergencia, o los cinco criterios de la mesa con 55 puntos o más).
    Los marcos de año, estación o mes nunca lo llevan (decisión de David, 30-11-2026)."""
    if c.get("tipo_mesa") in ("marco_nacional", "marco_capital") or c.get("tipo") in ("antes_raro", "temporada", "temporada_tropical") or c.get("fundida"):
        return None
    if (c.get("rasgos") or {}).get("emergencia"):
        return "aviso rojo de AEMET o 200 l/m² o más en un día"
    p = c.get("puntuacion") or {}
    if p.get("portada") and p.get("puntos", 0) >= 55:
        return "cumple los cinco criterios de la mesa con 55 puntos o más"
    return None


# ----------------------------------------------------------------------------- tarjetas
def tarjeta(c: dict, hoy: date, familia: str | None = None) -> dict:
    """Tarjeta de «otras historias» y pieza grande de `hoy.abre`: cifra grande, titular, una línea y «dato hasta»."""
    o = c.get("_orig") or {}
    fam = familia or familia_de(c)
    ident = _id_de(c)
    noticia = c.get("noticia_id") or o.get("id")
    t = {"id": ident, "familia": fam, "origen": c.get("origen"), "tipo": c.get("tipo_mesa") or c.get("tipo"), "titular": c.get("titular"),
         "cifra_grande": _cifra_grande(c), "linea": _primera_frase(c.get("entradilla") or o.get("entradilla") or o.get("subtitulo") or ""), "dato_hasta": _fecha_dato(c),
         "puntos": round(_puntos(c), 1), "noticia_id": noticia, "enlace": f"/prensa/noticia/{noticia}/" if noticia else None,
         "kicker": c.get("kicker") or o.get("kicker"), "fuente": c.get("fuente") or ""}
    if c.get("fundida"):
        t["miembros"] = c.get("miembros_marco") or []
    return t


# ----------------------------------------------------------------------------- historial (regla de variedad)
def _entradas(estado_te: dict, rol: str) -> list[dict]:
    return [e for e in (estado_te.get("historial") or []) if e.get("rol") == rol]


def bloqueadas(estado_te: dict, rol: str, hoy: date) -> dict[str, str]:
    """{familia: fecha} que ya abrió `hoy` / encabezó `otras` en los seis días anteriores (con hoy, siete). El sello Excepcional no bloquea."""
    ini = str(hoy - timedelta(days=VENTANA_DIAS - 1))
    out = {}
    for e in _entradas(estado_te, rol):
        if ini <= e.get("fecha", "") < str(hoy) and not e.get("excepcional"):
            out[e["familia"]] = max(out.get(e["familia"], ""), e["fecha"])
    return out


def anotar(estado_te: dict, hoy: date, rol: str, familia: str, ident: str, excepcional: bool) -> None:
    h = [e for e in (estado_te.get("historial") or []) if not (e.get("fecha") == str(hoy) and e.get("rol") == rol)]
    h.append({"fecha": str(hoy), "rol": rol, "familia": familia, "id": ident, "excepcional": bool(excepcional)})
    corte = str(hoy - timedelta(days=HISTORIAL_DIAS))
    estado_te["historial"] = sorted([e for e in h if e["fecha"] >= corte], key=lambda e: (e["fecha"], e["rol"]))


# ----------------------------------------------------------------------------- hoy
def _casilla_prevision(viene: dict, hoy: date) -> dict | None:
    pv = (viene or {}).get("prevision") or {}
    ds = pv.get("desviaciones") or []
    if not ds:
        return None
    d = max(ds, key=lambda x: abs(x.get("desv") or 0))
    f = date.fromisoformat(d["fecha"])
    por = "por encima" if d["desv"] > 0 else "por debajo"
    return {"id": "prevision", "familia": "prevision", "etiqueta": "Previsión que se desvía de lo normal", "valor": f"{_sig(d['desv'])} °C",
            "texto": f"{d['ciudad']}: la {d['variable']} prevista para el {B.dia_mes_es(f)} es de {_num_es(d['prevista'], 0)} °C, {_num_es(abs(d['desv']))} °C {por} "
                     f"de la normal de 1991-2020 ({_num_es(d['normal'], 0)} °C).",
            "fecha_dato": _fecha_iso(pv.get("emitida")) or str(hoy), "provisional": True, "provisional_motivo": "es una previsión, no una medida",
            "fuente": "Previsión de modelos (Open-Meteo) frente a la normal 1991-2020"}


def _casilla_extremos(espana: dict) -> dict | None:
    cs = {c["id"]: c for c in (espana or {}).get("cifras", []) if c.get("estado") in ("ok", "ultima")}
    tx, tn = cs.get("tmax_red"), cs.get("tmin_red")
    if not (tx or tn):
        return None
    partes = [c["texto"].rstrip(".") for c in (tx, tn) if c]
    fecha = max(c["fecha_dato"] for c in (tx, tn) if c and c.get("fecha_dato"))
    return {"id": "extremos_ayer", "familia": "records", "etiqueta": "Extremos de ayer", "valor": " / ".join(c["valor"].replace("-", "−") for c in (tx, tn) if c),
            "texto": ". ".join(partes) + ".", "fecha_dato": fecha, "provisional": True, "provisional_motivo": "observación de tiempo real, sin validar",
            "fuente": "AEMET, observación de tiempo real (sin validar)"}


def _casilla_lluvia(hoy_json: dict, espana: dict, hoy: date) -> dict | None:
    for h in (hoy_json or {}).get("historias") or []:
        if h.get("tipo") == "lluvia_semana" and h.get("cifras"):
            cf = h["cifras"][0]
            return {"id": "lluvia_7_dias", "familia": "agua", "etiqueta": "Mayor lluvia de 7 días", "valor": cf["n"], "texto": h.get("titular", "").rstrip(".") + ".",
                    "fecha_dato": _fecha_iso(h.get("fecha")) or str(hoy), "provisional": True, "provisional_motivo": "observación de AEMET sin validar",
                    "fuente": "AEMET, observación de tiempo real (sin validar)", "noticia_id": h.get("id")}
    c = next((c for c in (espana or {}).get("cifras", []) if c.get("id") == "lluvia_24h" and c.get("estado") in ("ok", "ultima")), None)
    if c:
        return {"id": "lluvia_24_horas", "familia": "agua", "etiqueta": "Mayor lluvia en 24 horas", "valor": c["valor"], "texto": c["texto"], "fecha_dato": c.get("fecha_dato"),
                "provisional": bool(c.get("provisional", True)), "provisional_motivo": "observación de tiempo real, sin validar" if c.get("provisional", True) else "",
                "fuente": c.get("fuente", "AEMET")}
    return None


def _casilla_mar(espana: dict, hoy: date) -> dict | None:
    c = next((c for c in (espana or {}).get("cifras", []) if c.get("id") == "mediterraneo" and c.get("estado") in ("ok", "ultima")), None)
    if not c:
        return None
    f = _fecha_iso(c.get("fecha_dato"))
    prov = bool(f and (hoy - date.fromisoformat(f)).days <= 14)
    return {"id": "mar", "familia": "mar", "etiqueta": "Mediterráneo", "valor": c["valor"], "texto": c["texto"], "fecha_dato": f, "provisional": prov,
            "provisional_motivo": "dato preliminar de NOAA, que se revisa al cabo de unas dos semanas" if prov else "",
            "fuente": c.get("fuente", "NOAA OISST v2.1")}


def bloque_hoy(hoy: date, espana: dict, viene: dict, hoy_json: dict, pool: list[dict], estado_te: dict, raiz: Path | None = None) -> dict:
    """Franja de 3 o 4 casillas y, si hay una pieza Excepcional, la pieza que abre la página. La casilla que abre se elige con la regla de variedad."""
    casillas = [c for c in (_casilla_prevision(viene, hoy), _casilla_extremos(espana), _casilla_lluvia(hoy_json, espana, hoy), _casilla_mar(espana, hoy)) if c]
    if len(casillas) < 3:                      # relleno: reserva de embalses y avisos, que nunca faltan
        for c in (espana or {}).get("cifras", []):
            if c["id"] in ("embalses", "avisos") and c.get("estado") in ("ok", "ultima") and len(casillas) < 3:
                casillas.append({"id": c["id"], "familia": "agua" if c["id"] == "embalses" else "emergencia", "etiqueta": c["etiqueta"], "valor": c["valor"],
                                 "texto": c["texto"], "fecha_dato": c.get("fecha_dato"), "provisional": False, "provisional_motivo": "", "fuente": c.get("fuente", "")})
    # pieza Excepcional: abre la página en grande y la franja va debajo
    exc = [(motivo_excepcional(c), c) for c in pool]
    exc = [(m, c) for m, c in exc if m and not c.get("fundida")]
    exc.sort(key=lambda t: (0 if (t[1].get("rasgos") or {}).get("emergencia") else 1, -_puntos(t[1])))
    abre = None
    if exc:
        m, c = exc[0]
        abre = tarjeta(c, hoy)
        abre.update({"sello": "excepcional", "sello_texto": "Excepcional", "motivo": m, "grande": True, "provisional": (c.get("rasgos") or {}).get("calidad") != "validado"})
    # 2-12-2026: casilla nueva, siempre la primera (sale de docs/huella/index.json); sin sello Excepcional por sí sola. La franja sigue en 4 casillas:
    # la de huella y las 3 primeras de las de siempre, ordenadas con la regla de variedad.
    huella_cas = None
    if raiz is not None:
        try:
            import huella_parte as HP
            huella_cas = HP.casilla_espana(raiz, hoy)
        except Exception as e:  # noqa: BLE001
            print(f"hoy (huella): {type(e).__name__}: {e}", file=sys.stderr)
    # la regla de variedad decide qué casilla va primera
    bloq = bloqueadas(estado_te, "hoy", hoy)
    orden = list(casillas)
    regla = {"ventana_dias": VENTANA_DIAS, "aplicada": True, "bloqueadas": sorted(bloq)}
    if orden and abre is None:
        libres = [c for c in orden if c["familia"] not in bloq]
        if libres:
            cab = libres[0]
        else:
            cab = min(orden, key=lambda c: bloq.get(c["familia"], ""))
            regla["aplicada"] = False
            regla["motivo"] = "las familias de las casillas ya abrieron la franja en los últimos siete días"
        orden.remove(cab)
        orden.insert(0, cab)
    if huella_cas:
        regla["casilla_fija"] = huella_cas["id"]
        orden = [huella_cas] + [c for c in orden if c["id"] != huella_cas["id"]]
    fechas = [c["fecha_dato"] for c in orden if c.get("fecha_dato")] + ([abre["dato_hasta"]] if abre and abre.get("dato_hasta") else [])
    return {"dato_hasta": max(fechas) if fechas else None, "abre": abre, "casillas": orden[:4], "regla_variedad": regla,
            "texto_provisional": "provisional = sin validar por el organismo que publica el dato"}


# ----------------------------------------------------------------------------- otras historias
def bloque_otras(hoy: date, pool: list[dict], estado_te: dict, familia_semana: str | None, abre_id: str | None, avance: dict | None) -> dict:
    """Hasta cuatro piezas, una por familia, sin la familia de la historia de la semana (salvo el avance «próxima semana», aparte) y sin la pieza que
    abre `hoy`. Regla de variedad: la misma familia no encabeza dos veces en siete días, salvo sello Excepcional."""
    mejor: dict[str, dict] = {}
    for c in sorted(pool, key=lambda c: -_puntos(c)):
        fam = familia_de(c)
        fd = _fecha_dato(c)
        if fam == familia_semana or not c.get("titular"):
            continue
        if not _rigor(c):
            continue
        if fd and (hoy - date.fromisoformat(fd)).days > EDAD_MAX_OTRAS:
            continue
        if abre_id and _id_de(c) == abre_id:
            continue
        mejor.setdefault(fam, c)
    orden = sorted(mejor.items(), key=lambda kv: -_puntos(kv[1]))
    bloq = bloqueadas(estado_te, "otras", hoy)
    regla = {"ventana_dias": VENTANA_DIAS, "aplicada": True, "bloqueadas": sorted(bloq)}
    cab = None
    for fam, c in orden:
        if fam not in bloq or motivo_excepcional(c):
            cab = (fam, c)
            break
    if cab is None and orden:
        cab = min(orden, key=lambda kv: bloq.get(kv[0], ""))
        regla.update(aplicada=False, motivo="las familias disponibles ya encabezaron «otras historias» en los últimos siete días")
    resto = [kv for kv in orden if cab is None or kv[0] != cab[0]]
    seleccion = ([cab] if cab else []) + resto
    tarjetas = []
    for i, (fam, c) in enumerate(seleccion[:MAX_OTRAS]):
        t = tarjeta(c, hoy, fam)
        t["cabeza"] = i == 0
        tarjetas.append(t)
    return {"dato_hasta": max([t["dato_hasta"] for t in tarjetas if t.get("dato_hasta")] or [None]) if tarjetas else None, "piezas": tarjetas,
            "avance_proxima_semana": avance, "excluida": {"familia": familia_semana, "motivo": "es la de la historia de la semana"}, "regla_variedad": regla}


def _rigor(c: dict) -> bool:
    t = c.get("titular") or ""
    if re.search(r"hist[óo]ric|sin precedentes", t, re.I):
        return False
    if re.search(r"\b(el|la|los|las) m[áa]s\b", t, re.I):
        comp = c.get("comparacion") or {}
        if comp and comp.get("puesto") not in (None, 1):
            return False
    return True


# ----------------------------------------------------------------------------- historia de la semana
def regla_de_la_semana(hoy: date, estado_te: dict) -> tuple[str, date, list[str]]:
    """(regla, lunes, rueda). Función del lunes de la semana y del estado guardado: no cambia entre lunes y domingo."""
    rueda = [r for r in (estado_te.get("rueda") or CALENDARIO) if isinstance(r, str)] or list(CALENDARIO)
    lunes = lunes_de(hoy)
    prev = estado_te.get("historia_semana") or {}
    if prev.get("regla") in rueda and prev.get("lunes"):
        pl = date.fromisoformat(prev["lunes"])
        if pl == lunes:
            return prev["regla"], lunes, rueda
        if pl < lunes:
            sem = (lunes - pl).days // 7
            return rueda[(rueda.index(prev["regla"]) + sem) % len(rueda)], lunes, rueda
    sem = (lunes - lunes_de(ANCLA_LUNES)).days // 7
    return rueda[sem % len(rueda)], lunes, rueda


def _historia_json(raiz: Path, hid: str) -> dict | None:
    return _leer(raiz / "docs" / "prensa" / "noticias" / "historias" / f"{hid}.json")


def bloque_historia_semana(hoy: date, raiz: Path, estado_te: dict, fichas: dict) -> tuple[dict | None, dict]:
    """(bloque, historia_semana_del_estado). Si la historia de la regla no existe (aún no hay año cerrado, ficha rota), pasa a la siguiente de la rueda
    y lo dice en `aviso`; lo que sale se guarda para toda la semana."""
    regla, lunes, rueda = regla_de_la_semana(hoy, estado_te)
    prevista = regla
    aviso = None
    i = rueda.index(regla)
    for k in range(len(rueda)):
        cand = rueda[(i + k) % len(rueda)]
        if cand in fichas and _historia_json(raiz, fichas[cand]["noticia_id"]):
            regla = cand
            break
    else:
        return None, {"lunes": str(lunes), "regla": prevista}
    if regla != prevista:
        aviso = f"la ficha de {prevista} no está disponible: esta semana sale {regla}"
    hid = fichas[regla]["noticia_id"]
    h = _historia_json(raiz, hid)
    sig = rueda[(rueda.index(regla) + 1) % len(rueda)]
    avance = None
    if sig in fichas:
        hs = _historia_json(raiz, fichas[sig]["noticia_id"])
        if hs:
            avance = {"regla": sig, "familia": "generaciones", "etiqueta": "Próxima semana", "titular": (hs.get("texto") or {}).get("titular"),
                      "desde": str(lunes + timedelta(days=7)), "noticia_id": fichas[sig]["noticia_id"]}
    tabla = dict(h.get("tabla") or {})
    tabla["filas"] = [dict(f, enlace=f"/prensa/noticia/{hid}/{f['slug']}/") for f in (tabla.get("filas") or [])]
    cifras = (h.get("cifras") or [])[:3]
    bloque = {"semana": {"desde": str(lunes), "hasta": str(lunes + timedelta(days=6))}, "regla": regla, "familia": "generaciones", "id": hid, "noticia_id": hid,
              "enlace": f"/prensa/noticia/{hid}/", "titular": (h.get("texto") or {}).get("titular"), "entradilla": (h.get("texto") or {}).get("entradilla"),
              "cifras": cifras, "frase_citar": h.get("frase_citar") or h.get("cita"), "grafico": h.get("grafico"), "tabla": tabla,
              "metodo": h.get("metodo"), "limites": h.get("limites") or [], "desarrollo": h.get("desarrollo") or [], "dato_hasta": None if h.get("periodo") else _fecha_iso(h.get("actualizada")),
              "periodo": h.get("periodo"), "revision": h.get("revision"),
              "provisional": bool(h.get("provisional")), "fuente": h.get("fuentes"), "licencia": "CC BY 4.0",
              "botones": ["copiar_titular", "png", "csv", "insertar"], "proxima_semana": avance, "aviso": aviso}
    return bloque, {"lunes": str(lunes), "regla": regla, "prevista": prevista, "id": hid, "siguiente": sig}


# ----------------------------------------------------------------------------- tu provincia
INDICADORES = (("G4", "d30", "d30_antes", "d30_ahora", "días de 30 °C", 0), ("G5", "noches", "noches_antes", "noches_ahora", "noches de 20 °C", 1),
               ("G5", "heladas", "heladas_antes", "heladas_ahora", "días de helada", 1))


def _fmt(x, d) -> str:
    return _num_es(x, d) if d else str(int(round(x))).replace("-", "−")


def cumple_minimos(antes: float, ahora: float) -> bool:
    """El valor antiguo o el reciente es de 5 o más y la diferencia es de 5 o más (así no sale «de 0,1 a 0,2 noches»)."""
    return max(antes, ahora) >= MIN_PROV and abs(ahora - antes) >= MIN_PROV


def _cod_prov(ref: dict, ent: str) -> str | None:
    p = ((ref.get("estaciones") or {}).get(ent) or {}).get("prov") or ""
    return p.split(":")[-1] or None


def _slug_estaciones(raiz: Path, fichas: dict) -> dict:
    """{(regla, ent): slug de la versión por estación} leyendo las historias que escribe ficha_cambio (`provincias[slug].ent`)."""
    out = {}
    for regla, f in (fichas or {}).items():
        h = _historia_json(raiz, f["noticia_id"]) or {}
        for s, v in (h.get("provincias") or {}).items():
            if v.get("ent"):
                out[(regla, v["ent"])] = s
    return out


def _gen_por_provincia(raiz: Path, fichas: dict) -> tuple[dict, dict, dict, dict, set]:
    """Piezas de generaciones (G4, G5) por estación que pasan los mínimos, agrupadas por provincia y ordenadas por cambio. Devuelve
    (generaciones.json, referencias, {ent: {regla: pieza}}, {cod: [item]}, {cod con alguna estación con serie})."""
    gen = _leer(raiz / "docs" / "prensa" / "almacen" / "generaciones.json", {}) or {}
    try:
        with gzip.open(raiz / "docs" / "prensa" / "referencias" / "generaciones.json.gz", "rt", encoding="utf-8") as fh:
            ref = json.load(fh)
    except Exception:  # noqa: BLE001
        ref = {}
    pa = gen.get("periodo_antiguo") or ref.get("periodo_antiguo") or [1961, 1990]
    pr = gen.get("periodo_reciente") or ref.get("periodo_reciente") or [2011, 2025]
    periodo = f"{pa[0]}-{pa[1]} frente a {pr[0]}-{pr[1]}"
    piezas = [p for p in gen.get("piezas", []) if p.get("ambito") == "estacion"]
    por_ent: dict[str, dict] = {}
    for p in piezas:
        por_ent.setdefault(p["ent"], {})[p["regla"]] = p
    slugs = _slug_estaciones(raiz, fichas)
    nombres = {cod: nombre for cod, _s, nombre in B.PROVINCIAS}
    por_cod: dict[str, list] = {}
    con_serie = set()
    for ent in por_ent:
        cod = _cod_prov(ref, ent)
        if not cod:
            continue
        for regla, ci, ka, kn, etiq, dec in INDICADORES:
            p = por_ent[ent].get(regla)
            if not p or p["cifra"].get(ka) is None or p["cifra"].get(kn) is None:
                continue
            con_serie.add(cod)
            a, n = p["cifra"][ka], p["cifra"][kn]
            if not cumple_minimos(a, n):
                continue
            hid = (fichas.get(regla) or {}).get("noticia_id")
            sl = slugs.get((regla, ent))
            por_cod.setdefault(cod, []).append({
                "orden": (abs(n - a), -INDICADORES.index((regla, ci, ka, kn, etiq, dec))), "regla": regla, "indicador": ci, "ent": ent, "etiq": etiq, "dec": dec,
                "titular": f"{nombres.get(cod, cod)}: de {_fmt(a, dec)} a {_fmt(n, dec)} {etiq} al año", "entradilla": p["frase"], "antes": a, "ahora": n,
                "estacion": p.get("estacion"), "fuente": f"AEMET, series diarias validadas ({periodo})", "periodo": periodo, "revision": "al cerrar el año",
                "ficha": f"/prensa/noticia/{hid}/{sl}/" if (hid and sl) else None})
    for cod in por_cod:
        por_cod[cod].sort(key=lambda g: g["orden"], reverse=True)
    return gen, ref, por_ent, por_cod, con_serie


def bloque_tu_provincia(hoy: date, raiz: Path, provs: dict, fichas: dict, cands: list | None = None, hoy_json: dict | None = None,
                        estado_te: dict | None = None) -> dict:
    """Titular de cada provincia: lo más reciente que sea noticia (scripts/provincia_fresca.py, 1-12-2026). Las piezas de generaciones dejan de titular
    salvo como respaldo y van al bloque `contexto`. Conserva todas las claves anteriores de cada provincia y añade `novedad`, `dias_titular`,
    `es_noticia`, `respaldo`, `alternativas` y `contexto`. El estado va en estado_te["tu_provincia"] (mesa_emitidos.json)."""
    import provincia_fresca as PF
    gen, ref, por_ent, gen_cod, con_serie = _gen_por_provincia(raiz, fichas)
    st = (estado_te if estado_te is not None else {}).setdefault("tu_provincia", {})
    st["version"] = PF.VERSION
    previo = st.get("dias") or {}
    ayer_tit = {}
    for d in sorted(previo):
        if d < str(hoy):
            ayer_tit = previo[d]
    try:
        estaciones = PF.estaciones_provincia(raiz, hoy)
    except Exception:  # noqa: BLE001
        estaciones = {}
    try:
        hist = PF.piezas_historias(raiz, hoy_json or {}, hoy)
    except Exception:  # noqa: BLE001
        hist = {}
    try:
        mesa = PF.piezas_mesa(raiz, cands or [], hoy)
    except Exception:  # noqa: BLE001
        mesa = {}
    por_slug_old = (provs or {}).get("por_slug") or {}
    out, elegidos, usados, usos_tipo = {}, {}, set(), {}
    n_gen = n_sin_serie = n_sin_cambio = 0
    sin_fresco, sin_estacion_ref = [], []
    limite_fresco = hoy - timedelta(days=PF.FRESCO_DIAS)
    for cod, slug, nombre in B.PROVINCIAS:
        old = por_slug_old.get(slug) or {}
        est = estaciones.get(cod)
        if not est:
            sin_estacion_ref.append(slug)
        piezas = []
        for fn in ((lambda: PF.piezas_periodo(est, hoy, raiz, slug)) if est else None, (lambda: PF.piezas_racha(est, hoy, raiz, slug)) if est else None):
            if fn:
                try:
                    piezas += fn()
                except Exception as e:  # noqa: BLE001
                    print(f"tu_provincia {slug}: {type(e).__name__}: {e}", file=sys.stderr)
        piezas += mesa.get(cod, []) + hist.get(cod, [])
        try:
            piezas += PF.piezas_sequia_embalses(raiz, slug, nombre, any(p["tipo"] == "embalses" for p in hist.get(cod, [])))
        except Exception as e:  # noqa: BLE001
            print(f"tu_provincia {slug} (sequía/embalses): {type(e).__name__}: {e}", file=sys.stderr)
        gens = gen_cod.get(cod, [])
        piezas += PF.piezas_generaciones(gens)
        try:                          # 2-12-2026: piezas de huella (solo entran por la regla añadida de elegir)
            import huella_parte as HP
            piezas += [p for p in (HP.pieza_huella_dia(PF, raiz, slug, nombre, hoy), HP.pieza_huella_30(PF, raiz, slug, nombre, hoy)) if p]
        except Exception as e:  # noqa: BLE001
            print(f"tu_provincia {slug} (huella): {type(e).__name__}: {e}", file=sys.stderr)
        # una clave por pieza (si dos fuentes dan la misma, se queda la primera)
        vistas, uniq = set(), []
        for p in piezas:
            if p["clave"] not in vistas:
                vistas.add(p["clave"])
                uniq.append(p)
        piezas = uniq
        vis = st.setdefault("vistos", {}).setdefault(slug, {})
        for p in piezas:
            p["novedad"] = PF.novedad(vis, p, hoy)
        tit, resto, info = PF.elegir(slug, piezas, hoy, st, usados, usos_tipo)
        if not any((PF._d(p.get("dato_hasta")) or date(1900, 1, 1)) >= limite_fresco for p in piezas):
            sin_fresco.append(slug)
        item = {"slug": slug, "cod": cod, "nombre": nombre, "url": f"/prensa/?provincia={slug}", "url_completa": f"{URL_BASE}/prensa/?provincia={slug}"}
        ctx_g = next((g for g in gens if not tit or tit.get("origen") != "generaciones" or tit.get("gen") is not g), None)
        if gens:
            n_gen += 1
        else:
            n_sin_serie += 0 if cod in con_serie else 1
            n_sin_cambio += 1 if cod in con_serie else 0
        if tit is None:      # sin ninguna pieza: el respaldo de siempre
            r = old.get("titular_de_respaldo") or old.get("dato_del_dia") or {}
            tit = PF.pieza(clave="respaldo", origen=r.get("origen") or "respaldo", tipo="respaldo",
                           titular=r.get("titular") or f"{nombre}: datos climáticos de la provincia, con series de AEMET y comparación",
                           entradilla=r.get("entradilla", ""), dato_hasta=r.get("dato_hasta"), fuente=r.get("fuente"), enlace=f"/prensa/{slug}/", respaldo=True)
            tit["novedad"] = PF.novedad(vis, tit, hoy)
        usados.add(tit["titular"])
        usos_tipo[tit.get("tipo")] = usos_tipo.get(tit.get("tipo"), 0) + 1
        elegidos[slug] = tit
        g = tit.get("gen") if tit.get("origen") == "generaciones" else None
        item.update({"titular": tit["titular"], "entradilla": tit["entradilla"], "origen": tit["origen"], "tipo": tit["tipo"],
                     "dato_hasta": tit.get("dato_hasta"), "fuente": tit.get("fuente"), "sin_serie_larga": not gens,
                     "enlaces": {"ficha": tit.get("enlace") or f"/prensa/{slug}/", "medio": f"/prensa/?provincia={slug}"},
                     "es_noticia": bool(tit.get("es_noticia")) and not tit.get("respaldo"), "respaldo": bool(tit.get("respaldo")),
                     "eleccion": tit.get("motivo", ""), "rango": tit.get("rango"), "novedad": tit.get("novedad"),
                     "dias_titular": PF.dias_titulando(previo, slug, tit["clave"], hoy), "cambia_respecto_a_ayer": (ayer_tit.get(slug) or {}).get("clave") != tit["clave"]})
        try:                          # dato fijo de ayer: va aunque el titular sea otro
            import huella_parte as HP
            item["clima_ayer"] = HP.clima_ayer(raiz, slug, hoy)
        except Exception as e:  # noqa: BLE001
            item["clima_ayer"] = {"fecha": None, "sin_dato": True, "error": f"{type(e).__name__}: {str(e)[:100]}"}
        if tit.get("origen") == "huella_parte":
            item["ficha"] = tit.get("ficha")
            item["huella"] = True
        item.update({"regla": None, "estacion": None, "antes": None, "ahora": None, "indicador": None})   # claves de siempre, vacías si no es de generaciones
        item.update({"periodo": None, "revision": None})        # 2-12-2026: siempre presentes (antes solo con titular de generaciones), nulas si no lo es
        if g:
            item.update({"regla": g["regla"], "estacion": g.get("estacion"), "antes": g["antes"], "ahora": g["ahora"], "indicador": g["indicador"],
                         "periodo": g["periodo"], "revision": g["revision"], "dato_hasta": None})
        if not gens:
            item["motivo_sin_serie"] = ("sin estación de AEMET con serie suficiente" if cod not in con_serie else
                                        "ninguna estación pasa los mínimos de cambio (5 o más y 5 días o más)")
        # cifras: las de la pieza que titula, y después las de siempre
        base = (_cuatro_cifras(cod, gens[0]["ent"], por_ent, gens[0]["antes"], gens[0]["ahora"], gens[0]["indicador"], gens[0]["etiq"], gens[0]["dec"], old, ref)
                if gens else (old.get("cifras") or []))
        cf, ls = [], set()
        for c in list(tit.get("cifras") or []) + list(base):
            if c.get("l") not in ls:
                ls.add(c.get("l"))
                cf.append(dict(c))
        item["cifras"] = cf[:4]
        item["alternativas"] = [PF.publica(p, hoy) for p in resto if not (p.get("origen") == "generaciones" and ctx_g is not None and p.get("gen") is ctx_g)][:PF.MAX_ALTERNATIVAS]
        item["n_alternativas"] = len(item["alternativas"])
        item["contexto"] = ({"titular": ctx_g["titular"], "entradilla": ctx_g["entradilla"], "regla": ctx_g["regla"], "estacion": ctx_g.get("estacion"),
                             "antes": ctx_g["antes"], "ahora": ctx_g["ahora"], "indicador": ctx_g["indicador"], "periodo": ctx_g["periodo"],
                             "revision": ctx_g["revision"], "fuente": ctx_g["fuente"], "enlace": ctx_g.get("ficha")} if ctx_g else None)
        out[slug] = item
    PF.guardar_dia(st, hoy, elegidos)
    cambian = sum(1 for v in out.values() if v["cambia_respecto_a_ayer"])
    fechas = [v["dato_hasta"] for v in out.values() if v.get("dato_hasta")]
    return {"dato_hasta": max(fechas) if fechas else gen.get("datos_hasta"), "n": len(out), "con_generaciones": n_gen, "sin_estacion": n_sin_serie,
            "sin_cambio_suficiente": n_sin_cambio, "minimos": {"valor": MIN_PROV, "diferencia": MIN_PROV},
            "eleccion": {"version": PF.VERSION, "regla": "lo más reciente que sea noticia; a igualdad de fecha, más rango; máximo 3 días seguidos con la misma cifra; si el titular tiene el dato de más de 3 días y la huella de ayer o de los últimos 30 días es noticia, titula la huella",
                         "noticias": sum(1 for v in out.values() if v["es_noticia"]), "respaldo": sum(1 for v in out.values() if v["respaldo"]),
                         "cambian_respecto_a_ayer": cambian, "sin_nada_fresco_7_dias": sin_fresco, "sin_estacion_de_referencia": sin_estacion_ref,
                         "titulan_huella": sum(1 for v in out.values() if v.get("huella")),
                         "con_clima_ayer_de_ayer": sum(1 for v in out.values() if (v.get("clima_ayer") or {}).get("es_de_ayer"))},
            "por_slug": out}


def _cuatro_cifras(cod, ent, por_ent, a, n, ci_titular, etiq, dec, old, ref) -> list[dict]:
    """Cuatro cifras detrás del titular: otra de generaciones, récords de calor y frío del año, % de días anormalmente cálidos y embalses."""
    cf = []
    # 1 · otra cifra de generaciones (la de más cambio de las otras dos, aunque no pase los mínimos)
    otras = []
    for regla, ci, ka, kn, et, d in INDICADORES:
        if ci == ci_titular:
            continue
        p = por_ent.get(ent, {}).get(regla)
        if p and p["cifra"].get(ka) is not None and p["cifra"].get(kn) is not None:
            otras.append((abs(p["cifra"][kn] - p["cifra"][ka]), p["cifra"][ka], p["cifra"][kn], et, d, p))
    if otras:
        _d, x, y, et, d, p = max(otras, key=lambda t: t[0])
        cf.append({"n": f"{_fmt(x, d)} → {_fmt(y, d)}", "l": f"{et} al año, 1961-1990 frente al periodo reciente", "tono": "calor", "dato_hasta": None,
                   "periodo": "1961-1990 frente a 2011-2025", "revision": "al cerrar el año"})
    # 2 · récords de calor y de frío en lo que va de año (G1 de la misma estación; si no, otra de la provincia)
    def pieza(regla):
        p = por_ent.get(ent, {}).get(regla)
        if p:
            return p
        for e2 in [e for e, v in por_ent.items() if _cod_prov(ref, e) == cod]:
            if por_ent[e2].get(regla):
                return por_ent[e2][regla]
        return None
    g1 = pieza("G1")
    if g1:
        c = g1["cifra"]
        cf.append({"n": f"{c['calor']} y {c['frio']}", "l": f"récords diarios de calor y de frío en {c['anio']} en la estación de {g1.get('estacion') or 'la provincia'}", "tono": "calor",
                   "dato_hasta": g1.get("fecha_dato")})
    g2 = pieza("G2")
    if g2:
        c = g2["cifra"]
        cf.append({"n": f"{_fmt(c['calidos_pct'], 0)} %", "l": f"de los días de {c['anio']} supera el percentil 90 de 1961-1990 (lo normal sería el 10 %) en {g2.get('estacion') or 'la provincia'}",
                   "tono": "calor", "dato_hasta": g2.get("fecha_dato")})
    # 3 · embalses (de las cifras que ya trae la provincia)
    emb = next((c for c in (old.get("cifras") or []) if c.get("tono") == "agua"), None)
    if emb:
        cf.append(dict(emb))
    for c in (old.get("cifras") or []):                    # si falta alguna, se completa con las de siempre
        if len(cf) >= 4:
            break
        if c not in cf and c.get("l") not in {x.get("l") for x in cf}:
            cf.append(dict(c))
    return cf[:4]


# ----------------------------------------------------------------------------- coherencia entre piezas de una misma estación
def coherencia_cifras(items: list[dict]) -> list[dict]:
    """Avisos de piezas que dan cifras distintas para la misma estación y el mismo concepto («San Javier lleva 329,9» y «341,7» este otoño). No
    reescribe nada: lo que sale en la portada nueva no mezcla las dos (ver `reconciliar`), y el aviso queda en portada.json para revisarlo en origen."""
    por_lugar: dict[str, list[tuple[str, str, str]]] = {}
    for it in items:
        txt = f"{it.get('titular', '')} {it.get('entradilla', '')}"
        for m in re.finditer(r"(San Javier)[^.]{0,80}?(\d{2,3},\d)\s*(?:litros|l/m²|mm)", txt):
            por_lugar.setdefault(m.group(1), []).append((m.group(2), it.get("id") or "", it.get("titular", "")[:90]))
    out = []
    for lugar, v in por_lugar.items():
        vals = sorted({x[0] for x in v})
        if len(vals) > 1:
            out.append({"lugar": lugar, "cifras": vals, "piezas": [{"id": i, "titular": t} for _v, i, t in v]})
    return out


def reconciliar(pool: list[dict], avisos_coh: list[dict]) -> list[dict]:
    """Para los lugares con cifras distintas, la portada nueva solo conserva la pieza de más puntos (la otra se queda fuera de `otras`)."""
    if not avisos_coh:
        return pool
    ids_fuera = set()
    for a in avisos_coh:
        piezas = [p["id"] for p in a["piezas"]]
        mejores = sorted((c for c in pool if _id_de(c) in piezas or (c.get("_orig") or {}).get("id") in piezas), key=lambda c: -_puntos(c))
        ids_fuera |= {_id_de(c) for c in mejores[1:]}
    return [c for c in pool if _id_de(c) not in ids_fuera]


# ----------------------------------------------------------------------------- todo junto
def construir(hoy: date, raiz: Path, cands: list[dict], espana: dict, viene: dict, provs: dict, hoy_json: dict | None, estado: dict) -> dict:
    """Devuelve {bloques: {hoy, historia_semana, otras, tu_provincia, coherencia}, estado: lo que va a mesa_emitidos.json → tres_estantes, avisos}.
    Cada bloque va aislado: si uno falla, los demás salen y el fallo queda en `avisos`."""
    te = json.loads(json.dumps(estado.get("tres_estantes") or {}))
    te.setdefault("version", VERSION)
    te.setdefault("rueda", list(CALENDARIO))
    avisos, bloques = [], {}
    pool = fundir_marcos([c for c in cands if c.get("puntuacion")])

    import ficha_cambio as FC
    try:
        fichas = FC.generar(raiz)
    except Exception as e:  # noqa: BLE001
        fichas = {}
        avisos.append(f"fichas: {type(e).__name__}: {str(e)[:140]}")

    # historia de la semana (primero: sabe qué familia no puede repetirse en «otras»)
    hs, st_hs = None, te.get("historia_semana") or {}
    try:
        hs, st_hs = bloque_historia_semana(hoy, raiz, te, fichas)
        te["historia_semana"] = st_hs
    except Exception as e:  # noqa: BLE001
        avisos.append(f"historia_semana: {type(e).__name__}: {str(e)[:140]}")
    if hs:
        bloques["historia_semana"] = hs

    # coherencia entre piezas (San Javier)
    try:
        items = [{"id": _id_de(c), "titular": c.get("titular", ""), "entradilla": c.get("entradilla", "")} for c in pool]
        coh = coherencia_cifras(items)
        bloques["coherencia"] = {"avisos": coh}
        pool = reconciliar(pool, coh)
    except Exception as e:  # noqa: BLE001
        avisos.append(f"coherencia: {type(e).__name__}: {str(e)[:140]}")

    # hoy
    abre_id = None
    try:
        h = bloque_hoy(hoy, espana, viene, hoy_json or {}, pool, te, raiz)
        bloques["hoy"] = h
        if h.get("abre"):
            abre_id = h["abre"]["id"]
            anotar(te, hoy, "hoy", h["abre"]["familia"], abre_id, True)
        elif h.get("casillas"):
            cab = next((c for c in h["casillas"] if c.get("familia") != "huella"), h["casillas"][0])
            anotar(te, hoy, "hoy", cab["familia"], cab["id"], False)
    except Exception as e:  # noqa: BLE001
        avisos.append(f"hoy: {type(e).__name__}: {str(e)[:140]}")

    # otras
    try:
        o = bloque_otras(hoy, pool, te, "generaciones" if hs else None, abre_id, (hs or {}).get("proxima_semana"))
        bloques["otras"] = o
        if o["piezas"]:
            cab = next((t for t in o["piezas"] if t.get("cabeza")), o["piezas"][0])
            exc = any(motivo_excepcional(c) for c in pool if _id_de(c) == cab["id"])
            anotar(te, hoy, "otras", cab["familia"], cab["id"], exc)
    except Exception as e:  # noqa: BLE001
        avisos.append(f"otras: {type(e).__name__}: {str(e)[:140]}")

    # tu provincia
    try:
        bloques["tu_provincia"] = bloque_tu_provincia(hoy, raiz, provs, fichas, cands, hoy_json or {}, te)
    except Exception as e:  # noqa: BLE001
        avisos.append(f"tu_provincia: {type(e).__name__}: {str(e)[:140]}")
    return {"bloques": bloques, "estado": te, "avisos": avisos, "pool": pool}
