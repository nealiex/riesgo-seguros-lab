"""Catálogos actuariales, parámetros base y tablas calibradas para Honduras."""

from __future__ import annotations

import pandas as pd

ALPHA_SEVERIDAD, TOPE, DISP = 0.75, 0.60, 0.50

PELIGROS_CLIMA = {"Huracán / viento / granizo", "Inundación", "Agua: lluvia / filtración / aguas negras"}

PELIGROS_INDEX = [
    "Incendio / rayo",
    "Explosión",
    "Agua: tuberías / tanques / derrames",
    "Agua: lluvia / filtración / aguas negras",
    "Daño eléctrico",
    "Sismo",
    "Huracán / viento / granizo",
    "Inundación",
    "Daño malicioso / motín / colisión",
]

PELIGROS_DEFECTO = pd.DataFrame(
    {
        "freq_anual": [0.015, 0.002, 0.080, 0.055, 0.045, 0.012, 0.040, 0.010, 0.020],
        "dano_medio": [0.030, 0.080, 0.012, 0.012, 0.010, 0.060, 0.025, 0.030, 0.010],
        "prob_total": [0.030, 0.050, 0.000, 0.000, 0.000, 0.020, 0.002, 0.005, 0.000],
    },
    index=pd.Index(PELIGROS_INDEX, name="peligro"),
)

COLS_MATRIZ = [
    "aseguradora", "moneda", "peligro", "cubre", "pct_perdida", "pct_suma", "minimo",
    "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba",
]
COLS_POLIZAS = [
    "aseguradora", "moneda", "prima_neta", "prima_total", "suma_asegurada", "rc_limite",
    "cubre_edificio", "cubre_contenidos", "cubre_lucro", "solidez", "servicio",
]

GIROS: dict[str, dict[str, float]] = {
    "Oficinas / Servicios profesionales / Clínicas": {"inc_f": 0.65, "inc_d": 0.75, "exp_f": 0.50, "ele_f": 0.85},
    "Comercio minorista general": {"inc_f": 1.00, "inc_d": 1.00, "exp_f": 0.80, "ele_f": 1.00},
    "Venta o bodega de mobiliario, madera, papel o textiles": {"inc_f": 1.25, "inc_d": 1.35, "inc_p": 1.50, "exp_f": 1.00, "ele_f": 1.00},
    "Supermercado / Abarrotería / Cadena de frío": {"inc_f": 1.15, "inc_d": 1.15, "exp_f": 1.20, "ele_f": 1.45, "ag1_f": 1.30},
    "Restaurante / Panadería / Cocina industrial": {"inc_f": 1.80, "inc_d": 1.25, "exp_f": 2.50, "ele_f": 1.25, "ag1_f": 1.20},
    "Taller / Manufactura ligera / Imprenta": {"inc_f": 1.60, "inc_d": 1.30, "exp_f": 1.80, "ele_f": 1.50},
    "Bodega logística / Almacenamiento general": {"inc_f": 1.10, "inc_d": 1.45, "inc_p": 1.60, "exp_f": 1.00, "ele_f": 0.90},
}

MACRO_ZONAS: dict[str, dict[str, float]] = {
    "Valle Central / Interior (Tegucigalpa, Comayagua, Siguatepeque)": {"sis_f": 0.012, "sis_d": 0.060, "sis_p": 0.020, "hur_f": 0.045, "hur_d": 0.028, "hur_p": 0.002, "ag2_f": 1.15},
    "Costa Norte / Litoral Atlántico (San Pedro Sula, Cortés, La Ceiba, Islas)": {"sis_f": 0.016, "sis_d": 0.070, "sis_p": 0.025, "hur_f": 0.085, "hur_d": 0.055, "hur_p": 0.015, "ag2_f": 1.40},
    "Zona Sur / Pacífico (Choluteca, Valle)": {"sis_f": 0.018, "sis_d": 0.065, "sis_p": 0.022, "hur_f": 0.055, "hur_d": 0.032, "hur_p": 0.004, "ag2_f": 1.20},
    "Occidente (Santa Rosa de Copán, Ocotepeque)": {"sis_f": 0.015, "sis_d": 0.065, "sis_p": 0.022, "hur_f": 0.040, "hur_d": 0.025, "hur_p": 0.002, "ag2_f": 1.10},
}

