"""Punto de entrada Streamlit — Simulador Actuarial de Riesgo Patrimonial (Honduras)."""

from __future__ import annotations

import json

import numpy as np
import streamlit as st

from riesgo import __version__
from riesgo.core import (
    comparar, perfil_a_usd, polizas_y_matriz_a_usd, priors_puntuales,
    resumen_incertidumbre, topsis, valor_total_patrimonio,
)
from riesgo.ui.estado import incertidumbre_cached, inicializar_estado, simular_cached
from riesgo.ui.sidebar import render_sidebar
from riesgo.ui.tabs import (
    render_tab_comparacion, render_tab_cotizaciones, render_tab_perdida,
    render_tab_perfil, render_tab_presentacion, render_tab_supuestos,
)

st.set_page_config(page_title="Riesgo Incendio · Decisión de aseguramiento", layout="wide")
inicializar_estado()
ss = st.session_state

st.title(f"Todo Riesgo Incendio — Decisión de aseguramiento (v{__version__})")
st.caption(f"Cliente activo: **{ss.perfil['cliente']}** · Procesamiento en memoria de sesión (sin almacenamiento persistente en servidor).")

cfg = render_sidebar()
t1, t2, t3, t4, t5, t6 = st.tabs([
    "1 · Perfil del Cliente", "2 · Cotizaciones", "3 · Pérdida esperada",
    "4 · Comparación", "5 · Presentación Cliente y Coherencia", "6 · Supuestos técnicos",
])

with t1:
    render_tab_perfil()
with t2:
    render_tab_cotizaciones()
with t6:
    render_tab_supuestos()

polizas = ss.polizas_actual.dropna(subset=["aseguradora"]).copy()
polizas = polizas[polizas["aseguradora"].astype(str).str.strip() != ""]
matriz_activa = ss.matriz_actual.copy()

if polizas.empty:
    for tab, msg in (
        (t3, "Agrega al menos una cotización en la Pestaña 2 para ejecutar la simulación."),
        (t4, "Agrega al menos una cotización en la Pestaña 2 para ver la comparación."),
        (t5, "Agrega al menos una cotización en la Pestaña 2 para generar la presentación y el diagnóstico."),
    ):
        with tab:
            st.info(msg)
    st.stop()

matriz_activa["cubre"] = matriz_activa["cubre"].astype(bool)
tc = float(ss.perfil.get("tc", 26.0))
perfil_usd = perfil_a_usd(ss.perfil)
polizas_usd, matriz_usd = polizas_y_matriz_a_usd(polizas, matriz_activa, tc)

val_sim = max(valor_total_patrimonio(perfil_usd), 1.0)
ev = simular_cached(val_sim, priors_puntuales(ss.priors), cfg.sims, cfg.seed)
inc = incertidumbre_cached(val_sim, ss.priors, polizas_usd, matriz_usd, cfg.draws, cfg.aversion, cfg.horizonte, json.dumps(perfil_usd, sort_keys=True))
costos, resumen = resumen_incertidumbre(inc)
bruto = np.bincount(ev["anio"].values, weights=ev["perdida"].values, minlength=cfg.sims)

res, por_peligro = comparar(ev, polizas_usd, matriz_usd, cfg.sims, cfg.aversion, cfg.horizonte, perfil=perfil_usd)
res["Puntaje multicriterio"] = topsis(res, cfg.pesos_topsis) if len(res) > 1 else 1.0

with t3:
    render_tab_perdida(val_sim, ev, bruto, inc, cfg.sims)
with t4:
    render_tab_comparacion(res, por_peligro, costos, resumen, cfg.horizonte)
with t5:
    render_tab_presentacion(polizas_usd, matriz_usd, ev, res, val_sim, cfg.sims, cfg.horizonte, perfil_usd=perfil_usd)