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

    def add(i, texto, fuente, enlace, cifra=None):
        texto = re.sub(r"\s+", " ", str(texto or "")).strip()
        if len(texto) < 25:
            return
        out.append({"id": f"h{len(out) + 1}", "origen": i, "dice": texto, "fuente": (fuente or "").strip() or "calentamientoglobal.es",
                    "enlace": _abs(enlace), "cifra": cifra, "temas": sorted(temas_de(texto))})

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
            add(k, (d.get("titular") or "") + ". " + (d.get("entradilla") or ""), d.get("fuente"), d.get("enlace"))
    for d in (p.get("mas_historias") or [])[:6]:
        if isinstance(d, dict):
            add("mas:" + str(d.get("id")), (d.get("titular") or "") + ". " + (d.get("entradilla") or ""), d.get("fuente"), d.get("enlace"))
    for c in ((p.get("carreras") or {}).get("piezas") or [])[:6]:
        add("carrera:" + str(c.get("id")), (c.get("titulo") or "") + ". " + (c.get("frase") or ""), c.get("fuente") or "AEMET, series diarias", c.get("enlace"))
    hs = p.get("historia_semana")
    if isinstance(hs, dict):
        add("semana", (hs.get("titular") or "") + ". " + (hs.get("entradilla") or ""), hs.get("fuente"), hs.get("enlace"),
            ((hs.get("cifras") or [None])[0]))
    # sin repetidos (la misma frase llega por dos caminos)
    vistos, unicos = set(), []
    for h in out:
        k = _norm(h["dice"])[:90]
        if k not in vistos:
            vistos.add(k)
            unicos.append(h)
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


# --------------------------------------------------------------------------------------------- IA
def llamar_ia(sistema: str, usuario: str, max_tokens: int = 3000):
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
Te doy un titular de otro medio y los HECHOS que nuestro observatorio publica hoy. Decide si hay una noticia propia que una el
titular con nuestros datos de España, y si la hay, escríbela. Reglas, sin excepción:
1. Solo puedes usar cifras, fechas, lugares y nombres que estén en los HECHOS o en el titular. Nada de memoria ni de suposiciones.
2. Del titular del medio solo sabes el titular (y, si viene, una descripción corta). En «lo_que_ha_pasado» resume en 1 o 2 frases
   PROPIAS qué cuenta el medio, atribuyéndoselo («según …», «cuenta …»). No inventes detalles del artículo. Nada de citas literales.
3. «nuestros_datos» son 2 a 4 párrafos cortos que cuentan los HECHOS elegidos y los ponen en relación con el titular, sin
   exagerar: si el titular habla de Europa o del mundo y los hechos son de España, dilo así («en España, los datos de…»).
