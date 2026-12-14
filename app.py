import os
import shutil
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
CARPETA_EXP = os.path.join(BASE_DIR, "expedientes")

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
import extractor as ex
import motor as m

st.set_page_config(page_title="Riesgo Incendio · Decisión de aseguramiento", layout="wide")
ss = st.session_state


@st.cache_data(show_spinner="Calculando incertidumbre de parámetros...")
def _incert(valor, rangos, polizas, matriz, draws, aversion, H, perfil_items, prots_items):
    perfil = dict(perfil_items)
    perfil["protecciones"] = dict(prots_items)
    return m.con_incertidumbre(valor, rangos, polizas, matriz, draws, 2000, aversion, H, perfil=perfil)


def _slug(texto: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in texto.lower()).strip("_") or "cliente"


def _listar_expedientes_locales() -> list[str]:
    if not os.path.isdir(CARPETA_EXP):
        return []
    return sorted([f for f in os.listdir(CARPETA_EXP) if f.endswith(".json")])


def _sanear_matriz(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame) -> pd.DataFrame:
    """Sincroniza filas de deducibles con las pólizas activas, manteniendo tipos consistentes."""
    if polizas_df is None or polizas_df.empty:
        return pd.DataFrame(columns=m.COLS)
    activas = [str(a).strip() for a in polizas_df["aseguradora"].dropna().unique() if str(a).strip()]
    if not activas:
        return pd.DataFrame(columns=m.COLS)

    mat = matriz_df.copy() if (matriz_df is not None and not matriz_df.empty) else pd.DataFrame(columns=m.COLS)
    for col in m.COLS:
        if col not in mat.columns:
            mat[col] = True if col == "cubre" else ("" if col in ("aseguradora", "peligro") else 0.0)

    mat["aseguradora"] = mat["aseguradora"].astype(str).str.strip()
    mat = mat[mat["aseguradora"].isin(activas)].drop_duplicates(subset=["aseguradora", "peligro"], keep="last")

    bloques = [mat]
    existentes = set(mat["aseguradora"].unique())
    for aseg in activas:
        if aseg not in existentes:
            bloques.append(m.plantilla_matriz(aseg))

    res_mat = pd.concat(bloques, ignore_index=True)[m.COLS]
    res_mat["cubre"] = res_mat["cubre"].astype(bool)
    num_cols = ["pct_perdida", "pct_suma", "minimo", "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba"]
    for c in num_cols:
        res_mat[c] = pd.to_numeric(res_mat[c], errors="coerce").fillna(0.0).astype(float)
    return res_mat


def _fijar_tablas(polizas_df: pd.DataFrame, matriz_df: pd.DataFrame):
    pol_clean = polizas_df.copy()
    mat_clean = _sanear_matriz(pol_clean, matriz_df)
    ss.polizas_base = pol_clean
    ss.matriz_base = mat_clean
    ss.polizas_actual = pol_clean.copy()
    ss.matriz_actual = mat_clean.copy()
    ss.grid_ver = ss.get("grid_ver", 0) + 1


def reset():
    ss.perfil = m.perfil_defecto()
    pol, mat = m.cotizaciones_ejemplo(ss.perfil["tc"])
    _fijar_tablas(pol, mat)
    ss.priors = m.calibrar_perfil(ss.perfil)
    ss.bloquear_priors = False


def nuevo_cliente():
    ss.perfil = m.perfil_defecto()
    ss.perfil["cliente"] = "Cliente Confidencial"
    ss.perfil["val_edificio"] = 0.0
    pol_vacia = pd.DataFrame(columns=[
        "aseguradora", "prima_neta", "prima_total", "suma_asegurada", "rc_limite",
        "cubre_edificio", "cubre_contenidos", "cubre_lucro", "solidez", "servicio",
    ])
    _fijar_tablas(pol_vacia, pd.DataFrame(columns=m.COLS))
    ss.priors = m.calibrar_perfil(ss.perfil)
    ss.bloquear_priors = False


def anonimizar_activo():
    ss.perfil["cliente"] = "Cliente Confidencial #001"
    pol_act = ss.get("polizas_actual", ss.polizas_base).copy()
    mat_act = ss.get("matriz_actual", ss.matriz_base).copy()
    if not pol_act.empty:
        mapeo = {
            orig: f"Aseguradora {idx + 1}"
            for idx, orig in enumerate(pol_act["aseguradora"].dropna().unique())
        }
        pol_act["aseguradora"] = pol_act["aseguradora"].map(lambda x: mapeo.get(x, x))
        if not mat_act.empty:
            mat_act["aseguradora"] = mat_act["aseguradora"].map(lambda x: mapeo.get(x, x))
        _fijar_tablas(pol_act, mat_act)


