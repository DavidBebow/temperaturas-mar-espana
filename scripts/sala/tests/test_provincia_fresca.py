#!/usr/bin/env python3
"""Pruebas de «Tu provincia» con lo más fresco que sea noticia y del archivo de noticias (1-12-2026).

Con datos construidos a mano (no dependen del día): reglas de noticia (sequía, rachas para la fecha, «lo que va de», cierre), caducidad de 3 días,
novedad (nuevo hoy, actualizado, desde), respaldo rotando, titulares distintos entre provincias, piezas de generaciones sin «datos hasta» ni
«provisional», erratas de formato de la ficha y archivo sin borrado con índice por meses. Si el repositorio está completo (en GitHub Actions o en el
script de subida), además se genera la portada del día y se comprueba de punta a punta."""
import json
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPTS = AQUI.parent.parent
RAIZ = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))
import provincia_fresca as PF  # noqa: E402
import archivo_noticias as AN  # noqa: E402

HOY = date(2026, 12, 8)


def p(clave, dh, noticia=True, rango=50, cifra="1", **kw):
    return PF.pieza(clave=clave, origen=kw.pop("origen", "mes"), tipo="t", titular=kw.pop("titular", f"titular {clave}"), dato_hasta=str(dh),
                    es_noticia=noticia, rango=rango, cifra=cifra, **kw)


def serie_sintetica(fin: date, n_anios: int, racha_hoy: int, rachas_otros: dict) -> dict:
    """Serie diaria (tmax, tmin, prec): llueve 5 mm cada día salvo las rachas secas que acaban en la misma fecha de cada año."""
    s = {}
    for y in range(fin.year - n_anios + 1, fin.year + 1):
        d0 = date(y, 1, 1)
        dfin = fin.replace(year=y)
        r = racha_hoy if y == fin.year else rachas_otros.get(y, 0)
        d = d0
        while d <= (dfin if y == fin.year else date(y, 12, 31)):
            seco = dfin - timedelta(days=r - 1) <= d <= dfin
            s[d] = (15.0, 5.0, 0.0 if seco else 5.0)
            d += timedelta(days=1)
    return s


