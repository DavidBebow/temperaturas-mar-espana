"""Pruebas de scripts/paisaje.py (v1.0.0): python scripts/tests/test_paisaje.py tras ejecutar el script."""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[2] / "docs"
D = R / "paisaje"
IDX = json.loads((D / "index.json").read_text())
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


# 1. Las 52 capitales: fichero o excluida con motivo; mismas capitales que «tu vida»
slugs = {c["slug"] for c in IDX["capitales"]}
check(len(slugs | {e["slug"] for e in IDX["excluidas"]}) == 52, "no son 52")
check(all(e["motivo"] for e in IDX["excluidas"]), "excluida sin motivo")
TV = json.loads((R / "tu-vida" / "index.json").read_text())
check(slugs == {c["slug"] for c in TV["capitales"]}, "capitales distintas de tu-vida")

for c in IDX["capitales"]:
    s = c["slug"]
    for f in (f"{s}.json", f"{s}.csv", f"img/{s}.jpg"):
        check((D / f).exists(), f"falta {f}")
    texto = (D / f"{s}.json").read_text()
    check(len(texto.encode()) <= 400 * 1024 or c["tn_aparte"], f"{s}: pesa más de 400 KB")
    d = json.loads(texto)
    if d.get("tn_aparte"):
        d["tn"] = json.loads((D / d["tn_aparte"]).read_text())["tn"]
    n = d["y1"] - d["y0"] + 1
    check(len(d["tx"]) == n and len(d["tn"]) == n and all(len(f) == 366 for f in d["tx"] + d["tn"]), f"{s}: forma")
    cols = d["columnas_anios"]
    filas = {f[0]: dict(zip(cols, f)) for f in d["anios"]}
    # 2. Cuentas recalculadas desde la serie diaria
    for i, y in enumerate(range(d["y0"], d["y1"] + 1)):
        tx, tn = d["tx"][i], d["tn"][i]
        f = filas[y]
        check(f["dias_maxima"] == sum(v is not None for v in tx), f"{s} {y}: días de máxima")
        check(f["calor"] == sum(1 for v in tx if v is not None and v > 320), f"{s} {y}: calor")
        check(f["noches"] == sum(1 for v in tn if v is not None and v >= 200), f"{s} {y}: noches")
        check(f["heladas"] == sum(1 for v in tn if v is not None and v <= 0), f"{s} {y}: heladas")
        check((y in d["incompletos"]["tx"]) == (f["dias_maxima"] < 350), f"{s} {y}: marca de incompleto")
    # 3. Mismas cifras que «tu vida»: año a año y resumen
    t = json.loads((R / "tu-vida" / f"{s}.json").read_text())
    tv = {f[0]: f[1:] for f in t["serie"]}
    for y, f in filas.items():
        if y in tv:
            for k, m in enumerate(("calor", "noches", "heladas")):
                val = f[m] if f["dias_maxima" if m == "calor" else "dias_minima"] >= 350 else None
                check(tv[y][k] is None or tv[y][k] == val, f"{s} {y} {m}: distinto de tu-vida")
        # 4. Ningún año incompleto entra en una media
    for m, r in d["resumen"].items():
        if not r:
            continue
        a0, a1 = r["anios_primeros"]
        col = "dias_maxima" if m == "calor" else "dias_minima"
        v = [filas[y][m] for y in range(a0, a1 + 1) if filas[y][col] >= 350]
        check(len(v) == 10 and abs(sum(v) / 10 - r["primeros_exacta"]) < 0.01, f"{s} {m}: primeros")
        h = [filas[y][m] for y in range(r["periodo_hoy"][0], r["periodo_hoy"][1] + 1)
             if y in filas and filas[y][col] >= 350]
        check(len(h) == r["anios_hoy"] and abs(sum(h) / len(h) - r["hoy_exacta"]) < 0.01, f"{s} {m}: hoy")
        check(t["medidas"][m].get("inicio") == d["inicio"][m], f"{s} {m}: inicio distinto de tu-vida")

# 5. Valores de control (AEMET, máxima > 32,0 °C)
M = {f[0]: f for f in json.loads((D / "madrid.json").read_text())["anios"]}
check(round(sum(M[y][3] for y in range(1923, 1933)) / 10) == 23, "Madrid 1923-1932")
check(round(sum(M[y][3] for y in range(2015, 2025)) / 10) == 62, "Madrid 2015-2024")
check(M[2024][3] == 60 and M[2024][6] == 399 and M[2024][7] == 205, "Madrid 2024: 60 días, 39,9 °C el 24-7")
check(M[1936][1] == 315 and M[2025][1] == 278, "Madrid 1936 y 2025 incompletos")
U = {f[0]: f for f in json.loads((D / "murcia.json").read_text())["anios"]}
check(round(sum(U[y][3] for y in range(1985, 1995)) / 10) == 73, "Murcia 1985-1994")
check(round(sum(U[y][3] for y in range(2016, 2026)) / 10) == 93, "Murcia 2016-2025")
check(U[2025][3] == 112 and U[2025][6] == 451 and U[2025][7] == 230, "Murcia 2025: 112 días, 45,1 °C el 18-8")
print(f"test_paisaje: {ok} comprobaciones, todo bien")
