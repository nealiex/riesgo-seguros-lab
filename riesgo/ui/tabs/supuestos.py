"""Pestaña 6 · Supuestos actuariales técnicos (rangos de frecuencia y severidad)."""

from __future__ import annotations

import streamlit as st

from riesgo.core import calibrar_perfil


def render_tab_supuestos() -> None:
    ss = st.session_state
    st.subheader("Rangos por peligro: mínimo, más probable y máximo")
    c1, c2 = st.columns([2, 1])
    ss.bloquear_priors = c1.checkbox(
        "🔒 Bloquear ajustes manuales (evita que la Pestaña 1 sobrescriba esta tabla)",
        value=ss.bloquear_priors,
    )
    if c2.button("🔄 Recalcular desde Perfil (Pestaña 1)", width="stretch"):
        ss.bloquear_priors = False
        ss.priors = calibrar_perfil(ss.perfil)
        st.rerun()

    st.caption(
        "Los valores actuales se generan automáticamente desde el Perfil del Cliente (Pestaña 1). "
        "Si editas cualquier celda manualmente, se activará el bloqueo para proteger tu ajuste."
    )
    ed_pri = st.data_editor(ss.priors, width="stretch", key="ed_pri")
    if not ed_pri.equals(ss.priors):
        ss.priors = ed_pri
        ss.bloquear_priors = True
        st.rerun()