class Reglas(unittest.TestCase):
    def test_gana_lo_mas_reciente_y_a_igual_fecha_el_rango(self):
        st = {}
        a, b, c = p("a", "2026-12-05", rango=50), p("b", "2026-12-06", rango=10), p("c", "2026-12-06", rango=60)
        tit, resto, _ = PF.elegir("x", [a, b, c], HOY, st, set())
        self.assertEqual(tit["clave"], "c")
        self.assertEqual([r["clave"] for r in resto][0], "b")

    def test_lo_que_no_es_noticia_no_titula_aunque_sea_mas_fresco(self):
        st = {}
        vig = p("sequia", "2026-12-07", noticia=False, origen="sequia", titular="Vigilancia en Burgos: SPI a 12 meses de −0,32")
        mes = p("mes", "2026-12-01", noticia=True)
        tit, resto, _ = PF.elegir("burgos", [vig, mes], HOY, st, set())
        self.assertEqual(tit["clave"], "mes")
        self.assertIn("sequia", [r["clave"] for r in resto])

    def test_un_dato_de_mas_de_10_dias_no_titula(self):
        st = {}
        viejo = p("viejo", HOY - timedelta(days=11))
        tit, _r, _ = PF.elegir("x", [viejo, p("ctx", "2026-01-01", noticia=False, contexto=True)], HOY, st, set())
        self.assertEqual(tit["clave"], "ctx")
        self.assertFalse(viejo["es_noticia"])

    def test_cierre_titula_el_dia_que_llega(self):
        st = {}
        cierre = p("cierre:2026-11", "2026-11-30", rango=85, cierre=True)
        cierre["novedad"] = {"tipo": "nuevo_hoy"}
        lluvia = p("lluvia", "2026-12-08", rango=60)
        tit, _r, _ = PF.elegir("x", [lluvia, cierre], HOY, st, set())
        self.assertEqual(tit["clave"], "cierre:2026-11")
        cierre["novedad"] = {"tipo": "vigente_desde"}           # al día siguiente ya compite por fecha
        tit, _r, _ = PF.elegir("x", [lluvia, cierre], HOY, {}, set())
        self.assertEqual(tit["clave"], "lluvia")

    def test_caducidad_tres_dias_misma_cifra_y_vuelve_si_cambia(self):
        st = {"dias": {str(HOY - timedelta(days=i)): {"x": {"clave": "a", "cifra": "7"}} for i in (1, 2, 3)}}
        a, b = p("a", "2026-12-07", cifra="7", rango=90), p("b", "2026-12-06", rango=10)
        tit, resto, info = PF.elegir("x", [a, b], HOY, st, set())
        self.assertEqual(tit["clave"], "b")
        self.assertIn("a", info["caducadas"])
        self.assertTrue(next(r for r in resto if r["clave"] == "a")["caducada"])
        a2 = p("a", "2026-12-08", cifra="8", rango=90)        # cifra nueva: vuelve
        tit, _r, _ = PF.elegir("x", [a2, b], HOY, st, set())
        self.assertEqual(tit["clave"], "a")

    def test_caducada_no_vuelve_al_dia_siguiente_con_la_misma_cifra(self):
        st = {"dias": {}, "caducadas": {"x": {"a": "7"}}}
        tit, _r, _ = PF.elegir("x", [p("a", "2026-12-07", cifra="7", rango=90), p("b", "2026-12-06")], HOY, st, set())
        self.assertEqual(tit["clave"], "b")

    def test_novedad(self):
        vis = {}
        x = p("a", HOY, cifra="1")
        self.assertEqual(PF.novedad(vis, x, HOY)["tipo"], "nuevo_hoy")
        self.assertEqual(PF.novedad(vis, x, HOY)["tipo"], "nuevo_hoy")             # idempotente dentro del día
        self.assertEqual(PF.novedad(vis, x, HOY + timedelta(days=1))["tipo"], "vigente_desde")
        y = p("a", HOY, cifra="2")
        n = PF.novedad(vis, y, HOY + timedelta(days=2))
        self.assertEqual(n["tipo"], "actualizado")
        n = PF.novedad(vis, y, HOY + timedelta(days=5))
        self.assertEqual((n["tipo"], n["texto"]), ("vigente_desde", "Desde el 10 de diciembre"))

    def test_respaldo_rota_entre_piezas_de_contexto(self):
        st = {"dias": {}}
        ctx = [p(f"g{i}", "2026-01-01", noticia=False, contexto=True, origen="generaciones", cifra="c") for i in range(3)]
        vistos = []
        d = HOY
        for _ in range(9):
            tit, _r, _ = PF.elegir("x", [dict(c) for c in ctx], d, st, set())
            self.assertTrue(tit["respaldo"])
            vistos.append(tit["clave"])
            PF.guardar_dia(st, d, {"x": tit})
            d += timedelta(days=1)
        self.assertEqual(len(set(vistos)), 3)
        for i in range(len(vistos) - 3):                    # nunca más de 3 días seguidos la misma
            self.assertFalse(vistos[i] == vistos[i + 1] == vistos[i + 2] == vistos[i + 3])

    def test_titulares_distintos_entre_provincias(self):
        usados = {"Sequía extrema en X"}
        tit, _r, _ = PF.elegir("y", [p("a", HOY, titular="Sequía extrema en X"), p("b", HOY - timedelta(days=1))], HOY, {}, usados)
        self.assertEqual(tit["clave"], "b")

    def test_rigor(self):
        self.assertFalse(PF.rigor({"titular": "Un récord " + "hist" + "órico en X"})[0])
        self.assertFalse(PF.rigor({"titular": "El mes más cálido según el reanálisis ERA5", "fuente": "ERA5"})[0])
        self.assertTrue(PF.rigor({"titular": "Según el reanálisis ERA5, es 3 veces más probable"})[0])


