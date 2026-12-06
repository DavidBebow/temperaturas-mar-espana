"""Pruebas de scripts/tu_vida.py (v1.0.0): python scripts/tests/test_tu_vida.py tras ejecutar el script."""
import json
from pathlib import Path

D = Path(__file__).resolve().parents[2] / "docs" / "tu-vida"
IDX = json.loads((D / "index.json").read_text())
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


# 1. Las 52 capitales: fichero o excluida con motivo
slugs = {c["slug"] for c in IDX["capitales"]} | {e["slug"] for e in IDX["excluidas"]}
check(len(slugs) == 52, f"son {len(slugs)}, no 52")
check(all(e["motivo"] for e in IDX["excluidas"]), "excluida sin motivo")
check(all((D / f"{c['slug']}.json").exists() and (D / f"{c['slug']}.csv").exists() for c in IDX["capitales"]), "falta fichero")

# 2. Ningún año no válido entra en una media: se recalcula desde la serie (null = hueco)
for c in IDX["capitales"]:
    d = json.loads((D / f"{c['slug']}.json").read_text())
    cols = d["columnas"]
    for m, v in d["medidas"].items():
        n = v.get("nacido_1975")
        if not n:
            continue
        s = {f[0]: f[cols.index(m)] for f in d["serie"]}
        a0, a1 = n["anios_infancia"]
        inf = [s[y] for y in range(a0, a1 + 1) if s.get(y) is not None]
        check(len(inf) == 10 or a1 == d["cierre"], f"{c['slug']} {m}: infancia con {len(inf)} años")
        check(abs(sum(inf) / len(inf) - n["infancia_exacta"]) < 0.01, f"{c['slug']} {m}: media de infancia")
        hoy = [s[y] for y in range(d["periodo_hoy"][0], d["periodo_hoy"][1] + 1) if s.get(y) is not None]
        check(len(hoy) == n["anios_hoy"] and abs(sum(hoy) / len(hoy) - n["hoy_exacta"]) < 0.01, f"{c['slug']} {m}: hoy")
        check(all(x is None or isinstance(x, int) for x in s.values()), "valor no entero")
    check(d["serie"][-1][0] == d["cierre"], "el año en curso no puede estar en la serie")

# 3. Valores de control (AEMET, decisión de David del 6-12-2026; la maqueta usaba ERA5: 64 → 101)
if IDX["cierre"] == 2025:  # las cifras de control solo valen con 2016-2025 como «hoy»
  sev = json.loads((D / "sevilla.json").read_text())["medidas"]["calor"]["nacido_1975"]
  check((sev["infancia"], sev["hoy"], sev["record"]["anio"]) == (77, 104, 2017), f"Sevilla {sev}")
  bur = json.loads((D / "burgos.json").read_text())["medidas"]["calor"]["nacido_1975"]
  check((bur["infancia"], bur["hoy"]) == (6, 24), f"Burgos {bur}")
print(f"OK · {ok} comprobaciones")
