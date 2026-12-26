#!/usr/bin/env python3
"""Peligro de aludes · lector de los boletines de AEMET para nieve.py.

Fuente: boletines en PDF de AEMET, en URL fijas bajo
https://www.aemet.es/documentos/es/eltiempo/prediccion/montana/boletin_peligro_aludes/ (índice:
https://www.aemet.es/es/eltiempo/prediccion/montana/boletin_peligro_aludes). Reutilización autorizada citando a AEMET.

Regla de seguridad, por encima de todo: el peligro de aludes no se deduce, no se estima y no se rellena. Se publica el
nivel que AEMET escribe (la palabra de la escala europea: Débil, Limitado, Notable, Fuerte, Muy fuerte), con su zona y su
fecha de validez, o no se publica nada. Cualquier boletín cuyo texto no case exactamente con el formato conocido se
descarta y se anota el motivo.

Formatos conocidos (comprobados con copias reales de web.archive.org, ver tests/aludes_muestras/):
  tabla      Pirineo (navarro y aragonés, catalán): «Pronóstico hasta las 24 horas del jueves, día 29 de enero» y una tabla
             de zonas con su nivel.
  estimación semanales (Guadarrama, Picos de Europa, Cordel y Peña Labra): «Pronóstico para el viernes, día 26» y
             «ESTIMACIÓN DEL NIVEL DE PELIGRO EN LA ESCALA EUROPEA» con un nivel (y, a veces, otro entre paréntesis).
  fin        nota de fin de campaña («se da por finalizada la campaña»): no trae nivel.
  aragón     Pirineo aragonés desde diciembre de 2026 (Gobierno de Aragón y AEMET, aludes.aragon.es): «Publicado 25 dic 2026,
             17:00:00», «Valido desde el 25/12 a las 17h al 26/12 a las 17h» y un «Grado de Peligro 3 — Notable» por cada
             grupo de zonas. Los nombres de las zonas van en el mapa (imagen), no en el texto: se publica el nivel más alto
             y cuántas zonas hay en cada nivel, nunca qué zona es cuál.
Temporada 2026-27: AEMET dejó congelados en mayo de 2026 los PDF «Pirineo navarro y aragonés» y «Pirineo catalán». El
navarro y el aragonés van ahora en ficheros propios y el catalán lo publica el ICGC (no se lee: solo se enlaza).
Los «Avance para el…» de los semanales se guardan con su fecha y solo se pintan, dicho como avance, el día al que se
refieren y cuando el pronóstico principal ya ha pasado.
El número del nivel no viene en el texto de los PDF: solo la palabra, que es el nivel. El número sale de la escala
europea (1 Débil … 5 Muy fuerte). Si algún día el texto trae número y palabra y no coinciden, se descarta.

Sin dependencias salvo pypdf para leer el PDF (si no está, el boletín se anota como no leído y no se publica nada).
Nunca para nieve.py.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_PDF = "https://www.aemet.es/documentos/es/eltiempo/prediccion/montana/boletin_peligro_aludes/"
URL_INDICE = "https://www.aemet.es/es/eltiempo/prediccion/montana/boletin_peligro_aludes"
URL_OPENDATA = "https://opendata.aemet.es/opendata/api/prediccion/especifica/nivologica/"
URL_ARAGON = "https://aludes.aragon.es"   # web del boletín aragonés (viene escrita en el propio PDF)
URL_ICGC = "https://bpa.icgc.cat/"          # comprobada en Chrome el 13-11-2026; la del Conselh Generau d'Aran no se pudo confirmar
TZ = ZoneInfo("Europe/Madrid")
UA = "calentamientoglobal.es/nieve (+https://calentamientoglobal.es/nieve/)"
TIMEOUT_S = 60
REINTENTOS = 2
MAX_DIAS_SEMANAL = 8                   # un boletín semanal no se pinta pasados 8 días desde su emisión
MESES_TEMPORADA = (12, 1, 2, 3, 4, 5)
FUENTE = ("AEMET (Agencia Estatal de Meteorología), boletines de peligro de aludes; el del Pirineo aragonés lo elaboran el "
          "Gobierno de Aragón y AEMET")
LICENCIA = "Reutilización autorizada por AEMET citándola como autora"

NIVELES = {"débil": 1, "limitado": 2, "notable": 3, "fuerte": 4, "muy fuerte": 5}
NIVEL_TEXTO = {1: "Débil", 2: "Limitado", 3: "Notable", 4: "Fuerte", 5: "Muy fuerte"}
PROBLEMAS = ["Nieve reciente", "Placas de viento", "Nieve venteada", "Capas débiles persistentes", "Nieve húmeda",
             "Deslizamientos basales", "Sin problema evidente", "Favorable"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
ESCALA_PIE = ("Válido fuera de las pistas balizadas y abiertas. Con nieve, el peligro nunca es cero. "
              "Consulta el boletín completo antes de salir.")

# id, nombre, fichero, periodicidad, macizo, provincias (slug); «formato» y «fuente» solo si no son los de AEMET de siempre
BOLETINES = [
    {"id": "pirineo-ara", "nombre": "Pirineo aragonés", "fichero": "BPA_PirineoAragones.pdf", "formato": "aragon",
     "periodicidad": "diario", "macizo": "pirineo", "provincias": ["huesca"], "fuente": "Gobierno de Aragón y AEMET",
     "web": URL_ARAGON},
    {"id": "pirineo-nav", "nombre": "Pirineo navarro", "fichero": "BPA_Pirineo_Nav.pdf",
     "periodicidad": "diario", "macizo": "pirineo", "provincias": ["navarra"]},
    {"id": "guadarrama", "nombre": "Sierra de Guadarrama", "fichero": "BPA_PN_Guadarrama.pdf",
     "periodicidad": "semanal", "macizo": "central", "provincias": ["madrid", "segovia"]},
    {"id": "picos-europa", "nombre": "Picos de Europa", "fichero": "BPA_PN_Picos_Europa.pdf",
     "periodicidad": "semanal", "macizo": "cantabrica", "provincias": ["asturias", "cantabria", "leon"]},
    {"id": "cordel-penalabra", "nombre": "Sierras del Cordel y Peña Labra", "fichero": "BPA_sierra_Cordel_PLabra.pdf",
     "periodicidad": "semanal", "macizo": "cantabrica", "provincias": ["cantabria", "palencia"]},
]
# Ficheros que AEMET dejó de actualizar en mayo de 2026: ya no se descargan; se conservan para leer las muestras antiguas.
ANTIGUOS = [
    {"id": "pirineo-nav-ara", "nombre": "Pirineo navarro y aragonés", "fichero": "BPA_Pirineo_Nav_Ara.pdf",
     "periodicidad": "diario", "macizo": "pirineo", "provincias": ["navarra", "huesca"]},
    {"id": "pirineo-cat", "nombre": "Pirineo catalán", "fichero": "BPA_Pirineo_Cat.pdf",
     "periodicidad": "diario", "macizo": "pirineo", "provincias": ["lleida", "girona"],
     "opcional": {"barcelona": "Barcelona"}},
]
AREAS_OPENDATA = (0, 1)                # predicción nivológica de OpenData (Pirineo): solo se guarda en crudo
PROVINCIAS_ICGC = ("lleida", "girona")  # Pirineo catalán: el boletín es del ICGC; aquí solo se enlaza
POR_ID = {b["id"]: b for b in BOLETINES + ANTIGUOS}
MACIZOS_CON_BOLETIN = sorted({b["macizo"] for b in BOLETINES})
PROVINCIAS_CON_BOLETIN = sorted({p for b in BOLETINES for p in b["provincias"]})


class Descarte(Exception):
    """El boletín no casa con el formato conocido: no se publica nada de él."""


def log(m: str) -> None:
    print(m, flush=True)


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).replace(" ", " ").replace("​", "")


def _l(s: str) -> str:
    return re.sub(r"\s+", " ", _norm(s)).strip()


def url_pdf(b: dict) -> str:
    return BASE_PDF + b["fichero"]


# ------------------------------------------------------------------------------------------------------ descarga y texto
def _get(url: str, cabeceras: dict | None = None, timeout: float = TIMEOUT_S) -> bytes:
    ultimo = None
    for i in range(REINTENTOS + 1):
        try:
            rq = urllib.request.Request(url, headers={"User-Agent": UA, **(cabeceras or {})})
            with urllib.request.urlopen(rq, timeout=timeout) as r:
                return r.read()
        except Exception as e:          # noqa: BLE001
            ultimo = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{type(ultimo).__name__}: {ultimo}")


def textos_pdf(datos: bytes) -> tuple[str, str | None]:
    """Texto del PDF con pypdf: (modo normal, modo «layout» o None). Las páginas se unen con salto de línea."""
    import io
    from pypdf import PdfReader        # noqa: PLC0415
    rd = PdfReader(io.BytesIO(datos))
    normal = "\n".join((p.extract_text() or "") for p in rd.pages)
    try:
        lay = "\n".join((p.extract_text(extraction_mode="layout") or "") for p in rd.pages)
    except Exception:                   # noqa: BLE001
        lay = None
    return normal, lay


def lineas(texto: str) -> list[str]:
    """Líneas limpias: sin espacios sobrantes ni líneas vacías."""
    out = []
    for ln in _norm(texto).split("\n"):
        ln = re.sub(r"[ \t]+", " ", ln).strip()
        if ln:
            out.append(ln)
    return out


# --------------------------------------------------------------------------------------------------------------- fechas
def _mes(nombre: str) -> int | None:
    n = _l(nombre).lower()
    return MESES.index(n) + 1 if n in MESES else None


def _dia_sem(nombre: str) -> int | None:
    n = _l(nombre).lower()
    return DIAS.index(n) if n in DIAS else None


RE_EMITIDO = re.compile(r"^(\w+), (\d{1,2}) de (\w+) de (\d{4})(?: \(corrección\))?$", re.I)
RE_ELABORADO = re.compile(r"^Elaborado el día (\d{1,2}) de (\w+) de (\d{4})$", re.I)
RE_HASTA = re.compile(r"^Pronóstico hasta las 24 horas del (\w+),? día (\d{1,2}) de (\w+)$", re.I)
RE_PARA = re.compile(r"^Pronóstico para el (\w+),? día (\d{1,2})$", re.I)
RE_FIN = re.compile(r"se (?:da|dio|dan) por finalizada la campaña", re.I)
RE_FECHA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}$")


def _fecha(y: int, m: int, d: int) -> date:
    try:
        return date(y, m, d)
    except ValueError as e:
        raise Descarte(f"fecha imposible {y}-{m}-{d}") from e


def fecha_emision(ls: list[str]) -> tuple[date, bool]:
    """Fecha de emisión (con el día de la semana comprobado) y si el boletín es una corrección."""
    for ln in ls[:12]:
        m = RE_EMITIDO.match(ln)
        if m and _dia_sem(m.group(1)) is not None and _mes(m.group(3)):
            f = _fecha(int(m.group(4)), _mes(m.group(3)), int(m.group(2)))
            if f.weekday() != _dia_sem(m.group(1)):
                raise Descarte(f"el día de la semana no casa con la fecha de emisión: «{ln}»")
            return f, "(corrección)" in ln
    raise Descarte("no se encuentra la fecha de emisión")


def validez(ls: list[str], emitido: date) -> date:
    """Último día de validez del pronóstico, con el día de la semana comprobado."""
    for ln in ls[:20]:
        m = RE_HASTA.match(ln)
        if m and _dia_sem(m.group(1)) is not None and _mes(m.group(3)):
            for y in (emitido.year, emitido.year + 1):
                f = _fecha(y, _mes(m.group(3)), int(m.group(2)))
                if f >= emitido and (f - emitido).days <= 7:
                    if f.weekday() != _dia_sem(m.group(1)):
                        raise Descarte(f"el día de la semana no casa con la validez: «{ln}»")
                    return f
            raise Descarte(f"la validez queda lejos de la emisión: «{ln}»")
        m = RE_PARA.match(ln)
        if m and _dia_sem(m.group(1)) is not None:
            for k in range(0, 8):
                f = emitido + timedelta(days=k)
                if f.day == int(m.group(2)) and f.weekday() == _dia_sem(m.group(1)):
                    return f
            raise Descarte(f"la validez no casa con la emisión: «{ln}»")
    raise Descarte("no se encuentra la validez del pronóstico")


# ------------------------------------------------------------------------------------------------------------- niveles
RE_NIVEL = re.compile(r"^(?:([1-5])\s*[-–·]?\s*)?(Débil|Limitado|Notable|Fuerte|Muy fuerte)\b(.*)$", re.I)


def nivel_de(num: str | None, palabra: str) -> int:
    """Nivel (1 a 5) de una palabra de la escala; si trae número, tiene que coincidir con la palabra."""
    n = NIVELES.get(_l(palabra).lower())
    if n is None:
        raise Descarte(f"nivel desconocido «{palabra}»")
    if num is not None:
        if not num.isdigit() or not 1 <= int(num) <= 5:
            raise Descarte(f"nivel fuera de 1 a 5: «{num}»")
        if int(num) != n:
            raise Descarte(f"el número {num} no casa con la palabra «{palabra}»")
    return n


def _resto_valido(resto: str) -> bool:
    """Lo que sigue a la palabra del nivel en la misma línea: solo problemas de aludes y/o la fecha de innivación."""
    r = RE_FECHA_ISO.sub("", resto.strip()).strip()
    if not r:
        return True
    for p in sorted(PROBLEMAS, key=len, reverse=True):
        r = re.sub(re.escape(p), "", r, flags=re.I).strip()
    return not r


def _es_nivel(ln: str):
    m = RE_NIVEL.match(ln)
    if m and _resto_valido(m.group(3)):
        return m
    return None


def _problemas_en(texto: str) -> list[str]:
    return [p for p in PROBLEMAS if re.search(re.escape(p), texto, re.I)]


# ---------------------------------------------------------------------------------------------------------------- tabla
RUIDO = (re.compile(r"^Boletín de información nivológica", re.I), re.compile(r"^Grupo de Predicción", re.I),
         re.compile(r"^AEMET\. Se autoriza", re.I), re.compile(r"^\d+/\d+$"), re.compile(r"^\[\[PAGE", re.I),
         re.compile(r"^\[…\]$"), re.compile(r"^Macizo Peligro", re.I), re.compile(r"^Innivación$", re.I),
         re.compile(r"^observada \(m\)$", re.I))


def _limpia_tabla(ls: list[str], titulo: str) -> list[str]:
    out = []
    for ln in ls:
        if any(r.match(ln) for r in RUIDO) or _l(ln) == _l(titulo):
            continue
        out.append(ln)
    return out


def _nombre_zona(trozos: list[str]) -> str:
    """Une las líneas del nombre; un «-» suelto es el guion del nombre (Ribagorzana-Vall Fosca)."""
    s = ""
    for t in trozos:
        if t == "-":
            s = s.rstrip() + "-"
        else:
            s = (s + ("" if s.endswith("-") or not s else " ") + t)
    return _l(s)


def parsear_tabla(ls: list[str]) -> tuple[list[dict], list[str]]:
    """Filas (zona, nivel, problemas) de la tabla del Pirineo y los problemas de aludes de la cabecera."""
    try:
        i0 = next(i for i, ln in enumerate(ls) if re.match(r"^observada \(m\)$", ln, re.I))
    except StopIteration as e:
        raise Descarte("no se encuentra la tabla de zonas") from e
    try:
        i1 = next(i for i, ln in enumerate(ls) if i > i0 and re.match(r"^Estado del manto", ln, re.I))
    except StopIteration as e:
        raise Descarte("no se encuentra el final de la tabla") from e
    titulo = ls[1] if len(ls) > 1 else ""
    cab = " ".join(ls[:i0])
    filas, nombre, nivel, probs = [], [], None, []
    for ln in _limpia_tabla(ls[i0 + 1:i1], titulo):
        m = _es_nivel(ln)
        if m and nivel is None:
            if not nombre:
                raise Descarte("fila de la tabla sin nombre de zona")
            nivel = nivel_de(m.group(1), m.group(2))
            resto = m.group(3).strip()
            probs += _problemas_en(RE_FECHA_ISO.sub("", resto))
            if RE_FECHA_ISO.search(resto):
                filas.append({"nombre": _nombre_zona(nombre), "nivel": nivel, "problemas": probs})
                nombre, nivel, probs = [], None, []
            continue
        if nivel is None:
            # un nombre de zona nunca lleva problemas de aludes ni fecha: si los lleva, falta el nivel de la fila
            if _problemas_en(ln) or re.search(r"\d{4}-\d{2}-\d{2}", ln) or RE_NIVEL.match(ln):
                raise Descarte(f"fila de la tabla sin nivel reconocible: «{ln}»")
            nombre.append(ln)
            continue
        tiene_fecha = bool(re.search(r"\d{4}-\d{2}-\d{2}$", ln))
        resto = RE_FECHA_ISO.sub("", ln).strip()
        if resto:
            ps = _problemas_en(resto)
            if not ps or not _resto_valido(resto):
                raise Descarte(f"línea inesperada en una fila de la tabla: «{ln}»")
            probs += ps
        if tiene_fecha:
            filas.append({"nombre": _nombre_zona(nombre), "nivel": nivel, "problemas": probs})
            nombre, nivel, probs = [], None, []
    if nombre or nivel is not None:
        raise Descarte("la tabla de zonas termina a medias")
    if not filas:
        raise Descarte("la tabla no trae ninguna zona con nivel")
    for f in filas:
        f["problemas"] = list(dict.fromkeys(f["problemas"]))
    return filas, _problemas_en(cab)


# ----------------------------------------------------------------------------------------------------------- estimación
RE_AVANCE = re.compile(r"^Avance para el (\w+),? día (\d{1,2})$", re.I)
RE_PALABRA = r"(Débil|Limitado|Notable|Fuerte|Muy fuerte)"


def parsear_estimacion(ls: list[str]) -> dict:
    """Boletines de un solo nivel (semanales y Pirineo navarro): nivel, el nivel entre paréntesis si lo hay, el cambio
    «X evolucionando a Y» si lo hay (literal; el nivel publicado es el más alto de los dos) y los problemas de aludes."""
    try:
        i = next(k for k, ln in enumerate(ls) if re.match(r"^ESTIMACIÓN DEL NIVEL$", ln, re.I))
    except StopIteration as e:
        raise Descarte("no se encuentra «ESTIMACIÓN DEL NIVEL»") from e
    resto = [ln.upper() for ln in ls[i + 1:i + 3]]
    if resto != ["DE PELIGRO EN", "LA ESCALA EUROPEA"]:
        raise Descarte("la estimación del nivel no tiene la cabecera conocida")
    j = i + 3
    m = _es_nivel(ls[j]) if j < len(ls) else None
    if not m or m.group(3).strip():
        raise Descarte("no se encuentra el nivel tras la estimación")
    nivel = nivel_de(m.group(1), m.group(2))
    alt, evol = None, None
    j += 1
    if j + 1 < len(ls) and re.match(r"^evolucionando a$", ls[j], re.I):
        m2 = _es_nivel(ls[j + 1])
        if not m2 or m2.group(3).strip():
            raise Descarte("«evolucionando a» sin un nivel reconocible detrás")
        n2 = nivel_de(m2.group(1), m2.group(2))
        evol = f"{NIVEL_TEXTO[nivel]} evolucionando a {NIVEL_TEXTO[n2]}"
        j += 2
        if j < len(ls) and re.match(r"^\([^()]{3,60}\)$", ls[j]) and not re.match(rf"^\({RE_PALABRA}\)$", ls[j], re.I):
            evol += " " + ls[j]
            j += 1
        nivel = max(nivel, n2)
    elif j < len(ls) and re.match(r"^evolucionando\b", ls[j], re.I):
        raise Descarte(f"cambio de nivel con un formato desconocido: «{ls[j]}»")
    mp = re.match(rf"^\({RE_PALABRA}\)$", ls[j], re.I) if j < len(ls) else None
    if mp:
        alt = nivel_de(None, mp.group(1))
        j += 1
    fin = next((k for k in range(j, len(ls)) if re.match(r"^(Avance para|Estado del manto)", ls[k], re.I)), len(ls))
    tabla = " ".join(ls[j:fin])
    return {"nivel": nivel, "alt": alt, "evolucion": evol, "problemas": _problemas_en(tabla)}


def parsear_avances(ls: list[str], emitido: date, hasta: date) -> list[dict]:
    """«Avance para el sábado, día 26» seguido de su nivel (una palabra de la escala). Un avance sin nivel escrito
    («Nivel de peligro con pocos cambios») no se recoge: no se deduce."""
    out = []
    for i, ln in enumerate(ls):
        m = RE_AVANCE.match(ln)
        if not m or _dia_sem(m.group(1)) is None:
            continue
        f = next((emitido + timedelta(days=k) for k in range(1, 9)
                  if (emitido + timedelta(days=k)).day == int(m.group(2))
                  and (emitido + timedelta(days=k)).weekday() == _dia_sem(m.group(1))), None)
        if f is None or f <= hasta:
            continue
        sig = [x for x in ls[i + 1:i + 3] if not re.match(r"^Peligro Problemas de aludes", x, re.I)]
        mn = _es_nivel(sig[0]) if sig else None
        if not mn or mn.group(3).strip():
            continue
        n = nivel_de(mn.group(1), mn.group(2))
        if not any(a["fecha"] == f.isoformat() for a in out):
            out.append({"fecha": f.isoformat(), "nivel": n, "nivel_texto": NIVEL_TEXTO[n]})
    return out


# -------------------------------------------------------------------------------------------------------------- aragón
MESES_ABR = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "sept": 9, "oct": 10,
             "nov": 11, "dic": 12}
RE_AR_PUBLICADO = re.compile(r"^Publicado (\d{1,2}) ([a-zñ]{3,4})\.? (\d{4}), (\d{1,2}):(\d{2})(?::\d{2})?$", re.I)
RE_AR_DIA = re.compile(r"^(\w+), (\d{1,2}) de (\w+) de (\d{4})$", re.I)
RE_AR_VALIDO = re.compile(r"V[aá]lido desde el (\d{1,2})/(\d{1,2}) a las (\d{1,2}) ?h al (\d{1,2})/(\d{1,2}) a las (\d{1,2}) ?h", re.I)
RE_AR_GRADO = re.compile(rf"^Grado de Peligro ([1-5]) [—–-] {RE_PALABRA}$", re.I)
RE_AR_PAGINA = re.compile(r"^Página (\d+)$", re.I)


def es_aragon(ls: list[str]) -> bool:
    return bool(ls) and ls[0].lower() == "aludes.aragon.es"


def parsear_aragon(ls: list[str]) -> dict:
    """Boletín del Pirineo aragonés (formato de aludes.aragon.es). Todo tiene que casar: la fecha de publicación, el día
    del boletín (con su día de la semana), la validez «desde… al…» y los grados, que el PDF escribe tres veces (resumen
    de la primera página, cabecera de cada grupo de zonas y «Evolución del peligro de aludes»). Si las tres listas no
    coinciden, se descarta."""
    pub = next((m for ln in ls[:6] if (m := RE_AR_PUBLICADO.match(ln))), None)
    if not pub or pub.group(2).lower() not in MESES_ABR:
        raise Descarte("Aragón: no se encuentra la fecha de publicación")
    publicado = _fecha(int(pub.group(3)), MESES_ABR[pub.group(2).lower()], int(pub.group(1)))
    md = next((m for ln in ls[:6] if (m := RE_AR_DIA.match(ln)) and _dia_sem(m.group(1)) is not None and _mes(m.group(3))), None)
    if not md:
        raise Descarte("Aragón: no se encuentra el día del boletín")
    dia = _fecha(int(md.group(4)), _mes(md.group(3)), int(md.group(2)))
    if dia.weekday() != _dia_sem(md.group(1)):
        raise Descarte("Aragón: el día de la semana no casa con la fecha del boletín")
    pags = [i for i, ln in enumerate(ls) if RE_AR_PAGINA.match(ln)]
    if len(pags) < 2 or RE_AR_PAGINA.match(ls[pags[0]]).group(1) != "1":
        raise Descarte("Aragón: no se reconocen las páginas del boletín")
    fin1 = next((i for i in range(pags[0], len(ls)) if i > pags[0] and ls[i].lower() == "aludes.aragon.es"), None)
    if fin1 is None:
        raise Descarte("Aragón: no se encuentra el final de la primera página")
    pag1, resto = ls[pags[0] + 1:fin1], ls[fin1:]
    mv = RE_AR_VALIDO.search(" ".join(pag1))
    if not mv:
        raise Descarte("Aragón: no se encuentra la validez («Valido desde el … al …»)")
    d1, m1, h1, d2, m2, h2 = (int(x) for x in mv.groups())
    if not (0 <= h1 <= 24 and 0 <= h2 <= 24):
        raise Descarte("Aragón: hora de validez imposible")
    desde = next((f for y in (publicado.year - 1, publicado.year, publicado.year + 1)
                  if abs(((f := _fecha(y, m1, d1)) - publicado).days) <= 2), None)
    if desde is None:
        raise Descarte("Aragón: la validez no casa con la fecha de publicación")
    hasta = next((f for y in (desde.year, desde.year + 1) if 0 <= ((f := _fecha(y, m2, d2)) - desde).days <= 3), None)
    if hasta is None or hasta != dia:
        raise Descarte("Aragón: el final de la validez no casa con el día del boletín")
    if publicado > hasta:
        raise Descarte("Aragón: publicado después del final de su validez")

    def grados(trozo: list[str]) -> list[int]:
        out = []
        for ln in trozo:
            if ln.lower().startswith("grado de peligro"):
                m = RE_AR_GRADO.match(ln)
                if not m:
                    raise Descarte(f"Aragón: grado de peligro ilegible: «{ln}»")
                out.append(nivel_de(m.group(1), m.group(2)))
        return out

    resumen, detalle = grados(pag1), grados(resto)
    evol = []
    for i, ln in enumerate(resto):
        if re.match(r"^Evolución del peligro de aludes$", ln, re.I):
            if i + 1 >= len(resto) or not re.match(r"^[1-5]$", resto[i + 1]):
                raise Descarte("Aragón: «Evolución del peligro de aludes» sin su grado")
            evol.append(int(resto[i + 1]))
    if not resumen:
        raise Descarte("Aragón: la primera página no trae ningún grado de peligro")
    if resumen != detalle or resumen != evol:
        raise Descarte(f"Aragón: los grados del resumen {resumen} no casan con los del detalle {detalle} o la evolución {evol}")
    titular = _l(" ".join(pag1)[:mv.start()]).rstrip(" ,;")
    if not titular or len(titular) > 160 or re.search(r"\d", titular):
        titular = None
    return {"publicado": publicado, "desde": desde, "hasta": hasta, "hora_hasta": h2, "hora_desde": h1,
            "niveles": resumen, "titular": titular}


# ---------------------------------------------------------------------------------------------------------- situación
def situacion(ls: list[str]) -> str | None:
    """Primera frase literal bajo «Evolución del manto y peligro de aludes para …»; None si no es del tipo conocido."""
    for i, ln in enumerate(ls):
        if re.match(r"^Evolución del manto y peligro de aludes para", ln, re.I):
            trozos = []
            for ln2 in ls[i + 1:i + 5]:
                if ln2 == "[…]" or re.match(r"^\[\[PAGE", ln2):
                    break
                trozos.append(ln2)
                if ln2.endswith("."):
                    break
            txt = _l(" ".join(trozos))
            if not txt.endswith("."):
                return None
            frase = re.split(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚ])", txt)[0]
            if not re.match(r"^(Situación|Problemas?|Nieve|Placas|Capas|Aludes|Deslizamientos|Sin problema)\b", frase) or len(frase) > 220:
                return None
            return frase
    return None


# --------------------------------------------------------------------------------------------------------------- boletín
def parsear(texto: str, b: dict) -> dict:
    """Interpreta el texto de un boletín. Lanza Descarte si algo no casa. Devuelve el dict del boletín (sin vigencia)."""
    ls = lineas(texto)
    if not ls:
        raise Descarte("texto vacío")
    base = {"id": b["id"], "nombre": b["nombre"], "url_pdf": url_pdf(b), "periodicidad": b["periodicidad"],
            "macizo": b["macizo"], "provincias": list(b["provincias"]), "emitido": None, "valido_desde": None,
            "valido_hasta": None, "nivel": None, "nivel_texto": None, "subzonas": [], "situacion": None,
            "problemas": [], "cambio_nivel": None, "fin_campana": False, "motivo_descartado": None,
            "fuente": b.get("fuente", "AEMET"), "web": b.get("web"), "avances": [], "niveles_zonas": [],
            "valido_hasta_hora": None}
    if es_aragon(ls):
        a = parsear_aragon(ls)
        nivel = max(a["niveles"])
        base.update(emitido=a["publicado"].isoformat(), valido_desde=a["desde"].isoformat(),
                    valido_hasta=a["hasta"].isoformat(), valido_hasta_hora=a["hora_hasta"], niveles_zonas=sorted(a["niveles"], reverse=True),
                    nivel=nivel, nivel_texto=NIVEL_TEXTO[nivel], situacion=a["titular"], correccion=False)
        return base
    if b.get("formato") == "aragon":
        raise Descarte("formato desconocido: no es el boletín de aludes.aragon.es")
    for slug, nombre in (b.get("opcional") or {}).items():      # p. ej. Barcelona, solo si el boletín la nombra
        if re.search(rf"\b{nombre}\b", " ".join(ls)):
            base["provincias"].append(slug)
    if RE_FIN.search(" ".join(ls)):
        for ln in ls[:8]:
            m = RE_ELABORADO.match(ln)
            if m and _mes(m.group(2)):
                base["emitido"] = _fecha(int(m.group(3)), _mes(m.group(2)), int(m.group(1))).isoformat()
                break
        base["fin_campana"] = True
        return base
    if not any(re.match(r"^Boletín de información nivológica y de peligro de aludes$", ln, re.I) for ln in ls[:3]):
        raise Descarte("formato desconocido: no es un boletín ni una nota de fin de campaña")
    emitido, correccion = fecha_emision(ls)
    hasta = validez(ls, emitido)
    base.update(emitido=emitido.isoformat(), valido_desde=emitido.isoformat(), valido_hasta=hasta.isoformat())
    base["validez_tipo"] = "hasta24" if any(RE_HASTA.match(ln) for ln in ls[:20]) else "para"
    if base["validez_tipo"] == "hasta24":
        filas, cab = parsear_tabla(ls)
        nivel = max(f["nivel"] for f in filas)
        base["subzonas"] = [{"nombre": f["nombre"], "nivel": f["nivel"], "nivel_texto": NIVEL_TEXTO[f["nivel"]],
                             "nota": ", ".join(f["problemas"]) or None} for f in filas]
        base["problemas"] = cab or list(dict.fromkeys(p for f in filas for p in f["problemas"]))
    else:
        e = parsear_estimacion(ls)
        nivel = e["nivel"]
        base["problemas"] = e["problemas"]
        if e["evolucion"]:
            base["cambio_nivel"] = e["evolucion"]
            base["evolucion"] = e["evolucion"]
        elif e["alt"] is not None:
            base["cambio_nivel"] = f"El boletín añade entre paréntesis el nivel {NIVEL_TEXTO[e['alt']]}"
        base["avances"] = parsear_avances(ls, emitido, hasta)
    base["nivel"], base["nivel_texto"] = nivel, NIVEL_TEXTO[nivel]
    base["situacion"] = situacion(ls)
    base["correccion"] = correccion
    return base


def interpretar(textos: list[str], b: dict) -> dict:
    """Prueba los textos (modo normal y «layout» de pypdf) y se queda con el primero que case; si ninguno, el descarte."""
    motivos = []
    for t in textos:
        if not t:
            continue
        try:
            return parsear(t, b)
        except Descarte as e:
            motivos.append(str(e))
    d = _vacio(b)
    d["motivo_descartado"] = "; ".join(dict.fromkeys(motivos)) or "sin texto"
    return d


def _vacio(b: dict) -> dict:
    return {"id": b["id"], "nombre": b["nombre"], "url_pdf": url_pdf(b), "periodicidad": b["periodicidad"],
            "macizo": b["macizo"], "provincias": list(b["provincias"]), "emitido": None, "valido_desde": None,
            "valido_hasta": None, "nivel": None, "nivel_texto": None, "subzonas": [], "situacion": None,
            "problemas": [], "cambio_nivel": None, "fin_campana": False, "motivo_descartado": None,
            "fuente": b.get("fuente", "AEMET"), "web": b.get("web"), "avances": [], "niveles_zonas": [],
            "valido_hasta_hora": None}


# ---------------------------------------------------------------------------------------------------------------- vigencia
def estado(bol: dict, cuando) -> dict | None:
    """Qué se puede pintar de un boletín en `cuando` (fecha, o fecha y hora de Europe/Madrid): None si nada.
    · Pronóstico: hoy cae dentro de su validez (con la hora de fin si el boletín la da) y, en los semanales, a ≤ 8 días
      de la emisión.
    · Avance: el pronóstico ya pasó, el boletín trae un «Avance para» justo hoy con su nivel escrito y no han pasado más
      de 8 días desde la emisión. Se devuelve con avance=True para que se diga."""
    if not bol or bol.get("motivo_descartado") or bol.get("fin_campana") or bol.get("nivel") not in (1, 2, 3, 4, 5):
        return None
    try:
        d, h, e = (date.fromisoformat(bol[k]) for k in ("valido_desde", "valido_hasta", "emitido"))
    except (TypeError, ValueError):
        return None
    if isinstance(cuando, datetime):
        local = cuando.astimezone(TZ) if cuando.tzinfo else cuando
        hoy, hora = local.date(), local.hour
    else:
        hoy, hora = cuando, None
    if (hoy - e).days > MAX_DIAS_SEMANAL and bol.get("periodicidad") == "semanal":
        return None
    if d <= hoy <= h:
        hh = bol.get("valido_hasta_hora")
        if hoy == h and hora is not None and isinstance(hh, int) and hh < 24 and hora >= hh:
            return None
        return {"nivel": bol["nivel"], "nivel_texto": NIVEL_TEXTO[bol["nivel"]], "avance": False, "fecha": h.isoformat()}
    if hoy > h and (hoy - e).days <= MAX_DIAS_SEMANAL:
        for a in bol.get("avances") or []:
            if a.get("fecha") == hoy.isoformat() and a.get("nivel") in (1, 2, 3, 4, 5):
                return {"nivel": a["nivel"], "nivel_texto": NIVEL_TEXTO[a["nivel"]], "avance": True, "fecha": a["fecha"]}
    return None


def vigente(bol: dict, hoy) -> bool:
    """Hay algo que pintar de este boletín hoy (pronóstico en vigor o, pasado este, el avance del propio boletín para hoy)."""
    return estado(bol, hoy) is not None


def en_temporada(hoy: date) -> bool:
    return hoy.month in MESES_TEMPORADA


def reparto(boletines: list[dict], hoy) -> dict:
    """Nivel máximo vigente por macizo y por provincia, con el boletín del que sale."""
    mac, prov = {}, {}

    def poner(d, clave, bol, est):
        if clave not in d or est["nivel"] > d[clave]["nivel"]:
            d[clave] = {"nivel": est["nivel"], "nivel_texto": est["nivel_texto"], "boletin": bol["id"],
                        "zona": bol["nombre"], "valido_hasta": est["fecha"], **({"avance": True} if est["avance"] else {})}

    for bol in boletines:
        est = estado(bol, hoy)
        if not est:
            continue
        poner(mac, bol["macizo"], bol, est)
        for p in bol["provincias"]:
            poner(prov, p, bol, est)
    return {"macizos": mac, "provincias": prov}


# ------------------------------------------------------------------------------------------------------------------ pasada
def _huella(texto: str) -> str:
    return hashlib.sha256("\n".join(lineas(texto)).encode("utf-8")).hexdigest()[:16]


def guardar_crudo(carpeta: Path, nombre: str, contenido: str, ahora: datetime, ext: str = "txt") -> bool:
    """Guarda el texto crudo si cambió respecto al último guardado de ese nombre. Así las muestras de diciembre se recogen solas."""
    carpeta.mkdir(parents=True, exist_ok=True)
    previos = sorted(carpeta.glob(f"{nombre}_*.{ext}"))
    if previos:
        try:
            if _huella(previos[-1].read_text(encoding="utf-8")) == _huella(contenido):
                return False
        except OSError:
            pass
    (carpeta / f"{nombre}_{ahora:%Y-%m-%d_%H%M}.{ext}").write_text(contenido if contenido.endswith("\n") else contenido + "\n",
                                                                    encoding="utf-8")
    return True


def _bajar_boletin(b: dict) -> tuple[str, bytes | None, str | None]:
    try:
        return b["id"], _get(url_pdf(b)), None
    except Exception as e:      # noqa: BLE001
        return b["id"], None, str(e)


def _bajar_opendata(area: int, clave: str) -> tuple[int, dict | None, str | None]:
    try:
        meta = json.loads(_get(URL_OPENDATA + str(area), {"api_key": clave, "Accept": "application/json"}).decode("utf-8"))
        datos = _get(meta["datos"]).decode("utf-8", "replace") if meta.get("datos") else ""
        return area, {"meta": meta, "datos": datos}, None
    except Exception as e:      # noqa: BLE001
        return area, None, str(e)


def leer_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def anadir_hist(ruta: Path, boletines: list[dict]) -> int:
    """Una línea por boletín y por emisión nueva (fecha de emisión, boletín, nivel máximo). No se repite."""
    ya = set()
    if ruta.exists():
        with ruta.open(encoding="utf-8") as f:
            for fila in csv.reader(f):
                if len(fila) >= 2:
                    ya.add((fila[0], fila[1]))
    nuevas = [b for b in boletines if b.get("nivel") in (1, 2, 3, 4, 5) and not b.get("motivo_descartado") and b.get("emitido")
              and (b["emitido"], b["id"]) not in ya]
    if not nuevas:
        return 0
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not ruta.exists()
    with ruta.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(["emitido", "boletin", "nivel_maximo"])
        for b in nuevas:
            w.writerow([b["emitido"], b["id"], b["nivel"]])
    return len(nuevas)


def construir_json(boletines: list[dict], ahora: datetime) -> dict:
    hoy = ahora.astimezone(TZ).date()
    out = []
    for b in boletines:
        x = {k: b.get(k) for k in ("id", "nombre", "url_pdf", "emitido", "valido_desde", "valido_hasta")}
        x["valido_hasta_hora"] = b.get("valido_hasta_hora")
        x["fuente"] = b.get("fuente") or "AEMET"
        x["web"] = b.get("web")
        x["periodicidad"] = b.get("periodicidad")
        est = estado(b, ahora)
        x["vigente"] = est is not None
        x["vigente_por_avance"] = bool(est and est["avance"])
        x["avances"] = b.get("avances") or []
        x["niveles_zonas"] = b.get("niveles_zonas") or []
        x["validez_tipo"] = b.get("validez_tipo")
        x["evolucion"] = b.get("evolucion")
        x.update({k: b.get(k) for k in ("nivel", "nivel_texto", "subzonas", "situacion", "problemas", "macizo", "provincias",
                                        "motivo_descartado")})
        x["fin_campana"] = bool(b.get("fin_campana"))
        x["cambio_nivel"] = b.get("cambio_nivel")
        out.append(x)
    r = reparto(boletines, ahora)
    return {"generado": ahora.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "fuente": FUENTE,
            "licencia": LICENCIA, "indice": URL_INDICE, "temporada": en_temporada(hoy), "boletines": out,
            "macizos": r["macizos"], "provincias": r["provincias"]}


def actualizar(ruta_json: Path, ruta_hist: Path, carpeta_crudo: Path, ahora: datetime, bajar=None,
               bajar_opendata=None, clave: str | None = None, leer=None) -> tuple[dict, str]:
    """Una pasada: descarga los boletines (en paralelo), guarda el texto crudo si cambió, interpreta y escribe
    aludes.json y aludes_hist.csv. Si un boletín falla, se conserva el anterior (su vigencia se vuelve a comprobar).
    Devuelve (datos, mensaje). Nunca lanza."""
    t0 = time.time()
    previo = leer_json(ruta_json) or {}
    previos = {b["id"]: b for b in previo.get("boletines", [])}
    bajar = bajar or _bajar_boletin
    notas, boletines, crudos = [], [], 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(bajar, b) for b in BOLETINES]
        fut_od = []
        clave = clave if clave is not None else os.environ.get("AEMET_API_KEY", "")
        if clave:
            for area in AREAS_OPENDATA:
                fut_od.append(ex.submit(bajar_opendata or _bajar_opendata, area, clave))
        res = {f.result()[0]: f.result() for f in futs}
        od = [f.result() for f in fut_od]
    for b in BOLETINES:
        _, datos, err = res[b["id"]]
        if datos is None:
            antes = previos.get(b["id"])
            notas.append(f"{b['id']}: descarga fallida ({err})" + ("; se conserva el anterior" if antes else ""))
            boletines.append(antes if antes else {**_vacio(b), "motivo_descartado": f"descarga fallida: {err}"})
            continue
        try:
            normal, lay = (leer or textos_pdf)(datos)
        except Exception as e:      # noqa: BLE001
            notas.append(f"{b['id']}: no se pudo leer el PDF ({type(e).__name__}: {e})")
            boletines.append({**_vacio(b), "motivo_descartado": f"no se pudo leer el PDF: {type(e).__name__}"})
            continue
        bol = interpretar([normal, lay], b)
        # el texto crudo se guarda siempre que cambie; si el modo normal no casó, también el «layout»
        crudo = normal if not bol.get("motivo_descartado") else normal + "\n=== layout ===\n" + (lay or "")
        try:
            crudos += guardar_crudo(carpeta_crudo, b["id"], crudo, ahora)
        except OSError as e:
            notas.append(f"{b['id']}: no se pudo guardar el texto crudo ({e})")
        if bol.get("motivo_descartado"):
            notas.append(f"{b['id']}: descartado ({bol['motivo_descartado']})")
        boletines.append(bol)
    for area, datos, err in od:
        if datos is None:
            notas.append(f"OpenData área {area}: {err}")
            continue
        try:
            crudos += guardar_crudo(carpeta_crudo, f"opendata_area{area}", datos["datos"], ahora, "txt")
            crudos += guardar_crudo(carpeta_crudo, f"opendata_area{area}_meta", json.dumps(datos["meta"], ensure_ascii=False,
                                                                                         indent=1), ahora, "json")
        except OSError as e:
            notas.append(f"OpenData área {area}: no se pudo guardar ({e})")
    datos = construir_json(boletines, ahora)
    try:
        ruta_json.parent.mkdir(parents=True, exist_ok=True)
        ruta_json.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        nuevas = anadir_hist(ruta_hist, boletines)
    except OSError as e:
        notas.append(f"no se pudo escribir ({e})")
        nuevas = 0
    vig = sum(1 for b in datos["boletines"] if b["vigente"])
    msg = (f"{vig} boletín(es) vigente(s) de {len(BOLETINES)}, {crudos} texto(s) crudo(s) nuevo(s), {nuevas} línea(s) de histórico"
           + (" · " + "; ".join(notas) if notas else "") + f" · {time.time() - t0:.1f} s")
    return datos, msg


# ------------------------------------------------------------------------------------------------------------- HTML
def _esc(s) -> str:
    return escape(str(s), quote=True)


def fecha_larga(f: date) -> str:
    return f"{f.day} de {MESES[f.month - 1]} de {f.year}"


def _chip(nivel: int) -> str:
    return f'<span class="cgnv-al-chip cgnv-al-n{nivel}">{nivel} · {_esc(NIVEL_TEXTO[nivel])}</span>'


def _validez(bol: dict, est: dict) -> str:
    h = date.fromisoformat(bol["valido_hasta"])
    e = date.fromisoformat(bol["emitido"])
    if est["avance"]:
        return (f"avance para el {fecha_larga(date.fromisoformat(est['fecha']))}, del boletín emitido el {fecha_larga(e)} "
                f"(su pronóstico era para el {fecha_larga(h)})")
    hh = bol.get("valido_hasta_hora")
    if isinstance(hh, int) and hh < 24:
        return f"válido hasta las {hh} h del {fecha_larga(h)} (publicado el {fecha_larga(e)})"
    tipo = bol.get("validez_tipo") or ("hasta24" if bol.get("periodicidad") == "diario" else "para")
    if tipo == "hasta24":
        return f"válido hasta las 24 horas del {fecha_larga(h)} (emitido el {fecha_larga(e)})"
    return f"válido para el {fecha_larga(h)} (emitido el {fecha_larga(e)})"


def _fuente(bol: dict) -> str:
    return bol.get("fuente") or "AEMET"


def _zonas_por_nivel(niveles: list[int]) -> str:
    """«1 zona en 3 · Notable y 2 zonas en 2 · Limitado»: cuántas zonas del boletín hay en cada nivel, sin nombrarlas."""
    partes = []
    for n in sorted(set(niveles), reverse=True):
        k = niveles.count(n)
        partes.append(f"{k} {'zona' if k == 1 else 'zonas'} en {n} · {NIVEL_TEXTO[n]}")
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def _bloque_bol(bol: dict, est: dict) -> str:
    f = _fuente(bol)
    p = ['<div class="cgnv-al-b">',
         f'<p class="cgnv-psub">{_chip(est["nivel"])} <b>{_esc(bol["nombre"])}</b>: {_esc(_validez(bol, est))}</p>']
    if est["avance"]:
        p.append('<p class="cgnv-psub">Es el avance que AEMET dio al emitir el boletín, no un pronóstico nuevo: '
                 'vale como orientación hasta que publique el siguiente.</p>')
    else:
        nz = bol.get("niveles_zonas") or []
        if len(bol.get("subzonas") or []) > 0:
            p.append('<ul class="cgnv-pt-l">' + "".join(
                f'<li><b>{_esc(z["nombre"])}</b> {_chip(z["nivel"])}' + (f' <span>{_esc(z["nota"])}</span>' if z.get("nota") else "")
                + "</li>" for z in bol["subzonas"]) + "</ul>")
        elif nz:
            if len(set(nz)) > 1:
                p.append(f'<p class="cgnv-psub">Es el nivel más alto del boletín, que reparte el Pirineo aragonés en zonas: '
                         f'{_esc(_zonas_por_nivel(nz))}. Qué zona tiene cada nivel se ve en el mapa del boletín.</p>')
            else:
                p.append('<p class="cgnv-psub">El boletín da el mismo nivel a todas sus zonas; el detalle por zona y '
                         'altitud está en el mapa del boletín.</p>')
        elif bol.get("problemas"):
            p.append(f'<p class="cgnv-psub">Problemas de aludes según el boletín: {_esc(", ".join(bol["problemas"]).lower())}.</p>')
        if bol.get("evolucion"):
            p.append(f'<p class="cgnv-psub">El boletín lo escribe así: «{_esc(bol["evolucion"])}». Aquí se muestra el más alto.</p>')
        if bol.get("situacion"):
            p.append(f'<p class="cgnv-psub">«{_esc(bol["situacion"])}» ({_esc(f)})</p>')
    enl = (f'<a href="{_esc(bol["url_pdf"])}">Boletín completo de AEMET (PDF)</a>' if f == "AEMET"
           else f'<a href="{_esc(bol["url_pdf"])}">Boletín completo (PDF, en la web de AEMET)</a>')
    if bol.get("web"):
        enl += f' · <a href="{_esc(bol["web"])}">{_esc(bol["web"].split("//")[-1])}</a>'
    p.append(f'<p class="cgnv-pie">{enl}</p></div>')
    return "".join(p)


def _enlaces_cat(ambito: str, clave: str | None) -> str:
    if (ambito == "macizo" and clave == "pirineo") or (ambito == "provincia" and clave in PROVINCIAS_ICGC):
        return (f' Para el Pirineo catalán, el boletín del <a href="{URL_ICGC}">ICGC (Institut Cartogràfic i Geològic de '
                f'Catalunya)</a> y el del Conselh Generau d\'Aran.')
    return ""


def bloque(datos: dict | None, ambito: str, clave: str | None, lugar: str | None, macizos: dict, ahora: datetime) -> str:
    """HTML del bloque «Peligro de aludes». ambito: «hub», «macizo» o «provincia»; clave: id del macizo o slug de la
    provincia; macizos: {id: (slug de página, nombre)} para el hub. Solo pinta boletines vigentes (su vigencia se
    comprueba aquí con la fecha y la hora de ahora); sin ninguno vigente, una línea en las páginas con boletín y nada
    en el hub. Lleida y Girona no tienen boletín de AEMET: llevan una línea que remite al del ICGC."""
    if not datos:
        return ""
    hoy = ahora.astimezone(TZ).date()
    todos = datos.get("boletines", [])
    vig = [(b, e) for b in todos if (e := estado(b, ahora))]
    if ambito == "hub":
        if not vig:
            return ""
        li = []
        for b, e in sorted(vig, key=lambda x: (-x[1]["nivel"], x[0]["nombre"])):
            slug = macizos.get(b["macizo"], (None, None))[0]
            nombre = _esc(b["nombre"])
            li.append('<li class="cgnv-chip-n">' + (f'<a href="/nieve/{_esc(slug)}/">{nombre}</a>' if slug else nombre)
                      + f' {_chip(e["nivel"])} {_esc(_validez(b, e))}</li>')
        return ('<div class="cgnv-pt cgnv-al"><h2 class="cgnv-panel-h2">Peligro de aludes: boletines en vigor</h2>'
                '<ul class="cgnv-chips">' + "".join(li) + '</ul><p class="cgnv-pie">Fuente: '
                + _esc(_fuentes([b for b, _ in vig])) + ". " + _esc(ESCALA_PIE)
                + f' <a href="{URL_INDICE}">Boletines de AEMET</a>.</p></div>')
    if ambito == "macizo":
        mios = [(b, e) for b, e in vig if b["macizo"] == clave]
        con_boletin = clave in MACIZOS_CON_BOLETIN
    else:
        mios = [(b, e) for b, e in vig if clave in b["provincias"]]
        con_boletin = clave in PROVINCIAS_CON_BOLETIN
    titulo = "Peligro de aludes" + (f" en {lugar}" if lugar else "")
    if ambito == "provincia" and clave in PROVINCIAS_ICGC and not mios:
        return (f'<div class="cgnv-pt cgnv-al"><h2 class="cgnv-panel-h2">{_esc(titulo)}</h2><p class="cgnv-psub">El boletín de '
                f'peligro de aludes del Pirineo catalán lo publica el <a href="{URL_ICGC}">ICGC (Institut Cartogràfic i '
                f'Geològic de Catalunya)</a>, y el del valle de Arán, el Conselh Generau d\'Aran. AEMET no emite uno propio '
                f'para esta zona, así que aquí no se muestra ningún nivel.</p></div>')
    if not con_boletin and not mios:
        return ""
    if not mios:
        if en_temporada(hoy):
            linea = "AEMET no tiene hoy un boletín de aludes en vigor para esta zona."
        else:
            linea = "AEMET publica el boletín de peligro de aludes de diciembre a mayo."
        return (f'<div class="cgnv-pt cgnv-al"><h2 class="cgnv-panel-h2">{_esc(titulo)}</h2><p class="cgnv-psub">{linea} '
                f'<a href="{URL_INDICE}">Boletines de aludes de AEMET</a>.{_enlaces_cat(ambito, clave)}</p></div>')
    p = ['<div class="cgnv-pt cgnv-al">', f'<h2 class="cgnv-panel-h2">{_esc(titulo)}</h2>']
    for b, e in sorted(mios, key=lambda x: (-x[1]["nivel"], x[0]["nombre"])):
        p.append(_bloque_bol(b, e))
    p.append('<p class="cgnv-pie">' + _esc(ESCALA_PIE) + f' Fuente: {_esc(_fuentes([b for b, _ in mios]))}. '
             f'<a href="{URL_INDICE}">Boletines de AEMET</a>.' + _enlaces_cat(ambito, clave) + "</p></div>")
    return "".join(p)


def _fuentes(bols: list[dict]) -> str:
    fs = list(dict.fromkeys(_fuente(b) for b in bols))
    if fs == ["AEMET"] or not fs:
        return "AEMET"
    if "AEMET" in fs and len(fs) > 1:
        return "AEMET; el del Pirineo aragonés, " + ", ".join(f for f in fs if f != "AEMET")
    return ", ".join(fs)


def ficha_macizo(datos: dict | None, mid: str, ahora: datetime) -> dict | None:
    """Campo `aludes` de fichas.json: solo en los macizos con boletín vigente (se recalcula con la fecha de hoy)."""
    if not datos:
        return None
    r = reparto(datos.get("boletines", []), ahora)["macizos"].get(mid)
    if not r:
        return None
    return {"nivel": r["nivel"], "nivel_texto": r["nivel_texto"], "zona": r["zona"], "valido_hasta": r["valido_hasta"],
            **({"avance": True} if r.get("avance") else {})}
