#!/usr/bin/env python3
"""Pruebas de scripts/tres_estantes.py (portada de tres estantes, 30-11-2026).

Usan el día real del 30-11 congelado (portada_dia_real_2026-11-30.json.gz: lo que generó `portada_prensa.generar` ese día con los datos del repositorio)
y pruebas pequeñas con datos construidos a mano para las reglas (fusión de marcos, variedad, rueda semanal, mínimos de provincia, incoherencias).
Comprueban, entre otras cosas: `hoy`, `historia_semana` y `otras` en el día real; ninguna familia repetida en `otras`; la historia de la semana igual de lunes a
domingo; 52 provincias con titular y mínimos respetados; y que siguen todas las claves antiguas de portada.json (el plugin 7.7.1 pinta igual)."""
import gzip
import json
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent.parent))
import tres_estantes as TE  # noqa: E402

D = json.load(gzip.open(AQUI / "portada_dia_real_2026-11-30.json.gz", "rt", encoding="utf-8"))
P = D["portada"]
HOY = date(2026, 11, 30)


def _textos(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _textos(v)
    elif isinstance(o, list):
        for v in o:
            yield from _textos(v)


class DiaReal(unittest.TestCase):
    def test_hoy(self):
        h = P["hoy"]
        self.assertIn(len(h["casillas"]), (3, 4))
        self.assertTrue(h["dato_hasta"])
        for c in h["casillas"]:
            for k in ("id", "familia", "etiqueta", "valor", "texto", "fecha_dato", "provisional", "fuente"):
                self.assertIn(k, c, f"casilla {c.get('id')} sin {k}")
            self.assertIn(c["familia"], TE.FAMILIAS)
            self.assertNotIn("sin dato", c["texto"].lower())
        ids = {c["id"] for c in h["casillas"]}
        self.assertTrue({"prevision", "extremos_ayer", "mar"} <= ids or len(ids) >= 3)
        if h["abre"]:                                       # si abre una pieza, es Excepcional y nunca un marco
            self.assertEqual(h["abre"]["sello"], "excepcional")
            self.assertNotEqual(h["abre"]["familia"], "marco")

    def test_hoy_lluvia_y_nombre_de_estacion(self):
        c = next(c for c in P["espana_ayer"]["cifras"] if c["id"] == "lluvia_24h")
        self.assertEqual(c["estado"], "ok")
        self.assertNotIn("1167H", json.dumps(P["espana_ayer"], ensure_ascii=False))
        mn = next(c for c in P["espana_ayer"]["cifras"] if c["id"] == "tmin_red")
        self.assertNotRegex(mn["texto"], r"\b\d{4}[A-Z]\b")

    def test_historia_de_la_semana(self):
        h = P["historia_semana"]
        self.assertEqual(h["regla"], "G4")
        self.assertEqual(h["semana"], {"desde": "2026-11-30", "hasta": "2026-12-06"})
        self.assertTrue(h["titular"] and h["entradilla"] and h["frase_citar"])
        self.assertLessEqual(len(h["cifras"]), 3)
        self.assertGreaterEqual(len(h["cifras"]), 1)
        self.assertTrue(h["grafico"]["svg"].endswith(".svg") and h["grafico"]["csv"].endswith(".csv"))
        self.assertGreater(len(h["tabla"]["filas"]), 20)
        self.assertTrue(all(f["enlace"].startswith("/prensa/noticia/") for f in h["tabla"]["filas"]))
        self.assertTrue(h["metodo"] and h["limites"])
        self.assertEqual(h["proxima_semana"]["regla"], "G3")
        self.assertEqual(len(re.findall(r"[.!?](?:\s|$)", h["entradilla"])), 2)          # entradilla de dos frases

    def test_otras(self):
        o = P["otras"]
        self.assertGreaterEqual(len(o["piezas"]), 2)
        self.assertLessEqual(len(o["piezas"]), 4)
        for t in o["piezas"]:
            for k in ("id", "familia", "titular", "cifra_grande", "linea", "dato_hasta"):
                self.assertIn(k, t)

    def test_otras_sin_familia_repetida(self):
        fam = [t["familia"] for t in P["otras"]["piezas"]]
        self.assertEqual(len(fam), len(set(fam)), f"familias repetidas en otras: {fam}")
        self.assertNotIn(P["historia_semana"]["familia"], fam)            # ni la de la historia de la semana
        self.assertEqual(P["otras"]["avance_proxima_semana"]["regla"], "G3")   # el avance va aparte

    def test_tarjetas_y_hoy_no_repiten_pieza(self):
        ids = [t["id"] for t in P["otras"]["piezas"]]
        if P["hoy"]["abre"]:
            self.assertNotIn(P["hoy"]["abre"]["id"], ids)

    def test_52_provincias(self):
        tp = P["tu_provincia"]
        self.assertEqual(tp["n"], 52)
        self.assertEqual(len(tp["por_slug"]), 52)
        for slug, it in tp["por_slug"].items():
            self.assertTrue(it["titular"], slug)
            self.assertIn("sin_serie_larga", it)
            self.assertLessEqual(len(it["cifras"]), 4)
            self.assertTrue(it["enlaces"]["medio"].endswith(f"provincia={slug}"))
            if not it["sin_serie_larga"]:
                self.assertEqual(len(it["cifras"]), 4, slug)
                self.assertTrue(TE.cumple_minimos(it["antes"], it["ahora"]), f"{slug}: {it['antes']} → {it['ahora']} no pasa los mínimos")
                self.assertTrue(it["entradilla"], slug)
                self.assertRegex(it["titular"], r"^[^:]+: de [\d,]+ a [\d,]+ (días de 30 °C|noches de 20 °C|días de helada) al año$")

    def test_provincias_sin_serie_dicen_por_que(self):
        for slug, it in P["tu_provincia"]["por_slug"].items():
            if it["sin_serie_larga"]:
                self.assertTrue(it.get("motivo_sin_serie"), slug)

    def test_claves_antiguas_presentes(self):
        faltan = [k for k in D["claves_antes"] if k not in P]
        self.assertEqual(faltan, [], f"faltan claves antiguas: {faltan}")
        for k in ("dato_del_dia", "mas_historias", "carreras", "tal_dia_como_hoy", "espana_ayer", "provincias", "lo_que_viene", "el_cambio"):
            self.assertTrue(P[k], k)

    def test_familia_en_cada_pieza(self):
        piezas = [P["dato_del_dia"]] + P["mas_historias"] + P["datos_del_dia"] + P["contexto"]
        for it in piezas:
            if it.get("origen") != "carrera":
                self.assertIn(it.get("familia"), TE.FAMILIAS, it.get("titular"))

    def test_sin_historico_ni_sin_precedentes(self):
        for k in ("hoy", "historia_semana", "otras", "tu_provincia"):
            for t in _textos(P[k]):
                self.assertNotRegex(t, r"(?i)hist[óo]ric|sin precedentes", f"{k}: {t[:80]}")


class Reglas(unittest.TestCase):
    def test_rueda_semanal_estable_de_lunes_a_domingo(self):
        esperado = {"2026-11-30": "G4", "2026-12-07": "G3", "2026-12-14": "G5", "2026-12-21": "G2", "2026-12-28": "G1", "2027-01-04": "G4"}
        estado = {}
        for lunes, regla in esperado.items():
            l0 = date.fromisoformat(lunes)
            for k in range(7):
                r, lu, rueda = TE.regla_de_la_semana(l0 + timedelta(days=k), estado)
                self.assertEqual(r, regla, f"{l0 + timedelta(days=k)}")
                self.assertEqual(lu, l0)
            estado = {"historia_semana": {"lunes": lunes, "regla": regla}}                 # lo guardado por la semana anterior

    def test_la_rueda_sigue_aunque_no_se_haya_ejecutado_una_semana(self):
        estado = {"historia_semana": {"lunes": "2026-11-30", "regla": "G4"}}
        r, _, _ = TE.regla_de_la_semana(date(2026, 12, 15), estado)                        # dos semanas después: G4 → G3 → G5
        self.assertEqual(r, "G5")

    def test_familia_de(self):
        self.assertEqual(TE.familia_de({"tipo_mesa": "marco_nacional"}), "marco")
        self.assertEqual(TE.familia_de({"tipo_mesa": "record_mes"}), "records")
        self.assertEqual(TE.familia_de({"tipo": "puesto_extremo", "serie": "mediterraneo"}), "mar")
        self.assertEqual(TE.familia_de({"tipo": "racha", "titular": "Cinco días seguidos de lluvia"}), "agua")
        self.assertEqual(TE.familia_de({"tipo": "racha", "titular": "Izaña lleva 7 días con máxima de 4 °C"}), "records")
        self.assertEqual(TE.familia_de({"rasgos": {"emergencia": True}}), "emergencia")
        self.assertEqual(TE.familia_de({"regla": "G4", "origen": "almacen"}), "generaciones")
        self.assertEqual(TE.familia_de({"tipo": "temporada"}), "marco")
        for t in ("exclusiva", "embalses", "episodio", "temperatura_global", "antes_raro", "anomalia_fuerte", "record_fecha"):
            self.assertIn(TE.familia_de({"tipo": t}), TE.FAMILIAS)

    def _marco(self, cola, n, periodo="anio", ini="2026-01-01"):
        return {"tipo_mesa": "marco_nacional", "cola": cola, "periodo": periodo, "clave": {"periodo": ini}, "fecha_dato": "2026-11-25",
                "marco": {"periodo": periodo, "n_primeros": n, "total": 39, "cerrado": False}, "titular": f"x {cola}", "puntuacion": {"puntos": 50 + n}}

    def test_fundir_marcos_por_periodo(self):
        cs = [self._marco("noches", 29), self._marco("calor", 24), self._marco("calor", 5, "mes", "2026-11-01"), {"tipo_mesa": "record_mes", "titular": "otra"}]
        out = TE.fundir_marcos(cs)
        fund = [c for c in out if c.get("fundida")]
        self.assertEqual(len(fund), 1)
        self.assertEqual(len(out), 3)                                                       # año fundido + mes + récord
        t = fund[0]["titular"]
        self.assertIn("va como el año más cálido en 24 de 39 capitales", t)
        self.assertIn("en 29, también el de noches más cálidas", t)
        self.assertEqual([m["cola"] for m in fund[0]["miembros_marco"]], ["calor", "noches"])

    def test_marco_cerrado_dice_ha_sido(self):
        a, b = self._marco("calor", 30), self._marco("noches", 20)
        a["marco"]["cerrado"] = b["marco"]["cerrado"] = True
        self.assertIn("ha sido el año más cálido", TE.fundir_marcos([a, b])[0]["titular"])

    def test_un_marco_nunca_es_excepcional(self):
        m = self._marco("calor", 39)
        m["puntuacion"]["portada"] = True
        m["puntuacion"]["puntos"] = 90
        self.assertIsNone(TE.motivo_excepcional(m))
        self.assertTrue(TE.motivo_excepcional({"tipo_mesa": "record_mes", "puntuacion": {"portada": True, "puntos": 60}}))
        self.assertTrue(TE.motivo_excepcional({"tipo_mesa": "record_mes", "rasgos": {"emergencia": True}, "puntuacion": {"puntos": 10}}))

    def test_regla_de_variedad_a_siete_dias(self):
        est = {}
        TE.anotar(est, date(2026, 11, 26), "hoy", "records", "x", False)
        TE.anotar(est, date(2026, 11, 20), "hoy", "mar", "y", False)
        TE.anotar(est, date(2026, 11, 28), "otras", "agua", "z", True)                     # Excepcional: no bloquea
        self.assertEqual(set(TE.bloqueadas(est, "hoy", HOY)), {"records"})                  # «mar» abrió hace 10 días: libre
        self.assertEqual(TE.bloqueadas(est, "otras", HOY), {})
        TE.anotar(est, HOY, "hoy", "agua", "w", False)                                      # idempotente: rehacer el día no duplica
        TE.anotar(est, HOY, "hoy", "agua", "w", False)
        self.assertEqual(len([e for e in est["historial"] if e["fecha"] == str(HOY) and e["rol"] == "hoy"]), 1)
        self.assertEqual(TE.bloqueadas(est, "hoy", HOY + timedelta(days=1)).keys(), {"records", "agua"})

    def _pieza(self, titular, puntos, fam_tipo, fecha="2026-11-29"):
        return {"titular": titular, "tipo_mesa": fam_tipo, "fecha_dato": fecha, "puntuacion": {"puntos": puntos}, "rasgos": {}, "origen": "mesa"}

    def test_otras_una_por_familia_y_cabeza_rotada(self):
        pool = [self._pieza("a", 80, "record_mes"), self._pieza("b", 75, "record_fecha"), self._pieza("c", 70, "exclusiva"), self._pieza("d", 60, "marco_capital"),
                self._pieza("e", 50, "episodio"), {**self._pieza("g", 90, "cambio_g4"), "regla": "G4"}]
        est = {}
        TE.anotar(est, HOY - timedelta(days=1), "otras", "records", "a", False)
        o = TE.bloque_otras(HOY, pool, est, "generaciones", None, None)
        fam = [t["familia"] for t in o["piezas"]]
        self.assertEqual(len(fam), len(set(fam)))
        self.assertNotIn("generaciones", fam)
        self.assertNotEqual(fam[0], "records")                                              # «records» encabezó ayer
        self.assertTrue(o["piezas"][0]["cabeza"])
        self.assertLessEqual(len(fam), 4)

    def test_otras_descarta_datos_viejos_y_titulares_con_palabras_prohibidas(self):
        pool = [self._pieza("Un dato histórico", 90, "record_mes"), self._pieza("Viejo", 80, "exclusiva", "2026-10-01"), self._pieza("Bueno", 40, "episodio")]
        o = TE.bloque_otras(HOY, pool, {}, None, None, None)
        self.assertEqual([t["titular"] for t in o["piezas"]], ["Bueno"])

    def test_minimos_de_provincia(self):
        self.assertFalse(TE.cumple_minimos(0.1, 0.2))
        self.assertFalse(TE.cumple_minimos(3.0, 7.0))          # diferencia 4: no
        self.assertFalse(TE.cumple_minimos(1.0, 4.9))          # ninguno llega a 5
        self.assertTrue(TE.cumple_minimos(2.0, 7.0))           # el reciente llega a 5 y la diferencia es 5
        self.assertTrue(TE.cumple_minimos(18.9, 11.1))         # bajada: el antiguo es ≥ 5 y la diferencia ≥ 5
        self.assertFalse(TE.cumple_minimos(5.0, 9.0))

    def test_incoherencia_san_javier(self):
        items = [{"id": "a", "titular": "San Javier lleva 329,9 litros por metro cuadrado este otoño", "entradilla": ""},
                 {"id": "b", "titular": "El otoño en San Javier", "entradilla": "San Javier acumula 341,7 l/m² desde el 1 de septiembre."}]
        av = TE.coherencia_cifras(items)
        self.assertEqual(len(av), 1)
        self.assertEqual(av[0]["cifras"], ["329,9", "341,7"])
        pool = [{"titular": items[0]["titular"], "id": "a", "puntuacion": {"puntos": 60}}, {"titular": items[1]["titular"], "entradilla": items[1]["entradilla"], "id": "b", "puntuacion": {"puntos": 50}}]
        self.assertEqual(len(TE.reconciliar(pool, av)), 1)
        self.assertEqual(TE.coherencia_cifras(items[:1]), [])

    def test_carreras_sin_ciudad_repetida(self):
        import portada_bloques as B
        piezas = [{"variable": "tmax", "ciudad": "Madrid", "detalle": [{"ciudad": "Madrid"}, {"ciudad": "Sevilla"}]}]
        self.assertTrue(hasattr(B, "_cabeceras_distintas"))
        ciudades = [p.get("ciudad") for p in P["carreras"]["piezas"] if p.get("ciudad")]
        self.assertEqual(len(ciudades), len(set(ciudades)), f"carreras con ciudad repetida: {ciudades}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
