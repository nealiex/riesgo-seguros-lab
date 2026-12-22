"""Pruebas unitarias para el extractor de cotizaciones PDF (HNL y USD nativos)."""

import pytest

from riesgo.pdf import detectar_moneda, extraer_campos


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
