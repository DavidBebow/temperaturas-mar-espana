"""Prevision experimental de polen en Madrid: hoy y los tres dias siguientes.

Con la serie de Palinocam (desde 2010), la ultima medicion y el tiempo previsto por ECMWF.
  python scripts/polen/prevision.py probar   -> archivo/polen/prueba_prevision.json (acierto con los retrasos reales)
  python scripts/polen/prevision.py hoy      -> docs/polen/prevision/madrid.json
Retrasos: la ultima medicion de polen es de hace R dias (3 o 7 en la prueba) y la de tiempo de AEMET, de hace 5;
esos dias se rellenan con la prevision de ECMWF del propio dia."""
import csv, datetime as dt, glob, gzip, io, json, pathlib, sys
import numpy as np

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ARCH = RAIZ / "archivo" / "polen"
D = dt.timedelta
RET_T = 5
MADRID = ("ALER", "AYTM", "FACF")
UMBRAL = {"cipres": (51, 200), "platano": (51, 200), "gramineas": (10, 50)}
VENTANA = {"cipres": ("12-15", "04-15"), "platano": ("03-01", "04-30"), "gramineas": ("03-15", "07-31")}
NIVEL = ("bajo", "moderado", "alto")


def nivel(v, k):
    a, b = UMBRAL[k]; v = np.asarray(v)
    return np.where(v > b, 2, np.where(v >= a, 1, 0))


def temporada(d):
    return d.year + (d.month == 12)


def dentro(d, k):
    a, b = VENTANA[k]; m = d.isoformat()[5:]
    return a <= m <= b if a <= b else (m >= a or m <= b)


def leer_polen():
    s = {}
    for f in sorted((ARCH / "madrid").glob("*.csv.gz")):
        for r in csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode())):
            if r["captador"] in MADRID and r["tipo"] in UMBRAL:
                s.setdefault(r["tipo"], {}).setdefault(dt.date.fromisoformat(r["fecha"]), []).append(float(r["granos_m3"]))
    return {k: {d: sum(v) / len(v) for d, v in x.items()} for k, x in s.items()}


def leer_tiempo():
    T = {}
    for r in csv.DictReader(gzip.open(RAIZ / "archivo/aemet_diario/3195.csv.gz", "rt")):
        if r["fecha"] >= "2009-09-01" and r["tmax"] and r["tmin"]:
            T[dt.date.fromisoformat(r["fecha"])] = (float(r["tmax"]), float(r["tmin"]), float(r["prec"] or 0))
    b = {}
    for f in glob.glob(str(ARCH / "ecmwf_*.csv.gz")):
        for r in csv.DictReader(gzip.open(f, "rt")):
            if r["ciudad"] == "madrid":
                b[dt.date.fromisoformat(r["pasada"]), int(r["adelanto"])] = tuple(float(r[c]) for c in ("tmax", "tmin", "prec"))
    prev = {}  # sin el sesgo de los ultimos 30 dias ya comprobables el dia de la pasada
    for (I, h), x in b.items():
        e = [(b[J, h][0] - T[J + D(h)][0], b[J, h][1] - T[J + D(h)][1]) for i in range(h + RET_T, h + RET_T + 30)
             for J in [I - D(i)] if (J, h) in b and J + D(h) in T]
        s = np.mean(e, axis=0) if len(e) >= 7 else (0, 0)
        prev[I, h] = (x[0] - s[0], x[1] - s[1], x[2])
    return T, prev


def acumulados(T):
    g = c = 0.0; G = {}
    for d in sorted(T):
        g, c = suma(g, c, d, T[d]); G[d] = (g, c)
    return G


def suma(g, c, d, x):
    if (d.month, d.day) == (1, 1): g = 0.0
    if (d.month, d.day) == (10, 1): c = 0.0
    m = (x[0] + x[1]) / 2
    return g + max(0, m - 5), c + (max(0, 8 - m) if d.month >= 10 or d.month < 3 else 0)


def costumbre(o, antes):
    s, n = np.zeros(366), np.zeros(366)
    for d, v in o.items():
        if temporada(d) < antes:
            j = d.timetuple().tm_yday - 1; s[j] += np.log1p(v); n[j] += 1
    w = lambda x: sum(np.roll(x, i) for i in range(-7, 8))
    return w(s) / np.maximum(w(n), 1)


