"""Gramineas y olivo en Madrid: compara CAMS corregido, la prevision propia y la mezcla de las dos.
Temporadas de prueba 2025 y 2026; CAMS solo se conoce desde 2024, asi que la correccion se ajusta con una y dos temporadas.
Uso: python prueba_cams.py salida.json carpeta_archivo"""
import csv, datetime as dt, glob, gzip, json, sys
import numpy as np
import fuentes
import prueba_propia as pp

D = dt.timedelta


def main(salida, carpeta):
    obs = fuentes.madrid()
    T = {}
    for r in csv.DictReader(gzip.open("archivo/aemet_diario/3195.csv.gz", "rt")):
        if r["fecha"] >= "2009-09-01" and r["tmax"] and r["tmin"]:
            T[dt.date.fromisoformat(r["fecha"])] = (float(r["tmax"]), float(r["tmin"]), float(r["prec"] or 0))
    G, prev = pp.acumulados(T), pp.prevision(sorted(glob.glob(carpeta + "/ecmwf_*.csv.gz")), T)
    C = {}
    for f in glob.glob(carpeta + "/cams_prevision_*.csv.gz"):
        for r in csv.DictReader(gzip.open(f, "rt")):
            C[r["sitio"], r["tipo"], dt.date.fromisoformat(r["pasada"]), int(r["adelanto"])] = float(r["valor"])
    res = {"generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "fuente_modelo": "CAMS, previsiones del ADS",
           "umbrales": pp.UMBRAL, "margen": "90 %, remuestreo por semanas", "temporadas_prueba": [2025, 2026], "pruebas": []}
    for sitio in ["MADRID"] + sorted(c for c in obs if c not in ("MADRID", "LEGA")):
        for k in ("gramineas", "olivo"):
            o = {dt.date.fromisoformat(d): v for d, v in obs[sitio].get(k, {}).items()}
            for h in (0, 1, 2, 3):
                filas = {}
                for y in (2024, 2025, 2026):
                    cos = pp.costumbre(o, y); X, Y = [], []
                    for t in o:
                        if pp.temporada(t) < y and pp.dentro(t, k):
                            v = pp.variables(o, T, G, prev, t - D(h), h, cos, False)
                            if v: X.append(v); Y.append(o[t])
                    if len(X) < 300: continue
                    X, Y = np.array(X), np.array(Y)
                    b = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ np.log1p(Y))
                    q, qc = pp.cuantiles(X @ b, Y), pp.cuantiles(X[:, 1], Y)
                    filas[y] = []
                    for t in sorted(o):
                        if pp.temporada(t) != y or not pp.dentro(t, k): continue
                        v = pp.variables(o, T, G, prev, t - D(h), h, cos, True)
                        m = C.get(("madrid" if sitio == "MADRID" else sitio, k, t - D(h), h))
                        if v is None or m is None: continue
                        s = float(np.dot(v, b))
                        filas[y].append((t, o[t], np.log1p(m), s, float(q(s)), float(qc(v[1])), float(np.expm1(v[3])), m))
                P = {m: [] for m in ("cams_corregido", "propia", "mezcla", "costumbre", "ultimo", "cams_sin_corregir")}; O, F = [], []
                for y in (2025, 2026):
                    E = [f for z in filas if z < y for f in filas[z]]
                    if len(E) < 60 or not filas.get(y): continue
                    oe = np.array([f[1] for f in E]); qm = pp.cuantiles([f[2] for f in E], oe)
                    A = np.array([[1, f[2], f[3]] for f in E])
                    bm = np.linalg.solve(A.T @ A + 1e-3 * np.eye(3), A.T @ np.log1p(oe)); qz = pp.cuantiles(A @ bm, oe)
                    for t, v, c, s, p, cs, u, m in filas[y]:
                        for n, x in zip(P, (float(qm(c)), p, float(qz(np.dot([1, c, s], bm))), cs, u, m)): P[n].append(x)
                        O.append(v); F.append(t)
                if len(O) < 60: continue
                fila = {"sitio": sitio, "tipo": k, "dias_vista": h, **{m: pp.nota(p, O, F, k) for m, p in P.items()}}
                res["pruebas"].append(fila)
                print("CAMS", sitio, k, h, "altos", fila["propia"]["altos"], "de", len(O), "|", " | ".join(f"{m} {fila[m]['detecta']}/{fila[m]['acierta']} n{fila[m]['nivel_exacto'][0]}" for m in P), flush=True)
    json.dump(res, open(salida, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
