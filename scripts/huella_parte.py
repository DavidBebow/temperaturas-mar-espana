#!/usr/bin/env python3
"""Parte diario de cambio climático · 2-12-2026 (fase 1, datos).

Convierte lo que ya calcula docs/huella/ (scripts/sala/atribucion.py) en tres cosas para la portada de /prensa/, sin cálculo nuevo y sin red:

  1. casilla_espana(raiz)       la casilla nueva de «Hoy»: «Ayer, N de 52 capitales…» (docs/huella/index.json).
  2. clima_ayer(raiz, slug)     dato fijo de cada provincia: fecha, temperatura media de ayer, nivel, frase corta, fuente y provisional.
  3. pieza_huella_dia / pieza_huella_30   dos piezas para provincia_fresca.py (solo entran en la elección con la regla añadida).

Palabras (decididas en el paso 0, ver claude/prensa-parte-diario-2026-12-02.md):
  · se habla de frecuencia («un día así se daba unas 11 veces al año en 1961-1990 y ahora unas 15») y de recuento («20 de los últimos 30 días»);
  · nunca «N veces más probable», nunca «por el cambio climático» ni «por el calentamiento»: el nivel solo filtra qué es noticia;
  · el nivel distinto de 0 existe solo si la diferencia es significativa (lo exige nivel_de() en atribucion.py; aquí se vuelve a comprobar);
  · siempre la fuente y «provisional, pendiente de validar por AEMET» mientras el día no esté validado.
"""
from __future__ import annotations

import csv
import io
import json
import math
from datetime import date, timedelta
from pathlib import Path

URL_BASE = "https://calentamientoglobal.es"
VENTANA = 31                       # días de la ventana de ±15 días: frecuencia al año = 31 · p
UMBRAL_DIAS_30 = 10                # huella_30 es noticia con 10 días o más con nivel distinto de 0 (en la misma dirección)
UMBRAL_DIAS_NIVEL3 = 3             # … o con 3 días o más de nivel 3 o superior
NIVEL_NOTICIA = 3                  # huella_dia es noticia con nivel +3 o más (o −3 o menos)
VIDA_DIAS = 2                      # el dato de huella solo es noticia si es de ayer o de anteayer
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
CLIMAS = "1961-1990"
CITA_PLANTILLA = "calentamientoglobal.es, Huella climática del día, {capital}, {fecha}, datos AEMET/ERA5, cálculo propio, CC BY 4.0."

COMO_SE_HA_CALCULADO = (
    "Se compara la temperatura media de ayer con la de los ±15 días del calendario alrededor de esa fecha en 1961-1990 y en 1996-2025 de la misma "
    "serie (estación de AEMET si cumple los mínimos; si no, reanálisis ERA5 en la celda de la capital). La frecuencia al año es la parte de esos días "
    "con una temperatura igual o más extrema que la de ayer, por 31. El nivel solo es distinto de 0 si la diferencia entre los dos climas es "
    "significativa (intervalo del 90 % por remuestreo de años); el dato del día no entra en ninguno de los dos climas."
)


