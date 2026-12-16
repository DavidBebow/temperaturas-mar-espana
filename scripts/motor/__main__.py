"""Motor único de noticias · capa 5: pasada diaria y salida.

    python3 -m motor [--hoy AAAA-MM-DD] [--salida docs/prensa/motor]        (desde scripts/)

Escribe un solo fichero, hoy.json, con tres niveles (enviar, noticias, parte por provincia), guarda estado.json (lo que ya
se dijo, para saber qué es nuevo) y una copia fechada en historial/. No llama a ninguna API ni necesita ningún ordenador.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from . import datos, edicion as E, preguntas as P

VERSION = "0.1.0"


def pasada(hoy: date, raiz: Path, estado: dict) -> dict:
    series, L = datos.cargar(raiz)
    corte_red = Counter(s.corte for s in series.values() if s.corte).most_common(1)[0][0]
    cands, descartes = [], []
    for S in series.values():
        if not S.corte or (corte_red - S.corte).days > 10:
            descartes.append({"estacion": S.nombre, "motivo": f"sin dato validado reciente (último, {S.corte})"})
            continue
        cands.extend(P.todas(S, S.corte))

    # ---- novedad frente a lo ya dicho, puertas y puntuación (una sola escala)
    for c in cands:
        ant = estado.get(c["id"])
        c["nuevo"] = ant is None or ant["firma"] != c["firma"]
        c["desde_dia"] = hoy.isoformat() if c["nuevo"] else ant["desde_dia"]
        c["motivos"] = E.puertas(c, hoy, corte_red)
        pob = (L["provincias"].get(c["prov"]) or {}).get("pob")
        c["p"] = E.puntuar(c, hoy, c["nuevo"], pob)
        c["texto"] = E.texto(c)
        c["pasa"] = not c["motivos"]

    refs = [c for c in cands if c["es_ref"] and (L["provincias"][c["prov"]].get("ref_tipo") != "respaldo")]
    piezas = []

    # ---- pieza nacional 1: el año, capital a capital (con sus versiones provinciales: los mismos candidatos)
    def de_ref(ind):
        return [c for c in refs if c["indicador"] == ind and c["n_anios"] >= E.MIN_ANIOS and c["corte"] == corte_red.isoformat()]
    anio, noches, proy = de_ref("anio_calor"), de_ref("anio_noches"), {c["prov"]: c for c in de_ref("cierre_anio_calor")}
    if anio:
        prim = [c for c in anio if c["comp"]["puesto"] == 1]
        prim_n = [c for c in noches if c["comp"]["puesto"] == 1]
        seg = [c for c in prim if proy.get(c["prov"], {}).get("estado") == "seguro"]
        nac = P.nacional(series, corte_red)
        r, a = nac["records"], nac["anomalos"]
        coc = r["calor"] / r["frio"] if r["frio"] else None
        prev = {k: v for k, v in nac["records_cociente_previos"].items() if v is not None}
        mayor_prev = max(prev.items(), key=lambda kv: kv[1]) if prev else None
        larga = max(prim, key=lambda c: c["n_anios"]) if prim else None
        firma = f"{len(prim)}/{len(anio)}:{len(seg)}"
        ant = estado.get("nacional:anio_calor")
        nuevo = ant is None or ant["firma"] != firma
        cifras = [{"n": f"{len(prim)} de {len(anio)}", "l": f"capitales con {E.MIN_ANIOS} años o más de serie en las que {hoy.year} va primero"},
                  {"n": str(len(seg)), "l": "en las que el récord anual ya es seguro"},
                  {"n": f"{len(prim_n)} de {len(noches)}", "l": "con las noches más cálidas de su serie"}]
        if coc:
            cifras.append({"n": E.f1(coc), "l": f"récords diarios de calor por cada uno de frío ({r['calor']} y {r['frio']}, en {r['estaciones']} estaciones)"})
        if a["dias"]:
            cifras.append({"n": f"{round(100 * a['calidos'] / a['dias'])} %", "l": f"de los días por encima de lo que en 1961-1990 solo se superaba uno de cada diez ({a['estaciones']} estaciones)"})
        tit = (f"{hoy.year} es el año más cálido en {len(prim)} de {len(anio)} capitales con serie larga de AEMET"
               + (f", y en {len(seg)} ya es seguro que lo será" if seg else ""))
        ent = (f"Con datos validados hasta el {E.fecha_larga(corte_red.isoformat())}."
               + (f" La serie más larga en primer puesto es la de {larga['lugar']}, desde {larga['desde']}." if larga else "")
               + (f" En el año se han batido {r['calor']} récords diarios de calor y {r['frio']} de frío" + (f"; el mayor cociente anterior desde 1980 fue {E.f1(mayor_prev[1])}, en {mayor_prev[0]}." if mayor_prev else ".") if coc else ""))
        A = len(prim) / max(1, len(anio))
        base = {"pregunta": "periodo", "n_anios": larga["n_anios"] if larga else 0, "comp": {"puesto": 1}, "corte": corte_red.isoformat(), "unidad": "n"}
        p = E.puntuar(base, hoy, nuevo, None, "nacional", alcance=min(1.0, 0.4 + A))
        piezas.append({"id": "nacional:anio_calor", "ambito": "nacional", "tipo": "balance_anual", "titular": tit, "entradilla": ent, "cifras": cifras,
                       "corte": corte_red.isoformat(), "p": p, "nuevo": nuevo, "firma": firma, "pasa": len(prim) >= 5,
                       "desde_dia": hoy.isoformat() if nuevo else ant["desde_dia"],
                       "limites": ["Una estación por capital: no es una media de España.", "El año no está cerrado; «seguro» significa que ni el final de año más frío de la serie cambiaría el puesto.",
                                   "Las series de aeropuertos y ciudades pueden incluir efecto de isla de calor y cambios de emplazamiento."],
                       "metodo": "Temperatura media diaria validada de AEMET, del 1 de enero al día de corte, comparada con la misma ventana de todos los años de cada serie.",
                       "versiones": [{"prov": c["prov"], "lugar": c["lugar"], "id": c["id"], "puesto": c["comp"]["puesto"], "de": c["comp"]["de"], "valor": round(c["valor"], 2),
                                      "cierre": proy.get(c["prov"], {}).get("estado"), "prob_record": proy.get(c["prov"], {}).get("valor")} for c in sorted(anio, key=lambda c: c["prov"])]})

    # ---- pieza nacional 2: rachas secas entre las tres mayores para la fecha
    secas = [c for c in refs if c["indicador"] == "racha_seca" and c["pasa"]]
    if len(secas) >= 3:
        mx = max(secas, key=lambda c: c["valor"])
        firma = f"{len(secas)}:{sum(c['comp']['puesto'] == 1 for c in secas)}"
        ant = estado.get("nacional:racha_seca")
        nuevo = ant is None or ant["firma"] != firma
        base = {"pregunta": "racha", "n_anios": mx["n_anios"], "comp": {"puesto": 2}, "corte": corte_red.isoformat()}
        piezas.append({"id": "nacional:racha_seca", "ambito": "nacional", "tipo": "racha", "nuevo": nuevo, "firma": firma, "pasa": True,
                       "titular": f"{len(secas)} capitales llevan una de las tres rachas sin lluvia más largas de su serie para esta fecha; la mayor, {mx['lugar']}, {mx['valor']} días",
                       "entradilla": f"Días seguidos sin un día de 1 mm, con datos validados hasta el {E.fecha_larga(corte_red.isoformat())}. En {sum(c['comp']['puesto'] == 1 for c in secas)} es la más larga para la fecha.",
                       "cifras": [{"n": str(len(secas)), "l": "capitales"}, {"n": str(mx["valor"]), "l": f"días en {mx['lugar']}"}], "corte": corte_red.isoformat(),
                       "p": E.puntuar(base, hoy, nuevo, None, "nacional", alcance=min(1.0, 0.3 + len(secas) / 20)), "desde_dia": hoy.isoformat() if nuevo else ant["desde_dia"],
                       "limites": ["Una estación por capital.", "Se compara con la racha que había en curso ese mismo día de cada año."],
                       "metodo": "Precipitación diaria validada de AEMET.", "versiones": [{"prov": c["prov"], "lugar": c["lugar"], "id": c["id"], "dias": c["valor"], "puesto": c["comp"]["puesto"]} for c in secas]})

    # ---- piezas provinciales. El año de cada capital es UNA sola pieza (la versión provincial de la nacional), no seis.
    TEMA_ANIO = ("cierre_anio_calor", "anio_calor", "dias_35", "dias_30", "noches_20", "anio_noches")
    por_est = defaultdict(dict)
    for c in cands:
        por_est[c["estacion"]["ind"]][c["indicador"]] = c
    usados = set()
    for ind_est, d in por_est.items():
        miembros = [d[k] for k in TEMA_ANIO if k in d and d[k]["pasa"]]
        if not miembros or not miembros[0]["es_ref"]:
            usados.update(c["id"] for c in miembros)          # las estaciones que no son la de referencia solo cuentan en la nacional
            continue
        cab = miembros[0]
        fuerte = (cab["indicador"] == "cierre_anio_calor" and cab["estado"] == "seguro") or (cab["indicador"] != "cierre_anio_calor" and (cab["comp"].get("puesto") == 1 or cab.get("record_seguro")))
        firma = "|".join(f"{c['indicador']}={c['firma']}" for c in miembros)
        idp = f"anio:{hoy.year}:{ind_est}"
        ant = estado.get(idp)
        es_nuevo = ant is None or ant["firma"] != firma
        mejor = max(miembros, key=lambda c: c["p"]["puntos"])
        pob = (L["provincias"].get(cab["prov"]) or {}).get("pob")
        piezas.append({"id": idp, "ambito": "provincial", "tipo": "balance_anual", "indicador": cab["indicador"], "prov": cab["prov"], "lugar": cab["lugar"],
                       "estacion": cab["estacion"], "es_ref": True, "corte": cab["corte"], "p": E.puntuar(mejor, hoy, es_nuevo, pob), "nuevo": es_nuevo, "firma": firma,
                       "pasa": True, "fuerte": fuerte, "desde_dia": hoy.isoformat() if es_nuevo else ant["desde_dia"], **cab["texto"],
                       "cifras": [{"indicador": c["indicador"], "texto": c["texto"]["titular"], "detalle": c["texto"]["entradilla"]} for c in miembros[1:]],
                       "n_anios": cab["n_anios"], "pieza_nacional": "nacional:anio_calor"})
        usados.update(c["id"] for c in miembros)
    for c in sorted(cands, key=lambda c: -c["p"]["puntos"]):
        if not c["pasa"] or c["id"] in usados:
            continue
        usados.add(c["id"])
        fuerte = c["pregunta"] == "record" or c["comp"].get("puesto") == 1
        piezas.append({"id": c["id"], "ambito": "provincial", "tipo": c["pregunta"], "indicador": c["indicador"], "prov": c["prov"], "lugar": c["lugar"],
                       "estacion": c["estacion"], "es_ref": c["es_ref"], "corte": c["corte"], "p": c["p"], "nuevo": c["nuevo"], "firma": c["firma"], "pasa": True,
                       "fuerte": fuerte, "desde_dia": c["desde_dia"], **c["texto"], "valor": c["valor"], "comp": c["comp"], "n_anios": c["n_anios"]})

    # ---- niveles
    for z in piezas:
        z["nivel"] = "enviar" if (z["pasa"] and z["nuevo"] and z["p"]["puntos"] >= E.UMBRAL_ENVIAR[z["ambito"]] and (z["ambito"] == "nacional" or (z.get("es_ref") and z.get("fuerte")))) else "noticia"
    piezas.sort(key=lambda z: (z["nivel"] != "enviar", -z["p"]["puntos"]))

    # ---- parte de cada provincia: siempre hay uno, con la estación de referencia y su fecha de corte
    partes = {}
    por_prov = defaultdict(dict)
    for c in cands:
        if c["es_ref"]:
            por_prov[c["prov"]][c["indicador"]] = c
    for cod, P_ in sorted(L["provincias"].items()):
        d = por_prov.get(cod)
        if not d:
            partes[cod] = {"nombre": P_["nombre"], "sin_dato": True, "texto": "Sin serie diaria validada reciente de AEMET para esta provincia."}
            continue
        lineas = []
        for ind in ("anio_calor", "mes_calor", "anio_lluvia", "racha_seca", "cierre_anio_calor"):
            c = d.get(ind)
            if c and (ind != "racha_seca" or c["valor"] >= 10):
                lineas.append({"indicador": ind, "titular": c["texto"]["titular"], "detalle": c["texto"]["entradilla"], "nuevo": c["nuevo"], "noticia": c["pasa"]})
        algun = next(iter(d.values()))
        partes[cod] = {"nombre": P_["nombre"], "lugar": algun["lugar"], "estacion": algun["estacion"], "corte": algun["corte"], "lineas": lineas,
                       "piezas": [z["id"] for z in piezas if z.get("prov") == cod]}

    # ---- comprobación final: una sola cifra por lugar e indicador (si fallara, es un error del motor, no una noticia)
    rep = [k for k, n in Counter((c["id"]) for c in cands).items() if n > 1]
    nuevo_estado = {c["id"]: {"firma": c["firma"], "desde_dia": c["desde_dia"]} for c in cands}
    nuevo_estado.update({z["id"]: {"firma": z["firma"], "desde_dia": z["desde_dia"]} for z in piezas})
    resumen = {"candidatos": len(cands), "piezas": len(piezas), "enviar": sum(z["nivel"] == "enviar" for z in piezas),
               "motivos_descartes": dict(Counter(m.split(" (")[0].split(" de ")[0] for c in cands for m in c["motivos"]).most_common(12))}
    return {"motor": VERSION, "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "hoy": hoy.isoformat(), "corte_validado": corte_red.isoformat(),
            "resumen": resumen, "coherencia": {"cifras_duplicadas": rep}, "piezas": piezas, "provincias": partes, "estaciones_fuera": descartes}, nuevo_estado


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoy")
    ap.add_argument("--raiz", default=str(datos.RAIZ))
    ap.add_argument("--salida", default=None)
    ap.add_argument("--sin-estado", action="store_true", help="no lee ni escribe estado.json (pruebas)")
    a = ap.parse_args()
    raiz = Path(a.raiz)
    hoy = date.fromisoformat(a.hoy) if a.hoy else date.today()
    sal = Path(a.salida) if a.salida else raiz / "docs" / "prensa" / "motor"
    sal.mkdir(parents=True, exist_ok=True)
    fe = sal / "estado.json"
    estado = {} if a.sin_estado or not fe.exists() else json.loads(fe.read_text(encoding="utf-8"))
    out, nuevo = pasada(hoy, raiz, estado)
    (sal / "hoy.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.sin_estado:
        fe.write_text(json.dumps(nuevo, ensure_ascii=False), encoding="utf-8")
        (sal / "historial").mkdir(exist_ok=True)
        (sal / "historial" / f"{hoy.isoformat()}.json").write_text(json.dumps({k: out[k] for k in ("hoy", "corte_validado", "resumen")} | {"piezas": [{k: z.get(k) for k in ("id", "nivel", "titular", "p")} for z in out["piezas"]]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["resumen"], ensure_ascii=False))


if __name__ == "__main__":
    main()
