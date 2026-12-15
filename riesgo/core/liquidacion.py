"""Liquidación de siniestros, deducibles, comparación multi-horizonte y TOPSIS."""

from __future__ import annotations

import numpy as np
import pandas as pd

from riesgo.core.perfil import valor_bienes_cubiertos, valor_total_patrimonio


def tvar(x: np.ndarray, p: float = 0.95) -> float:
    """Tail Value at Risk al nivel `p` con interpolación exacta en el cuantil."""
    if len(x) == 0:
        return 0.0
    xs = np.sort(np.asarray(x, dtype=float))
    n = len(xs)
    idx = p * n
    k = int(np.floor(idx))
    if k >= n:
        return float(xs[-1])
    frac = idx - k
    return float(((1.0 - frac) * xs[k] + xs[k + 1 :].sum()) / ((1.0 - p) * n))


def calcular_deducible(r: pd.Series, perdida: np.ndarray, suma: float) -> np.ndarray:
    """Deducible en escala porcentual 0-100 con soporte de umbral escalonado."""
    tramo = lambda pl, ps, mn: np.maximum(float(mn), np.maximum((float(pl) / 100.0) * perdida, (float(ps) / 100.0) * suma))
    d = tramo(r["pct_perdida"], r["pct_suma"], r["minimo"])
    umbral = float(r.get("umbral_perdida", 0.0))
    if umbral > 0:
        d = np.where(perdida > umbral, tramo(r.get("pct_perdida_arriba", 0.0), r.get("pct_suma_arriba", 0.0), r.get("minimo_arriba", 0.0)), d)
    return d


def punto_disparo(r: pd.Series, suma: float, share_bienes: float = 1.0, factor_infra: float = 1.0) -> float | None:
    """Pérdida bruta exacta a partir de la cual la aseguradora indemniza > $0."""
    sb, fi = float(share_bienes), float(factor_infra)
    eff = sb * fi
    if not bool(r["cubre"]) or eff <= 0:
        return None

    pl, ps, mn = float(r["pct_perdida"]) / 100.0, float(r["pct_suma"]) / 100.0, float(r["minimo"])
    um = float(r.get("umbral_perdida", 0.0))
    if fi > pl:
        trig = max(mn, ps * suma) / eff
        if um <= 0 or (trig * sb) <= um:
            return float(trig)

    if um > 0:
        pla = float(r.get("pct_perdida_arriba", 0.0)) / 100.0
        psa = float(r.get("pct_suma_arriba", 0.0)) / 100.0
        mna = float(r.get("minimo_arriba", 0.0))
        if fi > pla:
            return float(max(um / sb, max(mna, psa * suma) / eff))
    return None


def liquidar(
    matriz: pd.DataFrame, suma: float, peligro: np.ndarray, perdida: np.ndarray,
    val_total: float | None = None, val_cubierto_real: float | None = None,
) -> dict:
    """Aplica cobertura por peligro, alcance de bienes, infraseguro proporcional y deducible."""
    if val_total is not None and val_cubierto_real is not None and val_total > 0:
        share_bienes = float(np.clip(val_cubierto_real / val_total, 0.0, 1.0))
        factor_infra = float(np.clip(suma / max(val_cubierto_real, 1e-6), 0.0, 1.0)) if val_cubierto_real > 0 else 1.0
    else:
        share_bienes, factor_infra = 1.0, 1.0

    cub = np.zeros(len(perdida), dtype=bool)
    ded = np.zeros(len(perdida), dtype=float)
    perdida_bienes = perdida * share_bienes
    for _, r in matriz.iterrows():
        mk = peligro == r["peligro"]
        if mk.any():
            cub[mk] = bool(r["cubre"])
            ded[mk] = calcular_deducible(r, perdida_bienes[mk], suma)

    perdida_cub = np.where(cub, perdida_bienes, 0.0)
    perdida_aj = perdida_cub * factor_infra
    return {
        "cubre": cub,
        "pagado": np.where(cub, np.clip(perdida_aj - ded, 0.0, suma), 0.0),
        "no_cubierto": np.where(~cub, perdida, 0.0),
        "no_cubierto_bienes": np.where(cub, perdida * (1.0 - share_bienes), 0.0),
        "infraseguro": perdida_cub - perdida_aj,
        "deducible": np.where(cub, np.minimum(ded, perdida_aj), 0.0),
        "exceso": np.where(cub, np.maximum(perdida_aj - ded - suma, 0.0), 0.0),
        "share_bienes": share_bienes,
        "factor_infra": factor_infra,
    }


