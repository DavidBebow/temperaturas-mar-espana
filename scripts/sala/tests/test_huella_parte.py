#!/usr/bin/env python3
"""Pruebas del parte diario de cambio climático (2-12-2026): casilla de España, clima_ayer, huella_dia, huella_30 y la regla de elección añadida.

Con datos construidos a mano (no dependen del día): las 52 provincias tienen clima_ayer con fecha de ayer; ningún titular de huella sale con nivel no
significativo; con un día en que todas las capitales están a nivel 0 no titula ninguna pieza de huella y la casilla de España lo dice; si el titular
tiene el dato de más de 3 días y hay huella que es noticia, titula la huella, y si no, se queda lo que había; ninguna expresión retirada («N veces más
probable», «por el cambio climático», «por el calentamiento», «histórico», «sin precedentes»); las claves antiguas de cada provincia siguen.
Si el repositorio está completo (docs/huella/ y docs/prensa/), además se genera la portada del día y se comprueba de punta a punta."""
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
import portada_bloques as B  # noqa: E402
import huella_parte as HP  # noqa: E402

HOY = date(2026, 12, 2)
AYER = HOY - timedelta(days=1)
RETIRADAS = re.compile(r"veces más probable|veces menos probable|por el cambio climático|por el calentamiento|debido al calentamiento|hist[óo]ric|sin precedentes", re.I)
CLAVES_ANTIGUAS_PROVINCIA = ["slug", "cod", "nombre", "url", "url_completa", "titular", "entradilla", "origen", "tipo", "dato_hasta", "fuente", "sin_serie_larga",
                             "enlaces", "es_noticia", "respaldo", "eleccion", "rango", "novedad", "dias_titular", "cambia_respecto_a_ayer", "regla", "estacion",
                             "antes", "ahora", "indicador", "cifras", "alternativas", "n_alternativas", "contexto", "periodo", "revision"]


def tmed(valor=12.7, nivel=0, signif=True, lado="calido", pb=0.36, pa=0.48, metodo="normal"):
    return {"valor": valor, "lado": lado, "metodo": metodo, "T_antes": 0.1, "T_ahora": 0.1, "T_tope": False, "PR": 1.3, "pr_min": 1.0, "pr_max": 1.6,
            "significativo": signif, "nivel": nivel, "p_antes": pb, "p_ahora": pa, "anios_antes": 30, "anios_ahora": 30}


def escribir_capital(raiz: Path, slug: str, capital: str, fecha=AYER, t=None, ultimos=None, tipo="era5", provisional=True):
    t = t or tmed()
    ultimos = ultimos if ultimos is not None else [0] * 30
    ini = date.fromisoformat(str(fecha)) - timedelta(days=len(ultimos) - 1)
    h = {"slug": slug, "cod": "00", "capital": capital, "provincia": capital, "estacion": "reanálisis ERA5 en la celda de " + capital if tipo == "era5" else capital.upper(),
         "tipo_fuente": tipo, "citabilidad": "media", "fecha_dato": str(fecha), "provisional": provisional,
         "fuente_dia": "reanálisis/predicción, pendiente de validar por AEMET" if provisional else "validado por AEMET",
         "hoy": {"tmed": t, "indice": t["nivel"], "nivel_texto": "Nivel 0"},
         "ultimos_30": [{"fecha": str(ini + timedelta(days=i)), "indice": v} for i, v in enumerate(ultimos)]}
    d = Path(raiz) / "docs" / "huella"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{slug}.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")


def escribir_indice(raiz: Path, niveles: dict, fecha=AYER, total=52):
    caps = [{"slug": s, "capital": s.capitalize(), "indice": n, "indice_ref": n, "PR_tmed": 1.0 + abs(n or 0), "fecha_dato": str(fecha)} for s, n in niveles.items()]
    (Path(raiz) / "docs" / "huella" / "index.json").write_text(json.dumps({
        "n_capitales": total, "fecha_referencia": str(fecha), "fecha_dato": str(fecha), "provisional": True, "n_estaciones_aemet": 24, "n_era5": 28, "capitales": caps}), encoding="utf-8")


def raiz_52(ultimos=None, nivel=0, signif=True):
    tmp = tempfile.TemporaryDirectory()
    for _cod, slug, nombre in B.PROVINCIAS:
        escribir_capital(Path(tmp.name), slug, nombre, t=tmed(nivel=nivel, signif=signif), ultimos=ultimos)
    escribir_indice(Path(tmp.name), {slug: nivel for _c, slug, _n in B.PROVINCIAS})
    return tmp


