"""Pruebas de scripts/app_noticias.py (8-12-2026)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import app_noticias as A  # noqa: E402

AHORA = datetime(2026, 12, 8, 16, 0, tzinfo=timezone.utc)

PORTADA = {
    "fecha": "2026-12-08", "generado": "2026-12-08T15:08:48Z",
    "hoy": {"dato_hasta": "2026-12-08", "abre": None, "casillas": [
        {"id": "lluvia_7", "familia": "lluvia", "etiqueta": "Mayor lluvia de 7 días", "valor": "112 mm", "texto": "Polinyà de Xúquer (Valencia).",
         "fecha_dato": "2026-12-08", "provisional": False, "enlace": "/prensa/noticia/2026-12-08-lluvia-7-dias/"},
        {"id": "vacia"}]},
    "historia_semana": {"id": "g3", "titular": "En 9 de 44 estaciones…", "entradilla": "x " * 300, "cifras": [{"n": "9 de 44", "l": "estaciones"}],
                        "grafico": {"svg": "prensa/noticias/graficos/g3.svg"}, "enlace": "/prensa/noticia/g3/"},
    "otras": {"piezas": [{"id": "emb", "titular": "Embalses al 58,5 %", "cifra_grande": {"n": "58,5 %", "l": "reserva", "tono": "lluvia"},
                          "noticia_id": "2026-12-01-embalses"}, {"id": "sin_titular"}]},
    "tu_provincia": {"por_slug": {
        "murcia": {"nombre": "Murcia", "titular": "Murcia: 22 °C previstos", "cifras": [{"n": "22 °C", "l": "previstos"}],
                   "novedad": {"tipo": "nuevo_hoy"}, "enlaces": {"ficha": "/prensa/murcia/"}},
        "soria": {"nombre": "Soria"}}},
}


def _item(i, t, horas, o=None, lang="es", s=5.0):
    return {"id": str(i), "t": t, "o": o, "u": f"https://medio.es/{i}", "m": f"Medio {i}", "lang": lang, "c": "ciencia", "s": s,
            "d": (AHORA - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")}


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        (self.raiz / "estado").mkdir()
        items = [_item(1, "Reciente en español", 1), _item(2, "Traducido", 1, o="Original"), _item(3, "Viejo", 60),
                 _item(4, "Otro", 3), _item(5, "Reciente en español", 2), _item(6, "Inglés", 1, lang="en")]
        (self.raiz / "estado" / "clima_directo.json").write_text(json.dumps({"items": items}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_construir(self):
        d = A.construir(PORTADA, self.raiz, AHORA)
        self.assertEqual(len(d["hoy"]["casillas"]), 1)
        self.assertEqual(d["hoy"]["casillas"][0]["enlace"], "https://calentamientoglobal.es/prensa/noticia/2026-12-08-lluvia-7-dias/")
        self.assertTrue(d["semana"]["grafico"].startswith("https://davidbebow.github.io/temperaturas-mar-espana/prensa/"))
        self.assertLessEqual(len(d["semana"]["entradilla"]), 321)
        self.assertEqual([p["id"] for p in d["otras"]], ["emb"])
        self.assertEqual(d["otras"][0]["enlace"], "https://calentamientoglobal.es/prensa/noticia/2026-12-01-embalses/")
        self.assertEqual(list(d["provincias"]), ["murcia"])
        self.assertTrue(d["provincias"]["murcia"]["nuevo"])

    def test_mundo_solo_espanol_reciente_sin_repetir(self):
        d = A.construir(PORTADA, self.raiz, AHORA)
        self.assertEqual([m["titular"] for m in d["mundo"]], ["Reciente en español", "Otro"])

    def test_mundo_dos_por_medio(self):
        items = [dict(_item(10 + i, f"Titular {i}", i + 1), m="Mismo medio") for i in range(4)] + [_item(20, "De otro medio", 5)]
        (self.raiz / "estado" / "clima_directo.json").write_text(json.dumps({"items": items}), encoding="utf-8")
        d = A.construir(PORTADA, self.raiz, AHORA)
        self.assertEqual([m["titular"] for m in d["mundo"]], ["Titular 0", "Titular 1", "De otro medio"])

    def test_sin_clima_directo(self):
        (self.raiz / "estado" / "clima_directo.json").unlink()
        self.assertEqual(A.construir(PORTADA, self.raiz, AHORA)["mundo"], [])

    def test_escribir_y_portada_vacia(self):
        p = A.escribir(self.raiz, PORTADA)
        self.assertEqual(p, self.raiz / "docs" / "prensa" / "noticias" / "app.json")
        self.assertIn("murcia", json.loads(p.read_text(encoding="utf-8"))["provincias"])
        p.write_text("anterior", encoding="utf-8")
        self.assertIsNone(A.escribir(self.raiz, {"fecha": "2026-12-09"}))
        self.assertEqual(p.read_text(encoding="utf-8"), "anterior")


if __name__ == "__main__":
    unittest.main()
