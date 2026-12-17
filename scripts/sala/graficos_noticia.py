#!/usr/bin/env python3
"""Gráficos de nuestros datos para las primicias (17-12-2026).

David (17-12): que algunas noticias lleven, además del enlace a la herramienta, un gráfico propio en «¿Y en España?»,
para dar a cada noticia un valor que no tiene nadie más. Claude elige uno de este catálogo (o ninguno) según la noticia;
el gráfico se dibuja con los JSON del observatorio de ese momento, se sube a WordPress y se inserta con su pie de fuente.

Cada gráfico: id → (descripción para Claude, función que dibuja). La función devuelve (pie, fuente, página de la
herramienta) o lanza una excepción si el dato no está; en ese caso la noticia sale sin gráfico.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
WEB = "https://calentamientoglobal.es"
AZUL, ROJO, GRIS, TINTA, FONDO = "#1f6f8b", "#d1495b", "#9aa5ad", "#1d2a33", "#ffffff"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _n(x, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _json(nombre: str) -> dict:
    return json.loads((RAIZ / "docs" / nombre).read_text(encoding="utf-8"))


def _f(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} de {['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'][d.month-1]} de {d.year}"


def _lienzo(titulo: str, subtitulo: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13, "axes.edgecolor": "#cfd6db",
                         "axes.labelcolor": TINTA, "xtick.color": "#56636c", "ytick.color": "#56636c"})
    fig, ax = plt.subplots(figsize=(12, 6.75), dpi=120)
    fig.patch.set_facecolor(FONDO)
    ax.set_facecolor(FONDO)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6eaed", linewidth=1)
    ax.set_axisbelow(True)
    fig.text(0.06, 0.95, titulo, fontsize=21, fontweight="bold", color=TINTA, va="top")
    fig.text(0.06, 0.885, subtitulo, fontsize=13.5, color="#56636c", va="top")
    fig.subplots_adjust(left=0.08, right=0.96, top=0.8, bottom=0.14)
    return fig, ax, plt


def _firma(fig, fuente: str):
    fig.text(0.06, 0.035, f"Fuente: {fuente}", fontsize=11, color="#6b7780")
    fig.text(0.96, 0.035, "calentamientoglobal.es", fontsize=12, color=AZUL, ha="right", fontweight="bold")


def _doy_a_eje(ax):
    pos = [(date(2001, m, 1) - date(2001, 1, 1)).days + 1 for m in range(1, 13)]
    ax.set_xticks(pos)
    ax.set_xticklabels(MESES)
    ax.set_xlim(1, 366)


def hielo(polo: str, ruta: Path):
    d = _json("deshielo.json")
    a = d["arctic" if polo == "artico" else "antarctic"]
    nombre = "Ártico" if polo == "artico" else "Antártida"
    fig, ax, plt = _lienzo(f"Hielo marino del {nombre}" if polo == "artico" else "Hielo marino de la Antártida",
                           f"Millones de km² · {_f(a['fecha'])}: {_n(a['ext'], 2)} M km², "
                           f"{_n(abs(a['anom_pct']))} % {'por debajo' if a['anom_pct'] < 0 else 'por encima'} de lo normal")
    mx, my = zip(*a["media"])
    sx, sy = zip(*a["serie"])
    ax.plot(mx, my, color=GRIS, linewidth=2.5, linestyle="--", label="Media histórica (NSIDC)")
    ax.plot(sx, sy, color=AZUL, linewidth=3.2, label=a["fecha"][:4])
    ax.scatter([sx[-1]], [sy[-1]], color=ROJO, s=70, zorder=5)
    _doy_a_eje(ax)
    ax.legend(frameon=False, loc="upper right" if polo == "artico" else "upper left", fontsize=12)
    fuente = "NSIDC Sea Ice Index (NASA/NOAA)"
    _firma(fig, fuente)
    fig.savefig(ruta, format="png", facecolor=FONDO)
    plt.close(fig)
    pie = (f"Extensión del hielo marino {'del Ártico' if polo == 'artico' else 'de la Antártida'} en {a['fecha'][:4]} frente a su "
           f"media histórica. El {_f(a['fecha'])}: {_n(a['ext'], 2)} millones de km², un {_n(abs(a['anom_pct']))} % "
           f"{'por debajo' if a['anom_pct'] < 0 else 'por encima'} de lo normal.")
    return pie, fuente, WEB + "/deshielo-de-los-polos/"


def embalses(ruta: Path):
    d = _json("embalses_nacional.json")
    n = d["nacional"]
    provs = sorted([p for p in d["provincias"] if p.get("pct") is not None and p.get("pct_media_10a")],
                   key=lambda p: p["pct"] - p["pct_media_10a"])
    fig, ax, plt = _lienzo("La reserva de agua de España",
                           f"Porcentaje de capacidad ocupada · boletín del {_f(d['boletin_fecha'])}")
    etiquetas = ["Hoy", "Hace un año", "Media de 10 años"]
    valores = [n["pct"], n["pct_hace_1a"], n["pct_media_10a"]]
    barras = ax.bar(etiquetas, valores, color=[AZUL, GRIS, "#c6d2d9"], width=0.55)
    for b, v in zip(barras, valores):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.2, f"{_n(v)} %", ha="center", fontsize=17,
                fontweight="bold", color=TINTA)
    ax.set_ylim(0, 100)
    ax.set_ylabel("% de la capacidad")
    peor = provs[0]
    fig.text(0.62, 0.62, f"Más lejos de su media:\n{peor['nombre']}, {_n(peor['pct'])} %\n(media {_n(peor['pct_media_10a'])} %)",
             fontsize=13, color=TINTA, bbox=dict(boxstyle="round,pad=0.6", facecolor="#f2f6f8", edgecolor="#d9e1e6"))
    fuente = "Boletín Hidrológico Semanal · MITECO"
    _firma(fig, fuente)
    fig.savefig(ruta, format="png", facecolor=FONDO)
    plt.close(fig)
    pie = (f"Los embalses de España están al {_n(n['pct'])} % de su capacidad ({_f(d['boletin_fecha'])}), frente al "
           f"{_n(n['pct_hace_1a'])} % de hace un año y al {_n(n['pct_media_10a'])} % de media en los últimos diez años.")
    return pie, fuente, d.get("url_web_nacional") or WEB + "/embalses-espana/"


def olas_marinas(ruta: Path):
    d = _json("oceano.json")
    cs = sorted([c for c in d["cuencas"] if c.get("pct_cuenca") is not None], key=lambda c: c["pct_cuenca"])
    fig, ax, plt = _lienzo("Los océanos, en ola de calor marina",
                           f"Porcentaje de cada cuenca en ola de calor marina · {_f(d['fecha'])}")
    nombres = [c["nombre"] for c in cs]
    vals = [c["pct_cuenca"] for c in cs]
    colores = [ROJO if c["id"] == "mediterraneo" else ("#e8909b" if c["pct_cuenca"] >= 50 else "#f0b9c0") for c in cs]
    barras = ax.barh(nombres, vals, color=colores, height=0.62)
    for b, v in zip(barras, vals):
        ax.text(v + 1, b.get_y() + b.get_height() / 2, f"{_n(v)} %", va="center", fontsize=12.5, color=TINTA)
    ax.set_xlim(0, 105)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#e6eaed")
    ax.set_xlabel("% de la superficie de la cuenca")
    fig.text(0.70, 0.83, f"Océano mundial: {_n(d['global']['pct_en_mhw'])} %", fontsize=14, fontweight="bold", color=ROJO, va="top")
    fuente = "NOAA Coral Reef Watch · cálculo de calentamientoglobal.es"
    _firma(fig, fuente)
    fig.subplots_adjust(left=0.22)
    fig.savefig(ruta, format="png", facecolor=FONDO)
    plt.close(fig)
    med = next((c for c in cs if c["id"] == "mediterraneo"), None)
    pie = (f"Parte de cada cuenca oceánica en ola de calor marina el {_f(d['fecha'])}. En todo el océano, el "
           f"{_n(d['global']['pct_en_mhw'])} %" + (f"; en el Mediterráneo, el {_n(med['pct_cuenca'])} %." if med else "."))
    return pie, fuente, WEB + "/mapa-en-tiempo-real-ola-de-calor-marino/"


CATALOGO = {
    "hielo_artico": ("Extensión del hielo marino del Ártico este año frente a su media (NSIDC). Para noticias de Ártico, "
                     "deshielo, osos polares, Groenlandia, hielo marino.", lambda r: hielo("artico", r)),
    "hielo_antartico": ("Extensión del hielo marino de la Antártida este año frente a su media (NSIDC). Para noticias de "
                        "Antártida, pingüinos, krill, hielo antártico.", lambda r: hielo("antartico", r)),
    "embalses": ("Reserva de los embalses de España hoy, hace un año y media de 10 años (MITECO). Para noticias de "
                 "sequía, agua, ríos, lagos, embalses.", embalses),
    "olas_marinas": ("Porcentaje de cada cuenca oceánica (y del Mediterráneo) en ola de calor marina hoy (NOAA). Para "
                     "noticias de corales, océano, peces, ballenas, mar caliente, olas de calor marinas.", olas_marinas),
}


def descripciones() -> list[dict]:
    return [{"id": k, "que_muestra": v[0]} for k, v in CATALOGO.items()]


def dibujar(gid: str, ruta: Path) -> dict | None:
    if gid not in CATALOGO:
        return None
    ruta.parent.mkdir(parents=True, exist_ok=True)
    pie, fuente, pagina = CATALOGO[gid][1](ruta)
    return {"id": gid, "ruta": ruta, "pie": pie, "fuente": fuente, "pagina": pagina}


if __name__ == "__main__":
    import sys
    sal = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/graficos")
    for k in CATALOGO:
        r = dibujar(k, sal / f"{k}.png")
        print(k, "→", r["ruta"], "|", r["pie"])