if "polizas_base" not in ss:
    reset()


def fmt(usd: float) -> str:
    if ss.perfil.get("moneda") == "HNL":
        return f"L {usd * ss.perfil.get('tc', 26.0):,.0f}"
    return f"${usd:,.0f}"


def fmt2(usd: float) -> str:
    if ss.perfil.get("moneda") == "HNL":
        return f"L {usd * ss.perfil.get('tc', 26.0):,.2f}"
    return f"${usd:,.2f}"


st.title("Todo Riesgo Incendio — Decisión de aseguramiento (v3.6)")
st.caption(
    f"Cliente activo: **{ss.perfil['cliente']}** · Procesamiento en memoria de sesión (sin almacenamiento persistente en servidor por defecto)."
)

# ==================== BARRA LATERAL ====================
with st.sidebar:
    st.header("Privacidad y Expedientes")
    nombre_slug = _slug(ss.perfil["cliente"])
    json_actual = m.exportar_expediente(
        ss.perfil,
        ss.get("polizas_actual", ss.polizas_base),
        ss.get("matriz_actual", ss.matriz_base),
        ss.priors,
        ss.bloquear_priors,
    )

    c_top1, c_top2 = st.columns(2)
    c_top1.button("🆕 Nuevo cliente", on_click=nuevo_cliente, use_container_width=True)
    if c_top2.button("🎭 Anonimizar", on_click=anonimizar_activo, use_container_width=True, help="Oculta nombre del cliente y aseguradoras para compartir pantalla o capturas"):
        st.toast("Datos identificativos anonimizados en pantalla", icon="🛡️")

    st.download_button(
        "⬇️ Descargar expediente (.json)",
        data=json_actual,
        file_name=f"expediente_{nombre_slug}.json",
        mime="application/json",
        use_container_width=True,
        help="Guarda el expediente directamente en tu dispositivo sin dejar copia en el servidor.",
    )
    up_json = st.file_uploader("Cargar expediente (.json)", type="json", key="up_exp")
    if up_json is not None and st.button("📂 Abrir expediente cargado", use_container_width=True):
        try:
            cargado = m.importar_expediente(up_json.getvalue().decode("utf-8"))
            ss.perfil = cargado["perfil"]
            _fijar_tablas(cargado["polizas"], cargado["matriz"])
            ss.priors = cargado["priors"]
            ss.bloquear_priors = cargado["bloquear_priors"]
            st.rerun()
        except Exception as e:
            st.error(f"No se pudo leer el expediente: {e}")

    # Guardado en disco local desactivado por defecto para proteger privacidad en entornos compartidos/nube
    usar_disco_local = st.checkbox(
        "Habilitar cartera en disco local (solo PC personal)",
        value=False,
        help="Mantener desactivado en servidores compartidos o despliegue público en la nube.",
    )
    if usar_disco_local:
        os.makedirs(CARPETA_EXP, exist_ok=True)
        if st.button("💾 Guardar en carpeta local", use_container_width=True):
            ruta_destino = os.path.join(CARPETA_EXP, f"{nombre_slug}.json")
            with open(ruta_destino, "w", encoding="utf-8") as fp:
                fp.write(json_actual)
            st.toast(f"Guardado localmente: {nombre_slug}.json", icon="✅")

        guardados = _listar_expedientes_locales()
        if guardados:
            sel_exp = st.selectbox("📂 Expedientes en este equipo", guardados, key="sel_cartera")
            c_c1, c_c2 = st.columns([3, 1])
            if c_c1.button("Abrir seleccionado", use_container_width=True):
                try:
                    with open(os.path.join(CARPETA_EXP, sel_exp), "r", encoding="utf-8") as fp:
                        cargado = m.importar_expediente(fp.read())
                    ss.perfil = cargado["perfil"]
                    _fijar_tablas(cargado["polizas"], cargado["matriz"])
                    ss.priors = cargado["priors"]
                    ss.bloquear_priors = cargado["bloquear_priors"]
                    st.rerun()
                except Exception as e:
                    st.error(f"Error al abrir: {e}")
            if c_c2.button("🗑️", help="Eliminar expediente seleccionado", use_container_width=True):
                os.remove(os.path.join(CARPETA_EXP, sel_exp))
                st.rerun()
            if st.button("🧹 Purgar todos los expedientes locales", use_container_width=True):
                shutil.rmtree(CARPETA_EXP, ignore_errors=True)
                st.rerun()

    with st.expander("🔒 Términos de Privacidad y Uso"):
        st.markdown(
            """
            - **Procesamiento en memoria (RAM):** Los documentos PDF y montos ingresados se procesan exclusivamente en la sesión activa y no se envían a servicios externos.
            - **Cero retención en la nube:** Al desplegarse en la web, la aplicación no conserva datos entre sesiones ni almacena archivos de clientes en el servidor.
            - **Responsabilidad del usuario:** Si compartes tu pantalla o subes código a un repositorio público, utiliza el botón **🎭 Anonimizar** y nunca incluyas archivos `.json` o `.pdf` con datos reales.
            - **Alcance técnico:** Herramienta cuantitativa de apoyo a la decisión; no sustituye suscripción ni dictamen actuarial certificado.
            """
        )

    st.divider()
    st.header("Parámetros de simulación")
    H = st.slider("Horizonte del contrato (años)", 1, 5, 1, help="Compara el costo total acumulado en 1 a 5 años (prima constante, sin inflación).")
    sims = st.select_slider("Precisión de simulación (escenarios)", [5000, 20000, 50000], 20000)
    seed = st.number_input("Semilla", value=42, step=1)
    draws = st.select_slider("Corridas de incertidumbre", [100, 200, 400], 200)
    aversion = st.slider("Aversión a la cola", 0.0, 1.0, 0.25, 0.05)

    st.header("Pesos de decisión (TOPSIS)")
    w = {
        "Costo total esperado": (st.slider("Costo total", 0, 10, 6), "min"),
        "TVaR95 retenido": (st.slider("Riesgo de cola retenido", 0, 10, 3), "min"),
        "rc_limite": (st.slider("Límite de responsabilidad civil", 0, 10, 2), "max"),
        "solidez": (st.slider("Solidez financiera", 0, 10, 2), "max"),
        "servicio": (st.slider("Servicio / pago de siniestros", 0, 10, 2), "max"),
    }
    st.button("Restablecer ejemplo inicial", on_click=reset, use_container_width=True)

