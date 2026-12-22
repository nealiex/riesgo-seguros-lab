"""Pruebas unitarias para el extractor de cotizaciones PDF (HNL y USD nativos)."""

import pytest

from riesgo.pdf import detectar_moneda, extraer_campos, extraer_matriz_deducibles


def test_extraer_campos_usd_con_decimales():
    texto = """
    Ficohsa Seguros S.A.
    Asegurado: Comercial Central S.A.
    Giro del negocio: Restaurante y cafetería
    Suma Asegurada: USD 250,000.00
    Prima Neta: $720.50
    Prima Total Anual: $850.00
    Responsabilidad Civil Predios y Operaciones: USD 50,000.00
    Deducible Sismo: 2% sobre suma asegurada, mínimo $500.00
    """
    res = extraer_campos(texto, tc=26.0)
    assert res["aseguradora"] == "Ficohsa Seguros"
    assert res["moneda"] == "USD"
    assert res["moneda_detectada"] == "USD (Dólares)"
    assert res["suma_asegurada"] == pytest.approx(250000.0)
    assert res["prima_neta"] == pytest.approx(720.50)
    assert res["prima_total"] == pytest.approx(850.0)
    assert res["rc_limite"] == pytest.approx(50000.0)
    assert res["giro_sugerido"] == "Restaurante / Panadería / Cocina industrial"
    assert len(res["lineas_deducible"]) == 1


def test_extraer_campos_lempiras_conserva_montos_nativos():
    texto = """
    Seguros Atlántida
    Moneda: Lempiras
    Suma Asegurada: L 2,600,000
    Prima Neta: Lps. 13,000
    Prima Total: L. 15,600
    Responsabilidad Civil: HNL 520,000
    """
    res = extraer_campos(texto, tc=26.0)
    assert res["aseguradora"] == "Seguros Atlántida"
    assert res["moneda"] == "HNL"
    assert res["moneda_detectada"] == "HNL (Lempiras)"
    assert res["suma_asegurada"] == pytest.approx(2600000.0)
    assert res["prima_neta"] == pytest.approx(13000.0)
    assert res["prima_total"] == pytest.approx(15600.0)
    assert res["rc_limite"] == pytest.approx(520000.0)


def test_detectar_moneda_formatos_honduras():
    assert detectar_moneda("Prima total: L 12,500.00 · Deducible mínimo L 2,500") == "HNL"
    assert detectar_moneda("Moneda: Lempiras\nPrima total: 15,000.00") == "HNL"
    assert detectar_moneda("Moneda: Dólares\nPrima total: 800.00") == "USD"
    assert detectar_moneda("Prima total: US$ 1,200.00") == "USD"


def test_extraer_matriz_deducibles_hnl_catastroficos_generales_y_exclusiones():
    texto = """
    Davivienda Seguros
    Moneda: Lempiras
    DEDUCIBLES:
    Riesgos Catastróficos (Terremoto, Huracán, Inundación): 2% sobre la suma asegurada, mínimo L. 13,000.00
    Daño eléctrico: No cubierto
    Demás riesgos: 5% sobre la pérdida, mínimo L 6,500.00
    """
    filas = {r["peligro"]: r for r in extraer_matriz_deducibles(texto, moneda="HNL", tc=26.0)}
    assert filas["Sismo"]["cubre"] is True
    assert filas["Sismo"]["pct_suma"] == pytest.approx(2.0)
    assert filas["Sismo"]["minimo"] == pytest.approx(13000.0)
    assert filas["Huracán / viento / granizo"]["pct_suma"] == pytest.approx(2.0)
    assert filas["Inundación"]["minimo"] == pytest.approx(13000.0)

    assert filas["Daño eléctrico"]["cubre"] is False
    assert filas["Incendio / rayo"]["pct_perdida"] == pytest.approx(5.0)
    assert filas["Incendio / rayo"]["minimo"] == pytest.approx(6500.0)
    assert filas["Explosión"]["pct_perdida"] == pytest.approx(5.0)


def test_extraer_matriz_deducibles_umbral_escalonado_y_multilinea():
    texto = """
    BI Seguros del País
    Moneda: USD
    DEDUCIBLES
    Incendio y rayo
    10% sobre el reclamo, mínimo $500.00
    Inundación: 2% sobre la pérdida, mínimo $400.00; arriba de $35,000.00: 2% sobre la suma asegurada, mínimo $500.00
    """
    filas = {r["peligro"]: r for r in extraer_matriz_deducibles(texto, moneda="USD", tc=26.0)}
    assert filas["Incendio / rayo"]["pct_perdida"] == pytest.approx(10.0)
    assert filas["Incendio / rayo"]["minimo"] == pytest.approx(500.0)

    inu = filas["Inundación"]
    assert inu["pct_perdida"] == pytest.approx(2.0)
    assert inu["minimo"] == pytest.approx(400.0)
    assert inu["umbral_perdida"] == pytest.approx(35000.0)
    assert inu["pct_suma_arriba"] == pytest.approx(2.0)
    assert inu["minimo_arriba"] == pytest.approx(500.0)


