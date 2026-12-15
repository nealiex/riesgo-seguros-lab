"""Simulación Monte Carlo (Poisson-Gamma + Beta/total) e incertidumbre Beta-PERT."""

from __future__ import annotations

import numpy as np
import pandas as pd

from riesgo.core.catalogos import ALPHA_SEVERIDAD, DISP, PELIGROS_CLIMA, TOPE
from riesgo.core.liquidacion import comparar


def priors_puntuales(rangos: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"freq_anual": rangos["freq_prob"], "dano_medio": rangos["dano_prob"], "prob_total": rangos["ptot_prob"]})


def simular(valor: float, priors: pd.DataFrame, anios: int = 20000, seed: int = 42) -> pd.DataFrame:
    """Genera eventos anuales simulados por peligro con correlación climática."""
    rng = np.random.default_rng(seed)
    filas = []
    shock_clima = rng.gamma(1.0 / DISP, DISP, anios)

    for nombre, r in priors.iterrows():
        shock_propio = rng.gamma(1.0 / DISP, DISP, anios)
        shock = (0.60 * shock_clima + 0.40 * shock_propio) if nombre in PELIGROS_CLIMA else shock_propio
        n = rng.poisson(float(r["freq_anual"]) * shock)
        tot = int(n.sum())
        if tot == 0:
            continue

        ptot = float(np.clip(r["prob_total"], 0.0, 0.95))
        dano_med = float(r["dano_medio"])
        mu_cond = (dano_med - 0.80 * ptot) / max(1.0 - ptot, 0.05)
        y_bar = float(np.clip(max(mu_cond, 0.25 * dano_med), 1e-5, 0.92 * TOPE)) / TOPE
        parcial = TOPE * rng.beta(ALPHA_SEVERIDAD, ALPHA_SEVERIDAD * (1.0 - y_bar) / y_bar, tot)
        d = np.where(rng.random(tot) < ptot, rng.uniform(TOPE, 1.0, tot), parcial)
        filas.append(pd.DataFrame({"anio": np.repeat(np.arange(anios), n), "peligro": nombre, "perdida": d * valor}))

    if not filas:
        return pd.DataFrame({"anio": np.array([], int), "peligro": np.array([], str), "perdida": np.array([], float)})
    return pd.concat(filas, ignore_index=True)


def _pert(rng: np.random.Generator, a: float, b: float, c: float, lamb: float = 4.0) -> float:
    lo, mo, hi = sorted([float(a), float(b), float(c)])
    if hi - lo < 1e-12:
        return mo
    return float(lo + rng.beta(1.0 + lamb * (mo - lo) / (hi - lo), 1.0 + lamb * (hi - mo) / (hi - lo)) * (hi - lo))


def muestrear_priors(rangos: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    d = {
        n: [_pert(rng, r["freq_min"], r["freq_prob"], r["freq_max"]), _pert(rng, r["dano_min"], r["dano_prob"], r["dano_max"]), _pert(rng, r["ptot_min"], r["ptot_prob"], r["ptot_max"])]
        for n, r in rangos.iterrows()
    }
    return pd.DataFrame.from_dict(d, orient="index", columns=["freq_anual", "dano_medio", "prob_total"])


def con_incertidumbre(
    valor: float, rangos: pd.DataFrame, polizas: pd.DataFrame, matriz: pd.DataFrame,
    draws: int = 200, anios: int = 2000, aversion: float = 0.25, horizonte: int = 1,
    seed: int = 7, perfil: dict | None = None,
) -> pd.DataFrame:
    """Evalúa sensibilidad del costo total y AAL muestreando priors con Beta-PERT."""
    rng = np.random.default_rng(seed)
    filas = []
    for i in range(draws):
        ev = simular(valor, muestrear_priors(rangos, rng), anios, int(rng.integers(1_000_000_000)))
        aal = np.bincount(ev["anio"].values, weights=ev["perdida"].values, minlength=anios)
        aal_mean, aal_p99 = float(aal.mean()), float(np.quantile(aal, 0.99))
        res, _ = comparar(ev, polizas, matriz, anios, aversion, horizonte, perfil=perfil)
        for _, r in res.iterrows():
            filas.append({
                "corrida": i, "aseguradora": r["aseguradora"],
                "Costo total esperado": r["Costo total esperado"],
                "Retención esperada": r["Retención esperada"],
                "AAL": aal_mean, "p99": aal_p99,
            })
    return pd.DataFrame(filas)


def resumen_incertidumbre(inc: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    cost = inc.pivot(index="corrida", columns="aseguradora", values="Costo total esperado")
    q = cost.quantile([0.1, 0.5, 0.9]).T
    q.columns = ["p10", "mediana", "p90"]
    q["Prob. de ser la más barata"] = cost.idxmin(axis=1).value_counts(normalize=True).reindex(q.index).fillna(0.0)
    return cost, q
