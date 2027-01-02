"""Mediciones de Euskadi, Zaragoza y Castilla y Leon: descarga y archivo propio. Las tres permiten reutilizar citando.
  python scripts/polen/redes.py [--historia]
Archivo: archivo/polen/euskadi/AAAA.csv.gz y zaragoza/AAAA.csv.gz (fecha,ciudad,tipo,granos_m3);
         archivo/polen/cyl/AAAA.csv.gz (fecha,ciudad,tipo,nivel,prevision), un parte por semana.
Si una red falla, las demas siguen y la suya conserva lo ultimo. Una celda vacia no es un cero."""
import csv, datetime as dt, gzip, io, json, pathlib, re, sys
import fuentes

ARCH = pathlib.Path(__file__).resolve().parents[2] / "archivo" / "polen"
D = dt.timedelta
LATIN = {"Poaceae": "gramineas", "Olea": "olivo", "Platanus": "platano", "Cupress": "cipres", "Urticaceae": "urticaceas",
         "Quercus": "quercus", "Pinus": "pino", "Betula": "abedul", "Alnus": "aliso", "Corylus": "avellano", "Artemisia": "artemisa",
         "Fraxinus": "fresno", "Ulmus": "olmo", "Populus": "chopo", "Salix": "sauce", "Mor": "morera", "Acer": "arce",
         "Castanea": "castano", "Eucalyptus": "eucalipto", "Ligustrum": "aligustre", "Plantago": "llanten", "Chenopo": "quenopodiaceas",
         "Rumex": "acedera", "Compositae": "compuestas", "Asteraceae": "compuestas", "Ericaceae": "brezo"}
MES = {m: i + 1 for i, m in enumerate("ene feb mar abr may jun jul ago sep oct nov dic".split())}
EUS = {"bilbao": "Bilbao", "san_sebastian": "Donostia", "vitoria": "Vitoria"}
CYL = {"AVILA": "avila", "BURGOS": "burgos", "LEON": "leon", "PALENCIA": "palencia", "SALAMANCA": "salamanca",
       "SEGOVIA": "segovia", "SORIA": "soria", "VALLADOLID": "valladolid", "ZAMORA": "zamora"}
ZAR = ["Poaceae", "Olea_europaea", "Platanus", "Cupressaceae", "Urticaceae", "Quercus", "Pinus", "Populus", "Plantago",
       "Morus_alba", "Chenopodium", "Artemisia_vulgaris"]


def tipo(s):
    s = s.strip()
    return next((v for k, v in LATIN.items() if re.match(k + (r"\b" if k == "Acer" else ""), s, re.I)), None)


def leer(red):
    x = {}
    for f in sorted((ARCH / red).glob("*.csv.gz")):
        for r in csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode())):
            x[r["fecha"], r["ciudad"], r["tipo"]] = tuple(r.values())[3:]
    return x


def guardar(red, x):
    cab = ["fecha", "ciudad", "tipo"] + (["nivel", "prevision"] if red == "cyl" else ["granos_m3"])
    por = {}
    for k, v in x.items():
        por.setdefault(k[0][:4], []).append(list(k) + list(v))
    (ARCH / red).mkdir(parents=True, exist_ok=True)
    for a, f in por.items():
        b = io.StringIO(); w = csv.writer(b, lineterminator="\n"); w.writerow(cab); w.writerows(sorted(f))
        z = gzip.compress(b.getvalue().encode(), mtime=0); p = ARCH / red / f"{a}.csv.gz"
        if not p.exists() or p.read_bytes() != z:
            p.write_bytes(z)


