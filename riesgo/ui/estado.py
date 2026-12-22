"""Gestión de session_state, saneamiento de tablas, formato USD/HNL y caché."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from riesgo.core import (
    COLS_MATRIZ, COLS_POLIZAS, calibrar_perfil, con_incertidumbre,
    cotizaciones_ejemplo, importar_expediente, normalizar_moneda,
    perfil_defecto, plantilla_matriz, prefijo_moneda, simular,
)

CARPETA_EXP = Path(__file__).resolve().parents[2] / "expedientes"
NUM_COLS_MATRIZ = ["pct_perdida", "pct_suma", "minimo", "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba"]


def slug(texto: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in texto.lower()).strip("_") or "cliente"


def listar_expedientes_locales() -> list[str]:
    return sorted(f.name for f in CARPETA_EXP.iterdir() if f.suffix == ".json") if CARPETA_EXP.is_dir() else []


def _polizas_vacia() -> pd.DataFrame:
    return pd.DataFrame({
        "aseguradora": pd.Series(dtype="object"),
        "moneda": pd.Series(dtype="object"),
        "prima_neta": pd.Series(dtype="float64"),
        "prima_total": pd.Series(dtype="float64"),
        "suma_asegurada": pd.Series(dtype="float64"),
        "rc_limite": pd.Series(dtype="float64"),
        "cubre_edificio": pd.Series(dtype="bool"),
        "cubre_contenidos": pd.Series(dtype="bool"),
        "cubre_lucro": pd.Series(dtype="bool"),
        "solidez": pd.Series(dtype="int64"),
        "servicio": pd.Series(dtype="int64"),
    })[COLS_POLIZAS]


def _matriz_vacia() -> pd.DataFrame:
    return pd.DataFrame({
        "aseguradora": pd.Series(dtype="object"),
        "moneda": pd.Series(dtype="object"),
        "peligro": pd.Series(dtype="object"),
        "cubre": pd.Series(dtype="bool"),
        **{c: pd.Series(dtype="float64") for c in NUM_COLS_MATRIZ},
    })[COLS_MATRIZ]


def sanear_polizas(polizas_df: pd.DataFrame, moneda_defecto: str = "USD") -> pd.DataFrame:
    """Asegura columnas completas, tipos numéricos estrictos y moneda válida (USD/HNL)."""
    mon_def = normalizar_moneda(moneda_defecto)
    if polizas_df is None or polizas_df.empty:
        return _polizas_vacia()
    pol = polizas_df.copy()
    for col in COLS_POLIZAS:
        if col not in pol.columns:
            if col == "moneda":
                pol[col] = mon_def
            elif col == "cubre_edificio":
                pol[col] = True
            elif col in ("cubre_contenidos", "cubre_lucro"):
                pol[col] = False
            elif col in ("solidez", "servicio"):
                pol[col] = 5
            elif col == "aseguradora":
                pol[col] = ""
            else:
                pol[col] = 0.0

    pol["aseguradora"] = pol["aseguradora"].fillna("").astype(str).str.strip()
    pol["moneda"] = pol["moneda"].map(lambda x: normalizar_moneda(x, mon_def)).astype(str)
    for c in ("prima_neta", "prima_total", "suma_asegurada", "rc_limite"):
        pol[c] = pd.to_numeric(pol[c], errors="coerce").fillna(0.0).astype("float64")
    for c in ("solidez", "servicio"):
        pol[c] = pd.to_numeric(pol[c], errors="coerce").fillna(5).astype("int64")
    pol["cubre_edificio"] = pol["cubre_edificio"].fillna(True).astype(bool)
    pol["cubre_contenidos"] = pol["cubre_contenidos"].fillna(False).astype(bool)
    pol["cubre_lucro"] = pol["cubre_lucro"].fillna(False).astype(bool)
    return pol[COLS_POLIZAS]


def sanear_matriz(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame) -> pd.DataFrame:
    """Sincroniza filas de deducibles y moneda con las pólizas activas manteniendo tipos consistentes."""
    if polizas_df is None or polizas_df.empty:
        return _matriz_vacia()
    pol = sanear_polizas(polizas_df)
    pol_validas = pol[pol["aseguradora"].astype(str).str.strip().ne("")]
    activas = [str(a).strip() for a in pol_validas["aseguradora"].unique() if str(a).strip()]
    if not activas:
        return _matriz_vacia()

    mapa_mon = dict(zip(pol_validas["aseguradora"].astype(str).str.strip(), pol_validas["moneda"]))
    mat = matriz_df.copy() if (matriz_df is not None and not matriz_df.empty) else _matriz_vacia()
    for col in COLS_MATRIZ:
        if col not in mat.columns:
            mat[col] = True if col == "cubre" else ("USD" if col == "moneda" else ("" if col in ("aseguradora", "peligro") else 0.0))

    mat["aseguradora"] = mat["aseguradora"].astype(str).str.strip()
    mat = mat[mat["aseguradora"].isin(activas)].drop_duplicates(subset=["aseguradora", "peligro"], keep="last")
    existentes = set(mat["aseguradora"].unique())
    res = pd.concat([mat, *(plantilla_matriz(a, mapa_mon.get(a, "USD")) for a in activas if a not in existentes)], ignore_index=True)[COLS_MATRIZ]
    res["moneda"] = res["aseguradora"].map(lambda a: mapa_mon.get(a, "USD"))
    res["cubre"] = res["cubre"].fillna(True).astype(bool)
    for c in NUM_COLS_MATRIZ:
        res[c] = pd.to_numeric(res[c], errors="coerce").fillna(0.0).astype("float64")
    return res


def fijar_tablas(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame) -> None:
    ss = st.session_state
    mon_def = ss.perfil.get("moneda", "USD") if "perfil" in ss else "USD"
    pol_clean = sanear_polizas(polizas_df, moneda_defecto=mon_def)
    mat_clean = sanear_matriz(pol_clean, matriz_df)
    ss.polizas_base, ss.matriz_base = pol_clean, mat_clean
    ss.polizas_actual, ss.matriz_actual = pol_clean.copy(), mat_clean.copy()
    ss.grid_ver = ss.get("grid_ver", 0) + 1


def limpiar_widgets_perfil() -> None:
    ss = st.session_state
    for k in list(ss.keys()):
        if k.startswith(("prot_", "val_")) or k == "perfil_moneda_sel":
            ss.pop(k, None)


def reset() -> None:
    ss = st.session_state
    limpiar_widgets_perfil()
    ss.perfil = perfil_defecto()
    fijar_tablas(*cotizaciones_ejemplo(ss.perfil["tc"], moneda=ss.perfil["moneda"]))
    ss.priors, ss.bloquear_priors = calibrar_perfil(ss.perfil), False


def nuevo_cliente() -> None:
    ss = st.session_state
    limpiar_widgets_perfil()
    mon_actual = ss.perfil.get("moneda", "USD") if "perfil" in ss else "USD"
    ss.perfil = {**perfil_defecto(), "cliente": "Cliente Confidencial", "moneda": mon_actual, "val_edificio": 0.0}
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
    limpiar_widgets_perfil()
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


def fmt2_nativo(monto: float, moneda: str) -> str:
    return f"{prefijo_moneda(moneda)}{float(monto):,.2f}"


@st.cache_data(show_spinner="Ejecutando simulación Monte Carlo...")
def simular_cached(valor: float, priors_df: pd.DataFrame, sims: int, seed: int) -> pd.DataFrame:
    return simular(valor, priors_df, anios=sims, seed=seed)


@st.cache_data(show_spinner="Calculando incertidumbre de parámetros...")
def incertidumbre_cached(
    valor: float, rangos: pd.DataFrame, polizas: pd.DataFrame, matriz: pd.DataFrame,
    draws: int, aversion: float, horizonte: int, perfil_json: str,
) -> pd.DataFrame:
    perfil = json.loads(perfil_json)
    return con_incertidumbre(valor, rangos, polizas, matriz, draws, 2000, aversion, horizonte, perfil=perfil)
