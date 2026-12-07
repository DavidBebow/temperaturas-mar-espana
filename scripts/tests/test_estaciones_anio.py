"""Pruebas de scripts/estaciones_anio.py (v1.0.0): python scripts/tests/test_estaciones_anio.py tras ejecutar el script."""
import json
from pathlib import Path

D = Path(__file__).resolve().parents[2] / "docs" / "estaciones-anio"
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

# 2. Periodos y años válidos
for c in IDX["capitales"]:
    d = json.loads((D / f"{c['slug']}.json").read_text())
    a, h = d["periodos"]["antes"], d["periodos"]["ahora"]
    check(h[1] == d["cierre"], f"{c['slug']}: el periodo reciente no acaba en el último año cerrado")
    if d["tipo"] == "larga":
        check(a == [1961, 1990] and h[1] - h[0] == 29, f"{c['slug']}: periodos de serie larga")
        minimo = 15
    else:
        check(a[1] - a[0] == 14 and h[1] - h[0] == 14 and a[1] < h[0], f"{c['slug']}: periodos de serie corta")
        minimo = 10
    for e in d["estaciones"].values():
        for k in ("inicio", "fin", "duracion"):
            check(min(e[k]["anios"]) >= minimo, f"{c['slug']}: menos de {minimo} años válidos")
    check(d["serie"][-1][0] <= d["cierre"], "el año en curso no puede estar en la serie")

# 3. Las cortas no van con las largas; las largas son las de 1961-1990
largas = [c for c in IDX["capitales"] if c["tipo"] == "larga"]
cortas = [c for c in IDX["capitales"] if c["tipo"] == "corta"]
check(len(largas) == 34 and len(cortas) == 13, f"{len(largas)} largas y {len(cortas)} cortas (esperado 34 y 13)")

# 4. Valores de control (calculados el 7-12-2026 con docs/paisaje; método aprobado por David)
if IDX["cierre"] == 2025 and IDX["metodo"]["ventana_dias"] == 31:
    m = json.loads((D / "madrid.json").read_text())
    e = m["estaciones"]
    check(m["umbrales"] == {"verano": 20.5, "invierno": 8.4}, f"Madrid umbrales {m['umbrales']}")
    check((e["verano"]["inicio"]["antes_txt"], e["verano"]["inicio"]["ahora_txt"]) == ("13 jun", "2 jun"), "Madrid inicio verano")
    check((e["verano"]["fin"]["antes_txt"], e["verano"]["fin"]["ahora_txt"]) == ("14 sep", "20 sep"), "Madrid fin verano")
    check(e["verano"]["duracion"]["cambio"] == 18 and e["invierno"]["duracion"]["cambio"] == -19, "Madrid duraciones")
    check((e["invierno"]["inicio"]["antes_txt"], e["invierno"]["fin"]["ahora_txt"]) == ("25 nov", "16 feb"), "Madrid invierno")
    a = json.loads((D / "avila.json").read_text())
    check(a["tipo"] == "corta" and a["periodos"] == {"antes": [1985, 1999], "ahora": [2011, 2025]}, "Ávila periodos")
    check(a["estaciones"]["verano"]["duracion"]["cambio"] == 30 and a["estaciones"]["invierno"]["duracion"]["cambio"] == -41, "Ávila")
    rk = {c["slug"]: c["verano"] for c in largas}
    check((rk["las-palmas"], rk["santa-cruz-de-tenerife"], rk["a-coruna"], rk["leon"]) == (43, 37, 35, 11), f"clasificación {rk}")
print(f"OK · {ok} comprobaciones")
