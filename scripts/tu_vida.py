#!/usr/bin/env python3
"""«El calor a lo largo de tu vida» · datos por capital · calentamientoglobal.es  (v1.0.0 · 6-12-2026)

Para cada capital con serie diaria larga de AEMET cuenta, año a año, tres cosas:
  calor    días con temperatura máxima de más de 32,0 °C          (como /cambio-climatico-en-<provincia>/)
  noches   noches tropicales: mínima de 20,0 °C o más             (como /noches-tropicales-espana/)
  heladas  días con mínima de 0,0 °C o menos                       (como /heladas/, pero por año natural)

Fuente: archivo/aemet_diario/<indicativo>.csv.gz (valores climatológicos diarios validados de AEMET, la misma
serie que usan las reglas G4 y G5 del almacén). La estación de cada capital es la de scripts/balance_mensual.py
(ESTACIONES); las cinco de SIN_SERIE no tienen serie larga y constan como excluidas con su motivo.

Reglas:
  · año válido para una medida = 350 días o más con el dato que la mide (máxima para calor, mínima para las otras dos);
    los huecos se quedan como huecos (null), nunca se rellenan.
  · inicio de cada medida = primer año válido seguido de al menos 15 años válidos en los 20 siguientes.
  · «infancia» = media de los diez primeros años válidos desde el nacimiento (o desde el inicio de la serie);
    «hoy» = media de los años válidos entre los diez últimos cerrados (exige 7). El año en curso no entra en medias.
  · año de nacimiento admitido: del inicio de la serie (o antes: se dice «desde <año>») al año actual menos 20.
Salida: docs/tu-vida/<slug>.json, <slug>.csv, index.json, municipios.json. Solo biblioteca estándar.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from balance_mensual import ESTACIONES, SIN_SERIE, PROVINCIA  # noqa: E402

VERSION = "1.0.0"
RAIZ = Path(__file__).resolve().parent.parent
DIARIO = RAIZ / "archivo" / "aemet_diario"
SALIDA = RAIZ / "docs" / "tu-vida"
MUNICIPIOS_CSV = Path(__file__).parent / "municipios_fuente.csv"

HOY = date.fromisoformat(os.environ["TUVIDA_HOY"]) if os.environ.get("TUVIDA_HOY") else datetime.now(timezone.utc).date()
CIERRE = HOY.year - 1                 # último año cerrado
EN_CURSO = HOY.year
HOY_DESDE = CIERRE - 9                # los diez últimos años cerrados
NACIMIENTO_MAX = HOY.year - 20

MIN_DIAS = 350
VENTANA_INICIO = (20, 15)
MIN_ANIOS_CAPITAL = 30                # años válidos de calor para publicar la capital
MIN_HOY = 7
MIN_INFANCIA = 7

UMBRAL_CALOR = 32.0                   # máxima > 32,0
UMBRAL_NOCHE = 20.0                   # mínima >= 20,0 (scripts/obtener_temperaturas_nocturnas.py)
UMBRAL_HELADA = 0.0                   # mínima <= 0,0 (scripts/heladas.py)

PAGINA = "https://calentamientoglobal.es/tu-vida/"
PAGES = "https://davidbebow.github.io/temperaturas-mar-espana/tu-vida/"
FUENTE = "AEMET · valores climatológicos diarios validados de la estación de cada capital · cálculo de calentamientoglobal.es"
LICENCIA = "CC BY 4.0"

SLUG = {
    "01": "alava", "02": "albacete", "03": "alicante", "04": "almeria", "05": "avila", "06": "badajoz",
    "07": "baleares", "08": "barcelona", "09": "burgos", "10": "caceres", "11": "cadiz", "12": "castellon",
    "13": "ciudad-real", "14": "cordoba", "15": "a-coruna", "16": "cuenca", "17": "girona", "18": "granada",
    "19": "guadalajara", "20": "gipuzkoa", "21": "huelva", "22": "huesca", "23": "jaen", "24": "leon",
    "25": "lleida", "26": "la-rioja", "27": "lugo", "28": "madrid", "29": "malaga", "30": "murcia",
    "31": "navarra", "32": "ourense", "33": "asturias", "34": "palencia", "35": "las-palmas", "36": "pontevedra",
    "37": "salamanca", "38": "santa-cruz-de-tenerife", "39": "cantabria", "40": "segovia", "41": "sevilla",
    "42": "soria", "43": "tarragona", "44": "teruel", "45": "toledo", "46": "valencia", "47": "valladolid",
    "48": "bizkaia", "49": "zamora", "50": "zaragoza", "51": "ceuta", "52": "melilla",
}
# Nombre de la capital tal como lo lee la gente (ESTACIONES trae «Vitoria», «San Sebastián», «Palma»…)
CIUDAD = {
    "01": "Vitoria-Gasteiz", "07": "Palma", "20": "Donostia-San Sebastián", "31": "Pamplona", "26": "Logroño",
    "48": "Bilbao", "36": "Pontevedra", "35": "Las Palmas de Gran Canaria", "43": "Tarragona",
    "19": "Guadalajara", "33": "Oviedo", "34": "Palencia", "39": "Santander", "51": "Ceuta",
}
MEDIDAS = {
    "calor": {"nombre": "Días de más de 32 °C", "corto": "días de calor",
              "definicion": "Días con temperatura máxima de más de 32,0 °C."},
    "noches": {"nombre": "Noches tropicales", "corto": "noches tropicales",
               "definicion": "Noches con temperatura mínima de 20,0 °C o más."},
    "heladas": {"nombre": "Heladas", "corto": "heladas",
                "definicion": "Días con temperatura mínima de 0,0 °C o menos (cuenta por año natural)."},
}


def log(m: str):
    print(m, flush=True)


def num(v: str):
    v = (v or "").strip()
    if v == "" or v.lower() in ("none", "nan"):
        return None
    try:
        x = float(v.replace(",", "."))
    except ValueError:
        return None
    return x if -60 < x < 60 else None      # fuera de rango = sin dato (no se corrige)


def leer_diario(ide: str):
    p = DIARIO / f"{ide}.csv.gz"
    if not p.exists():
        return None
    A: dict[int, list] = {}
    ultimo = None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["fecha"][:10])
            except (KeyError, ValueError):
                continue
            if d > HOY:
                continue
            a = A.setdefault(d.year, [0, 0, 0, 0, 0])   # n_tx, calor, n_tn, noches, heladas
            tx, tn = num(r.get("tmax")), num(r.get("tmin"))
            if tx is not None:
                a[0] += 1
                a[1] += tx > UMBRAL_CALOR
            if tn is not None:
                a[2] += 1
                a[3] += tn >= UMBRAL_NOCHE
                a[4] += tn <= UMBRAL_HELADA
            if tx is not None or tn is not None:
                ultimo = d if ultimo is None or d > ultimo else ultimo
    return A, ultimo


def inicio(validos: list[int]) -> int | None:
    s = set(validos)
    for y in sorted(validos):
        if sum(1 for k in range(y + 1, y + VENTANA_INICIO[0] + 1) if k in s) >= VENTANA_INICIO[1]:
            return y
    return None


def media(xs):
    return sum(xs) / len(xs) if xs else None


def r0(v):
    """Redondeo único a entero, mitad hacia arriba."""
    if v is None:
        return None
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


def comparar(serie: dict[int, int | None], ini: int, nacimiento: int) -> dict | None:
    """Infancia frente a hoy para quien nació en `nacimiento` (misma lógica que el widget)."""
    desde = max(nacimiento, ini)
    infancia = [y for y in range(desde, CIERRE + 1) if serie.get(y) is not None][:10]
    hoy = [y for y in range(HOY_DESDE, CIERRE + 1) if serie.get(y) is not None]
    if len(infancia) < MIN_INFANCIA or len(hoy) < MIN_HOY:
        return None
    mi, mh = media([serie[y] for y in infancia]), media([serie[y] for y in hoy])
    vida = [y for y in range(desde, CIERRE + 1) if serie.get(y) is not None]
    rec = max(vida, key=lambda y: (serie[y], y))
    return {"desde": desde, "infancia": r0(mi), "infancia_exacta": round(mi, 2), "anios_infancia": [infancia[0], infancia[-1]],
            "hoy": r0(mh), "hoy_exacta": round(mh, 2), "anios_hoy": len(hoy), "cambio": r0(mh) - r0(mi),
            "casi_no_hay": mi < 1 and mh < 1, "record": {"anio": rec, "valor": serie[rec]},
            "total": sum(serie[y] for y in vida), "anios_total": len(vida)}


def calcular(cod: str) -> dict:
    ide, _ciudad, est, tipo = ESTACIONES[cod]
    slug = SLUG[cod]
    leido = leer_diario(ide)
    if leido is None:
        return {"excluida": f"No hay serie diaria de la estación {ide} en el archivo del observatorio."}
    A, ultimo = leido
    series = {"calor": {}, "noches": {}, "heladas": {}}
    for y in sorted(A):
        if y > CIERRE:
            continue
        n_tx, calor, n_tn, noches, heladas = A[y]
        series["calor"][y] = calor if n_tx >= MIN_DIAS else None
        series["noches"][y] = noches if n_tn >= MIN_DIAS else None
        series["heladas"][y] = heladas if n_tn >= MIN_DIAS else None
    medidas = {}
    for m, s in series.items():
        val = [y for y, v in s.items() if v is not None]
        ini = inicio(val)
        if ini is None:
            medidas[m] = {"disponible": False, "motivo": "La serie no tiene años válidos seguidos suficientes."}
            continue
        huecos = [y for y in range(ini, CIERRE + 1) if s.get(y) is None]
        hoy = [y for y in range(HOY_DESDE, CIERRE + 1) if s.get(y) is not None]
        medidas[m] = {"disponible": len(hoy) >= MIN_HOY, "inicio": ini, "anios_validos": len([y for y in val if y >= ini]),
                      "huecos": huecos, "hoy_media": round(media([s[y] for y in hoy]), 2) if hoy else None,
                      "anios_hoy": len(hoy), "nacido_1975": comparar(s, ini, 1975)}
        if not medidas[m]["disponible"]:
            medidas[m]["motivo"] = f"Faltan años válidos entre {HOY_DESDE} y {CIERRE}."
    if medidas["calor"].get("anios_validos", 0) < MIN_ANIOS_CAPITAL:
        return {"excluida": f"La estación {ide} tiene menos de {MIN_ANIOS_CAPITAL} años válidos."}
    ini_global = min(v["inicio"] for v in medidas.values() if v.get("inicio"))
    filas = []
    for y in range(ini_global, CIERRE + 1):
        filas.append([y] + [series[m].get(y) if medidas[m].get("inicio") and y >= medidas[m]["inicio"] else None
                            for m in MEDIDAS])
    curso = A.get(EN_CURSO)
    en_curso = None
    if curso and ultimo and ultimo.year == EN_CURSO:
        en_curso = {"anio": EN_CURSO, "hasta": ultimo.isoformat(), "dias_maxima": curso[0], "dias_minima": curso[2],
                    "calor": curso[1], "noches": curso[3], "heladas": curso[4]}
    ciudad = CIUDAD.get(cod, ESTACIONES[cod][1])
    return {
        "slug": slug, "cod": cod, "ciudad": ciudad, "provincia": PROVINCIA[cod],
        "estacion": {"indicativo": ide, "nombre": est, "tipo": tipo},
        "cierre": CIERRE, "periodo_hoy": [HOY_DESDE, CIERRE], "nacimiento_max": NACIMIENTO_MAX,
        "medidas": medidas, "columnas": ["anio"] + list(MEDIDAS), "serie": filas, "en_curso": en_curso,
        "fuente": FUENTE, "licencia": LICENCIA, "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "urls": {"herramienta": f"{PAGINA}?c={slug}", "json": f"{PAGES}{slug}.json", "csv": f"{PAGES}{slug}.csv",
                 "provincia": f"https://calentamientoglobal.es/cambio-climatico-en-{slug}/"},
    }


def csv_capital(d: dict) -> str:
    out = io.StringIO()
    out.write(f"# Fuente: calentamientoglobal.es con datos de AEMET (estación {d['estacion']['nombre']}, "
              f"{d['estacion']['indicativo']}) · {LICENCIA} · {PAGINA}?c={d['slug']}\n")
    out.write("# Vacío = año con menos de 350 días con dato (hueco, no se rellena). El año en curso no se incluye.\n")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["anio", "dias_mas_de_32", "noches_tropicales", "heladas"])
    for f in d["serie"]:
        w.writerow(["" if v is None else v for v in f])
    return out.getvalue()


def escribir(p: Path, texto: str):
    if p.exists() and p.read_text(encoding="utf-8") == texto:
        return
    p.write_text(texto, encoding="utf-8")



def escribir_json(p: Path, obj, indent=None):
    t = json.dumps(obj, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
    if p.exists():
        viejo = json.loads(p.read_text(encoding="utf-8"))
        a, b = dict(viejo), dict(obj)
        a.pop("generado", None), b.pop("generado", None)
        if a == b:
            return
    p.write_text(t + "\n", encoding="utf-8")


def municipios() -> dict:
    prov = {c: (SLUG[c] if c in ESTACIONES else None) for c in SLUG}
    mun = {}
    with open(MUNICIPIOS_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            ine = (r.get("codigoine") or "").strip().zfill(5)
            if len(ine) == 5 and ine[:2] in prov and prov[ine[:2]]:
                mun[ine] = prov[ine[:2]]
    return {"_": f"Código INE de municipio → slug de la capital de su provincia (docs/tu-vida/<slug>.json) · v{VERSION}",
            "provincias": prov, "municipios": mun}


def gancho(n: dict | None) -> dict | None:
    """Lo que necesita el bloque «tu capital» de los municipios (plugin cg-tu-vida) para un nacido en 1975."""
    if not n:
        return None
    return {k: n[k] for k in ("desde", "anios_infancia", "infancia", "hoy", "cambio", "casi_no_hay")}


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    capitales, excluidas = [], []
    for cod in sorted(SLUG):
        slug = SLUG[cod]
        if cod in SIN_SERIE or cod not in ESTACIONES:
            excluidas.append({"slug": slug, "provincia": PROVINCIA[cod], "motivo": SIN_SERIE.get(cod, "Sin estación.")})
            continue
        d = calcular(cod)
        if "excluida" in d:
            excluidas.append({"slug": slug, "provincia": PROVINCIA[cod], "motivo": d["excluida"]})
            continue
        escribir_json(SALIDA / f"{slug}.json", d)
        escribir(SALIDA / f"{slug}.csv", csv_capital(d))
        capitales.append({"slug": slug, "ciudad": d["ciudad"], "provincia": d["provincia"],
                          "estacion": d["estacion"]["nombre"], "indicativo": d["estacion"]["indicativo"],
                          "tipo": d["estacion"]["tipo"],
                          "inicio": {m: v.get("inicio") for m, v in d["medidas"].items()},
                          "disponible": {m: v.get("disponible", False) for m, v in d["medidas"].items()},
                          "nacido_1975": {m: gancho(v.get("nacido_1975")) for m, v in d["medidas"].items()}})
        log(f"{slug:24} {d['estacion']['indicativo']:6} " + " ".join(
            f"{m}:{v.get('inicio')}" for m, v in d["medidas"].items()))
    capitales.sort(key=lambda c: unicodedata.normalize("NFD", c["ciudad"]).encode("ascii", "ignore").decode())
    escribir_json(SALIDA / "index.json", {
        "_": f"«El calor a lo largo de tu vida» · v{VERSION}", "version": VERSION,
        "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cierre": CIERRE, "periodo_hoy": [HOY_DESDE, CIERRE], "nacimiento_max": NACIMIENTO_MAX,
        "medidas": MEDIDAS, "reglas": {"anio_valido": f"{MIN_DIAS} días o más con dato", "infancia":
            "media de los diez primeros años válidos desde el nacimiento", "hoy":
            f"media de los años válidos entre {HOY_DESDE} y {CIERRE}"},
        "fuente": FUENTE, "licencia": LICENCIA, "pagina": PAGINA,
        "capitales": capitales, "excluidas": excluidas}, indent=1)
    escribir_json(SALIDA / "municipios.json", municipios())
    log(f"{len(capitales)} capitales, {len(excluidas)} excluidas")


if __name__ == "__main__":
    main()
