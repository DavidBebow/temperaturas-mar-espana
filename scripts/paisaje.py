#!/usr/bin/env python3
"""«El paisaje del calor» · datos por capital · calentamientoglobal.es  (v1.0.0 · 6-12-2026)

Para cada capital con serie diaria larga de AEMET escribe la máxima y la mínima de cada día, año a año, para pintar
el terreno 3D de docs/paisaje/index.html, más una imagen fija del terreno (la que se ve antes de pulsar «Explorar en
3D») y un CSV diario para la capa «Reutilizar».

Fuente y reglas: las MISMAS que «El calor a lo largo de tu vida» (scripts/tu_vida.py), para que las dos piezas den
las mismas cifras: archivo/aemet_diario/<indicativo>.csv.gz, estaciones de scripts/balance_mensual.py, umbrales,
año válido (350 días con dato), inicio de cada medida y periodo «hoy» se importan de tu_vida.py.
Los huecos se quedan como null: no se rellenan.

Salida:
  docs/paisaje/<slug>.json      máximas y mínimas diarias (décimas de °C, 366 huecos por año, día del año bisiesto)
                                + cuentas por año y resumen de los tres modos
  docs/paisaje/<slug>-tn.json   solo si <slug>.json pasara de 400 KB con las dos series (hoy no pasa ninguna)
  docs/paisaje/<slug>.csv       fecha, máxima, mínima
  docs/paisaje/img/<slug>.jpg   imagen fija del terreno (1200 × 750)
  docs/paisaje/index.json       capitales, estación, primer año, años incompletos, excluidas con su motivo
Dependencias: numpy y matplotlib (gratuitas) para la imagen; el resto, biblioteca estándar.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import tu_vida as TV  # noqa: E402  (umbrales, reglas, estaciones y nombres: una sola fuente)
from balance_mensual import ESTACIONES, SIN_SERIE, PROVINCIA  # noqa: E402

VERSION = "1.0.0"
RAIZ = Path(__file__).resolve().parent.parent
DIARIO = RAIZ / "archivo" / "aemet_diario"
SALIDA = RAIZ / "docs" / "paisaje"
PESO_MAX = 400 * 1024
PAGINA = "https://calentamientoglobal.es/paisaje-del-calor/"
PAGES = "https://davidbebow.github.io/temperaturas-mar-espana/paisaje/"
FUENTE = TV.FUENTE
LICENCIA = TV.LICENCIA
SIN_IMAGEN = os.environ.get("PAISAJE_SIN_IMAGEN") == "1"

MODOS = {
    "calor": {"nombre": "Calor", "serie": "tx", "umbral": 32.0, "frase": "días de más de 32 °C",
              "definicion": TV.MEDIDAS["calor"]["definicion"]},
    "noches": {"nombre": "Noches", "serie": "tn", "umbral": 20.0, "frase": "noches tropicales",
               "definicion": TV.MEDIDAS["noches"]["definicion"]},
    "heladas": {"nombre": "Heladas", "serie": "tn", "umbral": 0.0, "frase": "heladas",
                "definicion": TV.MEDIDAS["heladas"]["definicion"]},
}


def log(m: str):
    print(m, flush=True)


def k_dia(d: date) -> int:
    """Posición en un año bisiesto (0..365): el 29-2 tiene su sitio."""
    return (date(2000, d.month, d.day) - date(2000, 1, 1)).days


def leer(ide: str):
    p = DIARIO / f"{ide}.csv.gz"
    if not p.exists():
        return None, None
    A: dict[int, tuple[list, list]] = {}
    ultimo = None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["fecha"][:10])
            except (KeyError, ValueError):
                continue
            if d > TV.HOY:
                continue
            tx, tn = TV.num(r.get("tmax")), TV.num(r.get("tmin"))
            if tx is None and tn is None:
                continue
            a = A.setdefault(d.year, ([None] * 366, [None] * 366))
            k = k_dia(d)
            if tx is not None:
                a[0][k] = int(round(tx * 10))
            if tn is not None:
                a[1][k] = int(round(tn * 10))
            ultimo = d if ultimo is None or d > ultimo else ultimo
    return A, ultimo


def extremo(v: list, mayor: bool):
    best, kb = None, None
    for k, x in enumerate(v):
        if x is None:
            continue
        if best is None or (x > best if mayor else x < best):
            best, kb = x, k
    return best, kb


def cuentas(tx: list, tn: list) -> dict:
    """Mismas cuentas que tu_vida.leer_diario, sobre décimas (x/10 compara igual que el float del CSV)."""
    nx = sum(v is not None for v in tx)
    nn = sum(v is not None for v in tn)
    return {
        "nx": nx, "nn": nn,
        "calor": sum(1 for v in tx if v is not None and v / 10 > TV.UMBRAL_CALOR),
        "noches": sum(1 for v in tn if v is not None and v / 10 >= TV.UMBRAL_NOCHE),
        "heladas": sum(1 for v in tn if v is not None and v / 10 <= TV.UMBRAL_HELADA),
    }


def calcular(cod: str):
    ide, _c, est, tipo = ESTACIONES[cod]
    slug = TV.SLUG[cod]
    A, ultimo = leer(ide)
    if A is None:
        return None, f"No hay serie diaria de la estación {ide} en el archivo del observatorio."
    C = {y: cuentas(*A[y]) for y in A}
    series = {m: {y: (C[y][m] if C[y]["nx" if m == "calor" else "nn"] >= TV.MIN_DIAS else None)
                  for y in C if y <= TV.CIERRE} for m in MODOS}
    resumen, inicios = {}, {}
    for m, s in series.items():
        val = [y for y, v in s.items() if v is not None]
        ini = TV.inicio(val)
        inicios[m] = ini
        if ini is None:
            resumen[m] = None
            continue
        c = TV.comparar(s, ini, ini)          # primeros diez años válidos frente a los de 2016-2025: como tu-vida
        resumen[m] = None if c is None else {
            "primeros": c["infancia"], "primeros_exacta": c["infancia_exacta"], "anios_primeros": c["anios_infancia"],
            "hoy": c["hoy"], "hoy_exacta": c["hoy_exacta"], "anios_hoy": c["anios_hoy"],
            "periodo_hoy": [TV.HOY_DESDE, TV.CIERRE], "cambio": c["cambio"], "casi_no_hay": c["casi_no_hay"],
            "record": c["record"]}
    if series["calor"] and sum(1 for y, v in series["calor"].items()
                               if v is not None and inicios["calor"] and y >= inicios["calor"]) < TV.MIN_ANIOS_CAPITAL:
        return None, f"La estación {ide} tiene menos de {TV.MIN_ANIOS_CAPITAL} años válidos."
    y0 = min(v for v in inicios.values() if v)
    y1 = TV.CIERRE
    anios = list(range(y0, y1 + 1))
    vacio = ([None] * 366, [None] * 366)
    tx = [A.get(y, vacio)[0] for y in anios]
    tn = [A.get(y, vacio)[1] for y in anios]
    filas = []
    for i, y in enumerate(anios):
        c = C.get(y) or cuentas(*vacio)
        mx, kx = extremo(tx[i], True)
        mn, kn = extremo(tn[i], False)
        noche_max, kmn = extremo(tn[i], True)
        filas.append([y, c["nx"], c["nn"], c["calor"], c["noches"], c["heladas"], mx, kx, mn, kn, noche_max, kmn])
    inc_x = [y for y, f in zip(anios, filas) if f[1] < TV.MIN_DIAS]
    inc_n = [y for y, f in zip(anios, filas) if f[2] < TV.MIN_DIAS]
    ciudad = TV.CIUDAD.get(cod, ESTACIONES[cod][1])
    d = {
        "_": f"«El paisaje del calor» · v{VERSION} · décimas de °C · 366 huecos por año (día del año bisiesto, "
             "el 29-2 es el hueco 59) · null = sin dato",
        "slug": slug, "cod": cod, "ciudad": ciudad, "provincia": PROVINCIA[cod],
        "estacion": {"indicativo": ide, "nombre": est, "tipo": tipo},
        "y0": y0, "y1": y1, "hasta": ultimo.isoformat() if ultimo else None, "min_dias": TV.MIN_DIAS,
        "inicio": inicios, "incompletos": {"tx": inc_x, "tn": inc_n},
        "columnas_anios": ["anio", "dias_maxima", "dias_minima", "calor", "noches", "heladas",
                           "max_tx", "dia_max_tx", "min_tn", "dia_min_tn", "max_tn", "dia_max_tn"],
        "anios": filas, "resumen": resumen,
        "fuente": FUENTE, "licencia": LICENCIA,
        "urls": {"pieza": f"{PAGINA}?c={slug}", "csv": f"{PAGES}{slug}.csv", "json": f"{PAGES}{slug}.json",
                 "imagen": f"{PAGES}img/{slug}.jpg", "tu_vida": f"{TV.PAGINA}?c={slug}"},
        "tx": tx, "tn": tn,
    }
    return d, None


def volcar(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def escribir(p: Path, texto: str | bytes):
    modo = "wb" if isinstance(texto, bytes) else "w"
    if p.exists():
        viejo = p.read_bytes() if modo == "wb" else p.read_text(encoding="utf-8")
        if viejo == texto:
            return False
    if modo == "wb":
        p.write_bytes(texto)
    else:
        p.write_text(texto, encoding="utf-8")
    return True


def csv_diario(d: dict) -> str:
    out = io.StringIO()
    out.write(f"# Fuente: calentamientoglobal.es con datos de AEMET (estación {d['estacion']['nombre']}, "
              f"{d['estacion']['indicativo']}) · {LICENCIA} · {PAGINA}?c={d['slug']}\n")
    out.write("# Temperatura máxima y mínima de cada día en °C. Vacío = día sin dato (no se rellena).\n")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["fecha", "tmax", "tmin"])
    for i, y in enumerate(range(d["y0"], d["y1"] + 1)):
        f = date(y, 1, 1)
        while f.year == y:
            k = k_dia(f)
            x, n = d["tx"][i][k], d["tn"][i][k]
            w.writerow([f.isoformat(), "" if x is None else f"{x / 10:.1f}", "" if n is None else f"{n / 10:.1f}"])
            f += timedelta(days=1)
    return out.getvalue()


# ───────────────────────── imagen fija ─────────────────────────
def suavizar(tx: list) -> list:
    """Media de 7 días centrada, solo con días con dato (≥ 4 de 7); si no, None (se pinta gris y plano)."""
    out = []
    for f in tx:
        fila = []
        for k in range(366):
            vs = [f[j] for j in range(max(0, k - 3), min(366, k + 4)) if f[j] is not None]
            fila.append(sum(vs) / len(vs) / 10 if len(vs) >= 4 else None)
        out.append(fila)
    return out


def imagen(d: dict) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap

    S = suavizar(d["tx"])[::-1]          # el año más reciente delante, como en la pieza
    Z = np.array([[np.nan if v is None else v for v in f] for f in S], dtype=float)
    ny = Z.shape[0]
    X, Y = np.meshgrid(np.arange(366), np.arange(ny))
    rampa = LinearSegmentedColormap.from_list("cg", ["#2f6fb0", "#f2c14e", "#e4572e"])
    t = np.clip((np.nan_to_num(Z, nan=12.0) - 12) / 28, 0, 1)
    caras = rampa(t)
    caras[np.isnan(Z)] = (0.29, 0.33, 0.38, 1.0)
    Zp = np.where(np.isnan(Z), 8.0, Z)
    fig = plt.figure(figsize=(12, 7.5), dpi=100, facecolor="#0f1419")
    ax = fig.add_axes([-0.05, -0.06, 1.1, 1.0], projection="3d", facecolor="#0f1419")
    ax.plot_surface(X, Y, Zp, facecolors=caras, rstride=1, cstride=2, linewidth=0, antialiased=False, shade=True)
    ax.set_box_aspect((366, max(190, min(240, ny * 2.3)), 105), zoom=1.12)
    ax.view_init(elev=30, azim=-58)
    ax.set_xlim(0, 365)
    ax.set_ylim(0, ny - 1)
    ax.set_zlim(8, 46)
    ax.set_axis_off()
    fig.text(0.04, 0.93, f"El paisaje del calor · {d['ciudad']}", color="#f2f0ea", fontsize=26, fontweight="bold")
    fig.text(0.04, 0.885, f"Temperatura máxima de cada día, {d['y0']}-{d['y1']}. Una franja por año, de enero a diciembre.",
             color="#9fb3c8", fontsize=14)
    fig.text(0.04, 0.04, f"AEMET · estación {d['estacion']['nombre']} ({d['estacion']['indicativo']})",
             color="#9fb3c8", fontsize=12)
    fig.text(0.96, 0.04, "calentamientoglobal.es", color="#f2f0ea", fontsize=14, fontweight="bold", ha="right")
    buf = io.BytesIO()
    fig.savefig(buf, format="jpg", facecolor="#0f1419", pil_kwargs={"quality": 82, "optimize": True})
    plt.close(fig)
    return buf.getvalue()


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / "img").mkdir(exist_ok=True)
    capitales, excluidas = [], []
    for cod in sorted(TV.SLUG):
        slug = TV.SLUG[cod]
        if cod in SIN_SERIE or cod not in ESTACIONES:
            excluidas.append({"slug": slug, "provincia": PROVINCIA[cod], "motivo": SIN_SERIE.get(cod, "Sin estación.")})
            continue
        d, motivo = calcular(cod)
        if d is None:
            excluidas.append({"slug": slug, "provincia": PROVINCIA[cod], "motivo": motivo})
            continue
        texto = volcar(d)
        aparte = len(texto.encode()) > PESO_MAX
        if aparte:
            tn = d.pop("tn")
            d["tn_aparte"] = f"{slug}-tn.json"
            escribir(SALIDA / f"{slug}-tn.json", volcar({"slug": slug, "y0": d["y0"], "tn": tn}) + "\n")
            texto = volcar(d)
            d["tn"] = tn
        else:
            (SALIDA / f"{slug}-tn.json").unlink(missing_ok=True)
        cambia = escribir(SALIDA / f"{slug}.json", texto + "\n")
        escribir(SALIDA / f"{slug}.csv", csv_diario(d))
        if not SIN_IMAGEN and (cambia or not (SALIDA / "img" / f"{slug}.jpg").exists()):
            escribir(SALIDA / "img" / f"{slug}.jpg", imagen(d))
        capitales.append({"slug": slug, "ciudad": d["ciudad"], "provincia": d["provincia"],
                          "estacion": d["estacion"]["nombre"], "indicativo": d["estacion"]["indicativo"],
                          "tipo": d["estacion"]["tipo"], "y0": d["y0"], "y1": d["y1"], "inicio": d["inicio"],
                          "incompletos": d["incompletos"], "kb": round(len(texto.encode()) / 1024),
                          "tn_aparte": aparte})
        log(f"{slug:24} {d['estacion']['indicativo']:6} {d['y0']}-{d['y1']} {len(texto.encode()) // 1024:4d} KB "
            f"incompletos tx {d['incompletos']['tx']}")
    capitales.sort(key=lambda c: unicodedata.normalize("NFD", c["ciudad"]).encode("ascii", "ignore").decode())
    idx = {"_": f"«El paisaje del calor» · v{VERSION}", "version": VERSION,
           "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "cierre": TV.CIERRE, "periodo_hoy": [TV.HOY_DESDE, TV.CIERRE], "min_dias": TV.MIN_DIAS,
           "modos": MODOS, "fuente": FUENTE, "licencia": LICENCIA, "pagina": PAGINA,
           "capitales": capitales, "excluidas": excluidas}
    viejo = SALIDA / "index.json"
    if viejo.exists():
        a = json.loads(viejo.read_text(encoding="utf-8"))
        a.pop("generado", None)
        b = dict(idx)
        b.pop("generado", None)
        if a == b:
            idx = None
    if idx:
        viejo.write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    log(f"{len(capitales)} capitales, {len(excluidas)} excluidas")


if __name__ == "__main__":
    main()
