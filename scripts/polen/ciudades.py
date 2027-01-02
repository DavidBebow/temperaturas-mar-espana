"""Ficha de cada ciudad con medicion fuera de Madrid: docs/polen/ciudad/<slug>.json y .csv, y su linea en docs/polen/index.json.
Euskadi y Zaragoza dan granos/m3; Castilla y Leon, solo el nivel de cada semana. Va despues de polen.py y redes.py."""
import csv, datetime as dt, importlib.util, io, json, os, pathlib, statistics as st, sys

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import redes  # noqa: E402
from lugares import CIUDADES  # noqa: E402

_s = importlib.util.spec_from_file_location("diario_madrid", AQUI.parent / "polen.py")
pm = importlib.util.module_from_spec(_s); _s.loader.exec_module(pm)
SAL, D = pm.SAL, dt.timedelta
FUENTE = {
    "euskadi": {"red": "Red de polen del País Vasco", "nombre": "Gobierno Vasco, Open Data Euskadi", "licencia": "CC BY 4.0", "url": "https://opendata.euskadi.eus/"},
    "zaragoza": {"red": "Ayuntamiento de Zaragoza", "nombre": "Origen de los datos: Ayuntamiento de Zaragoza", "licencia": "reutilización permitida citando la fuente", "url": "https://www.zaragoza.es/sede/servicio/informacion-polen"},
    "cyl": {"red": "Registro Aerobiológico de Castilla y León", "nombre": "Junta de Castilla y León", "licencia": "CC BY 4.0", "url": "https://analisis.datosabiertos.jcyl.es/explore/dataset/informacion-polinica-historica/"}}
LUGAR = {**{c: ("euskadi", c) for c in redes.EUS}, "zaragoza": ("zaragoza", "zaragoza"), **{c: ("cyl", c) for c in redes.CYL.values()}}
NUM = {"nulo": 0, "bajo": 1, "moderado": 2, "alto": 3}
NIV = ["sin polen", "bajo", "moderado", "alto"]


def slug(c):
    return c.replace("_", "-")


def granos(x, c):
    """Euskadi y Zaragoza: la misma ficha por tipo que Madrid."""
    obs = {}
    for (d, q, k), v in x.items():
        if q == c:
            obs.setdefault(k, {})[d] = float(v[0])
    T, graf = [], {}
    for k in pm.TIPOS:
        if k not in obs:
            continue
        z = {a: b for a, b in pm.resumen(obs[k], k).items() if a[0] != "_"}
        u = dt.date.fromisoformat(z["ultimo"]["fecha"]); cos = pm.costumbre(obs[k], u.year)
        if sum(q is not None for q in cos) > 330:  # hacen falta varios años
            z["calendario"], z["meses_fuertes"] = pm.calendario(cos, k)
        T.append(z)
        if pm.TIPOS[k][1] is not None:
            graf[k] = (obs[k], cos, u)
    alto = lambda k: sum(v > pm.TIPOS[k][2] for v in obs[k].values())
    otro = max((k for k in graf if k != "gramineas"), key=alto)
    G = {k: {"nombre": pm.TIPOS[k][0], "serie": [[str(u - D(i)), s.get(str(u - D(i)))] for i in range(364, -1, -1)],
             "costumbre_dia_del_anio": cos if any(cos) else None} for k, (s, cos, u) in graf.items() if k in ("gramineas", otro)}
    f = max(z["ultimo"]["fecha"] for z in T); rec = [z for z in T if z["ultimo"]["fecha"] == f]
    o = {"alto": 3, "moderado": 2, "bajo": 1}
    dom = max(rec, key=lambda z: (o.get(z["ultimo"]["nivel"], 0), z["ultimo"]["granos_m3"]))
    filas = [[d, pm.TIPOS[k][0], f"{v:g}"] for k, s in obs.items() for d, v in s.items()]
    return {"clase": "granos", "fecha_dato": f, "domina": dom["tipo"] if dom["ultimo"]["granos_m3"] > 0 else None, "tipos": T, "graficos": G,
            "desde": min(min(s) for s in obs.values())[:4]}, ["fecha", "tipo", "granos_m3"], filas