class Rachas(unittest.TestCase):
    def setUp(self):
        self.fin = date(2026, 11, 29)
        self._orig = PF.M.serie_diaria

    def tearDown(self):
        PF.M.serie_diaria = self._orig

    def _con(self, racha, otros):
        s = serie_sintetica(self.fin, 45, racha, otros)
        PF.M.serie_diaria = lambda ind, raiz=None: s
        return PF.piezas_racha(("X", "Villa", "Villa", True, 45), self.fin + timedelta(days=4), Path("."), "villa")

    def test_racha_entre_las_tres_mas_largas_para_esa_fecha(self):
        r = [x for x in self._con(30, {2000: 40, 2001: 35, 2002: 20}) if x["tipo"] == "racha_seca"][0]
        self.assertTrue(r["es_noticia"])
        self.assertIn("tercera más larga a un 29 de noviembre", r["titular"])

    def test_racha_cuarta_no_titula(self):
        r = [x for x in self._con(30, {2000: 40, 2001: 35, 2002: 31}) if x["tipo"] == "racha_seca"][0]
        self.assertFalse(r["es_noticia"])
        self.assertIn("solo titula entre las 3", r["motivo"])

    def test_racha_corta_no_sale(self):
        self.assertFalse([x for x in self._con(5, {}) if x["tipo"] == "racha_seca"])


class Periodos(unittest.TestCase):
    def test_frases(self):
        a = {"empate_alto": False, "empate_bajo": False, "alto": (20.1, 2020), "bajo": (10, 1970)}
        self.assertEqual(PF._frase_puesto(1, "alto", 0, a, 43), "el más cálido en 43 años de serie de AEMET")
        self.assertEqual(PF._frase_puesto(3, "alto", 1, a, 43), "el tercero de noches más cálidas en 43 años de serie de AEMET")
        self.assertTrue(PF._frase_puesto(14, "alto", 0, a, 67).startswith("puesto 14 de 67"))
        a["empate_alto"] = True
        self.assertIn("empata con 2020", PF._frase_puesto(1, "alto", 0, a, 43))

    def test_estacion(self):
        self.assertEqual(PF._ini_estacion(date(2026, 11, 30)), date(2026, 9, 1))
        self.assertEqual(PF._ini_estacion(date(2027, 1, 15)), date(2026, 12, 1))
        self.assertEqual(PF._nombre_estacion_periodo(date(2026, 12, 1)), "invierno de 2026-2027")


class Ficha(unittest.TestCase):
    def test_erratas(self):
        import ficha_cambio as FC
        self.assertEqual(FC.mayuscula("noches al año de 20 °C o más"), "Noches al año de 20 °C o más")
        self.assertEqual(FC.n1(85.8), "85,8")
        self.assertEqual(FC.n1(46.0), "46")


class Archivo(unittest.TestCase):
    def test_indice_por_meses_sin_borrar(self):
        with tempfile.TemporaryDirectory() as t:
            sal = Path(t)
            (sal / "historias").mkdir()
            (sal / "graficos").mkdir()
            for hid, tipo, prov in (("2026-09-30-mar-boyas", "mar_boyas", {"30": {"slug": "murcia"}}), ("2026-10-20-exclusiva", "exclusiva", {}),
                                    ("2026-12-01-lluvia-7-dias", "lluvia_semana", {"31": {"slug": "navarra"}, "46": {"slug": "valencia"}})):
                (sal / "historias" / f"{hid}.json").write_text(json.dumps({"id": hid, "fecha": hid[:10], "tipo": tipo, "texto": {"titular": f"T {hid}"},
                                                                           "provincias": prov}), encoding="utf-8")
                (sal / "graficos" / f"{hid}.svg").write_text("<svg/>", encoding="utf-8")
            i = AN.actualizar(sal, date(2026, 12, 1), {"2026-10-20-exclusiva"}, sal)
            self.assertEqual(i["total"], 2)                                     # la retirada no se lista
            self.assertEqual(i["mas_antigua"], "2026-09-30")
            self.assertEqual([m["mes"] for m in i["meses"]], ["2026-12", "2026-09"])
            self.assertTrue((sal / "historias" / "2026-10-20-exclusiva.json").exists())   # pero su fichero sigue
            m = json.loads((sal / "archivo" / "2026-12.json").read_text(encoding="utf-8"))
            self.assertEqual(m["historias"][0]["slugs"], ["navarra", "valencia"])
            self.assertEqual(m["historias"][0]["tema"], "agua")
            self.assertTrue((sal / "archivo_indice.json").exists())
            i2 = AN.actualizar(sal, date(2027, 6, 1), set(), sal)              # seis meses después no se ha borrado nada
            self.assertEqual(i2["total"], 3)
            self.assertEqual(len(list((sal / "graficos").glob("*.svg"))), 3)

    def test_redaccion_ya_no_borra(self):
        txt = (SCRIPTS / "redaccion_prensa.py").read_text(encoding="utf-8")
        self.assertNotIn(".unlink()", txt)
        self.assertIn("archivo_noticias", txt)


