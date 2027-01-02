"""Polen medido, para calentamientoglobal.es/polen/. Primera entrega: Comunidad de Madrid (red Palinocam, CC BY 4.0).

Cada dia: baja las mediciones, las suma al archivo propio (archivo/polen/madrid/AAAA.csv.gz) y rehace docs/polen/.
Si la fuente falla se conserva el ultimo dato bueno con su fecha; nunca se inventa un cero.
Uso: python scripts/polen.py            (diario)
     python scripts/polen.py --historia (la primera vez: baja tambien 2010-2025)
"""
import csv, datetime as dt, gzip, io, json, pathlib, statistics as st, sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "polen"))
import fuentes  # noqa: E402
from lugares import CAPTADORES  # noqa: E402

ARCH, SAL = RAIZ / "archivo" / "polen", RAIZ / "docs" / "polen"
D = dt.timedelta
REA = "Red Española de Aerobiología, Manual de Calidad y Gestión"
SEAIC = "Comité de Aerobiología de la SEAIC"
# tipo: (nombre, moderado desde, alto por encima de, fuente del umbral, mes en que empieza su temporada)
TIPOS = {
    "gramineas": ("Gramíneas", 10, 50, SEAIC, 1), "olivo": ("Olivo", 51, 200, REA, 1),
    "platano": ("Plátano de sombra", 51, 200, REA, 1), "cipres": ("Ciprés y arizónica", 51, 200, REA, 10),
    "urticaceas": ("Parietaria y ortigas", 10, 20, SEAIC, 1), "quercus": ("Encina y roble", 51, 200, REA, 1),
    "pino": ("Pino", 51, 200, REA, 1), "abedul": ("Abedul", 31, 50, REA, 1), "aliso": ("Aliso", 31, 50, REA, 10),
    "avellano": ("Avellano", 31, 50, REA, 10), "artemisa": ("Artemisa", 26, 50, REA, 1),
    "fresno": ("Fresno", None, None, None, 10), "olmo": ("Olmo", None, None, None, 10), "chopo": ("Chopo y álamo", None, None, None, 1),
    "sauce": ("Sauce", None, None, None, 1), "morera": ("Morera", None, None, None, 1), "arce": ("Arce", None, None, None, 1),
    "castano": ("Castaño", None, None, None, 1), "eucalipto": ("Eucalipto", None, None, None, 1), "aligustre": ("Aligustre", None, None, None, 1),
    "llanten": ("Llantén", None, None, None, 1), "quenopodiaceas": ("Quenopodiáceas y amarantos", None, None, None, 1),
    "acedera": ("Acedera", None, None, None, 1), "compuestas": ("Compuestas", None, None, None, 1), "brezo": ("Brezo", None, None, None, 1)}
SLUG = {"ALCA": "alcala-de-henares", "ALCO": "alcobendas", "ALER": "madrid-barrio-de-salamanca", "ARAN": "aranjuez",
        "AYTM": "madrid-arganzuela", "COSL": "coslada", "FACF": "madrid-ciudad-universitaria", "GETA": "getafe",
        "ROZA": "las-rozas", "VILL": "collado-villalba"}
FUENTE = {"nombre": "Red Palinocam, Comunidad de Madrid", "licencia": "CC BY 4.0",
          "url": "https://datos.comunidad.madrid/dataset/e608aace-3593-43a3-8c91-02332137fa83"}


def nivel(v, k):
    a, b = TIPOS[k][1:3]
    if v is None or a is None:
        return None
    return "sin polen" if v <= 0 else "alto" if v > b else "moderado" if v >= a else "bajo"


def cargar():
    obs = {}
    for f in sorted((ARCH / "madrid").glob("*.csv.gz")):
        for r in csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode())):
            obs.setdefault(r["captador"], {}).setdefault(r["tipo"], {})[r["fecha"]] = float(r["granos_m3"])
    return obs


