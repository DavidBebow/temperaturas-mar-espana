"""Pruebas del motor único (scripts/motor): cada indicador contra una serie hecha a mano.   python3 -m pytest scripts/tests/test_motor.py"""
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from motor import indicadores as I                      # noqa: E402
from motor.datos import Serie, casilla                  # noqa: E402


def serie(y0=1970, y1=2026, base=15.0):
    n = y1 - y0 + 1
    mat = {v: np.full((n, 366), np.nan) for v in ("tmax", "tmin", "tmed", "prec")}
    for i, an in enumerate(range(y0, y1 + 1)):
        d = date(an, 1, 1)
        while d.year == an:
            c = casilla(d.month, d.day)
            mat["tmed"][i, c] = base + 0.01 * i
            mat["tmax"][i, c] = base + 5 + 0.01 * i
            mat["tmin"][i, c] = base - 5 + 0.01 * i
            mat["prec"][i, c] = 2.0
            d += timedelta(days=1)
    return Serie(ind="X", nombre="Prueba", prov="00", ciudad="Prueba", es_ref=True, y0=y0, mat=mat, corte=date(y1, 12, 12))


def test_puesto_del_anio_mas_calido():
    S = serie()
    r = I.puesto_periodo(S, "tmed", (1, 1), date(2026, 12, 12))
    assert r["puesto"] == 1 and r["de"] == 57 and r["otros"][0][1] == 2025


def test_racha_seca_y_puesto_para_la_fecha():
    S = serie()
    y = S.fila(2026)
    for k in range(31):                                  # 31 días secos hasta el 12 de diciembre
        d = date(2026, 12, 12) - timedelta(days=k)
        S.mat["prec"][y, casilla(d.month, d.day)] = 0.0
    r = I.racha_seca(S, date(2026, 12, 12))
    assert r["dias"] == 31 and r["puesto"] == 1 and r["inicio"] == "2026-11-12"
    y81 = S.fila(1981)
    for k in range(47):
        d = date(1981, 12, 12) - timedelta(days=k)
        S.mat["prec"][y81, casilla(d.month, d.day)] = 0.0
    r = I.racha_seca(S, date(2026, 12, 12))
    assert r["puesto"] == 2 and r["mayor_para_fecha"] == (47, 1981)


def test_un_dia_sin_dato_corta_la_racha():
    S = serie()
    y = S.fila(2026)
    for k in range(31):
        d = date(2026, 12, 12) - timedelta(days=k)
        S.mat["prec"][y, casilla(d.month, d.day)] = 0.0
    S.mat["prec"][y, casilla(12, 5)] = np.nan
    assert I.racha_seca(S, date(2026, 12, 12))["dias"] == 7


def test_record_del_mes():
    S = serie()
    y = S.fila(2026)
    S.mat["tmax"][y, casilla(12, 10)] = 30.0
    r = I.record_dia(S, "tmax", date(2026, 12, 10))
    assert r and r["valor"] == 30.0 and r["n_anios"] == 56
    assert I.record_dia(S, "tmax", date(2026, 12, 11)) is None      # el 11 ya no supera al 10


def test_cierre_seguro_y_abierto():
    S = serie()
    S.mat["tmed"][S.fila(2026), :] += 1.0                            # un grado por encima: ningún final de año lo cambia
    r = I.proyeccion_anual(S, "tmed", date(2026, 12, 12))
    assert r["seguro"] and r["prob_record"] == 1.0
    S2 = serie()                                                     # una centésima por encima de 2025: con el final de un año frío lo pierde
    r2 = I.proyeccion_anual(S2, "tmed", date(2026, 12, 12))
    assert not r2["seguro"] and not r2["imposible"]


def test_conteo_frente_al_anio_entero():
    S = serie()
    y = S.fila(2026)
    S.mat["tmax"][y, 150:190] = 36.0
    r = I.conteo_anual(S, "dias_35", date(2026, 12, 12))
    assert r["valor"] == 40 and r["max_previo"][0] == 0 and r["puesto_alto"] == 1
