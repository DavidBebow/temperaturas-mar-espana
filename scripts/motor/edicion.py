"""Motor único de noticias · capa 4: edición automática.

Recibe los candidatos de todas las estaciones y decide, con una sola escala y unas puertas que no se saltan:
  · qué es NOTICIA (algo ha cambiado desde ayer y es raro en una serie que aguanta),
  · qué se puede ENVIAR a un medio (pocas),
  · y el PARTE de cada provincia (siempre hay uno: la página nunca se queda vacía).
La pieza nacional y sus versiones provinciales se montan con los MISMOS candidatos: no pueden decir cifras distintas.
"""
from __future__ import annotations

from datetime import date

from .preguntas import MESES

PESOS = {"alcance": 0.30, "rareza": 0.35, "novedad": 0.15, "frescura": 0.10, "calidad": 0.10}   # escala aprobada el 25-11-2026
MIN_ANIOS = 40            # serie mínima para hablar de puesto o de récord
MARGEN_TEMP = 0.05        # °C: por debajo, el primer puesto es un empate y no se envía
FRESCO_DIAS = 7           # un récord o una racha de hace más días ya no es noticia
CIERRE_DIAS = 10          # un periodo cerrado se puede contar hasta diez días después
UMBRAL_ENVIAR = {"nacional": 65.0, "provincial": 62.0}
BALANCE_DESDE = (12, 15)  # desde esta fecha los recuentos del año entran en el balance anual


def f1(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def fecha_larga(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]}"


def puertas(c: dict, hoy: date, corte_red: date) -> list[str]:
    """Motivos por los que un candidato NO puede ser noticia (lista vacía = pasa)."""
    m = []
    if c["n_anios"] < MIN_ANIOS:
        m.append(f"serie de {c['n_anios']} años (mínimo {MIN_ANIOS})")
    edad = (hoy - date.fromisoformat(c["corte"])).days
    if c["pregunta"] in ("record", "racha") and edad > FRESCO_DIAS:
        m.append(f"dato de hace {edad} días")
    if c["pregunta"] == "periodo" and c.get("cerrado") and edad > CIERRE_DIAS + 5:
        m.append(f"periodo cerrado hace {edad} días")
    if c["pregunta"] != "record" and c["pregunta"] != "periodo" and date.fromisoformat(c["corte"]) < corte_red:
        m.append("estación con la validación atrasada respecto a la red")
    if c["pregunta"] == "periodo":
        if c["comp"]["puesto"] > 3:
            m.append(f"puesto {c['comp']['puesto']}")
        if c["indicador"].endswith(("seco", "lluvia")) and c["periodo"].startswith(str(hoy.year)) and len(c["periodo"]) == 4 and c["comp"]["puesto"] > 1:
            m.append("lluvia del año sin primer puesto")
    if c["pregunta"] == "racha" and (c["valor"] < 30 or c["comp"]["puesto"] > 3):
        m.append("racha corta o fuera de los tres primeros puestos para la fecha")
    if c["pregunta"] == "conteo":
        en_balance = (hoy.month, hoy.day) >= BALANCE_DESDE
        if c["sentido"] == "calor" and not c.get("record_seguro"):
            m.append("recuento sin récord")
        elif c["sentido"] == "calor" and not en_balance and not 5 <= hoy.month <= 10:
            m.append("recuento de verano fuera de temporada")
        elif c["sentido"] == "frio" and not (c.get("cerrado_anio") and c["comp"]["puesto"] == 1):
            m.append("las heladas solo se cuentan al cerrar el año")
    if c["pregunta"] == "proyeccion" and c["estado"] != "seguro" and c["valor"] < 0.9:
        m.append("cierre de año abierto o descartado")
    return m