def variables(o, T, G, prev, I, h, cos, ret, real):
    """real=True: como el dia de la emision (tiempo medido hasta I-RET_T, lo demas ECMWF). False: todo medido (para ajustar)."""
    t = I + D(h)
    L = [np.log1p(o[I - D(i)]) for i in range(ret, ret + 5) if I - D(i) in o]
    corte = I - D(RET_T) if real else t
    # si AEMET se retrasa mas de lo habitual, ese dia tambien se rellena con ECMWF (hasta 10 dias)
    dia = lambda d: T[d] if d <= corte and d in T else prev.get((d, 0)) if d < I and real else prev.get((I, (d - I).days)) if real else None
    v = [dia(t - D(i)) for i in range(8)]
    base = min(corte, I - D(1))
    for _ in range(10):
        if real and base not in G: base -= D(1)
    if not L or any(x is None for x in v) or base not in G:
        return None
    g, c = G[base]; d = base + D(1)
    while d <= t:
        x = dia(d)
        if x is None: return None
        g, c = suma(g, c, d, x); d += D(1)
    q = cos[t.timetuple().tm_yday - 1]; x = v[0]
    t7 = np.mean([(z[0] + z[1]) / 2 for z in v[1:]])
    return [1, q, q * q / 5, np.mean(L), x[0] / 10, (x[0] / 10) ** 2, (x[0] - x[1]) / 10, t7 / 10,
            np.log1p(x[2]), np.log1p(sum(z[2] for z in v[1:])), g / 500, (g / 500) ** 2, c / 200]


def cuantiles(s, y):
    s, y = np.sort(s), np.sort(y)
    return lambda v: np.interp((np.searchsorted(s, v, "left") + np.searchsorted(s, v, "right")) / 2 / len(s) * (len(y) - 1), np.arange(len(y)), y)


def ajustar(o, T, G, k, h, ret, antes):
    cos = costumbre(o, antes); X, Y = [], []
    for t in o:
        if temporada(t) < antes and dentro(t, k):
            v = variables(o, T, G, {}, t - D(h), h, cos, ret, False)
            if v: X.append(v); Y.append(o[t])
    X, Y = np.array(X), np.array(Y)
    b = np.linalg.solve(X.T @ X + 1e-3 * np.eye(X.shape[1]), X.T @ np.log1p(Y))
    return cos, b, cuantiles(X @ b, Y), cuantiles(X[:, 1], Y), len(Y)


