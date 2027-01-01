#!/usr/bin/env python3
"""
Vigilante · lo que se ve en la web (v1.0.0, 16-12-2026)
=======================================================
El vigilante (salud_datos.py) miraba cuándo se generó cada fichero. Eso no basta:
el 16-12-2026 había páginas publicadas con «A 4 de noviembre», «Sequía en España
hoy · 18 de noviembre» y «Datos hasta el 1 de noviembre» mientras sus ficheros
salían «al día» (el proceso corría, pero fallaba al publicar o saltaba la página
sin retirar lo viejo).

Este módulo lee el HTML servido de las páginas publicadas y busca fechas visibles
que se presentan como actuales («A 4 de noviembre de 2026», «Actualizado el…»,
«Datos hasta el…», «Dato del…», «hoy… 18 de noviembre de 2026») y son más viejas
de lo que admite cada página.

No llama a ninguna API ni necesita claves: solo descarga páginas públicas.
Devuelve entradas con la misma forma que las de salud_datos.comprobar() y deja el
detalle en docs/salud/paginas.json. Nunca lanza excepciones hacia fuera.
"""
from __future__ import annotations

import html
import json
import re
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "1.2.1"
BASE = "https://calentamientoglobal.es"
RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "docs" / "salud" / "paginas.json"
MANIFIESTO = RAIZ / "docs" / "salud" / "herramientas.json"
MADRID = ZoneInfo("Europe/Madrid")
UA = "Mozilla/5.0 (compatible; CalentamientoGlobal-vigilante/%s; +%s/estado-de-los-datos/)" % (VERSION, BASE)

MESES = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}

# Días que puede tener una fecha «actual» antes de avisar. Por defecto 3.
# Las fuentes lentas (satélite, reanálisis, boletines semanales) llevan su margen.
LIMITE_DEFECTO = 3
LIMITES = [  # (prefijo de ruta, días)
    ("/embalse", 9),                      # boletín semanal del MITECO
    ("/nivel-del-mar-espana-ahora/", 8),  # DUACS llega con varios días
    ("/mapa-inundacion-costera-espana/", 8),
    ("/temperatura-del-planeta/", 7),     # ERA5 con 2-5 días
    ("/temperaturas-del-mar-espana-actualizado/", 6),
    ("/mapa-en-tiempo-real-ola-de-calor-marino/", 6),
    ("/muertes-por-calor-espana/", 7),    # MoMo
    ("/deshielo-de-los-polos/", 6),
    ("/el-tiempo-en-la-antartida/", 6),
    ("/caudal-rios-espana-mapa/", 4),
    ("/prensa/", 8),
    ("/sequia/", 3),
    ("/cuanto-le-cuesta-a-espana-el-cambio-climatico-en-euros/", 9),  # se recalcula los lunes
    # Datos anuales: la frase lleva la fecha del último balance y es correcta todo el año.
    ("/glaciares-estado/", 400),
    ("/grados-dia-calefaccion-refrigeracion-en-espana/", 400),
    ("/desertificacion-mapa-interactivo-causas-que-es/", 400),
    ("/emisiones-co2-por-pais/", 400),
]
# Secciones con cadencia propia dentro de una página: (nombre, patrón que la recorta, días).
SECCIONES = [
    ("sección «Desde 1981» (mensual)",
     re.compile(r'<(section|div)[^>]*class="[^"]*cglluv-d81[^"]*"[^>]*>.*?</\1>', re.S | re.I), 40),
    # La nota de método de esa misma sección, que la ficha repite en «Cómo se mide…» (31-12-2026).
    ("nota de método de la sección mensual",
     re.compile(r'<p\b[^>]*>(?:(?!</p>).)*?se recalcula una vez al mes.*?</p>', re.S | re.I), 40),
]
# Herramientas de temporada: fuera de esos meses conservan la última pasada, con su fecha
# (mismo margen de 300 días que publicar_resumenes_wp.py): (ruta, meses activos, días).
TEMPORADA = [
    ("/canicula-en-espana-ahora/", range(6, 10), 300),
]
# Páginas fijas, además de las del manifiesto de herramientas.
FIJAS = [
    "/", "/observatorio-climatico/", "/el-tiempo/", "/lluvias-en-espana/", "/nieve/", "/heladas/",
    "/sequia/", "/sequia/murcia/", "/sequia/madrid/", "/sequia/lugo/", "/sequia/zaragoza/",
    "/sequia/sevilla/", "/sequia/barcelona/", "/prensa/", "/records-de-temperatura/",
    "/embalses-espana/", "/embalses-murcia/", "/embalse-de-puentes/",
    "/cambio-climatico-en-murcia/", "/cambio-climatico-en-madrid/", "/cambio-climatico-por-provincias/",
    "/el-tiempo/murcia/", "/el-tiempo/madrid/", "/lluvias-en-espana/murcia/", "/lluvias-en-espana/madrid/",
]
MUESTRAS = [  # (grupo, sitemap, cuántas por pasada)
    ("Fichas de lluvias", "/sitemap-lluvias.xml", 30),
    ("Fichas de El tiempo", "/sitemap-el-tiempo.xml", 20),
]

