"""Pestaña 5 · Presentación al cliente, auditoría de coherencia y simulador puntual."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from riesgo.core import diagnosticar_coherencia, escenario, generar_resumen_cliente, perfil_a_usd
from riesgo.ui.estado import fmt, fmt2, moneda_cfg, slug


def render_tab_presentacion(
    polizas: pd.DataFrame, matriz: pd.DataFrame, ev: pd.DataFrame,
    res: pd.DataFrame, val_sim: float, sims: int, horizonte: int,
    perfil_usd: dict | None = None,
) -> None:
    ss = st.session_state
    p_usd = perfil_usd if perfil_usd is not None else perfil_a_usd(ss.perfil)
    cod, fac, pref = moneda_cfg()
    diag = diagnosticar_coherencia(p_usd, polizas, matriz, ev, res, sims, horizonte=horizonte, fmt_fn=fmt, fmt2_fn=fmt2)
    texto_cliente = generar_resumen_cliente(p_usd, res, diag, fmt, fmt2)
    nombre_slug = slug(p_usd["cliente"])

    st.subheader(f"1 · ¿Por qué asegurar tu negocio y qué beneficios incluye cada póliza? — {diag['cliente']}")
    costos_dia = [a["costo_diario"] for a in diag["auditoria_polizas"]]
    st.info(
        f"🛡️ **Tu Escudo Patrimonial:** Proteges **{fmt2(diag['val_total'])}**. "
        f"Sin seguro, un evento severo puede golpear tu capital por **{fmt(diag['golpe_p99'])}** o más de una sola vez. "
        f"Con la póliza adecuada transfieres ese impacto por **{fmt2(min(costos_dia))} a {fmt2(max(costos_dia))} al día**."
    )

    for col, ben in zip(st.columns(len(diag["beneficios_por_poliza"])), diag["beneficios_por_poliza"]):
        with col, st.container(border=True):
            st.markdown(f"#### ✅ Beneficios en {ben['aseguradora']}")
            for item in ben["beneficios"]:
                st.markdown(f"- {item}")
            if ben["excluidos"]:
                st.caption(f"⚠️ **No incluido en esta oferta:** {', '.join(ben['excluidos'])}")

    st.divider()
    st.subheader("2 · Efectos prácticos en la vida real (ejemplos con tus propios montos)")
    st.caption(f"Comparación ante un **evento moderado de {fmt(diag['dano_moderado'])}** y un **evento severo de {fmt(diag['dano_severo'])}**.")
    for exp in diag["explicaciones_practicas"]:
        with st.container(border=True):
            st.markdown(f"**{exp['peligro']}**")
            st.write(exp["texto"])

    if diag["tabla_efectos"]:
        with st.expander("📊 Ver tabla detallada de punto de disparo y pagos por escenario", expanded=True):
            df_ef = pd.DataFrame(diag["tabla_efectos"])
            col_mod, col_sev = f"Aseguradora paga (daño {fmt(diag['dano_moderado'])})", f"Aseguradora paga (daño {fmt(diag['dano_severo'])})"
            df_ef["Estado"] = np.where(df_ef["cubierto"], "✅ Cubierto", "❌ Excluido")
            df_ef["Empieza a pagar desde"] = [fmt2(x) if (c and x is not None) else "No aplica" for c, x in zip(df_ef["cubierto"], df_ef["punto_disparo"])]
            df_ef[col_mod], df_ef[col_sev], df_ef["Función en la práctica"] = df_ef["paga_moderado"].map(fmt), df_ef["paga_severo"].map(fmt), df_ef["rol_practico"]
            st.dataframe(df_ef[["peligro", "aseguradora", "Estado", "Empieza a pagar desde", col_mod, col_sev, "Función en la práctica"]], width="stretch", hide_index=True)

    st.divider()
    st.subheader("3 · Carta / Resumen ejecutivo listo para enviar al cliente")
    st.caption("Verifica antes de enviar que no contenga datos confidenciales no autorizados.")
    with st.container(border=True):
        st.text_area("Propuesta lista para compartir (editable antes de copiar)", texto_cliente, height=320)
        st.download_button("⬇️ Descargar propuesta para el cliente (.txt)", data=texto_cliente, file_name=f"propuesta_cliente_{nombre_slug}.txt", mime="text/plain")

    st.divider()
    st.subheader("4 · Auditoría técnica de coherencia y alertas de suscripción")
    if not diag["alertas"]:
        st.success("✅ No se detectaron incoherencias de suma asegurada, exclusiones críticas ni brechas patrimoniales.")
    else:
        for al in diag["alertas"]:
            msg = f"**[{al['aseguradora']}] {al['titulo']}** — {al['detalle']}"
            ({"critica": st.error, "advertencia": st.warning}.get(al["severidad"], st.info))(f"{'🔴' if al['severidad'] == 'critica' else '🟡' if al['severidad'] == 'advertencia' else '🔵'} {msg}")

    st.markdown("#### Indicadores anualizados por aseguradora")
    for col, aud in zip(st.columns(len(diag["auditoria_polizas"])), diag["auditoria_polizas"]):
        with col, st.container(border=True):
            st.markdown(f"**{aud['aseguradora']}**")
            st.metric("Suma vs. Valor Real Cubierto", f"{aud['pct_cobertura_infra']:.1f}%")
            ret_anual = sum(aud[k] for k in ("deducible_anual", "costo_exclusiones_anual", "costo_bienes_no_cub_anual", "penalizacion_infra_anual", "exceso_anual"))
            st.metric("Retención anual esperada", fmt2(ret_anual))
            st.metric("Ratio Recup. / Prima Neta", f"{aud['loss_ratio_implicito']:.0f}%")
            st.caption(f"Eventos absorbidos por deducible: {aud['pct_absorbido_global']:.0f}% · Límite RC: {fmt(aud['rc_limite'])}")

    st.divider()
    st.subheader(f"5 · Simulador interactivo de siniestro puntual ({cod})")
    pel = st.selectbox("Peligro del siniestro", list(ss.priors.index))
    dano = st.slider("Daño sobre el patrimonio total (%)", 1, 100, 10)
    perdida = val_sim * dano / 100.0
    st.write(f"Pérdida bruta simulada: **{fmt2(perdida)}**")

    filas = []
    for _, p in polizas.iterrows():
        esc = escenario(matriz[matriz["aseguradora"] == p["aseguradora"]], p["suma_asegurada"], pel, perdida, perfil=p_usd, row_poliza=p)
        filas.append({
            "aseguradora": p["aseguradora"], "¿Cubierto?": "Sí" if esc["cubre"] else "NO",
            "Paga la aseguradora": esc["pagado"] * fac, "Deducible": esc["deducible"] * fac,
            "Castigo infraseguro": esc["infraseguro"] * fac, "Bienes no cubiertos": esc["no_cubierto_bienes"] * fac,
            "Total queda al cliente": esc["retenido"] * fac,
        })
    cols_num = ["Paga la aseguradora", "Deducible", "Castigo infraseguro", "Bienes no cubiertos", "Total queda al cliente"]
    st.dataframe(pd.DataFrame(filas).style.format({c: f"{pref}{{:,.0f}}" for c in cols_num}), width="stretch", hide_index=True)
