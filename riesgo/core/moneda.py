"""Conversión y normalización multimoneda (HNL / USD) sin perder montos nativos."""

from __future__ import annotations

import pandas as pd

MONEDAS_VALIDAS = ("USD", "HNL")
COLS_PATRIMONIO = ("val_edificio", "val_inventario", "val_mobiliario", "val_lucro")
COLS_DINERO_POLIZA = ("prima_neta", "prima_total", "suma_asegurada", "rc_limite")
COLS_DINERO_MATRIZ = ("minimo", "umbral_perdida", "minimo_arriba")


def normalizar_moneda(moneda: str | None, default: str = "USD") -> str:
    val = str(moneda or "").strip().upper()
    if val in ("HNL", "L", "L.", "LPS", "LPS.", "LEMPIRA", "LEMPIRAS"):
        return "HNL"
    if val in ("USD", "$", "US$", "DOLAR", "DOLARES", "DÓLAR", "DÓLARES"):
        return "USD"
    return default if default in MONEDAS_VALIDAS else "USD"


def prefijo_moneda(moneda: str) -> str:
    return "L " if normalizar_moneda(moneda) == "HNL" else "$"


def a_usd(monto: float, moneda: str, tc: float) -> float:
    return float(monto) / max(float(tc), 1e-6) if normalizar_moneda(moneda) == "HNL" else float(monto)


def desde_usd(monto_usd: float, moneda: str, tc: float) -> float:
    return float(monto_usd) * float(tc) if normalizar_moneda(moneda) == "HNL" else float(monto_usd)


def convertir_monto(monto: float, origen: str, destino: str, tc: float) -> float:
    o, d = normalizar_moneda(origen), normalizar_moneda(destino)
    if o == d:
        return float(monto)
    return desde_usd(a_usd(monto, o, tc), d, tc)


def perfil_a_usd(perfil: dict) -> dict:
    """Devuelve copia del perfil con sus montos patrimoniales normalizados a USD base."""
    out = dict(perfil)
    mon = normalizar_moneda(out.get("moneda", "USD"))
    tc = max(float(out.get("tc", 26.0) or 26.0), 1e-6)
    if mon == "HNL":
        for k in COLS_PATRIMONIO:
            out[k] = float(out.get(k, 0.0) or 0.0) / tc
    return out


def polizas_y_matriz_a_usd(
    polizas: pd.DataFrame, matriz: pd.DataFrame, tc: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Normaliza a USD base únicamente las pólizas y filas de matriz cuya moneda sea HNL."""
    tc_val = max(float(tc or 26.0), 1e-6)
    pol = polizas.copy()
    mat = matriz.copy()

    if pol.empty:
        return pol, mat

    pol["aseguradora"] = pol["aseguradora"].astype(str).str.strip()
    if "moneda" not in pol.columns:
        pol["moneda"] = "USD"
    pol["moneda"] = pol["moneda"].map(lambda x: normalizar_moneda(x, "USD"))

    mapa_mon = dict(zip(pol["aseguradora"], pol["moneda"]))
    es_hnl_pol = pol["moneda"] == "HNL"
    if es_hnl_pol.any():
        for col in COLS_DINERO_POLIZA:
            if col in pol.columns:
                pol[col] = pd.to_numeric(pol[col], errors="coerce").fillna(0.0).astype(float)
                pol.loc[es_hnl_pol, col] = pol.loc[es_hnl_pol, col] / tc_val

    if not mat.empty:
        mat["aseguradora"] = mat["aseguradora"].astype(str).str.strip()
        mon_mat = mat["aseguradora"].map(lambda a: mapa_mon.get(a, "USD"))
        es_hnl_mat = mon_mat == "HNL"
        if es_hnl_mat.any():
            for col in COLS_DINERO_MATRIZ:
                if col in mat.columns:
                    mat[col] = pd.to_numeric(mat[col], errors="coerce").fillna(0.0).astype(float)
                    mat.loc[es_hnl_mat, col] = mat.loc[es_hnl_mat, col] / tc_val

    return pol, mat
