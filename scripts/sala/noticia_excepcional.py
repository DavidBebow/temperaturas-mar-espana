#!/usr/bin/env python3
"""La noticia de la sala de prensa: lo «Excepcional» de nuestros datos, como noticia (23-12-2026).

Lo que planteó David (23-12): el motor de primicias trae noticias del mundo que todavía no ha publicado nadie en España,
pero con noticias ajenas es difícil arrancar desde España. Donde nadie puede adelantarnos es en lo que sale de nuestros
propios datos. La sala de prensa ya marca cada día qué pieza es «Excepcional» (cumple los cinco criterios de la mesa),
pero se queda en /prensa/ y no entra en la sección de noticias.

Esta pieza va APARTE del motor de primicias (primicias.py no se toca): solo mira docs/prensa/portada.json y, cuando una
pieza lleva el sello «Excepcional» y no se ha contado ya, la convierte en un borrador de noticia con el mismo camino de
siempre: redacción con Claude Opus (nuestro dato + una segunda fuente leída), verificación de cifras por código,
maquetación, imagen, metas SEO, borrador en WordPress y Telegram con el botón de publicar.

Para no volver a las noticias repetidas que David quitó el 17-12:
  - solo el sello «Excepcional» (nunca «Dato del día» ni «En seguimiento»);
  - una al día como mucho;
  - la misma historia (mismo indicador y mismo lugar) no vuelve a salir en 7 días, aunque cambie la fecha o la cifra;
  - los avisos de AEMET y las emergencias no entran: esos los tiene cualquier medio;
  - el dato tiene que ser de los últimos 4 días.

Gasto: una redacción con Opus (unos 0,45 $) cada vez que hay una pieza nueva, con tope propio de 1 $ al día. No gasta del
tope de las primicias. El estado y el gasto real quedan en docs/prensa/noticias/excepcionales.json.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imagen_noticia as IMG   # noqa: E402
import noticia_con_datos as N  # noqa: E402
import noticia_de_fuente as NF  # noqa: E402
import primicias as P  # noqa: E402

ESTADO = Path("docs/prensa/noticias/excepcionales.json")
MAX_DIA = 1                # noticias de este tipo al día
DIAS_MISMA_HISTORIA = 7    # mismo indicador y mismo lugar: no se repite en una semana
MAX_DIAS_DATO = 4          # antigüedad máxima del dato
# 23-12 (noche, David): «¿por qué las noticias nuestras no me las mandas a Telegram igual que las que no salen, para yo
# decidir por el chat cuál hacemos? Así no gastamos presupuesto de la API … todas las generadas con nuestros datos».
# Desde ahora esta pieza NO redacta: avisa por Telegram de las piezas nuevas (sello «Excepcional» y «Dato del día»), sin
# llamar a la API, y la que David elija se escribe en el chat de Claude (primicias.py --manual). Cada historia se propone
# una vez por semana. Para volver a la redacción automática con Opus: EXCEPCIONAL_REDACTAR=1.
REDACTAR = os.getenv("EXCEPCIONAL_REDACTAR", "0") == "1"
SELLOS_LISTA = ("excepcional", "dato_del_dia")
MAX_LISTA = 4              # piezas por mensaje
TOPE_USD_DIA = float(os.getenv("EXCEPCIONAL_TOPE_USD_DIA", "1.0"))
CATEGORIA = "categoria-clima-en-datos,noticias-del-clima,categoria-eventos-climaticos"
WEB = "https://calentamientoglobal.es"
MEDIO = "Observatorio climático de calentamientoglobal.es"

CABECERA = """Eres redactor de calentamientoglobal.es, un medio español de datos del clima. Escribes en español de España, claro,
con ritmo de agencia y sin tecnicismos. Vas a dar una noticia PROPIA: sale de los datos de nuestro observatorio, así que
ningún otro medio la tiene.

Te doy: el ARTÍCULO, que aquí es NUESTRO DATO (la nota de nuestra sala de prensa con el sello «Excepcional»: titular, cifras,
fecha del dato, de qué serie sale y qué lo podría invalidar), una lista numerada de HECHOS DE ESPAÑA de nuestro observatorio
(nuestro dato es uno de ellos: te digo cuál), nuestros gráficos y nuestras herramientas.

