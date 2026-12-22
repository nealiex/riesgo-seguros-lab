"""Cotizaciones sintéticas de ejemplo, plantillas de matriz y persistencia JSON."""

from __future__ import annotations

import json

import pandas as pd

from riesgo.core.catalogos import COLS_MATRIZ, COLS_POLIZAS, PELIGROS_INDEX
from riesgo.core.moneda import COLS_PATRIMONIO, normalizar_moneda
from riesgo.core.perfil import calibrar_perfil, perfil_defecto

PCT_COLS = ["pct_perdida", "pct_suma", "pct_perdida_arriba", "pct_suma_arriba"]


def _fila(
    aseg: str, peligro: str, cubre: int = 1, pl: float = 0.0, ps: float = 0.0, mn: float = 0.0,
    um: float = 0.0, pla: float = 0.0, psa: float = 0.0, mna: float = 0.0, moneda: str = "USD",
) -> list:
    return [aseg, normalizar_moneda(moneda), peligro, bool(cubre), float(pl), float(ps), float(mn), float(um), float(pla), float(psa), float(mna)]


def plantilla_matriz(aseg: str, moneda: str = "USD") -> pd.DataFrame:
    mon = normalizar_moneda(moneda)
    return pd.DataFrame([_fila(aseg, p, 1, mn=0.0, moneda=mon) for p in PELIGROS_INDEX], columns=COLS_MATRIZ)


def cotizaciones_ejemplo(tc: float = 26.0, moneda: str = "USD") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carga dos cotizaciones ficticias de demostración en la moneda indicada (USD o HNL)."""
    mon = normalizar_moneda(moneda)
    fac = float(tc) if mon == "HNL" else 1.0
    inc, exp, ag1, ag2, ele, sis, hur, inu, mal = PELIGROS_INDEX
    A, B = "Aseguradora A (Cobertura Amplia)", "Aseguradora B (Cobertura Básica)"
    filas = [
        *(_fila(A, p, 1, pl=5.0, mn=500.0 * fac, moneda=mon) for p in (inc, exp, ag1, ag2, ele, mal)),
        *(_fila(A, p, 1, ps=2.0, mn=500.0 * fac, moneda=mon) for p in (sis, hur)),
        _fila(A, inu, 1, pl=2.0, mn=400.0 * fac, um=35000.0 * fac, psa=2.0, mna=500.0 * fac, moneda=mon),
        *(_fila(B, p, 1, mn=400.0 * fac, moneda=mon) for p in (inc, exp, ag1, mal)),
        *(_fila(B, p, 0, moneda=mon) for p in (ag2, ele)),
        *(_fila(B, p, 1, ps=2.0, mn=400.0 * fac, moneda=mon) for p in (sis, hur, inu)),
    ]
    polizas = pd.DataFrame(
        [
            [A, mon, 680.0 * fac, 815.0 * fac, 250000.0 * fac, 50000.0 * fac, True, False, False, 5, 5],
            [B, mon, 540.0 * fac, 650.0 * fac, 250000.0 * fac, 25000.0 * fac, True, False, False, 5, 5],
        ],
        columns=COLS_POLIZAS,
    )
    return polizas, pd.DataFrame(filas, columns=COLS_MATRIZ)


def exportar_expediente(perfil: dict, polizas: pd.DataFrame, matriz: pd.DataFrame, priors: pd.DataFrame, bloquear_priors: bool) -> str:
    return json.dumps({
        "version": 4.1, "perfil": perfil, "polizas": polizas.to_dict(orient="records"),
        "matriz": matriz.to_dict(orient="records"), "priors": priors.reset_index().to_dict(orient="records"),
        "bloquear_priors": bool(bloquear_priors),
    }, ensure_ascii=False, indent=2)


def importar_expediente(raw: str) -> dict:
    data = json.loads(raw)
    ver = float(data.get("version", 3.0))
    perfil = perfil_defecto()
    cargado = data.get("perfil", {})
    prots = {**perfil["protecciones"], **cargado.get("protecciones", {})}
    perfil = {**perfil, **cargado, "protecciones": prots}
    perfil["moneda"] = normalizar_moneda(perfil.get("moneda", "USD"))

    # Migración: antes de v4.1 el patrimonio del perfil se guardaba siempre en USD aunque moneda fuera HNL
    if ver < 4.1 and perfil["moneda"] == "HNL":
        tc = float(perfil.get("tc", 26.0) or 26.0)
        for k in COLS_PATRIMONIO:
            perfil[k] = round(float(perfil.get(k, 0.0) or 0.0) * tc, 2)

    polizas = pd.DataFrame(data.get("polizas", []))
    if not polizas.empty:
        if "moneda" not in polizas.columns:
            polizas.insert(1, "moneda", "USD")
        polizas["moneda"] = polizas["moneda"].map(lambda x: normalizar_moneda(x, "USD"))

    matriz = pd.DataFrame(data.get("matriz", []))
    if not matriz.empty:
        if "moneda" not in matriz.columns:
            mapa = dict(zip(polizas["aseguradora"], polizas["moneda"])) if not polizas.empty else {}
            matriz.insert(1, "moneda", matriz["aseguradora"].map(lambda a: mapa.get(a, "USD")))
        for col in PCT_COLS:
            matriz[col] = pd.to_numeric(matriz.get(col, 0.0), errors="coerce").fillna(0.0)
        if ver < 3.4 and 0 < matriz[PCT_COLS].max().max() <= 1.0:
            matriz[PCT_COLS] *= 100.0
        matriz["cubre"] = matriz["cubre"].astype(bool)

    priors_df = pd.DataFrame(data.get("priors", []))
    priors_df = priors_df.set_index("peligro") if "peligro" in priors_df.columns else calibrar_perfil(perfil)
    return {
        "perfil": perfil, "polizas": polizas,
        "matriz": matriz, "priors": priors_df, "bloquear_priors": bool(data.get("bloquear_priors", False)),
    }
