"""Pruebas unitarias para el núcleo actuarial (riesgo.core)."""

import numpy as np
import pandas as pd
import pytest

from riesgo.core import (
    calibrar_perfil,
    comparar,
    con_incertidumbre,
    cotizaciones_ejemplo,
    diagnosticar_coherencia,
    escenario,
    exportar_expediente,
    generar_resumen_cliente,
    importar_expediente,
    liquidar,
    perfil_defecto,
    priors_puntuales,
    punto_disparo,
    resumen_incertidumbre,
    simular,
    topsis,
    tvar,
    valor_total_patrimonio,
)


def test_calibrar_perfil_protecciones_reducen_incendio():
    base = perfil_defecto()
    base["protecciones"]["rociadores"] = False
    r_sin = calibrar_perfil(base)

    con_roc = perfil_defecto()
    con_roc["protecciones"]["rociadores"] = True
    r_con = calibrar_perfil(con_roc)

    assert r_con.loc["Incendio / rayo", "dano_prob"] < r_sin.loc["Incendio / rayo", "dano_prob"]
    assert r_con.loc["Incendio / rayo", "ptot_prob"] < r_sin.loc["Incendio / rayo", "ptot_prob"]


def test_liquidar_infraseguro_y_deducible_escalonado():
    polizas, matriz = cotizaciones_ejemplo()
    aseg_a = polizas.iloc[0]["aseguradora"]
    sub = matriz[matriz["aseguradora"] == aseg_a]

    # Inundación en Aseguradora A: 2% pérdida (mín 400) hasta 35,000; arriba 2% suma (5,000)
    esc_bajo = escenario(sub, 250000.0, "Inundación", 10000.0)
    assert esc_bajo["deducible"] == pytest.approx(400.0)
    assert esc_bajo["pagado"] == pytest.approx(9600.0)

    esc_alto = escenario(sub, 250000.0, "Inundación", 50000.0)
    assert esc_alto["deducible"] == pytest.approx(5000.0)
    assert esc_alto["pagado"] == pytest.approx(45000.0)

    # Regla proporcional: valor real 500k, suma 250k -> factor_infra = 0.5
    liq = liquidar(sub, 250000.0, np.array(["Incendio / rayo"]), np.array([40000.0]), val_total=500000.0, val_cubierto_real=500000.0)
    assert liq["infraseguro"][0] == pytest.approx(20000.0)
    assert liq["deducible"][0] == pytest.approx(2000.0)
    assert liq["pagado"][0] == pytest.approx(18000.0)


def test_punto_disparo_excluido_y_activo():
    _, matriz = cotizaciones_ejemplo()
    row_excluida = matriz[(matriz["aseguradora"].str.contains("Básica")) & (matriz["peligro"] == "Daño eléctrico")].iloc[0]
    assert punto_disparo(row_excluida, 250000.0) is None

    row_sismo = matriz[(matriz["aseguradora"].str.contains("Amplia")) & (matriz["peligro"] == "Sismo")].iloc[0]
    assert punto_disparo(row_sismo, 250000.0) == pytest.approx(5000.0)


def test_simulacion_comparacion_diagnostico_y_topsis():
    perfil = perfil_defecto()
    polizas, matriz = cotizaciones_ejemplo()
    priors = calibrar_perfil(perfil)
    ev = simular(valor_total_patrimonio(perfil), priors_puntuales(priors), anios=1000, seed=42)

    assert not ev.empty
    assert tvar(np.arange(1, 101), 0.95) == pytest.approx(98.0)

    res, por_peligro = comparar(ev, polizas, matriz, anios=1000, aversion=0.25, horizonte=3, perfil=perfil)
    assert len(res) == 2
    assert not por_peligro.empty

    pesos = {
        "Costo total esperado": (6, "min"),
        "TVaR95 retenido": (3, "min"),
        "rc_limite": (2, "max"),
        "solidez": (2, "max"),
        "servicio": (2, "max"),
    }
    res["Puntaje multicriterio"] = topsis(res, pesos)
    assert (res["Puntaje multicriterio"] >= 0).all() and (res["Puntaje multicriterio"] <= 1).all()

    diag = diagnosticar_coherencia(perfil, polizas, matriz, ev, res, sims=1000, horizonte=3)
    resumen_txt = generar_resumen_cliente(perfil, res, diag, lambda x: f"${x:,.0f}", lambda x: f"${x:,.2f}")
    assert perfil["cliente"] in resumen_txt
    assert "RECOMENDACIÓN PRINCIPAL" in resumen_txt

    inc = con_incertidumbre(valor_total_patrimonio(perfil), priors, polizas, matriz, draws=10, anios=200, perfil=perfil)
    costos, resumen = resumen_incertidumbre(inc)
    assert costos.shape == (10, 2)
    assert resumen["Prob. de ser la más barata"].sum() == pytest.approx(1.0)