def nota(p, o, f, k):
    a, b = nivel(p, k), nivel(o, k); sem = np.array([x.toordinal() // 7 for x in f])
    def r(i):
        A, B = a[i] == 2, b[i] == 2
        return (100 * (A & B).sum() / B.sum() if B.any() else np.nan, 100 * (A & B).sum() / A.sum() if A.any() else np.nan, 100 * (a[i] == b[i]).mean())
    g = np.random.default_rng(1); ix = {s: np.where(sem == s)[0] for s in np.unique(sem)}; u = list(ix)
    boot = np.array([r(np.concatenate([ix[s] for s in g.choice(u, len(u))])) for _ in range(1000)])
    lo, hi = np.nanpercentile(boot, [5, 95], axis=0); e = lambda x: None if np.isnan(x) else round(float(x))
    z = r(np.arange(len(a)))
    return {"dias": len(a), "altos": int((b == 2).sum()), **{n: [e(z[i]), e(lo[i]), e(hi[i])] for i, n in enumerate(("detecta", "acierta", "nivel_exacto"))}}


def probar():
    P0, (T, prev) = leer_polen(), leer_tiempo(); G = acumulados(T); sal = []
    for k, o in P0.items():
        for ret in (3, 7):
            for h in range(4):
                P = {m: [] for m in ("prevision", "costumbre", "ultimo")}; O, F = [], []
                for y in (2024, 2025, 2026):
                    cos, b, q, qc, _ = ajustar(o, T, G, k, h, ret, y)
                    for t in sorted(o):
                        if temporada(t) != y or not dentro(t, k): continue
                        v = variables(o, T, G, prev, t - D(h), h, cos, ret, True)
                        if v is None: continue
                        for m, x in zip(P, (q(np.dot(v, b)), qc(v[1]), np.expm1(v[3]))): P[m].append(float(x))
                        O.append(o[t]); F.append(t)
                f = {"tipo": k, "retraso_medicion": ret, "dias_vista": h, **{m: nota(p, O, F, k) for m, p in P.items()}}
                sal.append(f); print(k, "R", ret, "h", h, *[f"{m} {f[m]['detecta']}/{f[m]['acierta']} n{f[m]['nivel_exacto'][0]}" for m in P], "altos", f["prevision"]["altos"], "de", len(O), flush=True)
    (ARCH / "prueba_prevision.json").write_text(json.dumps({"generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "metodo": "Cada temporada (2024, 2025 y 2026) se predice solo con las anteriores, con el tiempo previsto por ECMWF y los retrasos reales de las mediciones.",
        "margen": "90 %, remuestreo por semanas", "umbrales": UMBRAL, "pruebas": sal}, ensure_ascii=False, indent=1), encoding="utf-8")


def hoy():
    import ecmwf_archivo as ea, requests
    I = dt.datetime.now(dt.timezone.utc).date(); f = ARCH / "ecmwf_vivo.csv.gz"; filas = []
    if f.exists():
        filas = [list(r.values()) for r in csv.DictReader(gzip.open(f, "rt"))]
    hay = {r[0] for r in filas}; s = requests.Session()
    for i in range(45, -1, -1):
        d = I - D(i)
        if str(d) not in hay:
            filas += [[str(c) for c in r] for r in (ea.seguro(s, d) or []) if r[3] == "madrid"]
    b = io.StringIO(); w = csv.writer(b, lineterminator="\n"); w.writerow(["pasada", "dia", "adelanto", "ciudad", "tmax", "tmin", "prec"])
    w.writerows(sorted(r for r in filas if r[0] >= str(I - D(400)))); f.write_bytes(gzip.compress(b.getvalue().encode(), mtime=0))
    P0, (T, prev) = leer_polen(), leer_tiempo(); G = acumulados(T)
    pr = json.loads((ARCH / "prueba_prevision.json").read_text(encoding="utf-8"))["pruebas"]
    pas = I if (I, 3) in prev else I - D(1)
    out = {"generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "clase": "experimental", "ciudad": "madrid", "pasada_ecmwf": str(pas),
           "acierto": {x["tipo"]: {"detecta": x["prevision"]["detecta"], "acierta": x["prevision"]["acierta"], "altos": x["prevision"]["altos"]}
                       for x in pr if x["retraso_medicion"] == 3 and x["dias_vista"] == 1}, "tipos": {}}
    for k, o in P0.items():
        u = max(o); ret = (pas - u).days; z = {"nombre_tipo": k, "ultima_medicion": str(u), "retraso": ret}
        if not dentro(I, k):
            z["estado"] = "fuera de temporada"
        elif ret > 11 or (pas, 3) not in prev:
            z["estado"] = "sin prevision: falta una medicion reciente o el tiempo previsto"
        else:
            r = max(3, ret); R = 3 if r <= 4 else 7; z["estado"] = "ok"; z["dias"] = []
            for h in range(4):
                cos, b, q, _, n = ajustar(o, T, G, k, h, r, temporada(I)); v = variables(o, T, G, prev, pas, h, cos, r, True)
                if v is None: continue
                g = float(q(np.dot(v, b))); a = next(x for x in pr if (x["tipo"], x["retraso_medicion"], x["dias_vista"]) == (k, R, h))["prevision"]
                z["dias"].append({"dia": str(pas + D(h)), "nivel": NIVEL[int(nivel(g, k))], "granos_m3": round(g), "detecta": a["detecta"], "acierta": a["acierta"], "nivel_exacto": a["nivel_exacto"]})
            z["dias"] = [x for x in z["dias"] if x["dia"] >= str(I)]
            if not z["dias"]: z["estado"] = "sin prevision: falta tiempo previsto"
        out["tipos"][k] = z
    p = RAIZ / "docs/polen/prevision/madrid.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"); print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    {"probar": probar, "hoy": hoy}[sys.argv[1]]()
