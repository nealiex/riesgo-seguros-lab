"""Pestaña 2 · Carga de cotizaciones PDF y edición de condiciones y deducibles (USD / HNL)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from riesgo.core import (
    COLS_PATRIMONIO, GIROS, a_usd, calibrar_perfil, convertir_monto,
    normalizar_moneda, plantilla_matriz,
)
from riesgo.pdf import extraer_campos, extraer_con_llm, extraer_matriz_deducibles, leer_pdf
from riesgo.ui.estado import fijar_tablas, fmt2_nativo, limpiar_widgets_perfil

COLS_DED = [
    "cubre", "pct_perdida", "pct_suma", "minimo",
    "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba",
]


def _aplicar_deducibles_a_matriz(mat: pd.DataFrame, items: list[dict]) -> pd.DataFrame:
    for d in items or []:
        ix = mat.index[mat["peligro"] == d.get("peligro")]
        if len(ix):
            for col in COLS_DED:
                if col in d and d[col] is not None:
                    mat.loc[ix, col] = bool(d[col]) if col == "cubre" else float(d[col])
    return mat


def _render_carga_pdf() -> None:
    ss = st.session_state
    st.subheader("Cargar cotizaciones en PDF")
    st.caption(
        "Los archivos PDF se leen únicamente en memoria temporal, detectan automáticamente su moneda (**HNL** o **USD**) "
        "y extraen la matriz de coberturas y deducibles por peligro."
    )
    up = st.file_uploader("Sube una o más cotizaciones en PDF", type="pdf", accept_multiple_files=True)
    usar_llm = st.checkbox("Usar LLM local (Ollama en localhost) para refinar deducibles — opcional")
    modelo = st.text_input("Modelo de Ollama", "qwen2.5:7b") if usar_llm else None

    for f in up or []:
        texto_pdf = leer_pdf(f)
        c = extraer_campos(texto_pdf, tc=ss.perfil["tc"])
        with st.expander(f"{f.name} ({c['moneda_detectada']})", expanded=True):
            col_a, col_m = st.columns([2.2, 0.8])
            nombre = col_a.text_input("Nombre de la aseguradora", c["aseguradora"] or f"Aseguradora ({f.name})", key=f"n_{f.name}").strip()
            mon_pdf = col_m.selectbox(
                "Moneda cotización",
                ["HNL", "USD"],
                index=0 if c["moneda"] == "HNL" else 1,
                key=f"m_{f.name}",
            )

            sa_fallback = round(convertir_monto(ss.perfil["val_edificio"], ss.perfil["moneda"], mon_pdf, ss.perfil["tc"]), 2)
            p1, p2, p3, p4 = st.columns(4)
            pn_val = p1.number_input(f"Prima neta ({mon_pdf})", value=float(c["prima_neta"] or 0.0), min_value=0.0, step=10.0, key=f"pn_{f.name}")
            pt_val = p2.number_input(f"Prima total ({mon_pdf})", value=float(c["prima_total"] or 0.0), min_value=0.0, step=10.0, key=f"pt_{f.name}")
            sa_val = p3.number_input(f"Suma asegurada ({mon_pdf})", value=float(c["suma_asegurada"] or sa_fallback), min_value=0.0, step=1000.0, key=f"sa_{f.name}")
            rc_val = p4.number_input(f"Límite RC ({mon_pdf})", value=float(c["rc_limite"] or 0.0), min_value=0.0, step=500.0, key=f"rc_{f.name}")

            ded_auto = extraer_matriz_deducibles(texto_pdf, moneda=mon_pdf, tc=ss.perfil["tc"])
            n_det = sum(1 for d in ded_auto if d.get("detectado"))
            if n_det > 0:
                st.success(f"✅ Matriz de cobertura y deducibles detectada automáticamente ({n_det} de {len(ded_auto)} peligros en {mon_pdf}).")
                prev_df = pd.DataFrame(ded_auto)[["peligro", "cubre", "pct_perdida", "pct_suma", "minimo", "umbral_perdida", "pct_suma_arriba", "minimo_arriba"]]
                prev_df.columns = ["Peligro", "Cubre", "% Pérdida", "% Suma Aseg.", f"Mínimo ({mon_pdf})", f"Umbral ({mon_pdf})", "% Suma > Umbral", f"Mín. > Umbral ({mon_pdf})"]
                st.dataframe(prev_df, width="stretch", hide_index=True)
            else:
                st.info("No se detectaron reglas de deducible legibles en el texto del PDF; podrás completarlas abajo en la matriz editable.")

            if c["lineas_deducible"]:
                with st.expander("Ver líneas de deducibles detectadas en el PDF", expanded=False):
                    st.write(c["lineas_deducible"])

            b1, b2 = st.columns(2)
            if b1.button("➕ Añadir / actualizar cotización en comparador", key=f"b_{f.name}", width="stretch"):
                mat = _aplicar_deducibles_a_matriz(plantilla_matriz(nombre, moneda=mon_pdf), ded_auto)
                if usar_llm and modelo:
                    ded_llm = extraer_con_llm(texto_pdf, modelo, moneda=mon_pdf)
                    if ded_llm:
                        mat = _aplicar_deducibles_a_matriz(mat, ded_llm)
                    else:
                        st.warning("El LLM local no respondió; se conservaron los deducibles detectados automáticamente.")

                pol_act, mat_act = ss.get("polizas_actual", ss.polizas_base), ss.get("matriz_actual", ss.matriz_base)
                nueva_pol = pd.DataFrame([{
                    "aseguradora": nombre,
                    "moneda": mon_pdf,
                    "prima_neta": float(pn_val),
                    "prima_total": float(pt_val),
                    "suma_asegurada": float(sa_val),
                    "rc_limite": float(rc_val),
                    "cubre_edificio": True,
                    "cubre_contenidos": bool(c.get("cubre_contenidos", False)),
                    "cubre_lucro": bool(c.get("cubre_lucro", False)),
                    "solidez": 5, "servicio": 5,
                }])
                fijar_tablas(
                    pd.concat([pol_act[pol_act["aseguradora"] != nombre], nueva_pol], ignore_index=True),
                    pd.concat([mat_act[mat_act["aseguradora"] != nombre], mat], ignore_index=True),
                )
                st.rerun()

            if b2.button("👤 Aplicar valores y giro al Perfil (sin nombre personal)", key=f"p_{f.name}", width="stretch"):
                mon_ant = ss.perfil.get("moneda", "USD")
                if mon_pdf != mon_ant:
                    for k in COLS_PATRIMONIO:
                        ss.perfil[k] = round(convertir_monto(float(ss.perfil.get(k, 0.0)), mon_ant, mon_pdf, float(ss.perfil["tc"])), 2)
                    ss.perfil["moneda"] = mon_pdf
                if sa_val > 0:
                    ss.perfil["val_edificio"] = float(sa_val)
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
        "Puedes editar directamente la **Prima neta**, **Prima total**, **Suma asegurada**, **Límite RC** y **Moneda** (`HNL` o `USD`) en la tabla. "
        "Si comparas ofertas en monedas distintas, se usa el tipo de cambio de la Pestaña 1 solo para compararlas en igualdad de condiciones."
    )
    monto_col = lambda label: st.column_config.NumberColumn(label, min_value=0.0, step=0.01, default=0.0, format="%.2f", disabled=False)
    score_col = lambda label: st.column_config.NumberColumn(label, min_value=1, max_value=10, step=1, default=5, format="%d", disabled=False)
    ed_pol = st.data_editor(
        ss.polizas_base, num_rows="dynamic", width="stretch", key=f"ed_pol_{ss.grid_ver}",
        column_config={
            "aseguradora": st.column_config.TextColumn("Aseguradora", disabled=False),
            "moneda": st.column_config.SelectboxColumn("Moneda", options=["USD", "HNL"], default=ss.perfil.get("moneda", "USD"), required=True, disabled=False),
            "prima_neta": monto_col("Prima neta"),
            "prima_total": monto_col("Prima total"),
            "suma_asegurada": monto_col("Suma asegurada"),
            "rc_limite": monto_col("Límite RC"),
            "cubre_edificio": st.column_config.CheckboxColumn("Edificio", default=True, disabled=False),
            "cubre_contenidos": st.column_config.CheckboxColumn("Inventario/Eq.", default=False, disabled=False),
            "cubre_lucro": st.column_config.CheckboxColumn("Lucro cesante", default=False, disabled=False),
            "solidez": score_col("Solidez (1-10)"),
            "servicio": score_col("Servicio (1-10)"),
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
    pct_col = lambda label: st.column_config.NumberColumn(label, min_value=0.0, max_value=100.0, step=0.5, default=0.0, format="%.2f%%", disabled=False)
    num_col = lambda label, step=50.0: st.column_config.NumberColumn(label, min_value=0.0, step=step, default=0.0, format="%.2f", disabled=False)
    ed_mat = st.data_editor(
        ss.matriz_base, num_rows="fixed", width="stretch", key=f"ed_mat_{ss.grid_ver}", height=440,
        column_config={
            "aseguradora": st.column_config.TextColumn("Aseguradora", disabled=True),
            "moneda": st.column_config.TextColumn("Moneda", disabled=True),
            "peligro": st.column_config.TextColumn("Peligro", disabled=True),
            "cubre": st.column_config.CheckboxColumn("Cubre", disabled=False),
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
