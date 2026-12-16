"""Motor único de noticias · capa 2: indicadores.

Cada cifra se calcula aquí y solo aquí. Todas las funciones reciben una Serie y un día de corte y devuelven el valor con
lo necesario para citarlo: estación, fecha de corte, años de serie y, cuando procede, margen sobre el anterior.
Ninguna mezcla dato validado con provisional ni dos estaciones.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from .datos import Serie, casilla, fecha_de

COBERTURA = 0.90          # parte de los días de la ventana que debe tener dato para que un año cuente (temperatura)
COBERTURA_LLUVIA = 0.97   # la lluvia es una suma: casi no admite huecos
ANTIGUO = (1961, 1990)


def _ventana(S: Serie, var: str, a: int, b: int, suma: bool):
    """Valor de la ventana [a, b] (casillas) en cada año, con NaN donde falta cobertura."""
    m = S.mat[var][:, a:b + 1]
    n = np.sum(~np.isnan(m), axis=1)
    largo = b - a + 1
    # el 29 de febrero falta en los años no bisiestos: no se cuenta como hueco
    esperado = np.full(m.shape[0], largo, dtype=float)
    if a <= 59 <= b:
        esperado -= np.array([0 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 1 for y in S.anios])
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.nansum(m, axis=1) if suma else np.nansum(m, axis=1) / np.where(n > 0, n, np.nan)
    v = np.where(n >= (COBERTURA_LLUVIA if suma else COBERTURA) * esperado, v, np.nan)
    return v


def puesto_periodo(S: Serie, var: str, inicio: tuple[int, int], corte: date, alto: bool = True, suma: bool = False) -> dict | None:
    """Puesto del año de `corte` en la ventana (inicio → día de corte) frente a la misma ventana de todos los años."""
    a, b = casilla(*inicio), casilla(corte.month, corte.day)
    if a > b:
        return None
    v = _ventana(S, var, a, b, suma)
    y = S.fila(corte.year)
    if y >= len(v) or np.isnan(v[y]):
        return None
    ok = ~np.isnan(v)
    vals, anios = v[ok], S.anios[ok]
    orden = np.argsort(-vals if alto else vals, kind="stable")
    puesto = int(np.where(anios[orden] == corte.year)[0][0]) + 1
    otros = [(float(vals[i]), int(anios[i])) for i in orden if anios[i] != corte.year]
    return {"valor": float(v[y]), "puesto": puesto, "de": int(ok.sum()), "desde": int(anios.min()),
            "otros": otros[:3], "margen": abs(float(v[y]) - otros[0][0]) if otros else None,
            "ventana": (fecha_de(corte.year, a) or date(corte.year, 3, 1)).isoformat() + "/" + corte.isoformat()}


def record_dia(S: Serie, var: str, dia: date, alto: bool = True) -> dict | None:
    """¿Es el valor de `dia` el más alto (o más bajo) de cualquier día de ese mes en toda la serie anterior?"""
    y = S.fila(dia.year)
    c = casilla(dia.month, dia.day)
    x = S.mat[var][y, c]
    if np.isnan(x):
        return None
    a = casilla(dia.month, 1)
    b = casilla(dia.month, 29 if dia.month == 2 else (30 if dia.month in (4, 6, 9, 11) else 31))
    mes = S.mat[var][:, a:b + 1].copy()
    previos = mes[:y]
    este = mes[y, :c - a]                                   # días anteriores del mismo mes de este año
    todo = np.concatenate([previos.ravel(), este.ravel()])
    todo = todo[~np.isnan(todo)]
    n_anios = int((np.sum(~np.isnan(previos), axis=1) >= 20).sum())
    if not len(todo):
        return None
    ext = float(todo.max() if alto else todo.min())
    if not (x > ext if alto else x < ext):
        return None
    k = np.nanargmax(previos) if alto else np.nanargmin(previos)
    fy, fc = np.unravel_index(k, previos.shape)
    ant_fecha = fecha_de(int(S.anios[fy]), a + int(fc))
    return {"valor": float(x), "anterior": ext, "anterior_fecha": ant_fecha.isoformat() if ant_fecha else None,
            "margen": abs(float(x) - ext), "n_anios": n_anios, "desde": S.desde(var)}


def _rachas(cond: np.ndarray, valido: np.ndarray) -> np.ndarray:
    """Longitud de la racha en curso cada día (0 si no se cumple; un día sin dato corta la racha)."""
    out = np.zeros(len(cond), dtype=int)
    n = 0
    for i in range(len(cond)):
        n = n + 1 if (valido[i] and cond[i]) else 0
        out[i] = n
    return out


def racha_seca(S: Serie, corte: date, umbral: float = 1.0) -> dict | None:
    """Días seguidos sin llegar a `umbral` mm hasta `corte`, y su puesto entre las rachas en curso ese mismo día de cada año."""
    m = S.mat["prec"]
    Y = m.shape[0]
    # serie lineal día a día (se saltan los 29 de febrero inexistentes)
    fechas, vals = [], []
    for yi in range(Y):
        an = int(S.anios[yi])
        bis = an % 4 == 0 and (an % 100 != 0 or an % 400 == 0)
        for c in range(366):
            if c == 59 and not bis:
                continue
            fechas.append((yi, c))
            vals.append(m[yi, c])
    vals = np.array(vals)
    r = _rachas(vals < umbral, ~np.isnan(vals))
    idx = {fc: i for i, fc in enumerate(fechas)}
    c = casilla(corte.month, corte.day)
    hoy = r[idx[(S.fila(corte.year), c)]]
    if hoy == 0:
        return None
    otras = []
    for yi in range(S.fila(corte.year)):
        i = idx.get((yi, c))
        # solo cuentan los años con el pluviómetro completo en los 120 días anteriores
        if i is not None and i >= 120 and not np.isnan(vals[i - 120:i + 1]).any():
            otras.append((int(r[i]), int(S.anios[yi])))
    if not otras:
        return None
    otras.sort(reverse=True)
    puesto = 1 + sum(1 for n, _ in otras if n >= hoy)
    k = int(np.argmax(r[: idx[(S.fila(corte.year), 0)]])) if S.fila(corte.year) > 0 else 0
    return {"dias": int(hoy), "inicio": (corte - timedelta(days=int(hoy) - 1)).isoformat(), "puesto": puesto, "de": len(otras) + 1,
            "desde": otras and min(a for _, a in otras), "mayor_para_fecha": otras[0],
            "mayor_serie": (int(r[k]), int(S.anios[fechas[k][0]])), "margen": float(hoy - otras[0][0])}


CONTEOS = {
    "dias_30": ("tmax", lambda x: x >= 30.0, "días de 30 °C o más", "calor"),
    "dias_35": ("tmax", lambda x: x >= 35.0, "días de 35 °C o más", "calor"),
    "noches_20": ("tmin", lambda x: x >= 20.0, "noches de 20 °C o más", "calor"),
    "heladas": ("tmin", lambda x: x <= 0.0, "días de helada", "frio"),
}


def conteo_anual(S: Serie, clave: str, corte: date) -> dict | None:
    """Días del año que cumplen la condición hasta `corte`, frente al AÑO ENTERO de cada año anterior."""
    var, cond, _, _ = CONTEOS[clave]
    m = S.mat[var]
    with np.errstate(invalid="ignore"):
        cumple = cond(m)
    n_dato = np.sum(~np.isnan(m), axis=1)
    total = np.where(n_dato >= 350, np.sum(cumple, axis=1), -1)
    y = S.fila(corte.year)
    c = casilla(corte.month, corte.day)
    if np.sum(~np.isnan(m[y, :c + 1])) < 0.95 * (c + 1) - 1:
        return None
    este = int(np.sum(cumple[y, :c + 1]))
    prev = [(int(total[i]), int(S.anios[i])) for i in range(y) if total[i] >= 0]
    if len(prev) < 20:
        return None
    prev.sort(reverse=True)
    ant = [n for n, a in prev if ANTIGUO[0] <= a <= ANTIGUO[1]]
    return {"valor": este, "de": len(prev) + 1, "desde": min(a for _, a in prev), "max_previo": prev[0], "min_previo": prev[-1],
            "puesto_alto": 1 + sum(1 for n, _ in prev if n >= este), "puesto_bajo": 1 + sum(1 for n, _ in prev if n <= este),
            "media_antigua": float(np.mean(ant)) if len(ant) >= 20 else None, "margen": float(este - prev[0][0])}


def proyeccion_anual(S: Serie, var: str, corte: date) -> dict | None:
    """Cómo puede cerrar el año: a lo medido hasta `corte` se le añade el resto del año de cada año anterior.
    Devuelve la probabilidad de cerrar en primer puesto y si ya es seguro (ni con el final de año más frío de la serie lo pierde)."""
    m = S.mat[var]
    y = S.fila(corte.year)
    c = casilla(corte.month, corte.day)
    hecho = m[y, :c + 1]
    if np.sum(~np.isnan(hecho)) < COBERTURA * (c + 1):
        return None
    n_dato = np.sum(~np.isnan(m), axis=1)
    with np.errstate(invalid="ignore"):
        media = np.where(n_dato >= 350, np.nansum(m, axis=1) / n_dato, np.nan)
    prev = [(float(media[i]), int(S.anios[i])) for i in range(y) if not np.isnan(media[i])]
    if len(prev) < 20:
        return None
    record = max(prev)
    s, n = float(np.nansum(hecho)), int(np.sum(~np.isnan(hecho)))
    if c >= 365:
        fin = [s / n]
    else:
        resto = m[:y, c + 1:]
        completos = np.sum(~np.isnan(resto), axis=1) >= resto.shape[1] - 1
        fin = [(s + float(np.nansum(resto[i]))) / (n + int(np.sum(~np.isnan(resto[i])))) for i in range(y) if completos[i]]
    if len(fin) < 20:
        return None
    fin = np.array(fin)
    recientes = fin[-30:]            # la probabilidad se mide con los finales de año del clima actual (los 30 últimos)
    return {"hasta_hoy": s / n, "record": record, "n_escenarios": len(fin), "prob_record": float(np.mean(recientes > record[0])),
            "seguro": bool(fin.min() > record[0]), "imposible": bool(fin.max() <= record[0]),
            "cierre_min": float(fin.min()), "cierre_max": float(fin.max()), "cierre_mediana": float(np.median(fin)),
            "de": len(prev) + 1, "desde": min(a for _, a in prev)}


def records_del_anio(S: Serie, anio: int, hasta: int, previos_min: int = 30) -> dict | None:
    """Récords diarios del año: días con la máxima más alta (o la mínima más baja) de su fecha en toda la serie anterior,
    solo donde hay al menos `previos_min` años previos con dato ese día."""
    y = S.fila(anio)
    if y < previos_min or y >= S.mat["tmax"].shape[0]:
        return None
    out = {}
    for clave, var, alto in (("calor", "tmax", True), ("frio", "tmin", False)):
        m = S.mat[var]
        prev = m[:y, :hasta + 1]
        n_prev = np.sum(~np.isnan(prev), axis=0)
        with np.errstate(all="ignore"):
            ext = np.nanmax(prev, axis=0) if alto else np.nanmin(prev, axis=0)
        hoy = m[y, :hasta + 1]
        val = (n_prev >= previos_min) & ~np.isnan(hoy)
        with np.errstate(invalid="ignore"):
            out[clave] = int(np.sum(val & ((hoy > ext) if alto else (hoy < ext))))
        out["dias_" + clave] = int(np.sum(val))
    return out


def dias_anomalos(S: Serie, anio: int, hasta: int, ventana: int = 7) -> dict | None:
    """Parte de los días del año por encima del percentil 90 (y por debajo del 10) de la máxima de esa fecha en 1961-1990."""
    a0, a1 = S.fila(ANTIGUO[0]), S.fila(ANTIGUO[1])
    y = S.fila(anio)
    if a0 < 0 or y >= S.mat["tmax"].shape[0]:
        return None
    base = S.mat["tmax"][a0:a1 + 1]
    if (np.sum(~np.isnan(base), axis=1) >= 350).sum() < 20:
        return None
    ext = np.concatenate([base[:, -ventana:], base, base[:, :ventana]], axis=1)
    p90, p10 = np.full(366, np.nan), np.full(366, np.nan)
    for c in range(366):
        v = ext[:, c:c + 2 * ventana + 1].ravel()
        v = v[~np.isnan(v)]
        if len(v) >= 300:
            p90[c], p10[c] = np.percentile(v, 90), np.percentile(v, 10)
    hoy = S.mat["tmax"][y, :hasta + 1]
    val = ~np.isnan(hoy) & ~np.isnan(p90[:hasta + 1])
    if val.sum() < 0.9 * (hasta + 1):
        return None
    with np.errstate(invalid="ignore"):
        return {"dias": int(val.sum()), "calidos": int(np.sum(val & (hoy > p90[:hasta + 1]))), "frios": int(np.sum(val & (hoy < p10[:hasta + 1])))}
