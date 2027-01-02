#!/usr/bin/env python3
"""«La noticia, con nuestros datos» (8-12-2026).

De los titulares de Clima en directo (estado/clima_directo.json) elige, como mucho, DOS al día que tengan ángulo con
nuestros datos (que hablen de España o de algo que la sala de prensa mide hoy: calor, lluvia, agua, mar…) y deja en
WordPress un BORRADOR por cada uno. Nada se publica solo: David lo revisa y pulsa Publicar.

Cada borrador:
  · Lo que ha pasado: una o dos frases propias sobre el titular, con enlace al medio. Nunca se copia el artículo.
  · Qué dicen nuestros datos: las cifras que hoy tiene la sala de prensa (docs/prensa/portada.json) sobre ese tema.
  · Cómo lo hemos calculado: las fuentes de esas cifras.
  · Extracto = descripción propuesta para Rank Math; el título SEO propuesto va en la primera línea del extracto.
  · 10-12: imagen destacada propia (imagen_noticia.py: plantilla por tema, 1600×900, solo cambia el título) y metas de Rank Math (título,
    descripción y palabra clave) ya rellenas; estas necesitan el plugin cg-noticia-publicar 1.2.0, que las abre a la API.

Reglas duras:
  · Las cifras del texto tienen que estar en los hechos que se le dan (o en el titular del medio). Si no, se descarta.
  · Titulares traducidos automáticamente sí pueden servir de pista, pero se cita el titular original.
  · Si ningún titular tiene ángulo, ese día no hay borrador. Está bien.

IA solo gratuita, como la redacción: GEMINI_API_KEY y/o GROQ_API_KEY. Sin clave o sin cupo, no se hace nada.
WordPress: WP_USER y WP_APP_PASSWORD (las mismas del parte interno). Sin ellas, solo se simula (--simular lo fuerza).
Telegram (9-12): TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID (los del Climate Radar). Cada borrador llega entero, con botones
Publicar · Editar · Descartar. Publicar y Descartar abren una página del plugin cg-noticia-publicar que pide confirmar; la
clave es de un solo uso y en la entrada solo se guarda su huella SHA-256. Sin el plugin, el mensaje llega sin esos botones.

Estado en docs/prensa/noticias/con_datos.json (titulares ya mirados y borradores creados por día).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import secrets
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parents[2]
WEB = "https://calentamientoglobal.es"
MADRID = ZoneInfo("Europe/Madrid")
MAX_DIA = 2              # borradores al día
MAX_IA_PASADA = 3        # llamadas a la IA por pasada
MAX_IA_DIA = 10
HORAS = 30               # solo titulares de las últimas 30 horas
CATEGORIA_SLUG = "categoria-clima-en-datos"   # «Clima en datos» (id 408)

PROVEEDORES = (
    ("Gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]),
    ("Groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions",
     ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]),
)

# --------------------------------------------------------------------------------------------- temas y España
def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


TEMAS = {
    "calor": r"\bcalor|temperatura|calid[oa]s?\b|calentamiento|ola de calor|record de temperatura|ano mas calido|mes mas calido|"
             r"noviembre mas|octubre mas|verano mas|noches tropicales|helada|frio|invierno mas|heatwave|hottest|warmest",
    "lluvia": r"\blluvi|precipitac|inundac|riada|\bdana\b|gota fria|temporal|tormenta|borrasca|aguacero|\brain|flood",
    "agua": r"\bsequia|embalse|reserva de agua|\bagua\b|acuifero|pantano|drought|reservoir",
    "mar": r"\bmar\b|mediterraneo|oceano|temperatura del mar|olas? de calor marina|nivel del mar|\bsea\b|ocean|marine",
}
ESPANA = (r"\bespana\b|\bespanol|\bespanola|peninsula|\baemet\b|canarias|baleares|mediterraneo|andalucia|cataluna|valencia|murcia|"
          r"madrid|galicia|aragon|castilla|extremadura|asturias|cantabria|navarra|pais vasco|euskadi|la rioja|\bspain\b|\bspanish\b")
EUROPA = r"\beuropa|\beurope|\beu\b|\bue\b|europe[oa]"


def temas_de(texto: str) -> set[str]:
    n = _norm(texto)
    return {t for t, rx in TEMAS.items() if re.search(rx, n)}


def es_de_espana(texto: str) -> bool:
    return bool(re.search(ESPANA, _norm(texto)))


def es_de_europa(texto: str) -> bool:
    return bool(re.search(EUROPA, _norm(texto)))


# --------------------------------------------------------------------------------------------- hechos propios
def _abs(enlace):
    if not enlace or not isinstance(enlace, str):
        return None
    return enlace if enlace.startswith("http") else WEB + (enlace if enlace.startswith("/") else "/" + enlace)


def hechos_de_portada(p: dict) -> list[dict]:
    """Lo que la sala de prensa sabe hoy, como frases cerradas con su fuente y su enlace."""
    out = []

    def add(i, texto, fuente, enlace, cifra=None, pieza=None):
        texto = re.sub(r"\s+", " ", str(texto or "")).strip()
        if len(texto) < 25:
            return
        h = {"id": f"h{len(out) + 1}", "origen": i, "dice": texto, "fuente": (fuente or "").strip() or "calentamientoglobal.es",
             "enlace": _abs(enlace), "cifra": cifra, "temas": sorted(temas_de(texto))}
        if isinstance(pieza, dict):   # 10-12: dónde está la historia completa (más hechos, método, límites) y su tabla
            nota = str(pieza.get("nota") or "")
            nid = pieza.get("noticia_id")
            h["historia"] = nota if nota.endswith(".json") else (f"prensa/noticias/historias/{nid}.json" if nid else None)
            h["csv"] = (pieza.get("grafico") or {}).get("csv")
            h["tipo"] = pieza.get("tipo")
            if not h["cifra"]:
                h["cifra"] = (pieza.get("cifras") or [None])[0]
        out.append(h)

    def pieza_completa(i, d):
        add(i, (d.get("titular") or "") + ". " + (d.get("entradilla") or ""), d.get("fuente"), d.get("enlace"), pieza=d)

    for c in ((p.get("hoy") or {}).get("casillas") or []):
        add("hoy:" + str(c.get("id")), c.get("texto"), c.get("fuente"), c.get("enlace"), {"n": c.get("valor"), "l": c.get("etiqueta")})
    ab = (p.get("hoy") or {}).get("abre")
    if isinstance(ab, dict):
        add("abre", (ab.get("titular") or "") + ". " + (ab.get("linea") or ab.get("entradilla") or ""), ab.get("fuente"), ab.get("enlace"))
    for o in ((p.get("otras") or {}).get("piezas") or []):
        add("otra:" + str(o.get("id")), (o.get("titular") or "") + ". " + (o.get("linea") or ""), o.get("kicker") or o.get("fuente"),
            o.get("enlace"), o.get("cifra_grande"))
    for k in ("dato_del_dia",):
        d = p.get(k)
        if isinstance(d, dict):
            pieza_completa(k, d)
    for d in (p.get("mas_historias") or [])[:6]:
        if isinstance(d, dict):
            pieza_completa("mas:" + str(d.get("id")), d)
    for k in ("datos_del_dia", "contexto"):   # 10-12: todas las piezas del día, no solo las que abren
        for d in (p.get(k) or [])[:14]:
            if isinstance(d, dict):
                pieza_completa(f"{k}:{d.get('id')}", d)
    for c in ((p.get("carreras") or {}).get("piezas") or [])[:6]:
        add("carrera:" + str(c.get("id")), (c.get("titulo") or "") + ". " + (c.get("frase") or ""), c.get("fuente") or "AEMET, series diarias", c.get("enlace"))
    hs = p.get("historia_semana")
    if isinstance(hs, dict):
        add("semana", (hs.get("titular") or "") + ". " + (hs.get("entradilla") or ""), hs.get("fuente"), hs.get("enlace"),
            ((hs.get("cifras") or [None])[0]))
    # sin repetidos (la misma frase llega por dos caminos)
    vistos, unicos = {}, []
    for h in out:
        k = _norm(h["dice"])[:90]
        if k not in vistos:
            vistos[k] = h
            unicos.append(h)
        else:   # la misma frase por otro camino: se queda con lo que el primero no traía
            for c in ("historia", "csv", "tipo", "cifra", "enlace"):
                if h.get(c) and not vistos[k].get(c):
                    vistos[k][c] = h[c]
    for i, h in enumerate(unicos, 1):
        h["id"] = f"h{i}"
    return unicos


# --------------------------------------------------------------------------------------------- candidatos
def candidatos(items: list[dict], hechos: list[dict], ahora: datetime, ya: set[str]) -> list[dict]:
    corte = ahora - timedelta(hours=HORAS)
    temas_hoy = {t for h in hechos for t in h["temas"]}
    out = []
    for it in items:
        if not it.get("t") or not str(it.get("u") or "").startswith("http") or it.get("id") in ya:
            continue
        try:
            d = datetime.fromisoformat(str(it.get("d")).replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            continue
        if d < corte:
            continue
        texto = f"{it.get('t')} {it.get('o') or ''} {it.get('lug') or ''}"
        tm = temas_de(texto) & temas_hoy
        if not tm:
            continue
        esp = es_de_espana(texto) or (it.get("liso") == "ES")
        puntos = (3 if esp else 1 if es_de_europa(texto) else 0) + len(tm) + min(float(it.get("s") or 0), 10) / 10
        out.append({"it": it, "temas": sorted(tm), "espana": esp, "puntos": puntos, "fecha": d})
    out.sort(key=lambda c: (c["puntos"], c["fecha"]), reverse=True)
    return out


# --------------------------------------------------------------------------------------------- ampliación (10-12)
# Las noticias salían cortas porque la IA solo veía una frase por pieza. Aquí se le da todo lo que el observatorio ya
# tiene publicado de cada pieza: sus hechos de detalle, los de las provincias, el método y los límites. La tabla la monta
# el código, no la IA. Así el texto crece con datos nuestros y el verificador de cifras sigue mandando.
MAX_PIEZAS_AMPLIADAS = 4
MAX_TERRITORIOS = 6


def n_es(x, dec: int = 1) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    t = f"{v:,.{dec}f}".replace(",", "·").replace(".", ",").replace("·", ".")
    return t[:-(dec + 1)] if dec and t.endswith("," + "0" * dec) else t


def _historia(raiz: Path, h: dict) -> dict:
    ruta = h.get("historia")
    if not ruta:
        return {}
    d = leer(raiz / "docs" / ruta, {})
    return d if isinstance(d, dict) else {}


def hechos_embalses(raiz: Path) -> tuple[list[str], dict | None]:
    """Frases cerradas y tabla por provincias a partir de docs/embalses.json (MITECO)."""
    e = leer(raiz / "docs" / "embalses.json", {})
    provs = [x for x in (e.get("provincias") or []) if isinstance(x, dict) and x.get("datos_disponibles", True)
             and isinstance(x.get("pct"), (int, float))]
    if len(provs) < 10:
        return [], None
    provs.sort(key=lambda x: x["pct"], reverse=True)
    lista = lambda xs: ", ".join(f"{x['nombre']} ({n_es(x['pct'])} %)" for x in xs)  # noqa: E731
    frases = [f"Por provincias, las reservas más altas son las de {lista(provs[:3])}; las más bajas, las de {lista(provs[-3:][::-1])}."]
    con_media = [x for x in provs if isinstance(x.get("pct_media_10a"), (int, float))]
    if con_media:
        sobre = sum(1 for x in con_media if x["pct"] > x["pct_media_10a"])
        frases.append(f"{sobre} de las {len(con_media)} provincias con embalses en el boletín están por encima de su media de diez años para esta semana.")
    con_ano = [x for x in provs if isinstance(x.get("pct_hace_1a"), (int, float))]
    if con_ano:
        sube = max(con_ano, key=lambda x: x["pct"] - x["pct_hace_1a"])
        baja = min(con_ano, key=lambda x: x["pct"] - x["pct_hace_1a"])
        frases.append(f"Respecto a hace un año, la mayor subida es la de {sube['nombre']} (del {n_es(sube['pct_hace_1a'])} % al {n_es(sube['pct'])} %) "
                      f"y la mayor bajada, la de {baja['nombre']} (del {n_es(baja['pct_hace_1a'])} % al {n_es(baja['pct'])} %).")
    nac = e.get("nacional") or {}
    if nac.get("total_embalses") and nac.get("capacidad_total_hm3"):
        frases.append(f"El boletín reúne {n_es(nac['total_embalses'], 0)} embalses con una capacidad total de {n_es(nac['capacidad_total_hm3'], 0)} hm³.")
    filas = [[x["nombre"], n_es(x["pct"]) + " %",
              (n_es(x["pct_hace_1a"]) + " %") if isinstance(x.get("pct_hace_1a"), (int, float)) else "—",
              (n_es(x["pct_media_10a"]) + " %") if isinstance(x.get("pct_media_10a"), (int, float)) else "—"] for x in provs]
    tabla = {"titulo": "La reserva de agua, provincia a provincia", "cabecera": ["Provincia", "Reserva", "Hace un año", "Media de 10 años"],
             "filas": filas, "pie": f"{e.get('fuente') or 'MITECO'}. Boletín del {e.get('fecha_legible') or e.get('boletin_fecha') or ''}."}
    return frases, tabla


def tabla_csv(raiz: Path, h: dict) -> dict | None:
    """La tabla del gráfico de la pieza (CSV corto por lugares). Las series largas por fechas no se tabulan."""
    import csv  # noqa: PLC0415
    ruta = h.get("csv")
    if not ruta:
        return None
    try:
        with open(raiz / "docs" / ruta, encoding="utf-8", newline="") as f:
            filas = list(csv.reader(f))
    except OSError:
        return None
    if len(filas) < 4 or len(filas) > 61:
        return None
    cab, cuerpo = [c.strip() for c in filas[0]], filas[1:]
    if re.match(r"^\d{4}-\d{2}", str(cuerpo[0][0])) or re.match(r"^(fecha|dia|date)$", cab[0], re.I):
        return None
    i_uni = cab.index("unidad") if "unidad" in cab else None
    fuera = {j for j, c in enumerate(cab) if j == i_uni or re.match(r"^(indicativo|id|codigo|horas_.*|lat|lon|slug)$", c, re.I)}
    if not (2 <= len(cab) - len(fuera) <= 5):
        return None
    nombres = {"lugar": "Lugar", "valor": "Valor", "referencia": "Referencia", "estacion": "Estación", "provincia": "Provincia"}
    if h.get("tipo") == "marco_nacional":
        nombres.update({"lugar": "Capital", "valor": "Este año", "referencia": "Registro anterior"})

    def rotulo(c):
        if c.lower() in nombres:
            return nombres[c.lower()]
        m = re.match(r"^(mm|c|pct|hm3)_(.+)$", c, re.I)
        base = (m.group(2) if m else c).replace("_", " ").replace("dias", "días").replace("anos", "años").strip().capitalize()
        return f"{base} ({ {'mm': 'mm', 'c': '°C', 'pct': '%', 'hm3': 'hm³'}[m.group(1).lower()] })" if m else base

    es_num = lambda v: bool(re.fullmatch(r"-?\d+(\.\d+)?", str(v).strip()))  # noqa: E731
    i_val = cab.index("valor") if "valor" in cab else None
    i_ref = cab.index("referencia") if "referencia" in cab else None
    con_dif = h.get("tipo") == "marco_nacional" and i_val is not None and i_ref is not None
    out = []
    for r in cuerpo:
        if len(r) != len(cab):
            continue
        uni = (" " + r[i_uni].strip()) if i_uni is not None and r[i_uni].strip() else ""
        fila = []
        for j, v in enumerate(r):
            if j in fuera:
                continue
            v = v.strip()
            fila.append((n_es(v, 2) + uni) if es_num(v) and j else v)
        if con_dif:   # cuánto supera al registro anterior: lo calcula el código con los dos valores ya redondeados
            if es_num(r[i_val]) and es_num(r[i_ref]):
                dif = round(float(r[i_val]), 2) - round(float(r[i_ref]), 2)
                fila.append(("+" if dif >= 0 else "−") + n_es(abs(dif), 2) + uni)
            else:
                fila.append("—")
        out.append(fila)
    if len(out) < 3:
        return None
    return {"titulo": "Los datos, uno a uno", "cabecera": [rotulo(c) for j, c in enumerate(cab) if j not in fuera] + (["Diferencia"] if con_dif else []),
            "filas": out, "pie": h.get("fuente") or ""}


def ampliar(rel: list[dict], raiz: Path = RAIZ) -> list[dict]:
    """Añade a cada hecho (hasta MAX_PIEZAS_AMPLIADAS) su detalle, sus territorios, su método y sus límites."""
    hechas, embalses_puestos = 0, False
    for h in rel:
        if h.get("_ampliado"):   # ya se hizo en otra pasada de este mismo proceso
            hechas += 1 if (h.get("detalle") or h.get("territorios") or h.get("tabla")) else 0
            continue
        h.setdefault("detalle", [])
        h.setdefault("territorios", [])
        if hechas >= MAX_PIEZAS_AMPLIADAS:
            continue
        h["_ampliado"] = True
        d = _historia(raiz, h)
        ya = _norm(h["dice"])
        for k, x in enumerate(d.get("hechos") or []):
            if isinstance(x, dict) and x.get("dice") and _norm(x["dice"])[:60] not in ya:
                h["detalle"].append({"id": f"{h['id']}.{k + 1}", "dice": re.sub(r"\s+", " ", str(x["dice"])).strip()})
        provs = [v for v in (d.get("provincias") or {}).values() if isinstance(v, dict)]
        provs.sort(key=lambda v: float(v.get("puntos") or 0), reverse=True)
        for k, v in enumerate(provs[:MAX_TERRITORIOS]):
            frases = [str(x.get("dice")) for x in (v.get("hechos") or [])[:3] if isinstance(x, dict) and x.get("dice")]
            if frases:
                h["territorios"].append({"id": f"{h['id']}.t{k + 1}", "lugar": v.get("provincia"), "slug": v.get("slug"),
                                         "dice": re.sub(r"\s+", " ", " ".join(frases)).strip()})
        h["cifras"] = [c for c in (d.get("cifras") or []) if isinstance(c, dict) and c.get("n") and c.get("l")][:4]
        h["metodo"] = re.sub(r"\s+", " ", str(d.get("metodo") or "")).strip()
        h["limites"] = [str(x).strip() for x in (d.get("limites") or []) if str(x).strip()][:6]
        h["pagina"] = _abs(d.get("pagina")) if d.get("pagina") else None
        h["tabla"] = tabla_csv(raiz, h)
        if not embalses_puestos and re.search(r"embalse|reserva de agua", _norm(h["dice"])):
            embalses_puestos = True
            frases, tabla = hechos_embalses(raiz)
            base = len(h["detalle"])
            h["detalle"] += [{"id": f"{h['id']}.{base + k + 1}", "dice": f} for k, f in enumerate(frases)]
            h["tabla"] = h["tabla"] or tabla
        if h["detalle"] or h["territorios"] or h["tabla"]:
            hechas += 1
    return rel


def todo_el_texto(h: dict) -> str:
    return " ".join([h["dice"], json.dumps(h.get("cifra") or {}, ensure_ascii=False), h.get("metodo") or "", " ".join(h.get("limites") or []),
                     " ".join(x["dice"] for x in h.get("detalle") or []), " ".join(x["dice"] for x in h.get("territorios") or [])])


# --------------------------------------------------------------------------------------------- IA
def llamar_ia(sistema: str, usuario: str, max_tokens: int = 6000):
    ultimo = "sin clave de IA gratuita"
    for nombre, var, url, modelos in PROVEEDORES:
        key = (os.getenv(var) or "").strip()
        if not key:
            continue
        for modelo in modelos:
            body = {"model": modelo, "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                    "max_tokens": max_tokens, "temperature": 0.3}
            if modelo.startswith(("gemini", "openai/gpt-oss")):
                body["reasoning_effort"] = "low"
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    d = json.load(r)
                txt = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                if txt.strip():
                    return txt, f"{nombre} · {modelo}", None
            except urllib.error.HTTPError as e:
                ultimo = f"{nombre} {modelo} {e.code} {e.read().decode('utf-8', 'ignore')[:160]}"
                if e.code in (401, 403):
                    break
            except Exception as e:  # noqa: BLE001
                ultimo = f"{nombre} {modelo}: {e}"
    return None, None, ultimo


def json_de(txt):
    if not txt:
        return None
    t = re.sub(r"```(?:json)?", "", txt)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    for c in (t[i:j + 1], re.sub(r",\s*([\]}])", r"\1", t[i:j + 1])):
        try:
            o = json.JSONDecoder(strict=False).decode(c)
            if isinstance(o, dict):
                return o
        except Exception:  # noqa: BLE001
            pass
    return None


SISTEMA = """Eres redactor de calentamientoglobal.es, un observatorio de datos del clima en España. Escribes en español de España.
Te doy un titular de otro medio y los HECHOS que nuestro observatorio publica hoy. Cada hecho puede traer «detalle» (más
hechos de la misma pieza) y «territorios» (lo mismo, por provincias). Decide si hay una noticia propia que una el titular con
nuestros datos de España y, si la hay, escríbela LARGA Y COMPLETA: entre 600 y 900 palabras sumando todos los campos.
Reglas, sin excepción:
1. Solo puedes usar cifras, fechas, lugares y nombres que estén en los HECHOS (con su detalle y territorios) o en el titular.
   Nada de memoria ni de suposiciones. La longitud se consigue contando MÁS hechos, nunca con relleno ni repitiendo.
