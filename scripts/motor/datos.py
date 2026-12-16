"""Motor único de noticias · capa 1: datos.

Una sola lectura de las series diarias validadas de AEMET (archivo/aemet_diario/<indicativo>.csv.gz) y un solo maestro de
lugares (scripts/motor/lugares.json): cada provincia tiene UNA estación de referencia y todo lo que se diga de su capital
sale de ella. Las demás estaciones del archivo solo entran en los recuentos nacionales y se citan por su nombre de estación.

Cada serie es una matriz año × 366 (el 29 de febrero ocupa siempre la casilla 59), para que «del 1 de enero al día de corte»
sea la misma ventana en todos los años.
"""
from __future__ import annotations

import csv
import gzip
import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
VARS = ("tmax", "tmin", "tmed", "prec")
_BASE = date(2000, 1, 1)


def casilla(mes: int, dia: int) -> int:
    """Posición 0-365 de un día del año en el calendario de un año bisiesto."""
    return (date(2000, mes, dia) - _BASE).days


def fecha_de(anio: int, cas: int) -> date | None:
    d = _BASE + timedelta(days=cas)
    try:
        return date(anio, d.month, d.day)
    except ValueError:
        return None


@dataclass
class Serie:
    ind: str
    nombre: str                 # nombre de la estación en AEMET
    prov: str                   # código de provincia
    ciudad: str | None          # nombre de la capital si es la estación de referencia de la provincia
    es_ref: bool
    y0: int = 0
    mat: dict = field(default_factory=dict)      # var -> matriz [año, 366]
    corte: date | None = None                    # último día con máxima y mínima validadas

    @property
    def anios(self) -> np.ndarray:
        return np.arange(self.y0, self.y0 + self.mat["tmax"].shape[0])

    def fila(self, anio: int) -> int:
        return anio - self.y0

    def lugar(self) -> str:
        return self.ciudad or self.nombre

    def n_anios(self, var: str = "tmax", minimo: int = 300) -> int:
        """Años de la serie con al menos `minimo` días de dato."""
        return int((np.sum(~np.isnan(self.mat[var]), axis=1) >= minimo).sum())

    def desde(self, var: str = "tmax", minimo: int = 300) -> int:
        ok = np.sum(~np.isnan(self.mat[var]), axis=1) >= minimo
        return int(self.anios[ok][0]) if ok.any() else self.y0


def _leer(f: Path):
    filas = []
    with gzip.open(f, "rt", encoding="utf-8") as h:
        for r in csv.DictReader(h):
            try:
                d = date.fromisoformat(r["fecha"])
            except (ValueError, KeyError):
                continue
            filas.append((d, [float(r[v]) if r.get(v) not in (None, "", "nan") else np.nan for v in VARS]))
    return filas


def lugares() -> dict:
    return json.loads((AQUI / "lugares.json").read_text(encoding="utf-8"))


def cargar(raiz: Path = RAIZ) -> tuple[dict, dict]:
    """(series por indicativo, maestro de lugares con la estación de referencia resuelta para cada provincia)."""
    L = lugares()
    series: dict[str, Serie] = {}
    for f in sorted((raiz / "archivo" / "aemet_diario").glob("*.csv.gz")):
        ind = f.name[:-7]
        filas = _leer(f)
        if not filas:
            continue
        meta = L["estaciones"].get(ind, {"nombre": ind, "prov": None, "ref_de": None})
        prov = meta.get("ref_de") or meta.get("prov")
        y0, y1 = filas[0][0].year, filas[-1][0].year
        mat = {v: np.full((y1 - y0 + 1, 366), np.nan) for v in VARS}
        corte = None
        for d, vals in filas:
            c = casilla(d.month, d.day)
            for v, x in zip(VARS, vals):
                mat[v][d.year - y0, c] = x
            if not (np.isnan(vals[0]) or np.isnan(vals[1])):
                corte = d
        ref = bool(meta.get("ref_de"))
        series[ind] = Serie(ind=ind, nombre=meta["nombre"], prov=prov, ciudad=L["provincias"][prov]["ciudad"] if ref else None,
                            es_ref=ref, y0=y0, mat=mat, corte=corte)
    # provincias sin estación de capital en el maestro: la del archivo con la serie más larga, citada por su nombre de estación
    for cod in sorted({s.prov for s in series.values() if s.prov} - set(L["provincias"])):
        cands = sorted((s for s in series.values() if s.prov == cod), key=lambda s: -s.n_anios())
        L["provincias"][cod] = {"nombre": cod, "ciudad": None, "ref": cands[0].ind, "ref_nombre": cands[0].nombre, "ref_tipo": "respaldo", "pob": None}
        cands[0].es_ref = True
    return series, L