t1, t2, t3, t4, t5, t6 = st.tabs([
    "1 · Perfil del Cliente",
    "2 · Cotizaciones",
    "3 · Pérdida esperada",
    "4 · Comparación",
    "5 · Presentación Cliente y Coherencia",
    "6 · Supuestos técnicos",
])

# ==================== PESTAÑA 1: PERFIL PARAMÉTRICO ====================
with t1:
    perfil_anterior = m.exportar_expediente(ss.perfil, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), False)

    st.subheader("A · Identificación y patrimonio real expuesto (USD base)")
    c1, c2, c3 = st.columns([2.5, 1, 1])
    ss.perfil["cliente"] = c1.text_input("Nombre o alias del cliente / empresa", ss.perfil["cliente"])
    ss.perfil["moneda"] = c2.selectbox("Moneda de visualización", ["USD", "HNL"], index=0 if ss.perfil["moneda"] == "USD" else 1)
    ss.perfil["tc"] = c3.number_input("Tipo de cambio (L/USD)", value=float(ss.perfil["tc"]), min_value=1.0, step=0.1)

    v1, v2, v3, v4 = st.columns(4)
    ss.perfil["val_edificio"] = v1.number_input("Edificio / Local (USD)", value=float(ss.perfil["val_edificio"]), min_value=0.0, step=5000.0)
    ss.perfil["val_inventario"] = v2.number_input("Inventario / Mercancía (USD)", value=float(ss.perfil["val_inventario"]), min_value=0.0, step=5000.0)
    ss.perfil["val_mobiliario"] = v3.number_input("Mobiliario / Maquinaria (USD)", value=float(ss.perfil["val_mobiliario"]), min_value=0.0, step=2500.0)
    ss.perfil["val_lucro"] = v4.number_input("Lucro cesante anual (USD)", value=float(ss.perfil["val_lucro"]), min_value=0.0, step=5000.0)

    val_total = m.valor_total_patrimonio(ss.perfil)
    st.metric("Patrimonio total expuesto del cliente", fmt2(val_total))

    st.divider()
    st.subheader("B · Actividad económica y entorno geográfico")
    g_list = list(m.GIROS.keys())
    mz_list = list(m.MACRO_ZONAS.keys())
    uz_list = list(m.MICRO_ZONAS.keys())

    b1, b2, b3 = st.columns(3)
    ss.perfil["giro"] = b1.selectbox(
        "Giro del negocio",
        g_list,
        index=g_list.index(ss.perfil["giro"]) if ss.perfil["giro"] in g_list else 1,
    )
    ss.perfil["macro_zona"] = b2.selectbox(
        "Macro-zona (sismo y viento)",
        mz_list,
        index=mz_list.index(ss.perfil["macro_zona"]) if ss.perfil["macro_zona"] in mz_list else 0,
    )
    ss.perfil["micro_zona"] = b3.selectbox(
        "Micro-ubicación hídrica (inundación)",
        uz_list,
        index=uz_list.index(ss.perfil["micro_zona"]) if ss.perfil["micro_zona"] in uz_list else 0,
    )

    st.subheader("C · Características constructivas y protecciones instaladas")
    tc_list = list(m.TIPOS_TECHO.keys())
    es_list = list(m.SISTEMAS_ESTRUCTURALES.keys())
    d1, d2 = st.columns(2)
    ss.perfil["techo"] = d1.selectbox(
        "Tipo de techo / cubierta",
        tc_list,
        index=tc_list.index(ss.perfil["techo"]) if ss.perfil["techo"] in tc_list else 0,
    )
    ss.perfil["estructura"] = d2.selectbox(
        "Sistema estructural",
        es_list,
        index=es_list.index(ss.perfil["estructura"]) if ss.perfil["estructura"] in es_list else 0,
    )

    st.write("**Protecciones físicas instaladas en el inmueble (10 medidas):**")
    p_cols = st.columns(2)
    for idx, (clave, etiqueta) in enumerate(m.ETIQUETAS_PROTECCIONES.items()):
        ss.perfil["protecciones"][clave] = p_cols[idx % 2].checkbox(
            etiqueta,
            value=bool(ss.perfil["protecciones"].get(clave, False)),
            key=f"prot_{clave}",
        )

    perfil_actual = m.exportar_expediente(ss.perfil, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), False)
    if perfil_actual != perfil_anterior:
        if not ss.bloquear_priors:
            ss.priors = m.calibrar_perfil(ss.perfil)
        st.rerun()

    if ss.bloquear_priors:
        st.info("Los supuestos de la Pestaña 6 están bloqueados manualmente. Desbloquéalos allí si deseas que este perfil recalcule la tabla.")
    else:
        st.success("Autocalibración activa: las frecuencias y severidades (Pestaña 6) están sincronizadas con este perfil y sus protecciones.")