Antes de escribir:
- Busca con web_search y lee con web_fetch UNA fuente externa seria que dé contexto al dato: el organismo que publica la
  serie (AEMET, NSIDC, Copernicus, NOAA, MITECO, Puertos del Estado…), un estudio o una agencia. No hace falta que traiga
  nuestra cifra exacta, pero sí que hable del mismo fenómeno y no la contradiga. Nada de redes sociales, foros ni vídeos.
  Sin una fuente externa leída: usar=false.

Reglas de la noticia, sin excepción:
1. Las cifras del hecho principal salen SOLO de NUESTRO DATO y se copian tal cual. El contexto, solo de la fuente externa
   leída o de los HECHOS DE ESPAÑA. Nada de memoria: ni cifras, ni fechas, ni nombres que no estén ahí.
2. Di siempre de quién son los datos y de quién es el cálculo: «según los datos de la AEMET analizados por
   calentamientoglobal.es», «de acuerdo con nuestro seguimiento diario de la serie del NSIDC». Nunca presentes el cálculo
   como si fuera del organismo. Si NUESTRO DATO no dice de qué organismo es la serie, dilo solo si la fuente externa leída
   lo deja claro; si no, escribe «según nuestro observatorio».
3. Rigor: solo «récord», «el más…» o «el mayor…» si NUESTRO DATO dice primer puesto, y siempre con «para esa fecha», «de
   la serie» o «desde tal año» como lo diga el dato. Nunca «histórico». Sin adjetivos de alarma. Cuenta en el cuerpo, en
   un párrafo, el límite del dato (lo que dice «qué lo podría invalidar» y si es provisional o validado). usar=false si
   la fuente externa contradice el dato, si el dato es de hace más de una semana o si es pura rutina.
   De la fuente externa, todo con tus palabras: nada de frases copiadas ni traducidas al pie de la letra.