def rareza(c: dict) -> float:
    largo = min(1.0, 0.6 + 0.4 * (c["n_anios"] - MIN_ANIOS) / 60) if c["n_anios"] >= MIN_ANIOS else 0.2
    if c["pregunta"] == "record":
        return largo
    if c["pregunta"] == "proyeccion":
        return largo if c["estado"] == "seguro" else 0.7 * largo * c["valor"]
    if c["pregunta"] == "conteo":
        return largo if c.get("record_seguro") else 0.3
    p = c["comp"]["puesto"]
    base = {1: 1.0, 2: 0.55, 3: 0.4}.get(p, 0.15)
    if p == 1 and c.get("unidad") == "°C" and (c.get("margen") or 0) < MARGEN_TEMP:
        base = 0.6                                         # empate con el anterior
    return base * largo


def puntuar(c: dict, hoy: date, nuevo: bool, pob: float | None, ambito: str = "provincial", alcance: float | None = None) -> dict:
    A = alcance if alcance is not None else min(1.0, 0.25 + 0.5 * ((pob or 300_000) / 2_000_000) ** 0.5)
    R = rareza(c)
    N = 1.0 if nuevo else 0.0
    edad = (hoy - date.fromisoformat(c["corte"])).days
    F = max(0.0, 1.0 - max(0, edad - 4) / 10)             # la validación de AEMET tarda unos cuatro días: hasta ahí es fresco
    Q = 1.0
    return {"puntos": round(100 * (PESOS["alcance"] * A + PESOS["rareza"] * R + PESOS["novedad"] * N + PESOS["frescura"] * F + PESOS["calidad"] * Q), 1),
            "A": round(A, 2), "R": round(R, 2), "N": N, "F": round(F, 2), "Q": Q, "ambito": ambito}