# ==================== PESTAÑA 2: COTIZACIONES ====================
with t2:
    st.subheader("Cargar cotizaciones en PDF")
    st.caption("Los archivos PDF se leen únicamente en memoria temporal durante tu sesión y nunca se guardan en el servidor.")
    up = st.file_uploader("Sube una o más cotizaciones en PDF", type="pdf", accept_multiple_files=True)
    usar_llm = st.checkbox("Usar LLM local (Ollama en localhost) para extraer deducibles — opcional")
    modelo = st.text_input("Modelo de Ollama", "qwen2.5:7b") if usar_llm else None

    for f in up or []:
        c = ex.extraer_campos(ex.leer_pdf(f), tc=ss.perfil["tc"])
        with st.expander(f"{f.name} ({c['moneda_detectada']})", expanded=True):
            st.json({k: v for k, v in c.items() if k not in ("lineas_deducible", "asegurado")})
            st.write("Líneas con deducibles detectadas:", c["lineas_deducible"])
            col_a, col_b = st.columns(2)
            nombre = col_a.text_input("Nombre de la aseguradora", c["aseguradora"] or f"Aseguradora ({f.name})", key=f"n_{f.name}").strip()

            if col_a.button("➕ Añadir / actualizar cotización en comparador", key=f"b_{f.name}"):
                mat = m.plantilla_matriz(nombre)
                if usar_llm:
                    ded = ex.extraer_con_llm(ex.leer_pdf(f), modelo)
                    if ded:
                        for d in ded:
                            ix = mat.index[mat.peligro == d.get("peligro")]
                            if len(ix):
                                mat.loc[ix, ["cubre", "pct_perdida", "pct_suma", "minimo"]] = [
                                    bool(d.get("cubre", 1)),
                                    float(d.get("pct_perdida", 0)),
                                    float(d.get("pct_suma", 0)),
                                    float(d.get("minimo", 0)),
                                ]
                    else:
                        st.warning("El LLM local no respondió; completa los deducibles manualmente abajo.")

                pol_act = ss.get("polizas_actual", ss.polizas_base)
                mat_act = ss.get("matriz_actual", ss.matriz_base)
                nueva_pol = pd.DataFrame([{
                    "aseguradora": nombre,
                    "prima_neta": c["prima_neta"] or 0.0,
                    "prima_total": c["prima_total"] or 0.0,
                    "suma_asegurada": c["suma_asegurada"] or ss.perfil["val_edificio"],
                    "rc_limite": c["rc_limite"] or 0.0,
                    "cubre_edificio": True,
                    "cubre_contenidos": False,
                    "cubre_lucro": False,
                    "solidez": 5,
                    "servicio": 5,
                }])
                pol_comb = pd.concat([pol_act[pol_act["aseguradora"] != nombre], nueva_pol], ignore_index=True)
                mat_comb = pd.concat([mat_act[mat_act["aseguradora"] != nombre], mat], ignore_index=True)
                _fijar_tablas(pol_comb, mat_comb)
                st.rerun()

            if col_b.button("👤 Aplicar valores y giro al Perfil (sin nombre personal)", key=f"p_{f.name}"):
                if c["suma_asegurada"]:
                    ss.perfil["val_edificio"] = float(c["suma_asegurada"])
                if c["giro_sugerido"] in m.GIROS:
                    ss.perfil["giro"] = c["giro_sugerido"]
                if not ss.bloquear_priors:
                    ss.priors = m.calibrar_perfil(ss.perfil)
                st.rerun()

    st.divider()
    st.subheader("Condiciones generales y alcance de bienes por póliza (editable, USD)")
    ed_pol = st.data_editor(
        ss.polizas_base,
        num_rows="dynamic",
        width="stretch",
        key=f"ed_pol_{ss.grid_ver}",
        column_config={
            "cubre_edificio": st.column_config.CheckboxColumn("Edificio"),
            "cubre_contenidos": st.column_config.CheckboxColumn("Inventario/Eq."),
            "cubre_lucro": st.column_config.CheckboxColumn("Lucro cesante"),
        },
    )
    st.caption("Marca qué partidas cubre cada cotización (Edificio, Inventario/Eq., Lucro cesante) para detectar brechas patrimoniales o infraseguro.")

    for _, rp in ed_pol.dropna(subset=["aseguradora"]).iterrows():
        if 0 < float(rp.get("rc_limite", 0.0)) <= 1000 and float(rp.get("suma_asegurada", 0.0)) > 50000:
            st.warning(
                f"⚠️ **{rp['aseguradora']}** tiene un límite de Responsabilidad Civil de **{fmt2(rp['rc_limite'])}**; "
                f"verifica si el lector capturó un deducible mínimo por error."
            )

    st.subheader("Matriz de cobertura y deducibles por peligro (editable, USD)")
    st.caption("Ingresa los porcentajes en escala **0 a 100** (ej. `2.0` = 2%, `5.0` = 5%). Deducible = mayor entre Mínimo, % Pérdida y % Suma Asegurada.")
    ed_mat = st.data_editor(
        ss.matriz_base,
        num_rows="fixed",
        width="stretch",
        key=f"ed_mat_{ss.grid_ver}",
        height=440,
        column_config={
            "aseguradora": st.column_config.TextColumn("Aseguradora", disabled=True),
            "peligro": st.column_config.TextColumn("Peligro", disabled=True),
            "cubre": st.column_config.CheckboxColumn("Cubre"),
            "pct_perdida": st.column_config.NumberColumn("% Pérdida", min_value=0.0, max_value=100.0, step=0.5, format="%.2f%%"),
            "pct_suma": st.column_config.NumberColumn("% Suma Aseg.", min_value=0.0, max_value=100.0, step=0.5, format="%.2f%%"),
            "minimo": st.column_config.NumberColumn("Mínimo (USD)", min_value=0.0, step=50.0, format="$%,.2f"),
            "umbral_perdida": st.column_config.NumberColumn("Umbral (USD)", min_value=0.0, step=500.0, format="$%,.2f"),
            "pct_perdida_arriba": st.column_config.NumberColumn("% Pérd. > Umbral", min_value=0.0, max_value=100.0, step=0.5, format="%.2f%%"),
            "pct_suma_arriba": st.column_config.NumberColumn("% Suma > Umbral", min_value=0.0, max_value=100.0, step=0.5, format="%.2f%%"),
            "minimo_arriba": st.column_config.NumberColumn("Mín. > Umbral", min_value=0.0, step=50.0, format="$%,.2f"),
        },
    )

    base_names = [str(a).strip() for a in ss.polizas_base["aseguradora"].dropna().tolist() if str(a).strip()]
    curr_names = [str(a).strip() for a in ed_pol["aseguradora"].dropna().tolist() if str(a).strip()]
    if base_names != curr_names:
        mat_sync = ed_mat.copy()
        removed = [x for x in base_names if x not in curr_names]
        added = [x for x in curr_names if x not in base_names]
        if len(removed) == 1 and len(added) == 1 and not mat_sync.empty:
            mat_sync.loc[mat_sync["aseguradora"] == removed[0], "aseguradora"] = added[0]
        _fijar_tablas(ed_pol, mat_sync)
        st.rerun()

    ss.polizas_actual = ed_pol.copy()
    ss.matriz_actual = ed_mat.copy()

    if not ed_mat.empty:
        for aseg, grp in ed_mat.groupby("aseguradora"):
            suma_ded = (
                grp["pct_perdida"].fillna(0).sum()
                + grp["pct_suma"].fillna(0).sum()
                + grp["minimo"].fillna(0).sum()
            )
            if suma_ded == 0:
                st.warning(
                    f"⚠️ **{aseg}** tiene todos los deducibles en **$0.00**. "
                    f"Completa los deducibles reales de la cotización en la tabla superior para que la simulación sea realista."
                )

