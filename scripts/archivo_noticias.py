#!/usr/bin/env python3
"""Archivo de todas las noticias de la sala de prensa · 1-12-2026 (chat A, datos).

Hasta hoy, redaccion_prensa.py guardaba 60 días en docs/prensa/noticias/archivo.json y BORRABA las historias y gráficos más viejos: su ficha
/prensa/noticia/<id>/ dejaba de existir. Desde ahora no se borra nada:

  docs/prensa/noticias/historias/<id>.json      la ficha, como siempre (no se mueve ni se toca)
  docs/prensa/noticias/graficos/<id>*.svg|csv   su gráfico y sus datos (nunca PNG: lo compone el navegador)
  docs/prensa/noticias/archivo.json             igual que antes: los últimos 60 días (lo leen el plugin y las salas provinciales)
  docs/prensa/noticias/archivo/AAAA-MM.json     índice ligero de cada mes: id, fecha, tipo, titular, provincias (código y slug) y temas
  docs/prensa/noticias/archivo_indice.json      total, fecha de la más antigua, lista de meses, recuento por tema y por provincia, y tamaño
                                                (lo pinta el banner «Todas las noticias anteriores» y la página /prensa/archivo/)

El índice mensual se construye leyendo SOLO las historias que aún no están en él (las ya indexadas no se releen), así que cuesta lo mismo con 700
historias que con 20.000. Incluye también las que no escribe redaccion_prensa.py (fichas de generaciones, noticias de la mesa). Las historias
retiradas por error (RETIRADAS de redaccion_prensa.py) no se listan, pero su fichero se conserva.
Uso: python scripts/archivo_noticias.py [raiz]   (lo llaman redaccion_prensa.py y portada_prensa.py al terminar). Sin red.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VERSION = 1
DIAS_RECIENTES = 60          # archivo.json sigue con los últimos 60 días, como antes
CODIGOS = {"01": "alava", "02": "albacete", "03": "alicante", "04": "almeria", "05": "avila", "06": "badajoz", "07": "baleares", "08": "barcelona",
           "09": "burgos", "10": "caceres", "11": "cadiz", "12": "castellon", "13": "ciudad-real", "14": "cordoba", "15": "a-coruna", "16": "cuenca",
           "17": "girona", "18": "granada", "19": "guadalajara", "20": "gipuzkoa", "21": "huelva", "22": "huesca", "23": "jaen", "24": "leon", "25": "lleida",
           "26": "la-rioja", "27": "lugo", "28": "madrid", "29": "malaga", "30": "murcia", "31": "navarra", "32": "ourense", "33": "asturias",
           "34": "palencia", "35": "las-palmas", "36": "pontevedra", "37": "salamanca", "38": "santa-cruz-de-tenerife", "39": "cantabria",
           "40": "segovia", "41": "sevilla", "42": "soria", "43": "tarragona", "44": "teruel", "45": "toledo", "46": "valencia", "47": "valladolid",
           "48": "bizkaia", "49": "zamora", "50": "zaragoza", "51": "ceuta", "52": "melilla"}
SLUG_COD = {v: k for k, v in CODIGOS.items()}
# temas del archivo (filtro de /prensa/archivo/): los mismos nombres de familia que la portada de tres estantes
TEMAS = {"temperatura": "temperatura", "records": "temperatura", "marco": "temperatura", "generaciones": "cambio", "agua": "agua", "mar": "mar",
         "planeta": "planeta", "emergencia": "emergencias", "prevision": "prevision"}
TEMA_NOMBRE = {"temperatura": "Temperatura y récords", "cambio": "El cambio en una generación", "agua": "Lluvia, sequía y embalses", "mar": "Mar",
               "planeta": "Planeta", "emergencias": "Avisos y emergencias", "prevision": "Previsión", "otros": "Otros"}


def leer(p: Path, defecto=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return defecto


def escribir(p: Path, d, indent=None) -> bool:
    """Escribe solo si cambia (así el commit no lleva ficheros tocados sin motivo)."""
    txt = json.dumps(d, ensure_ascii=False, indent=indent, separators=(",", ":") if indent is None else None)
    try:
        if p.read_text(encoding="utf-8") == txt:
            return False
    except Exception:  # noqa: BLE001
        pass
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return True


def tema_de(h: dict) -> str:
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import tres_estantes as TE  # noqa: E402
        fam = TE.TIPO_FAMILIA.get(h.get("tipo") or "")
        if not fam and str(h.get("tipo") or "").startswith("cambio_"):
            fam = "generaciones"
        if not fam and str(h.get("id") or "").find("-mesa-") > 0:
            fam = "marco"
    except Exception:  # noqa: BLE001
        fam = None
    if not fam:
        t = str(h.get("tipo") or "") + " " + str(h.get("seccion") or "")
        fam = ("agua" if re.search(r"lluv|sequ|embals|caudal|dana|torrenc|nieve", t) else "mar" if re.search(r"mar|boya|mediterr", t) else
               "planeta" if re.search(r"glaciar|hielo|planeta|global|co2", t) else "prevision" if "prevision" in t else
               "emergencia" if re.search(r"aviso|episodio|emergen", t) else "temperatura" if re.search(r"record|temp|calor|frio|noche|tropical|helad", t) else None)
    fam = fam or {"otono_serie": "agua", "rios": "agua", "verano_largo": "temperatura"}.get(str(h.get("tipo") or ""))
    return TEMAS.get(fam or "", "otros")


def entrada(h: dict) -> dict | None:
    """Fila del índice mensual a partir de la historia completa."""
    hid = h.get("id")
    f = str(hid or "")[:10]                       # fecha de publicación (la del id); la del dato va aparte
    if not re.match(r"\d{4}-\d{2}-\d{2}$", f):
        f = str(h.get("fecha") or "")[:10]
    if not hid or not re.match(r"\d{4}-\d{2}-\d{2}$", f):
        return None
    cods = sorted({str(k) for k in (h.get("provincias") or {}).keys() if str(k) in CODIGOS} |
                  {SLUG_COD[(v or {}).get("slug")] for v in (h.get("provincias") or {}).values() if isinstance(v, dict) and (v or {}).get("slug") in SLUG_COD} |
                  {SLUG_COD[(v or {}).get("territorio", "").lower()] for v in (h.get("provincias") or {}).values() if isinstance(v, dict) and str((v or {}).get("territorio", "")).lower() in SLUG_COD})
    tx = h.get("texto") or {}
    return {"id": hid, "fecha": f, "fecha_dato": str(h.get("fecha") or "")[:10] or None, "tipo": h.get("tipo"), "titular": tx.get("titular") or h.get("titular") or "", "tema": tema_de(h),
            "provincias": cods, "slugs": [CODIGOS[c] for c in cods], "ambito": h.get("ambito_txt") or ("España" if len(cods) != 1 else "provincial"),
            "grafico": bool((h.get("grafico") or {}).get("svg")), "url": f"/prensa/noticia/{hid}/"}


def _mes(f: str) -> str:
    return f[:7]


def peso_mb(carpeta: Path) -> float:
    try:
        return round(sum(x.stat().st_size for x in carpeta.iterdir() if x.is_file()) / 1e6, 1)
    except Exception:  # noqa: BLE001
        return 0.0


def ritmo_mb_dia(sal: Path, hoy: date, dias: int = 30) -> float:
    """MB al día que añaden historias y gráficos (media de los últimos 30 días, por la fecha que llevan delante en el nombre)."""
    lim = (hoy - timedelta(days=dias)).isoformat()
    tot = 0
    for d in ("historias", "graficos"):
        c = sal / d
        if c.exists():
            tot += sum(x.stat().st_size for x in c.iterdir() if x.is_file() and lim < x.name[:10] <= hoy.isoformat())
    return round(tot / 1e6 / dias, 2)


def actualizar(raiz: Path = RAIZ, hoy: date | None = None, retiradas: set | None = None, salida: Path | None = None) -> dict:
    """Añade al índice mensual las historias que aún no estén, reescribe los meses que cambien y archivo_indice.json. No borra nada."""
    hoy = hoy or datetime.now(timezone.utc).date()
    sal = salida or (raiz / "docs" / "prensa" / "noticias")
    hist_dir, arch_dir = sal / "historias", sal / "archivo"
    retiradas = set(retiradas or ())
    meses: dict[str, dict] = {}
    for p in sorted(arch_dir.glob("????-??.json")) if arch_dir.exists() else []:
        d = leer(p, {}) or {}
        meses[p.stem] = {x["id"]: x for x in d.get("historias", []) if x.get("id")}
    conocidos = {i for m in meses.values() for i in m}
    cambiados = set()
    for f in sorted(hist_dir.glob("*.json")) if hist_dir.exists() else []:
        hid = f.stem
        if hid in conocidos and not hid.startswith(str(hoy)):    # las de hoy se releen: su titular puede cambiar en cada pasada
            continue
        h = leer(f)
        if not isinstance(h, dict):
            continue
        h.setdefault("id", hid)
        e = entrada(h)
        if not e:
            continue
        m = meses.setdefault(_mes(e["fecha"]), {})
        if m.get(hid) != e:
            m[hid] = e
            cambiados.add(_mes(e["fecha"]))
    # retiradas: fuera de los listados (el fichero se queda)
    for mk, m in meses.items():
        for hid in list(m):
            if hid in retiradas:
                del m[hid]
                cambiados.add(mk)
    lista_meses = []
    total, mas_antigua, mas_reciente = 0, None, None
    temas, provs = {}, {}
    for mk in sorted(meses, reverse=True):
        filas = sorted(meses[mk].values(), key=lambda x: (x["fecha"], x["id"]), reverse=True)
        if not filas:
            continue
        p = arch_dir / f"{mk}.json"
        if mk in cambiados or not p.exists():
            escribir(p, {"version": VERSION, "mes": mk, "n": len(filas), "historias": filas}, indent=None)
        total += len(filas)
        mas_antigua = min(mas_antigua or filas[-1]["fecha"], filas[-1]["fecha"])
        mas_reciente = max(mas_reciente or filas[0]["fecha"], filas[0]["fecha"])
        for x in filas:
            temas[x["tema"]] = temas.get(x["tema"], 0) + 1
            for s in x["slugs"]:
                provs[s] = provs.get(s, 0) + 1
        a, mm = int(mk[:4]), int(mk[5:])
        nombre = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"][mm - 1]
        lista_meses.append({"mes": mk, "nombre": f"{nombre} de {a}", "n": len(filas), "url": f"prensa/noticias/archivo/{mk}.json",
                            "kb": round(p.stat().st_size / 1024, 1) if p.exists() else None})
    mb_h, mb_g = peso_mb(hist_dir), peso_mb(sal / "graficos")
    ritmo = ritmo_mb_dia(sal, hoy)
    indice = {"version": VERSION, "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "total": total,
              "mas_antigua": mas_antigua, "mas_reciente": mas_reciente,
              "completo_desde": mas_antigua,
              "nota": "Desde el 1 de diciembre de 2026 no se borra ninguna noticia: el archivo está completo desde la primera historia de la sala de prensa.",
              "banner": {"titulo": "Todas las noticias anteriores", "texto": f"{total} noticias desde el {_fecha_txt(mas_antigua)}" if mas_antigua else "",
                         "url": "/prensa/archivo/"},
              "meses": lista_meses,
              "temas": [{"tema": k, "nombre": TEMA_NOMBRE.get(k, k), "n": v} for k, v in sorted(temas.items(), key=lambda x: -x[1])],
              "provincias": [{"slug": k, "cod": SLUG_COD.get(k), "n": v} for k, v in sorted(provs.items())],
              "tamano": {"historias_mb": mb_h, "graficos_mb": mb_g, "total_mb": round(mb_h + mb_g, 1), "mb_por_dia": ritmo,
                         "estimacion_mb_al_anio": round(ritmo * 365)}}
    escribir(sal / "archivo_indice.json", indice, indent=1)
    return indice


def _fecha_txt(f: str) -> str:
    m = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    d = date.fromisoformat(f)
    return f"{d.day} de {m[d.month - 1]} de {d.year}"


def recientes(lista: list[dict], hoy: date) -> list[dict]:
    """Lo que va a archivo.json (últimos 60 días), como antes."""
    lim = (hoy - timedelta(days=DIAS_RECIENTES)).isoformat()
    return [x for x in lista if x.get("fecha", "") >= lim]


if __name__ == "__main__":
    r = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        ret = set()
        txt = (Path(__file__).resolve().parent / "redaccion_prensa.py").read_text(encoding="utf-8")
        m = re.search(r"RETIRADAS = \{([^}]*)\}", txt)
        if m:
            ret = set(re.findall(r'"([^"]+)"', m.group(1)))
    except Exception:  # noqa: BLE001
        ret = set()
    i = actualizar(r, retiradas=ret)
    print(f"archivo de noticias: {i['total']} historias desde {i['mas_antigua']} · {len(i['meses'])} meses · {i['tamano']}")
