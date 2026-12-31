"""Prueba de la prevision propia de polen en Madrid, sin usar CAMS.

Regla: para cada temporada de prueba (2024, 2025, 2026) se ajusta SOLO con temporadas
anteriores. El dia de emision I se conocen el polen hasta I-3 y el tiempo hasta I-1;
de I en adelante el tiempo es el PREVISTO por ECMWF esa manana (o el observado, para comparar).
Uso: python prueba_propia.py salida.json ecmwf1.csv.gz [ecmwf2.csv.gz ...]
"""
import csv, datetime as dt, gzip, json, sys
import numpy as np
import fuentes

UMBRAL = {"cipres": (50, 200), "platano": (50, 200), "urticaceas": (10, 20), "gramineas": (10, 50), "olivo": (50, 200)}  # moderado desde / alto por encima de
VENTANA = {"cipres": ("12-15", "04-15"), "platano": ("03-01", "04-30"), "urticaceas": ("02-01", "07-31"),
           "gramineas": ("03-15", "07-31"), "olivo": ("04-15", "06-30")}
RETRASO = 3
D = dt.timedelta


def nivel(v, k):
    a, b = UMBRAL[k]
    return np.where(v > b, 2, np.where(v >= a, 1, 0))


def temporada(d):
    return d.year + (d.month == 12)


def dentro(d, k):
    a, b = VENTANA[k]
    m = d.isoformat()[5:]
    return a <= m <= b if a <= b else (m >= a or m <= b)


def costumbre(o, antes):
    s, n = np.zeros(366), np.zeros(366)
    for d, v in o.items():
        if temporada(d) < antes:
            j = d.timetuple().tm_yday - 1
            s[j] += np.log1p(v); n[j] += 1
    w = lambda x: sum(np.roll(x, i) for i in range(-7, 8))
    return w(s) / np.maximum(w(n), 1)


def acumulados(T):
    """Calor desde el 1 de enero (base 5) y frio desde el 1 de octubre (bajo 8)."""
    g = c = 0.0; G = {}
    for d in sorted(T):
        if (d.month, d.day) == (1, 1): g = 0.0
        if (d.month, d.day) == (10, 1): c = 0.0
        x, n, _ = T[d]; m = (x + n) / 2
        g += max(0, m - 5)
        if d.month >= 10 or d.month < 3: c += max(0, 8 - m)
        G[d] = (g, c)
    return G


def variables(o, T, G, prev, I, h, cos, con_prev):
    """prev[(I, adelanto)] = (tmax, tmin, prec) ya sin sesgo."""
    t = I + D(h)
    L = [np.log1p(o[I - D(i)]) for i in range(RETRASO, RETRASO + 5) if I - D(i) in o]
    if not L or I - D(1) not in G:
        return None
    dia = lambda d: T.get(d) if d < I else (prev.get((I, (d - I).days)) if con_prev else T.get(d))
    v = [dia(t - D(i)) for i in range(8)]
    if any(x is None for x in v):
        return None
    g, c = G[I - D(1)]
    for i in range(h + 1):
        x = dia(I + D(i)); m = (x[0] + x[1]) / 2; f = I + D(i)
        if (f.month, f.day) == (1, 1): g = 0.0
        g += max(0, m - 5)
        if f.month >= 10 or f.month < 3: c += max(0, 8 - m)
    q = cos[t.timetuple().tm_yday - 1]
    t7 = np.mean([(x[0] + x[1]) / 2 for x in v[1:]])
    x = v[0]
    return [1, q, q * q / 5, np.mean(L), x[0] / 10, (x[0] / 10) ** 2, (x[0] - x[1]) / 10, t7 / 10,
            np.log1p(x[2]), np.log1p(sum(z[2] for z in v[1:])), g / 500, (g / 500) ** 2, c / 200]


def cuantiles(s, y):
    s, y = np.sort(s), np.sort(y)
    return lambda v: np.interp((np.searchsorted(s, v, "left") + np.searchsorted(s, v, "right")) / 2 / len(s) * (len(y) - 1), np.arange(len(y)), y)


