"""Maximas, minimas y lluvia PREVISTAS por ECMWF (pasada de las 00 UTC) en las capitales.

Fuente: copia abierta de ECMWF en Google Cloud (CC BY 4.0). Sirve para probar la
prevision de polen con el tiempo previsto y no con el observado.
Uso: python ecmwf_archivo.py 2024-02-01 2024-07-31 salida.csv.gz
Columnas: pasada, dia, adelanto (0 = el propio dia), ciudad, tmax, tmin, prec
"""
import csv, datetime as dt, gzip, json, sys, time
from concurrent.futures import ThreadPoolExecutor
import eccodes as ec
import numpy as np
import requests

BASE = "https://storage.googleapis.com/ecmwf-open-data/{d}/00z/ifs/0p25/oper/{d}000000-{s}h-oper-fc"
PUNTOS = {
    "madrid": (40.41, -3.68), "zaragoza": (41.65, -0.88), "bilbao": (43.26, -2.93),
    "san_sebastian": (43.32, -1.98), "vitoria": (42.85, -2.67), "valladolid": (41.65, -4.72),
    "burgos": (42.34, -3.70), "leon": (42.60, -5.57), "salamanca": (40.97, -5.66),
    "avila": (40.65, -4.70), "segovia": (40.95, -4.12), "soria": (41.76, -2.47),
    "palencia": (42.01, -4.53), "zamora": (41.50, -5.75), "aranjuez": (40.03, -3.60),
}
DIAS = 5
MAXI, MINI = (12, 15, 18), (3, 6, 9)


def pedir(s, url, **k):
    for i in range(5):
        try:
            r = s.get(url, timeout=60, **k)
            if r.status_code == 404:
                return None
            if r.status_code in (200, 206):
                return r
        except requests.RequestException:
            pass
        time.sleep(2 ** i)
    raise RuntimeError("sin respuesta: " + url)


def leer(blob):
    h = ec.codes_new_from_message(blob)
    try:
        ni, nj = ec.codes_get(h, "Ni"), ec.codes_get(h, "Nj")
        la0, lo0 = ec.codes_get(h, "latitudeOfFirstGridPointInDegrees"), ec.codes_get(h, "longitudeOfFirstGridPointInDegrees")
        paso = ec.codes_get(h, "iDirectionIncrementInDegrees")
        v = ec.codes_get_values(h).reshape(nj, ni)
    finally:
        ec.codes_release(h)
    out = {}
    for c, (la, lo) in PUNTOS.items():
        y, x = (la0 - la) / paso, ((lo - lo0) % 360) / paso
        j, i = int(np.floor(y)), int(np.floor(x))
        fy, fx = y - j, x - i
        i2 = (i + 1) % ni
        out[c] = float((v[j, i] * (1 - fx) + v[j, i2] * fx) * (1 - fy) + (v[j + 1, i] * (1 - fx) + v[j + 1, i2] * fx) * fy)
    return out


def paso(s, d, st, param):
    b = BASE.format(d=d, s=st)
    r = pedir(s, b + ".index")
    if r is None:
        return None
    for l in r.text.splitlines():
        j = json.loads(l)
        if j.get("param") == param and j.get("levtype") == "sfc":
            a = j["_offset"]
            return leer(pedir(s, b + ".grib2", headers={"Range": f"bytes={a}-{a + j['_length'] - 1}"}).content)
    return None


def pasada(s, dia):
    d = dia.strftime("%Y%m%d")
    t = {h: paso(s, d, h, "2t") for L in range(DIAS) for h in [24 * L + x for x in MINI + MAXI]}
    p = {h: (paso(s, d, h, "tp") if h else {c: 0.0 for c in PUNTOS}) for h in range(0, 24 * DIAS + 1, 24)}
    filas = []
    for L in range(DIAS):
        x, n = [t[24 * L + h] for h in MAXI], [t[24 * L + h] for h in MINI]
        if any(v is None for v in x + n) or p[24 * L] is None or p[24 * L + 24] is None:
            continue
        for c in PUNTOS:
            filas.append([dia.isoformat(), (dia + dt.timedelta(L)).isoformat(), L, c,
                          round(max(v[c] for v in x) - 273.15, 1), round(min(v[c] for v in n) - 273.15, 1),
                          round(max(0, p[24 * L + 24][c] - p[24 * L][c]) * 1000, 1)])
    return filas


def main(a, b, salida):
    a, b = dt.date.fromisoformat(a), min(dt.date.fromisoformat(b), dt.date.today() - dt.timedelta(1))
    dias = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))
    malas, n = [], 0
    with gzip.open(salida, "wt", newline="") as f, ThreadPoolExecutor(12) as ex:
        w = csv.writer(f)
        w.writerow(["pasada", "dia", "adelanto", "ciudad", "tmax", "tmin", "prec"])
        for d, r in zip(dias, ex.map(lambda x: seguro(s, x), dias)):
            if r:
                w.writerows(r); n += 1
            else:
                malas.append(d.isoformat())
            if d.day == 1:
                print(d, "pasadas buenas", n, "sin dato", len(malas), flush=True)
    print("TOTAL", n, "sin dato:", malas)
    if n < 0.8 * len(dias):
        sys.exit("faltan demasiadas pasadas")


def seguro(s, d):
    try:
        return pasada(s, d)
    except Exception as e:
        print(d, "fallo", type(e).__name__, str(e)[:150], flush=True)
        return None


if __name__ == "__main__":
    main(*sys.argv[1:4])