def test_exportar_importar_expediente_roundtrip_y_migracion_v3():
    perfil = perfil_defecto()
    polizas, matriz = cotizaciones_ejemplo()
    priors = calibrar_perfil(perfil)

    raw = exportar_expediente(perfil, polizas, matriz, priors, True)
    cargado = importar_expediente(raw)
    assert cargado["perfil"]["cliente"] == perfil["cliente"]
    assert cargado["bloquear_priors"] is True
    assert len(cargado["polizas"]) == len(polizas)
    assert len(cargado["matriz"]) == len(matriz)

    # Verificar migración automática de porcentajes 0-1 (versiones < 3.4) a 0-100
    raw_old = raw.replace('"version": 4.1', '"version": 3.2').replace('"pct_perdida": 5.0', '"pct_perdida": 0.05').replace('"pct_suma": 2.0', '"pct_suma": 0.02').replace('"pct_perdida": 2.0', '"pct_perdida": 0.02').replace('"pct_suma_arriba": 2.0', '"pct_suma_arriba": 0.02')
    migrado = importar_expediente(raw_old)
    assert migrado["matriz"]["pct_perdida"].max() == pytest.approx(5.0)


def test_comparacion_mixta_hnl_y_usd_es_equivalente():
    from riesgo.core import perfil_a_usd, polizas_y_matriz_a_usd

    tc = 26.0
    pol_usd, mat_usd = cotizaciones_ejemplo(tc=tc, moneda="USD")
    pol_hnl, mat_hnl = cotizaciones_ejemplo(tc=tc, moneda="HNL")

    # Póliza A en USD y Póliza A equivalente en HNL en la misma tabla
    p_a_usd = pol_usd.iloc[[0]].copy()
    p_a_hnl = pol_hnl.iloc[[0]].copy()
    p_a_hnl["aseguradora"] = "Aseguradora A (en HNL)"
    m_a_usd = mat_usd[mat_usd["aseguradora"] == p_a_usd.iloc[0]["aseguradora"]].copy()
    m_a_hnl = mat_hnl[mat_hnl["aseguradora"] == pol_hnl.iloc[0]["aseguradora"]].copy()
    m_a_hnl["aseguradora"] = "Aseguradora A (en HNL)"

    pol_mix = pd.concat([p_a_usd, p_a_hnl], ignore_index=True)
    mat_mix = pd.concat([m_a_usd, m_a_hnl], ignore_index=True)

    # Perfil nativo en HNL equivalente a $250,000 USD
    perfil_hnl = {**perfil_defecto(), "moneda": "HNL", "tc": tc, "val_edificio": 250000.0 * tc}
    p_norm = perfil_a_usd(perfil_hnl)
    assert valor_total_patrimonio(p_norm) == pytest.approx(250000.0)

    pol_norm, mat_norm = polizas_y_matriz_a_usd(pol_mix, mat_mix, tc)
    ev = simular(valor_total_patrimonio(p_norm), priors_puntuales(calibrar_perfil(p_norm)), anios=500, seed=42)
    res, _ = comparar(ev, pol_norm, mat_norm, anios=500, perfil=p_norm)

    assert res.iloc[0]["Costo total esperado"] == pytest.approx(res.iloc[1]["Costo total esperado"])
    assert res.iloc[0]["Retención esperada"] == pytest.approx(res.iloc[1]["Retención esperada"])

