"""Pestaña 1 · Perfil paramétrico del cliente y autocalibración."""

from __future__ import annotations

import json

import streamlit as st

from riesgo.core import (
    COLS_PATRIMONIO, ETIQUETAS_PROTECCIONES, GIROS, MACRO_ZONAS, MICRO_ZONAS,
    SISTEMAS_ESTRUCTURALES, TIPOS_TECHO, calibrar_perfil, convertir_monto, valor_total_patrimonio,
)
from riesgo.ui.estado import fmt2_nativo, limpiar_widgets_perfil


def _idx(opciones: list[str], valor: str, default: int = 0) -> int:
    return opciones.index(valor) if valor in opciones else default


def render_tab_perfil() -> None:
    ss = st.session_state
    p = ss.perfil
    firma_anterior = json.dumps(p, sort_keys=True)
    mon_prev = p.get("moneda", "USD")

    st.subheader(f"A · Identificación y patrimonio real expuesto ({mon_prev})")
    c1, c2, c3 = st.columns([2.5, 1, 1])
    p["cliente"] = c1.text_input("Nombre o alias del cliente / empresa", p["cliente"])
    mon_nueva = c2.selectbox(
        "Moneda del perfil y reportes",
        ["USD", "HNL"],
        index=0 if mon_prev == "USD" else 1,
        key="perfil_moneda_sel",
    )
    p["tc"] = c3.number_input("Tipo de cambio (L/USD)", value=float(p["tc"]), min_value=1.0, step=0.1)

    if mon_nueva != mon_prev:
        for k in COLS_PATRIMONIO:
            p[k] = round(convertir_monto(float(p.get(k, 0.0)), mon_prev, mon_nueva, float(p["tc"])), 2)
        p["moneda"] = mon_nueva
        limpiar_widgets_perfil()
        st.rerun()

    mon = p["moneda"]
    step_g = 100000.0 if mon == "HNL" else 5000.0
    step_m = 50000.0 if mon == "HNL" else 2500.0

    v1, v2, v3, v4 = st.columns(4)
    p["val_edificio"] = v1.number_input(f"Edificio / Local ({mon})", value=float(p["val_edificio"]), min_value=0.0, step=step_g, key="val_edificio_in")
    p["val_inventario"] = v2.number_input(f"Inventario / Mercancía ({mon})", value=float(p["val_inventario"]), min_value=0.0, step=step_g, key="val_inventario_in")
    p["val_mobiliario"] = v3.number_input(f"Mobiliario / Maquinaria ({mon})", value=float(p["val_mobiliario"]), min_value=0.0, step=step_m, key="val_mobiliario_in")
    p["val_lucro"] = v4.number_input(f"Lucro cesante anual ({mon})", value=float(p["val_lucro"]), min_value=0.0, step=step_g, key="val_lucro_in")
    st.metric("Patrimonio total expuesto del cliente", fmt2_nativo(valor_total_patrimonio(p), mon))

    st.divider()
    st.subheader("B · Actividad económica y entorno geográfico")
    g_list, mz_list, uz_list = list(GIROS), list(MACRO_ZONAS), list(MICRO_ZONAS)
    b1, b2, b3 = st.columns(3)
    p["giro"] = b1.selectbox("Giro del negocio", g_list, index=_idx(g_list, p["giro"], 1))
    p["macro_zona"] = b2.selectbox("Macro-zona (sismo y viento)", mz_list, index=_idx(mz_list, p["macro_zona"]))
    p["micro_zona"] = b3.selectbox("Micro-ubicación hídrica (inundación)", uz_list, index=_idx(uz_list, p["micro_zona"]))

    st.subheader("C · Características constructivas y protecciones instaladas")
    tc_list, es_list = list(TIPOS_TECHO), list(SISTEMAS_ESTRUCTURALES)
    d1, d2 = st.columns(2)
    p["techo"] = d1.selectbox("Tipo de techo / cubierta", tc_list, index=_idx(tc_list, p["techo"]))
    p["estructura"] = d2.selectbox("Sistema estructural", es_list, index=_idx(es_list, p["estructura"]))

    st.write("**Protecciones físicas instaladas en el inmueble (10 medidas):**")
    p_cols = st.columns(2)
    for idx, (clave, etiqueta) in enumerate(ETIQUETAS_PROTECCIONES.items()):
        p["protecciones"][clave] = p_cols[idx % 2].checkbox(etiqueta, value=bool(p["protecciones"].get(clave, False)), key=f"prot_{clave}")

    if json.dumps(p, sort_keys=True) != firma_anterior:
        if not ss.bloquear_priors:
            ss.priors = calibrar_perfil(p)
        st.rerun()

    if ss.bloquear_priors:
        st.info("Los supuestos de la Pestaña 6 están bloqueados manualmente. Desbloquéalos allí si deseas recalcular desde el perfil.")
    else:
        st.success("Autocalibración activa: frecuencias y severidades (Pestaña 6) sincronizadas con este perfil y sus protecciones.")
