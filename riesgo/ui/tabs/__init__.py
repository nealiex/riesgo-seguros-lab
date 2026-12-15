"""Vistas por pestaña de la aplicación Streamlit."""

from riesgo.ui.tabs.comparacion import render_tab_comparacion
from riesgo.ui.tabs.cotizaciones import render_tab_cotizaciones
from riesgo.ui.tabs.perdida import render_tab_perdida
from riesgo.ui.tabs.perfil import render_tab_perfil
from riesgo.ui.tabs.presentacion import render_tab_presentacion
from riesgo.ui.tabs.supuestos import render_tab_supuestos

__all__ = [
    "render_tab_comparacion",
    "render_tab_cotizaciones",
    "render_tab_perdida",
    "render_tab_perfil",
    "render_tab_presentacion",
    "render_tab_supuestos",
]
