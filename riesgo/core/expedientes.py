"""Cotizaciones sintéticas de ejemplo, plantillas de matriz y persistencia JSON."""

from __future__ import annotations

import json

import pandas as pd

from riesgo.core.catalogos import COLS_MATRIZ, COLS_POLIZAS, PELIGROS_INDEX
from riesgo.core.perfil import calibrar_perfil, perfil_defecto

PCT_COLS = ["pct_perdida", "pct_suma", "pct_perdida_arriba", "pct_suma_arriba"]


def _fila(aseg: str, peligro: str, cubre: int = 1, pl: float = 0.0, ps: float = 0.0, mn: float = 0.0, um: float = 0.0, pla: float = 0.0, psa: float = 0.0, mna: float = 0.0) -> list:
    return [aseg, peligro, bool(cubre), float(pl), float(ps), float(mn), float(um), float(pla), float(psa), float(mna)]


def plantilla_matriz(aseg: str) -> pd.DataFrame:
    return pd.DataFrame([_fila(aseg, p, 1, mn=0.0) for p in PELIGROS_INDEX], columns=COLS_MATRIZ)


def cotizaciones_ejemplo(tc: float = 26.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carga dos cotizaciones ficticias de demostración (escala porcentual 0-100)."""
    del tc
    inc, exp, ag1, ag2, ele, sis, hur, inu, mal = PELIGROS_INDEX
    A, B = "Aseguradora A (Cobertura Amplia)", "Aseguradora B (Cobertura Básica)"
    filas = [
        *(_fila(A, p, 1, pl=5.0, mn=500.0) for p in (inc, exp, ag1, ag2, ele, mal)),
        *(_fila(A, p, 1, ps=2.0, mn=500.0) for p in (sis, hur)),
        _fila(A, inu, 1, pl=2.0, mn=400.0, um=35000.0, psa=2.0, mna=500.0),
        *(_fila(B, p, 1, mn=400.0) for p in (inc, exp, ag1, mal)),
        *(_fila(B, p, 0) for p in (ag2, ele)),
        *(_fila(B, p, 1, ps=2.0, mn=400.0) for p in (sis, hur, inu)),
    ]
    polizas = pd.DataFrame(
        [[A, 680.0, 815.0, 250000.0, 50000.0, True, False, False, 5, 5], [B, 540.0, 650.0, 250000.0, 25000.0, True, False, False, 5, 5]],
        columns=COLS_POLIZAS,
    )
    return polizas, pd.DataFrame(filas, columns=COLS_MATRIZ)


def exportar_expediente(perfil: dict, polizas: pd.DataFrame, matriz: pd.DataFrame, priors: pd.DataFrame, bloquear_priors: bool) -> str:
    return json.dumps({
        "version": 4.0, "perfil": perfil, "polizas": polizas.to_dict(orient="records"),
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

    matriz = pd.DataFrame(data.get("matriz", []))
    if not matriz.empty:
        for col in PCT_COLS:
            matriz[col] = pd.to_numeric(matriz.get(col, 0.0), errors="coerce").fillna(0.0)
        if ver < 3.4 and 0 < matriz[PCT_COLS].max().max() <= 1.0:
            matriz[PCT_COLS] *= 100.0
        matriz["cubre"] = matriz["cubre"].astype(bool)

    priors_df = pd.DataFrame(data.get("priors", []))
    priors_df = priors_df.set_index("peligro") if "peligro" in priors_df.columns else calibrar_perfil(perfil)
    return {
        "perfil": perfil, "polizas": pd.DataFrame(data.get("polizas", [])),
        "matriz": matriz, "priors": priors_df, "bloquear_priors": bool(data.get("bloquear_priors", False)),
    }
