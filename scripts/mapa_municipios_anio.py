#!/usr/bin/env python3
"""
Año hidrológico en curso para el mapa de lluvias (v1.0.0, 17-12-2026)
=====================================================================
docs/municipios_mapa.json alimenta la capa de municipios de lluvias.html y la ficha
«Cómo va el año hidrológico» de cada pueblo. Se quedó congelado en el 31-8-2026
(año 2025-26, ya cerrado) y el mapa seguía enseñándolo en diciembre.

Este script lo pone al día con lo que ya publica la pasada mensual de ERA5-Land en
docs/prensa/municipal/<provincia>.json: lluvia del año hidrológico en curso, su
normal 1991-2020 a la misma fecha y el puesto entre los años de la serie.

Solo cambia cuatro campos de cada municipio (mm, mediana, puesto, de) y la cabecera
(hasta, dias, referencia). Nombres, rutas, coordenadas, orden y provincias quedan
igual: otros procesos leen de aquí las coordenadas.

No llama a ninguna API. Si los datos mensuales no son más nuevos que el fichero, no
toca nada. Sale con error si menos del 95 % de los municipios encuentra su dato.
"""
import datetime as dt, glob, json, os, sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPA = os.path.join(RAIZ, "docs", "municipios_mapa.json")
PRENSA = os.path.join(RAIZ, "docs", "prensa", "municipal")
INE, MM, MEDIANA, PUESTO, DE = 0, 5, 6, 7, 8


def main():
    mapa = json.load(open(MAPA, encoding="utf-8"))
    ix = json.load(open(os.path.join(PRENSA, "index.json"), encoding="utf-8"))
    fecha = ix["fecha_dato"]
    if "--forzar" not in sys.argv and fecha <= mapa.get("hasta", ""):
        print(f"Sin cambios: el mapa ya llega al {mapa.get('hasta')} y la pasada mensual al {fecha}.")
        return 0
    hid = {}
    for f in sorted(glob.glob(os.path.join(PRENSA, "*.json"))):
        if os.path.basename(f) == "index.json":
            continue
        for m in json.load(open(f, encoding="utf-8")).get("municipios", []):
            h = m.get("hidro")
            if h and h.get("mm") is not None and h.get("normal"):
                hid[str(m["ine5"])] = h
    nuevos, sin = [], []
    for fila in mapa["municipios"]:
        fila = list(fila)
        h = hid.get(str(fila[INE]))
        if h is None:
            sin.append(fila[1])
            fila[MM] = fila[MEDIANA] = fila[PUESTO] = fila[DE] = None
        else:
            fila[MM] = round(float(h["mm"]), 1)
            fila[MEDIANA] = round(float(h["normal"]), 1)          # normal 1991-2020 a la misma fecha
            fila[PUESTO] = h.get("puesto_humedo")                 # 1 = el más lluvioso
            fila[DE] = h.get("de")
        nuevos.append(fila)
    n = len(nuevos)
    print(f"Municipios del mapa: {n} · con dato del año hidrológico: {n - len(sin)} · sin dato: {len(sin)} {sin[:8]}")
    if n == 0 or (n - len(sin)) / n < 0.95:
        print("ERROR: demasiados municipios sin dato; no se escribe nada.")
        return 1
    d = dt.date.fromisoformat(fecha)
    inicio = dt.date(d.year if d.month >= 10 else d.year - 1, 10, 1)
    mapa["hasta"] = fecha
    mapa["dias"] = (d - inicio).days + 1
    mapa["anio_hidrologico"] = ix.get("ano_hidrologico")
    mapa["referencia"] = "normal 1991-2020"
    mapa["desde_anio"] = ix.get("serie_desde", mapa.get("desde_anio"))
    mapa["municipios"] = nuevos
    json.dump(mapa, open(MAPA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Escrito docs/municipios_mapa.json: año hidrológico {mapa['anio_hidrologico']} hasta el {fecha} ({mapa['dias']} días).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
