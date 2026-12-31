"""Ciudades y captadores: id -> (nombre, lat, lon). Las capitales salen de la calidad del aire, mas Palma y Oviedo."""
import re, pathlib

_t = (pathlib.Path(__file__).resolve().parents[1] / "obtener_calidad_aire.py").read_text(encoding="utf-8")
CIUDADES = {i: (n, float(a), float(o)) for i, n, a, o in re.findall(
    r'\{"id": "(\w+)",\s*"nombre": "([^"]+)",.*?"lat":\s*(-?[\d.]+), "lon":\s*(-?[\d.]+)\}', _t)}
CIUDADES["palma"] = ("Palma", 39.57, 2.65)
CIUDADES["oviedo"] = ("Oviedo", 43.36, -5.85)
CANARIAS = ("las_palmas", "tenerife")  # fuera del dominio de CAMS
CAPTADORES = {
    "ALCA": ("Alcalá de Henares", 40.48, -3.36), "ALCO": ("Alcobendas", 40.54, -3.64),
    "ALER": ("Madrid, Barrio de Salamanca", 40.43, -3.68), "ARAN": ("Aranjuez", 40.03, -3.60),
    "AYTM": ("Madrid, Arganzuela", 40.40, -3.69), "COSL": ("Coslada", 40.42, -3.56),
    "FACF": ("Madrid, Ciudad Universitaria", 40.45, -3.73), "GETA": ("Getafe", 40.31, -3.73),
    "ROZA": ("Las Rozas", 40.49, -3.87), "VILL": ("Collado Villalba", 40.63, -4.00)}
MODELO = {**{k: v for k, v in CIUDADES.items() if k not in CANARIAS}, **CAPTADORES}
assert len(CIUDADES) == 52, len(CIUDADES)
