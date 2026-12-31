"""Archivo de la prevision de polen de CAMS (ADS, CC BY) en ciudades y captadores.
Uso: python cams_archivo.py prevision|serie A B salida.csv.gz
  prevision: gramineas y olivo, adelantos 0 a 3 dias.   serie: los siete tipos, solo el dia de la pasada.
Columnas: pasada, adelanto, sitio, tipo, valor (media del dia UTC, un paso cada 3 h, granos/m3)."""
import csv, datetime as dt, gzip, os, re, shutil, sys, tempfile, time, zipfile
import cdsapi, numpy as np, xarray as xr
from lugares import MODELO

TIPO = {"gpg": "gramineas", "opg": "olivo", "apg": "aliso", "bpg": "abedul", "mpg": "artemisa", "rwpg": "ambrosia"}
BASE = ["alder_pollen", "birch_pollen", "grass_pollen", "mugwort_pollen", "olive_pollen", "ragweed_pollen"]
D = dt.timedelta


def pedir(c, a, b, var, pasos, z):
    for i in range(5):
        try:
            c.retrieve("cams-europe-air-quality-forecasts", {
                "variable": var, "model": ["ensemble"], "level": ["0"], "date": [f"{a}/{b}"], "type": ["forecast"],
                "time": ["00:00"], "leadtime_hour": [str(p) for p in pasos], "data_format": "netcdf_zip",
                "area": [44, -10, 35, 5]}, z)
            return True
        except Exception as e:
            t = str(e) + getattr(getattr(e, "response", None), "text", "")
            print("fallo", a, b, t[:300], flush=True)
            time.sleep(30 * (i + 1))
    return False


def leer(z, w):
    d = tempfile.mkdtemp()
    dias = set()
    with zipfile.ZipFile(z) as f:
        f.extractall(d)
    for n in sorted(os.listdir(d)):
        x = xr.open_dataset(os.path.join(d, n), decode_times=False).load()
        base = dt.datetime.strptime(re.search(r"\d{8}", x["time"].attrs["long_name"]).group(), "%Y%m%d").date()
        largo = f"{base:%Y-%m-%d}" in n  # un fichero por pasada; si no, dias seguidos en un solo fichero
        h = x["time"].values
        lon = (x["longitude"].values + 180) % 360 - 180
        for v in x.data_vars:
            if not v.endswith("_conc"):
                continue
            k = TIPO.get(v[:-5], v[:-5])
            m = x[v].values[:, 0]
            for q in sorted({int(i // 24) for i in h}):
                s = h // 24 == q
                if s.sum() < 6:
                    continue
                p, ad = (base, q) if largo else (base + D(q), 0)
                dias.add(p)
                for sitio, (_, la, lo) in MODELO.items():
                    g = m[s, abs(x["latitude"].values - la).argmin(), abs(lon - lo).argmin()]
                    if np.isfinite(g).sum() >= 6:
                        w.writerow([p, ad, sitio, k, f"{max(0, float(np.nanmean(g))):.2f}".rstrip("0").rstrip(".")])
        x.close()
    shutil.rmtree(d)
    return dias


def main(modo, a, b, salida):
    c = cdsapi.Client(url="https://ads.atmosphere.copernicus.eu/api", key=os.environ["EWDS_TOKEN"], quiet=True, progress=False)
    a, b = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    var, pasos, n = (["grass_pollen", "olive_pollen"], range(0, 96, 3), 10) if modo == "prevision" else (BASE, range(0, 24, 3), 15)
    hay = set()
    with gzip.open(salida, "wt", newline="") as f:
        w = csv.writer(f); w.writerow(["pasada", "adelanto", "sitio", "tipo", "valor"])
        d = a
        while d <= b:
            e = min(d + D(n - 1), b); t = time.time()
            if pedir(c, d, e, var, pasos, "/tmp/p.zip"):
                hay |= leer("/tmp/p.zip", w)
            print(d, e, len(hay), f"{time.time()-t:.0f}s", flush=True)
            d = e + D(1)
    falta = [str(a + D(i)) for i in range((b - a).days + 1) if a + D(i) not in hay]
    print("TOTAL", len(hay), "faltan", falta)
    if len(falta) > 0.1 * ((b - a).days + 1):
        sys.exit("faltan demasiados dias")


if __name__ == "__main__":
    main(*sys.argv[1:])
