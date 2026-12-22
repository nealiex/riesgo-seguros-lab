# Simulador Actuarial de Riesgo Patrimonial · Honduras

Plataforma abierta de análisis cuantitativo de riesgo y decisión de aseguramiento (**Todo Riesgo Incendio y líneas aliadas**) calibrada a la exposición geográfica, constructiva y tarifaria de **Honduras**.

## Capacidades principales

* **Simulación Monte Carlo:** Modelación estocástica de frecuencia (Poisson-Gamma con correlación climática) y severidad (Beta parcial + pérdida total) en horizontes de 1 a 5 años.
* **Calibración territorial para Honduras:** Parámetros ajustables por macro-zona (Valle Central, Costa Norte, Zona Sur y Occidente), micro-ubicación hídrica, sistema constructivo y 10 medidas de protección física.
* **Soporte multimoneda nativo (HNL / USD):** Detección automática de cotizaciones en Lempiras o Dólares sin conversión forzada, permitiendo ingresar y comparar ofertas en `HNL`, en `USD` o mezclando ambas monedas en el mismo análisis.
* **Evaluación comparativa de cotizaciones:** Cálculo de deducibles simples y escalonados por peligro, detección de infraseguro y brechas de cobertura, costo total esperado, TVaR95, ranking multicriterio TOPSIS e incertidumbre de parámetros (Beta-PERT).
* **Privacidad por diseño:** Procesamiento en memoria RAM sin retención persistente de expedientes ni cotizaciones en servidores públicos.

## Arquitectura del proyecto

```text
riesgo-seguros-lab/
├── app.py                     # Punto de entrada Streamlit
├── pyproject.toml             # Configuración de pytest
├── requirements.txt           # Dependencias de producción
├── riesgo/
│   ├── core/                  # Núcleo actuarial (independiente de la UI)
│   │   ├── catalogos.py       # Tablas de peligros, giros, zonas y protecciones
│   │   ├── moneda.py          # Normalización multimoneda (HNL / USD) sin perder montos nativos
│   │   ├── perfil.py          # Valoración patrimonial y autocalibración
│   │   ├── liquidacion.py     # Deducibles, infraseguro, TVaR, comparación y TOPSIS
│   │   ├── simulacion.py      # Monte Carlo e incertidumbre Beta-PERT
│   │   ├── auditoria.py       # Auditoría de coherencia, alertas y efectos prácticos
│   │   ├── propuesta.py       # Beneficios y redacción de propuesta comercial
│   │   └── expedientes.py     # Ejemplos sintéticos y persistencia JSON
│   ├── pdf/
│   │   └── extractor.py       # Lectura de cotizaciones PDF en memoria (HNL/USD) y Ollama opcional
│   └── ui/                    # Capa de presentación Streamlit
│       ├── estado.py          # session_state, caché, saneamiento y formato USD/HNL
│       ├── sidebar.py         # Privacidad, expedientes y parámetros globales
│       └── tabs/              # Vistas por pestaña
│           ├── perfil.py      # 1 · Perfil del Cliente
│           ├── cotizaciones.py# 2 · Cotizaciones (HNL / USD) y carga PDF
│           ├── perdida.py     # 3 · Pérdida esperada
│           ├── comparacion.py # 4 · Comparación y robustez
│           ├── presentacion.py# 5 · Presentación Cliente y Coherencia
│           └── supuestos.py   # 6 · Supuestos técnicos
└── tests/                     # Pruebas unitarias y de integración (pytest)
    ├── test_core.py
    ├── test_extractor.py
    └── test_app.py
```

## Ejecución local y pruebas

```bash
pip install -r requirements.txt
streamlit run app.py
```

Para ejecutar la suite de pruebas:

```bash
pip install pytest
pytest
```