def euskadi(x, historia, hoy):
    ok = 0
    for a in (range(2016, hoy.year + 1) if historia else (hoy.year - 1, hoy.year)):
        for c, n in EUS.items():
            try:
                t = fuentes.bajar(f"https://opendata.euskadi.eus/contenidos/ds_informes_estudios/mediciones_polen_{a}/es_def/adjuntos/{n}.csv").decode("latin-1")
            except Exception as e:
                if a < hoy.year:
                    raise
                continue  # el fichero del año nuevo tarda en aparecer
            fil = list(csv.reader(io.StringIO(t), delimiter=";"))
            i = next(i for i, r in enumerate(fil) if "Poaceae" in [z.strip() for z in r])
            col = {j: tipo(h) for j, h in enumerate(fil[i]) if tipo(h)}
            raros = 0
            for r in fil[i + 1:]:
                s = r[0].strip().lower() if r else ""
                m = re.match(r"(\d{1,2})\s*[-/ ]?\s*([a-z]{3})", s); q = re.match(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})$", s)
                if m and m[2] in MES:
                    d = (a, MES[m[2]], int(m[1]))
                elif q:
                    d = (int(q[3]) % 100 + 2000, int(q[2]), int(q[1]))
                else:
                    raros += bool(s); continue
                try:
                    d = dt.date(*d)
                except ValueError:
                    continue
                if d.year != a or d > hoy:
                    raros += 1; continue
                for j, k in col.items():
                    v = r[j].strip().replace(".", "").replace(",", ".") if j < len(r) else ""
                    if re.fullmatch(r"\d+(\.\d+)?", v):
                        x[str(d), c, k] = (f"{float(v):g}",); ok += 1
            if raros:
                print("euskadi", a, c, "filas sin fecha valida:", raros)
    assert ok, "Euskadi sin datos"


def zaragoza(x, historia, hoy):
    ok = 0
    for n in ZAR:
        r = json.loads(fuentes.texto(fuentes.bajar(f"https://www.zaragoza.es/sede/servicio/informacion-polen/{n}.json")))
        for o in r.get("observation", []):
            if o.get("numeroGranos") is None:
                continue
            p = dt.date.fromisoformat(o["publicationDate"][:10])
            e = dt.date.fromisoformat(o["end"][:10]) if o.get("end") else p - D(1)
            d = e if 0 <= (p - e).days <= 7 else p - D(1)  # alguna fecha de la API viene mal
            if d <= hoy and float(o["numeroGranos"]) >= 0:
                x[str(d), "zaragoza", tipo(n)] = (f"{float(o['numeroGranos']):g}",); ok += 1
    assert ok > 500, f"Zaragoza con solo {ok} datos"


def cyl(x, historia, hoy):
    desde = "2009-01-01" if historia else str(hoy - D(90))
    b = "https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/informacion-polinica-historica/exports/json?where="
    r = json.loads(fuentes.texto(fuentes.bajar(b + f"fecha%3E%3Ddate'{desde}'")))
    q = str.maketrans("ÁÉÍÓÚ", "AEIOU"); val = {"NULO", "BAJO", "MODERADO", "ALTO"}
    for o in r:
        c = CYL.get((o.get("estaciones") or "").upper().translate(q)); k = tipo(o.get("tipos_polinicos") or "")
        n, p = ((o.get(z) or "").strip().upper() for z in ("precedentes_ultimos_dias", "prevision_proximos_dias"))
        if c and k and (n in val or p in val) and o["fecha"][:10] <= str(hoy):
            x[o["fecha"][:10], c, k] = (n.lower() if n in val else "", p.lower() if p in val else "")
    print("cyl", len(r), "registros desde", desde)


def main():
    hoy = dt.datetime.now(dt.timezone.utc).date(); ok = {}
    for red, f in (("euskadi", euskadi), ("zaragoza", zaragoza), ("cyl", cyl)):
        x = leer(red); n = len(x)
        try:
            f(x, "--historia" in sys.argv or not n, hoy); ok[red] = True
        except Exception as e:
            ok[red] = False
            print("::warning::", red, "no responde o viene incompleta; se conserva lo ultimo:", type(e).__name__, str(e)[:200])
        if x:
            guardar(red, x); print(red, n, "->", len(x), "ultimo", max(k[0] for k in x))
    (ARCH / "redes_ok.json").write_text(json.dumps(ok), encoding="utf-8")


if __name__ == "__main__":
    main()
