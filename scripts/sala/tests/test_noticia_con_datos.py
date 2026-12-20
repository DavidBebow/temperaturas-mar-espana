"""Pruebas de scripts/sala/noticia_con_datos.py (8-12-2026)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import noticia_con_datos as N  # noqa: E402

AHORA = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)

PORTADA = {
    "hoy": {"casillas": [
        {"id": "lluvia_7", "texto": "Polinyà de Xúquer (Valencia) suma 112 mm en los últimos 7 días, la mayor lluvia de España.",
         "valor": "112 mm", "etiqueta": "Mayor lluvia de 7 días", "fuente": "AEMET", "enlace": "/lluvias/"},
        {"id": "extremos", "texto": "Máxima de la red de AEMET: 25,0 °C en Santa Cruz de Tenerife; mínima, −6,9 °C en Granada.",
         "valor": "25,0 °C / −6,9 °C", "etiqueta": "Extremos de ayer", "fuente": "AEMET"}]},
    "otras": {"piezas": [{"id": "emb", "titular": "Los embalses españoles guardan 32.782 hm³, el 58,5 % de su capacidad",
                          "linea": "12 puntos por encima de la media de diez años.", "kicker": "MITECO", "enlace": "/embalses-espana/",
                          "cifra_grande": {"n": "58,5 %", "l": "reserva"}}]},
}


def _it(i, t, horas, o=None, lug=None, liso=None):
    return {"id": f"i{i}", "t": t, "o": o, "u": f"https://medio.es/{i}", "m": "Medio", "lang": "es", "s": 5,
            "d": (AHORA - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ"), "lug": lug, "liso": liso}


ITEMS = [_it(1, "El agujero de la capa de ozono de 2026 se ha cerrado", 2),
         _it(2, "Europa vive un otoño de lluvias torrenciales", 3),
         _it(3, "La sequía amenaza los embalses de España", 4, liso="ES"),
         _it(4, "Inundaciones en Valencia", 50)]


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Path(self.tmp.name)
        (self.r / "estado").mkdir()
        (self.r / "docs" / "prensa").mkdir(parents=True)
        (self.r / "estado" / "clima_directo.json").write_text(json.dumps({"items": ITEMS}), encoding="utf-8")
        (self.r / "docs" / "prensa" / "portada.json").write_text(json.dumps(PORTADA), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_candidatos(self):
        h = N.hechos_de_portada(PORTADA)
        c = N.candidatos(ITEMS, h, AHORA, set())
        self.assertEqual([x["it"]["id"] for x in c], ["i3", "i2"])   # ozono sin tema; el de 50 h, viejo
        self.assertTrue(c[0]["espana"])

    def test_verificar_cifras(self):
        h = N.hechos_de_portada(PORTADA)
        bueno = {"titulo": "Los embalses, al 58,5 %", "entradilla": "", "lo_que_ha_pasado": "Según el medio, la sequía…",
                 "nuestros_datos": ["Guardan 32.782 hm³, 12 puntos sobre la media de diez años."]}
        self.assertEqual(N.verificar(bueno, h, ""), [])
        malo = dict(bueno, nuestros_datos=["Están al 40 % en Murcia."])
        self.assertTrue(N.verificar(malo, h, ""))

    def test_pasada_dos_al_dia_y_no_repite(self):
        hechos_usados = []

        def ia(c, hechos):
            hechos_usados.append(c["it"]["id"])
            return {"titulo": "T " + c["it"]["id"], "entradilla": "e", "lo_que_ha_pasado": "x", "nuestros_datos": ["y"],
                    "_hechos": hechos[:1], "_modelo": "prueba"}, "ok"

        pub = []
        r = N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: pub.append(it["id"]) or {"id": 7, "editar": "u"})
        self.assertEqual(len(r["creados"]), 2)
        self.assertEqual(pub, ["i3", "i2"])
        r2 = N.pasada(self.r, AHORA + timedelta(hours=3), ia=ia, publicar=lambda o, it: {"id": 8})
        self.assertEqual(r2["motivo"], "ya hay dos borradores hoy")
        est = json.loads((self.r / "docs" / "prensa" / "noticias" / "con_datos.json").read_text(encoding="utf-8"))
        self.assertEqual(len(est["dias"]["2026-12-08"]["borradores"]), 2)

    def test_descarte_no_se_reintenta(self):
        llamadas = []

        def ia(c, hechos):
            llamadas.append(c["it"]["id"])
            return None, "sin ángulo"

        N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: {"id": 1})
        N.pasada(self.r, AHORA + timedelta(hours=1), ia=ia, publicar=lambda o, it: {"id": 1})
        self.assertEqual(llamadas, ["i3", "i2"])

    def test_prueba_sin_tope_ni_estado(self):
        def ia(c, hechos):
            return {"titulo": "T", "entradilla": "e", "lo_que_ha_pasado": "x", "nuestros_datos": ["y"], "_hechos": hechos[:1]}, "ok"

        pub = []
        N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: {"id": 1})
        N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: {"id": 1})
        r = N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: pub.append(o["titulo"]) or {"id": 2}, prueba=True)
        self.assertEqual(pub, ["PRUEBA · T"])
        self.assertEqual(len(r["creados"]), 1)

    def test_prueba_con_titular_de_ejemplo(self):
        vistos = []

        def ia(c, hechos):
            vistos.append(c["it"]["id"])
            if c["it"]["id"] != "prueba":
                return None, "sin ángulo"
            return {"titulo": "T", "entradilla": "e", "lo_que_ha_pasado": "x", "nuestros_datos": ["y"], "_hechos": hechos[:1]}, "ok"

        pub = []
        r = N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: pub.append(o["titulo"]) or {"id": 5}, prueba=True)
        self.assertEqual(vistos[-1], "prueba")
        self.assertEqual(pub, ["PRUEBA · T"])
        self.assertEqual(len(r["creados"]), 1)
        r2 = N.pasada(self.r, AHORA, ia=ia, publicar=lambda o, it: {"id": 6})   # una pasada normal nunca usa el de ejemplo
        self.assertEqual(r2["creados"], [])

    def test_avisa_publicadas_una_vez(self):
        import os
        from unittest import mock
        est = {"dias": {"2026-12-09": {"borradores": [{"post": 1}, {"post": 2}, {"post": 3}, {"post": 4}]}}}
        estados = {1: {"status": "publish", "link": "https://calentamientoglobal.es/una/", "title": {"raw": "Una &amp; otra"}},
                   2: {"status": "draft", "link": "https://calentamientoglobal.es/?p=2"},
                   3: {"status": "publish", "link": "https://calentamientoglobal.es/"},   # sin dirección: no se manda
                   4: {"status": "publish", "link": "https://calentamientoglobal.es/cuatro/", "meta": {"cg_ncd_avisada": "x"}}}

        def wp(metodo, ruta, datos=None):
            return estados[int(ruta.split("/")[1].split("?")[0])]

        enviados = []

        class R:
            def __init__(self, req):
                enviados.append(json.loads(req.data))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok":true}'

        with mock.patch.object(N, "_wp", wp), mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_CHAT_ID": "1"}), \
                mock.patch.object(N.urllib.request, "urlopen", lambda req, timeout=0: R(req)):
            self.assertEqual(N.avisar_publicadas(est), [1])
            self.assertEqual(N.avisar_publicadas(est), [])
        self.assertEqual(len(enviados), 1)
        self.assertIn("Una &amp; otra", enviados[0]["text"])
        self.assertEqual(enviados[0]["reply_markup"]["inline_keyboard"][0][0]["url"], "https://calentamientoglobal.es/una/")
        self.assertEqual(est["dias"]["2026-12-09"]["borradores"][3]["avisada"], "wordpress")
        self.assertNotIn("avisada", est["dias"]["2026-12-09"]["borradores"][1])

    def test_html(self):
        h = N.hechos_de_portada(PORTADA)
        o = {"titulo": "t", "entradilla": "e", "lo_que_ha_pasado": "Según el medio, <b>x</b>", "nuestros_datos": ["y"], "_hechos": h}
        html = N.montar_html(o, ITEMS[2])
        self.assertIn("&lt;b&gt;", html)
        self.assertIn('href="https://medio.es/3"', html)
        self.assertIn("https://calentamientoglobal.es/embalses-espana/", html)

    def test_borrador_con_botones_y_telegram(self):
        import os
        from unittest import mock
        h = N.hechos_de_portada(PORTADA)
        o = {"titulo": "Los embalses, al 58,5 %", "entradilla": "e", "lo_que_ha_pasado": "Según el medio, x", "nuestros_datos": ["y" * 50],
             "seo_titulo": "s", "seo_descripcion": "d", "_hechos": h}
        llamadas = []

        def wp(metodo, ruta, datos=None):
            llamadas.append((metodo, ruta, datos))
            if ruta.startswith("categories"):
                return [{"id": 408}]
            return {"id": 99, "meta": {"cg_ncd_huella": datos["meta"]["cg_ncd_huella"]}}

        enviados = []

        class R:
            def __init__(self, req):
                enviados.append(json.loads(req.data))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok":true}'

        with mock.patch.object(N, "_wp", wp), mock.patch.object(N, "subir_imagen", lambda o: None), mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_CHAT_ID": "1"}), \
                mock.patch.object(N.urllib.request, "urlopen", lambda req, timeout=0: R(req)):
            b = N.crear_borrador(o, ITEMS[2])
        clave = b["publicar"].split("t=")[1]
        huella = llamadas[1][2]["meta"]["cg_ncd_huella"]
        import hashlib
        self.assertEqual(hashlib.sha256(clave.encode()).hexdigest(), huella)
        self.assertEqual(llamadas[1][2]["categories"], [408])
        self.assertEqual(llamadas[1][2]["status"], "draft")
        self.assertEqual(b["telegram"], "enviado")
        botones = enviados[-1]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([x["text"] for x in botones], ["✅ Publicar", "✏️ Editar", "🗑 Descartar"])
        self.assertIn("<b>Los embalses, al 58,5 %</b>", enviados[0]["text"])
        self.assertIn("Qué dicen nuestros datos", enviados[0]["text"])

    def test_imagen_destacada_y_metas_seo(self):
        import os
        from unittest import mock
        h = N.hechos_de_portada(PORTADA)
        o = {"titulo": "Los embalses, al 58,5 %", "entradilla": "e", "lo_que_ha_pasado": "Según el medio, x", "nuestros_datos": ["y" * 50],
             "seo_titulo": "s", "seo_descripcion": "d", "seo_palabra_clave": "embalses españa", "_hechos": h}
        llamadas = []

        def wp(metodo, ruta, datos=None):
            llamadas.append((metodo, ruta, datos))
            if ruta.startswith("categories"):
                return [{"id": 408}]
            if ruta.startswith("media"):
                return {"id": 7}
            return {"id": 99, "meta": dict(datos["meta"])}

        fotos = []

        class R:
            def __init__(self, req):
                if req.full_url.endswith("sendPhoto"):
                    fotos.append(json.loads(req.data))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok":true}'

        with mock.patch.object(N, "_wp", wp), mock.patch.object(N, "subir_imagen", lambda o: {"id": 7, "url": "https://x/i.png"}), \
                mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_CHAT_ID": "1"}), \
                mock.patch.object(N.urllib.request, "urlopen", lambda req, timeout=0: R(req)):
            b = N.crear_borrador(o, ITEMS[2])
        post = [d for m, r, d in llamadas if r == "posts"][0]
        self.assertEqual(post["featured_media"], 7)
        self.assertEqual(post["meta"]["rank_math_focus_keyword"], "embalses españa")
        self.assertEqual(post["meta"]["rank_math_title"], "s")
        self.assertTrue(b["metas_seo"])
        self.assertIn(("POST", "media/7", {"post": 99}), llamadas)
        self.assertEqual(fotos[0]["photo"], "https://x/i.png")

    def test_genera_imagen(self):
        import imagen_noticia as I
        from PIL import Image
        casos = {"Los embalses españoles inician diciembre al 58,5 % de su capacidad": "agua",
                 "El Mediterráneo sigue 1,2 °C por encima de lo normal": "mar",
                 "Polinyà de Xúquer suma 112 mm en siete días": "lluvia",
                 "2026 se sitúa como el año más cálido en 25 de 41 capitales españolas": "calor"}
        for tit, tema in casos.items():
            self.assertEqual(I.tema_de({"titulo": tit}), tema)
        self.assertEqual(I.tema_de({"titulo": "Un titular sin pistas", "_temas": ["lluvia"]}), "lluvia")
        ruta = I.generar({"titulo": "Los embalses españoles inician diciembre al 58,5 % de su capacidad " * 2}, self.r / "i.jpg")
        with Image.open(ruta) as im:
            self.assertEqual(im.size, (1600, 900))
            self.assertEqual(im.format, "JPEG")
        self.assertTrue(I.texto_alt({"titulo": "Los embalses, al 58,5 %"}).startswith("Agua y embalses: "))
        # 20-12: escena por el título y tope de 100 KB
        self.assertLessEqual(ruta.stat().st_size, I.PESO_MAX)
        for tit, tema, escena in (("Nepal rechazó la ayuda exterior tras la riada glaciar", "planeta", "riada"),
                                  ("Los incendios de Sudamérica provocaron la mayor subida de CO₂", "planeta", "incendio"),
                                  ("Quitar el azufre a los barcos calentó el planeta", "planeta", "mar"),
                                  ("Drones térmicos localizan 54 canguros arborícolas", "fauna", "bosque"),
                                  ("Un titular sin pistas", "planeta", "horizonte")):
            self.assertEqual(I.escena_de({"titulo": tit, "_tema": tema}), escena)
        for escena in I.ESCENAS:
            r = I.generar({"titulo": "Un titular de prueba bastante largo para ocupar varias líneas de la imagen", "_escena": escena}, self.r / f"{escena}.jpg")
            self.assertLessEqual(r.stat().st_size, I.PESO_MAX)

    def test_ampliacion_con_historia_tabla_y_embalses(self):
        d = self.r / "docs"
        (d / "prensa" / "noticias" / "historias").mkdir(parents=True)
        (d / "prensa" / "g").mkdir(parents=True)
        (d / "prensa" / "noticias" / "historias" / "n1.json").write_text(json.dumps({
            "metodo": "Se compara cada capital con su serie.", "limites": ["AEMET valida con retraso"],
            "pagina": "https://calentamientoglobal.es/cambio-climatico-por-provincias/",
            "hechos": [{"id": "a", "dice": "El mayor margen es el de Vitoria: 21,47 °C frente a 20,34 °C en 2022."}],
            "provincias": {"28": {"provincia": "Madrid", "slug": "madrid", "puntos": 100,
                                  "hechos": [{"dice": "Madrid registra 23,06 °C, el más alto de su serie de 100 años."}]}}}), encoding="utf-8")
        (d / "prensa" / "g" / "t.csv").write_text('lugar,valor,referencia,unidad\n"Madrid",23.06,22.911,°C\n"Zamora",22.86,22.53,°C\n'
                                                  '"León",19.91,19.83,°C\n', encoding="utf-8")
        (d / "embalses.json").write_text(json.dumps({"fuente": "MITECO", "fecha_legible": "01/12/2026",
            "nacional": {"total_embalses": 375, "capacidad_total_hm3": 56038.0},
            "provincias": [{"nombre": f"P{i}", "pct": 10.0 + 5 * i, "pct_hace_1a": 30.0, "pct_media_10a": 40.0} for i in range(12)]}), encoding="utf-8")
        portada = {"datos_del_dia": [
            {"id": "x", "tipo": "marco_nacional", "titular": "Lo que va de 2026 es el más cálido en 25 capitales", "entradilla": "En 25 de 41.",
             "fuente": "AEMET", "noticia_id": "n1", "grafico": {"csv": "prensa/g/t.csv"}, "cifras": [{"n": "25 de 41", "l": "capitales"}]},
            {"id": "y", "tipo": "embalses", "titular": "La reserva de agua de España se sitúa al 58,5 %", "entradilla": "Son 32.782 hm³.",
             "fuente": "MITECO"}]}
        hs = N.ampliar(N.hechos_de_portada(portada), self.r)
        c = hs[0]
        self.assertEqual(c["historia"], "prensa/noticias/historias/n1.json")
        self.assertEqual(len(c["detalle"]), 1)
        self.assertEqual(c["territorios"][0]["lugar"], "Madrid")
        self.assertEqual(c["tabla"]["cabecera"], ["Capital", "Este año", "Registro anterior", "Diferencia"])
        self.assertEqual(c["tabla"]["filas"][0], ["Madrid", "23,06 °C", "22,91 °C", "+0,15 °C"])
        e = hs[1]
        self.assertEqual(len(e["tabla"]["filas"]), 12)
        self.assertTrue(any("375 embalses" in x["dice"] for x in e["detalle"]))
        n = len(e["detalle"])
        N.ampliar(hs, self.r)                      # repetir no duplica
        self.assertEqual(len(e["detalle"]), n)
        o = {"titulo": "2026, el más cálido en 25 de 41 capitales", "entradilla": "En 25 de 41.", "claves": ["Vitoria: 21,47 °C."],
             "lo_que_ha_pasado": "Según el medio, x.", "nuestros_datos": ["Madrid registra 23,06 °C."], "contexto": ["En 2022 fueron 20,34 °C."],
             "territorios": ["Madrid, 100 años de serie."], "preguntas": [{"p": "¿Cuántas?", "r": "25 de 41."}], "_hechos": [c]}
        self.assertEqual(N.verificar(o, [c], "Titular"), [])
        o["contexto"] = ["Fueron 99,9 °C."]
        self.assertTrue(N.verificar(o, [c], "Titular"))
        o["contexto"] = ["En 2022 fueron 20,34 °C."]
        h = N.montar_html(o, ITEMS[2])
        for trozo in ("<h2>Las claves</h2>", "<h2>Los datos, uno a uno</h2>", "<td>23,06 °C</td>", "<h2>El dato en contexto</h2>",
                      "<h2>Por territorios</h2>", "/cambio-climatico-en-madrid/", "Se compara cada capital", "<h3>Los límites del dato</h3>",
                      "<summary>¿Cuántas?</summary>", 'class="cgn-cifras"', "<td>+0,15 °C</td>", "<!-- wp:html -->"):
            self.assertIn(trozo, h)
        self.assertTrue(any("Preguntas y respuestas" in t for t in N.texto_telegram(o, ITEMS[2])))
        self.assertNotIn("<style", h)                      # el CSS vive en la web, no en la entrada
        self.assertNotIn("style=", h)
        self.assertIn('<div class="cgn cgn--calor">', h)
        otro = {"id": "z", "dice": "Otro hecho de 2022 con 20,34 °C.", "fuente": "AEMET", "cifra": {"n": "7 de 9", "l": "otra"},
                "metodo": "Método del otro.", "tabla": {"titulo": "Otra tabla", "cabecera": ["A", "B"], "filas": [["x", "1"]], "pie": ""}}
        o["_hechos"] = [otro, c]                           # el del titular («25 de 41») pasa delante
        h = N.montar_html(o, ITEMS[2])
        self.assertLess(h.index("<b>25 de 41</b>"), h.index("<b>7 de 9</b>"))
        self.assertIn("<h2>Los datos, uno a uno</h2>", h)
        self.assertNotIn("Otra tabla", h)
        self.assertNotIn("Método del otro.", h)


if __name__ == "__main__":
    unittest.main()
