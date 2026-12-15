"""Barra lateral: privacidad, expedientes JSON, parámetros de simulación y pesos TOPSIS."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

import streamlit as st

from riesgo.core import exportar_expediente
from riesgo.ui.estado import (
    CARPETA_EXP, anonimizar_activo, aplicar_expediente,
    listar_expedientes_locales, nuevo_cliente, reset, slug,
)


@dataclass(frozen=True)
class ConfigSimulacion:
    horizonte: int
    sims: int
    seed: int
    draws: int
    aversion: float
    pesos_topsis: dict[str, tuple[int, str]]


def render_sidebar() -> ConfigSimulacion:
    ss = st.session_state
    with st.sidebar:
        st.header("Privacidad y Expedientes")
        nombre_slug = slug(ss.perfil["cliente"])
        json_actual = exportar_expediente(
            ss.perfil, ss.get("polizas_actual", ss.polizas_base),
            ss.get("matriz_actual", ss.matriz_base), ss.priors, ss.bloquear_priors,
        )

        c1, c2 = st.columns(2)
        c1.button("🆕 Nuevo cliente", on_click=nuevo_cliente, width="stretch")
        if c2.button("🎭 Anonimizar", on_click=anonimizar_activo, width="stretch", help="Oculta nombre del cliente y aseguradoras"):
            st.toast("Datos identificativos anonimizados en pantalla", icon="🛡️")

        st.download_button(
            "⬇️ Descargar expediente (.json)", data=json_actual,
            file_name=f"expediente_{nombre_slug}.json", mime="application/json", width="stretch",
            help="Guarda el expediente en tu dispositivo sin dejar copia en el servidor.",
        )

        up_json = st.file_uploader("Cargar expediente (.json)", type="json", key="up_exp")
        if up_json is not None and st.button("📂 Abrir expediente cargado", width="stretch"):
            try:
                aplicar_expediente(up_json.getvalue().decode("utf-8"))
                st.rerun()
            except Exception as e:
                st.error(f"No se pudo leer el expediente: {e}")

        if st.checkbox("Habilitar cartera en disco local (solo PC personal)", value=False, help="Mantener desactivado en servidores compartidos o nube."):
            CARPETA_EXP.mkdir(parents=True, exist_ok=True)
            if st.button("💾 Guardar en carpeta local", width="stretch"):
                (CARPETA_EXP / f"{nombre_slug}.json").write_text(json_actual, encoding="utf-8")
                st.toast(f"Guardado localmente: {nombre_slug}.json", icon="✅")

            guardados = listar_expedientes_locales()
            if guardados:
                sel_exp = st.selectbox("📂 Expedientes en este equipo", guardados, key="sel_cartera")
                cc1, cc2 = st.columns([3, 1])
                if cc1.button("Abrir seleccionado", width="stretch"):
                    try:
                        aplicar_expediente((CARPETA_EXP / sel_exp).read_text(encoding="utf-8"))
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error al abrir: {e}")
                if cc2.button("🗑️", help="Eliminar expediente seleccionado", width="stretch"):
                    (CARPETA_EXP / sel_exp).unlink(missing_ok=True)
                    st.rerun()
                if st.button("🧹 Purgar todos los expedientes locales", width="stretch"):
                    shutil.rmtree(CARPETA_EXP, ignore_errors=True)
                    st.rerun()

        with st.expander("🔒 Términos de Privacidad y Uso"):
            st.markdown(
                "- **Procesamiento en memoria (RAM):** PDFs y montos se procesan solo en sesión activa.\n"
                "- **Cero retención en la nube:** No se conservan archivos de clientes entre sesiones.\n"
                "- **Responsabilidad del usuario:** Usa **🎭 Anonimizar** al compartir pantalla y no subas `.json`/`.pdf` reales.\n"
                "- **Alcance técnico:** Apoyo cuantitativo; no sustituye suscripción ni dictamen actuarial certificado."
            )

        st.divider()
        st.header("Parámetros de simulación")
        H = st.slider("Horizonte del contrato (años)", 1, 5, 1, help="Costo total acumulado en 1 a 5 años (prima constante).")
        sims = st.select_slider("Precisión de simulación (escenarios)", [5000, 20000, 50000], 20000)
        seed = int(st.number_input("Semilla", value=42, step=1))
        draws = st.select_slider("Corridas de incertidumbre", [100, 200, 400], 200)
        aversion = st.slider("Aversión a la cola", 0.0, 1.0, 0.25, 0.05)

        st.header("Pesos de decisión (TOPSIS)")
        pesos = {
            "Costo total esperado": (st.slider("Costo total", 0, 10, 6), "min"),
            "TVaR95 retenido": (st.slider("Riesgo de cola retenido", 0, 10, 3), "min"),
            "rc_limite": (st.slider("Límite de responsabilidad civil", 0, 10, 2), "max"),
            "solidez": (st.slider("Solidez financiera", 0, 10, 2), "max"),
            "servicio": (st.slider("Servicio / pago de siniestros", 0, 10, 2), "max"),
        }
        st.button("Restablecer ejemplo inicial", on_click=reset, width="stretch")

    return ConfigSimulacion(H, int(sims), seed, int(draws), float(aversion), pesos)
