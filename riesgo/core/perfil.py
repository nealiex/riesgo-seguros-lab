"""Perfil de riesgo del cliente, valoración patrimonial y autocalibración de priors."""

from __future__ import annotations

import numpy as np
import pandas as pd

from riesgo.core.catalogos import (
    GIROS, MACRO_ZONAS, MICRO_ZONAS, PELIGROS_DEFECTO,
    PELIGROS_INDEX, PROTECCIONES_CONFIG, SISTEMAS_ESTRUCTURALES, TIPOS_TECHO,
)


def perfil_defecto() -> dict:
    """Perfil sintético de demostración sin datos reales de clientes."""
    return {
        "cliente": "Empresa Ejemplo S.A.",
        "moneda": "USD",
        "tc": 26.0,
        "val_edificio": 250000.0,
        "val_inventario": 0.0,
        "val_mobiliario": 0.0,
        "val_lucro": 0.0,
        "giro": "Comercio minorista general",
        "macro_zona": next(iter(MACRO_ZONAS)),
        "micro_zona": next(iter(MICRO_ZONAS)),
        "techo": next(iter(TIPOS_TECHO)),
        "estructura": next(iter(SISTEMAS_ESTRUCTURALES)),
        "protecciones": {k: (k in ("extintores", "drenajes")) for k in PROTECCIONES_CONFIG},
    }


def valor_total_patrimonio(perfil: dict) -> float:
    return float(sum(perfil.get(k, 0.0) for k in ("val_edificio", "val_inventario", "val_mobiliario", "val_lucro")))


def valor_bienes_cubiertos(perfil: dict, row_poliza: pd.Series) -> float:
    return (
        (float(perfil.get("val_edificio", 0.0)) if bool(row_poliza.get("cubre_edificio", True)) else 0.0)
        + (float(perfil.get("val_inventario", 0.0) + perfil.get("val_mobiliario", 0.0)) if bool(row_poliza.get("cubre_contenidos", False)) else 0.0)
        + (float(perfil.get("val_lucro", 0.0)) if bool(row_poliza.get("cubre_lucro", False)) else 0.0)
    )


def factores_alcance(perfil: dict | None, row_poliza: pd.Series | None, suma: float) -> tuple[float, float]:
    """Devuelve `(share_bienes, factor_infra)` en [0, 1] para una póliza frente al perfil."""
    if perfil is None or row_poliza is None:
        return 1.0, 1.0
    val_tot = valor_total_patrimonio(perfil)
    if val_tot <= 0:
        return 1.0, 1.0
    val_cub = valor_bienes_cubiertos(perfil, row_poliza)
    share = float(np.clip(val_cub / val_tot, 0.0, 1.0))
    infra = float(np.clip(suma / max(val_cub, 1e-6), 0.0, 1.0)) if val_cub > 0 else 1.0
    return share, infra


def calibrar_perfil(perfil: dict) -> pd.DataFrame:
    """Genera la tabla de rangos (min, prob, max) calibrada al perfil y sus protecciones."""
    p = PELIGROS_DEFECTO.copy()
    inc, exp, ag1, ag2, ele, sis, hur, inu, _ = PELIGROS_INDEX

    g = GIROS.get(perfil.get("giro", ""), {})
    mz = MACRO_ZONAS.get(perfil.get("macro_zona", ""), next(iter(MACRO_ZONAS.values())))
    uz = MICRO_ZONAS.get(perfil.get("micro_zona", ""), next(iter(MICRO_ZONAS.values())))
    tc = TIPOS_TECHO.get(perfil.get("techo", ""), {})
    es = SISTEMAS_ESTRUCTURALES.get(perfil.get("estructura", ""), {})
    pr = perfil.get("protecciones", {})

    p.loc[sis] = [mz["sis_f"], mz["sis_d"] * es.get("sis_d", 1.0), mz["sis_p"] * es.get("sis_p", 1.0)]
    p.loc[hur] = [mz["hur_f"] * uz.get("hur_f_mult", 1.0), mz["hur_d"] * tc.get("hur_d", 1.0) * es.get("hur_d", 1.0), mz["hur_p"] * tc.get("hur_p", 1.0)]
    p.loc[inu] = [uz["inu_f"], uz["inu_d"], uz["inu_p"]]

    p.loc[inc, "freq_anual"] *= g.get("inc_f", 1.0)
    p.loc[inc, "dano_medio"] *= g.get("inc_d", 1.0) * tc.get("inc_d", 1.0) * es.get("inc_d", 1.0)
    p.loc[inc, "prob_total"] *= g.get("inc_p", 1.0) * es.get("inc_p", 1.0)
    p.loc[exp, "freq_anual"] *= g.get("exp_f", 1.0)
    p.loc[ag1, "freq_anual"] *= g.get("ag1_f", 1.0)
    p.loc[ag2, "freq_anual"] *= mz.get("ag2_f", 1.0) * uz.get("ag2_f_mult", 1.0)
    p.loc[ag2, "dano_medio"] *= tc.get("ag2_d", 1.0)
    p.loc[ele, "freq_anual"] *= g.get("ele_f", 1.0)

    for clave, (_, ajustes) in PROTECCIONES_CONFIG.items():
        if pr.get(clave):
            for idx_pel, col, mult in ajustes:
                p.loc[PELIGROS_INDEX[idx_pel], col] *= mult

    p["freq_anual"] = np.maximum(p["freq_anual"], 0.0005)
    p["dano_medio"] = np.maximum(p["dano_medio"], 0.0030)

    r = pd.DataFrame(
        {
            "freq_min": p.freq_anual * 0.45, "freq_prob": p.freq_anual, "freq_max": p.freq_anual * 2.10,
            "dano_min": p.dano_medio * 0.50, "dano_prob": p.dano_medio, "dano_max": np.minimum(p.dano_medio * 2.10, 0.55),
            "ptot_min": p.prob_total * 0.30, "ptot_prob": p.prob_total, "ptot_max": np.where(p.prob_total > 0, np.minimum(p.prob_total * 2.80, 0.20), 0.002),
        },
        index=p.index,
    )
    r.index.name = "peligro"
    return r.round(5)


PELIGROS_RANGO = calibrar_perfil(perfil_defecto())
