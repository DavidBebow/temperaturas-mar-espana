"""Lectura de las mediciones abiertas de polen. Sin dependencias fuera de requests."""
import csv, io, re, time
import requests

_HIST = "https://datos.comunidad.madrid/dataset/b0f1e9eb-dfe6-4baf-8167-4fa7a0710509/resource/{}/download/{}.csv"
_ANIOS = {
    2010: "d09b0c75-f6a1-49dd-bf81-45aaf6506bc9", 2011: "2201081b-f721-4822-a539-cd50416bafba",
    2012: "52d7d913-a0f0-4659-83d3-e6bafe86f43b", 2013: "4b1406aa-a676-4b0e-9db6-cc114932a5d8",
    2014: "d5f64a9a-de2a-45e0-9a67-02894025fb8b", 2015: "24e8fb64-dfa3-4088-bc43-3cacd2063544",
    2016: "8ab1db74-0c04-4615-9e43-8ae2972cee10", 2017: "6965c4ed-c1a8-45a0-a9cc-e51e1e2403b8",
    2018: "4a944c0a-e316-4d4b-b12b-05c51c65691d", 2019: "51179a09-694c-4579-88b4-4ebc451da603",
    2020: "a86b8045-f455-4cbc-9523-8fb7020dbfa6", 2021: "2615b31b-a74a-4674-89c2-85cf63ee7f42",
    2022: "fed85c1e-c5e8-49cf-9985-a39fb10f978c", 2023: "adaaa9ec-196f-417d-80dc-0f9ee1813b3a",
    2024: "58005206-9020-4c4e-8cd0-16089760f02f", 2025: "fc197e69-c3fb-4cea-a763-4609d9a66fad",
    2026: "31a5495c-e68b-4f36-8caf-6c48d5150406"}
VIVO = "https://datos.comunidad.madrid/dataset/e608aace-3593-43a3-8c91-02332137fa83/resource/1f2c4851-b69b-4daa-85ae-89f56cabc67d/download/mediciones_polen.csv"
# Patron sin tildes: en dos de los ficheros anuales vienen rotas ("Pl?tano", "Gram?neas").
TIPOS = [("Gram.neas", "gramineas"), ("Olivo", "olivo"), ("Cupres.ceas", "cipres"), ("Pl.tano", "platano"),
         ("Urtic", "urticaceas"), ("Quercus", "quercus"), ("Pinos", "pino"), ("Abedul", "abedul"), ("Aliso", "aliso"),
         ("Corylus", "avellano"), ("Fresno", "fresno"), ("Olmos", "olmo"), ("Populus", "chopo"), ("Sauces", "sauce"),
         ("Moreras", "morera"), ("Arce", "arce"), ("Casta.o", "castano"), ("Eucalipto", "eucalipto"), ("Aligustre", "aligustre"),
         ("Plantago", "llanten"), ("Quenopodi.ceas", "quenopodiaceas"), ("Artemis", "artemisa"), ("Rumex", "acedera"),
         ("Compuestas", "compuestas"), ("Ericaceae", "brezo")]
CIUDAD = ("ALER", "AYTM", "FACF")  # captadores dentro de Madrid capital


def bajar(u):
    for i in range(4):
        try:
            r = requests.get(u, timeout=120)
            r.raise_for_status()
            return r.content
        except requests.RequestException:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def texto(b):
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def palinocam(txt, obs):
    """Suma a obs[captador][tipo][fecha] = granos/m3. Las celdas vacias se saltan: no son ceros."""
    for r in csv.DictReader(io.StringIO(txt), delimiter=";"):
        v = (r.get("granos_de_polen_x_metro_cubico") or "").strip().replace(",", ".")
        k = next((t for p, t in TIPOS if re.match(p, r.get("tipo_polinico") or "")), None)
        if not v or not k:
            continue
        v = float(v)
        if v < 0:
            continue
        obs.setdefault(r["captador"], {}).setdefault(k, {})[r["fecha_lectura"][:10].replace("/", "-")] = v
    return obs


def media_ciudad(obs):
    m = {}
    for c in CIUDAD:
        for k, s in obs.get(c, {}).items():
            for d, v in s.items():
                m.setdefault(k, {}).setdefault(d, []).append(v)
    obs["MADRID"] = {k: {d: sum(v) / len(v) for d, v in s.items()} for k, s in m.items()}
    return obs


def madrid():
    obs = {}
    for a, i in _ANIOS.items():
        palinocam(texto(bajar(_HIST.format(i, a))), obs)
    palinocam(texto(bajar(VIVO)), obs)
    return media_ciudad(obs)