# ------------------------------------------------------------------------------------------------ textos (plantillas)
def texto(c: dict) -> dict:
    """Titular, entradilla, frase para citar y límites de un candidato. Sin adjetivos y sin «histórico»."""
    L, est, cor = c["lugar"], c["estacion"]["nombre"], fecha_larga(c["corte"])
    comp, n = c["comp"], c["n_anios"]
    lim = [f"Una estación ({est}), no toda la provincia.", "Dato validado por AEMET; la validación llega con unos cuatro días de retraso."]
    if c["pregunta"] == "periodo":
        per, nom = c["indicador"].split("_", 1)
        an = c["periodo"][:4]
        que = f"lo que va de {an}" if per == "anio" else (f"{MESES[int(c['periodo'][5:7]) - 1]} de {an}" if c.get("cerrado") else f"lo que va de {MESES[int(c['periodo'][5:7]) - 1]}")
        adj = {"calor": "más cálido", "noches": "de noches más cálidas", "lluvia": "más lluvioso", "seco": "más seco"}[nom]
        val = f"{f1(c['valor'], 0 if c['unidad'] == 'mm' else 2)} {c['unidad']}"
        o = comp["otros"][0] if comp["otros"] else None
        if comp["puesto"] == 1:
            tit = f"{L}: {que} es el {adj} en {n} años de serie"
        else:
            tit = f"{L}: {que} es el {comp['puesto']}.º {adj} en {n} años de serie"
        ent = (f"{'Media' if c['unidad'] == '°C' else 'Lluvia acumulada'} hasta el {cor}: {val}." +
               (f" El {'anterior primer puesto' if comp['puesto'] == 1 else 'primero'} es {o[1]}, con {f1(o[0], 0 if c['unidad'] == 'mm' else 2)} {c['unidad']}." if o else ""))
        cita = f"En {L}, {que} es el {'' if comp['puesto'] == 1 else str(comp['puesto']) + '.º '}{adj} desde {c['desde']}, con datos de AEMET hasta el {cor}."
        if not c.get("cerrado"):
            lim.append("El periodo no está cerrado: el puesto puede cambiar.")
    elif c["pregunta"] == "record":
        que = {"record_maxima": "la temperatura más alta", "record_minima_alta": "la mínima más alta", "record_minima_baja": "la temperatura más baja",
               "record_lluvia_dia": "el día más lluvioso"}[c["indicador"]]
        tit = f"{L} registra {que} de un mes de {c['mes']} en {n} años: {f1(c['valor'])} {c['unidad']}"
        ent = f"Fue el {cor}. El valor anterior era {f1(comp['anterior'])} {c['unidad']}" + (f", del {fecha_larga(comp['anterior_fecha'])} de {comp['anterior_fecha'][:4]}." if comp.get("anterior_fecha") else ".")
        cita = f"{L} midió el {cor} {f1(c['valor'])} {c['unidad']}, {que} de un mes de {c['mes']} desde {c['desde']}."
    elif c["pregunta"] == "racha":
        mp, ms = comp["mayor_para_fecha"], comp["mayor_serie"]
        if comp["puesto"] == 1:
            tit = f"{L} lleva {c['valor']} días sin un día de lluvia de 1 mm: la racha más larga a {cor} en {n} años"
        else:
            tit = f"{L} lleva {c['valor']} días sin un día de lluvia de 1 mm, la {comp['puesto']}.ª racha más larga a {cor} en {n} años"
        ent = f"La mayor para esta fecha{' hasta ahora' if comp['puesto'] == 1 else ''} es de {mp[0]} días, en {mp[1]}. La más larga de toda la serie duró {ms[0]} días, en {ms[1]}."
        cita = f"{L} suma {c['valor']} días seguidos sin 1 mm de lluvia hasta el {cor}."
        lim.append("El pluviómetro puede no registrar lloviznas de menos de 1 mm.")
    elif c["pregunta"] == "conteo":
        mx = comp["max_previo"]
        tit = f"{L} suma {c['valor']} {c['etiqueta']} en {c['periodo']}, más que en ningún año entero de su serie"
        ent = f"El máximo anterior era de {mx[0]}, en {mx[1]}." + (f" La media de 1961-1990 era de {f1(comp['media_antigua'])} al año." if comp.get("media_antigua") is not None else "")
        cita = f"{L} ha tenido {c['valor']} {c['etiqueta']} en {c['periodo']}; el máximo anterior era de {mx[0]}, en {mx[1]}."
    else:   # proyeccion
        rec = comp["record"]
        if c["estado"] == "seguro":
            tit = f"{L}: {c['periodo']} será el año más cálido de su serie, pase lo que pase hasta el 31 de diciembre"
            ent = f"Ni con el final de año más frío de sus {comp['escenarios']} años de registro bajaría de {f1(comp['cierre_min'], 2)} °C de media; el récord es {f1(rec[0], 2)} °C, de {rec[1]}."
        elif c["estado"] == "descartado":
            tit = f"{L}: {c['periodo']} ya no puede cerrar como el año más cálido de su serie"
            ent = f"Media hasta el {cor}: {f1(comp['hasta_hoy'], 2)} °C. Con cualquier final de año conocido cerraría como mucho en {f1(comp['cierre_max'], 2)} °C; el récord es {f1(rec[0], 2)} °C, de {rec[1]}."
        else:
            tit = f"{L}: {c['periodo']} cerraría como el año más cálido de su serie con {round(100 * c['valor'])} de cada 100 finales de año de las tres últimas décadas"
            ent = f"Media hasta el {cor}: {f1(comp['hasta_hoy'], 2)} °C. Con el resto del año de cada año anterior, cerraría entre {f1(comp['cierre_min'], 2)} y {f1(comp['cierre_max'], 2)} °C; el récord es {f1(rec[0], 2)} °C, de {rec[1]}."
        cita = tit + "."
        lim.append("La proyección añade a lo medido el final de año de cada año anterior de la serie; no es una previsión meteorológica.")
    return {"titular": tit, "entradilla": ent, "cita": cita, "limites": lim,
            "metodo": f"Serie diaria validada de AEMET en {est}, desde {c['desde']}. Cálculo propio de calentamientoglobal.es."}
