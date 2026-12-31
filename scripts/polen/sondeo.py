"""Sondeo a mano del ADS (CAMS): formato y tiempos. No escribe nada en el repositorio."""
import os, time, zipfile
import cdsapi, xarray as xr

c = cdsapi.Client(url="https://ads.atmosphere.copernicus.eu/api", key=os.environ["EWDS_TOKEN"], quiet=True)
for dias, var, pasos in (("2024-05-10/2024-05-12", ["grass_pollen", "olive_pollen"], range(0, 96, 3)),
                         ("2024-01-02/2024-01-03", ["alder_pollen", "birch_pollen", "mugwort_pollen", "ragweed_pollen"], range(0, 24, 3)),
                         ("2026-12-29/2026-12-30", ["hazel_pollen"], range(0, 24, 3))):
    t = time.time()
    try:
        c.retrieve("cams-europe-air-quality-forecasts", {
            "variable": var, "model": ["ensemble"], "level": ["0"], "date": [dias], "type": ["forecast"],
            "time": ["00:00"], "leadtime_hour": [str(i) for i in pasos], "data_format": "netcdf_zip",
            "area": [44, -10, 35, 5]}, "/tmp/a.zip")
        z = zipfile.ZipFile("/tmp/a.zip"); print("ZIP", dias, z.namelist(), os.path.getsize("/tmp/a.zip"), f"{time.time()-t:.0f}s")
        for n in z.namelist():
            z.extract(n, "/tmp"); d = xr.open_dataset("/tmp/" + n, decode_times=False); print(d)
            for v in d.coords: print("COORD", v, d[v].attrs, d[v].values[:4], d[v].values[-2:])
            for v in d.data_vars: print("VAR", v, d[v].attrs, float(d[v].max()))
    except Exception as e:
        print("FALLO", dias, str(e)[:500], getattr(getattr(e, "response", None), "text", "")[:500])
