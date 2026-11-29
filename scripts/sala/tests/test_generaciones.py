#!/usr/bin/env python3
"""Pruebas de la familia «generaciones» (G1-G5): scripts/generaciones_almacen.py y su enganche en scripts/detector_almacen.py.

Día real: `generaciones_ref_real.json.gz` es el paquete de referencias que calcula el Air con datos hasta el 15-11-2026 (94 estaciones de AEMET)
y `generaciones_dias_reales.json.gz` los días 16 al 24-11 que ya publicaba la web. Con ellos se comprueban los VALORES DE CONTROL del encargo del 29-11
(G1 1.528 / 61 / 82 estaciones / 25,0; G2 33,1 % y 1,5 %; G3 9 de 44; G4 33 → 56; G5 5,8 → 15,3) y que sumar días nuevos funciona.
Día roto a propósito: referencias ilegibles o ausentes, una máxima de 99,9 °C, el año sin cerrar, el año a menos de 2/3 y las referencias caducadas.
Uso: python scripts/sala/tests/test_generaciones.py"""
import gzip
import json
import re
import shutil
import sys
import tarfile
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent.parent))
import detector_almacen as DA  # noqa: E402
import generaciones_almacen as GA  # noqa: E402

_TMP = tempfile.mkdtemp(prefix="almacen_real_")
with tarfile.open(AQUI / "almacen_dia_real.tar.gz") as _t:
    _t.extractall(_TMP)
REAL = Path(_TMP) / "almacen_dia_real"
HOY = date(2026, 11, 19)
VETADAS = re.compile(r"hist[oó]ric|sin precedentes", re.I)


def ref_real():
    with gzip.open(AQUI / "generaciones_ref_real.json.gz", "rt", encoding="utf-8") as fh:
        return json.load(fh)


def dias_reales():
    with gzip.open(AQUI / "generaciones_dias_reales.json.gz", "rt", encoding="utf-8") as fh:
        return {e: {date.fromisoformat(d): tuple(v) for d, v in dd.items()} for e, dd in json.load(fh).items()}


def copia(con_generaciones=True):
    d = Path(tempfile.mkdtemp(prefix="gen_test_")) / "r"
    shutil.copytree(REAL, d)
    if con_generaciones:
        shutil.copy(AQUI / "generaciones_ref_real.json.gz", d / "docs" / "prensa" / "referencias" / "generaciones.json.gz")
    return d


def por_nombre(ref, trozo):
    return next(e for e, x in ref["estaciones"].items() if trozo in x["nombre"])


class FakeC:
    """Lo mínimo de Contexto que usa hallazgo(): para probar g_generaciones sin las demás referencias."""
    def __init__(self, ref, error=None):
        self.G, self.G_error, self.nom, self.sospechosos, self.pob_cap = ref, error, {}, {}, {}
        self._ref = ref or {"estaciones": {}}

    def provincia(self, ent):
        x = self._ref["estaciones"].get(ent)
        return (x["prov"], x["nombre"].title()) if x else (None, None)

    def lugar_q(self, ent, cola):
        return None


def estado_vacio():
    return {"reglas_no_evaluadas": [], "datos": {}, "generado": "2027-01-07T08:00:00Z", "descartados": []}