def guardar(obs):
    por = {}
    for c, x in obs.items():
        for k, s in x.items():
            for d, v in s.items():
                por.setdefault(d[:4], []).append((d, c, k, f"{v:g}"))
    (ARCH / "madrid").mkdir(parents=True, exist_ok=True)
    for a, filas in por.items():
        b = io.StringIO(); w = csv.writer(b, lineterminator="\n")
        w.writerow(["fecha", "captador", "tipo", "granos_m3"]); w.writerows(sorted(filas))
        z = gzip.compress(b.getvalue().encode(), mtime=0)
        p = ARCH / "madrid" / f"{a}.csv.gz"
        if not p.exists() or p.read_bytes() != z:
            p.write_bytes(z)


def temporada(d, k):
    """Año de la temporada. Los tipos de invierno empiezan el 1 de octubre anterior."""
    return d.year + (TIPOS[k][4] == 10 and d.month >= 10)


def inicio(y, k):
    return dt.date(y - 1, 10, 1) if TIPOS[k][4] == 10 else dt.date(y, 1, 1)


def resumen(s, k, n=None):
    """s: {fecha: granos}. Ultimo dato, ultimos 14 dias, temporada en curso y las anteriores a la misma altura."""
    x = {dt.date.fromisoformat(d): v for d, v in s.items()}
    u = max(x); y = temporada(u, k); dias = (u - inicio(y, k)).days + 1
    ult = {"fecha": str(u), "granos_m3": round(x[u], 1), "nivel": nivel(x[u], k)}
    if n:
        ult["captadores"] = n.get(str(u))
    ult3 = [x[u - D(i)] for i in range(3) if u - D(i) in x]; ant3 = [x[u - D(i)] for i in range(3, 6) if u - D(i) in x]
    if len(ult3) >= 2 and len(ant3) >= 2:
        a, b = st.mean(ult3), st.mean(ant3)
        ult["tendencia"] = "estable" if abs(a - b) < max(3, .25 * max(a, b)) else "sube" if a > b else "baja"
    T = []
    for t in sorted({temporada(d, k) for d in x}):
        i0 = inicio(t, k)
        z = {d: v for d, v in x.items() if 0 <= (d - i0).days < dias}
        if not z:
            continue
        p = max(z, key=z.get)
        f = {"temporada": t, "dias_con_dato": len(z), "cobertura": round(100 * len(z) / dias), "suma": round(sum(z.values())),
             "pico": round(z[p], 1), "pico_fecha": str(p)}
        if TIPOS[k][1] is not None:
            f["dias_alto"] = sum(nivel(v, k) == "alto" for v in z.values())
            f["dias_moderado"] = sum(nivel(v, k) == "moderado" for v in z.values())
        T.append(f)
    r = {"tipo": k, "nombre": TIPOS[k][0], "ultimo": ult,
         "ultimos_14": [[str(u - D(i)), round(x[u - D(i)], 1) if u - D(i) in x else None] for i in range(13, -1, -1)],
         "temporada": next((f for f in T if f["temporada"] == y), None), "dias_de_temporada": dias}
    # solo se compara con temporadas que tengan al menos el 80 % de los dias
    prev = [f for f in T if f["temporada"] < y and f["cobertura"] >= 80]
    if len(prev) >= 5:
        r["misma_fecha_antes"] = {"temporadas": len(prev), "desde": prev[0]["temporada"], "suma_mediana": round(st.median(f["suma"] for f in prev)),
                                  **({"dias_alto_mediana": st.median(f["dias_alto"] for f in prev)} if "dias_alto" in prev[0] else {})}
    # ultima temporada completa (con el 80 % de los dias) frente a las anteriores completas
    Z = []
    for t in sorted({temporada(d, k) for d in x}):
        i0, i1 = inicio(t, k), inicio(t + 1, k)
        if i1 - D(3) > u:
            continue
        z = {d: v for d, v in x.items() if i0 <= d < i1}
        if len(z) < .8 * (i1 - i0).days:
            continue
        p = max(z, key=z.get)
        Z.append({"temporada": t, "suma": round(sum(z.values())), "pico": round(z[p], 1), "pico_fecha": str(p),
                  **({"dias_alto": sum(nivel(v, k) == "alto" for v in z.values())} if TIPOS[k][1] is not None else {})})
    if Z:
        r["ultima_completa"] = dict(Z[-1])
        if len(Z) >= 6:
            a = Z[:-1]
            r["ultima_completa"].update(antes=len(a), desde=a[0]["temporada"], suma_mediana=round(st.median(f["suma"] for f in a)))
            if "dias_alto" in a[0]:
                r["ultima_completa"]["dias_alto_mediana"] = st.median(f["dias_alto"] for f in a)
    r["_todas"], r["_completas"] = T, Z
    return r