# Fechas de dato que van DENTRO de un mapa incrustado (el vigilante de páginas no ve los iframes):
# (fichero del repositorio, campo con la fecha del dato, días admitidos, qué es, página).
DATOS_INCRUSTADOS = [
    ("docs/municipios_mapa.json", "hasta", 45, "Mapa de lluvias: año hidrológico por municipio", "/lluvias-en-espana/"),
    ("docs/prensa/municipal/index.json", "fecha_dato", 45, "Lluvia mensual por municipio (ERA5-Land)", "/lluvias-en-espana/"),
]

_FECHA = re.compile(
    r"(\d{1,2})(?:\.º|º)? de (enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
    r" de (20\d\d)", re.I)
# Lo que hace que una fecha se lea como «esto es de ahora».
_GATILLO = re.compile(
    r"(?:^|[.:;·|»\n]\s*)A\s*$"                # «A 4 de noviembre de 2026, …» a principio de frase
    r"|actualizad[oa]s?(?: el| a)?\s*$"        # «Actualizado el …»
    r"|datos? (?:hasta|a|del?)(?: el)?\s*$"    # «Datos hasta el …», «Dato del …»
    r"|a fecha de\s*$"
    r"|\bhoy\b[^.]{0,30}$"                     # «Sequía en España hoy · 18 de noviembre de 2026»
    r"|situaci[oó]n [^.]{0,60} a\s*$"          # «Situación climática en Murcia a …»
    r"|sin llover[^.]{0,40} a\s*$", re.I)
_NO_ES_ESTADO = re.compile(r"última revisión|publicad[oa] el|fundad|desde el\s*$|entre el\s*$", re.I)


