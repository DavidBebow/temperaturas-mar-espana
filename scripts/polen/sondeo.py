"""Sondeo a mano de las fuentes de Euskadi, Zaragoza y Castilla y Leon. No escribe nada en el repositorio."""
import collections, json, requests
g = lambda u, **k: requests.get(u, timeout=90, headers={"Accept": "application/json, text/csv, */*", "User-Agent": "calentamientoglobal.es"}, **k)
def prueba(n, f):
    try: f()
    except Exception as e: print("FALLO", n, type(e).__name__, str(e)[:300])
def eus():
    for a in (2016, 2026, 2027):
        for c in ("Bilbao", "Donostia", "Vitoria"):
            r = g(f"https://opendata.euskadi.eus/contenidos/ds_informes_estudios/mediciones_polen_{a}/es_def/adjuntos/{c}.csv")
            t = r.content.decode("latin-1").splitlines()
            print("EUS", a, c, r.status_code, len(t))
            if r.status_code == 200: print("  ", t[:3], t[-2:]) if a != 2026 else print("  ", "\n  ".join(x[:1500] for x in t[:4] + t[-3:]))
def zar():
    r = g("https://www.zaragoza.es/sede/servicio/informacion-polen.json"); print("ZAR", r.status_code, r.text[:2500])
    r = g("https://www.zaragoza.es/sede/servicio/informacion-polen/Cupressaceae.json"); print("ZARC", r.status_code, r.text[:900], "...", r.text[-700:])
def cyl():
    for d in ("informacion-polinica-historica", "informacion-polinica-actual"):
        r = g(f"https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/{d}/records?limit=3&order_by=fecha%20desc"); print("CYL", d, r.status_code, r.text[:1800])
        for c in ("estaciones", "estacion", "tipos_polinicos", "tipo_polinico"):
            r = g(f"https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/{d}/records?select={c},count(*)%20as%20n,min(fecha)%20as%20a,max(fecha)%20as%20b&group_by={c}&limit=60"); print("  ", c, r.status_code, r.text[:2600])
prueba("eus", eus); prueba("zar", zar); prueba("cyl", cyl)
