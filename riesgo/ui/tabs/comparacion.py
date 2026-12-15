"""Pestaña 4 · Comparación de cotizaciones, robustez y retención por peligro."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from riesgo.ui.estado import moneda_cfg

COMPONENTES_COSTO = [
    "Prima", "Deducible", "No cubierto (peligros excluidos)", "No cubierto (bienes sin cobertura)",
    "Penalización por infraseguro", "Exceso sobre suma asegurada", "Costo de cola",
]


def render_tab_comparacion(res: pd.DataFrame, por_peligro: pd.DataFrame, costos: pd.DataFrame, resumen: pd.DataFrame, horizonte: int) -> None:
    cod, fac, pref = moneda_cfg()
    st.subheader(f"Costo total esperado a {horizonte} año(s) de contrato ({cod})")

    res_vis = res.copy()
    cols_dinero = [*COMPONENTES_COSTO, "Retención esperada", "Costo total esperado", "TVaR95 retenido"]
    res_vis[cols_dinero] = res_vis[cols_dinero] * fac

    long = res_vis.melt(id_vars="aseguradora", value_vars=COMPONENTES_COSTO, var_name="Componente", value_name=cod)
    st.plotly_chart(px.bar(long, x="aseguradora", y=cod, color="Componente"), width="stretch")

    tabla = res_vis.set_index("aseguradora")[["Prima", "Retención esperada", "Costo de cola", "Costo total esperado", "TVaR95 retenido", "Puntaje multicriterio"]]
    st.dataframe(tabla.style.format(f"{pref}{{:,.2f}}", subset=tabla.columns[:-1]).format("{:.2f}", subset=["Puntaje multicriterio"]), width="stretch")
    st.info(
        f"Menor costo total esperado: **{res.loc[res['Costo total esperado'].idxmin(), 'aseguradora']}**. "
        f"Mejor puntaje multicriterio con tus pesos: **{res.loc[res['Puntaje multicriterio'].idxmax(), 'aseguradora']}**."
    )

    st.subheader(f"¿Qué tan sólida es esta comparación? ({cod})")
    rs = resumen.rename(columns={"p10": "Costo p10", "mediana": "Costo mediana", "p90": "Costo p90"}).copy()
    rs[["Costo p10", "Costo mediana", "Costo p90"]] *= fac
    st.dataframe(
        rs.style.format({"Costo p10": f"{pref}{{:,.0f}}", "Costo mediana": f"{pref}{{:,.0f}}", "Costo p90": f"{pref}{{:,.0f}}", "Prob. de ser la más barata": "{:.0%}"}),
        width="stretch",
    )

    col_box = f"Costo total ({cod})"
    lb = (costos * fac).reset_index().melt(id_vars="corrida", var_name="aseguradora", value_name=col_box)
    st.plotly_chart(px.box(lb, x="aseguradora", y=col_box, points=False), width="stretch")

    top, pmax = rs["Prob. de ser la más barata"].idxmax(), float(rs["Prob. de ser la más barata"].max())
    if pmax >= 0.8:
        st.success(f"{top} resulta la más barata en {pmax:.0%} de las combinaciones de supuestos: ventaja robusta en costo bajo el perfil actual.")
    elif pmax >= 0.6:
        st.warning(f"{top} resulta la más barata en {pmax:.0%} de las combinaciones: ventaja moderada, sensible a los supuestos.")
    else:
        st.error("Ninguna opción es claramente la más barata: conviene decidir por amplitud de cobertura, RC y calidad de servicio.")

    st.subheader(f"Retención esperada por peligro — lo que asume el cliente ({cod})")
    st.dataframe((por_peligro * fac).style.format(f"{pref}{{:,.2f}}"), width="stretch")
