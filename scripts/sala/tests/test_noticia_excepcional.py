"""Pruebas de noticia_excepcional.py sin red ni API (todo simulado)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import noticia_excepcional as X  # noqa: E402
import primicias as P  # noqa: E402

AHORA = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)
TIT = "El hielo marino antártico marca el 22 de diciembre su extensión más baja para esa fecha desde 1978: 7,1 millones de km²"
PIEZA = {"clave": '["glo:antarctic", "glo:antarctic", "2026-12-22"]', "id": "almacen-r13-glo-antarctic-2026-12-22", "tipo": "record_fecha",
         "titular": TIT, "entradilla": "", "cifras": [{"n": "7.097", "l": "miles de km² de hielo marino antártico el 22 de diciembre"}],
         "corte": "2026-12-22", "calidad": "validado", "fuente": "", "ambito": "global", "puntos": 78.8, "emergencia": False,
         "invalidar": "la extensión diaria se revisa en días posteriores; NSIDC publica su propia serie", "sello": "excepcional",
         "sello_explica": "Cumple los cinco criterios de la mesa.", "familia": "records", "nota": None, "noticia_id": None}
SEG = ("The National Snow and Ice Data Center tracks Antarctic sea ice extent every day since 1978 with satellite passive microwave "
       "data. Antarctic sea ice has been well below the 1981 to 2010 average during December. ") * 6


def portada(*piezas, dato=None):
    return {"dato_del_dia": dato or {"sello": "dato_del_dia", "titular": "Otro dato", "cifras": [{"n": "1"}], "corte": "2026-12-22"},
            "mas_historias": list(piezas)}


def llamar(modelo, sistema, msgs, max_tokens=4000, herramientas=None, timeout=300):
    assert "NOTICIA PROPIA" in sistema.upper() and "primer puesto" in sistema
    assert "nuestro dato es el número 0" in msgs[0]["content"]
    o = {"usar": True, "motivo": "", "segunda_fuente": {"url": "https://nsidc.org/x", "medio": "NSIDC"},
         "titulo": "El hielo marino antártico, en su extensión más baja para un 22 de diciembre desde 1978",
         "entradilla": "El hielo que rodea la Antártida ocupaba el 22 de diciembre 7,1 millones de km², el valor más bajo para esa fecha desde 1978, según nuestro observatorio.",
         "cifras": [{"n": "7,1 millones de km²", "l": "extensión el 22 de diciembre"}], "claves": ["Mínimo para la fecha", "Serie desde 1978", "Dato validado"],
         "que_ha_pasado": "El hielo marino antártico marcó el 22 de diciembre su extensión más baja para esa fecha de la serie, según nuestro seguimiento diario.",
         "cuerpo": ["Párrafo con el detalle de la medición por satélite y el contexto que aporta el organismo que publica la serie diaria " * 4] * 5,
         "titulo_clima": "Por qué el hielo que rodea la Antártida lleva años en mínimos",
         "por_que_importa": ["El hielo marino antártico está por debajo de la media de referencia según el organismo que lo vigila a diario " * 2],
         "en_espana": ["El dato es del conjunto del océano Antártico: 7,1 millones de km² el 22 de diciembre, el más bajo para esa fecha desde 1978."],
         "hechos_usados": [0], "preguntas": [{"p": "¿Quién lo mide?", "r": "Se mide con satélites a diario."}] * 3,
         "herramientas": [], "grafico": "", "escena": "horizonte",
         "seo_titulo": "Hielo marino antártico: mínimo para la fecha", "seo_descripcion": "x", "seo_palabra_clave": "hielo marino antártico"}
    contenido = [{"type": "web_fetch_tool_result", "content": {"type": "web_fetch_result", "url": "https://nsidc.org/x",
                  "content": {"type": "document", "title": "NSIDC", "source": {"type": "text", "data": SEG}}}},
                 {"type": "text", "text": json.dumps(o, ensure_ascii=False)}]
    return {"content": contenido}, 0.45


def monta(tmp_path, p):
    (tmp_path / "docs/prensa").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs/prensa/portada.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")


def test_candidatas_solo_excepcional_reciente_y_sin_avisos():
    aviso = {**PIEZA, "clave": "a", "titular": "Aviso rojo por fenómenos costeros en 11 zonas de A Coruña", "emergencia": True}
    vieja = {**PIEZA, "clave": "v", "corte": "2026-12-10"}
    seguimiento = {**PIEZA, "clave": "s", "sello": "en_seguimiento"}
    bs, fs = X.candidatas(portada(PIEZA, aviso, vieja, seguimiento), {}, AHORA)
    assert [b["clave"] for b in bs] == [PIEZA["clave"]]
    assert {f["clave"] for f in fs} == {"a", "v"}


def test_la_misma_historia_no_se_repite_en_una_semana():
    manana = {**PIEZA, "clave": '["glo:antarctic", "glo:antarctic", "2026-12-23"]', "corte": "2026-12-23"}
    est = {"historias": {X._historia(PIEZA): "2026-12-22"}}
    bs, fs = X.candidatas(portada(manana), est, AHORA)
    assert not bs and "ya salió" in fs[0]["_motivo"]


def test_pasada_crea_un_borrador_y_no_repite(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "REDACTAR", True)
    monta(tmp_path, portada(PIEZA))
    monkeypatch.setattr(P, "herramientas", lambda raiz: [])
    hechos = lambda *a, **k: [{"dice": "Los embalses están al 57,2 % de su capacidad.", "fuente": "MITECO", "enlace": None}]  # noqa: E731
    creados = []

    def publicar(o, it):
        creados.append((o, it))
        return {"id": 123, "editar": "https://x/editar", "telegram": "ok"}
    antes = P.REDACCION
    r = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=llamar, publicar=publicar, leer_hechos=hechos)
    assert P.REDACCION == antes and X.NF._copiado.__name__ == "_copiado"   # el motor queda como estaba
    assert r["creados"] and r["creados"][0]["post"] == 123, r
    o, it = creados[0]
    assert o["_categoria"].startswith("categoria-clima-en-datos") and o["_tema"] == "planeta"
    assert "datos propios" in o["_telegram"][0] and "¿Y en España?" in o["_html"]
    assert it["u"] == "https://calentamientoglobal.es/prensa/"
    est = json.loads((tmp_path / X.ESTADO).read_text(encoding="utf-8"))
    assert est["dias"]["2026-12-23"]["gasto_usd"] == 0.45 and PIEZA["clave"] in est["claves"]
    # segunda pasada: misma pieza, nada que hacer y ni un céntimo
    r2 = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe llamar")),
                  publicar=publicar, leer_hechos=hechos)
    assert not r2["creados"] and r2["gasto_usd"] == 0.0 and len(creados) == 1


def test_sin_fuente_externa_no_sale_y_no_vuelve_a_gastar(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "REDACTAR", True)
    monta(tmp_path, portada(PIEZA))
    monkeypatch.setattr(P, "herramientas", lambda raiz: [])

    def sin_segunda(modelo, sistema, msgs, **k):
        d, g = llamar(modelo, sistema, msgs)
        return {"content": [b for b in d["content"] if b["type"] == "text"]}, g
    r = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=sin_segunda, publicar=lambda o, it: {"id": 1}, leer_hechos=lambda *a, **k: [])
    assert not r["creados"] and "segunda fuente" in r["descartes"][0]["motivo"]
    r2 = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=sin_segunda, publicar=lambda o, it: {"id": 1}, leer_hechos=lambda *a, **k: [])
    assert r2["gasto_usd"] == 0.0 and r2["motivo"]


def test_instrucciones_reutilizan_las_reglas_del_motor():
    t = X.instrucciones()
    assert "4. Título" in t and "12. «escena»" in t and "SIEMPRE el número de nuestro dato" in t
    assert "antes que nadie, una noticia del mundo" not in t


def test_por_defecto_solo_avisa_por_telegram_sin_api_y_sin_repetir(tmp_path):
    med = {**PIEZA, "titular": "El Mediterráneo, entre sus tres 21 de diciembre más cálidos: 17,1 °C", "sello": "dato_del_dia",
           "clave": json.dumps(["sst:med", "med", "2026-12-21"]), "id": "med", "puntos": 65}
    p = portada(PIEZA, dato=med)
    monta(tmp_path, p)
    enviados = []
    nunca = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe llamar a la API"))  # noqa: E731
    r = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=nunca, enviar=lambda t: enviados.append(t) or "enviado")
    assert len(r["propuestas"]) == 2 and r["gasto_usd"] == 0 and not r["creados"]
    assert "para elegir" in enviados[0] and "Dato del día" in enviados[0] and "Excepcional" in enviados[0]
    r2 = X.pasada(raiz=tmp_path, ahora=AHORA, llamar=nunca, enviar=lambda t: enviados.append(t) or "enviado")
    assert len(enviados) == 1 and not r2.get("propuestas")


def test_si_telegram_falla_se_reintenta(tmp_path):
    monta(tmp_path, portada(PIEZA))
    r = X.pasada(raiz=tmp_path, ahora=AHORA, enviar=lambda t: "")
    assert not r.get("propuestas")
    r2 = X.pasada(raiz=tmp_path, ahora=AHORA, enviar=lambda t: "enviado")
    assert len(r2["propuestas"]) == 2
