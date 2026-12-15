"""Pruebas unitarias para el extractor de cotizaciones PDF."""

import pytest

from riesgo.pdf import extraer_campos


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
    assert res["moneda_detectada"] == "USD"
    assert res["suma_asegurada"] == pytest.approx(250000.0)
    assert res["prima_neta"] == pytest.approx(720.50)
    assert res["prima_total"] == pytest.approx(850.0)
    assert res["rc_limite"] == pytest.approx(50000.0)
    assert res["giro_sugerido"] == "Restaurante / Panadería / Cocina industrial"
    assert len(res["lineas_deducible"]) == 1


def test_extraer_campos_lempiras_montos_enteros():
    texto = """
    Seguros Atlántida
    Suma Asegurada: L. 2,600,000
    Prima Neta: Lps. 13,000
    Prima Total: Lps. 15,600
    Responsabilidad Civil: HNL 520,000
    """
    res = extraer_campos(texto, tc=26.0)
    assert res["aseguradora"] == "Seguros Atlántida"
    assert res["moneda_detectada"] == "HNL (convertido a USD)"
    assert res["suma_asegurada"] == pytest.approx(100000.0)
    assert res["prima_neta"] == pytest.approx(500.0)
    assert res["prima_total"] == pytest.approx(600.0)
    assert res["rc_limite"] == pytest.approx(20000.0)