class ClimaAyer(unittest.TestCase):
    def test_52_provincias_con_fecha_de_ayer(self):
        tmp = raiz_52()
        claves = None
        for _cod, slug, _n in B.PROVINCIAS:
            c = HP.clima_ayer(Path(tmp.name), slug, HOY)
            self.assertEqual(c["fecha"], str(AYER), slug)
            self.assertTrue(c["es_de_ayer"], slug)
            for k in ("temperatura_media", "nivel", "frase", "fuente", "provisional"):
                self.assertIsNotNone(c[k], f"{slug}: {k}")
            self.assertIn("provisional", c["fuente"], slug)
            self.assertFalse(RETIRADAS.search(c["frase"] + c["fuente"]), slug)
            claves = claves or set(c)
            self.assertEqual(set(c), claves, slug)

    def test_sin_dato_mantiene_las_claves(self):
        tmp = raiz_52()
        vacio = HP.clima_ayer(Path(tmp.name), "no-existe", HOY)
        self.assertTrue(vacio["sin_dato"])
        self.assertIsNone(vacio["fecha"])
        self.assertTrue({"fecha", "temperatura_media", "nivel", "frase", "fuente", "provisional"} <= set(vacio))

    def test_frase_con_frecuencia_y_sin_razon_de_probabilidad(self):
        tmp = raiz_52()
        c = HP.clima_ayer(Path(tmp.name), "murcia", HOY)
        self.assertRegex(c["frase"], r"unas 11 veces al año en 1961-1990 y ahora unas 15 veces al año")

    def test_nivel_no_significativo_es_cero(self):
        tmp = raiz_52(nivel=4, signif=False)
        self.assertEqual(HP.clima_ayer(Path(tmp.name), "murcia", HOY)["nivel"], 0)


