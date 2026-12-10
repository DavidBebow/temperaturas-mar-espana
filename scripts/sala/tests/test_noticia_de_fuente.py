"""Pruebas de las noticias escritas desde la fuente original (fauna y clima en el mundo)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import noticia_de_fuente as F  # noqa: E402

AHORA = datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc)
ESTUDIO = ("<html><title>Gray whale decline linked to Arctic warming</title><article><p>" + " ".join([
    "Researchers counted eastern North Pacific gray whales (<i>Eschrichtius robustus</i>) along the migration route.",
    "The population fell from 27,000 animals in 2016 to 14,500 in 2023, a decline the authors link to less sea ice in the Arctic,",
    "which reduces the amphipods the whales feed on. Sea ice cover in the feeding grounds dropped 40 percent.",
    "The study, published in Science, analysed 55 years of counts."] * 4) + "</p></article></html>")
MEDIO = ('<html><article><p>Gray whales are starving, a study in <a href="https://www.science.org/doi/10.1126/abc">Science</a> says. '
         + "The population fell from 27,000 to 14,500 animals as Arctic sea ice shrank by 40 percent. " * 12 + "</p></article></html>")
RED = {
    "https://www.theguardian.com/environment/2026/dec/10/gray-whales": MEDIO,
    "https://www.science.org/doi/10.1126/abc": ESTUDIO,
    "https://api.gbif.org/v1/species/match?kingdom=Animalia&name=Eschrichtius%20robustus":
        json.dumps({"matchType": "EXACT", "rank": "SPECIES", "confidence": 99, "usageKey": 2440704, "canonicalName": "Eschrichtius robustus"}),
    "https://api.gbif.org/v1/occurrence/search?taxonKey=2440704&country=ES&limit=0": json.dumps({"count": 3}),
    "https://api.gbif.org/v1/occurrence/search?taxonKey=2440704&limit=0": json.dumps({"count": 51234}),
    "https://api.gbif.org/v1/species/2440704/iucnRedListCategory": json.dumps({"code": "LC"}),
    "https://api.gbif.org/v1/species/2440704/vernacularNames?limit=200": json.dumps({"results": [{"language": "spa", "vernacularName": "Ballena gris"}]}),
}


def leer(url, **_):
    if url not in RED:
        raise OSError("404 " + url)
    return RED[url]


BUENA = {
    "usar": True, "titulo": "La ballena gris del Pacífico pasa de 27.000 a 14.500 ejemplares mientras se reduce el hielo ártico",
    "entradilla": "Un estudio relaciona la caída de la población, de 27.000 a 14.500 animales, con la pérdida de hielo marino.",
    "cifras": [{"n": "14.500", "l": "ballenas grises en 2023"}, {"n": "40 %", "l": "menos hielo marino en la zona de alimentación"}],
    "claves": ["La población bajó de 27.000 animales en 2016 a 14.500 en 2023.", "El hielo marino cayó un 40 %."],
    "que_ha_pasado": "Un equipo de investigadores publica en Science un recuento de la ballena gris del Pacífico nororiental.",
    "cuerpo": [("Según el estudio, los investigadores contaron las ballenas a lo largo de su ruta de migración durante 55 años "
                "y vieron que la población ha caído con fuerza en la última década, algo que los autores describen con detalle. ") * 2] * 4,
    "por_que_importa": [("Los autores relacionan el descenso con la menor cobertura de hielo marino en el Ártico, que reduce los "
                         "anfípodos de los que se alimentan estos animales en sus zonas de alimentación del norte. ") * 2],
    "en_espana": ["GBIF reúne 3 registros de la especie en España, de los 51.234 que tiene en el mundo. La UICN la clasifica en «Preocupación menor»."],
    "preguntas": [{"p": "¿Cuántas quedan?", "r": "Unas 14.500 en 2023."}],
    "seo_titulo": "La ballena gris cae a 14.500 ejemplares", "seo_descripcion": "Un estudio lo relaciona con el hielo ártico.",
    "seo_palabra_clave": "ballena gris"}


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = Path(self.t.name)
        (self.r / "estado").mkdir()
        (self.r / "docs" / "prensa").mkdir(parents=True)
        self.items = [
            {"id": "a", "t": "Las ballenas grises pasan hambre por el calentamiento del Ártico", "o": "Gray whales are starving as the Arctic warms",
             "u": "https://www.theguardian.com/environment/2026/dec/10/gray-whales", "m": "Guardian Environment", "dom": "theguardian.com",
             "lang": "en", "s": 6, "d": "2026-12-10T18:00:00Z"},
            {"id": "b", "t": "La UE aprueba una nueva ley de permisos", "o": None, "u": "https://x.es/1", "m": "EFEverde", "dom": "efeverde.com",
             "lang": "es", "s": 9, "d": "2026-12-10T18:00:00Z"},
            {"id": "c", "t": "Un día en la vida de un pingüino | First Dog on the Moon", "o": None,
             "u": "https://www.theguardian.com/commentisfree/picture/x", "m": "Guardian Environment", "dom": "theguardian.com", "lang": "en",
             "s": 9, "d": "2026-12-10T18:00:00Z"},
            {"id": "d", "t": "Ola de calor sin precedentes en Australia", "o": "Unprecedented heatwave in Australia", "u": "https://www.theguardian.com/y",
             "m": "Guardian Environment", "dom": "theguardian.com", "lang": "en", "s": 5, "d": "2026-12-10T18:00:00Z"},
            {"id": "e", "t": "Ola de calor histórica en Andalucía", "o": None, "u": "https://efeverde.com/z", "m": "EFEverde", "dom": "efeverde.com",
             "lang": "es", "s": 8, "d": "2026-12-10T18:00:00Z"},
            {"id": "f", "t": "Los osos polares pierden hielo", "o": None, "u": "https://naturalnews.com/q", "m": "naturalnews.com", "dom": "naturalnews.com",
             "lang": "en", "s": 9, "d": "2026-12-10T18:00:00Z"}]
        (self.r / "estado" / "clima_directo.json").write_text(json.dumps({"items": self.items}), encoding="utf-8")
        (self.r / "docs" / "prensa" / "portada.json").write_text(json.dumps({"datos_del_dia": [
            {"id": "m", "tipo": "mediterraneo", "titular": "El Mediterráneo español está 1,9 °C por encima de lo normal", "entradilla": "Dato del mar.",
             "fuente": "Copernicus Marine"}]}), encoding="utf-8")

    def tearDown(self):
        self.t.cleanup()

    def test_candidatos(self):
        cs = F.candidatos(self.items, AHORA, set())
        self.assertEqual([c["it"]["id"] for c in cs], ["a", "d"])          # sin política, viñetas, lo de España ni medios dudosos
        self.assertEqual([c["tipo"] for c in cs], ["fauna", "planeta"])
        self.assertEqual(F.candidatos(self.items, AHORA, {"a", "d"}), [])

    def test_fuente_original_y_especie(self):
        fs = F.fuentes_originales(MEDIO, "https://www.theguardian.com/environment/2026/dec/10/gray-whales", leer)
        self.assertEqual(fs[0]["dominio"], "science.org")
        self.assertIn("27,000", fs[0]["texto"])
        self.assertFalse(F.es_primaria("https://www.theguardian.com/x"))
        # una revista que no está en la lista vale si su texto es el de un estudio; otro medio, nunca
        pag = ('<article>' + 'x ' * 900 + '<a href="https://recordsofzsi.com/a/1">estudio</a> <a href="https://www.bbc.com/n">BBC</a></article>')
        red = {"https://recordsofzsi.com/a/1": "<title>Records</title><article>Abstract. " + "A new species et al. " * 80 + "</article>",
               "https://www.bbc.com/n": "<article>Abstract " + "news " * 400 + "</article>"}
        fs2 = F.fuentes_originales(pag, "https://es.mongabay.com/x", lambda u, **_: red[u])
        self.assertEqual([f["dominio"] for f in fs2], ["recordsofzsi.com"])
        esp = F.especie_de(fs, leer)
        self.assertEqual(esp["nombre"], "Eschrichtius robustus")
        hs = F.hechos_gbif(esp, leer)
        self.assertIn("3 registros de Eschrichtius robustus en España", hs[0]["dice"])
        self.assertIn("«Preocupación menor»", hs[1]["dice"])
        self.assertIn("ballena gris", hs[2]["dice"])

    def test_verificacion(self):
        fs = F.fuentes_originales(MEDIO, "https://www.theguardian.com/environment/2026/dec/10/gray-whales", leer)
        esp = F.hechos_gbif(F.especie_de(fs, leer), leer)
        medio = F.a_texto(MEDIO)
        self.assertEqual(F.verificar(BUENA, fs, medio, esp, "titular", AHORA), [])
        mala = dict(BUENA, cuerpo=BUENA["cuerpo"] + ["Además, murieron 999 crías."])
        self.assertTrue(any("999" in x for x in F.verificar(mala, fs, medio, esp, "titular", AHORA)))
        mala = dict(BUENA, en_espana=["En España hay 27.000 ballenas."])            # cifra de la fuente, no de los hechos de España
        self.assertTrue(any("en_espana" in x for x in F.verificar(mala, fs, medio, esp, "titular", AHORA)))
        mala = dict(BUENA, titulo="La ballena gris pierde 55 años de recuentos")     # el 55 solo está en una fuente
        self.assertTrue(any("dos fuentes" in x for x in F.verificar(mala, fs, medio, esp, "titular", AHORA)))
        copia = dict(BUENA, cuerpo=BUENA["cuerpo"] + ["The population fell from 27,000 animals in 2016 to 14,500 in 2023, a decline."])
        self.assertTrue(any("copiada" in x for x in F.verificar(copia, fs, medio, esp, "titular", AHORA)))
        self.assertEqual(F._digitos("1,234 y 1.234; 3.5 °C en 2022, 2017"), {"1234", "35", "2022", "2017"})

    def test_pasada_completa(self):
        publicados = []

        def publicar(o, it):
            publicados.append(o)
            return {"id": 77, "editar": "e", "telegram": "ok"}

        r = F.pasada(self.r, AHORA, leer=leer, ia=lambda s, u: (json.dumps(BUENA), "prueba", None), publicar=publicar)
        self.assertEqual(len(r["creados"]), 1)
        o = publicados[0]
        self.assertEqual((o["_tema"], o["_categoria"]), ("fauna", "animales"))
        for trozo in ('<div class="cgn cgn--fauna">', "<h2>¿Y en España?</h2>", "Ver la fuente original", "science.org", "Ficha de la especie en GBIF",
                      "por donde nos llegó la noticia"):
            self.assertIn(trozo, o["_html"])
        self.assertNotIn("<style", o["_html"])
        self.assertTrue(any("¿Y en España?" in b for b in o["_telegram"]))
        est = json.loads((self.r / "docs" / "prensa" / "noticias" / "de_fuente.json").read_text())
        self.assertEqual(est["dias"]["2026-12-10"]["borradores"][0]["post"], 77)
        r2 = F.pasada(self.r, AHORA, leer=leer, ia=lambda s, u: (json.dumps(BUENA), "prueba", None), publicar=publicar)
        self.assertEqual(r2["motivo"], "ya hay un borrador de este tipo hoy")         # uno al día

    def test_sin_fuente_original_no_hay_noticia(self):
        red = dict(RED)
        red["https://www.theguardian.com/environment/2026/dec/10/gray-whales"] = "<html><article><p>" + "Sin enlaces. " * 200 + "</p></article></html>"
        r = F.pasada(self.r, AHORA, leer=lambda u, **_: red[u] if u in red else (_ for _ in ()).throw(OSError("404")),
                     ia=lambda s, u: (json.dumps(BUENA), "prueba", None), publicar=lambda o, it: {"id": 1})
        self.assertEqual(r["creados"], [])
        self.assertTrue(any("sin fuente original" in d["motivo"] for d in r["descartes"]))


if __name__ == "__main__":
    unittest.main()
