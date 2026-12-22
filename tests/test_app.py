"""Pruebas de integración de la aplicación Streamlit completa."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_app_renderiza_sin_excepciones():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception
    assert len(at.tabs) == 6


def test_app_cambio_moneda_hnl_y_anonimizar():
    at = AppTest.from_file(APP_PATH, default_timeout=60)
    at.run()
    assert not at.exception

    # Cambiar moneda de visualización a HNL (primer selectbox de la Pestaña 1)
    at.selectbox[0].select("HNL").run()
    assert not at.exception
    assert at.session_state.perfil["moneda"] == "HNL"
    assert at.session_state.perfil["val_edificio"] == 250000.0 * 26.0

    # Botón Anonimizar en barra lateral
    btn_anon = next(b for b in at.sidebar.button if "Anonimizar" in b.label)
    btn_anon.click().run()
    assert not at.exception
    assert at.session_state.perfil["cliente"] == "Cliente Confidencial #001"