polizas = ss.polizas_actual.dropna(subset=["aseguradora"]).copy()
polizas = polizas[polizas["aseguradora"].astype(str).str.strip() != ""]
matriz_activa = ss.matriz_actual.copy()

if polizas.empty:
    with t3:
        st.info("Agrega al menos una cotización en la Pestaña 2 para ejecutar la simulación.")
    with t4:
        st.info("Agrega al menos una cotización en la Pestaña 2 para ver la comparación.")
    with t5:
        st.info("Agrega al menos una cotización en la Pestaña 2 para generar la presentación y el diagnóstico.")
    st.stop()

matriz_activa["cubre"] = matriz_activa["cubre"].astype(bool)
val_sim = max(m.valor_total_patrimonio(ss.perfil), 1.0)
pri = m.priors_puntuales(ss.priors)
ev = m.simular(val_sim, pri, int(sims), int(seed))
perfil_tuple = tuple((k, v) for k, v in ss.perfil.items() if k != "protecciones")
prots_tuple = tuple(sorted(ss.perfil["protecciones"].items()))
inc = _incert(val_sim, ss.priors, polizas, matriz_activa, int(draws), aversion, H, perfil_tuple, prots_tuple)
costos, resumen = m.resumen_incertidumbre(inc)
bruto = np.bincount(ev.anio, weights=ev.perdida, minlength=int(sims))