def calendario(c, k):
    """Por mes: 0 casi nada, 1 poco (bajo), 2 moderado, 3 alto, con la mediana del dia mas fuerte del mes.
    En los tipos sin escala: 1 algo, 2 su epoca fuerte (la mitad de su maximo). Y los meses que suman el 70 % del polen."""
    a, b = TIPOS[k][1:3]; n, suma = [], []
    for m in range(1, 13):
        i0 = (dt.date(2025, m, 1) - dt.date(2025, 1, 1)).days
        i1 = ((dt.date(2025, m + 1, 1) if m < 12 else dt.date(2026, 1, 1)) - dt.date(2025, 1, 1)).days
        v = [x for x in c[i0:i1] if x]
        n.append((max((x[1] for x in v), default=0), max((x[2] for x in v), default=0))); suma.append(sum(x[1] + x[2] for x in v))
    top = max(x[0] for x in n)
    niv = [(3 if x > b else 2 if x >= a else int(q >= 1)) if a is not None else (2 if top >= 1 and x >= top / 2 else int(q >= 1)) for x, q in n]
    o = sorted(range(12), key=lambda i: -suma[i]); f = []
    while o and sum(suma[i] for i in f) < .7 * sum(suma):
        f.append(o.pop(0))
    return niv, sorted(i + 1 for i in f)


def costumbre(s, hasta):
    """Mediana y franja central (del 25 al 75 %) de cada dia del año, con ventana de 11 dias, sin el año en curso."""
    por = {}
    for d, v in s.items():
        f = dt.date.fromisoformat(d)
        if f.year < hasta:
            por.setdefault(min(f.timetuple().tm_yday, 365), []).append(v)
    o = []
    for j in range(1, 366):
        v = [z for i in range(-5, 6) for z in por.get((j + i - 1) % 365 + 1, [])]
        q = st.quantiles(v, n=4) if len(v) >= 40 else None
        o.append([round(z, 1) for z in q] if q else None)
    return o