2. Del titular del medio solo sabes el titular (y, si viene, una descripción corta). En «lo_que_ha_pasado» resume en 2 o 3 frases
   PROPIAS qué cuenta el medio, atribuyéndoselo («según …», «cuenta …»). No inventes detalles del artículo. Nada de citas literales.
3. «claves»: 3 o 4 frases cortas, cada una con una cifra nuestra distinta.
4. «nuestros_datos»: 4 a 6 párrafos de 50 a 90 palabras que cuentan el hecho principal y su detalle, y lo ponen en relación con
   el titular sin exagerar: si el titular habla de Europa o del mundo y los hechos son de España, dilo así.
5. «contexto»: 2 o 3 párrafos con la comparación histórica, lo que queda por saber y por qué el dato puede cambiar, usando
   hechos de detalle que no hayas contado ya.
6. «territorios»: 2 o 3 párrafos con los datos por provincias o ciudades, nombrándolas. Si no hay hechos de territorios, lista vacía.
7. «preguntas»: 3 preguntas que haría un lector, cada una con respuesta de 1 a 3 frases sacada de los hechos.
8. Si los hechos no tienen relación real con el titular, responde usar=false. Es mejor no publicar que forzar.
9. Nada de opinión, adjetivos de alarma ni frases genéricas sobre el cambio climático. Frases claras, sin tecnicismos.
Responde SOLO con JSON:
{"usar": true|false, "motivo": "…", "hechos": ["h1","h3"], "titulo": "… (máx. 90 caracteres, con una cifra nuestra)",
 "entradilla": "1 o 2 frases con la cifra principal", "claves": ["…"], "lo_que_ha_pasado": "…", "nuestros_datos": ["párrafo", "…"],
 "contexto": ["párrafo", "…"], "territorios": ["párrafo", "…"], "preguntas": [{"p": "¿…?", "r": "…"}],
 "seo_titulo": "máx. 60 caracteres", "seo_descripcion": "máx. 155 caracteres",
 "seo_palabra_clave": "la búsqueda principal, 2 a 4 palabras en minúscula (p. ej. «año más cálido españa»)"}"""


NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _nums(t: str) -> set[str]:
    return {n.replace(".", "").replace(",", ".").rstrip(".") for n in NUM.findall(str(t or ""))}


def _lista(o: dict, k: str) -> list[str]:
    v = o.get(k)
    return [str(x) for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []


def _preguntas(o: dict) -> list[dict]:
    v = o.get("preguntas")
    return [x for x in v if isinstance(x, dict) and x.get("p") and x.get("r")][:4] if isinstance(v, list) else []


def texto_de(o: dict) -> str:
    """Todo lo que escribe la IA, para verificar cifras y contar palabras."""
    return " ".join([o.get("titulo") or "", o.get("entradilla") or "", o.get("lo_que_ha_pasado") or ""]
                    + _lista(o, "claves") + _lista(o, "nuestros_datos") + _lista(o, "contexto") + _lista(o, "territorios")
                    + [f"{x['p']} {x['r']}" for x in _preguntas(o)]
                    + [o.get("seo_titulo") or "", o.get("seo_descripcion") or "", o.get("seo_palabra_clave") or ""])


def verificar(o: dict, hechos_sel: list[dict], titular: str) -> list[str]:
    """Problemas encontrados (vacío = pasa)."""
    fallos = []
    if not o.get("titulo") or not o.get("nuestros_datos") or not o.get("lo_que_ha_pasado"):
        fallos.append("faltan campos")
    permitidos = set()
    for h in hechos_sel:
        permitidos |= _nums(todo_el_texto(h))
    permitidos |= _nums(titular)
    texto = texto_de(o)
    sobran = sorted(n for n in _nums(texto) if n not in permitidos)
    if sobran:
        fallos.append("cifras que no están en los hechos: " + ", ".join(sobran[:8]))
    if len(o.get("titulo") or "") > 110:
        fallos.append("título demasiado largo")
    return fallos


def redactar(cand: dict, hechos: list[dict]) -> tuple[dict | None, str]:
    it = cand["it"]
    rel = [h for h in hechos if set(h["temas"]) & set(cand["temas"])][:12]
    if not rel:
        return None, "sin hechos del tema"
    rel = ampliar(rel)
    titular = it.get("o") or it.get("t")

    def _para_ia(h):
        d = {"id": h["id"], "dice": h["dice"], "fuente": h["fuente"]}
        if h.get("detalle"):
            d["detalle"] = [x["dice"] for x in h["detalle"]]
        if h.get("territorios"):
            d["territorios"] = [f"{x['lugar']}: {x['dice']}" for x in h["territorios"]]
        return d

    usuario = json.dumps({"titular_del_medio": titular, "titular_en_espanol": it.get("t"), "medio": it.get("m"),
                          "lugar": it.get("lug"), "hechos": [_para_ia(h) for h in rel]}, ensure_ascii=False, indent=1)
    aviso, corta, fallos = "", None, []

    def _cerrar(o, sel, modelo):
        o["_hechos"] = sel
        o["_modelo"] = modelo
        o["_temas"] = list(cand.get("temas") or [])
        o["_palabras"] = len(texto_de(o).split())
        return o, "ok"

    for _ in range(3):
        txt, modelo, err = llamar_ia(SISTEMA, usuario + aviso)
        if not txt:
            if corta:
                break
            return None, f"IA: {err}"
        o = json_de(txt)
        if not o:
            aviso = "\n\nTu respuesta anterior no era JSON válido. Responde solo con el JSON."
            continue
        if not o.get("usar"):
            return None, "la IA no ve ángulo: " + str(o.get("motivo") or "")[:160]
        sel = [h for h in rel if h["id"] in set(o.get("hechos") or [])] or rel
        fallos = verificar(o, sel, f"{it.get('t')} {it.get('o') or ''} {datetime.now(MADRID):%d %Y}")
        material = sum(len(todo_el_texto(h).split()) for h in sel)
        palabras = len(texto_de(o).split())
        if not fallos and palabras < 380 and material > 420 and not corta:
            # hay material de sobra y ha quedado corta: se guarda por si acaso y se pide que la desarrolle
            corta = (o, sel, modelo)
            aviso = (f"\n\nTu respuesta anterior tenía solo {palabras} palabras. Desarróllala hasta 600-900 contando más hechos del "
                     "«detalle» y de «territorios», sin repetir ni inventar.")
            continue
        if not fallos:
            return _cerrar(o, sel, modelo)
        aviso = "\n\nTu respuesta anterior tenía estos problemas: " + "; ".join(fallos) + ". Corrígelos usando solo los HECHOS."
    if corta:   # la versión larga no pasó: vale la corta, que sí era correcta
        return _cerrar(*corta)
    return None, "no pasa la verificación: " + "; ".join(fallos)


# --------------------------------------------------------------------------------------------- HTML y WordPress
def esc(t):
    return html.escape(str(t or ""), quote=True)


# Maquetación (10-12): el mismo lenguaje que /heladas/ — tarjetas de esquinas redondas, cifra grande sobre azul noche,
# píldoras para los enlaces — llevado a una noticia. Todo con clases «cgn-» y sin JavaScript (en la web no se ejecuta).
# 10-12 (noche): el CSS NO va dentro de la entrada. WordPress quita las etiquetas <style> al guardar sin un usuario
# con permiso (es lo que hace el botón «Publicar» de Telegram) y el CSS quedaba a la vista como texto. Ahora vive en
# Apariencia › Personalizar › CSS adicional (bloque «Noticia con nuestros datos (cgn-)») y la entrada solo lleva clases.
TEMAS_CSS = ("calor", "lluvia", "agua", "mar")


def _tabla_html(t: dict) -> str:
    cab = "".join(f"<th>{esc(c)}</th>" for c in t["cabecera"])
    filas = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in f) + "</tr>" for f in t["filas"])
    pie = f"<figcaption>{esc(t['pie'])}</figcaption>" if t.get("pie") else ""
    return f'<figure class="cgn-tabla"><div><table><thead><tr>{cab}</tr></thead><tbody>{filas}</tbody></table></div>{pie}</figure>'


def _tema_de(o: dict) -> str:
    try:
        import imagen_noticia as IMG   # noqa: PLC0415
        return IMG.tema_de(o)
    except Exception:  # noqa: BLE001
        return next((t for t in ("mar", "agua", "lluvia", "calor") if t in (o.get("_temas") or [])), "calor")


def montar_html(o: dict, it: dict) -> str:
    medio = esc(it.get("m") or "el medio")
    url = esc(it.get("u"))
    tit_orig = esc(it.get("o") or it.get("t"))
    cabeza = _norm(f"{o.get('titulo') or ''} {o.get('entradilla') or ''}")

    def _peso(h):   # delante, el hecho del que habla el titular: su cifra, su tabla y su método mandan
        c = h.get("cifra") if isinstance(h.get("cifra"), dict) else {}
        return 0 if c.get("n") and _norm(str(c["n"])) in cabeza else 1

    hs = sorted(o["_hechos"], key=_peso)
    tema = _tema_de(o)
    partes = ["<!-- wp:html -->", f'<div class="cgn cgn--{tema if tema in TEMAS_CSS else "calor"}">']
    partes.append(f'<p class="cg-entradilla cgn-lead">{esc(o.get("entradilla"))}</p>')
    cif, vistas = [], set()
    for h in hs:   # las cifras grandes: la de cada hecho y las de su historia, sin repetir
        for c in [h.get("cifra")] + list(h.get("cifras") or []):
            if isinstance(c, dict) and c.get("n") and c.get("l") and c["n"] not in vistas and len(str(c["n"])) <= 14:
                vistas.add(c["n"])
                cif.append(c)
    if cif:
        partes.append('<div class="cgn-cifras">' + "".join(
            f'<div class="cgn-cifra"><b>{esc(c["n"])}</b><span>{esc(c["l"])}</span></div>' for c in cif[:3]) + "</div>")
    claves = _lista(o, "claves")
    if claves:
        partes.append("<h2>Las claves</h2>")
        partes.append('<div class="cgn-caja"><ul>' + "".join(f"<li>{esc(c)}</li>" for c in claves[:5]) + "</ul></div>")
    partes.append("<h2>Lo que ha pasado</h2>")
    partes.append(f'<div class="cgn-origen"><p>{esc(o.get("lo_que_ha_pasado"))}</p>'
                  f'<a class="cgn-boton" href="{url}" target="_blank" rel="noopener">Leer en {medio} ↗</a></div>')
    partes.append("<h2>Qué dicen nuestros datos</h2>")
    for par in _lista(o, "nuestros_datos"):
        partes.append(f"<p>{esc(par)}</p>")
    tabla = next((h["tabla"] for h in hs if h.get("tabla")), None)   # la tabla la monta el código con nuestro CSV
    if tabla:
        partes.append(f"<h2>{esc(tabla['titulo'])}</h2>")
        partes.append(_tabla_html(tabla))
    if _lista(o, "contexto"):
        partes.append("<h2>El dato en contexto</h2>")
        partes += [f"<p>{esc(par)}</p>" for par in _lista(o, "contexto")]
    if _lista(o, "territorios"):
        partes.append("<h2>Por territorios</h2>")
        partes += [f"<p>{esc(par)}</p>" for par in _lista(o, "territorios")]
        provs = []
        for h in hs:
            for t in h.get("territorios") or []:
                if t.get("slug") and t.get("lugar") and t["slug"] not in [x[0] for x in provs]:
                    provs.append((t["slug"], t["lugar"]))
        if provs:
            partes.append('<ul class="cgn-pildoras">' + "".join(
                f'<li><a href="{WEB}/cambio-climatico-en-{esc(sl)}/">{esc(n)}</a></li>' for sl, n in provs[:8]) + "</ul>")
    partes.append("<h2>Cómo lo hemos calculado</h2>")
    met = ['<div class="cgn-metodo">']
    for m in list(dict.fromkeys(h.get("metodo") for h in hs if h.get("metodo")))[:1]:   # solo el del hecho principal
        met.append(f"<p>{esc(m)}</p>")
    fuentes = sorted({h["fuente"] for h in hs})
    met.append("<h3>Fuentes</h3><ul>" + "".join(f"<li>{esc(f)}</li>" for f in fuentes) + "</ul>")
    limites = list(dict.fromkeys(x for h in hs for x in (h.get("limites") or [])))
    if limites:
        met.append("<h3>Los límites del dato</h3><ul>" + "".join(f"<li>{esc(x)}</li>" for x in limites[:6]) + "</ul>")
    partes.append("".join(met) + "</div>")
    if _preguntas(o):
        partes.append("<h2>Preguntas y respuestas</h2>")
        for n, x in enumerate(_preguntas(o)):
            partes.append(f'<details class="cgn-faq"{" open" if n == 0 else ""}><summary>{esc(x["p"])}</summary><p>{esc(x["r"])}</p></details>')
    enl = []
    for h in hs:
        for e in (h.get("pagina"), h.get("enlace")):
            if e and e.startswith(WEB) and e not in enl:
                enl.append(e)
    if enl:
        partes.append("<h2>Más datos</h2>")
        partes.append('<ul class="cgn-pildoras">' + "".join(
            f'<li><a href="{esc(e)}">{esc(_rotulo_enlace(e))}</a></li>' for e in enl[:5]) + "</ul>")
    partes.append(f'<p class="cgn-nota">Noticia original: «{tit_orig}», <a href="{url}" target="_blank" rel="noopener">{medio}</a>. '
                  "Cifras del observatorio de calentamientoglobal.es; dato del día de su publicación.</p>")
    partes += ["</div>", "<!-- /wp:html -->"]
    return "\n".join(partes)


def _rotulo_enlace(e: str) -> str:
    """«/embalses-espana/» → «Embalses España»."""
    t = e.replace(WEB, "").strip("/").split("/")[-1].replace("-", " ").strip()
    for sin, con in (("climatico", "climático"), ("espana", "España"), ("sequia", "sequía"), ("prevision", "previsión")):
        t = re.sub(rf"\b{sin}\b", con, t)
    return (t[:1].upper() + t[1:]) if t else "Portada"


def _wp(metodo, ruta, datos=None, base="/wp-json/wp/v2/"):
    user, pwd = os.getenv("WP_USER", "").strip(), os.getenv("WP_APP_PASSWORD", "").strip()
    tok = base64.b64encode(f"{user}:{pwd}".encode()).decode()
    req = urllib.request.Request(WEB + base + ruta, method=metodo,
                                 data=json.dumps(datos).encode() if datos is not None else None,
                                 headers={"Authorization": "Basic " + tok, "Content-Type": "application/json",
                                          "User-Agent": "calentamientoglobal-sala/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def subir_imagen(o: dict) -> dict | None:
    """10-12: genera la imagen destacada y la sube a la biblioteca de medios. Si algo falla, la noticia sale sin imagen."""
    try:
        import imagen_noticia as IMG   # noqa: PLC0415  (Pillow viene con matplotlib en el workflow)
    except Exception as e:  # noqa: BLE001
        print(f"imagen: {e}", file=sys.stderr)
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", _norm(o.get("seo_palabra_clave") or o.get("titulo") or "noticia")).strip("-")[:60] or "noticia"
    ruta = RAIZ / "estado" / "tmp" / f"{slug}.jpg"
    try:
        IMG.generar(o, ruta)
        user, pwd = os.getenv("WP_USER", "").strip(), os.getenv("WP_APP_PASSWORD", "").strip()
        tok = base64.b64encode(f"{user}:{pwd}".encode()).decode()
        req = urllib.request.Request(WEB + "/wp-json/wp/v2/media", method="POST", data=ruta.read_bytes(),
                                     headers={"Authorization": "Basic " + tok, "Content-Type": "image/jpeg",
                                              "Content-Disposition": f'attachment; filename="{slug}.jpg"',
                                              "User-Agent": "calentamientoglobal-sala/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            m = json.load(r)
        alt = IMG.texto_alt(o)
        try:
            _wp("POST", f"media/{m['id']}", {"alt_text": alt, "title": o.get("titulo") or slug, "caption": ""})
        except Exception:  # noqa: BLE001
            pass
        return {"id": m["id"], "url": m.get("source_url")}
    except Exception as e:  # noqa: BLE001
        print(f"imagen: {e}", file=sys.stderr)
        return None
    finally:
        try:
            ruta.unlink()
        except OSError:
            pass


# 02-01-2027: la dirección de la entrada se fija aquí, limpia. WordPress la sacaba del título y un «CO₂» la
# dejaba con «%e2%82%82» dentro. Solo letras sin acento, números y guiones; subíndices y superíndices, a cifra normal.
def slug_limpio(titulo: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(titulo or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:120].strip("-")


def crear_borrador(o: dict, it: dict) -> dict:
    cat = []
    try:   # «_categoria» y «_html»: los ponen las noticias escritas desde la fuente original (noticia_de_fuente.py)
        cs = _wp("GET", f"categories?slug={o.get('_categoria') or CATEGORIA_SLUG}")   # admite varios slugs separados por comas
        if cs:
            cat = [c["id"] for c in cs]
    except Exception:  # noqa: BLE001
        pass
    clave = secrets.token_hex(24)
    img = subir_imagen(o)
    datos = {"status": "draft", "slug": slug_limpio(o["titulo"]), "title": o["titulo"], "content": o.get("_html") or montar_html(o, it),
             "excerpt": f'{o.get("seo_descripcion") or ""}', "categories": cat,
             "meta": {"rank_math_title": o.get("seo_titulo") or "", "rank_math_description": o.get("seo_descripcion") or "",
                      "rank_math_focus_keyword": o.get("seo_palabra_clave") or "",
                      "cg_ncd_huella": hashlib.sha256(clave.encode()).hexdigest(), "cg_ncd_origen": str(it.get("u") or "")[:500]}}
    if img:
        datos["featured_media"] = img["id"]
    try:
        r = _wp("POST", "posts", datos)
    except urllib.error.HTTPError as e:
        if e.code == 400:   # alguna meta no admitida por la API: solo la del plugin
            datos["meta"] = {k: v for k, v in datos["meta"].items() if k.startswith("cg_ncd_")}
            try:
                r = _wp("POST", "posts", datos)
            except urllib.error.HTTPError:
                datos.pop("meta", None)
                r = _wp("POST", "posts", datos)
        else:
            raise
    pid = r.get("id")
    # ¿Guardó WordPress la huella? Solo si el plugin cg-noticia-publicar está activo.
    con_botones = bool(((r.get("meta") or {}).get("cg_ncd_huella")))
    b = {"id": pid, "editar": f"{WEB}/wp-admin/post.php?post={pid}&action=edit", "imagen": (img or {}).get("url"),
         "metas_seo": (r.get("meta") or {}).get("rank_math_title") is not None}
    # 24-12: la API de entradas no guarda las metas de Rank Math (el plugin instalado, cg-noticia-publicar 1.1.0, no las
    # abre; ningún borrador las llevaba). Se guardan por la ruta propia de Rank Math, que no necesita nada instalado.
    seo = {"rank_math_title": o.get("seo_titulo") or "", "rank_math_description": o.get("seo_descripcion") or "",
           "rank_math_focus_keyword": o.get("seo_palabra_clave") or ""}
    seo = {k: v for k, v in seo.items() if v}
    if pid and seo and not b["metas_seo"]:
        try:
            _wp("POST", "updateMeta", {"objectType": "post", "objectID": pid, "meta": seo}, base="/wp-json/rankmath/v1/")
            b["metas_seo"] = "rank math"
        except Exception as e:  # noqa: BLE001
            print(f"metas SEO de la entrada {pid}: {e}", file=sys.stderr)
    if img:
        try:   # la imagen queda unida a la entrada (aparece en «Subido a esta entrada»)
            _wp("POST", f"media/{img['id']}", {"post": pid})
        except Exception:  # noqa: BLE001
            pass
    if con_botones:
        b["publicar"] = f"{WEB}/wp-json/cg-noticia/v1/publicar?p={pid}&t={clave}"
        b["descartar"] = f"{WEB}/wp-json/cg-noticia/v1/descartar?p={pid}&t={clave}"
    try:
        b["telegram"] = avisar_telegram(o, it, b)
    except Exception as e:  # noqa: BLE001
        b["telegram"] = f"error: {e}"
    return b


def avisar_publicadas(est: dict) -> list[int]:
    """10-12: si un borrador nuestro ya está publicado (por el botón o desde el escritorio), manda su enlace a Telegram.
    Una sola vez por entrada (queda en el estado como «avisada»). Si WordPress ya lo avisó al instante (plugin con el bot
    puesto a mano), la entrada trae la meta cg_ncd_avisada y aquí no se repite."""
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not tok or not chat:
        return []
    hechas = []
    for dia in est.get("dias", {}).values():
        for b in dia.get("borradores", []) + dia.get("manuales", []):   # 21-12: también las escritas en el chat
            pid = b.get("post")
            if not pid or b.get("avisada"):
                continue
            try:
                p = _wp("GET", f"posts/{int(pid)}?context=edit&_fields=status,link,title,meta")
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    b["avisada"] = "borrada"
                continue
            if p.get("status") == "trash":
                b["avisada"] = "descartada"
                continue
            if p.get("status") != "publish":
                continue
            if (p.get("meta") or {}).get("cg_ncd_avisada"):
                b["avisada"] = "wordpress"
                continue
            url = p.get("link") or ""
            if not url or url.rstrip("/") == WEB:
                continue   # sin dirección propia todavía: no se manda un enlace a la portada
            titulo = html.unescape(((p.get("title") or {}).get("raw") or (p.get("title") or {}).get("rendered") or b.get("titulo") or ""))
            datos = {"chat_id": chat, "parse_mode": "HTML",
                     "text": f"✅ <b>Publicada</b>\n{html.escape(titulo, quote=False)}\n\n{html.escape(url)}",
                     "reply_markup": {"inline_keyboard": [[{"text": "🔗 Ver la noticia", "url": url},
                                                            {"text": "✏️ Editar", "url": f"{WEB}/wp-admin/post.php?post={int(pid)}&action=edit"}]]}}
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=json.dumps(datos).encode(),
                                         method="POST", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                json.load(r)
            b["avisada"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            hechas.append(int(pid))
    return hechas


def texto_telegram(o: dict, it: dict) -> list[str]:
    """El borrador entero en el HTML que admite Telegram, partido en trozos de menos de 4.000 caracteres."""
    e = lambda t: html.escape(str(t or ""), quote=False)  # noqa: E731
    bloques = [f"📰 <b>Borrador para revisar</b> · La noticia, con nuestros datos",
               f"<b>{e(o['titulo'])}</b>", f"<i>{e(o.get('entradilla'))}</i>",
               "<b>Lo que ha pasado</b>\n" + e(o.get("lo_que_ha_pasado")) + f' (<a href="{html.escape(str(it.get("u") or ""))}">{e(it.get("m"))}</a>)',
               "<b>Qué dicen nuestros datos</b>\n" + "\n\n".join(e(x) for x in _lista(o, "nuestros_datos"))]
    if _lista(o, "claves"):
        bloques.insert(3, "<b>Las claves</b>\n" + "\n".join("• " + e(x) for x in _lista(o, "claves")))
    for tit, k in (("El dato en contexto", "contexto"), ("Por territorios", "territorios")):
        for n, par in enumerate(_lista(o, k)):   # un bloque por párrafo: así ninguno pasa del tope de Telegram
            bloques.append((f"<b>{tit}</b>\n" if n == 0 else "") + e(par))
    for n, x in enumerate(_preguntas(o)):
        bloques.append(("<b>Preguntas y respuestas</b>\n" if n == 0 else "") + f"<i>{e(x['p'])}</i>\n{e(x['r'])}")
    tabla = next((h["tabla"] for h in o.get("_hechos") or [] if h.get("tabla")), None)
    if tabla:
        bloques.append(f"📊 Lleva tabla: «{e(tabla['titulo'])}» ({len(tabla['filas'])} filas).")
    if o.get("_palabras"):
        bloques.append(f"📝 {o['_palabras']} palabras de texto, sin contar la tabla.")
    cif = [h for h in o.get("_hechos") or [] if isinstance(h.get("cifra"), dict) and h["cifra"].get("n")]
    if cif:
        bloques.append("\n".join(f"• <b>{e(h['cifra']['n'])}</b> {e(h['cifra'].get('l'))}" for h in cif[:4]))
    bloques.append("<b>Fuentes</b>\n" + "\n".join("• " + e(f) for f in sorted({h["fuente"] for h in o.get("_hechos") or []})))
    bloques.append(f"<b>SEO</b>\nTítulo: {e(o.get('seo_titulo'))}\nDescripción: {e(o.get('seo_descripcion'))}"
                   f"\nPalabra clave: {e(o.get('seo_palabra_clave'))}")
    if o.get("_telegram"):   # la noticia trae ya sus bloques (noticia_de_fuente.py)
        bloques = list(o["_telegram"])
    finos = []
    for b in bloques:   # un bloque demasiado largo se parte por párrafos
        if len(b) <= 3600:
            finos.append(b)
        else:
            finos += [x for x in b.split("\n\n") if x.strip()]
    trozos, cur = [], ""
    for b in finos:
        if len(cur) + len(b) + 2 > 3900 and cur:
            trozos.append(cur)
            cur = ""
        cur = (cur + "\n\n" + b) if cur else b
    trozos.append(cur)
    return trozos


def _tg_abrir(req, timeout=30, intentos=3):
    """22-12: Telegram cortó la conexión una vez («Connection reset by peer») y el borrador se quedó sin aviso. Se reintenta."""
    for n in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError:
            raise
        except Exception:  # noqa: BLE001
            if n == intentos - 1:
                raise
            time.sleep(4 * (n + 1))


def avisar_telegram(o: dict, it: dict, b: dict) -> str:
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not tok or not chat:
        return "sin Telegram"
    botones = []
    if b.get("publicar"):
        botones.append({"text": "✅ Publicar", "url": b["publicar"]})
    botones.append({"text": "✏️ Editar", "url": b["editar"]})
    if b.get("descartar"):
        botones.append({"text": "🗑 Descartar", "url": b["descartar"]})
    trozos = texto_telegram(o, it)
    if b.get("imagen"):   # 10-12: primero la imagen destacada, para verla tal cual
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", method="POST",
                                         data=json.dumps({"chat_id": chat, "photo": b["imagen"]}).encode(),
                                         headers={"Content-Type": "application/json"})
            _tg_abrir(req, 60)
        except Exception as ex:  # noqa: BLE001
            print(f"foto a Telegram: {ex}", file=sys.stderr)
    for i, t in enumerate(trozos):
        datos = {"chat_id": chat, "text": t, "parse_mode": "HTML", "disable_web_page_preview": True}
        if i == len(trozos) - 1:
            datos["reply_markup"] = {"inline_keyboard": [botones]}
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=json.dumps(datos).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        _tg_abrir(req)
    return "enviado" + ("" if b.get("publicar") else " (sin botón de publicar: falta el plugin cg-noticia-publicar)")


# --------------------------------------------------------------------------------------------- pasada
def leer(p: Path, defecto):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return defecto


def pasada(raiz: Path = RAIZ, ahora: datetime | None = None, simular: bool = False, ia=None, publicar=None,
           prueba: bool = False) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.astimezone(MADRID).date().isoformat()
    ruta_est = raiz / "docs" / "prensa" / "noticias" / "con_datos.json"
    est = leer(ruta_est, {})
    est.setdefault("vistos", {})
    est.setdefault("dias", {})
    dia = est["dias"].setdefault(hoy, {"borradores": [], "ia": 0, "descartes": []})
    # poda: 10 días
    lim = (ahora.astimezone(MADRID).date() - timedelta(days=10)).isoformat()
    est["dias"] = {k: v for k, v in est["dias"].items() if k >= lim}
    est["vistos"] = {k: v for k, v in est["vistos"].items() if v >= lim}
    dia = est["dias"][hoy]
    res = {"fecha": hoy, "creados": [], "descartes": [], "motivo": None, "avisadas": []}
    if not simular and not prueba and os.getenv("WP_USER") and os.getenv("WP_APP_PASSWORD"):
        try:
            res["avisadas"] = avisar_publicadas(est)
        except Exception as e:  # noqa: BLE001
            print(f"aviso de publicadas: {e}", file=sys.stderr)
        if res["avisadas"]:   # se guarda ya: así una salida temprana no hace que el aviso se repita
            ruta_est.parent.mkdir(parents=True, exist_ok=True)
            ruta_est.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    if len(dia["borradores"]) >= MAX_DIA and not prueba:
        res["motivo"] = "ya hay dos borradores hoy"
        return res
    items = (leer(raiz / "estado" / "clima_directo.json", {}) or {}).get("items") or []
    hechos = hechos_de_portada(leer(raiz / "docs" / "prensa" / "portada.json", {}) or {})
    if not items or not hechos:
        res["motivo"] = "sin titulares o sin hechos"
        return res
    cands = candidatos(items, hechos, ahora, set() if prueba else set(est["vistos"]))
    hay_wp = bool(os.getenv("WP_USER") and os.getenv("WP_APP_PASSWORD")) and not simular
    ia = ia or redactar
    publicar = publicar or crear_borrador
    llamadas = 0
    for c in cands:
        if prueba:
            if res["creados"] or llamadas >= MAX_IA_PASADA:
                break
        elif len(dia["borradores"]) >= MAX_DIA or llamadas >= MAX_IA_PASADA or dia["ia"] >= MAX_IA_DIA:
            break
        it = c["it"]
        llamadas += 1
        dia["ia"] += 1
        o, motivo = ia(c, hechos)
        if not prueba:
            est["vistos"][it["id"]] = hoy
        if o and prueba:
            o["titulo"] = "PRUEBA · " + o["titulo"]
        if not o:
            d = {"titular": it.get("t"), "motivo": motivo}
            dia["descartes"].append(d)
            res["descartes"].append(d)
            continue
        if hay_wp or publicar is not crear_borrador:
            try:
                b = publicar(o, it)
            except Exception as e:  # noqa: BLE001
                d = {"titular": it.get("t"), "motivo": f"WordPress: {e}"}
                dia["descartes"].append(d)
                res["descartes"].append(d)
                continue
        else:
            b = {"id": None, "editar": None, "simulado": True, "html": montar_html(o, it)}
        reg = {"titular_medio": it.get("o") or it.get("t"), "medio": it.get("m"), "url": it.get("u"), "titulo": o["titulo"],
               "post": b.get("id"), "editar": b.get("editar"), "telegram": b.get("telegram"), "modelo": o.get("_modelo"),
               "hora": ahora.strftime("%H:%M UTC")}
        dia["borradores"].append(reg)
        res["creados"].append({**reg, **({"html": b["html"]} if b.get("simulado") else {})})
    if prueba and not res["creados"]:
        # 9-12: en la prueba, si ningún titular real encaja, uno de ejemplo hecho con nuestro propio dato (marcado como
        # prueba), para ver el mensaje completo con sus botones. Nunca en una pasada normal.
        h = next((x for x in hechos if x.get("cifra") and x["temas"]), None)
        if h:
            it = {"id": "prueba", "t": h["dice"][:140], "o": None, "u": h.get("enlace") or WEB + "/prensa/",
                  "m": "calentamientoglobal.es (titular de ejemplo para la prueba)", "lang": "es", "s": 5}
            c = {"it": it, "temas": h["temas"], "espana": True, "puntos": 9, "fecha": ahora}
            o, motivo = ia(c, hechos)
            if o:
                o["titulo"] = "PRUEBA · " + o["titulo"]
                try:
                    b = publicar(o, it) if (hay_wp or publicar is not crear_borrador) else {"id": None, "simulado": True}
                    res["creados"].append({"titular_medio": it["t"], "medio": it["m"], "url": it["u"], "titulo": o["titulo"],
                                           "post": b.get("id"), "editar": b.get("editar"), "telegram": b.get("telegram")})
                except Exception as e:  # noqa: BLE001
                    res["descartes"].append({"titular": it["t"], "motivo": f"WordPress: {e}"})
            else:
                res["descartes"].append({"titular": it["t"], "motivo": motivo})
    if not cands:
        res["motivo"] = "ningún titular de las últimas 30 horas tiene ángulo con los datos de hoy"
    est["actualizado"] = ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
    if not simular and not prueba:
        ruta_est.parent.mkdir(parents=True, exist_ok=True)
        ruta_est.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="no crea nada en WordPress ni guarda estado")
    ap.add_argument("--prueba", action="store_true", help="un borrador «PRUEBA · …» con Telegram, sin tope ni estado")
    ap.add_argument("--solo-avisos", action="store_true",
                    help="17-12: no genera noticias; solo avisa en Telegram de las que ya se publicaron")
    a = ap.parse_args()
    if a.solo_avisos:
        # 17-12-2026, decisión de David: fuera las noticias repetidas de embalses y «año más cálido» (y las de fuente
        # original, que sustituye primicias.py). Solo se sigue avisando de los borradores antiguos que se publiquen.
        if os.getenv("WP_USER") and os.getenv("WP_APP_PASSWORD"):
            for nombre in ("con_datos.json", "de_fuente.json"):
                ruta = RAIZ / "docs" / "prensa" / "noticias" / nombre
                est = leer(ruta, {})
                try:
                    hechas = avisar_publicadas(est)
                except Exception as e:  # noqa: BLE001
                    print(f"aviso de publicadas ({nombre}): {e}", file=sys.stderr)
                    continue
                if hechas:
                    ruta.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
                    print(f"{nombre}: enlaces enviados a Telegram de {hechas}")
        print("Noticias de embalses y año más cálido desactivadas (17-12); las primicias salen de primicias.py.")
        sys.exit(0)
    r = pasada(simular=a.simular, prueba=a.prueba)
    for x in r["creados"]:
        print(f"BORRADOR: {x['titulo']}  ←  {x['medio']}: {x['titular_medio']}  {x.get('editar') or '(simulado)'}")
    for x in r["descartes"]:
        print(f"descartado: {x['titular']}  ({x['motivo']})")
    for x in r.get("avisadas") or []:
        print(f"publicada, enlace enviado a Telegram: entrada {x}")
    if r.get("motivo"):
        print(r["motivo"])
    if not a.prueba:   # 10-12: después, las noticias de fauna y del mundo escritas desde la fuente original (1 al día)
        try:
            import noticia_de_fuente as NF   # noqa: PLC0415
            rf = NF.pasada(simular=a.simular)
            for x in rf["creados"]:
                print(f"BORRADOR ({x['tipo']}): {x['titulo']}  ←  {x['fuente_original']}  {x.get('editar') or '(simulado)'}")
            for x in rf["descartes"]:
                print(f"descartado (fuente original): {x['titular']}  ({x['motivo']})")
            if rf.get("motivo"):
                print(rf["motivo"])
        except Exception as e:  # noqa: BLE001
            print(f"noticias desde la fuente original: {e}", file=sys.stderr)
    if a.prueba and not r["creados"]:   # en la prueba siempre llega algo a Telegram, aunque sea el porqué
        tok, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
        if tok and chat:
            lineas = [f"• {html.escape(str(x['titular']))}: {html.escape(str(x['motivo']))[:200]}" for x in r["descartes"]]
            txt = "🧪 <b>Prueba de «La noticia, con nuestros datos»</b>: hoy no sale ningún borrador.\n\n" + (
                "\n".join(lineas) if lineas else html.escape(r.get("motivo") or "sin candidatos"))
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", method="POST",
                                         data=json.dumps({"chat_id": chat, "text": txt[:3900], "parse_mode": "HTML"}).encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=30).read()