"""

HECHOS_PROPIOS = """7. «en_espana»: 1 o 2 párrafos con el detalle para España, usando SOLO los HECHOS DE ESPAÑA que de verdad tengan relación
   (mismo fenómeno, mismo lugar, mismo mar…). Si nuestro dato ya es de España, aquí va el detalle por territorios u otros
   datos nuestros que lo acompañen; si es del mundo, cómo se ve ese mismo fenómeno en España. Copia sus cifras tal cual.
   Pon en «hechos_usados» los números de los hechos que uses y SIEMPRE el número de nuestro dato."""


def instrucciones() -> str:
    """Las reglas de forma (título, cifras, cuerpo, preguntas, herramientas, gráfico, SEO, escena y el JSON) son las mismas
    del motor de primicias: se toman de su texto para no mantener dos copias."""
    base = P.REDACCION
    i = base.find("4. Título")
    if i < 0:   # si un día cambia el texto del motor, vale entero: la cabecera propia manda
        return CABECERA + "\n" + base
    resto = base[i:]
    a, b = resto.find("7. «en_espana»"), resto.find("8. «preguntas»")
    if 0 <= a < b:
        resto = resto[:a] + HECHOS_PROPIOS + "\n" + resto[b:]
    return CABECERA + resto


def _clave(d: dict) -> str:
    return str(d.get("clave") or d.get("id") or d.get("titular") or "")


def _historia(d: dict) -> str:
    """El mismo indicador en el mismo lugar, sin la fecha: es lo que no se repite en una semana."""
    try:
        k = json.loads(d.get("clave") or "")
        if isinstance(k, list) and len(k) >= 2:
            return json.dumps(k[:2], ensure_ascii=False)
    except (TypeError, ValueError):
        pass
    return re.sub(r"\d{4}-\d{2}-\d{2}", "", str(d.get("id") or d.get("titular") or ""))


def _es_aviso(d: dict) -> bool:
    return bool(d.get("emergencia")) or bool(re.match(r"(?i)\s*avisos?\s+(rojo|naranja|amarillo)", str(d.get("titular") or ""))) \
        or "aviso" in str(d.get("tipo") or "").lower()


def candidatas(portada: dict, est: dict, ahora: datetime, sellos=("excepcional",), con_cifras=True) -> tuple[list[dict], list[dict]]:
    """Las piezas con sello «Excepcional» que todavía no se han contado. Devuelve (candidatas, descartadas con su motivo)."""
    hoy = ahora.astimezone(N.MADRID).date()
    piezas = [p for p in [portada.get("dato_del_dia")] + list(portada.get("mas_historias") or []) if isinstance(p, dict)]
    hechas, historias = est.get("claves") or {}, est.get("historias") or {}
    buenas, fuera = [], []
    for d in piezas:
        if str(d.get("sello") or "").lower() not in sellos:
            continue
        t = str(d.get("titular") or "").strip()
        if _clave(d) in hechas:
            continue   # ya tratada: ni siquiera se apunta
        motivo = None
        if not t or (con_cifras and not d.get("cifras")):
            motivo = "le falta el titular o la cifra"
        elif _es_aviso(d):
            motivo = "es un aviso o una emergencia: lo tiene cualquier medio"
        else:
            try:
                dias = (hoy - datetime.strptime(str(d.get("corte"))[:10], "%Y-%m-%d").date()).days
            except ValueError:
                dias = None
            if dias is None or dias > MAX_DIAS_DATO or dias < -1:
                motivo = f"el dato no es reciente (fecha del dato: {d.get('corte')})"
            else:
                ult = historias.get(_historia(d))
                if ult and (hoy - datetime.strptime(ult, "%Y-%m-%d").date()).days < DIAS_MISMA_HISTORIA:
                    motivo = f"la misma historia ya salió el {ult}"
        (fuera if motivo else buenas).append({**d, "_motivo": motivo} if motivo else d)
    buenas.sort(key=lambda d: -float(d.get("puntos") or 0))
    return buenas, fuera


def _plano(o, tope: int = 6000) -> str:
    """Todo el texto de una historia de la sala de prensa (texto, método, límites, tabla), en frases sueltas."""
    out: list[str] = []

    def anda(x):
        if isinstance(x, dict):
            for v in x.values():
                anda(v)
        elif isinstance(x, list):
            for v in x[:60]:
                anda(v)
        elif isinstance(x, (str, int, float)) and not isinstance(x, bool):
            s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(x)))).strip()
            if len(s) >= 3 and not s.startswith(("http", "prensa/", "docs/")):
                out.append(s)
    anda(o)
    return " · ".join(out)[:tope]


def ficha(d: dict, raiz: Path) -> str:
    """NUESTRO DATO, como texto que Claude lee y contra el que el verificador comprueba las cifras."""
    lineas = ["NUESTRO DATO · nota de la sala de prensa de calentamientoglobal.es con el sello «Excepcional».",
              f"Titular de la nota: {d.get('titular')}"]
    if str(d.get("entradilla") or "").strip():
        lineas.append(f"Entradilla de la nota: {d['entradilla']}")
    for c in d.get("cifras") or []:
        if isinstance(c, dict):
            lineas.append(f"Cifra: {c.get('n')} — {c.get('l')}")
    lineas.append(f"Fecha del dato: {d.get('corte')} · Calidad del dato: {d.get('calidad') or 'sin indicar'}")
    lineas.append("Serie y organismo de los datos: " + (str(d.get("fuente") or "").strip()
                  or "no consta en la nota; identifícalo con la fuente externa y, si no queda claro, escribe «según nuestro observatorio»"))
    lineas.append(f"Ámbito: {d.get('ambito') or 'sin indicar'} · Tipo de hallazgo: {d.get('tipo') or 'sin indicar'}")
    if d.get("invalidar"):
        lineas.append(f"Qué lo podría invalidar: {d['invalidar']}")
    lineas.append(f"Por qué lleva el sello: {d.get('sello_explica') or 'cumple los cinco criterios de la mesa de redacción'} "
                  "Los cinco criterios son: alcance (afecta a un territorio o a una población que justifica un medio), rareza en una "
                  "serie que aguanta (primer puesto o entre los tres primeros de una serie larga), por qué hoy (algo ha cambiado desde "
                  "ayer), una frase (se entiende con una cifra y una comparación) y se sostiene (dato reciente, calidad declarada y "
                  "comprobable en la fuente oficial).")
    nota = str(d.get("nota") or "")
    nid = d.get("noticia_id")
    ruta = nota if nota.endswith(".json") else (f"prensa/noticias/historias/{nid}.json" if nid else "")
    if ruta:
        h = N.leer(raiz / "docs" / ruta, None)
        if h:
            lineas.append("Historia completa de la sala de prensa (más hechos, método y límites): " + _plano(h))
    return "\n".join(lineas)


def tema_de(d: dict) -> str:
    """El rótulo de la imagen destacada: el tema del dato, con los temas que ya tiene imagen_noticia."""
    t = N._norm(f"{d.get('titular')} {d.get('familia')} {d.get('tipo')}")
    if re.search(r"\bmar\b|mediterraneo|cantabrico|atlantico|sst|oleaje|hielo marino", t):
        return "mar" if not re.search(r"hielo|antart|artico", t) else "planeta"
    if re.search(r"embalse|reserva hidr|hm3", t):
        return "agua"
    if re.search(r"lluvia|litros|l/m|precipit|racha seca|sin llover|nieve", t):
        return "lluvia"
    if str(d.get("ambito") or "").lower() == "global":
        return "planeta"
    return "calor"


ROTULO_SELLO = {"excepcional": "Excepcional", "dato_del_dia": "Dato del día"}


def texto_lista(piezas: list[dict], ahora: datetime) -> str:
    """El mensaje de Telegram con las piezas de nuestros datos para que David elija. No cuesta nada."""
    e = lambda x: html.escape(str(x or ""), quote=False)  # noqa: E731
    lin = [f"📊 <b>Noticias con nuestros datos para elegir</b> · {ahora.astimezone(N.MADRID):%H:%M}",
           "Salen de la sala de prensa, con nuestros datos. No se comprueba si algún medio ha dado ya la cifra: lo miro al escribirla. No se ha redactado ninguna ni se ha gastado presupuesto.", ""]
    for n, d in enumerate(piezas, 1):
        nid = d.get("noticia_id")
        u = f"{WEB}/prensa/noticia/{nid}/" if nid else f"{WEB}/prensa/"
        lin.append(f"{n}. <b>{e(d.get('titular'))}</b>\n    {ROTULO_SELLO.get(str(d.get('sello')).lower(), e(d.get('sello')))} · "
                   f"{float(d.get('puntos') or 0):.0f}/100 · dato del {e(d.get('corte'))} · <a href=\"{html.escape(u)}\">sala de prensa</a>")
    lin += ["", "Copia en el chat de Claude el titular de la que quieras y la escribo sin gastar presupuesto."]
    return "\n".join(lin)


def avisar_lista(est: dict, dia: dict, res: dict, portada: dict, ahora: datetime, hoy: str, enviar) -> None:
    buenas, fuera = candidatas(portada, est, ahora, SELLOS_LISTA, con_cifras=False)
    for d in fuera:
        est["claves"][_clave(d)] = hoy
        res["descartes"].append({"titular": d.get("titular"), "motivo": d["_motivo"]})
    vistas, piezas = set(), []
    for d in buenas:   # van de mayor a menor nota; una sola pieza por historia
        if _historia(d) not in vistas:
            vistas.add(_historia(d))
            piezas.append(d)
    piezas = piezas[:MAX_LISTA]
    if not piezas:
        res["motivo"] = "ninguna pieza nueva de nuestros datos que proponer"
        return
    texto = texto_lista(piezas, ahora)
    try:
        ok = enviar(texto)
    except Exception as ex:  # noqa: BLE001
        ok = ""
        print(f"lista de noticias propias: {ex}", file=sys.stderr)
    if not ok:
        res["motivo"] = "no se pudo enviar la lista a Telegram; se reintenta en la siguiente pasada"
        return
    for d in piezas:
        est["claves"][_clave(d)] = hoy
        est["historias"][_historia(d)] = hoy
        x = {"titular": d.get("titular"), "sello": d.get("sello"), "puntos": d.get("puntos"), "corte": d.get("corte"),
             "hora": ahora.strftime("%H:%M UTC")}
        dia.setdefault("propuestas", []).append(x)
        res.setdefault("propuestas", []).append(x)
    res["lista"] = texto


def pasada(raiz: Path = N.RAIZ, ahora: datetime | None = None, simular: bool = False, llamar=P.claude, publicar=None,
           leer_hechos=None, enviar=None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.astimezone(N.MADRID).date().isoformat()
    est = N.leer(raiz / ESTADO, {}) or {}
    est.setdefault("claves", {})
    est.setdefault("historias", {})
    est.setdefault("dias", {})
    lim = (ahora.astimezone(N.MADRID).date() - timedelta(days=30)).isoformat()
    est["claves"] = {k: v for k, v in est["claves"].items() if v >= lim}
    est["historias"] = {k: v for k, v in est["historias"].items() if v >= lim}
    est["dias"] = {k: v for k, v in est["dias"].items() if k >= lim}
    dia = est["dias"].setdefault(hoy, {"borradores": [], "descartes": [], "gasto_usd": 0.0})
    res = {"fecha": hoy, "creados": [], "descartes": [], "motivo": None, "gasto_usd": 0.0}

    def guardar():
        if simular:
            return
        est["actualizado"] = ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
        (raiz / ESTADO).parent.mkdir(parents=True, exist_ok=True)
        (raiz / ESTADO).write_text(json.dumps(est, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    portada = N.leer(raiz / "docs" / "prensa" / "portada.json", {}) or {}
    if not REDACTAR:   # solo avisa: David elige en el chat y Claude la escribe sin API
        if simular and not enviar:
            enviar = lambda t: (print(t), "simulado")[1]  # noqa: E731
        avisar_lista(est, dia, res, portada, ahora, hoy, enviar or P.enviar_telegram)
        guardar()
        return res
    buenas, fuera = candidatas(portada, est, ahora)
    for d in fuera:   # se apuntan una vez, para que no se miren en cada pasada
        est["claves"][_clave(d)] = hoy
        x = {"titular": d.get("titular"), "motivo": d["_motivo"]}
        dia["descartes"].append(x)
        res["descartes"].append(x)
    if not buenas:
        res["motivo"] = "ninguna pieza nueva con el sello «Excepcional»"
        guardar()
        return res
    if len(dia["borradores"]) >= MAX_DIA:
        res["motivo"] = f"ya hay {MAX_DIA} noticia de la sala de prensa hoy; la siguiente espera a mañana si sigue como Excepcional"
        guardar()
        return res
    if dia["gasto_usd"] + P.COSTE_REDACCION > TOPE_USD_DIA:
        res["motivo"] = f"tope de gasto del día alcanzado ({dia['gasto_usd']:.2f} $ de {TOPE_USD_DIA:.2f} $)"
        guardar()
        return res
    if not simular and not os.getenv("ANTHROPIC_API_KEY") and llamar is P.claude:
        res["motivo"] = "falta ANTHROPIC_API_KEY"
        return res

    d = buenas[0]
    nid = d.get("noticia_id")
    it = {"t": str(d["titular"]), "m": MEDIO, "u": f"{WEB}/prensa/noticia/{nid}/" if nid else f"{WEB}/prensa/", "d": ahora}
    tipo = "planeta"   # maquetación y rótulo de Telegram del motor; la categoría y la imagen se fijan abajo
    c = {"it": it, "tipo": tipo, "puntos": round(float(d.get("puntos") or 0) / 10, 1)}
    texto = ficha(d, raiz)
    art = {"url": it["u"], "dominio": NF.dominio(it["u"]), "titulo": it["t"][:160], "texto": texto, "medio": MEDIO}
    hechos = (leer_hechos or P.hechos_espana)(raiz, texto, tipo, [])
    propio = {"dice": f"{d['titular']}. {d.get('entradilla') or ''}".strip(), "fuente": str(d.get("fuente") or "").strip() or "calentamientoglobal.es",
              "enlace": it["u"]}
    n_propio = next((i for i, h in enumerate(hechos) if str(h.get("dice") or "").startswith(str(d["titular"])[:60])), None)
    if n_propio is None:
        hechos = [propio] + hechos
        n_propio = 0
    art["texto"] += f"\n\nEn la lista de HECHOS DE ESPAÑA, nuestro dato es el número {n_propio}: ponlo siempre en «hechos_usados»."

    # Dos ajustes solo mientras dura esta redacción, sin tocar el motor: las instrucciones propias y que el verificador no
    # tome por «frase copiada» repetir las palabras de nuestra propia nota (de la fuente externa sí lo sigue vigilando).
    viejo, copiado = P.REDACCION, NF._copiado
    P.REDACCION = instrucciones()
    NF._copiado = lambda t, fuente, n=9: None if str(fuente).startswith("NUESTRO DATO") else copiado(t, fuente, n)
    try:
        o, motivo, gasto, fuentes = P.redactar(c, art, [], hechos, ahora, llamar=llamar, catalogo=P.herramientas(raiz))
    finally:
        P.REDACCION, NF._copiado = viejo, copiado
    dia["gasto_usd"] = round(dia["gasto_usd"] + gasto, 4)
    res["gasto_usd"] = round(gasto, 4)
    est["claves"][_clave(d)] = hoy   # se intenta una sola vez: si no sale, no vuelve a gastar con la misma pieza
    if not o:
        x = {"titular": d.get("titular"), "motivo": motivo}
        dia["descartes"].append(x)
        res["descartes"].append(x)
        guardar()
        return res

    o["_tema"], o["_categoria"] = tema_de(d), CATEGORIA
    if o.get("escena") in IMG.ESCENAS:
        o["_escena"] = o["escena"]
    o["_grafico"] = P.preparar_grafico(o, not simular, raiz)
    o["_html"] = P.montar_html(o, it, tipo, fuentes)
    o["_telegram"] = P.bloques_telegram(o, c, fuentes, [], ahora)
    o["_telegram"][0] = "📊 <b>Noticia con datos propios para revisar</b> · sello «Excepcional» de la sala de prensa"
    o["_telegram"][1] = f"🔎 Sale de nuestros datos: ningún medio la tiene · Dato del {html.escape(str(d.get('corte')))}"
    o["_hechos"] = []
    apunte = {"titular_sala": d.get("titular"), "clave": _clave(d), "titulo": o["titulo"], "palabras": o["_palabras"],
              "fuentes": [f["url"] for f in fuentes], "hora": ahora.strftime("%H:%M UTC"), "gasto_usd": round(gasto, 4)}
    if simular:
        res["creados"].append({**apunte, "html": o["_html"], "texto_telegram": "\n\n".join(o["_telegram"])})
        return res
    b = (publicar or N.crear_borrador)(o, {"u": it["u"], "m": MEDIO, "t": it["t"]})
    apunte.update({"post": b.get("id"), "editar": b.get("editar"), "telegram": b.get("telegram")})
    dia["borradores"].append(apunte)
    est["historias"][_historia(d)] = hoy
    res["creados"].append(apunte)
    guardar()
    # Para que el enlace llegue a Telegram al publicarla, la entrada se apunta también donde el motor mira los borradores
    # escritos fuera de él («manuales»): no ocupa ninguno de sus cinco huecos ni toca su gasto.
    pe = N.leer(raiz / P.ESTADO, None)
    if isinstance(pe, dict):
        pdia = pe.setdefault("dias", {}).setdefault(hoy, {"borradores": [], "descartes": [], "gasto_usd": 0.0, "redacciones": 0, "pasadas": 0})
        pdia.setdefault("manuales", []).append({"tipo": tipo, "titular_medio": it["t"], "medio": MEDIO, "url": it["u"], "puntos": c["puntos"],
                                                "titulo": o["titulo"], "post": b.get("id"), "editar": b.get("editar"),
                                                "telegram": b.get("telegram"), "palabras": o["_palabras"],
                                                "fuentes": [f["url"] for f in fuentes], "hora": ahora.strftime("%H:%M UTC"),
                                                "manual": True, "sala_prensa": True})
        (raiz / P.ESTADO).write_text(json.dumps(pe, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="redacta y enseña la noticia, pero no crea borrador ni guarda estado")
    ap.add_argument("--solo-mirar", action="store_true", help="dice qué piezas hay hoy con el sello, sin llamar a la API")
    a = ap.parse_args()
    if a.solo_mirar:
        e = N.leer(N.RAIZ / ESTADO, {}) or {}
        bs, fs = candidatas(N.leer(N.RAIZ / "docs" / "prensa" / "portada.json", {}) or {}, e, datetime.now(timezone.utc))
        for x in bs:
            print(f"CANDIDATA {float(x.get('puntos') or 0):.0f}/100: {x.get('titular')}")
        for x in fs:
            print(f"fuera: {x.get('titular')}  ({x['_motivo']})")
        if not bs and not fs:
            print("Ninguna pieza nueva con el sello «Excepcional».")
        sys.exit(0)
    r = pasada(simular=a.simular)
    print(f"Sala de prensa → noticia · gasto de la pasada: {r['gasto_usd']:.3f} $")
    for x in r["creados"]:
        print(f"NOTICIA PROPIA: {x['titulo']}  ←  {x['titular_sala']}  {x.get('editar') or '(simulado)'}")
        if x.get("texto_telegram"):
            print("-" * 60 + "\n" + x["texto_telegram"] + "\n" + "-" * 60)
    for x in r.get("propuestas") or []:
        print(f"PROPUESTA en Telegram: {x['titular']}")
    for x in r["descartes"]:
        print(f"descartada: {x['titular']}  ({x['motivo']})")
    if r.get("motivo"):
        print(r["motivo"])
