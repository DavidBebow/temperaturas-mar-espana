#!/usr/bin/env python3
"""«Fauna y clima» y «El clima en el mundo»: noticias escritas desde la FUENTE ORIGINAL (10-12-2026).

Decisión de David (10-12): además de «La noticia, con nuestros datos», noticias de fauna y de fenómenos llamativos del mundo,
aunque no tengamos datos propios, con tres condiciones: se escriben desde la fuente original (estudio, nota de un organismo),
con una segunda fuente que confirme las cifras y con el apartado «¿Y en España?».

Cómo funciona:
  1. El titular de Clima en directo es solo el AVISO. Se abre la página del medio para dar con su fuente original
     (enlace a un DOI, una revista, un organismo o una universidad) y se lee esa fuente.
  2. La IA gratuita escribe SOLO con el texto de la fuente original y con los hechos de España que le da el código.
     Del artículo del medio no se le pasa nada más que el titular: no se reescribe a nadie.
  3. «¿Y en España?» lo pone el código con datos cerrados: registros de la especie en España y categoría de la UICN (GBIF,
     red pública de datos de biodiversidad) y, si los hay, los hechos del día de nuestro observatorio sobre ese mismo tema.
  4. Verificación: toda cifra del texto tiene que estar en las fuentes leídas; las del titular y la entradilla, en DOS
     fuentes distintas (la original y el medio, u otra original). Si la fuente está en español, no puede haber frases copiadas.
  5. Como mucho 1 borrador al día. Va a WordPress como borrador y a Telegram con sus botones, igual que las otras.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import noticia_con_datos as N  # noqa: E402

MAX_DIA = 1            # borradores al día de este tipo
MAX_LEIDOS = 5         # titulares que se abren por pasada
MAX_IA_PASADA = 2
HORAS = 36
UA = "Mozilla/5.0 (compatible; calentamientoglobal.es; +https://calentamientoglobal.es/prensa/)"
CATEGORIAS = {"fauna": "animales", "planeta": "noticias-del-clima,categoria-eventos-climaticos"}
ROTULO = {"fauna": "Fauna y clima", "planeta": "El clima en el mundo"}

# Medios de los que nos fiamos como aviso (el texto no sale de ellos).
MEDIOS = r"guardian|mongabay|inside climate|carbon brief|efeverde|climate home|climatica|aemet|bbc|reuters|phys\.org|nature|science|noaa|nasa|copernicus"
FAUNA = (r"especie|animal|fauna|\baves?\b|pajaro|ballena|\bosos?\b|pinguino|coral|\bpez\b|\bpeces\b|tortuga|insecto|abeja|mariposa|"
         r"\bfocas?\b|delfin|tiburon|anfibio|\branas?\b|extinci|migra|krill|salmon|murcielago|reptil|mamifero|elefante|"
         r"wildlife|species|\bbirds?\b|whale|\bbears?\b|penguin|reef|turtle|insect|\bbees?\b|butterfl|\bseals?\b|dolphin|shark|frog|"
         r"\bfish\b|otter|osprey|bat\b|mammal|extinct")
EXTREMO = (r"ola de calor|record|sin precedentes|historic[oa]|inundaci|ciclon|huracan|tifon|sequia|deshielo|glaciar|incendio|"
           r"temperatura mas alta|hielo marino|nevada|heatwave|heat wave|unprecedented|flood|cyclone|hurricane|typhoon|drought|"
           r"wildfire|bushfire|sea ice|glacier|ice sheet|hottest|warmest|driest|wettest")
CLIMA = (r"clima|calentamiento|calor|temperatura|hielo|sequia|oceano|\bmar\b|warming|climate|heat|\bice\b|ocean|drought|"
         r"acidific|blanqueamiento|bleaching|deshielo|el nino|la nina")
FUERA = r"commentisfree|/opinion|/picture/|first dog|podcast|newsletter|quiz|crucigrama|vineta|\bpor may\b|serie sobre|pelicula|documental"

PRIMARIAS = (r"(^|\.)doi\.org$|nature\.com$|science\.org$|pnas\.org$|cell\.com$|wiley\.com$|springer\.com$|plos\.org$|"
             r"royalsocietypublishing\.org$|sciencedirect\.com$|frontiersin\.org$|agu\.org$|iop\.org$|biorxiv\.org$|copernicus\.org$|"
             r"eurekalert\.org$|\.gov$|\.gov\.[a-z]{2}$|\.gob\.[a-z]{2}$|\.edu$|\.edu\.[a-z]{2}$|\.ac\.[a-z]{2}$|noaa\.gov$|nasa\.gov$|"
             r"copernicus\.eu$|ecmwf\.int$|wmo\.int$|iucn\.org$|iucnredlist\.org$|un\.org$|unep\.org$|ipcc\.ch$|europa\.eu$|"
             r"csic\.es$|aemet\.es$|seo\.org$|wwf\.[a-z.]+$|birdlife\.org$|bas\.ac\.uk$|awi\.de$|mpg\.de$|cnrs\.fr$|csiro\.au$")
# Enlaces que nunca son la fuente original: otros medios, redes, tiendas, buscadores.
NO_FUENTE = (r"guardian|mongabay|efeverde|insideclimatenews|carbonbrief|climatica|climatechangenews|bbc\.|reuters|nytimes|washingtonpost|"
             r"elpais|elmundo|eldiario|lavanguardia|abc\.es|20minutos|cnn\.|apnews|bloomberg|forbes|facebook|twitter|x\.com|instagram|"
             r"youtube|youtu\.be|linkedin|whatsapp|t\.me|telegram|tiktok|google\.|amazon\.|apple\.com|wikipedia|bit\.ly|substack|medium\.com")
PARECE_FUENTE = r"abstract|resumen|doi\b|journal|revista|press release|news release|nota de prensa|comunicado|published in|publicado en|et al"


UICN = {"EX": "Extinta", "EW": "Extinta en estado silvestre", "CR": "En peligro crítico", "EN": "En peligro", "VU": "Vulnerable",
        "NT": "Casi amenazada", "LC": "Preocupación menor", "DD": "Datos insuficientes"}


# --------------------------------------------------------------------------------------------- leer la red
def bajar(url: str, max_bytes: int = 1_500_000, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
                                               "Accept-Language": "en,es;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        tipo = r.headers.get("Content-Type", "")
        if not re.search(r"html|xml|text|json", tipo):
            return ""
        cuerpo = r.read(max_bytes)
        m = re.search(r"charset=([\w-]+)", tipo)
        return cuerpo.decode(m.group(1) if m else "utf-8", "ignore")


def a_texto(pagina: str) -> str:
    """El texto del artículo: primero <article> o <main>; sin guiones, estilos, menús ni pies."""
    t = re.sub(r"(?is)<(script|style|noscript|svg|nav|header|footer|aside|form|figure)\b.*?</\1>", " ", pagina)
    for etiqueta in ("article", "main"):
        m = re.search(rf"(?is)<{etiqueta}\b.*?</{etiqueta}>", t)
        if m and len(m.group(0)) > 1500:
            t = m.group(0)
            break
    t = re.sub(r"(?i)</(p|h[1-6]|li|div|br)\s*>|<br\s*/?>", "\n", t)
    t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def enlaces(pagina: str, base: str) -> list[str]:
    out = []
    for h in re.findall(r'(?i)<a\b[^>]*\bhref=["\']([^"\'#]+)', pagina):
        u = urllib.parse.urljoin(base, html.unescape(h.strip()))
        if u.startswith("http") and u not in out:
            out.append(u)
    return out


def dominio(u: str) -> str:
    return (urllib.parse.urlparse(u).hostname or "").lower().removeprefix("www.")


def es_primaria(u: str) -> bool:
    d = dominio(u)
    return bool(d and re.search(PRIMARIAS, d)) and not re.search(r"/(tag|topic|category|search|subscribe|login|about|contact)\b", u)


def fuentes_originales(pagina: str, url: str, leer=bajar, maximo: int = 2) -> list[dict]:
    """Las fuentes originales enlazadas desde el cuerpo del artículo, ya leídas. Vale un dominio conocido (revistas,
    organismos, universidades) o una página que, por su texto, sea un estudio o una nota oficial. Nunca otro medio."""
    propio = dominio(url)
    cuerpo = pagina
    for etiqueta in ("article", "main"):
        m = re.search(rf"(?is)<{etiqueta}\b.*?</{etiqueta}>", pagina)
        if m and len(m.group(0)) > 1500:
            cuerpo = m.group(0)
            break
    cands = [u for u in enlaces(cuerpo, url) if dominio(u) and dominio(u) != propio and not dominio(u).endswith("." + propio)
             and not re.search(NO_FUENTE, dominio(u)) and not re.search(r"\.(pdf|jpg|png|zip)(\?|$)", u.lower())]
    cands.sort(key=lambda u: (0 if es_primaria(u) else 1, 0 if re.search(r"doi|/article|/abs|/full|press|release|publication", u.lower()) else 1))
    out = []
    for u in cands[:6]:
        try:
            p = leer(u)
        except Exception:  # noqa: BLE001
            continue
        txt = a_texto(p)
        if len(txt) < 700 or not (es_primaria(u) or re.search(PARECE_FUENTE, txt[:6000].lower())):
            continue
        tit = re.search(r"(?is)<title[^>]*>(.*?)</title>", p)
        out.append({"url": u, "dominio": dominio(u), "titulo": re.sub(r"\s+", " ", html.unescape(tit.group(1))).strip()[:160] if tit else dominio(u),
                    "texto": txt[:9000], "html": p[:400_000]})
        if len(out) >= maximo:
            break
    return out


# --------------------------------------------------------------------------------------------- ¿y en España?
def _gbif(ruta: str, leer=bajar) -> dict:
    return json.loads(leer("https://api.gbif.org/v1/" + ruta, timeout=20) or "{}")


def especie_de(fuentes: list[dict], leer=bajar) -> dict | None:
    """El nombre científico que cita la fuente (en cursiva o entre paréntesis), validado en GBIF como especie animal."""
    vistos = []
    for f in fuentes:
        for patron, texto in ((r"<(?:i|em)\b[^>]*>\s*([A-Z][a-z]{2,}\s[a-z]{3,})\s*</(?:i|em)>", f.get("html") or ""),
                              (r"\(([A-Z][a-z]{2,}\s[a-z]{3,})\)", f.get("texto") or "")):
            for n in re.findall(patron, texto):
                n = re.sub(r"\s+", " ", n)
                if n not in vistos:
                    vistos.append(n)
    for n in vistos[:8]:
        try:
            m = _gbif("species/match?kingdom=Animalia&name=" + urllib.parse.quote(n), leer)
        except Exception:  # noqa: BLE001
            continue
        if m.get("matchType") == "EXACT" and m.get("rank") == "SPECIES" and int(m.get("confidence") or 0) >= 95 and m.get("usageKey"):
            return {"clave": m["usageKey"], "nombre": m.get("canonicalName") or n}
    return None


def hechos_gbif(esp: dict, leer=bajar) -> list[dict]:
    k, nom = esp["clave"], esp["nombre"]
    out = []
    try:
        es = int(_gbif(f"occurrence/search?taxonKey={k}&country=ES&limit=0", leer).get("count") or 0)
        mundo = int(_gbif(f"occurrence/search?taxonKey={k}&limit=0", leer).get("count") or 0)
    except Exception:  # noqa: BLE001
        return out
    url = f"https://www.gbif.org/es/species/{k}"
    if es > 0:
        out.append({"dice": f"GBIF, la red mundial de datos de biodiversidad, reúne {N.n_es(es, 0)} registros de {nom} en España, "
                            f"de los {N.n_es(mundo, 0)} que tiene en todo el mundo.", "fuente": "GBIF", "enlace": url})
    else:
        out.append({"dice": f"GBIF, la red mundial de datos de biodiversidad, no tiene ningún registro de {nom} en España; "
                            f"en todo el mundo reúne {N.n_es(mundo, 0)}.", "fuente": "GBIF", "enlace": url})
    try:
        c = _gbif(f"species/{k}/iucnRedListCategory", leer)
        if c.get("code") in UICN:
            out.append({"dice": f"La Lista Roja de la UICN clasifica a {nom} en la categoría «{UICN[c['code']]}».",
                        "fuente": "Lista Roja de la UICN (vía GBIF)", "enlace": url})
    except Exception:  # noqa: BLE001
        pass
    try:
        vs = _gbif(f"species/{k}/vernacularNames?limit=200", leer).get("results") or []
        comun = next((v["vernacularName"] for v in vs if v.get("language") == "spa" and v.get("vernacularName")), None)
        if comun:
            out.append({"dice": f"En español, {nom} se conoce como {comun.lower()}.", "fuente": "GBIF", "enlace": url})
    except Exception:  # noqa: BLE001
        pass
    return out


def hechos_nuestros(texto: str, hechos: list[dict], maximo: int = 3) -> list[dict]:
    temas = N.temas_de(texto)
    return [{"dice": h["dice"], "fuente": h["fuente"], "enlace": h.get("enlace")} for h in hechos if set(h["temas"]) & temas][:maximo]


# --------------------------------------------------------------------------------------------- candidatos
def candidatos(items: list[dict], ahora: datetime, ya: set[str]) -> list[dict]:
    out = []
    for it in items:
        if it.get("id") in ya or not it.get("u"):
            continue
        try:
            f = datetime.fromisoformat(str(it.get("d")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if ahora - f > timedelta(hours=HORAS):
            continue
        t = N._norm(f"{it.get('t') or ''} {it.get('o') or ''}")
        if re.search(FUERA, t) or re.search(FUERA, str(it.get("u")).lower()) or not re.search(MEDIOS, N._norm(f"{it.get('m')} {it.get('dom')}")):
            continue
        fauna, extremo, clima = bool(re.search(FAUNA, t)), bool(re.search(EXTREMO, t)), bool(re.search(CLIMA, t))
        if not fauna and not (extremo and clima):   # «récord» a secas (presupuestos, emisiones…) no es un fenómeno del clima
            continue
        tipo = "fauna" if fauna else "planeta"
        if tipo == "planeta" and N.es_de_espana(t):
            continue   # lo de España ya lo cuenta «La noticia, con nuestros datos»
        puntos = float(it.get("s") or 0) + (3 if clima else 0) + (2 if it.get("lang") != "es" else 0) + (1 if fauna and extremo else 0)
        if tipo == "fauna" and not clima:
            puntos -= 2   # fauna sin clima en el titular: solo si la fuente lo confirma
        out.append({"it": it, "tipo": tipo, "puntos": puntos, "fecha": f})
    out.sort(key=lambda c: (c["puntos"], c["fecha"]), reverse=True)
    return out


# --------------------------------------------------------------------------------------------- IA y verificación
SISTEMA = """Eres redactor de calentamientoglobal.es. Escribes en español de España, claro y sin tecnicismos.
Te doy: el TITULAR de un medio (solo como aviso), el texto de la FUENTE ORIGINAL (un estudio o la nota de un organismo) y una
lista cerrada de HECHOS DE ESPAÑA. Escribe una noticia propia de 500 a 800 palabras.
Reglas, sin excepción:
1. Solo puedes contar lo que dice la FUENTE ORIGINAL o los HECHOS DE ESPAÑA. Nada de memoria: ni cifras, ni fechas, ni nombres,
   ni causas que no estén ahí. Si la fuente no relaciona el hecho con el clima (temperatura, hielo, océano, sequía, lluvias,
   fenómenos extremos), responde usar=false: no forzamos la relación.
