#!/usr/bin/env python3
"""«Las estaciones de tu capital» · datos por capital · calentamientoglobal.es  (v1.0.0 · 7-12-2026)

Cuánto se han movido las cuatro estaciones del año en cada capital, con el termómetro de AEMET.

Estaciones térmicas, no de calendario (método fijado por David el 7-12-2026):
  · media diaria = (máxima + mínima) / 2;
  · media móvil centrada de 31 días (mínimo 25 días con dato);
  · umbrales p75 («tiempo de verano») y p25 («tiempo de invierno») de todos los días del periodo de referencia,
    en cada capital por separado;
  · verano: del primer al último día del año con la media móvil >= p75;
  · invierno: empieza el primer día <= p25 desde el 1 de agosto (puede caer en enero) y acaba el último día <= p25
    de enero a junio; su duración se calcula con las fechas medias de inicio y fin;
  · primavera y otoño: lo que queda entre medias.

Periodos:
  · serie larga (15 años válidos o más en 1961-1990): 1961-1990 frente a los 30 últimos años cerrados;
  · serie corta: sus primeros 15 años completos frente a los 15 últimos cerrados (umbrales de sus primeros 15 años).
    No se compara con las de serie larga ni entra en la clasificación.

Fuente: archivo/aemet_diario/<indicativo>.csv.gz (valores climatológicos diarios validados), la estación de cada
capital según scripts/balance_mensual.py (ESTACIONES); las de SIN_SERIE constan como excluidas con su motivo.
Salida: docs/estaciones-anio/<slug>.json, <slug>.csv e index.json. Solo biblioteca estándar.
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
from balance_mensual import ESTACIONES, SIN_SERIE, PROVINCIA  # noqa: E402
from tu_vida import SLUG, CIUDAD  # noqa: E402

VERSION = "1.0.0"
RAIZ = Path(__file__).resolve().parent.parent
DIARIO = RAIZ / "archivo" / "aemet_diario"
SALIDA = RAIZ / "docs" / "estaciones-anio"

HOY = date.fromisoformat(os.environ["ESTACIONES_HOY"]) if os.environ.get("ESTACIONES_HOY") else datetime.now(timezone.utc).date()
CIERRE = HOY.year - 1
VENT = int(os.environ.get("ESTACIONES_VENTANA", "31"))
MINV = round(VENT * 25 / 31)
COB = 0.95                     # cobertura de la media móvil exigida en el tramo que decide cada fecha
REF_LARGA = (1961, 1990)
ANIOS_RECIENTES_LARGA = 30
ANIOS_CORTA = 15
MIN_LARGA = 15                 # años válidos por periodo, serie larga
MIN_CORTA = 10                 # años válidos por periodo, serie corta
MIN_DIAS_ANIO = 350            # año completo para empezar la serie corta

PAGINA = "https://calentamientoglobal.es/estaciones-del-ano/"
PAGES = "https://davidbebow.github.io/temperaturas-mar-espana/estaciones-anio/"
FUENTE = "AEMET · valores climatológicos diarios validados de la estación de cada capital · cálculo de calentamientoglobal.es"
LICENCIA = "CC BY 4.0"
MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def log(m: str):
    print(m, flush=True)


def num(v):
    v = (v or "").strip()
    if not v or v.lower() in ("none", "nan"):
        return None
    try:
        x = float(v.replace(",", "."))
    except ValueError:
        return None
    return x if -60 < x < 60 else None


def leer(ide: str):
    p = DIARIO / f"{ide}.csv.gz"
    if not p.exists():
        return None
    out = {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                d = date.fromisoformat(r["fecha"][:10])
            except (KeyError, ValueError):
                continue
            if d.year > CIERRE:
                continue
            tx, tn = num(r.get("tmax")), num(r.get("tmin"))
            out[d] = (tx + tn) / 2 if tx is not None and tn is not None else None
    return out


def percentil(xs: list[float], p: float) -> float:
    """Percentil con interpolación lineal (el mismo que numpy.percentile por defecto)."""
    s = sorted(xs)
    k = (len(s) - 1) * p / 100
    i = int(k)
    return s[i] if i + 1 >= len(s) else s[i] + (s[i + 1] - s[i]) * (k - i)


def r0(v):
    if v is None:
        return None
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


def r1(v):
    return None if v is None else round(v + 1e-9, 1)


class Serie:
    def __init__(self, diario: dict[date, float | None]):
        self.d0 = min(diario)
        self.d1 = max(diario)
        n = (self.d1 - self.d0).days + 1
        self.tm = [diario.get(self.d0 + timedelta(i)) for i in range(n)]
        h = VENT // 2
        cs, cn = [0.0], [0]
        for v in self.tm:
            cs.append(cs[-1] + (v or 0.0))
            cn.append(cn[-1] + (v is not None))
        self.ma = []
        for i in range(n):
            a, b = max(0, i - h), min(n, i + h + 1)
            c = cn[b] - cn[a]
            self.ma.append((cs[b] - cs[a]) / c if c >= MINV else None)

    def idx(self, d: date) -> int:
        return (d - self.d0).days

    def tramo(self, a: date, b: date):
        i0, i1 = self.idx(a), self.idx(b)
        if i0 < 0 or i1 >= len(self.ma):
            return None
        return self.ma[i0:i1 + 1]

    def dias_validos(self, y: int) -> int:
        i0, i1 = self.idx(date(y, 1, 1)), self.idx(date(y, 12, 31))
        if i0 < 0 or i1 >= len(self.tm):
            return 0
        return sum(v is not None for v in self.tm[i0:i1 + 1])

    def umbrales(self, ref: tuple[int, int]):
        a, b = max(0, self.idx(date(ref[0], 1, 1))), self.idx(date(ref[1], 12, 31))
        xs = [v for v in self.tm[a:b + 1] if v is not None]
        return percentil(xs, 75), percentil(xs, 25)

    def anuales(self, p75: float, p25: float) -> dict[int, dict]:
        cob = lambda t: sum(v is not None for v in t) / len(t)
        out = {}
        for y in range(self.d0.year, self.d1.year + 1):
            r = {}
            t = self.tramo(date(y, 1, 1), date(y, 12, 31))
            if t is not None and cob(t[90:304]) >= COB:
                w = [i for i, v in enumerate(t) if v is not None and v >= p75]
                if w:
                    r["ver_ini"], r["ver_fin"] = w[0], w[-1]
                    r["ver_dur"] = w[-1] - w[0] + 1
            t = self.tramo(date(y, 1, 1), date(y, 6, 30))
            if t is not None and cob(t) >= COB:
                w = [i for i, v in enumerate(t) if v is not None and v <= p25]
                if w:
                    r["inv_fin"] = w[-1]
            t = self.tramo(date(y, 8, 1), date(y + 1, 4, 30))
            if t is not None and cob(t[:200]) >= COB:
                w = [i for i, v in enumerate(t) if v is not None and v <= p25]
                if w:
                    r["inv_ini"] = w[0] + (date(y, 8, 1) - date(y, 1, 1)).days
            out[y] = r
        return out


def media_periodo(anual: dict, per: tuple[int, int], k: str, minimo: int):
    v = [anual[y][k] for y in range(per[0], per[1] + 1) if k in anual.get(y, {})]
    return (sum(v) / len(v) if len(v) >= minimo else None), len(v)


def fecha_txt(doy: float | None) -> str | None:
    if doy is None:
        return None
    d = date(2001, 1, 1) + timedelta(r0(doy) % 365)
    return f"{d.day} {MES[d.month - 1]}"


def calcular(cod: str) -> dict:
    ide, _c, est, tipo_est = ESTACIONES[cod]
    diario = leer(ide)
    if not diario:
        return {"excluida": f"No hay serie diaria de la estación {ide} en el archivo del observatorio."}
    s = Serie(diario)
    # ¿serie larga?
    p75, p25 = None, None
    tipo = None
    validos_ref = [y for y in range(REF_LARGA[0], REF_LARGA[1] + 1) if s.dias_validos(y) >= 300]
    if len(validos_ref) >= MIN_LARGA:
        p75, p25 = s.umbrales(REF_LARGA)
        anual = s.anuales(p75, p25)
        ref = REF_LARGA
        rec = (CIERRE - ANIOS_RECIENTES_LARGA + 1, CIERRE)
        minimo = MIN_LARGA
        n_ver = media_periodo(anual, ref, "ver_dur", 1)[1]
        n_inv = min(media_periodo(anual, ref, "inv_ini", 1)[1], media_periodo(anual, ref, "inv_fin", 1)[1])
        if n_ver >= MIN_LARGA and n_inv >= MIN_LARGA:
            tipo = "larga"
    if tipo is None:
        completos = [y for y in range(s.d0.year, CIERRE + 1) if s.dias_validos(y) >= MIN_DIAS_ANIO]
        if not completos:
            return {"excluida": f"La estación {ide} no tiene ningún año completo."}
        y0 = completos[0]
        ref = (y0, y0 + ANIOS_CORTA - 1)
        rec = (CIERRE - ANIOS_CORTA + 1, CIERRE)
        if ref[1] >= rec[0]:
            return {"excluida": f"La estación {ide} empieza en {y0}: no da para dos periodos de {ANIOS_CORTA} años sin solaparse."}
        p75, p25 = s.umbrales(ref)
        anual = s.anuales(p75, p25)
        minimo = MIN_CORTA
        tipo = "corta"
    M = {}
    for k in ["ver_ini", "ver_fin", "ver_dur", "inv_ini", "inv_fin"]:
        a, na = media_periodo(anual, ref, k, minimo)
        b, nb = media_periodo(anual, rec, k, minimo)
        M[k] = (a, b, na, nb)
    if any(M[k][0] is None or M[k][1] is None for k in M):
        falta = [k for k in M if M[k][0] is None or M[k][1] is None]
        return {"excluida": f"Faltan años válidos en algún periodo ({', '.join(falta)})."}

    def par(a, b, n_a, n_b, fechas=False):
        o = {"antes": r1(a), "ahora": r1(b), "cambio": r0(b - a), "anios": [n_a, n_b]}
        if fechas:
            o["antes_txt"], o["ahora_txt"] = fecha_txt(a), fecha_txt(b)
        return o

    vi, vf, vd, ii, inf = (M[k] for k in ["ver_ini", "ver_fin", "ver_dur", "inv_ini", "inv_fin"])
    dur_inv = lambda i, f: 365 + f - i + 1
    dur_pri = lambda f_inv, i_ver: i_ver - f_inv - 1
    dur_oto = lambda f_ver, i_inv: i_inv - f_ver - 1
    n_inv = (min(ii[2], inf[2]), min(ii[3], inf[3]))
    est4 = {
        "verano": {"inicio": par(*vi, True), "fin": par(*vf, True), "duracion": par(*vd)},
        "invierno": {"inicio": par(*ii, True), "fin": par(*inf, True),
                     "duracion": par(dur_inv(ii[0], inf[0]), dur_inv(ii[1], inf[1]), *n_inv)},
        "primavera": {"inicio": {**par(inf[0] + 1, inf[1] + 1, inf[2], inf[3], True)},
                      "fin": {**par(vi[0] - 1, vi[1] - 1, vi[2], vi[3], True)},
                      "duracion": par(dur_pri(inf[0], vi[0]), dur_pri(inf[1], vi[1]), min(inf[2], vi[2]), min(inf[3], vi[3]))},
        "otono": {"inicio": {**par(vf[0] + 1, vf[1] + 1, vf[2], vf[3], True)},
                  "fin": {**par(ii[0] - 1, ii[1] - 1, ii[2], ii[3], True)},
                  "duracion": par(dur_oto(vf[0], ii[0]), dur_oto(vf[1], ii[1]), min(vf[2], ii[2]), min(vf[3], ii[3]))},
    }
    # el cambio de duración del verano usa la media de las duraciones de cada año; el del invierno, las fechas medias
    serie = []
    for y in sorted(anual):
        r = anual[y]
        if y < s.d0.year or y > CIERRE:
            continue
        serie.append([y, r.get("ver_ini"), r.get("ver_fin"), r.get("inv_fin"), r.get("inv_ini")])
    slug = SLUG[cod]
    return {
        "slug": slug, "cod": cod, "ciudad": CIUDAD.get(cod, ESTACIONES[cod][1]), "provincia": PROVINCIA[cod],
        "estacion": {"indicativo": ide, "nombre": est, "tipo": tipo_est, "desde": s.d0.year},
        "tipo": tipo, "periodos": {"antes": list(ref), "ahora": list(rec)},
        "umbrales": {"verano": r1(p75), "invierno": r1(p25)},
        "estaciones": est4,
        "columnas_serie": ["anio", "verano_empieza", "verano_acaba", "invierno_acaba", "invierno_empieza"],
        "nota_serie": "Día del año contado desde 0 (0 = 1 de enero). «invierno_empieza» puede pasar de 365: cae en enero siguiente. Vacío = año sin dato suficiente.",
        "serie": serie,
        "ventana": VENT, "cierre": CIERRE,
        "fuente": FUENTE, "licencia": LICENCIA, "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "urls": {"herramienta": f"{PAGINA}?c={slug}", "json": f"{PAGES}{slug}.json", "csv": f"{PAGES}{slug}.csv",
                 "provincia": f"https://calentamientoglobal.es/cambio-climatico-en-{slug}/"},
    }


def csv_capital(d: dict) -> str:
    out = io.StringIO()
    out.write(f"# Fuente: calentamientoglobal.es con datos de AEMET (estación {d['estacion']['nombre']}, "
              f"{d['estacion']['indicativo']}) · {LICENCIA} · {PAGINA}?c={d['slug']}\n")
    out.write(f"# Estaciones térmicas con umbrales de {d['periodos']['antes'][0]}-{d['periodos']['antes'][1]}: "
              f"verano = media de {VENT} días >= {d['umbrales']['verano']} °C; invierno = <= {d['umbrales']['invierno']} °C. "
              "Día del año contado desde 0 (0 = 1 de enero); invierno_empieza puede pasar de 365 (enero siguiente).\n")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(d["columnas_serie"])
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
        try:
            viejo = json.loads(p.read_text(encoding="utf-8"))
            a, b = dict(viejo), dict(obj)
            a.pop("generado", None), b.pop("generado", None)
            if a == b:
                return
        except json.JSONDecodeError:
            pass
    p.write_text(t + "\n", encoding="utf-8")


def resumen(d: dict) -> dict:
    e = d["estaciones"]
    return {"slug": d["slug"], "ciudad": d["ciudad"], "provincia": d["provincia"], "estacion": d["estacion"]["nombre"],
            "indicativo": d["estacion"]["indicativo"], "tipo_estacion": d["estacion"]["tipo"], "tipo": d["tipo"],
            "periodos": d["periodos"],
            "verano": e["verano"]["duracion"]["cambio"], "invierno": e["invierno"]["duracion"]["cambio"],
            "primavera": e["primavera"]["inicio"]["cambio"], "otono": e["otono"]["inicio"]["cambio"],
            "verano_empieza": e["verano"]["inicio"]["cambio"], "verano_acaba": e["verano"]["fin"]["cambio"],
            "verano_dias": [e["verano"]["duracion"]["antes"], e["verano"]["duracion"]["ahora"]],
            "invierno_dias": [e["invierno"]["duracion"]["antes"], e["invierno"]["duracion"]["ahora"]],
            "ref_incompleta": d["tipo"] == "larga" and min(e["verano"]["duracion"]["anios"][0], e["invierno"]["duracion"]["anios"][0]) < 25}


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    capitales, excluidas = [], []
    for cod in sorted(SLUG):
        slug = SLUG[cod]
        if cod in SIN_SERIE or cod not in ESTACIONES:
            excluidas.append({"slug": slug, "ciudad": CIUDAD.get(cod, PROVINCIA[cod]), "provincia": PROVINCIA[cod],
                              "motivo": SIN_SERIE.get(cod, "Sin estación.")})
            continue
        d = calcular(cod)
        if "excluida" in d:
            excluidas.append({"slug": slug, "ciudad": CIUDAD.get(cod, ESTACIONES[cod][1]), "provincia": PROVINCIA[cod], "motivo": d["excluida"]})
            continue
        escribir_json(SALIDA / f"{slug}.json", d)
        escribir(SALIDA / f"{slug}.csv", csv_capital(d))
        capitales.append(resumen(d))
        v = d["estaciones"]["verano"]["duracion"]
        log(f"{slug:24} {d['tipo']:6} {d['periodos']['antes']}→{d['periodos']['ahora']} verano {v['antes']}→{v['ahora']} ({v['cambio']:+})")
    capitales.sort(key=lambda c: unicodedata.normalize("NFD", c["ciudad"]).encode("ascii", "ignore").decode())
    escribir_json(SALIDA / "index.json", {
        "_": f"«Las estaciones de tu capital» · v{VERSION}", "version": VERSION,
        "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "cierre": CIERRE,
        "metodo": {"ventana_dias": VENT, "minimo_dias_ventana": MINV,
                   "larga": f"15 años válidos o más en {REF_LARGA[0]}-{REF_LARGA[1]}: se compara {REF_LARGA[0]}-{REF_LARGA[1]} con los {ANIOS_RECIENTES_LARGA} últimos años cerrados",
                   "corta": f"sus primeros {ANIOS_CORTA} años completos frente a los {ANIOS_CORTA} últimos cerrados; no entra en la clasificación",
                   "umbrales": "percentiles 75 (verano) y 25 (invierno) de la temperatura media diaria del primer periodo"},
        "fuente": FUENTE, "licencia": LICENCIA, "pagina": PAGINA,
        "capitales": capitales, "excluidas": excluidas}, indent=1)
    log(f"{len(capitales)} capitales ({sum(c['tipo'] == 'larga' for c in capitales)} largas), {len(excluidas)} excluidas")


if __name__ == "__main__":
    if "--sensibilidad" in sys.argv:
        for slug in sys.argv[2:]:
            cod = next(c for c, s in SLUG.items() if s == slug)
            d = calcular(cod)
            e = d["estaciones"]
            print(f"{VENT} {slug} ver_ini {e['verano']['inicio']['cambio']:+} ver_dur {e['verano']['duracion']['cambio']:+} inv_dur {e['invierno']['duracion']['cambio']:+} pri {e['primavera']['inicio']['cambio']:+} oto {e['otono']['inicio']['cambio']:+}")
    else:
        main()
