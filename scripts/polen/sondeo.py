"""Sondeo a mano de las fuentes del polen. No escribe nada en el repositorio.
1) ADS (CAMS) con la clave EWDS_TOKEN; 2) archivo de previsiones de ECMWF en Google Cloud;
3) mediciones abiertas (Madrid, Euskadi, Zaragoza, Castilla y Leon)."""
import datetime as dt, os, traceback
import requests

def prueba(nombre, f):
    try:
        print(f"[{nombre}] {f()}", flush=True)
    except Exception as e:  # diagnostico: interesa el mensaje
        r = getattr(e, "response", None)
        print(f"[{nombre}] FALLO {type(e).__name__}: {str(e)[:600]} {r.text[:600] if r is not None else ''}", flush=True)

def ads():
    import cdsapi
    ayer = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    c = cdsapi.Client(url="https://ads.atmosphere.copernicus.eu/api", key=os.environ["EWDS_TOKEN"], quiet=True)
    c.retrieve("cams-europe-air-quality-forecasts", {
        "variable": ["grass_pollen", "olive_pollen"], "model": ["ensemble"], "level": ["0"],
        "date": [f"{ayer}/{ayer}"], "type": ["forecast"], "time": ["00:00"],
        "leadtime_hour": ["0", "24", "48", "72", "96"], "data_format": "netcdf_zip",
        "area": [44, -10, 35, 5]}, "/tmp/ads.zip")
    import zipfile
    with zipfile.ZipFile("/tmp/ads.zip") as z:
        return f"OK {os.path.getsize('/tmp/ads.zip')} bytes {z.namelist()}"

def ecmwf(fecha):
    def f():
        s = requests.Session(); out = []
        for res in ("ifs/0p25/oper", "0p25/oper", "0p4-beta/oper"):
            u = f"https://storage.googleapis.com/ecmwf-open-data/{fecha}/00z/{res}/{fecha}000000-72h-oper-fc.index"
            r = s.get(u, timeout=30)
            if r.ok:
                import json
                p = sorted({j["param"] for j in map(json.loads, r.text.splitlines()) if j.get("levtype") == "sfc"})
                out.append(f"{res}: {p}")
        return out or "no hay"
    return f

def url(u, **k):
    def f():
        r = requests.get(u, timeout=60, **k)
        return f"{r.status_code} {len(r.content)} bytes {r.text[:90]!r}"
    return f

prueba("ADS", ads)
for d in ("20230118", "20230301", "20240301", "20250301", "20260301", "20261229"):
    prueba("ECMWF " + d, ecmwf(d))
prueba("Madrid", url("https://datos.comunidad.madrid/dataset/e608aace-3593-43a3-8c91-02332137fa83/resource/1f2c4851-b69b-4daa-85ae-89f56cabc67d/download/mediciones_polen.csv"))
prueba("Euskadi", url("https://opendata.euskadi.eus/contenidos/ds_informes_estudios/mediciones_polen_2026/es_def/adjuntos/Bilbao.csv"))
prueba("Zaragoza", url("https://www.zaragoza.es/sede/servicio/informacion-polen/Cupressaceae.json"))
prueba("CyL", url("https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/informacion-polinica-actual/records?limit=1"))


def codigos():
    import collections, csv, io, fuentes
    tipos = collections.Counter()
    for a, u in [(a, fuentes._HIST.format(i, a)) for a, i in fuentes._ANIOS.items()] + [("vivo", fuentes.VIVO)]:
        n = collections.defaultdict(lambda: [0, 0, "9", "0"]); neg = 0; ej = set()
        for r in csv.DictReader(io.StringIO(fuentes.texto(fuentes.bajar(u))), delimiter=";"):
            v = (r["granos_de_polen_x_metro_cubico"] or "").strip(); f = r["fecha_lectura"][:10]
            x = n[r["captador"]]; x[0] += 1; x[1] += not v; x[2] = min(x[2], f); x[3] = max(x[3], f)
            tipos[r["tipo_polinico"]] += 1
            if v and not v.replace(".", "").replace(",", "").isdigit(): ej.add(v)
        print("CAPT", a, {k: tuple(x) for k, x in sorted(n.items())}, sorted(ej)[:8], flush=True)
    print("TIPOS", dict(tipos))

prueba("codigos", codigos)