# ==================== PESTAÑA 3: PÉRDIDA ESPERADA ====================
with t3:
    st.subheader(f"Pérdida bruta anual del cliente — Patrimonio expuesto: {fmt2(val_sim)}")
    c = st.columns(4)
    c[0].metric("Pérdida anual esperada (AAL)", fmt(bruto.mean()))
    c[1].metric("Año malo (p95)", fmt(np.quantile(bruto, 0.95)))
    c[2].metric("Año muy malo (p99)", fmt(np.quantile(bruto, 0.99)))
    c[3].metric("TVaR 99%", fmt(m.tvar(bruto, 0.99)))
    st.write(f"Probabilidad de al menos un siniestro en un año: **{(bruto > 0).mean():.1%}**")
    aal = inc.drop_duplicates("corrida")
    st.write(
        f"Con la incertidumbre de parámetros, la pérdida anual esperada va de **{fmt(aal.AAL.quantile(0.1))}** a "
        f"**{fmt(aal.AAL.quantile(0.9))}** (rango p10–p90, mediana {fmt(aal.AAL.median())})."
    )
    pp = (ev.groupby("peligro").perdida.sum() / sims).rename("Pérdida esperada anual (USD)").reset_index()
    st.plotly_chart(px.bar(pp, x="Pérdida esperada anual (USD)", y="peligro", orientation="h", title="Contribución anual esperada por peligro"), width="stretch")

res, por_peligro = m.comparar(ev, polizas, matriz_activa, int(sims), aversion, H, perfil=ss.perfil)
res["Puntaje multicriterio"] = m.topsis(res, w) if len(res) > 1 else 1.0