def nota(p, o, f, k):
    a, b = nivel(np.array(p), k), nivel(np.array(o), k)
    sem = np.array([x.toordinal() // 7 for x in f])
    def r(i):
        A, B = a[i] == 2, b[i] == 2
        return (100 * (A & B).sum() / max(B.sum(), 1), 100 * (A & B).sum() / max(A.sum(), 1) if A.any() else np.nan, 100 * (a[i] == b[i]).mean())
    base = r(np.arange(len(a)))
    g = np.random.default_rng(1); u = np.unique(sem); ix = {s: np.where(sem == s)[0] for s in u}
    boot = np.array([r(np.concatenate([ix[s] for s in g.choice(u, len(u))])) for _ in range(500)])
    lo, hi = np.nanpercentile(boot, [5, 95], axis=0)
    e = lambda x: None if np.isnan(x) else round(float(x))
    z = lambda i: [e(base[i]), e(lo[i]), e(hi[i])]
    return {"dias": len(a), "altos": int((b == 2).sum()), "detecta": z(0), "acierta": z(1), "nivel_exacto": z(2)}


def prevision(ficheros, T):
    """Prevision de ECMWF para Madrid sin su sesgo de temperatura."""
    bruto = {}
    for f in ficheros:
        for r in csv.DictReader(gzip.open(f, "rt")):
            if r["ciudad"] == "madrid":
                bruto[dt.date.fromisoformat(r["pasada"]), int(r["adelanto"])] = tuple(float(r[c]) for c in ("tmax", "tmin", "prec"))
    # sesgo de la temperatura con los 30 dias ya comprobados antes de emitir
    prev = {}
    for (I, h), x in bruto.items():
        e = [(b[0] - T[J + D(h)][0], b[1] - T[J + D(h)][1]) for i in range(h + 1, h + 31)
             for J in [I - D(i)] for b in [bruto.get((J, h))] if b and J + D(h) in T]
        s = np.mean(e, axis=0) if len(e) >= 7 else (0, 0)
        prev[I, h] = (x[0] - s[0], x[1] - s[1], x[2])
    return prev


def main(salida, *ficheros):
    obs = fuentes.madrid()
    T = {}
    for r in csv.DictReader(gzip.open("archivo/aemet_diario/3195.csv.gz", "rt")):
        if r["fecha"] >= "2009-09-01" and r["tmax"] and r["tmin"]:
            T[dt.date.fromisoformat(r["fecha"])] = (float(r["tmax"]), float(r["tmin"]), float(r["prec"] or 0))
    G = acumulados(T)
    prev = prevision(ficheros, T)
    res = {"generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "retraso_polen_dias": RETRASO,
           "umbrales": UMBRAL, "margen": "90 %, remuestreo por semanas", "pasadas_ecmwf": len({i for i, _ in prev}), "pruebas": []}
    for sitio in ["MADRID"] + sorted(c for c in obs if c != "MADRID"):
        for k in UMBRAL:
            o = {dt.date.fromisoformat(d): v for d, v in obs[sitio].get(k, {}).items()}
            for h in (0, 1, 2, 3):
                P = {m: [] for m in ("previsto", "observado", "costumbre", "ultimo")}; O, F = [], []
                for y in (2024, 2025, 2026):
                    cos = costumbre(o, y)
                    X, Y = [], []
                    for t in o:
                        if temporada(t) < y and dentro(t, k):
                            v = variables(o, T, G, prev, t - D(h), h, cos, False)
                            if v: X.append(v); Y.append(o[t])
                    if len(X) < 300: continue
                    X, Y = np.array(X), np.array(Y)
                    b = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ np.log1p(Y))
                    q = cuantiles(X @ b, Y); qc = cuantiles(X[:, 1], Y)
                    for t in sorted(o):
                        if temporada(t) != y or not dentro(t, k): continue
                        a = variables(o, T, G, prev, t - D(h), h, cos, True)
                        c = variables(o, T, G, prev, t - D(h), h, cos, False)
                        if a is None or c is None: continue
                        P["previsto"].append(float(q(np.dot(a, b)))); P["observado"].append(float(q(np.dot(c, b))))
                        P["costumbre"].append(float(qc(a[1]))); P["ultimo"].append(float(np.expm1(a[3])))
                        O.append(o[t]); F.append(t)
                if len(O) < 60: continue
                fila = {"sitio": sitio, "tipo": k, "dias_vista": h, **{m: nota(p, O, F, k) for m, p in P.items()}}
                res["pruebas"].append(fila)
                print(sitio, k, "a", h, "dias |", " | ".join(f"{m} det{fila[m]['detecta']} aci{fila[m]['acierta']} niv{fila[m]['nivel_exacto'][0]}" for m in P), "| altos", fila["previsto"]["altos"], "de", len(O), flush=True)
    json.dump(res, open(salida, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