# ----------------------------------------------------------------------------- utilidades
def _leer(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def num_es(x, dec=1) -> str:
    return f"{x:.{dec}f}".replace(".", ",")


def _veces(f: float) -> str:
    """Frecuencia al año con una cifra legible: «unas 11 veces al año», «una vez al año», «una vez cada 14 años»."""
    if f is None or not math.isfinite(f) or f <= 0:
        return "menos de una vez cada 1.000 años"
    if f >= 1.05:
        v = int(round(f)) if f >= 10 else round(f, 1)
        return f"unas {num_es(v) if isinstance(v, float) else v} veces al año"
    if f >= 0.95:
        return "una vez al año"
    T = 1.0 / f
    if T >= 1000:
        return "menos de una vez cada 1.000 años"
    return f"una vez cada {int(round(T)) if T >= 10 else num_es(T)} años"


def _fecha_larga(f: date) -> str:
    return f"{f.day} de {MESES[f.month - 1]} de {f.year}"


def _fecha_corta(f: date) -> str:
    return f"{f.day} de {MESES[f.month - 1]}"


def _iso(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _hash(*x) -> str:
    import hashlib
    return hashlib.sha1(json.dumps(x, ensure_ascii=False, default=str).encode()).hexdigest()[:10]


def frecuencias(tmed: dict) -> tuple[float | None, float | None, bool]:
    """(veces al año antes, veces al año ahora, es_cola). En la cola (GEV) el periodo de retorno es el del extremo anual del mes: se devuelve 1/T."""
    if not tmed:
        return None, None, False
    if tmed.get("metodo") == "gev" or tmed.get("T_tope"):
        tb, ta = tmed.get("T_antes"), tmed.get("T_ahora")
        return (1.0 / tb if tb else None), (1.0 / ta if ta else None), True
    pb, pa = tmed.get("p_antes"), tmed.get("p_ahora")
    if pb is None or pa is None:
        return None, None, False
    return VENTANA * float(pb), VENTANA * float(pa), False


def nivel_significativo(h: dict) -> int:
    """Nivel de la temperatura media de ayer, y 0 si la diferencia no es significativa (se vuelve a comprobar aquí)."""
    t = ((h or {}).get("hoy") or {}).get("tmed") or {}
    n = t.get("nivel")
    if not isinstance(n, int) or not t.get("significativo"):
        return 0
    return n


def texto_nivel(n: int) -> str:
    if n == 0:
        return "sin cambio significativo respecto a 1961-1990"
    if n > 0:
        return ("mucho más frecuente" if n >= 3 else "más frecuente") + " hoy que en 1961-1990"
    return ("mucho menos frecuente" if n <= -3 else "menos frecuente") + " hoy que en 1961-1990"


def fuente_texto(h: dict) -> str:
    """Fuente en una línea: de dónde sale el clima de referencia y de dónde el dato de ayer, y que es provisional."""
    if (h.get("tipo_fuente") == "aemet"):
        clima = f"clima de referencia: estación de AEMET de {h.get('estacion') or h.get('capital')}"
    else:
        clima = f"clima de referencia: reanálisis ERA5 (Copernicus/ECMWF) en la celda de {h.get('capital')}"
    fd = (h.get("fuente_dia") or "").strip()
    if h.get("provisional"):
        dia = "dato de ayer: reanálisis/predicción de Open-Meteo, provisional, pendiente de validar por AEMET" if "Open-Meteo" in fd or "predicción" in fd \
            else "dato de ayer: provisional, pendiente de validar por AEMET"
    else:
        dia = "dato de ayer: validado por AEMET" if h.get("tipo_fuente") == "aemet" else "dato de ayer: reanálisis ERA5"
    return f"{clima[0].upper()}{clima[1:]} · {dia}"


def lo_que_no_dice(h: dict, treinta: bool) -> list[str]:
    cap, prov = h.get("capital"), h.get("provincia") or h.get("capital")
    out = [f"Es la ciudad de {cap}, no la provincia de {prov} entera."]
    if h.get("provisional"):
        out.append("Es un dato provisional, pendiente de validar por AEMET: puede cambiar al validarse.")
    if h.get("tipo_fuente") != "aemet":
        out.append("Viene del reanálisis ERA5 en la celda de la capital, no de un termómetro: suaviza los extremos y, antes de 1979, es una retroextensión preliminar que limita el clima de 1961-1990.")
    else:
        out.append("El clima de referencia es el de la estación de AEMET de la capital; el dato de ayer, mientras no esté validado, viene de otra fuente (Open-Meteo), con posibles diferencias de décimas de grado.")
    out.append("Compara dos climas observados: no atribuye un día concreto a una causa.")
    if treinta:
        out.append("Los 30 días no son 30 muestras independientes: días seguidos se parecen. El nivel de cada día es significativo por sí solo, pero no mide cuánto más frecuente es.")
    else:
        out.append("La frecuencia es una estimación con incertidumbre; el nivel no equivale a «N veces más» y se usa solo para decidir si algo es noticia.")
    return out


def _ficha(h: dict, slug: str, f: date) -> dict:
    return {"grafico": f"{URL_BASE}/huella/graf/{slug}.svg", "csv": f"{URL_BASE}/huella/csv/{slug}.csv",
            "cita": CITA_PLANTILLA.format(capital=h.get("capital"), fecha=_fecha_larga(f)),
            "como_se_ha_calculado": COMO_SE_HA_CALCULADO, "lo_que_este_dato_no_dice": None, "fuente": fuente_texto(h),
            "provisional": bool(h.get("provisional")), "licencia": "CC BY 4.0", "metodo": f"{URL_BASE}/huella/metodo.md"}


# ----------------------------------------------------------------------------- 2 · clima_ayer
def clima_ayer(raiz: Path, slug: str, hoy: date) -> dict:
    """Dato fijo de la provincia. Siempre sale con las mismas claves; sin dato, `fecha` es None y `sin_dato` es True."""
    vacio = {"fecha": None, "es_de_ayer": False, "temperatura_media": None, "unidad": "°C", "nivel": None, "nivel_texto": None, "frase": None, "fuente": None,
             "tipo_fuente": None, "provisional": None, "capital": None, "frecuencia_antes": None, "frecuencia_ahora": None, "sin_dato": True}
    h = _leer(Path(raiz) / "docs" / "huella" / f"{slug}.json")
    t = ((h or {}).get("hoy") or {}).get("tmed")
    f = _iso((h or {}).get("fecha_dato"))
    if not h or not t or not f or t.get("valor") is None:
        return vacio
    n = nivel_significativo(h)
    fb, fa, cola = frecuencias(t)
    lado = "frío" if t.get("lado") == "frio" else "cálido"
    ayer = hoy - timedelta(days=1)
    if fb is None or fa is None:
        frase = f"{h['capital']}, {_fecha_corta(f)}: {num_es(t['valor'])} °C de media."
    else:
        cuando = "un día así se daba" if not cola else "un valor así se daba"
        frase = (f"{h['capital']}, {_fecha_corta(f)}: {num_es(t['valor'])} °C de media. {cuando[0].upper()}{cuando[1:]} {_veces(fb)} en {CLIMAS} y ahora {_veces(fa)}"
                 + (" (extremo anual del mes)." if cola else "."))
    return {"fecha": str(f), "es_de_ayer": f >= ayer, "temperatura_media": t["valor"], "unidad": "°C", "nivel": n, "nivel_texto": texto_nivel(n), "frase": frase,
            "fuente": fuente_texto(h), "tipo_fuente": h.get("tipo_fuente"), "provisional": bool(h.get("provisional")), "capital": h.get("capital"),
            "lado": lado, "frecuencia_antes": None if fb is None else round(fb, 2), "frecuencia_ahora": None if fa is None else round(fa, 2),
            "periodo_antes": CLIMAS, "periodo_ahora": "1996-2025", "citabilidad": h.get("citabilidad"), "sin_dato": False}


# ----------------------------------------------------------------------------- 3 · piezas de provincia
def _pieza_base(pf, slug: str, h: dict, tipo: str, clave: str, titular: str, entradilla: str, f: date, noticia: bool, motivo: str, cifra, cifras: list, treinta: bool):
    ficha = _ficha(h, slug, f)
    ficha["lo_que_este_dato_no_dice"] = lo_que_no_dice(h, treinta)
    return pf.pieza(clave=clave, origen="huella_parte", tipo=tipo, titular=titular, entradilla=entradilla, dato_hasta=str(f), es_noticia=noticia, motivo=motivo,
                    rango=pf.RANGO[tipo], cifra=cifra, cifras=cifras, fuente=ficha["fuente"], enlace=f"/prensa/{slug}/", no_record=True, solo_regla=True, ficha=ficha)


def pieza_huella_dia(pf, raiz: Path, slug: str, nombre: str, hoy: date) -> dict | None:
    """«Ayer en Murcia: un día que antes se daba N veces al año y ahora M». Noticia solo con nivel +3 o más (o −3 o menos) y significativo."""
    h = _leer(Path(raiz) / "docs" / "huella" / f"{slug}.json")
    t = ((h or {}).get("hoy") or {}).get("tmed")
    f = _iso((h or {}).get("fecha_dato"))
    if not h or not t or not f or t.get("valor") is None:
        return None
    fb, fa, cola = frecuencias(t)
    if fb is None or fa is None:
        return None
    n = nivel_significativo(h)
    cap = h.get("capital") or nombre
    lado = "frío" if t.get("lado") == "frio" else "cálido"
    ayer = hoy - timedelta(days=1)
    fresco = (hoy - f).days <= VIDA_DIAS
    noticia = abs(n) >= NIVEL_NOTICIA and bool(t.get("significativo")) and fresco
    if noticia:
        motivo = f"nivel {n:+d} (diferencia significativa)"
    elif not fresco:
        motivo = f"dato de hace {(hoy - f).days} días"
    else:
        motivo = f"nivel {n:+d}: solo titula con nivel +3 o más (o −3 o menos)".replace("-", "−")
    cuando = "ayer" if f == ayer else _fecha_corta(f)
    sujeto = "un día" if not cola else "un valor"
    titular = f"{'Ayer' if f == ayer else cuando[0].upper() + cuando[1:]} en {cap}: {sujeto} {lado} que antes se daba {_veces(fb)} y ahora {_veces(fa)}"
    entradilla = (f"Temperatura media de {num_es(t['valor'])} °C el {_fecha_larga(f)}, " + ("extremo anual del mes: " if cola else "") +
                  f"{_veces(fb)} en {CLIMAS} y {_veces(fa)} en 1996-2025. {texto_nivel(n).capitalize()}. Dato provisional, pendiente de validar por AEMET."
                  if h.get("provisional") else
                  f"Temperatura media de {num_es(t['valor'])} °C el {_fecha_larga(f)}: {_veces(fb)} en {CLIMAS} y {_veces(fa)} en 1996-2025. {texto_nivel(n).capitalize()}.")
    cifras = [{"n": f"{num_es(t['valor'])} °C", "l": f"temperatura media en {cap} el {_fecha_corta(f)}", "tono": "calor" if lado == "cálido" else "frio", "dato_hasta": str(f)},
              {"n": _veces(fb), "l": f"un día así en {CLIMAS}", "tono": "calor" if lado == "cálido" else "frio", "dato_hasta": str(f)},
              {"n": _veces(fa), "l": "un día así en 1996-2025", "tono": "calor" if lado == "cálido" else "frio", "dato_hasta": str(f)}]
    return _pieza_base(pf, slug, h, "huella_dia", "huella_dia", titular, entradilla, f, noticia, motivo, _hash(str(f), t["valor"], n), cifras, False)


def conteos_30(h: dict) -> dict:
    """Recuento de los últimos 30 días: positivos, negativos, de nivel 3+ y de nivel −3 o menos; `dias` = días con dato."""
    u = [x for x in ((h or {}).get("ultimos_30") or []) if isinstance(x, dict)]
    v = [x.get("indice") for x in u if isinstance(x.get("indice"), int)]
    return {"dias": len(v), "pos": sum(1 for x in v if x > 0), "neg": sum(1 for x in v if x < 0), "n3": sum(1 for x in v if x >= 3),
            "m3": sum(1 for x in v if x <= -3), "desde": u[0].get("fecha") if u else None, "hasta": u[-1].get("fecha") if u else None}


def pieza_huella_30(pf, raiz: Path, slug: str, nombre: str, hoy: date, umbral_dias: int | None = None) -> dict | None:
    """«Murcia: 20 de los últimos 30 días, más cálidos de lo que era normal en 1961-1990». Noticia con 10 días o más con nivel distinto de 0
    (en el mismo sentido) o con 3 o más de nivel 3 o superior."""
    umbral = UMBRAL_DIAS_30 if umbral_dias is None else umbral_dias
    h = _leer(Path(raiz) / "docs" / "huella" / f"{slug}.json")
    c = conteos_30(h) if h else None
    if not h or not c or not c["dias"]:
        return None
    f = _iso(c["hasta"]) or _iso(h.get("fecha_dato"))
    if not f:
        return None
    cal = c["pos"] >= umbral or c["n3"] >= UMBRAL_DIAS_NIVEL3
    fri = c["neg"] >= umbral or c["m3"] >= UMBRAL_DIAS_NIVEL3
    cap = h.get("capital") or nombre
    if cal and fri:           # no debería pasar; gana el lado con más días
        cal, fri = (c["pos"] >= c["neg"]), (c["pos"] < c["neg"])
    fresco = (hoy - f).days <= VIDA_DIAS
    noticia = (cal or fri) and fresco
    if fri:
        n, adj, extra = c["neg"], "más fríos", c["m3"]
    else:
        n, adj, extra = c["pos"], "más cálidos", c["n3"]
    de = f"de los últimos {c['dias']} días" if c["dias"] >= 30 else f"de los últimos {c['dias']} días con dato"
    if n >= umbral or (n and extra < UMBRAL_DIAS_NIVEL3):
        titular = f"{cap}: {n} {de}, {adj} de lo que era normal en {CLIMAS}"
    else:
        titular = f"{cap}: {extra} {de}, de los que ahora se dan mucho {'menos' if fri else 'más'} que en {CLIMAS}"
    if not noticia:
        motivo = (f"dato de hace {(hoy - f).days} días" if not fresco else
                  f"{c['pos']} días positivos y {c['n3']} de nivel 3 o más en {c['dias']}: titula con {umbral} días o más, o {UMBRAL_DIAS_NIVEL3} de nivel 3 o más")
    else:
        motivo = (f"{n} días con nivel distinto de 0 (umbral {umbral})" if n >= umbral else f"{extra} días de nivel 3 o más (umbral {UMBRAL_DIAS_NIVEL3})")
    entradilla = (f"Del {_fecha_corta(_iso(c['desde']))} al {_fecha_larga(f)}: {n} días {adj} de lo que era normal en {CLIMAS}"
                  + (f", {extra} de ellos con nivel {'−3 o menos' if fri else '3 o más'}" if extra else "")
                  + f". {'Dato provisional, pendiente de validar por AEMET.' if h.get('provisional') else ''}").strip()
    cifras = [{"n": f"{n} de {c['dias']}", "l": f"días {adj} de lo que era normal en {CLIMAS} en {cap}", "tono": "frio" if fri else "calor", "dato_hasta": str(f)}]
    if extra:
        cifras.append({"n": str(extra), "l": f"de ellos, con nivel {'−3 o menos' if fri else '3 o más'}", "tono": "frio" if fri else "calor", "dato_hasta": str(f)})
    return _pieza_base(pf, slug, h, "huella_30", "huella_30", titular, entradilla, f, noticia, motivo, _hash(str(f), c["pos"], c["neg"], c["n3"], c["m3"]), cifras, True)


# ----------------------------------------------------------------------------- 1 · casilla de España
def casilla_espana(raiz: Path, hoy: date) -> dict | None:
    """Primera casilla de «Hoy». N = capitales con nivel > 0 (significativo); M = capitales con nivel 3 o más. Si N es 0, lo dice."""
    idx = _leer(Path(raiz) / "docs" / "huella" / "index.json")
    if not idx or not idx.get("capitales"):
        return None
    ref = idx.get("fecha_referencia") or idx.get("fecha_dato")
    total = int(idx.get("n_capitales") or len(idx["capitales"]))
    caps = []
    for c in idx["capitales"]:
        n = c.get("indice_ref") if c.get("indice_ref") is not None else c.get("indice")
        if isinstance(n, int):
            caps.append((n, c.get("PR_tmed") or 0, c))
    con_dato = len(caps)
    if not ref or con_dato < 0.8 * total:       # la regla del método: nunca se habla «de España» con menos del 80 % de capitales con dato
        return None
    N = sum(1 for n, _, _ in caps if n > 0)
    M = sum(1 for n, _, _ in caps if n >= NIVEL_NOTICIA)
    f = _iso(ref)
    if N == 0:
        texto = f"Ayer, ninguna capital tuvo una temperatura media más frecuente hoy que en {CLIMAS}."
        valor = f"0 de {total}"
    else:
        top = max(caps, key=lambda t: (t[0], t[1]))[2]
        texto = (f"Ayer, {N} de {total} capitales tuvieron una temperatura media más frecuente hoy que en {CLIMAS}; "
                 + (f"{M}, con nivel 3 o más" if M else "ninguna, con nivel 3 o más") + f". La más marcada, {top['capital']}.")
        valor = f"{N} de {total}"
    n_aemet, n_era5 = idx.get("n_estaciones_aemet"), idx.get("n_era5")
    prov = bool(idx.get("provisional", True))
    return {"id": "huella_ayer", "familia": "huella", "etiqueta": "Ayer frente a 1961-1990", "valor": valor, "texto": texto, "fecha_dato": str(f) if f else str(hoy - timedelta(days=1)),
            "provisional": prov, "provisional_motivo": "dato de ayer sin validar por AEMET" if prov else "",
            "fuente": (f"Estaciones de AEMET ({n_aemet}) y reanálisis ERA5 ({n_era5}) para el clima de referencia; dato de ayer de Open-Meteo, pendiente de validar por AEMET · cálculo propio"
                       if n_aemet is not None and n_era5 is not None else "AEMET y reanálisis ERA5 · cálculo propio"),
            "n": N, "m_nivel3": M, "capitales": total, "con_dato": con_dato, "mas_marcada": None if N == 0 else top.get("slug"),
            "enlace": "/huella/", "sin_sello": True}


# ----------------------------------------------------------------------------- CSV de cada capital (para la ficha)
def csv_30(h: dict) -> str:
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(["fecha", "nivel_de_huella", "capital", "fuente_del_clima", "licencia"])
    for x in (h.get("ultimos_30") or []):
        w.writerow([x.get("fecha"), "" if x.get("indice") is None else x.get("indice"), h.get("capital"),
                    "AEMET" if h.get("tipo_fuente") == "aemet" else "ERA5", "CC BY 4.0"])
    return s.getvalue()


def escribir_csv(raiz: Path) -> int:
    """docs/huella/csv/<slug>.csv, uno por capital, solo si cambia. Devuelve cuántos ha escrito."""
    carpeta = Path(raiz) / "docs" / "huella" / "csv"
    n = 0
    for p in sorted((Path(raiz) / "docs" / "huella").glob("*.json")):
        if p.name in ("index.json", "antes_raro.json") or p.name.startswith("nota-"):
            continue
        h = _leer(p)
        if not h or not h.get("ultimos_30"):
            continue
        txt = csv_30(h)
        dest = carpeta / f"{p.stem}.csv"
        if dest.exists() and dest.read_text(encoding="utf-8") == txt:
            continue
        carpeta.mkdir(parents=True, exist_ok=True)
        dest.write_text(txt, encoding="utf-8")
        n += 1
    return n