def niveles(x, c):
    """Castilla y Leon: el nivel de cada parte semanal y la prevision de la propia red."""
    obs = {}
    for (d, q, k), v in x.items():
        if q == c:
            obs.setdefault(k, {})[d] = v
    fechas = sorted({d for s in obs.values() for d in s}); f = fechas[-1]; ult = int(f[:4])
    anio = ult if f[5:] >= "11-01" else ult - 1  # la red para de finales de noviembre a finales de enero
    T = []
    for k in pm.TIPOS:
        if k not in obs:
            continue
        s = obs[k]; u = max(s); z = {"tipo": k, "nombre": pm.TIPOS[k][0]}
        z["ultimo"] = {"fecha": f, "nivel": NIV[NUM[s[f][0]]], "prevision": NIV[NUM[s[f][1]]] if s[f][1] else None} if f in s and s[f][0] else None
        z["visto"] = u
        mes = {}
        for d, v in s.items():
            if v[0] and "2012" <= d[:4] <= str(anio):
                a = mes.setdefault(int(d[5:7]), {}); a[d[:4]] = max(a.get(d[:4], 0), NUM[v[0]])
        n = anio - 2012 + 1
        med = [[*sorted(mes.get(m, {}).values()), ] for m in range(1, 13)]
        cal = [int(st.median([0] * (n - len(v)) + v)) for v in med]
        tot = [sum(v) for v in med]; o = sorted(range(12), key=lambda i: -tot[i]); mf = []
        while o and sum(tot[i] for i in mf) < .5 * sum(tot):
            mf.append(o.pop(0))
        z["calendario"], z["meses_fuertes"] = cal, sorted(i + 1 for i in mf)
        alt = {y: sum(v[0] == "alto" for d, v in s.items() if d[:4] == str(y)) for y in range(2012, anio + 1)}
        z["semanas_alto"] = {"anio": anio, "semanas": alt[anio], "mediana": st.median([alt[y] for y in alt if y < anio]), "desde": 2012}
        T.append(z)
    hoy = [z for z in T if z["ultimo"]]
    dom = max(hoy, key=lambda z: (NIV.index(z["ultimo"]["nivel"]), sum(NUM[v[0]] if v[0] else 0 for v in obs[z["tipo"]].values())))
    S = {k: [[d, NUM[obs[k][d][0]] if d in obs[k] and obs[k][d][0] else None] for d in fechas[-44:]] for k in ("gramineas", "olivo", "platano", "cipres", "urticaceas", "quercus") if k in obs}
    filas = [[d, pm.TIPOS[k][0], v[0], v[1]] for k, s in obs.items() for d, v in s.items()]
    return {"clase": "niveles", "fecha_dato": f, "domina": dom["tipo"] if dom["ultimo"]["nivel"] != "sin polen" else None,
            "empatan": [z["tipo"] for z in hoy if z["ultimo"]["nivel"] == dom["ultimo"]["nivel"]], "tipos": T, "semanas": S,
            "desde": fechas[0][:4]}, ["fecha", "tipo", "nivel", "prevision"], filas


def main():
    ahora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"); hoy = dt.date.fromisoformat(os.environ.get("HOY") or ahora[:10])
    ok = json.loads((redes.ARCH / "redes_ok.json").read_text(encoding="utf-8")) if (redes.ARCH / "redes_ok.json").exists() else {}
    I = json.loads((SAL / "index.json").read_text(encoding="utf-8")); X = {r: redes.leer(r) for r in FUENTE}
    for c, (r, q) in LUGAR.items():
        if not X[r]:
            continue
        d, cab, filas = (niveles if r == "cyl" else granos)(X[r], q)
        nom, la, lo = CIUDADES[c]; u = dt.date.fromisoformat(d["fecha_dato"])
        d = {"generado": ahora, "fuente_ok": ok.get(r, True), "fuente": FUENTE[r], "id": c, "slug": slug(c), "nombre": nom, "lat": la, "lon": lo,
             "dias_de_retraso": (hoy - u).days, **d}
        assert d["dias_de_retraso"] >= 0 and len(d["tipos"]) >= 8, (c, d["fecha_dato"], len(d["tipos"]))
        pm.escribir(SAL / "ciudad" / f"{slug(c)}.json", d)
        b = io.StringIO(); w = csv.writer(b, lineterminator="\n"); w.writerow(cab); w.writerows(sorted(z for z in filas if z[0] >= f"{hoy.year - 2}-01-01"))
        (SAL / "ciudad" / f"{slug(c)}.csv").write_text(b.getvalue(), encoding="utf-8")
        z = next((z for z in d["tipos"] if z["tipo"] == d["domina"]), None)
        I["ciudades"][c] = {"nombre": nom, "slug": slug(c), "clase": d["clase"], "red": FUENTE[r]["red"], "lat": la, "lon": lo, "fecha_dato": d["fecha_dato"],
                            "domina": d["domina"], "nivel": z["ultimo"]["nivel"] if z else "sin polen", "granos_m3": z["ultimo"].get("granos_m3") if z else 0, "empatan": len(d.get("empatan", [0])),
                            "tipos": {z["tipo"]: [z["ultimo"].get("granos_m3"), z["ultimo"]["nivel"], z["ultimo"]["fecha"]] for z in d["tipos"] if z["ultimo"]}}
    m = I["ciudades"]["madrid"]; k = m["domina"]
    m.update(slug="madrid", clase="granos", red="Red Palinocam", nivel=m["tipos"][k][1] if k else "sin polen", granos_m3=m["tipos"][k][0] if k else 0)
    assert len(I["ciudades"]) == 14, len(I["ciudades"])
    pm.escribir(SAL / "index.json", I)
    for c, v in I["ciudades"].items():
        print(c, v["fecha_dato"], v["domina"], v["nivel"], v["granos_m3"])


if __name__ == "__main__":
    main()