2. Con tus palabras. Nada de frases copiadas ni traducidas literalmente; ninguna cita textual de más de 10 palabras.
   Atribuye siempre: «según el estudio», «explican los autores», «señala el organismo».
3. usar=false también si es opinión, una entrevista, una reseña, política pura o no hay nada llamativo que contar.
4. «cifras»: hasta 3 datos de la fuente, cada uno con su número y una etiqueta corta.
5. «que_ha_pasado»: 2 o 3 frases con quién publica qué y dónde. «cuerpo»: 4 a 6 párrafos de 50 a 90 palabras con lo que se
   ha visto, cómo se ha medido y qué dicen los autores. «por_que_importa»: 2 párrafos sobre la relación con el clima, solo con
   lo que diga la fuente.
6. «en_espana»: 1 o 2 párrafos escritos SOLO con los HECHOS DE ESPAÑA, sin añadir nada. Si un hecho dice que no hay registros
   de la especie en España, dilo tal cual.
7. «preguntas»: 3 preguntas de lector con respuesta de 1 a 3 frases sacada de la fuente.
8. El título, máximo 90 caracteres, cuenta el hecho (no lo adorna) y no repite el del medio.
Responde SOLO con JSON:
{"usar": true|false, "motivo": "…", "titulo": "…", "entradilla": "1 o 2 frases", "cifras": [{"n": "…", "l": "…"}],
 "claves": ["…", "…", "…"], "que_ha_pasado": "…", "cuerpo": ["párrafo", "…"], "por_que_importa": ["párrafo", "…"],
 "en_espana": ["párrafo"], "preguntas": [{"p": "¿…?", "r": "…"}],
 "seo_titulo": "máx. 60 caracteres", "seo_descripcion": "máx. 155 caracteres", "seo_palabra_clave": "2 a 4 palabras en minúscula"}"""


def _digitos(t: str) -> set[str]:
    """Las cifras de un texto, sin separadores: «1,234», «1.234» y «1 234» son la misma."""
    return {re.sub(r"\D", "", x) for x in re.findall(r"\d[\d.,]*\d|\d", str(t or ""))} - {""}


def texto_de(o: dict) -> str:
    cif = " ".join(f"{c.get('n')} {c.get('l')}" for c in (o.get("cifras") or []) if isinstance(c, dict))
    return " ".join([o.get("titulo") or "", o.get("entradilla") or "", cif, o.get("que_ha_pasado") or ""]
                    + N._lista(o, "claves") + N._lista(o, "cuerpo") + N._lista(o, "por_que_importa") + N._lista(o, "en_espana")
                    + [f"{x['p']} {x['r']}" for x in N._preguntas(o)]
                    + [o.get("seo_titulo") or "", o.get("seo_descripcion") or ""])


def _copiado(texto: str, fuente: str, n: int = 9) -> str | None:
    """Una secuencia de n palabras seguidas que esté tal cual en la fuente (solo tiene sentido si están en el mismo idioma)."""
    w = re.findall(r"\w+", N._norm(texto))
    f = " " + " ".join(re.findall(r"\w+", N._norm(fuente))) + " "
    for i in range(len(w) - n + 1):
        trozo = " ".join(w[i:i + n])
        if f" {trozo} " in f:
            return trozo
    return None


def verificar(o: dict, originales: list[dict], medio_texto: str, espana: list[dict], titular: str, ahora: datetime) -> list[str]:
    fallos = []
    for k in ("titulo", "entradilla", "que_ha_pasado"):
        if not str(o.get(k) or "").strip():
            fallos.append(f"falta «{k}»")
    if len(N._lista(o, "cuerpo")) < 3:
        fallos.append("«cuerpo» necesita al menos 3 párrafos")
    if not N._lista(o, "en_espana"):
        fallos.append("falta «en_espana»")
    if len(o.get("titulo") or "") > 110:
        fallos.append("titular demasiado largo")
    todo = texto_de(o)
    if len(todo.split()) < 330:
        fallos.append(f"demasiado corta ({len(todo.split())} palabras)")
    permitidos = _digitos(titular) | _digitos(f"{ahora:%d %Y}")
    for f in originales:
        permitidos |= _digitos(f["texto"])
    for h in espana:
        permitidos |= _digitos(h["dice"])
    raras = sorted(_digitos(todo) - permitidos)
    if raras:
        fallos.append("cifras que no están en las fuentes: " + ", ".join(raras[:8]))
    # las del titular y la entradilla, en dos fuentes distintas
    textos = [f["texto"] for f in originales] + ([medio_texto] if medio_texto else [])
    for n in sorted(_digitos(f"{o.get('titulo')} {o.get('entradilla')}") - _digitos(f"{ahora:%Y}")):
        if len(n) < 2:
            continue
        if sum(1 for t in textos if n in _digitos(t)) < 2 and not any(n in _digitos(h["dice"]) for h in espana):
            fallos.append(f"la cifra {n} del titular o la entradilla no está en dos fuentes")
    # el apartado de España, solo con sus hechos
    perm_es = set()
    for h in espana:
        perm_es |= _digitos(h["dice"])
    raras_es = sorted(_digitos(" ".join(N._lista(o, "en_espana"))) - perm_es - _digitos(f"{ahora:%Y}"))
    if raras_es:
        fallos.append("«en_espana» usa cifras que no están en sus hechos: " + ", ".join(raras_es[:6]))
    for f in originales + ([{"texto": medio_texto}] if medio_texto else []):
        c = _copiado(todo, f["texto"])
        if c:
            fallos.append(f"frase copiada de una fuente: «{c}»")
            break
    return fallos


def redactar(cand: dict, originales: list[dict], medio_texto: str, espana: list[dict], ahora: datetime, ia=None):
    it = cand["it"]
    titular = f"{it.get('o') or ''} {it.get('t') or ''}".strip()
    usuario = json.dumps({
        "tipo": ROTULO[cand["tipo"]], "titular_del_medio": it.get("o") or it.get("t"), "medio": it.get("m"),
        "fuente_original": [{"nombre": f["titulo"], "sitio": f["dominio"], "texto": f["texto"][:7000]} for f in originales],
        "hechos_de_espana": [h["dice"] for h in espana]}, ensure_ascii=False, indent=1)
    ia = ia or N.llamar_ia
    aviso, fallos = "", []
    for _ in range(2):
        txt, modelo, err = ia(SISTEMA, usuario + aviso)
        if not txt:
            return None, f"IA: {err}"
        o = N.json_de(txt)
        if not o:
            aviso = "\n\nTu respuesta anterior no era JSON válido. Responde solo con el JSON."
            fallos = ["JSON no válido"]
            continue
        if not o.get("usar"):
            return None, "la IA no ve noticia: " + str(o.get("motivo") or "")[:160]
        fallos = verificar(o, originales, medio_texto, espana, titular, ahora)
        if not fallos:
            o["_modelo"] = modelo
            o["_palabras"] = len(texto_de(o).split())
            return o, "ok"
        aviso = "\n\nTu respuesta anterior tenía estos problemas: " + "; ".join(fallos) + ". Corrígelos usando solo las fuentes."
    return None, "no pasa la verificación: " + "; ".join(fallos)


# --------------------------------------------------------------------------------------------- HTML y Telegram
def montar_html(o: dict, it: dict, tipo: str, originales: list[dict], espana: list[dict]) -> str:
    e = N.esc
    medio, url = e(it.get("m") or "el medio"), e(it.get("u"))
    f0 = originales[0]
    partes = ["<!-- wp:html -->", f'<div class="cgn cgn--{tipo}">', f'<p class="cg-entradilla cgn-lead">{e(o.get("entradilla"))}</p>']
    cif = [c for c in (o.get("cifras") or []) if isinstance(c, dict) and c.get("n") and c.get("l") and len(str(c["n"])) <= 16][:3]
    if cif:
        partes.append('<div class="cgn-cifras">' + "".join(
            f'<div class="cgn-cifra"><b>{e(c["n"])}</b><span>{e(c["l"])}</span></div>' for c in cif) + "</div>")
    if N._lista(o, "claves"):
        partes.append("<h2>Las claves</h2>")
        partes.append('<div class="cgn-caja"><ul>' + "".join(f"<li>{e(c)}</li>" for c in N._lista(o, "claves")[:5]) + "</ul></div>")
    partes.append("<h2>Qué ha pasado</h2>")
    partes.append(f'<div class="cgn-origen"><p>{e(o.get("que_ha_pasado"))}</p>'
                  f'<a class="cgn-boton" href="{e(f0["url"])}" target="_blank" rel="noopener">Ver la fuente original ↗</a></div>')
    partes.append("<h2>Qué dice la fuente</h2>")
    partes += [f"<p>{e(p)}</p>" for p in N._lista(o, "cuerpo")]
    if N._lista(o, "por_que_importa"):
        partes.append("<h2>Qué tiene que ver con el clima</h2>")
        partes += [f"<p>{e(p)}</p>" for p in N._lista(o, "por_que_importa")]
    partes.append("<h2>¿Y en España?</h2>")
    partes += [f"<p>{e(p)}</p>" for p in N._lista(o, "en_espana")]
    enl = list(dict.fromkeys(h["enlace"] for h in espana if h.get("enlace")))
    if enl:
        pil = []
        for u in enl[:4]:
            propio = u.startswith(N.WEB)
            fuera = "" if propio else ' target="_blank" rel="noopener"'
            pil.append(f'<li><a href="{e(u)}"{fuera}>{e(N._rotulo_enlace(u) if propio else "Ficha de la especie en GBIF")}</a></li>')
        partes.append('<ul class="cgn-pildoras">' + "".join(pil) + "</ul>")
    partes.append("<h2>Fuentes</h2>")
    lis = [f'<li><a href="{e(f["url"])}" target="_blank" rel="noopener">{e(f["titulo"])}</a> ({e(f["dominio"])}), fuente original</li>'
           for f in originales]
    lis.append(f'<li><a href="{url}" target="_blank" rel="noopener">{medio}</a>, por donde nos llegó la noticia</li>')
    lis += [f"<li>{e(x)}</li>" for x in sorted({h["fuente"] for h in espana})]
    partes.append('<div class="cgn-metodo"><ul>' + "".join(lis) + "</ul><p>Esta noticia está escrita a partir de la fuente original y "
                  "contrastada con una segunda fuente. Los datos de España son de bases públicas y de nuestro observatorio.</p></div>")
    if N._preguntas(o):
        partes.append("<h2>Preguntas y respuestas</h2>")
        for n, x in enumerate(N._preguntas(o)):
            partes.append(f'<details class="cgn-faq"{" open" if n == 0 else ""}><summary>{e(x["p"])}</summary><p>{e(x["r"])}</p></details>')
    partes += ["</div>", "<!-- /wp:html -->"]
    return "\n".join(partes)


def bloques_telegram(o: dict, it: dict, tipo: str, originales: list[dict], espana: list[dict]) -> list[str]:
    e = lambda t: html.escape(str(t or ""), quote=False)  # noqa: E731
    b = [f"📰 <b>Borrador para revisar</b> · {ROTULO[tipo]}", f"<b>{e(o['titulo'])}</b>", f"<i>{e(o.get('entradilla'))}</i>"]
    if N._lista(o, "claves"):
        b.append("<b>Las claves</b>\n" + "\n".join("• " + e(x) for x in N._lista(o, "claves")))
    b.append("<b>Qué ha pasado</b>\n" + e(o.get("que_ha_pasado")))
    for tit, k in (("Qué dice la fuente", "cuerpo"), ("Qué tiene que ver con el clima", "por_que_importa"), ("¿Y en España?", "en_espana")):
        for n, par in enumerate(N._lista(o, k)):
            b.append((f"<b>{tit}</b>\n" if n == 0 else "") + e(par))
    for n, x in enumerate(N._preguntas(o)):
        b.append(("<b>Preguntas y respuestas</b>\n" if n == 0 else "") + f"<i>{e(x['p'])}</i>\n{e(x['r'])}")
    b.append("<b>Fuentes</b>\n" + "\n".join(f'• <a href="{html.escape(f["url"])}">{e(f["titulo"])}</a> (original)' for f in originales)
             + f'\n• <a href="{html.escape(str(it.get("u") or ""))}">{e(it.get("m"))}</a> (aviso)'
             + "".join(f"\n• {e(x)}" for x in sorted({h["fuente"] for h in espana})))
    b.append(f"📝 {o.get('_palabras')} palabras. Escrita desde la fuente original; cifras comprobadas en las fuentes.")
    b.append(f"<b>SEO</b>\nTítulo: {e(o.get('seo_titulo'))}\nDescripción: {e(o.get('seo_descripcion'))}\nPalabra clave: {e(o.get('seo_palabra_clave'))}")
    return b


# --------------------------------------------------------------------------------------------- pasada
def pasada(raiz: Path = N.RAIZ, ahora: datetime | None = None, simular: bool = False, leer=bajar, ia=None, publicar=None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.astimezone(N.MADRID).date().isoformat()
    ruta = raiz / "docs" / "prensa" / "noticias" / "de_fuente.json"
    est = N.leer(ruta, {})
    est.setdefault("vistos", {})
    est.setdefault("dias", {})
    lim = (ahora.astimezone(N.MADRID).date() - timedelta(days=10)).isoformat()
    est["dias"] = {k: v for k, v in est["dias"].items() if k >= lim}
    est["vistos"] = {k: v for k, v in est["vistos"].items() if v >= lim}
    dia = est["dias"].setdefault(hoy, {"borradores": [], "descartes": []})
    res = {"fecha": hoy, "creados": [], "descartes": [], "motivo": None, "avisadas": []}
    hay_wp = bool(os.getenv("WP_USER") and os.getenv("WP_APP_PASSWORD")) and not simular
    if hay_wp:
        try:
            res["avisadas"] = N.avisar_publicadas(est)
        except Exception as ex:  # noqa: BLE001
            print(f"aviso de publicadas: {ex}", file=sys.stderr)

    def guardar():
        est["actualizado"] = ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
        if not simular:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")

    if len(dia["borradores"]) >= MAX_DIA:
        res["motivo"] = "ya hay un borrador de este tipo hoy"
        guardar()
        return res
    items = (N.leer(raiz / "estado" / "clima_directo.json", {}) or {}).get("items") or []
    hechos = N.hechos_de_portada(N.leer(raiz / "docs" / "prensa" / "portada.json", {}) or {})
    leidos = llamadas = 0

    def descartar(it, motivo):
        d = {"titular": it.get("o") or it.get("t"), "motivo": motivo}
        dia["descartes"] = (dia["descartes"] + [d])[-30:]
        res["descartes"].append(d)

    for c in candidatos(items, ahora, set(est["vistos"])):
        if leidos >= MAX_LEIDOS or llamadas >= MAX_IA_PASADA or len(dia["borradores"]) >= MAX_DIA:
            break
        it, tipo = c["it"], c["tipo"]
        est["vistos"][it["id"]] = hoy
        leidos += 1
        try:
            pagina = leer(it["u"])
        except Exception as ex:  # noqa: BLE001
            descartar(it, f"no se pudo abrir el medio: {ex}")
            continue
        medio_texto = a_texto(pagina)
        originales = fuentes_originales(pagina, it["u"], leer)
        if es_primaria(it["u"]) and len(medio_texto) >= 700:   # el aviso ya es la fuente (un organismo, una universidad)
            originales = [{"url": it["u"], "dominio": dominio(it["u"]), "titulo": str(it.get("o") or it.get("t"))[:160],
                           "texto": medio_texto[:9000], "html": pagina[:400_000]}] + originales[:1]
            medio_texto = originales[1]["texto"] if len(originales) > 1 else ""
        if not originales:
            descartar(it, "sin fuente original legible enlazada")
            continue
        if len(originales) < 2 and len(medio_texto) < 700:
            descartar(it, "sin segunda fuente legible")
            continue
        espana = []
        if tipo == "fauna":
            esp = especie_de(originales, leer)
            if esp:
                espana += hechos_gbif(esp, leer)
        espana += hechos_nuestros(f"{it.get('t')} {it.get('o') or ''} {originales[0]['texto'][:3000]}", hechos, 2 if espana else 3)
        if not espana:
            descartar(it, "sin datos para «¿Y en España?»")
            continue
        llamadas += 1
        o, motivo = redactar(c, originales, medio_texto, espana, ahora, ia)
        if not o:
            descartar(it, motivo)
            continue
        o["_tema"] = tipo
        o["_categoria"] = CATEGORIAS[tipo]
        o["_html"] = montar_html(o, it, tipo, originales, espana)
        o["_telegram"] = bloques_telegram(o, it, tipo, originales, espana)
        o["_hechos"] = []
        if hay_wp or publicar:
            try:
                b = (publicar or N.crear_borrador)(o, it)
            except Exception as ex:  # noqa: BLE001
                descartar(it, f"WordPress: {ex}")
                continue
        else:
            b = {"id": None, "simulado": True, "html": o["_html"]}
        reg = {"tipo": tipo, "titular_medio": it.get("o") or it.get("t"), "medio": it.get("m"), "url": it.get("u"),
               "fuente_original": originales[0]["url"], "titulo": o["titulo"], "post": b.get("id"), "editar": b.get("editar"),
               "telegram": b.get("telegram"), "modelo": o.get("_modelo"), "palabras": o.get("_palabras"), "hora": ahora.strftime("%H:%M UTC")}
        dia["borradores"].append(reg)
        res["creados"].append({**reg, **({"html": b["html"]} if b.get("simulado") else {})})
    if not res["creados"] and not res["descartes"]:
        res["motivo"] = "ningún titular reciente de fauna o de fenómenos del mundo"
    guardar()
    return res


if __name__ == "__main__":
    r = pasada(simular="--simular" in sys.argv)
    for x in r["creados"]:
        print(f"BORRADOR ({x['tipo']}): {x['titulo']}  ←  {x['fuente_original']}  {x.get('editar') or '(simulado)'}")
    for x in r["descartes"]:
        print(f"descartado: {x['titular']}  ({x['motivo']})")
    if r.get("motivo"):
        print(r["motivo"])