# ==================== PESTAÑA 4: COMPARACIÓN ====================
with t4:
    st.subheader(f"Costo total esperado a {H} año(s) de contrato (USD)")
    comp = [
        "Prima",
        "Deducible",
        "No cubierto (peligros excluidos)",
        "No cubierto (bienes sin cobertura)",
        "Penalización por infraseguro",
        "Exceso sobre suma asegurada",
        "Costo de cola",
    ]
    long = res.melt(id_vars="aseguradora", value_vars=comp, var_name="Componente", value_name="USD")
    st.plotly_chart(px.bar(long, x="aseguradora", y="USD", color="Componente"), width="stretch")

    tabla = res.set_index("aseguradora")[["Prima", "Retención esperada", "Costo de cola", "Costo total esperado", "TVaR95 retenido", "Puntaje multicriterio"]]
    st.dataframe(tabla.style.format("{:,.2f}", subset=tabla.columns[:-1]).format("{:.2f}", subset=["Puntaje multicriterio"]), width="stretch")

    st.info(
        f"Menor costo total esperado: **{res.loc[res['Costo total esperado'].idxmin(), 'aseguradora']}**. "
        f"Mejor puntaje multicriterio con tus pesos: **{res.loc[res['Puntaje multicriterio'].idxmax(), 'aseguradora']}**."
    )

    st.subheader("¿Qué tan sólida es esta comparación?")
    rs = resumen.rename(columns={"p10": "Costo p10", "mediana": "Costo mediana", "p90": "Costo p90"})
    st.dataframe(rs.style.format({"Costo p10": "{:,.0f}", "Costo mediana": "{:,.0f}", "Costo p90": "{:,.0f}", "Prob. de ser la más barata": "{:.0%}"}), width="stretch")
    lb = costos.reset_index().melt(id_vars="corrida", var_name="aseguradora", value_name="Costo total (USD)")
    st.plotly_chart(px.box(lb, x="aseguradora", y="Costo total (USD)", points=False), width="stretch")

    top = rs["Prob. de ser la más barata"].idxmax()
    pmax = rs["Prob. de ser la más barata"].max()
    if pmax >= 0.8:
        st.success(f"{top} resulta la más barata en {pmax:.0%} de las combinaciones de supuestos: ventaja robusta en costo bajo el perfil actual.")
    elif pmax >= 0.6:
        st.warning(f"{top} resulta la más barata en {pmax:.0%} de las combinaciones: ventaja moderada, sensible a los supuestos.")
    else:
        st.error("Ninguna opción es claramente la más barata: conviene decidir por amplitud de cobertura, RC y calidad de servicio.")

    st.subheader("Retención esperada por peligro (lo que asume el cliente)")
    st.dataframe(por_peligro.style.format("{:,.2f}"), width="stretch")