def escribir(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def construir(obs, fuente_ok, ahora):
    ciudad, cuantos = {}, {}
    for c in fuentes.CIUDAD:
        for k, s in obs.get(c, {}).items():
            for d, v in s.items():
                ciudad.setdefault(k, {}).setdefault(d, []).append(v)
    for k, s in ciudad.items():
        cuantos[k] = {d: len(v) for d, v in s.items()}
        ciudad[k] = {d: sum(v) / len(v) for d, v in s.items()}
    com = {"generado": ahora, "fuente_ok": fuente_ok, "fuente": FUENTE}
    hoy = dt.date.fromisoformat(ahora[:10])

    def ficha(s, n=None):
        r = [resumen(s[k], k, n and n[k]) for k in TIPOS if k in s]
        lim = max(z["ultimo"]["fecha"] for z in r)
        rec = [z for z in r if z["ultimo"]["fecha"] == lim]
        orden = {"alto": 3, "moderado": 2, "bajo": 1, "sin polen": 0, None: 0}
        dom = max(rec, key=lambda z: (orden[z["ultimo"]["nivel"]], z["ultimo"]["granos_m3"]))
        return {"fecha_dato": lim, "dias_de_retraso": (hoy - dt.date.fromisoformat(lim)).days,
                "domina": dom["tipo"] if dom["ultimo"]["granos_m3"] > 0 else None, "tipos": r}

    limpia = lambda f: {**f, "tipos": [{a: b for a, b in z.items() if a[0] != "_"} for z in f["tipos"]]}
    M = ficha(ciudad, cuantos)
    caps = {}
    for c, sl in SLUG.items():
        if c in obs:
            caps[c] = ficha(obs[c])
            escribir(SAL / "madrid" / "captador" / f"{sl}.json", {**com, "id": c, "slug": sl, "nombre": CAPTADORES[c][0], **limpia(caps[c])})
    res = lambda f: {"fecha_dato": f["fecha_dato"], "dias_de_retraso": f["dias_de_retraso"], "domina": f["domina"],
                     "tipos": {z["tipo"]: [z["ultimo"]["granos_m3"], z["ultimo"]["nivel"], z["ultimo"]["fecha"]] for z in f["tipos"]}}
    escribir(SAL / "madrid.json", {**com, "id": "madrid", "nombre": "Madrid", "clase": "medido",
             "nota": "Media de los captadores de Arganzuela, Barrio de Salamanca y Ciudad Universitaria con dato ese día.",
             **limpia(M), "captadores": [{"id": c, "slug": SLUG[c], "nombre": CAPTADORES[c][0], "lat": CAPTADORES[c][1], "lon": CAPTADORES[c][2], **res(f)} for c, f in caps.items()]})
    fichas = {}
    for z in M["tipos"]:
        k = z["tipo"]; u = dt.date.fromisoformat(z["ultimo"]["fecha"])
        serie = ciudad[k]
        cos = costumbre(serie, u.year); cal, fuertes = calendario(cos, k)
        fichas[k] = {"nombre": z["nombre"], "calendario": cal, "meses_fuertes": fuertes, "ultimo": z["ultimo"], "ultima_completa": z.get("ultima_completa")}
        escribir(SAL / "madrid" / "tipo" / f"{k}.json", {**com, "ciudad": "madrid", **{a: b for a, b in z.items() if a[0] != "_"},
                 "temporadas_a_la_misma_fecha": z["_todas"], "costumbre_dia_del_anio": cos, "calendario": cal, "meses_fuertes": fuertes, "completas": z["_completas"],
                 "serie": [[str(d), round(serie[str(d)], 1) if str(d) in serie else None] for d in (u - D(i) for i in range(729, -1, -1))],
                 "captadores": {SLUG[c]: [y["ultimo"]["granos_m3"], y["ultimo"]["nivel"], y["ultimo"]["fecha"]] for c, f in caps.items() for y in f["tipos"] if y["tipo"] == k}})
    tot = sum(f["ultima_completa"]["suma_mediana"] for f in fichas.values() if (f["ultima_completa"] or {}).get("suma_mediana"))
    for f in fichas.values():
        if (f["ultima_completa"] or {}).get("suma_mediana") is not None:
            f["parte"] = round(100 * f["ultima_completa"]["suma_mediana"] / tot, 1)  # % del polen de un año normal
    escribir(SAL / "tipos.json", {**com, "ciudad": "madrid", "tipos": fichas})
    b = io.StringIO(); w = csv.writer(b, lineterminator="\n"); w.writerow(["fecha", "captador", "tipo", "granos_m3"])
    for c in SLUG:
        for k in TIPOS:
            for d, v in sorted(obs.get(c, {}).get(k, {}).items()):
                if d >= f"{hoy.year - 1}-01-01":
                    w.writerow([d, CAPTADORES[c][0], TIPOS[k][0], f"{v:g}"])
    (SAL / "madrid.csv").write_text(b.getvalue(), encoding="utf-8")
    idx = {**com, "escala": {"estado": "pendiente de confirmar con la Red Española de Aerobiología",
           "tipos": {k: {"nombre": t[0], "moderado_desde": t[1], "alto_por_encima_de": t[2], "fuente": t[3]} for k, t in TIPOS.items()}},
           "ciudades": {"madrid": {"nombre": "Madrid", "clase": "medido", "lat": 40.42, "lon": -3.70, **res(M)}}}
    escribir(SAL / "index.json", idx)
    escribir(ARCH / "diario" / f"{ahora[:10]}.json", {"generado": ahora, "fuente_ok": fuente_ok, "madrid": res(M), "captadores": {c: res(f) for c, f in caps.items()}})
    return idx


def comprobar(ahora):
    """Pruebas sobre lo escrito. Si algo falla, el workflow se para y no se publica."""
    lee = lambda p: json.loads((SAL / p).read_text(encoding="utf-8"))
    I, M = lee("index.json"), lee("madrid.json"); hoy = ahora[:10]
    assert I["generado"] == M["generado"] == ahora
    assert len(M["captadores"]) == 10, len(M["captadores"])
    assert len(M["tipos"]) == len(TIPOS), len(M["tipos"])
    F = lee("tipos.json")["tipos"]
    assert set(F) == set(TIPOS) and all(len(f["calendario"]) == 12 for f in F.values())
    for f in [M] + [lee(f"madrid/captador/{s}.json") for s in SLUG.values()]:
        assert f["fecha_dato"] <= hoy, f["fecha_dato"]
        for z in f["tipos"]:
            u = z["ultimo"]
            assert u["granos_m3"] >= 0 and u["fecha"] <= hoy, z
            a, b = TIPOS[z["tipo"]][1:3]; v = u["granos_m3"]
            assert (u["nivel"] is None) == (a is None), z
            assert u["nivel"] != "alto" or v >= b, z
            assert u["nivel"] not in ("bajo", "sin polen") or v < a + .05, z
    if M["dias_de_retraso"] > 21:
        print("::warning::Palinocam lleva", M["dias_de_retraso"], "dias sin dato nuevo")


def main():
    ahora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    obs, ok = cargar(), True
    if "--historia" in sys.argv:
        for a, i in fuentes._ANIOS.items():
            fuentes.palinocam(fuentes.texto(fuentes.bajar(fuentes._HIST.format(i, a))), obs)
    try:
        # El 1 de enero el fichero vivo empieza vacio y lo que falte por contar del año pasado llega a su fichero anual.
        ult = max(fuentes._ANIOS)
        nuevo = fuentes.palinocam(fuentes.texto(fuentes.bajar(fuentes._HIST.format(fuentes._ANIOS[ult], ult))), {})
        t = fuentes.texto(fuentes.bajar(fuentes.VIVO))
        assert "granos_de_polen_x_metro_cubico" in t[:400], "el fichero vivo no trae su cabecera: " + t[:80]
        vivo = fuentes.palinocam(t, {})
        print("fichero vivo:", {c: max(max(s) for s in x.values()) for c, x in vivo.items()} or "aun sin datos")
        print("fichero", ult, {c: max(max(s) for s in x.values()) for c, x in nuevo.items()})
        for c, x in vivo.items():
            for k, s in x.items():
                nuevo.setdefault(c, {}).setdefault(k, {}).update(s)
        assert len(nuevo) >= 8, f"solo {len(nuevo)} captadores"
        for c, x in nuevo.items():
            for k, s in x.items():
                obs.setdefault(c, {}).setdefault(k, {}).update({d: v for d, v in s.items() if d <= ahora[:10]})
    except Exception as e:
        ok = False
        print("::warning::Palinocam no responde o viene incompleta; se conserva lo ultimo:", type(e).__name__, str(e)[:200])
    if not obs:
        sys.exit("sin datos")
    guardar(obs)
    I = construir(obs, ok, ahora)
    comprobar(ahora)
    m = I["ciudades"]["madrid"]
    print("Madrid", m["fecha_dato"], "retraso", m["dias_de_retraso"], "domina", m["domina"], m["tipos"])


if __name__ == "__main__":
    main()