class PiezasDeProvincia(unittest.TestCase):
    def test_huella_dia_solo_con_nivel_3_y_significativo(self):
        for nivel, signif, esperado in [(3, True, True), (-3, True, True), (2, True, False), (4, False, False), (0, True, False)]:
            tmp = tempfile.TemporaryDirectory()
            escribir_capital(Path(tmp.name), "murcia", "Murcia", t=tmed(valor=24.1, nivel=nivel, signif=signif, lado="frio" if nivel < 0 else "calido", pb=0.02, pa=0.1))
            pz = HP.pieza_huella_dia(PF, Path(tmp.name), "murcia", "Murcia", HOY)
            self.assertEqual(pz["es_noticia"], esperado, (nivel, signif))
            if esperado:
                self.assertIn("Ayer en Murcia", pz["titular"])
                self.assertRegex(pz["titular"], r"antes se daba .* y ahora ")
                self.assertFalse(RETIRADAS.search(pz["titular"] + pz["entradilla"]))
            else:
                self.assertTrue(pz["motivo"])

    def test_huella_dia_viejo_no_es_noticia(self):
        tmp = tempfile.TemporaryDirectory()
        escribir_capital(Path(tmp.name), "murcia", "Murcia", fecha=HOY - timedelta(days=5), t=tmed(nivel=4))
        self.assertFalse(HP.pieza_huella_dia(PF, Path(tmp.name), "murcia", "Murcia", HOY)["es_noticia"])

    def test_huella_30_umbrales(self):
        casos = [([1] * 10 + [0] * 20, True), ([1] * 9 + [0] * 21, False), ([3, 3, 3] + [0] * 27, True), ([3, 3] + [1] * 5 + [0] * 23, False),
                 ([-1] * 10 + [0] * 20, True), ([0] * 30, False)]
        for ult, esperado in casos:
            tmp = tempfile.TemporaryDirectory()
            escribir_capital(Path(tmp.name), "murcia", "Murcia", ultimos=ult)
            pz = HP.pieza_huella_30(PF, Path(tmp.name), "murcia", "Murcia", HOY)
            self.assertEqual(pz["es_noticia"], esperado, ult)
            self.assertFalse(RETIRADAS.search(pz["titular"] + pz["entradilla"]), ult)
        tmp = tempfile.TemporaryDirectory()
        escribir_capital(Path(tmp.name), "murcia", "Murcia", ultimos=[1] * 20 + [0] * 10)
        self.assertEqual(HP.pieza_huella_30(PF, Path(tmp.name), "murcia", "Murcia", HOY)["titular"],
                         "Murcia: 20 de los últimos 30 días, más cálidos de lo que era normal en 1961-1990")

    def test_ficha_completa(self):
        tmp = tempfile.TemporaryDirectory()
        escribir_capital(Path(tmp.name), "murcia", "Murcia", ultimos=[1] * 20 + [0] * 10)
        f = HP.pieza_huella_30(PF, Path(tmp.name), "murcia", "Murcia", HOY)["ficha"]
        self.assertTrue(f["grafico"].endswith("/huella/graf/murcia.svg"))
        self.assertTrue(f["csv"].endswith("/huella/csv/murcia.csv"))
        self.assertIn("Huella climática del día, Murcia, 1 de diciembre de 2026", f["cita"])
        self.assertTrue(f["como_se_ha_calculado"])
        txt = " ".join(f["lo_que_este_dato_no_dice"])
        for k in ("ciudad de Murcia, no la provincia", "provisional", "reanálisis ERA5"):
            self.assertIn(k, txt)

    def test_csv(self):
        tmp = tempfile.TemporaryDirectory()
        escribir_capital(Path(tmp.name), "murcia", "Murcia", ultimos=[1, None, 3])
        self.assertEqual(HP.escribir_csv(Path(tmp.name)), 1)
        lineas = (Path(tmp.name) / "docs" / "huella" / "csv" / "murcia.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 4)
        self.assertEqual(HP.escribir_csv(Path(tmp.name)), 0)


class CasillaEspana(unittest.TestCase):
    def test_todas_a_cero_lo_dice(self):
        tmp = raiz_52()
        c = HP.casilla_espana(Path(tmp.name), HOY)
        self.assertTrue(c["texto"].startswith("Ayer, ninguna capital"), c["texto"])
        self.assertEqual(c["n"], 0)
        self.assertTrue(c["sin_sello"])
        self.assertNotIn("sello", {k for k in c if k != "sin_sello"})

    def test_con_capitales_positivas(self):
        tmp = tempfile.TemporaryDirectory()
        niveles = {s: 0 for _c, s, _n in B.PROVINCIAS}
        niveles.update({"murcia": 3, "madrid": 1, "sevilla": 4, "lleida": -2})
        escribir_capital(Path(tmp.name), "murcia", "Murcia")
        escribir_indice(Path(tmp.name), niveles)
        c = HP.casilla_espana(Path(tmp.name), HOY)
        self.assertEqual((c["n"], c["m_nivel3"]), (3, 2))
        self.assertIn("Ayer, 3 de 52 capitales", c["texto"])
        self.assertIn("2, con nivel 3 o más", c["texto"])
        self.assertIn("La más marcada, Sevilla", c["texto"])
        self.assertFalse(RETIRADAS.search(c["texto"]))

    def test_menos_del_80_por_ciento_no_habla_de_espana(self):
        tmp = tempfile.TemporaryDirectory()
        escribir_capital(Path(tmp.name), "murcia", "Murcia")
        escribir_indice(Path(tmp.name), {s: 1 for _c, s, _n in B.PROVINCIAS[:30]})
        self.assertIsNone(HP.casilla_espana(Path(tmp.name), HOY))


class Eleccion(unittest.TestCase):
    def _huella(self, noticia=True):
        return PF.pieza(clave="huella_30", origen="huella_parte", tipo="huella_30", titular="Murcia: 20 de los últimos 30 días", dato_hasta=str(AYER), es_noticia=noticia,
                        rango=PF.RANGO["huella_30"], cifra="a1", no_record=True, solo_regla=True)

    def _otra(self, dh, **kw):
        return PF.pieza(clave="mes", origen="mes", tipo="lo_que_va_mes", titular="Murcia: lo que va de noviembre", dato_hasta=str(dh), es_noticia=True, rango=60, cifra="m1", **kw)

    def test_titular_viejo_cede_a_la_huella(self):
        tit, resto, info = PF.elegir("murcia", [self._otra(HOY - timedelta(days=5)), self._huella()], HOY, {}, set())
        self.assertEqual(tit["clave"], "huella_30")
        self.assertEqual(info["huella"]["sustituye"], "mes")
        self.assertIn("mes", [r["clave"] for r in resto])

    def test_titular_de_hace_3_dias_se_queda(self):
        tit, _r, info = PF.elegir("murcia", [self._otra(HOY - timedelta(days=3)), self._huella()], HOY, {}, set())
        self.assertEqual(tit["clave"], "mes")
        self.assertIsNone(info["huella"]["sustituye"])

    def test_sin_huella_noticia_se_queda_lo_que_habia(self):
        tit, resto, _i = PF.elegir("murcia", [self._otra(HOY - timedelta(days=8)), self._huella(noticia=False)], HOY, {}, set())
        self.assertEqual(tit["clave"], "mes")
        self.assertIn("huella_30", [r["clave"] for r in resto])

    def test_huella_no_compite_con_un_titular_fresco(self):
        tit, _r, _i = PF.elegir("murcia", [self._otra(AYER), self._huella()], HOY, {}, set())
        self.assertEqual(tit["clave"], "mes")

    def test_huella_dia_gana_a_huella_30(self):
        d = self._huella()
        d.update(clave="huella_dia", tipo="huella_dia", titular="Ayer en Murcia: un día cálido", cifra="d1")
        tit, _r, _i = PF.elegir("murcia", [self._otra(HOY - timedelta(days=9)), self._huella(), d], HOY, {}, set())
        self.assertEqual(tit["clave"], "huella_dia")

    def test_huella_sin_titular_viejo_no_pasa_a_respaldo(self):
        """Respaldo (generaciones, sin fecha) también cede a la huella que es noticia."""
        gen = PF.pieza(clave="gen:x", origen="generaciones", tipo="cambio_g4", titular="Murcia: de 62 a 73 días", dato_hasta=None, es_noticia=False, contexto=True, rango=20, cifra="g")
        tit, _r, info = PF.elegir("murcia", [gen, self._huella()], HOY, {}, set())
        self.assertEqual(tit["clave"], "huella_30")


@unittest.skipUnless((RAIZ / "docs" / "huella" / "index.json").exists() and (RAIZ / "docs" / "prensa" / "portada.json").exists(), "repositorio incompleto")
class DiaRealCompleto(unittest.TestCase):
    """Genera la portada del día con los datos del repositorio, sin escribir nada."""

    @classmethod
    def setUpClass(cls):
        import portada_prensa as P
        idx = json.loads((RAIZ / "docs" / "huella" / "index.json").read_text(encoding="utf-8"))
        cls.hoy = date.fromisoformat(idx["fecha_dato"]) + timedelta(days=1)
        cls.p = P.generar(cls.hoy, RAIZ, False)

    def test_52_con_clima_ayer_de_ayer(self):
        por = self.p["tu_provincia"]["por_slug"]
        self.assertEqual(len(por), 52)
        for slug, it in por.items():
            ca = it["clima_ayer"]
            self.assertEqual(ca["fecha"], str(self.hoy - timedelta(days=1)), slug)
            self.assertTrue(ca["es_de_ayer"], slug)

    def test_claves_antiguas(self):
        for slug, it in self.p["tu_provincia"]["por_slug"].items():
            faltan = [k for k in CLAVES_ANTIGUAS_PROVINCIA if k not in it]
            self.assertEqual(faltan, [], slug)
        for k in ("dato_del_dia", "mas_historias", "carreras", "tal_dia_como_hoy", "espana_ayer", "provincias", "lo_que_viene", "el_cambio", "hoy", "historia_semana",
                  "otras", "tu_provincia", "historia_del_dia", "mas", "datos_del_dia", "contexto"):
            self.assertIn(k, self.p, k)

    def test_hoy_abre_con_la_casilla_de_huella(self):
        cas = self.p["hoy"]["casillas"]
        self.assertEqual(cas[0]["id"], "huella_ayer")
        self.assertLessEqual(len(cas), 4)
        self.assertNotEqual(self.p["hoy"].get("abre", {}) and self.p["hoy"]["abre"].get("id"), "huella_ayer")

    def test_ningun_titular_de_huella_no_significativo_ni_con_palabras_retiradas(self):
        for slug, it in self.p["tu_provincia"]["por_slug"].items():
            if it.get("huella"):
                self.assertTrue(it["es_noticia"], slug)
                self.assertFalse(RETIRADAS.search(it["titular"] + it["entradilla"]), slug)
                if it["tipo"] == "huella_dia":
                    t = json.loads((RAIZ / "docs" / "huella" / f"{slug}.json").read_text(encoding="utf-8"))["hoy"]["tmed"]
                    self.assertTrue(t["significativo"] and abs(t["nivel"]) >= 3, slug)


if __name__ == "__main__":
    unittest.main()