def test_formato_honduras_minimo_dual_y_sublimites_ajenos():
    texto = """
    Moneda: Dólares
    Suma Asegurada: USD 100,000.00
    Giro del negocio: Clínica Odontológica
    • Responsabilidad Civil (Predios y Operaciones) LUC: USD 50,000.00
    • Catastrófico:
    2% sobre el valor de la Suma Asegurada del valor de cada activo,
    con un mínimo de Lps. 10,000.00 o $ 500.00
    • Responsabilidad Legal de Incendio:
    10% sobre el valor de la pérdida mínimo de $ 200.00
    • Deducible Demás Riesgos:
    5% sobre el valor de la pérdida mínimo de $ 500.00
    • Inundación Amplia:
    En caso de reclamos menores y/o iguales a Lps. 1, 000,000.00 o su equivalencia en dólares,
    se aplicará 2% (Dos Por ciento) sobre el valor de la perdida con un mínimo de Lps. 10,000.00.
    Si la reclamación presentada es mayor a Lps. 1, 000,000.00 se aplicará el deducible que se establece
    para la cobertura de Inundación y Reboso de mar.
    PRIMA:
    Prima neta: USD 240.00
    Prima Total: USD 310.00
    """
    c = extraer_campos(texto, tc=26.0)
    assert c["moneda"] == "USD"
    assert c["prima_neta"] == pytest.approx(240.0)
    assert c["prima_total"] == pytest.approx(310.0)
    assert c["rc_limite"] == pytest.approx(50000.0)
    assert c["giro_sugerido"] == "Oficinas / Servicios profesionales / Clínicas"

    filas = {r["peligro"]: r for r in c["deducibles_detectados"]}
    assert filas["Incendio / rayo"]["pct_perdida"] == pytest.approx(5.0)
    assert filas["Incendio / rayo"]["minimo"] == pytest.approx(500.0)
    assert filas["Sismo"]["pct_suma"] == pytest.approx(2.0)
    assert filas["Sismo"]["minimo"] == pytest.approx(500.0)
    assert filas["Inundación"]["pct_perdida"] == pytest.approx(2.0)
    assert filas["Inundación"]["umbral_perdida"] == pytest.approx(1000000.0 / 26.0, rel=1e-3)
    assert filas["Inundación"]["pct_suma_arriba"] == pytest.approx(2.0)
    assert filas["Inundación"]["minimo_arriba"] == pytest.approx(500.0)


def test_formato_honduras_layout_espaciado_y_rc_multilinea():
    texto = """
    Ficohsa Seguros
    MONEDA:                Lempiras
    GIRO:                  Cínica Odontológica
    Mobiliario             L 400,000.00
    SUMA ASEGURADA TOTAL:                                         L  2,900,000.00
    SUBLIMITES:
    - SUB508-Responsabilidad Civil Predios y Operaciones, hasta
      L300,000.00
    DEDUCIBLES: - Riesgos Catastróficos: 2% sobre la suma asegurada por activo afectado.
    - Demás Riesgos: L. 10,000.00 Toda y cada Pérdida.
    - SUB508-Responsabilidad Civil Predios y Operaciones: L. 2,500.00 Toda y Cada Pérdida.
    - TD0317-Cláusula de Inundación Amplia : Para reclamos menores a L. 1,000,000.00,
      el deducible será de 10% sobre el valor de la pérdida con mínimo de L. 5,000.00,
      para reclamos mayores aplica deducible catastrófico.
    INVERSION EN PRIMA:    Prima Neta                                   L 5,800.00
                           Prima Total                                  L 7,500.00
    """
    c = extraer_campos(texto, tc=26.0)
    assert c["aseguradora"] == "Ficohsa Seguros"
    assert c["suma_asegurada"] == pytest.approx(2900000.0)
    assert c["prima_neta"] == pytest.approx(5800.0)
    assert c["prima_total"] == pytest.approx(7500.0)
    assert c["rc_limite"] == pytest.approx(300000.0)
    assert c["cubre_contenidos"] is True
    assert c["giro_sugerido"] == "Oficinas / Servicios profesionales / Clínicas"

    filas = {r["peligro"]: r for r in c["deducibles_detectados"]}
    assert filas["Sismo"]["pct_suma"] == pytest.approx(2.0)
    assert filas["Incendio / rayo"]["minimo"] == pytest.approx(10000.0)
    assert filas["Inundación"]["pct_perdida"] == pytest.approx(10.0)
    assert filas["Inundación"]["minimo"] == pytest.approx(5000.0)
    assert filas["Inundación"]["umbral_perdida"] == pytest.approx(1000000.0)
    assert filas["Inundación"]["pct_suma_arriba"] == pytest.approx(2.0)
