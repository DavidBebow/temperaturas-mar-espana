#!/usr/bin/env python3
"""Pruebas de scripts/ficha_cambio.py con el día real del 19-11 y el paquete de generaciones (mismo montaje que test_generaciones.py).
Comprueba que las cinco fichas (G1-G5) tienen la misma estructura que la maqueta: cifra grande con sus tarjetas, tres datos para desarrollar
(uno que matiza), gráfico, tabla por estación y frase para citar; y que no queda texto de relleno."""
import json
import re
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent.parent))
import test_generaciones as TG  # noqa: E402
import detector_almacen as DA  # noqa: E402
import ficha_cambio as FC  # noqa: E402


class Fichas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = TG.copia()
        DA.ejecutar(cls.r, hoy=TG.HOY, escribir=True)
        cls.out = FC.generar(cls.r)

    def historia(self, regla):
        return json.loads((self.r / "docs" / "prensa" / "noticias" / "historias" / f"{self.out[regla]['noticia_id']}.json").read_text(encoding="utf-8"))

    def test_hay_cinco_fichas(self):
        self.assertEqual(sorted(self.out), ["G1", "G2", "G3", "G4", "G5"])

    def test_misma_estructura_que_la_maqueta(self):
        for r in ("G1", "G2", "G3", "G4", "G5"):
            h = self.historia(r)
            self.assertGreaterEqual(len(h["cifras"]), 3, r)                       # cifra grande + las que la componen
            self.assertEqual(len(h["desarrollo"]), 3, r)                          # tres datos
            self.assertEqual(sum(1 for d in h["desarrollo"] if d.get("matiz")), 1, r)   # uno que matiza
            self.assertTrue(h["cita"].startswith("«"), r)
            self.assertGreater(len(h["tabla"]["filas"]), 5, r)
            self.assertEqual(len(h["limites"]), 4, r)
            self.assertTrue((self.r / "docs" / h["grafico"]["svg"]).exists(), r)
            self.assertTrue((self.r / "docs" / h["grafico"]["csv"]).exists(), r)

    def test_sin_texto_de_relleno_ni_vetados(self):
        for r in ("G1", "G2", "G3", "G4", "G5"):
            h = self.historia(r)
            for d in h["desarrollo"]:
                self.assertFalse(re.fullmatch(r"(noches|heladas|\d)[\w .]*(antes|ahora)", d["t"]), (r, d))
                self.assertGreater(len(d["t"]), 30, (r, d))
            self.assertFalse(re.search(r"hist[oó]ric|sin precedentes", json.dumps(h, ensure_ascii=False), re.I), r)

    def test_la_cifra_de_la_ficha_es_la_del_detector(self):
        f = json.loads((self.r / "docs" / "prensa" / "almacen" / "generaciones.json").read_text(encoding="utf-8"))
        nac = {p["regla"]: p for p in f["piezas"] if p["ambito"] == "nacional"}
        self.assertIn("9 de 44", self.historia("G3")["cifras"][0]["n"]) if nac["G3"]["cifra"]["ninguno"] == 9 else None
        self.assertEqual(self.historia("G4")["cifras"][0]["n"], f"{nac['G4']['cifra']['d30_ahora']:.0f} días")
        self.assertTrue(self.historia("G5")["cifras"][0]["n"].startswith(FC.n_es(nac["G5"]["cifra"]["noches_ahora"], 1)))

    def test_titulos_de_grafico_caben(self):
        for r in ("G3", "G4", "G5"):
            self.assertLessEqual(len(self.historia(r)["grafico"]["titulo"]), 78, r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