4. Si los hechos no tienen relación real con el titular, responde usar=false. Es mejor no publicar que forzar.
5. Nada de opinión, adjetivos de alarma ni frases genéricas sobre el cambio climático.
Responde SOLO con JSON:
{"usar": true|false, "motivo": "…", "hechos": ["h1","h3"], "titulo": "… (máx. 90 caracteres, con una cifra nuestra)",
 "entradilla": "1 o 2 frases con la cifra principal", "lo_que_ha_pasado": "…", "nuestros_datos": ["párrafo", "párrafo"],
 "seo_titulo": "máx. 60 caracteres", "seo_descripcion": "máx. 155 caracteres",
 "seo_palabra_clave": "la búsqueda principal, 2 a 4 palabras en minúscula (p. ej. «año más cálido españa»)"}"""


NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _nums(t: str) -> set[str]:
    return {n.replace(".", "").replace(",", ".").rstrip(".") for n in NUM.findall(str(t or ""))}


def verificar(o: dict, hechos_sel: list[dict], titular: str) -> list[str]:
    """Problemas encontrados (vacío = pasa)."""
    fallos = []
    if not o.get("titulo") or not o.get("nuestros_datos") or not o.get("lo_que_ha_pasado"):
        fallos.append("faltan campos")
    permitidos = set()
    for h in hechos_sel:
        permitidos |= _nums(h["dice"]) | _nums(json.dumps(h.get("cifra") or {}, ensure_ascii=False))
    permitidos |= _nums(titular)
    texto = " ".join([o.get("titulo") or "", o.get("entradilla") or "", o.get("lo_que_ha_pasado") or "",
                      " ".join(o.get("nuestros_datos") or []), o.get("seo_titulo") or "", o.get("seo_descripcion") or "",
                      o.get("seo_palabra_clave") or ""])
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
    titular = it.get("o") or it.get("t")
    usuario = json.dumps({"titular_del_medio": titular, "titular_en_espanol": it.get("t"), "medio": it.get("m"),
                          "lugar": it.get("lug"), "hechos": [{"id": h["id"], "dice": h["dice"], "fuente": h["fuente"]} for h in rel]},
                         ensure_ascii=False, indent=1)
    aviso = ""
    for _ in range(2):
        txt, modelo, err = llamar_ia(SISTEMA, usuario + aviso)
        if not txt:
            return None, f"IA: {err}"
        o = json_de(txt)
        if not o:
            aviso = "\n\nTu respuesta anterior no era JSON válido. Responde solo con el JSON."
            continue
        if not o.get("usar"):
            return None, "la IA no ve ángulo: " + str(o.get("motivo") or "")[:160]
        sel = [h for h in rel if h["id"] in set(o.get("hechos") or [])] or rel
        fallos = verificar(o, sel, f"{it.get('t')} {it.get('o') or ''}")
        if not fallos:
            o["_hechos"] = sel
            o["_modelo"] = modelo
            o["_temas"] = list(cand.get("temas") or [])
            return o, "ok"
        aviso = "\n\nTu respuesta anterior tenía estos problemas: " + "; ".join(fallos) + ". Corrígelos usando solo los HECHOS."
    return None, "no pasa la verificación: " + "; ".join(fallos)


# --------------------------------------------------------------------------------------------- HTML y WordPress
def esc(t):
    return html.escape(str(t or ""), quote=True)


def montar_html(o: dict, it: dict) -> str:
    medio = esc(it.get("m") or "el medio")
    url = esc(it.get("u"))
    tit_orig = esc(it.get("o") or it.get("t"))
    partes = [f'<p class="cg-entradilla"><strong>{esc(o.get("entradilla"))}</strong></p>']
    partes.append("<h2>Lo que ha pasado</h2>")
    partes.append(f'<p>{esc(o.get("lo_que_ha_pasado"))} (<a href="{url}" target="_blank" rel="noopener">{medio}</a>).</p>')
    partes.append("<h2>Qué dicen nuestros datos</h2>")
    for par in o.get("nuestros_datos") or []:
        partes.append(f"<p>{esc(par)}</p>")
    cif, vistas = [], set()
    for h in o["_hechos"]:   # 10-12: sin cifras repetidas ni viñetas sin texto
        c = h.get("cifra") if isinstance(h.get("cifra"), dict) else {}
        if c.get("n") and c.get("l") and c["n"] not in vistas:
            vistas.add(c["n"])
            cif.append(c)
    if cif:
        partes.append("<ul>" + "".join(f'<li><strong>{esc(c["n"])}</strong> · {esc(c["l"])}</li>' for c in cif[:4]) + "</ul>")
    enl = []
    for h in o["_hechos"]:
        if h.get("enlace") and h["enlace"].startswith(WEB) and h["enlace"] not in enl:
            enl.append(h["enlace"])
    if enl:
        partes.append("<p>Más datos: " + " · ".join(f'<a href="{esc(e)}">{esc(e.replace(WEB, "").strip("/") or "inicio")}</a>' for e in enl[:4]) + "</p>")
    partes.append("<h2>Cómo lo hemos calculado</h2>")
    fuentes = sorted({h["fuente"] for h in o["_hechos"]})
    partes.append("<ul>" + "".join(f"<li>{esc(f)}</li>" for f in fuentes) + "</ul>")
    partes.append(f'<p><small>Noticia original: «{tit_orig}», <a href="{url}" target="_blank" rel="noopener">{medio}</a>. '
                  "Cifras del observatorio de calentamientoglobal.es; dato del día de su publicación.</small></p>")
    return "\n".join(partes)


def _wp(metodo, ruta, datos=None):
    user, pwd = os.getenv("WP_USER", "").strip(), os.getenv("WP_APP_PASSWORD", "").strip()
    tok = base64.b64encode(f"{user}:{pwd}".encode()).decode()
    req = urllib.request.Request(WEB + "/wp-json/wp/v2/" + ruta, method=metodo,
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


def crear_borrador(o: dict, it: dict) -> dict:
    cat = []
    try:
        cs = _wp("GET", f"categories?slug={CATEGORIA_SLUG}")
        if cs:
            cat = [cs[0]["id"]]
    except Exception:  # noqa: BLE001
        pass
    clave = secrets.token_hex(24)
    img = subir_imagen(o)
    datos = {"status": "draft", "title": o["titulo"], "content": montar_html(o, it),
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
        for b in dia.get("borradores", []):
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
               "<b>Qué dicen nuestros datos</b>\n" + "\n\n".join(e(x) for x in (o.get("nuestros_datos") or []))]
    cif = [h for h in o.get("_hechos") or [] if isinstance(h.get("cifra"), dict) and h["cifra"].get("n")]
    if cif:
        bloques.append("\n".join(f"• <b>{e(h['cifra']['n'])}</b> {e(h['cifra'].get('l'))}" for h in cif[:4]))
    bloques.append("<b>Fuentes</b>\n" + "\n".join("• " + e(f) for f in sorted({h["fuente"] for h in o.get("_hechos") or []})))
    bloques.append(f"<b>SEO</b>\nTítulo: {e(o.get('seo_titulo'))}\nDescripción: {e(o.get('seo_descripcion'))}"
                   f"\nPalabra clave: {e(o.get('seo_palabra_clave'))}")
    trozos, cur = [], ""
    for b in bloques:
        if len(cur) + len(b) + 2 > 3900 and cur:
            trozos.append(cur)
            cur = ""
        cur = (cur + "\n\n" + b) if cur else b
    trozos.append(cur)
    return trozos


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
            with urllib.request.urlopen(req, timeout=60) as r:
                json.load(r)
        except Exception as ex:  # noqa: BLE001
            print(f"foto a Telegram: {ex}", file=sys.stderr)
    for i, t in enumerate(trozos):
        datos = {"chat_id": chat, "text": t, "parse_mode": "HTML", "disable_web_page_preview": True}
        if i == len(trozos) - 1:
            datos["reply_markup"] = {"inline_keyboard": [botones]}
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=json.dumps(datos).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            json.load(r)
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
    a = ap.parse_args()
    r = pasada(simular=a.simular, prueba=a.prueba)
    for x in r["creados"]:
        print(f"BORRADOR: {x['titulo']}  ←  {x['medio']}: {x['titular_medio']}  {x.get('editar') or '(simulado)'}")
    for x in r["descartes"]:
        print(f"descartado: {x['titular']}  ({x['motivo']})")
    for x in r.get("avisadas") or []:
        print(f"publicada, enlace enviado a Telegram: entrada {x}")
    if r.get("motivo"):
        print(r["motivo"])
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
