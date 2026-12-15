"""Gestión de session_state, saneamiento de tablas, formato USD/HNL y caché."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from riesgo.core import (
    COLS_MATRIZ, COLS_POLIZAS, calibrar_perfil, con_incertidumbre,
    cotizaciones_ejemplo, importar_expediente, perfil_defecto, plantilla_matriz, simular,
)

CARPETA_EXP = Path(__file__).resolve().parents[2] / "expedientes"
NUM_COLS_MATRIZ = ["pct_perdida", "pct_suma", "minimo", "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba"]


def slug(texto: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in texto.lower()).strip("_") or "cliente"


def listar_expedientes_locales() -> list[str]:
    return sorted(f.name for f in CARPETA_EXP.iterdir() if f.suffix == ".json") if CARPETA_EXP.is_dir() else []


def sanear_matriz(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame) -> pd.DataFrame:
    """Sincroniza filas de deducibles con las pólizas activas manteniendo tipos consistentes."""
    if polizas_df is None or polizas_df.empty:
        return pd.DataFrame(columns=COLS_MATRIZ)
    activas = [str(a).strip() for a in polizas_df["aseguradora"].dropna().unique() if str(a).strip()]
    if not activas:
        return pd.DataFrame(columns=COLS_MATRIZ)

    mat = matriz_df.copy() if (matriz_df is not None and not matriz_df.empty) else pd.DataFrame(columns=COLS_MATRIZ)
    for col in COLS_MATRIZ:
        if col not in mat.columns:
            mat[col] = True if col == "cubre" else ("" if col in ("aseguradora", "peligro") else 0.0)

    mat["aseguradora"] = mat["aseguradora"].astype(str).str.strip()
    mat = mat[mat["aseguradora"].isin(activas)].drop_duplicates(subset=["aseguradora", "peligro"], keep="last")
    existentes = set(mat["aseguradora"].unique())
    res = pd.concat([mat, *(plantilla_matriz(a) for a in activas if a not in existentes)], ignore_index=True)[COLS_MATRIZ]
    res["cubre"] = res["cubre"].astype(bool)
    for c in NUM_COLS_MATRIZ:
        res[c] = pd.to_numeric(res[c], errors="coerce").fillna(0.0).astype(float)
    return res


def fijar_tablas(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame) -> None:
    ss = st.session_state
    pol_clean, mat_clean = polizas_df.copy(), sanear_matriz(polizas_df, matriz_df)
    ss.polizas_base, ss.matriz_base = pol_clean, mat_clean
    ss.polizas_actual, ss.matriz_actual = pol_clean.copy(), mat_clean.copy()
    ss.grid_ver = ss.get("grid_ver", 0) + 1


def reset() -> None:
    ss = st.session_state
    ss.perfil = perfil_defecto()
    fijar_tablas(*cotizaciones_ejemplo(ss.perfil["tc"]))
    ss.priors, ss.bloquear_priors = calibrar_perfil(ss.perfil), False


def nuevo_cliente() -> None:
    ss = st.session_state
    ss.perfil = {**perfil_defecto(), "cliente": "Cliente Confidencial", "val_edificio": 0.0}
    fijar_tablas(pd.DataFrame(columns=COLS_POLIZAS), pd.DataFrame(columns=COLS_MATRIZ))
    ss.priors, ss.bloquear_priors = calibrar_perfil(ss.perfil), False


def anonimizar_activo() -> None:
    ss = st.session_state
    ss.perfil["cliente"] = "Cliente Confidencial #001"
    pol = ss.get("polizas_actual", ss.polizas_base).copy()
    mat = ss.get("matriz_actual", ss.matriz_base).copy()
    if not pol.empty:
        mapeo = {orig: f"Aseguradora {i + 1}" for i, orig in enumerate(pol["aseguradora"].dropna().unique())}
        pol["aseguradora"] = pol["aseguradora"].map(lambda x: mapeo.get(x, x))
        if not mat.empty:
            mat["aseguradora"] = mat["aseguradora"].map(lambda x: mapeo.get(x, x))
        fijar_tablas(pol, mat)


def aplicar_expediente(raw: str) -> None:
    ss = st.session_state
    cargado = importar_expediente(raw)
    ss.perfil = cargado["perfil"]
    fijar_tablas(cargado["polizas"], cargado["matriz"])
    ss.priors, ss.bloquear_priors = cargado["priors"], cargado["bloquear_priors"]


def inicializar_estado() -> None:
    if "polizas_base" not in st.session_state:
        reset()


def moneda_cfg(perfil: dict | None = None) -> tuple[str, float, str]:
    p = perfil if perfil is not None else st.session_state.perfil
    return ("HNL", float(p.get("tc", 26.0)), "L ") if p.get("moneda") == "HNL" else ("USD", 1.0, "$")


def fmt(usd: float) -> str:
    _, fac, pref = moneda_cfg()
    return f"{pref}{usd * fac:,.0f}"


def fmt2(usd: float) -> str:
    _, fac, pref = moneda_cfg()
    return f"{pref}{usd * fac:,.2f}"


@st.cache_data(show_spinner="Ejecutando simulación Monte Carlo...")
def simular_cached(valor: float, priors_df: pd.DataFrame, sims: int, seed: int) -> pd.DataFrame:
    return simular(valor, priors_df, anios=sims, seed=seed)


@st.cache_data(show_spinner="Calculando incertidumbre de parámetros...")
def incertidumbre_cached(
    valor: float, rangos: pd.DataFrame, polizas: pd.DataFrame, matriz: pd.DataFrame,
    draws: int, aversion: float, horizonte: int, perfil_items: tuple, prots_items: tuple,
) -> pd.DataFrame:
    perfil = {**dict(perfil_items), "protecciones": dict(prots_items)}
    return con_incertidumbre(valor, rangos, polizas, matriz, draws, 2000, aversion, horizonte, perfil=perfil)
