"""Pestaña 2 · Carga de cotizaciones PDF y edición de condiciones y deducibles (USD / HNL)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from riesgo.core import (
    COLS_PATRIMONIO, GIROS, a_usd, calibrar_perfil, convertir_monto,
    normalizar_moneda, plantilla_matriz,
)
from riesgo.pdf import extraer_campos, extraer_con_llm, leer_pdf
from riesgo.ui.estado import fijar_tablas, fmt2_nativo, limpiar_widgets_perfil


def _render_carga_pdf() -> None:
    ss = st.session_state
    st.subheader("Cargar cotizaciones en PDF")
    st.caption(
        "Los archivos PDF se leen únicamente en memoria temporal y conservan su moneda original (**HNL** o **USD**) "
        "sin convertirla automáticamente."
    )
    up = st.file_uploader("Sube una o más cotizaciones en PDF", type="pdf", accept_multiple_files=True)
    usar_llm = st.checkbox("Usar LLM local (Ollama en localhost) para extraer deducibles — opcional")
    modelo = st.text_input("Modelo de Ollama", "qwen2.5:7b") if usar_llm else None

    for f in up or []:
        texto_pdf = leer_pdf(f)
        c = extraer_campos(texto_pdf, tc=ss.perfil["tc"])
        with st.expander(f"{f.name} ({c['moneda_detectada']})", expanded=True):
            st.json({k: v for k, v in c.items() if k not in ("lineas_deducible", "asegurado")})
            st.write("Líneas con deducibles detectadas:", c["lineas_deducible"])

            col_a, col_m, col_b = st.columns([1.8, 0.8, 1.4])
            nombre = col_a.text_input("Nombre de la aseguradora", c["aseguradora"] or f"Aseguradora ({f.name})", key=f"n_{f.name}").strip()
            mon_pdf = col_m.selectbox(
                "Moneda cotización",
                ["HNL", "USD"],
                index=0 if c["moneda"] == "HNL" else 1,
                key=f"m_{f.name}",
            )

            if col_a.button("➕ Añadir / actualizar cotización en comparador", key=f"b_{f.name}"):
                mat = plantilla_matriz(nombre, moneda=mon_pdf)
                if usar_llm and modelo:
                    ded = extraer_con_llm(texto_pdf, modelo, moneda=mon_pdf)
                    if ded:
                        for d in ded:
                            ix = mat.index[mat["peligro"] == d.get("peligro")]
                            if len(ix):
                                mat.loc[ix, ["cubre", "pct_perdida", "pct_suma", "minimo"]] = [
                                    bool(d.get("cubre", 1)), float(d.get("pct_perdida", 0)),
                                    float(d.get("pct_suma", 0)), float(d.get("minimo", 0)),
                                ]
                    else:
                        st.warning("El LLM local no respondió; completa los deducibles manualmente abajo.")

                pol_act, mat_act = ss.get("polizas_actual", ss.polizas_base), ss.get("matriz_actual", ss.matriz_base)
                sa_fallback = convertir_monto(ss.perfil["val_edificio"], ss.perfil["moneda"], mon_pdf, ss.perfil["tc"])
                nueva_pol = pd.DataFrame([{
                    "aseguradora": nombre,
                    "moneda": mon_pdf,
                    "prima_neta": c["prima_neta"] or 0.0,
                    "prima_total": c["prima_total"] or 0.0,
                    "suma_asegurada": c["suma_asegurada"] or round(sa_fallback, 2),
                    "rc_limite": c["rc_limite"] or 0.0,
                    "cubre_edificio": True, "cubre_contenidos": False, "cubre_lucro": False, "solidez": 5, "servicio": 5,
                }])
                fijar_tablas(
                    pd.concat([pol_act[pol_act["aseguradora"] != nombre], nueva_pol], ignore_index=True),
                    pd.concat([mat_act[mat_act["aseguradora"] != nombre], mat], ignore_index=True),
                )
                st.rerun()

            if col_b.button("👤 Aplicar valores y giro al Perfil (sin nombre personal)", key=f"p_{f.name}"):
                mon_ant = ss.perfil.get("moneda", "USD")
                if mon_pdf != mon_ant:
                    for k in COLS_PATRIMONIO:
                        ss.perfil[k] = round(convertir_monto(float(ss.perfil.get(k, 0.0)), mon_ant, mon_pdf, float(ss.perfil["tc"])), 2)
                    ss.perfil["moneda"] = mon_pdf
                if c["suma_asegurada"]:
                    ss.perfil["val_edificio"] = float(c["suma_asegurada"])
                if c["giro_sugerido"] in GIROS:
                    ss.perfil["giro"] = c["giro_sugerido"]
                limpiar_widgets_perfil()
                if not ss.bloquear_priors:
                    ss.priors = calibrar_perfil(ss.perfil)
                st.rerun()


def render_tab_cotizaciones() -> None:
    ss = st.session_state
    _render_carga_pdf()

    st.divider()
    st.subheader("Condiciones generales y alcance de bienes por póliza (editable, USD o HNL)")
    st.caption(
        "Cada cotización puede ingresarse en **HNL** o **USD** seleccionando su columna **Moneda**. "
        "Si comparas ofertas en monedas distintas, se usa el tipo de cambio de la Pestaña 1 solo para compararlas en igualdad de condiciones."
    )
    monto_col = lambda label: st.column_config.NumberColumn(label, min_value=0.0, format="%,.2f")
    ed_pol = st.data_editor(
        ss.polizas_base, num_rows="dynamic", width="stretch", key=f"ed_pol_{ss.grid_ver}",
        column_config={
            "aseguradora": st.column_config.TextColumn("Aseguradora"),
            "moneda": st.column_config.SelectboxColumn("Moneda", options=["USD", "HNL"], default=ss.perfil.get("moneda", "USD"), required=True),
            "prima_neta": monto_col("Prima neta"),
            "prima_total": monto_col("Prima total"),
            "suma_asegurada": monto_col("Suma asegurada"),
            "rc_limite": monto_col("Límite RC"),
            "cubre_edificio": st.column_config.CheckboxColumn("Edificio"),
            "cubre_contenidos": st.column_config.CheckboxColumn("Inventario/Eq."),
            "cubre_lucro": st.column_config.CheckboxColumn("Lucro cesante"),
        },
    )
    st.caption("Marca qué partidas cubre cada cotización (Edificio, Inventario/Eq., Lucro cesante) para detectar brechas patrimoniales o infraseguro.")

    tc = float(ss.perfil.get("tc", 26.0))
    for _, rp in ed_pol.dropna(subset=["aseguradora"]).iterrows():
        mon_p = normalizar_moneda(rp.get("moneda"), ss.perfil.get("moneda", "USD"))
        rc_val, sa_val = float(rp.get("rc_limite", 0.0) or 0.0), float(rp.get("suma_asegurada", 0.0) or 0.0)
        if 0 < a_usd(rc_val, mon_p, tc) <= 1000 and a_usd(sa_val, mon_p, tc) > 50000:
            st.warning(
                f"⚠️ **{rp['aseguradora']}** tiene un límite de RC de **{fmt2_nativo(rc_val, mon_p)}**; "
                "verifica si el lector capturó un deducible mínimo por error."
            )

    st.subheader("Matriz de cobertura y deducibles por peligro (editable, en la moneda de cada póliza)")
    st.caption("Porcentajes en escala **0 a 100** (ej. `2.0` = 2%). Mínimos y umbrales se ingresan en la **moneda propia** de cada póliza (HNL o USD).")
    pct_col = lambda label: st.column_config.NumberColumn(label, min_value=0.0, max_value=100.0, step=0.5, format="%.2f%%")
    num_col = lambda label, step=50.0: st.column_config.NumberColumn(label, min_value=0.0, step=step, format="%,.2f")
    ed_mat = st.data_editor(
        ss.matriz_base, num_rows="fixed", width="stretch", key=f"ed_mat_{ss.grid_ver}", height=440,
        column_config={
            "aseguradora": st.column_config.TextColumn("Aseguradora", disabled=True),
            "moneda": st.column_config.TextColumn("Moneda", disabled=True),
            "peligro": st.column_config.TextColumn("Peligro", disabled=True),
            "cubre": st.column_config.CheckboxColumn("Cubre"),
            "pct_perdida": pct_col("% Pérdida"),
            "pct_suma": pct_col("% Suma Aseg."),
            "minimo": num_col("Mínimo"),
            "umbral_perdida": num_col("Umbral", 500.0),
            "pct_perdida_arriba": pct_col("% Pérd. > Umbral"),
            "pct_suma_arriba": pct_col("% Suma > Umbral"),
            "minimo_arriba": num_col("Mín. > Umbral"),
        },
    )

    def _firma_pol(df: pd.DataFrame) -> list[tuple[str, str]]:
        out = []
        for _, r in df.dropna(subset=["aseguradora"]).iterrows():
            n = str(r["aseguradora"]).strip()
            if n:
                out.append((n, normalizar_moneda(r.get("moneda"), ss.perfil.get("moneda", "USD"))))
        return out

    base_sig, curr_sig = _firma_pol(ss.polizas_base), _firma_pol(ed_pol)
    if base_sig != curr_sig:
        mat_sync = ed_mat.copy()
        base_names = [a for a, _ in base_sig]
        curr_names = [a for a, _ in curr_sig]
        removed = [x for x in base_names if x not in curr_names]
        added = [x for x in curr_names if x not in base_names]
        if len(removed) == 1 and len(added) == 1 and not mat_sync.empty:
            mat_sync.loc[mat_sync["aseguradora"] == removed[0], "aseguradora"] = added[0]
        fijar_tablas(ed_pol, mat_sync)
        st.rerun()

    ss.polizas_actual, ss.matriz_actual = ed_pol.copy(), ed_mat.copy()
    if not ed_mat.empty:
        for aseg, grp in ed_mat.groupby("aseguradora"):
            if grp[["pct_perdida", "pct_suma", "minimo"]].fillna(0).sum().sum() == 0:
                mon_g = str(grp["moneda"].iloc[0]) if "moneda" in grp.columns else "USD"
                st.warning(
                    f"⚠️ **{aseg}** tiene todos los deducibles en **{fmt2_nativo(0.0, mon_g)}**. "
                    "Completa los deducibles reales para que la simulación sea realista."
                )