def _agregar_horizonte(ret_anual: np.ndarray, horizonte: int) -> np.ndarray:
    """Agrega pérdidas anuales en bloques independientes de `horizonte` años."""
    if horizonte <= 1 or len(ret_anual) < horizonte:
        return ret_anual * max(horizonte, 1)
    n_bloques = len(ret_anual) // horizonte
    return ret_anual[: n_bloques * horizonte].reshape(n_bloques, horizonte).sum(axis=1)


def comparar(
    ev: pd.DataFrame, polizas: pd.DataFrame, matriz: pd.DataFrame, anios: int,
    aversion: float = 0.25, horizonte: int = 1, perfil: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evalúa el costo total esperado y retención por peligro en `horizonte` años."""
    H = max(int(horizonte), 1)
    filas, por_peligro = [], {}
    per, pel, anios_ev = ev["perdida"].values, ev["peligro"].values, ev["anio"].values
    val_tot = valor_total_patrimonio(perfil) if perfil is not None else None

    for _, p in polizas.iterrows():
        aseg = p["aseguradora"]
        sub = matriz[matriz["aseguradora"] == aseg]
        val_cub = valor_bienes_cubiertos(perfil, p) if perfil is not None else None
        liq = liquidar(sub, float(p["suma_asegurada"]), pel, per, val_total=val_tot, val_cubierto_real=val_cub)

        ret = per - liq["pagado"]
        ret_a = np.bincount(anios_ev, weights=ret, minlength=anios)
        ret_h = _agregar_horizonte(ret_a, H)
        m_ret, tvar_h, prima_h = float(ret_a.mean() * H), tvar(ret_h), float(p["prima_total"]) * H
        cola = aversion * max(tvar_h - float(ret_h.mean()), 0.0)

        filas.append({
            "aseguradora": aseg,
            "Prima": prima_h,
            "Deducible": liq["deducible"].sum() / anios * H,
            "No cubierto (peligros excluidos)": liq["no_cubierto"].sum() / anios * H,
            "No cubierto (bienes sin cobertura)": liq["no_cubierto_bienes"].sum() / anios * H,
            "Penalización por infraseguro": liq["infraseguro"].sum() / anios * H,
            "Exceso sobre suma asegurada": liq["exceso"].sum() / anios * H,
            "Costo de cola": cola,
            "Retención esperada": m_ret,
            "TVaR95 retenido": tvar_h,
            "Recuperación esperada": liq["pagado"].sum() / anios * H,
            "Costo total esperado": prima_h + m_ret + cola,
            "rc_limite": float(p["rc_limite"]),
            "solidez": float(p["solidez"]),
            "servicio": float(p["servicio"]),
        })
        por_peligro[aseg] = pd.Series(ret).groupby(pel).sum() / anios * H
    return pd.DataFrame(filas), pd.DataFrame(por_peligro).fillna(0.0)


def topsis(df: pd.DataFrame, pesos: dict[str, tuple[float, str]]) -> np.ndarray:
    """Ranking multicriterio TOPSIS; devuelve puntaje en [0, 1] por alternativa."""
    cols = list(pesos)
    X = df[cols].astype(float).values
    X = X / np.sqrt((X**2).sum(0) + 1e-12)
    w = np.array([pesos[c][0] for c in cols], dtype=float)
    V = X * (w / max(w.sum(), 1e-12))
    mejor = np.array([V[:, j].max() if pesos[c][1] == "max" else V[:, j].min() for j, c in enumerate(cols)])
    peor = np.array([V[:, j].min() if pesos[c][1] == "max" else V[:, j].max() for j, c in enumerate(cols)])
    dm, dp = np.sqrt(((V - mejor) ** 2).sum(1)), np.sqrt(((V - peor) ** 2).sum(1))
    return dp / (dm + dp + 1e-12)


def escenario(
    matriz: pd.DataFrame, suma: float, peligro: str, perdida: float,
    perfil: dict | None = None, row_poliza: pd.Series | None = None,
) -> dict:
    """Simula la liquidación de un siniestro puntual."""
    val_tot = valor_total_patrimonio(perfil) if perfil is not None else None
    val_cub = valor_bienes_cubiertos(perfil, row_poliza) if (perfil is not None and row_poliza is not None) else None
    liq = liquidar(matriz, float(suma), np.array([peligro]), np.array([float(perdida)]), val_total=val_tot, val_cubierto_real=val_cub)
    pagado = float(liq["pagado"][0])
    return {
        "pagado": pagado,
        "retenido": float(perdida) - pagado,
        "cubre": bool(liq["cubre"][0]),
        "deducible": float(liq["deducible"][0]),
        "infraseguro": float(liq["infraseguro"][0]),
        "no_cubierto_bienes": float(liq["no_cubierto_bienes"][0]),
        "exceso": float(liq["exceso"][0]),
    }
