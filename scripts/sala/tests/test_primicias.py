"""Pruebas de primicias.py sin red ni API (todo simulado)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import primicias as P  # noqa: E402

AHORA = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
ART = ("Researchers from the University of Alberta said the Arctic heatwave pushed temperatures to 14.2C at the station, "
       "the highest December reading in 70 years of records. ") * 12
SEG = ("The Norwegian Meteorological Institute confirmed 14.2C, a December record in 70 years, at the Arctic station. ") * 10

RSS = f"""<rss><channel><item><title>Arctic station hits 14.2C in December record</title>
<link>https://www.theguardian.com/environment/2026/dec/17/arctic-record</link>
<pubDate>{(AHORA - timedelta(hours=2)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>
<description>Record warmth</description></item>
<item><title>Old story</title><link>https://www.theguardian.com/old</link>
<pubDate>{(AHORA - timedelta(hours=40)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item></channel></rss>"""

GN_VACIO = "<rss><channel></channel></rss>"


def leer(u, *a, **k):
    if "news.google" in u:
        return GN_VACIO
    if u.endswith("/rss"):
        return RSS
    if "arctic-record" in u:
        return f"<html><body><article><p>{ART}</p></article></body></html>"
    return ""


def llamar(modelo, sistema, msgs, max_tokens=4000, herramientas=None, timeout=300):
    if "haiku" in modelo:
        return {"content": [{"type": "text", "text": json.dumps({"elegidos": [
            {"i": 0, "puntos": 9, "tipo": "planeta", "historia": "Récord de calor en el Ártico", "por_que": "x",
             "busqueda_es": "ártico récord diciembre", "busqueda_en": "arctic december record"}]})}]}, 0.001
    o = {"usar": True, "motivo": "", "segunda_fuente": {"url": "https://www.met.no/x", "medio": "MET Norway"},
         "titulo": "Una estación del Ártico marca 14,2 grados, récord de diciembre en 70 años",
         "entradilla": "La estación registró 14,2 grados, el valor más alto de un mes de diciembre en 70 años de registros.",
         "cifras": [{"n": "14,2 °C", "l": "máxima de diciembre"}], "claves": ["Récord de diciembre", "70 años de serie", "Ártico"],
         "que_ha_pasado": "Investigadores de la Universidad de Alberta informaron del valor, que confirma el instituto noruego.",
         "cuerpo": ["Párrafo con detalles sobre la medición y el contexto que aportan los investigadores consultados " * 4] * 5,
         "por_que_importa": ["El Ártico se calienta más deprisa que el resto del planeta según las fuentes consultadas " * 2],
         "en_espana": ["En España el Mediterráneo estuvo 1,6 °C por encima de lo normal el 15 de diciembre."],
         "hechos_usados": [0],
         "preguntas": [{"p": "¿Dónde?", "r": "En una estación del Ártico."}] * 3,
         "grafico": "hielo_artico", "seo_titulo": "Récord de calor en el Ártico en diciembre", "seo_descripcion": "x", "seo_palabra_clave": "récord ártico"}
    contenido = [{"type": "web_fetch_tool_result", "content": {"type": "web_fetch_result", "url": "https://www.met.no/x",
                  "content": {"type": "document", "title": "MET", "source": {"type": "text", "data": SEG}}}},
                 {"type": "text", "text": json.dumps(o, ensure_ascii=False)}]
    return {"content": contenido}, 0.3


def test_pasada_completa(tmp_path, monkeypatch):
    (tmp_path / "docs/prensa").mkdir(parents=True)
    (tmp_path / "docs/prensa/portada.json").write_text("{}")
    monkeypatch.setattr(P, "hechos_espana", lambda *a, **k: [
        {"dice": "El Mediterráneo español estuvo 1,6 °C por encima de lo normal el 15 de diciembre.", "fuente": "OISST",
         "enlace": "https://calentamientoglobal.es/temperatura-del-mar/"}])
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=True, leer=leer, llamar=llamar, feeds=feeds)
    assert r["nuevos"] == 1, r
    assert r["creados"], r["descartes"]
    t = r["creados"][0]["texto_telegram"]
    assert "Ningún medio de España" in t and "PRIMICIA" in t
    assert "¿Y en España?" in r["creados"][0]["html"]
    assert "cgn-grafico" in r["creados"][0]["html"] and "Lleva gráfico propio" in t


def test_ya_en_espana_descarta(tmp_path, monkeypatch):
    (tmp_path / "docs/prensa").mkdir(parents=True)
    gn = ("<rss><channel><item><title>Récord en el Ártico</title><source url=\"https://elpais.com\">El País</source></item>"
          "<item><title>Récord en el Ártico</title><source url=\"https://www.europapress.es\">Europa Press</source></item></channel></rss>")

    def leer2(u, *a, **k):
        return gn if "news.google" in u else leer(u)

    def llamar2(modelo, sistema, msgs, **k):
        if sistema == P.MISMA:
            return {"content": [{"type": "text", "text": '{"misma": [0, 1]}'}]}, 0.0
        return llamar(modelo, sistema, msgs, **k)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=True, leer=leer2, llamar=llamar2, feeds=feeds)
    assert not r["creados"]
    assert "ya la tienen en España" in r["descartes"][0]["motivo"]


def test_coste():
    assert abs(P.coste("claude-opus-5-5", {"input_tokens": 1_000_000, "output_tokens": 0}) - 4.0) < 1e-9
    assert abs(P.coste("claude-haiku-5-5", {"input_tokens": 0, "output_tokens": 1_000_000,
                                            "server_tool_use": {"web_search_requests": 2}}) - 0.52) < 1e-9


def test_bolsa_guarda_candidatas_para_la_siguiente_pasada(tmp_path, monkeypatch):
    """Una candidata que no se redacta (tope de 1 por pasada) espera en la bolsa del día."""
    (tmp_path / "docs/prensa").mkdir(parents=True)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    monkeypatch.setattr(P, "hechos_espana", lambda *a, **k: [
        {"dice": "El Mediterráneo español estuvo 1,6 °C por encima de lo normal el 15 de diciembre.", "fuente": "OISST",
         "enlace": "https://calentamientoglobal.es/temperatura-del-mar/"}])
    monkeypatch.setattr(P, "preparar_grafico", lambda *a, **k: None)

    def llamar_triaje_sin_redaccion(modelo, sistema, msgs, **k):
        if "haiku" in modelo:
            return llamar(modelo, sistema, msgs, **k)
        return {"content": [{"type": "text", "text": '{"usar": false, "motivo": "prueba"}'}]}, 0.1
    monkeypatch.setattr(P, "MAX_REDACCIONES_PASADA", 0)
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, llamar=llamar_triaje_sin_redaccion, feeds=feeds,
                 publicar=lambda o, it: {"id": 1})
    est = json.loads((tmp_path / P.ESTADO).read_text())
    assert est["dias"]["2026-12-17"]["pendientes"], r
    monkeypatch.setattr(P, "MAX_REDACCIONES_PASADA", 1)
    r2 = P.pasada(raiz=tmp_path, ahora=AHORA + timedelta(minutes=30), simular=False, leer=leer, llamar=llamar,
                  feeds=feeds, publicar=lambda o, it: {"id": 7, "editar": "x", "telegram": "enviado"})
    assert r2["nuevos"] == 0 and r2["creados"], r2


def test_fuentes_del_mundo_se_suman_sin_quitar_ninguna():
    """20-12: se amplían las fuentes; las 34 de antes siguen, en el mismo orden y al principio."""
    assert P.FEEDS[:len(P.FEEDS_BASE)] == P.FEEDS_BASE and len(P.FEEDS_BASE) == 34
    assert len(P.FEEDS) > 80 and len({f[1] for f in P.FEEDS}) == len(P.FEEDS)
    assert len(P.ACTIVAS_2512) == 36 and len(P.FEEDS) == 97 + 36 + len(P.ESPANA) + len(P.IDIOMAS)      # 25-12: 24 fuentes y 12 búsquedas de Google; 28-12: el carril de España
    g = [f for f in P.FEEDS if "news.google.com/rss/search" in f[1] and f[1] not in P.ESPANA_URLS]
    assert len(g) == 12 + len(P.IDIOMAS) and all("when%3A1d" in f[1] for f in g)
    crudo = ('<rss><channel><item><title>New frog species found in Peru - Mongabay</title><link>https://news.google.com/rss/articles/A</link>'
             '<pubDate>Fri, 25 Dec 2026 09:00:00 GMT</pubDate><source url="https://news.mongabay.com">Mongabay</source></item>'
             '<item><title>Una rana nueva - El País</title><link>https://news.google.com/rss/articles/B</link>'
             '<pubDate>Fri, 25 Dec 2026 09:00:00 GMT</pubDate><source url="https://elpais.com">El País</source></item></channel></rss>')
    its = P.leer_feed("Google", g[0][1], "en", lambda u: crudo)
    assert [(x["t"], x["m"], x["via"]) for x in its] == [("New frog species found in Peru", "Mongabay", "google")]
    assert all(len(f) == 3 for f in P.FEEDS)


def test_fechas_que_no_siguen_la_norma():
    f = lambda v: P._fecha({"published": v})  # noqa: E731
    assert f("18 Dic 2026 22:20:50 +0000") == datetime(2026, 12, 18, 22, 20, 50, tzinfo=timezone.utc)   # Mongabay Latam
    assert f("Sat, 19 Dec 2026 10:00:00 GMT") == datetime(2026, 12, 19, 10, tzinfo=timezone.utc)
    assert f("Kamis, 17 Desember 2026 08:00:00 +0700") == datetime(2026, 12, 17, 1, tzinfo=timezone.utc)
    assert f("no es una fecha") is None


def test_filtro_de_fuentes_generalistas_y_gdacs():
    gd, bbc = "https://www.gdacs.org/xml/rss.xml", "https://feeds.bbci.co.uk/news/world/asia/rss.xml"
    assert P.pasa_filtro({"t": "Red tropical cyclone alert in the Philippines"}, gd)
    assert not P.pasa_filtro({"t": "Green earthquake alert (Magnitude 5.1M) in Chile"}, gd)
    assert P.pasa_filtro({"t": "Thousands flee as floods hit Jakarta"}, bbc)
    assert not P.pasa_filtro({"t": "President wins second term"}, bbc)
    assert P.pasa_filtro({"t": "Cualquier titular"}, "https://www.theguardian.com/environment/rss")   # las de antes, sin filtro


def test_reserva_de_huecos_para_las_de_nota_alta(tmp_path, monkeypatch):
    """20-12: con dos borradores de nota 7 ya hechos, otra de 7 espera hasta las 18:00; una de 9 entra a cualquier hora."""
    (tmp_path / "docs/prensa/noticias").mkdir(parents=True)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    monkeypatch.setattr(P, "hechos_espana", lambda *a, **k: [
        {"dice": "El Mediterráneo español estuvo 1,6 °C por encima de lo normal el 15 de diciembre.", "fuente": "OISST",
         "enlace": "https://calentamientoglobal.es/temperatura-del-mar/"}])
    monkeypatch.setattr(P, "preparar_grafico", lambda *a, **k: None)
    previo = {"vistos": {}, "dias": {"2026-12-17": {"borradores": [{"titulo": "a", "puntos": 7.0}, {"titulo": "b", "puntos": 7.0}],
                                                    "descartes": [], "gasto_usd": 0.0, "redacciones": 2, "pasadas": 2}}}

    def con_nota(n):
        def f(modelo, sistema, msgs, **k):
            d, g = llamar(modelo, sistema, msgs, **k)
            if "haiku" in modelo:
                o = json.loads(d["content"][0]["text"])
                o["elegidos"][0]["puntos"] = n
                d = {"content": [{"type": "text", "text": json.dumps(o)}]}
            return d, g
        return f
    pub = lambda o, it: {"id": 7, "editar": "x", "telegram": "enviado"}  # noqa: E731
    (tmp_path / P.ESTADO).write_text(json.dumps(previo))
    # 24-12: las de 7 y 8 ya no se redactan solas a ninguna hora: esperan en la lista, con la nota de si ya está en España
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, llamar=con_nota(8), feeds=feeds, publicar=pub)
    assert not r["creados"] and r.get("lista"), r
    pend = json.loads((tmp_path / P.ESTADO).read_text())["dias"]["2026-12-17"]["pendientes"]
    assert pend and "en_espana" in pend[0]
    r = P.pasada(raiz=tmp_path, ahora=AHORA + timedelta(hours=8, minutes=30), simular=False, leer=leer, llamar=con_nota(8),
                 feeds=feeds, publicar=pub)   # 18:30 en Madrid: tampoco
    assert not r["creados"], r
    (tmp_path / P.ESTADO).write_text(json.dumps(previo))
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, llamar=con_nota(9), feeds=feeds, publicar=pub)
    assert r["creados"], r
    lleno = json.loads(json.dumps(previo))   # con el cupo de automáticas lleno, se sigue puntuando y guardando para la lista
    lleno["dias"]["2026-12-17"]["borradores"] = [{"titulo": str(i), "puntos": 9.0} for i in range(P.MAX_DIA)]
    (tmp_path / P.ESTADO).write_text(json.dumps(lleno))
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, llamar=con_nota(9), feeds=feeds, publicar=pub)
    assert not r["creados"] and json.loads((tmp_path / P.ESTADO).read_text())["dias"]["2026-12-17"]["pendientes"]


def test_si_el_triaje_falla_los_titulares_no_se_pierden(tmp_path):
    """20-12: una respuesta cortada del triaje no puede dar por vistos los titulares; se reintenta y, si no, quedan para la siguiente."""
    (tmp_path / "docs/prensa").mkdir(parents=True)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    cortada = lambda modelo, sistema, msgs, **k: ({"content": [{"type": "text", "text": '```json\n{"elegidos": [\n  {"i": 5, "tipo":'}],  # noqa: E731
                                                   "stop_reason": "max_tokens"}, 0.001)
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, llamar=cortada, feeds=feeds, publicar=lambda o, it: {"id": 1})
    assert "triaje" in r["motivo"] and not json.loads((tmp_path / P.ESTADO).read_text())["vistos"]
    r = P.pasada(raiz=tmp_path, ahora=AHORA + timedelta(minutes=30), simular=False, leer=leer, llamar=llamar, feeds=feeds,
                 publicar=lambda o, it: {"id": 7, "editar": "x", "telegram": "enviado"})
    assert r["nuevos"] == 1 and json.loads((tmp_path / P.ESTADO).read_text())["vistos"]


def test_subtitulo_del_clima_propio_de_cada_noticia():
    """20-12: «Qué tiene que ver con el clima» ya no se repite en todas las entradas."""
    assert P.rotulo_clima({"titulo_clima": "por qué un mar más cálido alimenta tifones como este."}) == \
        "Por qué un mar más cálido alimenta tifones como este"
    a = P.rotulo_clima({"titulo": "Noticia A", "titulo_clima": "Qué tiene que ver con el clima"})
    assert a in P.ROTULOS_CLIMA and a == P.rotulo_clima({"titulo": "Noticia A"})
    assert len({P.rotulo_clima({"titulo": f"Noticia {i}"}) for i in range(40)}) >= 5
    h = P.montar_html({"titulo": "x", "entradilla": "e", "que_ha_pasado": "q", "cuerpo": ["c"], "por_que_importa": ["p"],
                       "en_espana": ["s"], "titulo_clima": "El deshielo que deja sin presas a las orcas"},
                      {"u": "https://a.b/c", "t": "t"}, "fauna", [])
    assert "<h2>El deshielo que deja sin presas a las orcas</h2>" in h and "Qué tiene que ver con el clima" not in h


def _con_criba(respuesta):
    def f(modelo, sistema, msgs, **k):
        if "haiku" in modelo and sistema.startswith("Eres el filtro previo"):
            return {"content": [{"type": "text", "text": json.dumps(respuesta)}]}, 0.002
        return llamar(modelo, sistema, msgs, **k)
    return f


def test_criba_previa_ahorra_la_redaccion(tmp_path, monkeypatch):
    """21-12: una historia antigua se descarta por céntimos, sin pagar a Opus."""
    (tmp_path / "docs/prensa").mkdir(parents=True)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    monkeypatch.setattr(P, "preparar_grafico", lambda *a, **k: None)
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=leer, feeds=feeds, publicar=lambda o, it: {"id": 1},
                 llamar=_con_criba({"noticia": False, "causa": "antigua", "motivo": "El estudio es de 2023."}))
    assert not r["creados"] and "criba previa" in r["descartes"][0]["motivo"] and r["gasto_usd"] < 0.05, r
    assert P.criba({"it": {"t": "x", "m": "y", "d": AHORA}}, {"texto": "t"}, AHORA, _con_criba({"noticia": False, "causa": "otra"}))[0]
    assert P.criba({"it": {"t": "x", "m": "y", "d": AHORA}}, None, AHORA, llamar) == (True, "", 0.0)


def test_reparto_del_gasto_por_tramos(tmp_path, monkeypatch):
    """21-12: de madrugada solo se puede llevar gastado el 35 % del tope; una de 9 o más sí puede adelantarlo."""
    assert P.tope_a_esta_hora(AHORA.replace(hour=3)) == P.TOPE_USD_DIA * 0.35           # 04:00 en Madrid
    assert P.tope_a_esta_hora(AHORA.replace(hour=20)) == P.TOPE_USD_DIA
    assert P.tope_a_esta_hora(AHORA.replace(hour=3), 9) == P.TOPE_USD_DIA
    assert P.tope_a_esta_hora(AHORA, forzada=True) == P.TOPE_USD_DIA + P.MARGEN_FORZADA
    (tmp_path / "docs/prensa/noticias").mkdir(parents=True)
    feeds = [("The Guardian", "https://www.theguardian.com/environment/rss", "en")]
    monkeypatch.setattr(P, "preparar_grafico", lambda *a, **k: None)
    monkeypatch.setattr(P, "hechos_espana", lambda *a, **k: [
        {"dice": "El Mediterráneo español estuvo 1,6 °C por encima de lo normal el 15 de diciembre.", "fuente": "OISST",
         "enlace": "https://calentamientoglobal.es/temperatura-del-mar/"}])
    previo = {"vistos": {}, "dias": {"2026-12-17": {"borradores": [], "descartes": [], "gasto_usd": 1.8, "redacciones": 4, "pasadas": 2}}}

    def de_ocho(modelo, sistema, msgs, **k):
        d, g = llamar(modelo, sistema, msgs, **k)
        if "haiku" in modelo and "elegidos" in d["content"][0]["text"]:
            o = json.loads(d["content"][0]["text"])
            o["elegidos"][0]["puntos"] = 8
            d = {"content": [{"type": "text", "text": json.dumps(o)}]}
        return d, g
    madrugada = AHORA   # 10:00 en Madrid: tramo del 65 % (2,08 $); con 1,80 $ gastados no cabe otra redacción
    (tmp_path / P.ESTADO).write_text(json.dumps(previo))
    r = P.pasada(raiz=tmp_path, ahora=madrugada, simular=False, leer=leer, llamar=de_ocho, feeds=feeds, publicar=lambda o, it: {"id": 1})
    assert not r["creados"] and r.get("lista"), r
    assert json.loads((tmp_path / P.ESTADO).read_text())["dias"]["2026-12-17"]["pendientes"]      # 24-12: va a la lista
    (tmp_path / P.ESTADO).write_text(json.dumps(previo))
    r = P.pasada(raiz=tmp_path, ahora=madrugada, simular=False, leer=leer, llamar=llamar, feeds=feeds,
                 publicar=lambda o, it: {"id": 7, "editar": "x", "telegram": "enviado"})
    assert r["creados"], r     # la de 9 entra aunque el tramo esté agotado


def test_la_bolsa_pasa_al_dia_siguiente(tmp_path):
    (tmp_path / "docs/prensa/noticias").mkdir(parents=True)
    pend = {"puntos": 8.0, "tipo": "fauna", "historia": "Nuevo gobi de Maluku", "it": {"t": "Ikan baru", "u": "https://m.co.id/a", "m": "Mongabay",
            "id": "x", "d": (AHORA - timedelta(hours=3)).isoformat(), "dom": "m.co.id", "lang": "id"}}
    previo = {"vistos": {}, "dias": {"2026-12-16": {"borradores": [], "descartes": [], "gasto_usd": 3.4, "redacciones": 9, "pasadas": 50,
                                                    "pendientes": [pend]}}}
    (tmp_path / P.ESTADO).write_text(json.dumps(previo))
    P.pasada(raiz=tmp_path, ahora=AHORA.replace(hour=0, minute=5), simular=False, leer=lambda u, *a, **k: "", llamar=llamar, feeds=[],
             publicar=lambda o, it: {"id": 1})
    est = json.loads((tmp_path / P.ESTADO).read_text())
    assert not est["dias"]["2026-12-16"]["pendientes"] and "2026-12-17" in est["dias"]


def test_noticia_manual_sin_api(tmp_path, monkeypatch):
    """21-12: una noticia escrita en el chat entra como JSON: borrador y Telegram sin llamar a la API."""
    (tmp_path / "docs/prensa/noticias").mkdir(parents=True)
    monkeypatch.setattr(P, "preparar_grafico", lambda *a, **k: None)
    monkeypatch.setattr(P, "herramientas", lambda raiz: [{"id": "temperatura_global", "titulo": "Temperatura global", "pagina": "https://calentamientoglobal.es/observatorio-climatico/"}])
    u = "https://a.b/noticia"
    (tmp_path / P.ESTADO).write_text(json.dumps({"vistos": {}, "dias": {"2026-12-17": {
        "borradores": [], "descartes": [], "gasto_usd": 3.4, "redacciones": 9, "pasadas": 9,
        "pendientes": [{"puntos": 7.0, "tipo": "planeta", "it": {"t": "x", "u": u, "d": AHORA.isoformat()}}]}}}))
    j = {"tipo": "planeta", "puntos": 7, "it": {"t": "Title", "m": "Medio", "u": u}, "fuentes": [{"url": u, "medio": "Medio"}],
         "o": {"titulo": "Un título", "entradilla": "e", "que_ha_pasado": "q", "cuerpo": ["c"], "por_que_importa": ["p"],
               "en_espana": ["s"], "titulo_clima": "Un subtítulo propio de la noticia", "preguntas": [],
               "herramientas": [{"id": "temperatura_global", "texto": P.INVITACION, "ancla": "temperatura global del planeta", "donde": "clima"}]}}
    (tmp_path / "n.json").write_text(json.dumps(j))
    visto = {}
    b = P.manual(tmp_path / "n.json", raiz=tmp_path, ahora=AHORA, publicar=lambda o, it: visto.update(o=o) or {"id": 9, "telegram": "enviado"})
    est = json.loads((tmp_path / P.ESTADO).read_text())["dias"]["2026-12-17"]
    assert b["id"] == 9 and est["manuales"][0]["post"] == 9 and not est["pendientes"] and not est["borradores"]
    assert est["gasto_usd"] == 3.4 and "<h2>Un subtítulo propio de la noticia</h2>" in visto["o"]["_html"]


def test_resumen_de_la_cola_dos_veces_al_dia_y_sin_repetir():
    """21-12: aviso a Telegram de lo que sigue sin redactar; como mucho 8, y nunca la misma noticia dos veces."""
    pend = [{"puntos": 7.0 + (i % 3), "historia": f"Noticia {i}", "por_que": "porque sí",
             "it": {"t": f"T{i}", "u": f"https://a.b/{i}", "m": "Medio", "d": AHORA.isoformat()}} for i in range(11)]
    dia = {"borradores": [], "descartes": [{"motivo": "criba previa (sin coste de redacción) — antigua: x"}], "gasto_usd": 3.4, "pendientes": pend}
    est, enviados = {}, []
    envia = lambda t: enviados.append(t) or "enviado"  # noqa: E731
    assert P.resumen_cola(est, dia, AHORA.replace(hour=6), envia) is None         # 07:00 en Madrid: aún no toca
    t = P.resumen_cola(est, dia, AHORA + timedelta(minutes=5), envia)             # 10:05
    assert t and t.count("https://a.b/") == 11 and "más con menos nota" not in t and "1 por el filtro previo" in t   # 24-12: sin tope
    assert t.index("<b>9</b>") < t.index("<b>7</b>") and len(enviados) == 1
    assert P.resumen_cola(est, dia, AHORA + timedelta(minutes=40), envia) is None  # ya enviado el de las 10
    assert P.resumen_cola(est, dia, AHORA + timedelta(hours=3, minutes=5), envia) is None   # 13:05: nada nuevo, no se repite
    dia["pendientes"] = pend + [{"puntos": 8.0, "historia": "Nueva " + "x" * 300, "en_espana": ["El País"],
                                 "it": {"t": "N", "u": f"https://a.b/n{i}", "m": "Medio", "d": AHORA.isoformat()}} for i in range(30)]
    n = len(enviados)
    t2 = P.resumen_cola(est, dia, AHORA + timedelta(hours=6, minutes=5), envia)   # 16:05: solo las 30 nuevas, en varios mensajes
    assert t2 and t2.count("https://a.b/n") == 30 and "Ya en España: El País" in t2
    assert len(enviados) - n >= 2 and all(len(x) <= 4000 for x in enviados) and sum(x.count("https://a.b/n") for x in enviados[n:]) == 30
    assert len(P.HORAS_RESUMEN) == 6
    dia2 = {"pendientes": pend[:1]}
    assert P.resumen_cola({}, dia2, AHORA + timedelta(hours=4, minutes=5), lambda t: "") is None and not dia2["resumenes"]


def test_desde_cuando_circula_la_historia():
    """25-12: una candidata que lleva días dando vueltas se marca (3-7 días) o no llega a la lista (más de una semana)."""
    c = {"it": {"t": "New land mammal discovered for first time in 88 years", "lang": "en"}, "historia": "Mamífero nuevo en 88 años"}
    rss = ('<rss><channel>'
           '<item><title>First new US land mammal in 88 years - Smithsonian</title><pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate></item>'
           '<item><title>Otra cosa distinta - Medio</title><pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>'
           '<item><title>New land mammal discovered - NewsNation</title><pubDate>Thu, 17 Dec 2026 08:00:00 GMT</pubDate></item>'
           '</channel></rss>')
    pedidas = []
    def llamar(modelo, sistema, mensajes, **k):
        pedidas.append(mensajes[0]["content"])
        return {"content": [{"type": "text", "text": '{"misma": [1]}'}]}, 0.001
    dias, g = P.desde_cuando(c, AHORA, leer=lambda u: rss, llamar=llamar)
    assert dias == 9 and g == 0.001 and "NewsNation" not in pedidas[0]      # lo de hoy no cuenta como «anterior»
    assert P.desde_cuando(c, AHORA, leer=lambda u: "<rss></rss>", llamar=llamar)[0] == 0
    assert P.DIAS_AVISO_VIEJA == 3 and P.DIAS_FUERA_VIEJA == 8


def test_ya_nuestra_no_se_repite_con_otra_cifra():
    """26-12: «73 muertos por un alud en Perú» se redactó sola con «Perú eleva a 64 los muertos» ya escrita en el chat."""
    est = {"dias": {"2026-12-01": {"borradores": [{"titulo": "Vieja"}]},
                    "2026-12-16": {"borradores": [{"titulo": "Israel vive una Navidad de récord"}],
                                   "manuales": [{"titulo": "Perú eleva a 64 los muertos por un alud"}]}}}
    nuestras = P.nuestras_recientes(est, AHORA)
    assert nuestras == ["Israel vive una Navidad de récord", "Perú eleva a 64 los muertos por un alud"]   # las del chat cuentan; las viejas no
    c = {"it": {"t": "Peru mudslide death toll rises to 73"}, "historia": "Alud en Perú deja 73 muertos"}
    def llamar(modelo, sistema, mensajes, **k):
        assert "64 los muertos" in mensajes[0]["content"] and "cifra nueva" in sistema
        return {"content": [{"type": "text", "text": '{"misma": 1}'}]}, 0.001
    assert P.ya_nuestra(c, nuestras, llamar) == ("Perú eleva a 64 los muertos por un alud", 0.001)
    nada = lambda *a, **k: ({"content": [{"type": "text", "text": '{"misma": null}'}]}, 0.001)
    assert P.ya_nuestra(c, nuestras, nada)[0] == "" and P.ya_nuestra(c, [], nada) == ("", 0.0)


def test_manual_no_cuenta_la_cocina_al_lector(tmp_path):
    """26-12: una noticia escrita en el chat decía al lector «el artículo es de pago y no hemos podido leerlo»."""
    import pytest
    base = json.loads((Path(P.__file__).parent / "manual" / "2026-12-26-lince-boreal-vosgos.json").read_text(encoding="utf-8"))
    assert P.manual(_escribe(tmp_path, base), raiz=Path(P.__file__).parents[2], simular=True)["palabras"] > 300
    mal = json.loads(json.dumps(base)); mal["o"]["que_ha_pasado"] += " El artículo es de pago y no hemos podido leerlo."
    with pytest.raises(ValueError, match="cocina"):
        P.manual(_escribe(tmp_path, mal), raiz=Path(P.__file__).parents[2], simular=True)
    for frase in ("Esta no es una noticia sobre el clima, y ninguna de las fuentes la relaciona con él.",
                  "Ninguna de las fuentes relaciona el hallazgo con el cambio climático.",
                  "Las fuentes no culpan al cambio climático de esta extinción."):          # 26-12: tampoco «no es sobre el clima»
        mal = json.loads(json.dumps(base)); mal["o"]["por_que_importa"][0] = frase + " " + mal["o"]["por_que_importa"][0]
        with pytest.raises(ValueError, match="clima"):
            P.manual(_escribe(tmp_path, mal), raiz=Path(P.__file__).parents[2], simular=True)
    bien = json.loads(json.dumps(base))      # la cautela de atribución en un fenómeno del clima sí se puede decir
    bien["o"]["por_que_importa"][0] += " El Niño es un fenómeno natural y ninguna de las fuentes atribuye este episodio al cambio climático."
    assert P.manual(_escribe(tmp_path, bien), raiz=Path(P.__file__).parents[2], simular=True)["palabras"] > 300
    mal = json.loads(json.dumps(base)); mal["it"]["u"] = "https://news.google.com/rss/articles/abc"
    with pytest.raises(ValueError, match="Google"):
        P.manual(_escribe(tmp_path, mal), raiz=Path(P.__file__).parents[2], simular=True)


def _escribe(tmp, j):
    f = tmp / "n.json"
    f.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
    return f


def test_desde_cuando_ve_una_reposicion_de_hace_meses():
    """27-12: «Japan deploys 2,000 firefighters…» era de marzo de 2025; Google lo sirvió con fecha de hoy."""
    c = {"it": {"t": "Japan deploys 2,000 firefighters to tackle forest blaze", "lang": "en"}, "busqueda_en": "Japan forest fire firefighters"}
    viejo = ("<rss><channel><item><title>Japan deploys 2,000 firefighters to tackle forest blaze - Al Jazeera</title>"
             "<pubDate>Mon, 03 Mar 2025 07:00:00 GMT</pubDate></item></channel></rss>")
    def leer(url):
        return "<rss><channel></channel></rss>" if "when%3A45d" in url else viejo      # solo aparece sin ventana de fechas
    def llamar(modelo, sistema, mensajes, **k):
        assert "03-03-2025" in mensajes[0]["content"]
        return {"content": [{"type": "text", "text": '{"misma": [0]}'}]}, 0.001
    dias, gasto = P.desde_cuando(c, AHORA, leer, llamar)
    assert dias > 600 and gasto == 0.001


def test_todas_llevan_enlace_a_una_herramienta(tmp_path):
    """27-12 (David): «deberían llevar todas enlace a nuestras herramientas»."""
    import pytest
    cat = [{"id": "temperatura_global", "titulo": "Temperatura global", "pagina": "https://calentamientoglobal.es/observatorio-climatico/"}]
    e = P.con_invitacion([], cat)                       # la automática sin herramientas recibe la invitación genérica
    assert len(e) == 1 and e[0]["h"]["id"] == "temperatura_global" and e[0]["ancla"] in e[0]["texto"]
    assert P.con_invitacion([{"h": cat[0]}], cat) == [{"h": cat[0]}]
    base = json.loads((Path(P.__file__).parent / "manual" / "2026-12-26-lince-boreal-vosgos.json").read_text(encoding="utf-8"))
    base["o"]["herramientas"] = []                      # la escrita en el chat sin herramientas se frena
    with pytest.raises(ValueError, match="herramienta"):
        P.manual(_escribe(tmp_path, base), raiz=Path(P.__file__).parents[2], simular=True)


def test_carril_de_ciencia_hecha_en_espana(tmp_path):
    """28-12 (David): el estudio de la Universidad de Alicante sobre la subida del mar tardó seis días en llegar, porque el
    motor mira fuera de España. Carril aparte: se recoge (también de medios españoles), se puntúa con su propia mesa, no
    se redacta sola aunque tenga un 9 y va en su bloque de la lista."""
    gn = ("<rss><channel>"
          "<item><title>La subida del nivel del mar cambió la caza de los últimos cazadores-recolectores - Agencia SINC</title>"
          "<link>https://news.google.com/rss/articles/AAA</link><source url=\"https://www.agenciasinc.es\">Agencia SINC</source>"
          f"<pubDate>{(AHORA - timedelta(hours=2)):%a, %d %b %Y %H:%M:%S} GMT</pubDate></item>"
          "<item><title>La Universidad entrega sus premios anuales de investigación - Información</title>"
          "<link>https://news.google.com/rss/articles/BBB</link><source url=\"https://www.informacion.es\">Información</source>"
          f"<pubDate>{(AHORA - timedelta(hours=3)):%a, %d %b %Y %H:%M:%S} GMT</pubDate></item></channel></rss>")
    feed = P.ESPANA[0]
    assert feed in P.FEEDS and "gl=ES" in feed[1]
    its, _ = P.recoger(tmp_path, AHORA, set(), lambda u, *a, **k: gn, [feed])
    assert [it["m"] for it in its] == ["Agencia SINC"] and its[0]["carril"] == "es"     # el de los premios no pasa el filtro de tema
    assert P.leer_google("x", gn, "es") == []                                           # en el carril del mundo siguen fuera
    mesas = []
    def llamar(modelo, sistema, mensajes, **k):
        if "elegidos" in sistema:
            mesas.append("es" if sistema.startswith(P.TRIAJE_ES[:60]) else "mundo")
            return {"content": [{"type": "text", "text": json.dumps({"elegidos": [{"i": 0, "puntos": 9, "tipo": "planeta",
                    "historia": "La subida del mar cambió la caza prehistórica en Valencia", "busqueda_es": "subida mar caza"}]})}]}, 0.001
        return {"content": [{"type": "text", "text": '{"misma": [], "titulo": ""}'}]}, 0.001
    r = P.pasada(raiz=tmp_path, ahora=AHORA, simular=False, leer=lambda u, *a, **k: gn if u == feed[1] else GN_VACIO, llamar=llamar,
                 feeds=[feed], publicar=lambda o, it: (_ for _ in ()).throw(AssertionError("no se redacta sola")))
    assert mesas == ["es"] and not r["creados"]
    est = json.loads((tmp_path / P.ESTADO).read_text(encoding="utf-8"))
    dia = est["dias"][r["fecha"]]
    b = dia["pendientes"][0]
    assert b["it"]["carril"] == "es" and b["en_espana"] == []
    dia["pendientes"].append({"puntos": 8, "historia": "Un glaciar de Nepal se parte", "it": {"u": "https://x.org/a", "t": "Glacier", "m": "X", "d": AHORA.isoformat()}})
    dia["resumenes"] = []
    t = P.resumen_cola(est, dia, AHORA + timedelta(minutes=5), lambda x: "ok")
    assert t.index("Un glaciar de Nepal") < t.index("Ciencia hecha en España") < t.index("La subida del mar cambió")


def _lector(respuestas, contenido=()):
    """API simulada para la lectura: la respuesta depende del titular."""
    def llamar(modelo, sistema, msgs, max_tokens=4000, herramientas=None, timeout=300):
        t = msgs[0]["content"]
        if "nota definitiva" in sistema:
            o = next(v for k, v in respuestas.items() if k in t)
            return {"content": [*contenido, {"type": "text", "text": json.dumps(o)}]}, 0.002
        if "elegidos" in sistema:
            return {"content": [{"type": "text", "text": json.dumps({"elegidos": [
                {"i": n, "puntos": p, "tipo": "fauna", "historia": h} for n, (p, h) in enumerate(llamar.notas)]})}]}, 0.001
        return {"content": [{"type": "text", "text": '{"misma": []}'}]}, 0.001
    return llamar


def _rss(titulos, horas=2):
    f = f"{(AHORA - timedelta(hours=horas)):%a, %d %b %Y %H:%M:%S} +0000"
    return "<rss><channel>" + "".join(f"<item><title>{t}</title><link>https://m.org/{n}</link><pubDate>{f}</pubDate></item>"
                                      for n, t in enumerate(titulos)) + "</channel></rss>"


def test_leer_antes_de_puntuar(tmp_path):
    """1-1-2027: la nota definitiva sale del artículo; se repescan las de 6 y un 9 nacido de la lectura no se redacta solo."""
    rss = _rss(["Alfa glacier", "Beta whale", "Gamma bird", "Delta list"])
    base = {"leido": True, "causa": "", "fecha_del_hecho": "2026-12-16", "busqueda_es": "x"}
    llamar = _lector({"Alfa": {**base, "puntos": 8, "historia": "Un glaciar se parte en Nepal", "novedad": "Se ha partido <b>un glaciar</b>."},
                      "Beta": {**base, "puntos": 9, "historia": "Veinte ballenas varan en Java", "novedad": "Han varado veinte."},
                      "Gamma": {**base, "puntos": 7, "causa": "antigua", "fecha_del_hecho": "2026-10-01", "historia": "Un ave vuelve a Samoa", "novedad": "Fue en octubre."},
                      "Delta": {**base, "puntos": 4, "historia": "Lista de lugares bonitos del año", "novedad": "Es una lista."}})
    llamar.notas = [(7, "Glaciar partido en dos"), (6, "Ballenas en la playa Java"), (8, "Ave rara regresa Samoa"), (6, "Lista lugares bonitos viajar")]
    texto = "<article>" + "palabra " * 300 + "</article>"
    r = P.pasada(raiz=tmp_path, ahora=AHORA, leer=lambda u, *a, **k: rss if u == "https://x/rss" else (GN_VACIO if "news.google" in u else texto),
                 llamar=llamar, feeds=[("X", "https://x/rss", "en")], publicar=lambda o, it: (_ for _ in ()).throw(AssertionError("no se redacta sola")))
    est = json.loads((tmp_path / P.ESTADO).read_text())
    dia = est["dias"][r["fecha"]]
    assert sorted(b["puntos"] for b in dia["pendientes"]) == [8, 9] and not r["creados"]
    assert dia["leidas"] == 4 and dia["repescadas"] == 1 and len(est["vistos"]) == 4
    assert {d["motivo"].split(":")[0] for d in dia["descartes"]} == {"tras leerla — antigua", "tras leerla — baja de 6 a 4"}
    dia["resumenes"] = []
    t = P.resumen_cola(est, dia, AHORA + timedelta(minutes=5), lambda x: "ok")
    assert "Veinte ballenas" in t and "Mejor de lo que decía" in t and "Se ha partido un glaciar" in t


def test_lectura_de_google_busca_y_no_se_fia_de_la_direccion_escrita():
    b = lambda: {"puntos": 7.0, "historia": "h", "it": {"t": "Zeta", "u": "https://news.google.com/rss/articles/A", "m": "M", "d": AHORA.isoformat()}}  # noqa: E731
    o = {"Zeta": {"leido": True, "puntos": 8, "url": "https://real.org/a", "novedad": "n", "historia": "h"}}
    visto = [{"type": "web_search_tool_result", "content": [{"url": "https://real.org/a"}]}]
    x, _ = P.leer_candidata(b(), AHORA, llamar=_lector(o, visto))
    assert x["leido"] and x["url"] == "https://real.org/a"
    visto[0]["content"][0]["url"] = "https://otra.org/b"
    assert P.leer_candidata(b(), AHORA, llamar=_lector(o, visto))[0]["url"] == ""
    assert not P.leer_candidata(b(), AHORA, llamar=_lector(o))[0]["leido"]      # dice que la leyó, pero no abrió nada


def test_sin_dinero_para_leer_la_lista_sigue_saliendo(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "TOPE_LECTURA_DIA", 0.0)
    llamar = _lector({})
    llamar.notas = [(8, "Glaciar partido en dos mitades")]
    r = P.pasada(raiz=tmp_path, ahora=AHORA, leer=lambda u, *a, **k: _rss(["Alfa"]) if u == "https://x/rss" else GN_VACIO,
                 llamar=llamar, feeds=[("X", "https://x/rss", "en")])
    est = json.loads((tmp_path / P.ESTADO).read_text())
    t = P.resumen_cola(est, est["dias"][r["fecha"]], AHORA + timedelta(hours=4), lambda x: "ok")
    assert "Glaciar partido" in t and "Sin leer" in t


def _gkg(url, titulo, idioma, temas):
    c = [""] * 27
    c[4], c[8], c[9], c[25], c[26] = url, temas, "1#Indonesia#ID", f"srclc:{idioma};eng:x", f"<PAGE_TITLE>{titulo}</PAGE_TITLE>"
    return "\t".join(c)


def test_gdelt():
    """1-1-2027: ficheros de 15 minutos; el más nuevo puede no estar, y solo se lee lo posterior a la última pasada."""
    agua = "NATURAL_DISASTER_FLOOD,40;TAX_X,90"
    fich = "\n".join([_gkg("https://kompas.com/a", "Paus terdampar di Jawa", "ind", "TAX_WORLDMAMMALS_WHALE,10;TAX_WORLDMAMMALS_WHALE,80"),
                      _gkg("https://otra.co.id/a", "Paus terdampar di Jawa", "ind", agua), _gkg("https://x.de/a", "Politik und Hund", "deu", "TAX_WORLDMAMMALS_DOG,10"),
                      _gkg("https://x.de/b", "Lange Rede", "deu", "NATURAL_DISASTER_FLOOD,4000"), _gkg("https://y.mx/a", "Inundaciones graves", "spa", agua), "rota"])
    pedidas = []
    def leer(u):
        pedidas.append(u)
        if "090000" in u:
            raise OSError("404")
        return fich
    its, e, hasta = P.de_gdelt(AHORA, None, leer)
    assert len(its) == 1 and its[0]["lang"] == "id" and its[0]["carril"] == "idiomas" and len(pedidas) == 5
    assert "error" in e["GDELT 09:00"] and hasta == (AHORA - timedelta(minutes=15)).isoformat()
    pedidas.clear()
    P.de_gdelt(AHORA + timedelta(minutes=15), hasta, leer)
    assert len(pedidas) == 2      # las 09:15 y las 09:00, que antes no estaba


def test_medios_de_espana_por_dominio_entero():
    es = lambda d, m="": P.es_de_espana_medio({"dom": d, "medio": m})  # noqa: E731
    assert es("as.com") and es("marca.com") and es("tiempo.com") and es("elpais.com") and es("cadena.ser.es") and es("infobae.com/espana") and es("motor.elpais.com")
    assert not es("kompas.com") and not es("eltiempo.com") and not es("", "Copernicus") and not es("bbc.co.uk")
