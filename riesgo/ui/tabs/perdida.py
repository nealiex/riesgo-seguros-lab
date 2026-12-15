"""Pestaña 3 · Pérdida bruta anual esperada del cliente."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from riesgo.core import tvar
from riesgo.ui.estado import fmt, fmt2, moneda_cfg


def render_tab_perdida(val_sim: float, ev: pd.DataFrame, bruto: np.ndarray, inc: pd.DataFrame, sims: int) -> None:
    cod, fac, _ = moneda_cfg()
    st.subheader(f"Pérdida bruta anual del cliente — Patrimonio expuesto: {fmt2(val_sim)}")
    c = st.columns(4)
    c[0].metric("Pérdida anual esperada (AAL)", fmt(float(bruto.mean())))
    c[1].metric("Año malo (p95)", fmt(float(np.quantile(bruto, 0.95))))
    c[2].metric("Año muy malo (p99)", fmt(float(np.quantile(bruto, 0.99))))
    c[3].metric("TVaR 99%", fmt(tvar(bruto, 0.99)))

    st.write(f"Probabilidad de al menos un siniestro en un año: **{(bruto > 0).mean():.1%}**")
    aal = inc.drop_duplicates("corrida")
    st.write(
        f"Con la incertidumbre de parámetros, la pérdida anual esperada va de **{fmt(float(aal['AAL'].quantile(0.1)))}** a "
        f"**{fmt(float(aal['AAL'].quantile(0.9)))}** (rango p10–p90, mediana {fmt(float(aal['AAL'].median()))})."
    )

    col_val = f"Pérdida esperada anual ({cod})"
    pp = ((ev.groupby("peligro")["perdida"].sum() / sims) * fac).rename(col_val).reset_index()
    st.plotly_chart(
        px.bar(pp, x=col_val, y="peligro", orientation="h", title="Contribución anual esperada por peligro"),
        width="stretch",
    )