def _descargar(url: str, espera: int = 25) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=espera) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def _texto(h: str) -> str:
    h = re.sub(r"<(script|style|noscript|svg|nav|footer|template)\b.*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)
    h = re.sub(r"</(p|div|li|h[1-6]|section|article|td|th|tr|summary|figcaption)>|<br\s*/?>", "\n", h, flags=re.I)
    h = re.sub(r"<[^>]+>", "", h)
    h = html.unescape(h).replace("\xa0", " ")
    return re.sub(r"[ \t\r\f\v]+", " ", h)


def fechas_viejas(texto: str, hoy: date, limite: int) -> list[dict]:
    """Fechas que el texto presenta como actuales y pasan del límite de días."""
    hallazgos, vistos = [], set()
    for m in _FECHA.finditer(texto):
        try:
            f = date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            continue
        edad = (hoy - f).days
        if edad <= limite or edad > 400:          # futuras, recientes o claramente históricas
            continue
        antes = texto[max(0, m.start() - 70):m.start()]
        linea = antes.rsplit("\n", 1)[-1]
        if not _GATILLO.search(linea) or _NO_ES_ESTADO.search(linea):
            continue
        frase = (linea[-45:] + m.group(0) + texto[m.end():m.end() + 30].split("\n")[0]).strip()
        if frase in vistos:
            continue
        vistos.add(frase)
        hallazgos.append({"fecha": f.isoformat(), "dias": edad, "limite": limite, "frase": frase})
    return hallazgos


def revisar_html(ruta: str, h: str, hoy: date) -> list[dict]:
    limite = next((d for pref, d in LIMITES if ruta.startswith(pref)), LIMITE_DEFECTO)
    limite = next((d for r, meses, d in TEMPORADA if ruta == r and hoy.month not in meses), limite)
    hallazgos = []
    for nombre, patron, dias in SECCIONES:
        for trozo in patron.finditer(h):
            for x in fechas_viejas(_texto(trozo.group(0)), hoy, dias):
                x["donde"] = nombre
                hallazgos.append(x)
        h = patron.sub(" ", h)
    hallazgos.extend(fechas_viejas(_texto(h), hoy, limite))
    return hallazgos


def _muestra(sitemap: str, n: int, semilla: int) -> list[str]:
    x = _descargar(BASE + sitemap, 40) or ""
    urls = [u for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", x) if u.rstrip("/").count("/") >= 5]
    if not urls:
        return []
    paso = max(1, len(urls) // n)
    return [u.replace(BASE, "") for u in urls[semilla % paso::paso][:n]]


def _entrada(ident: str, nombre: str, revisadas: int, fallidas: int, malas: list[dict], ahora: datetime) -> dict:
    estado, motivo = "ok", None
    detalles = []
    if malas:
        peor = max(max(x["dias"] / max(x["limite"], 1) for x in p["hallazgos"]) for p in malas)
        estado = "error" if peor >= 3 else "aviso"
        motivo = (f"{len(malas)} de {revisadas} páginas enseñan una fecha vieja como si fuera actual"
                  if revisadas > 1 else "la página enseña una fecha vieja como si fuera actual")
        for p in sorted(malas, key=lambda p: -max(x["dias"] for x in p["hallazgos"]))[:8]:
            x = max(p["hallazgos"], key=lambda x: x["dias"])
            detalles.append(f"{p['ruta']} · hace {x['dias']} días: «{x['frase'][:110]}»")
    elif revisadas == 0 or fallidas > revisadas * 0.3:
        estado, motivo = "aviso", f"no se pudieron leer {fallidas} de {revisadas + fallidas} páginas"
    return {
        "id": ident, "nombre": nombre, "familia": "Lo que se ve en la web",
        "archivo": "docs/salud/paginas.json", "workflow": None,
        "cadencia": "en cada pasada del vigilante", "ventana_h": None,
        "pagina": (BASE + malas[0]["ruta"]) if malas else BASE + "/estado-de-los-datos/",
        "fuente": "HTML servido de calentamientoglobal.es",
        "estado": estado, "motivo": motivo, "detalles": detalles,
        "generado": ahora.isoformat().replace("+00:00", "Z"),
        "generado_legible": ahora.astimezone(MADRID).strftime("%d/%m/%Y %H:%M"),
        "generado_origen": "lectura de las páginas", "horas": 0.0,
        "dato_del": None, "bytes": None, "run": None,
    }


def ejecutar(log=print) -> list[dict]:
    """Lee las páginas, escribe docs/salud/paginas.json y devuelve las entradas para estado.json."""
    ahora = datetime.now(timezone.utc).replace(microsecond=0)
    hoy = ahora.astimezone(MADRID).date()
    grupos: dict[str, list[str]] = {"Páginas de herramientas y portadas": list(FIJAS)}
    try:
        man = json.load(open(MANIFIESTO, encoding="utf-8"))
        for hta in man.get("herramientas", []):
            p = (hta.get("pagina") or "").replace(BASE, "")
            if p.startswith("/") and p not in grupos["Páginas de herramientas y portadas"]:
                grupos["Páginas de herramientas y portadas"].append(p)
    except Exception:
        pass
    semilla = ahora.timetuple().tm_yday * 8 + ahora.hour // 3
    for grupo, sitemap, n in MUESTRAS:
        grupos[grupo] = _muestra(sitemap, n, semilla)

    entradas, detalle = [], {}
    for k, (grupo, rutas) in enumerate(grupos.items()):
        revisadas, fallidas, malas = 0, 0, []
        for ruta in rutas:
            h = _descargar(BASE + ruta)
            if h is None:
                fallidas += 1
                continue
            revisadas += 1
            hall = revisar_html(ruta, h, hoy)
            if hall:
                malas.append({"ruta": ruta, "hallazgos": hall})
        log(f"   páginas · {grupo}: {revisadas} leídas, {fallidas} sin leer, {len(malas)} con fecha vieja")
        detalle[grupo] = {"revisadas": revisadas, "sin_leer": fallidas, "con_fecha_vieja": malas}
        entradas.append(_entrada(f"web_{k + 1}", f"{grupo}: fechas a la vista", revisadas, fallidas, malas, ahora))

    # Datos con fecha propia dentro de los mapas incrustados
    viejos, leidos = [], 0
    for rel, campo, dias, nombre, pagina in DATOS_INCRUSTADOS:
        try:
            f = date.fromisoformat(str(json.load(open(RAIZ / rel, encoding="utf-8"))[campo])[:10])
        except Exception:
            continue
        leidos += 1
        edad = (hoy - f).days
        if edad > dias:
            viejos.append({"ruta": pagina, "hallazgos": [{"fecha": f.isoformat(), "dias": edad, "limite": dias,
                           "frase": f"{nombre}: dato del {f.isoformat()} ({rel})"}]})
    log(f"   páginas · datos dentro de los mapas: {leidos} leídos, {len(viejos)} con fecha vieja")
    detalle["Datos dentro de los mapas"] = {"revisadas": leidos, "sin_leer": len(DATOS_INCRUSTADOS) - leidos, "con_fecha_vieja": viejos}
    entradas.append(_entrada(f"web_{len(entradas) + 1}", "Datos dentro de los mapas: fecha del dato", leidos,
                             len(DATOS_INCRUSTADOS) - leidos, viejos, ahora))

    try:
        SALIDA.parent.mkdir(parents=True, exist_ok=True)
        json.dump({"version": VERSION, "generado": ahora.isoformat().replace("+00:00", "Z"),
                   "hoy": hoy.isoformat(), "limite_defecto_dias": LIMITE_DEFECTO, "grupos": detalle},
                  open(SALIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        log(f"   páginas: no se pudo escribir paginas.json ({str(e)[:100]})")
    return entradas


if __name__ == "__main__":
    for e in ejecutar():
        print(e["estado"], "|", e["nombre"], "|", e["motivo"] or "")
        for d in e["detalles"]:
            print("    ", d)