# ==================== PESTAÑA 5: PRESENTACIÓN CLIENTE Y COHERENCIA ====================
with t5:
    diag = m.diagnosticar_coherencia(ss.perfil, polizas, matriz_activa, ev, res, int(sims), horizonte=H, fmt_fn=fmt, fmt2_fn=fmt2)
    texto_cliente = m.generar_resumen_cliente(ss.perfil, res, diag, fmt, fmt2)

    st.subheader(f"1 · ¿Por qué asegurar tu negocio y qué beneficios incluye cada póliza? — {diag['cliente']}")
    st.info(
        f"🛡️ **Tu Escudo Patrimonial:** Estás protegiendo un patrimonio total de **{fmt2(diag['val_total'])}**. "
        f"Sin seguro, un evento severo (como un incendio, sismo fuerte o tormenta extraordinaria) puede golpear tu capital por **{fmt(diag['golpe_p99'])}** o más de una sola vez. "
        f"Con la póliza adecuada, transfieres ese impacto catastrófico por apenas **{fmt2(min(a['costo_diario'] for a in diag['auditoria_polizas']))} a {fmt2(max(a['costo_diario'] for a in diag['auditoria_polizas']))} al día**."
    )

    cols_ben = st.columns(len(diag["beneficios_por_poliza"]))
    for idx, ben in enumerate(diag["beneficios_por_poliza"]):
        with cols_ben[idx]:
            with st.container(border=True):
                st.markdown(f"#### ✅ Beneficios en {ben['aseguradora']}")
                for item in ben["beneficios"]:
                    st.markdown(f"- {item}")
                if ben["excluidos"]:
                    st.caption(f"⚠️ **No incluido en esta oferta:** {', '.join(ben['excluidos'])}")

    st.divider()
    st.subheader("2 · Efectos prácticos en la vida real (ejemplos con tus propios montos)")
    st.caption(
        f"Comparación práctica ante un **evento moderado de {fmt(diag['dano_moderado'])}** y un **evento severo de {fmt(diag['dano_severo'])}**, "
        f"calculada automáticamente con los deducibles reales de cada oferta."
    )

    for exp in diag["explicaciones_practicas"]:
        with st.container(border=True):
            st.markdown(f"**{exp['peligro']}**")
            st.write(exp["texto"])

    if diag["tabla_efectos"]:
        with st.expander("📊 Ver tabla detallada de punto de disparo y pagos por escenario", expanded=True):
            df_ef = pd.DataFrame(diag["tabla_efectos"])
            df_ef["Estado"] = np.where(df_ef["cubierto"], "✅ Cubierto", "❌ Excluido")
            df_ef["Empieza a pagar desde"] = [
                fmt2(x) if (c and x is not None) else "No aplica"
                for c, x in zip(df_ef["cubierto"], df_ef["punto_disparo"])
            ]
            df_ef[f"Aseguradora paga (daño {fmt(diag['dano_moderado'])})"] = df_ef["paga_moderado"].map(fmt)
            df_ef[f"Aseguradora paga (daño {fmt(diag['dano_severo'])})"] = df_ef["paga_severo"].map(fmt)
            df_ef["Función en la práctica"] = df_ef["rol_practico"]
            st.dataframe(
                df_ef[[
                    "peligro",
                    "aseguradora",
                    "Estado",
                    "Empieza a pagar desde",
                    f"Aseguradora paga (daño {fmt(diag['dano_moderado'])})",
                    f"Aseguradora paga (daño {fmt(diag['dano_severo'])})",
                    "Función en la práctica",
                ]],
                width="stretch",
                hide_index=True,
            )

    st.divider()
    st.subheader("3 · Carta / Resumen ejecutivo listo para enviar al cliente")
    st.caption("Verifica antes de enviar que no contenga datos confidenciales no autorizados.")
    with st.container(border=True):
        st.text_area("Propuesta lista para compartir (editable antes de copiar)", texto_cliente, height=320)
        st.download_button(
            "⬇️ Descargar propuesta para el cliente (.txt)",
            data=texto_cliente,
            file_name=f"propuesta_cliente_{nombre_slug}.txt",
            mime="text/plain",
        )

    st.divider()
    st.subheader("4 · Auditoría técnica de coherencia y alertas de suscripción")

    if not diag["alertas"]:
        st.success("✅ No se detectaron incoherencias de suma asegurada, exclusiones críticas ni brechas patrimoniales bajo el perfil actual.")
    else:
        for al in diag["alertas"]:
            etiqueta = f"**[{al['aseguradora']}] {al['titulo']}** — {al['detalle']}"
            if al["severidad"] == "critica":
                st.error(f"🔴 {etiqueta}")
            elif al["severidad"] == "advertencia":
                st.warning(f"🟡 {etiqueta}")
            else:
                st.info(f"🔵 {etiqueta}")

    st.markdown("#### Indicadores anualizados por aseguradora")
    cols_aud = st.columns(len(diag["auditoria_polizas"]))
    for idx, aud in enumerate(diag["auditoria_polizas"]):
        with cols_aud[idx]:
            with st.container(border=True):
                st.markdown(f"**{aud['aseguradora']}**")
                st.metric("Suma vs. Valor Real Cubierto", f"{aud['pct_cobertura_infra']:.1f}%")
                ret_anual_total = (
                    aud["deducible_anual"]
                    + aud["costo_exclusiones_anual"]
                    + aud["costo_bienes_no_cub_anual"]
                    + aud["penalizacion_infra_anual"]
                    + aud["exceso_anual"]
                )
                st.metric("Retención anual esperada", fmt2(ret_anual_total))
                st.metric("Ratio Recup. / Prima Neta", f"{aud['loss_ratio_implicito']:.0f}%")
                st.caption(f"Eventos absorbidos por deducible: {aud['pct_absorbido_global']:.0f}% · Límite RC: {fmt(aud['rc_limite'])}")

    st.divider()
    st.subheader("5 · Simulador interactivo de siniestro puntual")
    pel = st.selectbox("Peligro del siniestro", list(ss.priors.index))
    dano = st.slider("Daño sobre el patrimonio total (%)", 1, 100, 10)
    perdida = val_sim * dano / 100.0
    st.write(f"Pérdida bruta simulada: **{fmt2(perdida)}**")
    filas = []
    for _, p in polizas.iterrows():
        esc = m.escenario(matriz_activa[matriz_activa.aseguradora == p["aseguradora"]], p["suma_asegurada"], pel, perdida, perfil=ss.perfil, row_poliza=p)
        filas.append({
            "aseguradora": p["aseguradora"],
            "¿Cubierto?": "Sí" if esc["cubre"] else "NO",
            "Paga la aseguradora": esc["pagado"],
            "Deducible": esc["deducible"],
            "Castigo infraseguro": esc["infraseguro"],
            "Bienes no cubiertos": esc["no_cubierto_bienes"],
            "Total queda al cliente": esc["retenido"],
        })
    st.dataframe(
        pd.DataFrame(filas).style.format({
            "Paga la aseguradora": "{:,.0f}",
            "Deducible": "{:,.0f}",
            "Castigo infraseguro": "{:,.0f}",
            "Bienes no cubiertos": "{:,.0f}",
            "Total queda al cliente": "{:,.0f}",
        }),
        width="stretch",
    )

# ==================== PESTAÑA 6: SUPUESTOS TÉCNICOS ====================
with t6:
    st.subheader("Rangos por peligro: mínimo, más probable y máximo")
    c_b1, c_b2 = st.columns([2, 1])
    ss.bloquear_priors = c_b1.checkbox(
        "🔒 Bloquear ajustes manuales (evita que la Pestaña 1 sobrescriba esta tabla)",
        value=ss.bloquear_priors,
    )
    if c_b2.button("🔄 Recalcular desde Perfil (Pestaña 1)", use_container_width=True):
        ss.bloquear_priors = False
        ss.priors = m.calibrar_perfil(ss.perfil)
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