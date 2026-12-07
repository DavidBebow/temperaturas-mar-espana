"""La nieve se estima a la altitud del punto (nieve.py v1.9.0). Caso real: Sierra de Revolcadores (1.800 m), 6 y 7 de
diciembre de 2026: precipitación con la isoterma de 0 °C hacia 1.950 m (cota 1.650 m) y 0 cm de nieve en los modelos."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import nieve  # noqa: E402


def respuesta(iso, t850=None):
    horas = [f"2026-12-06T{h:02d}:00" for h in range(24)]
    pr = [0.0] * 11 + [0.5] * 6 + [0.0] * 7           # 3 mm entre las 11 y las 17
    dd = {"time": ["2026-12-06"]}
    hh = {"time": horas}
    for mid, *_ in nieve.MODELOS:
        dd[f"snowfall_sum_{mid}"] = [0.0]
        dd[f"precipitation_sum_{mid}"] = [3.0]
        dd[f"temperature_2m_max_{mid}"] = [3.0]
        dd[f"temperature_2m_min_{mid}"] = [0.0]
        dd[f"wind_gusts_10m_max_{mid}"] = [30.0]
        hh[f"freezing_level_height_{mid}"] = [iso] * 24
        hh[f"temperature_850hPa_{mid}"] = [t850] * 24
        hh[f"precipitation_{mid}"] = pr
        hh[f"snow_depth_{mid}"] = [0.0] * 24
    return {"daily": dd, "hourly": hh}


def test_punto_por_encima_de_la_cota():
    r = nieve.recortar_prevision(respuesta(1950), 1800)
    m = r["m"]["ecmwf_ifs025"]
    assert m["nm"] == [0.0]            # lo que da el modelo a la altitud de su celda
    assert m["n"] == [2.1]             # 3 mm × 0,7 cm/mm: el punto (1.800 m) está por encima de la cota (1.650 m)
    assert m["cota"] == [1600] or m["cota"] == [1700]


def test_punto_por_debajo_de_la_cota():
    r = nieve.recortar_prevision(respuesta(1950), 1200)
    assert r["m"]["ecmwf_ifs025"]["n"] == [0.0]


def test_sin_isoterma_usa_850():
    r = nieve.recortar_prevision(respuesta(None, 2.0), 1800)     # 1500 + 154 × 2 = 1.808 m → cota 1.508 m
    assert r["m"]["gfs_seamless"]["n"] == [2.1]


def test_sin_altitud_no_cambia():
    r = nieve.recortar_prevision(respuesta(1950))
    assert r["m"]["ecmwf_ifs025"]["n"] == [0.0]


def test_el_modelo_manda_si_da_mas():
    res = respuesta(1950)
    res["daily"]["snowfall_sum_icon_seamless"] = [5.0]
    assert nieve.recortar_prevision(res, 1800)["m"]["icon_seamless"]["n"] == [5.0]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
            print("ok", k)