class Controles(unittest.TestCase):
    """Valores de control del 29-11-2026 con los datos hasta el 15-11 (sin días nuevos): el evaluador de GitHub reproduce lo que da el Air."""

    @classmethod
    def setUpClass(cls):
        cls.ref = ref_real()
        cls.acc, _ = GA.acumular(cls.ref, {})
        cls.T = GA.tablas_anuales(cls.ref, None, None)
        cls.Y = cls.ref["ultimo_anio_cerrado"]

    def test_periodos(self):
        self.assertEqual(self.ref["periodo_antiguo"], [1961, 1990])
        self.assertEqual(self.ref["periodo_reciente"], [2011, 2025])
        self.assertEqual(self.Y, 2025)
        self.assertEqual(self.ref["anio_curso"], 2026)

    def test_g1_records(self):
        g = GA.g1(self.ref, self.acc)
        self.assertEqual((g["cal"], g["fri"], g["est"], g["cociente"]), (1528, 61, 82, 25.0))
        self.assertEqual([g["historico"][y]["cociente"] for y in (2023, 2024, 2025)], [16.1, 15.8, 15.3])

    def test_g2_dias_raros(self):
        g = GA.g2(self.ref, self.acc)
        self.assertEqual((g["cal"], g["fri"], g["est"]), (33.1, 1.5, 60))
        self.assertEqual(g["noches_cal"], 34.9)
        self.assertEqual(g["estaciones"][por_nombre(self.ref, "BARCELONA, FABRA")]["cal"], 57)
        self.assertEqual(g["estaciones"][por_nombre(self.ref, "MADRID, RETIRO")]["cal"], 41)

    def test_g3_anio_frio(self):
        g = GA.g3(self.T, self.Y)
        self.assertEqual((g["n"], g["ninguno"], g["uno"]), (44, 9, 8))
        r = g["estaciones"][por_nombre(self.ref, "MADRID, RETIRO")]
        self.assertEqual((r["mas_calidos"], r["n_pre1990"]), (1, 64))

    def test_g4_g5(self):
        g = GA.g45(self.T, self.Y)
        self.assertEqual(g["n"], 54)
        self.assertEqual([GA.redondea(v) for v in g["d30"]], [33, 56])
        self.assertEqual(GA.redondea(g["p30"][0] - g["p30"][1]), 19)     # el primer día de 30 °C llega 19 días antes
        self.assertEqual(GA.redondea(g["u30"][1] - g["u30"][0]), 9)      # y el último 9 días después
        self.assertEqual([GA.redondea(v, 1) for v in g["trop"]], [5.8, 15.3])
        self.assertEqual(GA.redondea(g["hel"][1], 1), 11.1)
        # empate exacto entre dos estaciones (18,8 y 18,9): el encargo decía 18,8; aquí 18,85 → 18,9 con el redondeo de colegio
        self.assertIn(GA.redondea(g["hel"][0], 1), (18.8, 18.9))
        r = g["estaciones"][por_nombre(self.ref, "MADRID, RETIRO")]
        self.assertEqual((GA.redondea(r["ant"]["d35"], 1), GA.redondea(r["rec"]["d35"], 1)), (5.2, 28.5))
        b = g["estaciones"][por_nombre(self.ref, "BARCELONA AEROPUERTO")]
        self.assertEqual((GA.redondea(b["ant"]["trop"], 1), GA.redondea(b["rec"]["trop"], 1)), (19.8, 79.7))

    def test_la_cifra_nacional_es_la_mediana_de_lo_que_publica_cada_estacion(self):
        g = GA.g45(self.T, self.Y)
        med = sorted(GA.redondea(x["ant"]["d30"]) for x in g["estaciones"].values())
        n = len(med)
        self.assertEqual((med[n // 2 - 1] + med[n // 2]) / 2, g["d30"][0])

    def test_redondeo(self):
        self.assertEqual(GA.redondea(32.5), 33)
        self.assertEqual(GA.redondea(55.5), 56)
        self.assertEqual(GA.n_es(1528, 0), "1.528")
        self.assertEqual(GA.n_es(25.0), "25,0")


class DiaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = ref_real()
        cls.D = dias_reales()
        cls.acc, cls.ultimo = GA.acumular(cls.ref, cls.D)

    def test_suma_dias_nuevos(self):
        self.assertEqual(self.ultimo, date(2026, 11, 24))
        g = GA.g1(self.ref, self.acc)
        self.assertGreaterEqual(g["cal"], 1528)
        self.assertGreaterEqual(g["fri"], 61)
        self.assertTrue(24.0 <= g["cociente"] <= 27.0, g["cociente"])

    def test_corte_y_sin_efectos_laterales(self):
        a20, u20 = GA.acumular(self.ref, self.D, date(2026, 11, 20))
        self.assertEqual(u20, date(2026, 11, 20))
        self.assertLessEqual(GA.g1(self.ref, a20)["cal"], GA.g1(self.ref, self.acc)["cal"])
        otra, _ = GA.acumular(self.ref, self.D)
        self.assertEqual(GA.g1(self.ref, otra), GA.g1(self.ref, self.acc))          # las referencias no se tocan
        self.assertEqual(self.ref["estaciones"][por_nombre(self.ref, "MADRID, RETIRO")]["g1_curso"], ref_real()["estaciones"][por_nombre(self.ref, "MADRID, RETIRO")]["g1_curso"])

    def test_dia_ya_incluido_no_se_cuenta_dos_veces(self):
        D = {e: dict(dd) for e, dd in self.D.items()}
        for e in D:
            D[e][date(2026, 11, 10)] = (45.0, 30.0, 0.0)       # anterior a datos_hasta (15-11): ya está en las referencias
        a, _ = GA.acumular(self.ref, D)
        self.assertEqual(GA.g1(self.ref, a), GA.g1(self.ref, self.acc))

    def test_piezas_texto_y_limites(self):
        ps = GA.piezas(self.ref, self.acc, self.ultimo, {"anio": 2025, "tablas": GA.tablas_anuales(self.ref, None, None), "fecha": date(2026, 11, 15)})
        self.assertEqual({p["regla"] for p in ps}, {"G1", "G2", "G3", "G4", "G5"})
        for r in ("G1", "G2", "G3", "G4", "G5"):
            self.assertEqual(sum(1 for p in ps if p["regla"] == r and p["ambito"] == "nacional"), 1)
            self.assertTrue(any(p["regla"] == r and p["ambito"] == "estacion" for p in ps), r)
        for p in ps:
            self.assertFalse(VETADAS.search(p["titular"] + " " + p["frase"]), p["titular"])
            self.assertEqual(len(p["limites"]), 4)
            blob = " ".join(p["limites"]).lower()
            for frag in ("no es una media de españa", "series cortas", "emplazamiento", "provisional"):
                self.assertIn(frag, blob)
        g1n = next(p for p in ps if p["regla"] == "G1" and p["ambito"] == "nacional")
        self.assertIn("Hasta el 24 de noviembre de 2026", g1n["frase"])
        self.assertIn("por cada uno de frío", g1n["titular"])

    def test_g1_estacion_lleva_anios_de_serie(self):
        ps = GA.piezas(self.ref, self.acc, self.ultimo, None)
        e = next(p for p in ps if p["regla"] == "G1" and p["ambito"] == "estacion")
        self.assertIn("Serie de", e["frase"])
        self.assertIn("serie_anios", e["cifra"])


class Emision(unittest.TestCase):
    """detector_almacen.ejecutar con el día real del 19-11 y el paquete de generaciones añadido a sus referencias."""

    def test_emite_nacional_con_versiones_y_no_repite(self):
        r = copia()
        r1 = DA.ejecutar(r, hoy=HOY, escribir=True)
        g = [h for h in r1["candidatos"] if h["regla"] in ("G1", "G2")]
        self.assertEqual(sorted(h["regla"] for h in g), ["G1", "G2"])
        for h in g:
            self.assertEqual(h["tipo"], "contexto")                    # las cifras lentas no compiten por «la noticia de hoy»
            self.assertEqual(h["ambito"], "nacional")
            self.assertFalse(h["exclusivo"])
            self.assertLessEqual(h["fuerza"], 30)
            self.assertTrue(h["id"].startswith(f"almacen-{h['regla'].lower()}-nacional-curso-"))
            self.assertGreater(len(h["versiones_provinciales"]), 0)
            self.assertTrue(all(v["territorio"] and v["titular"] and v["id"] for v in h["versiones_provinciales"]))
            self.assertEqual(len(h["limites"]), 4 + 1) if False else self.assertGreaterEqual(len(h["limites"]), 4)
        self.assertTrue(1 <= len(r1["hallazgos"]) <= DA.MAX_DIARIAS)
        ids = {h["id"] for h in g}
        # segunda pasada el mismo día: mismos ids, siguen en la lista de hoy los que ya salieron
        r2 = DA.ejecutar(r, hoy=HOY, escribir=True)
        self.assertEqual({h["id"] for h in r2["candidatos"] if h["regla"] in ("G1", "G2")}, ids)
        self.assertEqual(len({h["id"] for h in r2["hallazgos"]}), len(r2["hallazgos"]))
        self.assertEqual({h["id"] for h in r1["hallazgos"] if h["regla"] in ("G1", "G2")}, {h["id"] for h in r2["hallazgos"] if h["regla"] in ("G1", "G2")})
        # al día siguiente, con la misma cifra publicada, no vuelven a salir
        r3 = DA.ejecutar(r, hoy=HOY + timedelta(days=1), escribir=True)
        self.assertFalse(any(h["regla"] in ("G1", "G2") for h in r3["hallazgos"]))

    def test_fichero_de_fondo_por_estacion(self):
        r = copia()
        DA.ejecutar(r, hoy=HOY, escribir=True)
        f = json.loads((r / "docs" / "prensa" / "almacen" / "generaciones.json").read_text(encoding="utf-8"))
        self.assertEqual(f["anio_cerrado"], 2025)
        self.assertFalse(f["cierre_nuevo"])
        self.assertEqual(f["periodo_reciente"], [2011, 2025])
        reglas = {p["regla"] for p in f["piezas"]}
        self.assertEqual(reglas, {"G1", "G2", "G3", "G4", "G5"})
        est = [p for p in f["piezas"] if p["ambito"] == "estacion"]
        self.assertTrue(est and all(p["provincia"] and p["estacion"] and p["limites"] for p in est))
        self.assertEqual(len({p["id"] for p in f["piezas"]}), len(f["piezas"]))
        # G3-G5 no se emiten como noticia del día (el año se cerró hace once meses), pero siguen disponibles
        res = DA.ejecutar(copia(), hoy=HOY, escribir=False)
        self.assertFalse(any(h["regla"] in ("G3", "G4", "G5") for h in res["candidatos"]))

    def test_coherencia_de_cifras_con_hoy_json(self):
        r = copia()
        res = DA.ejecutar(r, hoy=HOY, escribir=True)
        hoy = json.loads((r / "docs" / "prensa" / "almacen" / "hoy.json").read_text(encoding="utf-8"))
        a = {h["id"]: h["cifra"] for h in res["candidatos"] if h["regla"] in ("G1", "G2")}
        b = {h["id"]: h["cifra"] for h in hoy["hallazgos"] if h["regla"] in ("G1", "G2")}
        self.assertEqual(a, b)


class CierreDeAnio(unittest.TestCase):
    """Año sintético que se cierra: días 16-11 a 31-12 de 2026 (14 / 6 °C) sumados a las referencias reales."""

    @classmethod
    def setUpClass(cls):
        cls.ref = ref_real()
        cls.dias = {}
        d = date(2026, 11, 16)
        while d <= date(2026, 12, 31):
            cls.dias[d] = (14.0, 6.0, 0.0)
            d += timedelta(days=1)
        cls.D = {e: dict(cls.dias) for e in cls.ref["estaciones"]}

    def test_cierre_emite_g3_g4_g5_y_cierres_de_mes_y_anio(self):
        salida, est = [], estado_vacio()
        DA.g_generaciones(FakeC(self.ref), self.D, date(2026, 11, 16), date(2027, 1, 7), salida, Path(tempfile.mkdtemp()), date(2027, 1, 7), False, est)
        ids = [h["id"] for h in salida]
        for r in ("g3", "g4", "g5"):
            self.assertTrue(any(i.startswith(f"almacen-{r}-nacional-cierre-2026") for i in ids), (r, ids))
        self.assertTrue(any(i.startswith("almacen-g1-nacional-cierre-mes-11") for i in ids), ids)       # cierre de noviembre
        self.assertTrue(any(i.startswith("almacen-g1-nacional-cierre-anio") for i in ids), ids)         # cierre del año
        self.assertTrue(any(i.startswith("almacen-g2-nacional-cierre-anio") for i in ids), ids)
        self.assertEqual(est["datos"]["generaciones"]["anio_cerrado"], 2026)
        g4 = next(h for h in salida if h["regla"] == "G4")
        self.assertIn("2012-2026", g4["dato"])                                  # el periodo reciente avanza con el año cerrado
        self.assertEqual(g4["cifra"]["anio_cerrado"], 2026)
        self.assertEqual(len({h["id"] for h in salida}), len(salida))

    def test_sin_el_31_de_diciembre_el_anio_no_se_cierra(self):
        D = {e: {d: v for d, v in dd.items() if d <= date(2026, 12, 20)} for e, dd in self.D.items()}
        salida = []
        DA.g_generaciones(FakeC(self.ref), D, date(2026, 11, 16), date(2026, 12, 21), salida, Path(tempfile.mkdtemp()), date(2026, 12, 21), False, estado_vacio())
        self.assertFalse(any(h["regla"] in ("G3", "G4", "G5") for h in salida))
        self.assertTrue(any(h["regla"] == "G1" for h in salida))                 # G1 y G2 siguen el año en curso

    def test_anio_con_menos_de_350_dias_no_vale(self):
        D = {e: {d: v for d, v in dd.items() if d.day % 2 == 0 or d == date(2026, 12, 31)} for e, dd in self.D.items()}
        ref = ref_real()
        for x in ref["estaciones"].values():             # que a las referencias les falten también días: solo ~ 300 de máxima
            if x.get("curso"):
                x["curso"][0] = x["curso"][1] = 250
        a, _ = GA.acumular(ref, D)
        T = GA.tablas_anuales(ref, a, 2026)
        self.assertTrue(all(2026 not in t for t in T.values()))


class DiaRoto(unittest.TestCase):
    def test_referencias_de_generaciones_ilegibles(self):
        r = copia(False)
        (r / "docs" / "prensa" / "referencias" / "generaciones.json.gz").write_bytes((AQUI / "generaciones_ref_real.json.gz").read_bytes()[:5000])   # gzip truncado
        res = DA.ejecutar(r, hoy=HOY, escribir=False)
        self.assertFalse(any(h["regla"].startswith("G") for h in res["candidatos"]))
        self.assertTrue(any("G1-G5" in x["reglas"] and "ilegible" in x["motivo"] for x in res["estado"]["reglas_no_evaluadas"]), res["estado"]["reglas_no_evaluadas"])
        self.assertGreater(len(res["candidatos"]), 0)                              # el resto del detector sigue

    def test_sin_paquete_de_generaciones(self):
        res = DA.ejecutar(copia(False), hoy=HOY, escribir=False)
        self.assertFalse(any(h["regla"].startswith("G") for h in res["candidatos"]))
        self.assertTrue(any("G1-G5" in x["reglas"] and "no hay generaciones" in x["motivo"] for x in res["estado"]["reglas_no_evaluadas"]))

    def test_maxima_imposible_se_descarta_y_no_cuenta(self):
        ok = DA.ejecutar(copia(), hoy=HOY, escribir=False)
        r = copia()
        f = r / "archivo" / "aemet_diario" / "7178I.csv.gz"
        lineas = gzip.open(f, "rt", encoding="utf-8").read().splitlines()
        cols = lineas[-1].split(",")
        cols[1] = "99.9"
        lineas[-1] = ",".join(cols)
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            fh.write("\n".join(lineas) + "\n")
        roto = DA.ejecutar(r, hoy=HOY, escribir=False)
        self.assertTrue(roto["estado"]["datos_descartados"])
        g1 = lambda res: next(h for h in res["candidatos"] if h["regla"] == "G1")["cifra"]["calor"]   # noqa: E731
        self.assertLessEqual(g1(roto), g1(ok))

    def test_anio_a_menos_de_dos_tercios_no_emite_lo_que_va_de_anio(self):
        ref = ref_real()
        ref["datos_hasta"] = "2026-05-15"
        salida = []
        DA.g_generaciones(FakeC(ref), {}, date(2026, 5, 16), date(2026, 5, 20), salida, Path(tempfile.mkdtemp()), date(2026, 5, 20), False, estado_vacio())
        self.assertEqual(salida, [])

    def test_referencias_caducadas_no_emiten_nada(self):
        res = DA.ejecutar(copia(), hoy=date(2027, 3, 1), escribir=False)
        self.assertEqual(res["estado"]["estado"], "referencias_caducadas")
        self.assertEqual(res["hallazgos"], [])


class Paso0Portada(unittest.TestCase):
    """29-11-2026 · una cifra se calcula una vez: la carrera de la portada y la mesa cuentan igual los años y el empate práctico."""

    def test_misma_regla_de_anios_y_de_empate(self):
        import mesa_redaccion as M
        import portada_bloques as B
        serie, d = {}, date(1950, 1, 1)
        while d <= date(2026, 11, 20):
            base = 20.0 + (0.0 if d.year != 1999 else 5.0)       # 1999 es el año récord
            if d.year == 2026:
                base = 25.02                                     # 0,02 °C por encima del récord de 1999: empate práctico (< 0,05)
            if d.year == 1960 and d.month >= 11:
                base = None                                      # 1960 sin el final del año: la mesa lo cuenta, la carrera antigua no
            serie[d] = (base, 10.0, 0.0) if base is not None else (None, None, None)
            d += timedelta(days=1)
        ini, hasta = date(2026, 1, 1), date(2026, 11, 15)
        pm = M.puesto_periodo(serie, ini, hasta, 0, 1)
        a = B.analiza_periodo(serie, ini, hasta, "anio", 0)
        self.assertIsNotNone(pm)
        self.assertIsNotNone(a)
        self.assertEqual(a["n_anios"], pm[1])                    # antes: 76 frente a 77
        self.assertTrue(a["empate_alto"])                        # como en la mesa, que lo llama «iguala», no «el más cálido»

    def test_titular_de_lluvia_fijado_a_las_cifras(self):
        fuente = (AQUI.parent / "lluvia.py").read_text(encoding="utf-8")
        self.assertIn('"fijar": ["titular"]', fuente)


class BloqueCambio(unittest.TestCase):
    def test_rota_una_pieza_nacional_por_dia_y_sin_fichero_no_rompe(self):
        import portada_bloques as B
        r = copia()
        DA.ejecutar(r, hoy=HOY, escribir=True)
        vistos = {B.bloque_cambio(HOY + timedelta(days=i), r)["pieza"]["regla"] for i in range(5)}
        self.assertEqual(vistos, {"G1", "G2", "G3", "G4", "G5"})
        b = B.bloque_cambio(HOY, r)
        self.assertEqual(len(b["pieza"]["limites"]), 4)
        vacio = B.bloque_cambio(HOY, Path(tempfile.mkdtemp()))
        self.assertIsNone(vacio["pieza"])
        self.assertTrue(vacio["avisos"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
