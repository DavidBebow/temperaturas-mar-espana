"""Prueba de scripts/niebla.py con tests/niebla_muestra/ (python tests/test_niebla.py)."""
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import niebla as N                # noqa: E402

M = Path(__file__).parent / "niebla_muestra"
AHORA = datetime.fromisoformat("2026-11-16T08:45:00+01:00")
MALO = re.compile(r"None|NaN|—|\bnan\b")


class Niebla(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terr = N.Territorio()
        cls.dgt = N.leer_dgt((M / "dgt.xml").read_bytes(), cls.terr, AHORA)
        cls.metar = N.leer_metar(json.loads((M / "metar.json").read_text()), cls.terr, AHORA)
        cls.aemet = N.leer_aemet(json.loads((M / "aemet.json").read_text()), cls.terr, AHORA)

    def test_dgt_solo_niebla_activa_y_sin_duplicados(self):
        ids = sorted(t["id"] for t in self.dgt["tramos"])
        self.assertEqual(ids, ["2001", "2005"])          # 2002 solo visibilidad, 2003 obras, 2004 terminada
        t = {x["id"]: x for x in self.dgt["tramos"]}["2001"]
        self.assertEqual((t["carretera"], t["provincia_slug"], t["pk_ini"], t["pk_fin"]), ("A-31", "albacete", 60.0, 68.0))
        self.assertEqual(t["desde"], "2026-11-16T06:32+01:00")

    def test_metar_clases(self):
        c = {p["id"]: p["clase"] for p in self.metar["puntos"]}
        self.assertEqual(c, {"LEAB": "niebla", "LELN": "bruma", "LEMD": "despejado"})   # LEZL tiene 3 h: se descarta
        self.assertEqual(self.metar["viejos"], 1)
        v = {p["id"]: p["vis_m"] for p in self.metar["puntos"]}
        self.assertEqual(v, {"LEAB": 300, "LELN": 2000, "LEMD": 10000})

    def test_aemet_solo_con_sensor(self):
        c = {p["id"]: p["clase"] for p in self.aemet["puntos"]}
        self.assertEqual(c, {"A001": "niebla", "A002": "despejado"})
        self.assertEqual({p["id"]: p["vis_m"] for p in self.aemet["puntos"]}["A001"], 400)

    def test_clase(self):
        self.assertEqual(N.clase(None, "BCFG"), "niebla")
        self.assertEqual(N.clase(999, ""), "niebla")
        self.assertEqual(N.clase(1000, ""), "bruma")
        self.assertEqual(N.clase(5000, ""), "bruma")
        self.assertEqual(N.clase(5001, ""), "despejado")
        self.assertEqual(N.clase(9999, "-RA"), "despejado")

    def test_provincias_y_frase(self):
        d = N.construir(AHORA, self.dgt, self.metar, self.aemet, {})
        p = d["provincias"]
        self.assertEqual(p["albacete"]["estado"], "niebla")
        self.assertEqual(p["murcia"]["estado"], "niebla")
        self.assertEqual(p["leon"]["estado"], "bruma")
        self.assertEqual(p["madrid"]["estado"], "sin_niebla")
        self.assertEqual(p["barcelona"]["estado"], "sin_dato")           # la DGT no la cubre y no hay puntos
        self.assertEqual(p["ciudad-real"]["estado"], "sin_niebla")       # visibilidad reducida no es niebla
        self.assertTrue(p["albacete"]["apoyo"].startswith("1 tramo de la DGT"))
        self.assertEqual(d["totales"], {"tramos": 2, "puntos_niebla": 2, "puntos_bruma": 1, "provincias_niebla": 2})
        self.assertEqual(d["frase"], "A las 08:45 del 16 de noviembre hay niebla en 2 tramos de carretera de 2 provincias "
                                     "y en 2 puntos de observación.")
        self.assertNotRegex(json.dumps(d, ensure_ascii=False), MALO)

    def test_sin_dgt_marca_sin_dato(self):
        d = N.construir(AHORA, None, self.metar, None, {"dgt": "caída"})
        self.assertFalse(d["fuentes"]["dgt"]["ok"])
        self.assertEqual(d["provincias"]["huesca"]["estado"], "sin_dato")

    def test_pasada_aemet_insuficiente_y_conserva(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "niebla.json"
            d, msg = N.pasada(AHORA, lambda: (M / "dgt.xml").read_bytes(), lambda: json.loads((M / "metar.json").read_text()),
                              lambda: json.loads((M / "aemet.json").read_text()), self.terr, out)
            self.assertIn("publicado", msg)
            self.assertFalse(d["fuentes"]["aemet"]["ok"])                 # solo 2 estaciones (<30): se anota y se sigue
            self.assertTrue(out.exists())

            def falla():
                raise RuntimeError("caído")
            d2, msg2 = N.pasada(AHORA, falla, falla, falla, self.terr, out)
            self.assertIn("FALLAN TODAS", msg2)
            self.assertEqual(d2["frase"], d["frase"])

    # ---- 1.2.0: margen propio de AEMET (130 min) y estaciones de la pasada anterior si la API falla
    @staticmethod
    def _aemet40(hora):
        return [{"idema": f"E{i:03d}", "ubi": f"ESTACION {i}", "fint": hora, "vis": 0.15 if i == 0 else 20.0,
                 "lat": 38.95, "lon": -1.86} for i in range(40)]

    def test_aemet_margen_130_min(self):
        # AHORA = 07:45 UTC. La observación de las 06:00 UTC tiene 105 min: antes (90) se tiraba; ahora cuenta.
        a = N.leer_aemet(self._aemet40("2026-11-16T06:00:00"), self.terr, AHORA)
        self.assertEqual((len(a["puntos"]), a["viejos"]), (40, 0))
        self.assertEqual(a["puntos"][0]["obs"], "2026-11-16T06:00Z")
        b = N.leer_aemet(self._aemet40("2026-11-16T05:30:00"), self.terr, AHORA)      # 135 min: fuera
        self.assertEqual((len(b["puntos"]), b["viejos"]), (0, 40))
        # el METAR sigue con 90 minutos
        self.assertEqual(N.MAX_EDAD_MIN, 90)

    def test_pasada_reutiliza_aemet_si_la_api_falla(self):
        dgt = lambda: (M / "dgt.xml").read_bytes()                        # noqa: E731
        metar = lambda: json.loads((M / "metar.json").read_text())        # noqa: E731

        def falla():
            raise RuntimeError("HTTPError: HTTP Error 401: Unauthorized")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "niebla.json"
            d1, _ = N.pasada(AHORA, dgt, metar, lambda: self._aemet40("2026-11-16T07:00:00"), self.terr, out)
            self.assertTrue(d1["fuentes"]["aemet"]["ok"])
            self.assertNotIn("reutilizada", d1["fuentes"]["aemet"])
            # media hora después AEMET responde 401: se conservan las 40 estaciones y se dice
            luego = datetime.fromisoformat("2026-11-16T09:15:00+01:00")
            d2, msg2 = N.pasada(luego, dgt, metar, falla, self.terr, out)
            f = d2["fuentes"]["aemet"]
            self.assertTrue(f["ok"] and f["reutilizada"])
            self.assertEqual(f["n"], 40)
            self.assertIn("401", f["aviso"])
            self.assertIn("reutilizada", msg2)
            self.assertEqual(sum(1 for p in d2["puntos"] if p.get("tipo") == "aemet"), 40)
            # dos horas y media después de la observación ya no valen: AEMET queda fuera, como antes
            tarde = datetime.fromisoformat("2026-11-16T10:30:00+01:00")
            d3, _ = N.pasada(tarde, dgt, metar, falla, self.terr, out)
            self.assertFalse(d3["fuentes"]["aemet"]["ok"])
            self.assertIn("401", d3["fuentes"]["aemet"]["error"])
            self.assertNotRegex(json.dumps(d2, ensure_ascii=False), MALO)

    def test_previo_sin_obs_no_se_reutiliza(self):
        viejo = {"puntos": [{"tipo": "aemet", "id": f"E{i}", "hora": "08:00"} for i in range(40)]}
        self.assertIsNone(N.aemet_de_previo(viejo, AHORA))                # JSON de la 1.1.0: sin hora completa


if __name__ == "__main__":
    unittest.main()