MICRO_ZONAS: dict[str, dict[str, float]] = {
    "Zona alta / Meseta / Ladera drenada (sin cercanía a cauces)": {"inu_f": 0.004, "inu_d": 0.025, "inu_p": 0.001, "hur_f_mult": 1.10, "ag2_f_mult": 1.15},
    "Zona urbana plana / Drenaje municipal estándar": {"inu_f": 0.012, "inu_d": 0.030, "inu_p": 0.003, "hur_f_mult": 0.95, "ag2_f_mult": 1.00},
    "Cercanía a quebrada o canal (< 200 m)": {"inu_f": 0.028, "inu_d": 0.050, "inu_p": 0.010, "hur_f_mult": 1.00, "ag2_f_mult": 1.25},
    "Llanura aluvial / Ribera de río": {"inu_f": 0.070, "inu_d": 0.090, "inu_p": 0.025, "hur_f_mult": 1.00, "ag2_f_mult": 1.35},
}

TIPOS_TECHO: dict[str, dict[str, float]] = {
    "Lámina metálica / Aluzinc": {"hur_d": 1.05, "hur_p": 1.00, "ag2_d": 1.10, "inc_d": 1.00},
    "Losa de concreto": {"hur_d": 0.45, "hur_p": 0.10, "ag2_d": 0.50, "inc_d": 0.80},
    "Madera / Mixto": {"hur_d": 1.30, "hur_p": 1.50, "ag2_d": 1.35, "inc_d": 1.30},
}

SISTEMAS_ESTRUCTURALES: dict[str, dict[str, float]] = {
    "Concreto / Bloque reforzado": {"sis_d": 0.95, "sis_p": 0.90, "inc_p": 0.90},
    "Mampostería antigua / Mixta": {"sis_d": 1.45, "sis_p": 1.80, "inc_p": 1.25},
    "Nave metálica industrial": {"sis_d": 0.85, "sis_p": 0.75, "hur_d": 1.15, "inc_d": 1.10},
}

# Cada protección define etiqueta y lista de ajustes (índice_peligro, columna, multiplicador)
PROTECCIONES_CONFIG: dict[str, tuple[str, list[tuple[int, str, float]]]] = {
    "extintores": ("Extintores portátiles vigentes y señalizados", [(0, "dano_medio", 0.85), (0, "prob_total", 0.80)]),
    "deteccion": ("Detección de humo / alarma sonora contra incendio", [(0, "dano_medio", 0.78), (0, "prob_total", 0.70), (1, "dano_medio", 0.85)]),
    "rociadores": ("Red húmeda / gabinetes o rociadores (sprinklers)", [(0, "dano_medio", 0.55), (0, "prob_total", 0.35), (2, "freq_anual", 1.05)]),
    "corte_gas": ("Válvulas de cierre rápido / detector de fuga de gas", [(1, "freq_anual", 0.60), (1, "dano_medio", 0.75), (0, "freq_anual", 0.92)]),
    "supresores": ("Supresores de picos / UPS / puesta a tierra certificada", [(4, "freq_anual", 0.68), (4, "dano_medio", 0.80), (0, "freq_anual", 0.92)]),
    "termografia": ("Mantenimiento eléctrico preventivo / termografía", [(4, "freq_anual", 0.72), (0, "freq_anual", 0.85)]),
    "drenajes": ("Limpieza periódica de canales y drenajes pluviales", [(7, "freq_anual", 0.80), (7, "dano_medio", 0.85), (3, "freq_anual", 0.82)]),
    "estibas": ("Mercancía en tarimas/estantes (>15 cm) / muros anti-agua", [(7, "dano_medio", 0.70), (2, "dano_medio", 0.75), (3, "dano_medio", 0.75)]),
    "vigilancia": ("Vigilancia física 24/7, CCTV y control de acceso", [(8, "freq_anual", 0.60), (8, "dano_medio", 0.80), (0, "freq_anual", 0.95)]),
    "cortinas": ("Cortinas metálicas / protección física perimetral", [(8, "freq_anual", 0.70), (8, "dano_medio", 0.75), (6, "dano_medio", 0.90)]),
}

ETIQUETAS_PROTECCIONES: dict[str, str] = {k: v[0] for k, v in PROTECCIONES_CONFIG.items()}