@unittest.skipUnless((RAIZ / "docs" / "prensa" / "noticias" / "hoy.json").exists() and (RAIZ / "archivo" / "aemet_diario").exists(),
                     "sin el repositorio completo")
class DiaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tres_estantes as TE
        import ficha_cambio as FC
        import portada_bloques as B
        hoy_json = json.loads((RAIZ / "docs" / "prensa" / "noticias" / "hoy.json").read_text(encoding="utf-8"))
        cls.hoy = date.fromisoformat(hoy_json["fecha"])
        with tempfile.TemporaryDirectory():
            fichas = FC.generar(RAIZ)
        cls.st = {}
        cls.b = TE.bloque_tu_provincia(cls.hoy, RAIZ, {}, fichas, [], hoy_json, cls.st)
        cls.B = B

    def test_52_provincias_con_titular_novedad_y_alternativas(self):
        ps = self.b["por_slug"]
        self.assertEqual(len(ps), 52)
        for s, v in ps.items():
            self.assertTrue(v["titular"], s)
            self.assertIn(v["novedad"]["tipo"], ("nuevo_hoy", "actualizado", "vigente_desde"), s)
            for k in ("slug", "cod", "nombre", "url", "url_completa", "titular", "entradilla", "origen", "dato_hasta", "fuente", "sin_serie_larga",
                      "cifras", "enlaces", "alternativas", "contexto", "dias_titular", "es_noticia"):
                self.assertIn(k, v, f"{s} sin {k}")
            self.assertLessEqual(len(v["alternativas"]), PF.MAX_ALTERNATIVAS)
            for a in v["alternativas"]:
                for k in ("titular", "origen", "dato_hasta", "enlace", "novedad", "es_noticia"):
                    self.assertIn(k, a)

    def test_titulares_distintos_y_sin_palabras_prohibidas(self):
        tits = [v["titular"] for v in self.b["por_slug"].values()]
        self.assertEqual(len(tits), len(set(tits)))
        for t in json.dumps(self.b, ensure_ascii=False).split('"'):
            self.assertIsNone(re.search(r"hist[óo]ric|sin precedentes", t, re.I), t[:80])

    def test_ya_no_titula_la_misma_pieza_en_casi_todas(self):
        gen = sum(1 for v in self.b["por_slug"].values() if v["origen"] == "generaciones")
        self.assertLess(gen, 20)

    def test_contexto_de_generaciones_sin_fecha_ni_provisional(self):
        for s, v in self.b["por_slug"].items():
            c = v["contexto"]
            if c:
                self.assertEqual(c["periodo"], "1961-1990 frente a 2011-2025")
                self.assertEqual(c["revision"], "al cerrar el año")
                self.assertNotIn("dato_hasta", c)
            if v["origen"] == "generaciones":
                self.assertIsNone(v["dato_hasta"])

    def test_estado_guardado(self):
        self.assertIn(str(self.hoy), self.st["tu_provincia"]["dias"])
        self.assertEqual(len(self.st["tu_provincia"]["dias"][str(self.hoy)]), 52)

    def test_fichas_g3_g5_sin_provisional(self):
        for r in ("g3", "g4", "g5"):
            fs = sorted((RAIZ / "docs" / "prensa" / "noticias" / "historias").glob(f"*-cambio-{r}.json"))
            if not fs:
                continue
            h = json.loads(fs[-1].read_text(encoding="utf-8"))
            self.assertFalse(h["provisional"])
            self.assertEqual(h["periodo"], "1961-1990 frente a 2011-2025")
            self.assertNotIn("hasta el", h["grafico"]["pie"])
            self.assertNotIn("provisional", h["cita"])
            for v in h["provincias"].values():
                for c in v["cifras"]:
                    self.assertNotRegex(c["n"], r"^\d+\.\d")


if __name__ == "__main__":
    unittest.main()
