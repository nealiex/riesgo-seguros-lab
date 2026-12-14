"""Motor actuarial v3.6: Todo Riesgo Incendio y riesgos asociados, autocalibrable por perfil.
Porcentajes de deducible estandarizados en escala 0-100 (ej. 2.0 = 2%).
Edición con datos de ejemplo anonimizados apta para repositorios públicos."""
import json
import numpy as np
import pandas as pd

ALPHA_SEVERIDAD, TOPE, DISP = 0.75, 0.6, 0.5  # forma Beta parcial, umbral pérdida total, sobredispersión frecuencia
PELIGROS_CLIMA = {
    "Huracán / viento / granizo",
    "Inundación",
    "Agua: lluvia / filtración / aguas negras",
}

PELIGROS_DEFECTO = pd.DataFrame(
    {"freq_anual": [0.015, 0.002, 0.080, 0.055, 0.045, 0.012, 0.040, 0.010, 0.020],
     "dano_medio": [0.030, 0.080, 0.012, 0.012, 0.010, 0.060, 0.025, 0.030, 0.010],
     "prob_total": [0.030, 0.050, 0.000, 0.000, 0.000, 0.020, 0.002, 0.005, 0.000]},
    index=[
        "Incendio / rayo",
        "Explosión",
        "Agua: tuberías / tanques / derrames",
        "Agua: lluvia / filtración / aguas negras",
        "Daño eléctrico",
        "Sismo",
        "Huracán / viento / granizo",
        "Inundación",
        "Daño malicioso / motín / colisión",
    ],
)
PELIGROS_DEFECTO.index.name = "peligro"

GIROS = {
    "Oficinas / Servicios profesionales / Clínicas": {"inc_f": 0.65, "inc_d": 0.75, "exp_f": 0.50, "ele_f": 0.85},
    "Comercio minorista general": {"inc_f": 1.00, "inc_d": 1.00, "exp_f": 0.80, "ele_f": 1.00},
    "Venta o bodega de mobiliario, madera, papel o textiles": {"inc_f": 1.25, "inc_d": 1.35, "inc_p": 1.50, "exp_f": 1.00, "ele_f": 1.00},
    "Supermercado / Abarrotería / Cadena de frío": {"inc_f": 1.15, "inc_d": 1.15, "exp_f": 1.20, "ele_f": 1.45, "ag1_f": 1.30},
    "Restaurante / Panadería / Cocina industrial": {"inc_f": 1.80, "inc_d": 1.25, "exp_f": 2.50, "ele_f": 1.25, "ag1_f": 1.20},
    "Taller / Manufactura ligera / Imprenta": {"inc_f": 1.60, "inc_d": 1.30, "exp_f": 1.80, "ele_f": 1.50},
    "Bodega logística / Almacenamiento general": {"inc_f": 1.10, "inc_d": 1.45, "inc_p": 1.60, "exp_f": 1.00, "ele_f": 0.90},
}

MACRO_ZONAS = {
    "Valle Central / Interior (Tegucigalpa, Comayagua, Siguatepeque)": {
        "sis_f": 0.012, "sis_d": 0.060, "sis_p": 0.020,
        "hur_f": 0.045, "hur_d": 0.028, "hur_p": 0.002, "ag2_f": 1.15,
    },
    "Costa Norte / Litoral Atlántico (San Pedro Sula, Cortés, La Ceiba, Islas)": {
        "sis_f": 0.016, "sis_d": 0.070, "sis_p": 0.025,
        "hur_f": 0.085, "hur_d": 0.055, "hur_p": 0.015, "ag2_f": 1.40,
    },
    "Zona Sur / Pacífico (Choluteca, Valle)": {
        "sis_f": 0.018, "sis_d": 0.065, "sis_p": 0.022,
        "hur_f": 0.055, "hur_d": 0.032, "hur_p": 0.004, "ag2_f": 1.20,
    },
    "Occidente (Santa Rosa de Copán, Ocotepeque)": {
        "sis_f": 0.015, "sis_d": 0.065, "sis_p": 0.022,
        "hur_f": 0.040, "hur_d": 0.025, "hur_p": 0.002, "ag2_f": 1.10,
    },
}

MICRO_ZONAS = {
    "Zona alta / Meseta / Ladera drenada (sin cercanía a cauces)": {
        "inu_f": 0.004, "inu_d": 0.025, "inu_p": 0.001, "hur_f_mult": 1.10, "ag2_f_mult": 1.15,
    },
    "Zona urbana plana / Drenaje municipal estándar": {
        "inu_f": 0.012, "inu_d": 0.030, "inu_p": 0.003, "hur_f_mult": 0.95, "ag2_f_mult": 1.00,
    },
    "Cercanía a quebrada o canal (< 200 m)": {
        "inu_f": 0.028, "inu_d": 0.050, "inu_p": 0.010, "hur_f_mult": 1.00, "ag2_f_mult": 1.25,
    },
    "Llanura aluvial / Ribera de río": {
        "inu_f": 0.070, "inu_d": 0.090, "inu_p": 0.025, "hur_f_mult": 1.00, "ag2_f_mult": 1.35,
    },
}

TIPOS_TECHO = {
    "Lámina metálica / Aluzinc": {"hur_d": 1.05, "hur_p": 1.00, "ag2_d": 1.10, "inc_d": 1.00},
    "Losa de concreto": {"hur_d": 0.45, "hur_p": 0.10, "ag2_d": 0.50, "inc_d": 0.80},
    "Madera / Mixto": {"hur_d": 1.30, "hur_p": 1.50, "ag2_d": 1.35, "inc_d": 1.30},
}

SISTEMAS_ESTRUCTURALES = {
    "Concreto / Bloque reforzado": {"sis_d": 0.95, "sis_p": 0.90, "inc_p": 0.90},
    "Mampostería antigua / Mixta": {"sis_d": 1.45, "sis_p": 1.80, "inc_p": 1.25},
    "Nave metálica industrial": {"sis_d": 0.85, "sis_p": 0.75, "hur_d": 1.15, "inc_d": 1.10},
}

ETIQUETAS_PROTECCIONES = {
    "extintores": "Extintores portátiles vigentes y señalizados",
    "deteccion": "Detección de humo / alarma sonora contra incendio",
    "rociadores": "Red húmeda / gabinetes o rociadores (sprinklers)",
    "corte_gas": "Válvulas de cierre rápido / detector de fuga de gas",
    "supresores": "Supresores de picos / UPS / puesta a tierra certificada",
    "termografia": "Mantenimiento eléctrico preventivo / termografía",
    "drenajes": "Limpieza periódica de canales y drenajes pluviales",
    "estibas": "Mercancía en tarimas/estantes (>15 cm) / muros anti-agua",
    "vigilancia": "Vigilancia física 24/7, CCTV y control de acceso",
    "cortinas": "Cortinas metálicas / protección física perimetral",
}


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
        "macro_zona": "Valle Central / Interior (Tegucigalpa, Comayagua, Siguatepeque)",
        "micro_zona": "Zona alta / Meseta / Ladera drenada (sin cercanía a cauces)",
        "techo": "Lámina metálica / Aluzinc",
        "estructura": "Concreto / Bloque reforzado",
        "protecciones": {
            "extintores": True,
            "deteccion": False,
            "rociadores": False,
            "corte_gas": False,
            "supresores": False,
            "termografia": False,
            "drenajes": True,
            "estibas": False,
            "vigilancia": False,
            "cortinas": False,
        },
    }


def valor_total_patrimonio(perfil: dict) -> float:
    return float(
        perfil.get("val_edificio", 0.0)
        + perfil.get("val_inventario", 0.0)
        + perfil.get("val_mobiliario", 0.0)
        + perfil.get("val_lucro", 0.0)
    )


def valor_bienes_cubiertos(perfil: dict, row_poliza: pd.Series) -> float:
    tot = 0.0
    if bool(row_poliza.get("cubre_edificio", True)):
        tot += float(perfil.get("val_edificio", 0.0))
    if bool(row_poliza.get("cubre_contenidos", False)):
        tot += float(perfil.get("val_inventario", 0.0) + perfil.get("val_mobiliario", 0.0))
    if bool(row_poliza.get("cubre_lucro", False)):
        tot += float(perfil.get("val_lucro", 0.0))
    return tot


def calibrar_perfil(perfil: dict) -> pd.DataFrame:
    """Genera automáticamente la tabla de rangos (min, prob, max) desde el perfil del cliente."""
    p = PELIGROS_DEFECTO.copy()
    inc, exp, ag1, ag2, ele, sis, hur, inu, mal = p.index

    g = GIROS.get(perfil.get("giro", ""), {})
    mz = MACRO_ZONAS.get(perfil.get("macro_zona", ""), MACRO_ZONAS[list(MACRO_ZONAS)[0]])
    uz = MICRO_ZONAS.get(perfil.get("micro_zona", ""), MICRO_ZONAS[list(MICRO_ZONAS)[0]])
    tc = TIPOS_TECHO.get(perfil.get("techo", ""), {})
    es = SISTEMAS_ESTRUCTURALES.get(perfil.get("estructura", ""), {})
    pr = perfil.get("protecciones", {})

    p.loc[sis, ["freq_anual", "dano_medio", "prob_total"]] = [
        mz["sis_f"],
        mz["sis_d"] * es.get("sis_d", 1.0),
        mz["sis_p"] * es.get("sis_p", 1.0),
    ]
    p.loc[hur, ["freq_anual", "dano_medio", "prob_total"]] = [
        mz["hur_f"] * uz.get("hur_f_mult", 1.0),
        mz["hur_d"] * tc.get("hur_d", 1.0) * es.get("hur_d", 1.0),
        mz["hur_p"] * tc.get("hur_p", 1.0),
    ]
    p.loc[inu, ["freq_anual", "dano_medio", "prob_total"]] = [
        uz["inu_f"],
        uz["inu_d"],
        uz["inu_p"],
    ]

    p.loc[inc, "freq_anual"] *= g.get("inc_f", 1.0)
    p.loc[inc, "dano_medio"] *= g.get("inc_d", 1.0) * tc.get("inc_d", 1.0) * es.get("inc_d", 1.0)
    p.loc[inc, "prob_total"] *= g.get("inc_p", 1.0) * es.get("inc_p", 1.0)

    p.loc[exp, "freq_anual"] *= g.get("exp_f", 1.0)
    p.loc[ag1, "freq_anual"] *= g.get("ag1_f", 1.0)
    p.loc[ag2, "freq_anual"] *= mz.get("ag2_f", 1.0) * uz.get("ag2_f_mult", 1.0)
    p.loc[ag2, "dano_medio"] *= tc.get("ag2_d", 1.0)
    p.loc[ele, "freq_anual"] *= g.get("ele_f", 1.0)

    if pr.get("extintores"):
        p.loc[inc, "dano_medio"] *= 0.85
        p.loc[inc, "prob_total"] *= 0.80
    if pr.get("deteccion"):
        p.loc[inc, "dano_medio"] *= 0.78
        p.loc[inc, "prob_total"] *= 0.70
        p.loc[exp, "dano_medio"] *= 0.85
    if pr.get("rociadores"):
        p.loc[inc, "dano_medio"] *= 0.55
        p.loc[inc, "prob_total"] *= 0.35
        p.loc[ag1, "freq_anual"] *= 1.05
    if pr.get("corte_gas"):
        p.loc[exp, "freq_anual"] *= 0.60
        p.loc[exp, "dano_medio"] *= 0.75
        p.loc[inc, "freq_anual"] *= 0.92
    if pr.get("supresores"):
        p.loc[ele, "freq_anual"] *= 0.68
        p.loc[ele, "dano_medio"] *= 0.80
        p.loc[inc, "freq_anual"] *= 0.92
    if pr.get("termografia"):
        p.loc[ele, "freq_anual"] *= 0.72
        p.loc[inc, "freq_anual"] *= 0.85
    if pr.get("drenajes"):
        p.loc[inu, "freq_anual"] *= 0.80
        p.loc[inu, "dano_medio"] *= 0.85
        p.loc[ag2, "freq_anual"] *= 0.82
    if pr.get("estibas"):
        p.loc[inu, "dano_medio"] *= 0.70
        p.loc[ag1, "dano_medio"] *= 0.75
        p.loc[ag2, "dano_medio"] *= 0.75
    if pr.get("vigilancia"):
        p.loc[mal, "freq_anual"] *= 0.60
        p.loc[mal, "dano_medio"] *= 0.80
        p.loc[inc, "freq_anual"] *= 0.95
    if pr.get("cortinas"):
        p.loc[mal, "freq_anual"] *= 0.70
        p.loc[mal, "dano_medio"] *= 0.75
        p.loc[hur, "dano_medio"] *= 0.90

    p["freq_anual"] = np.maximum(p["freq_anual"], 0.0005)
    p["dano_medio"] = np.maximum(p["dano_medio"], 0.0030)

    r = pd.DataFrame(index=p.index)
    r["freq_min"] = p.freq_anual * 0.45
    r["freq_prob"] = p.freq_anual
    r["freq_max"] = p.freq_anual * 2.10

    r["dano_min"] = p.dano_medio * 0.50
    r["dano_prob"] = p.dano_medio
    r["dano_max"] = np.minimum(p.dano_medio * 2.10, 0.55)

    r["ptot_min"] = p.prob_total * 0.30
    r["ptot_prob"] = p.prob_total
    r["ptot_max"] = np.where(p.prob_total > 0, np.minimum(p.prob_total * 2.80, 0.20), 0.002)
    r.index.name = "peligro"
    return r.round(5)


def simular(valor, priors, anios=20000, seed=42):
    rng = np.random.default_rng(seed)
    filas = []
    shock_clima = rng.gamma(1 / DISP, DISP, anios)

    for nombre, r in priors.iterrows():
        shock_propio = rng.gamma(1 / DISP, DISP, anios)
        shock = (0.60 * shock_clima + 0.40 * shock_propio) if nombre in PELIGROS_CLIMA else shock_propio
        n = rng.poisson(r.freq_anual * shock)
        tot = int(n.sum())
        if tot == 0:
            continue

        ptot = float(np.clip(r.prob_total, 0.0, 0.95))
        total = rng.random(tot) < ptot

        mu_cond = (float(r.dano_medio) - 0.80 * ptot) / max(1.0 - ptot, 0.05)
        mu_parc = float(np.clip(max(mu_cond, 0.25 * float(r.dano_medio)), 1e-5, 0.92 * TOPE))
        y_bar = mu_parc / TOPE
        beta_sev = ALPHA_SEVERIDAD * (1.0 - y_bar) / y_bar
        parcial = TOPE * rng.beta(ALPHA_SEVERIDAD, beta_sev, tot)

        d = np.where(total, rng.uniform(TOPE, 1.0, tot), parcial)
        filas.append(pd.DataFrame({"anio": np.repeat(np.arange(anios), n), "peligro": nombre, "perdida": d * valor}))

    if not filas:
        return pd.DataFrame({"anio": np.array([], int), "peligro": np.array([], str), "perdida": np.array([], float)})
    return pd.concat(filas, ignore_index=True)


def _ded(r, perdida, suma):
    """Calcula deducible con pct_perdida y pct_suma en escala 0-100 (ej. 2.0 = 2%)."""
    f = lambda pl, ps, mn: np.maximum(float(mn), np.maximum((float(pl) / 100.0) * perdida, (float(ps) / 100.0) * suma))
    d = f(r.pct_perdida, r.pct_suma, r.minimo)
    if float(r.umbral_perdida) > 0:
        d = np.where(perdida > float(r.umbral_perdida), f(r.pct_perdida_arriba, r.pct_suma_arriba, r.minimo_arriba), d)
    return d


def _punto_disparo(r, suma, share_bienes=1.0, factor_infra=1.0):
    """Calcula la pérdida bruta exacta a partir de la cual la aseguradora empieza a indemnizar (> $0)."""
    if not bool(r["cubre"]):
        return None
    sb = float(share_bienes)
    fi = float(factor_infra)
    eff = sb * fi
    if eff <= 0:
        return None

    pl = float(r["pct_perdida"]) / 100.0
    ps = float(r["pct_suma"]) / 100.0
    mn = float(r["minimo"])
    um = float(r.get("umbral_perdida", 0.0))

    if fi > pl:
        trig_low = max(mn, ps * suma) / eff
        if um <= 0 or (trig_low * sb) <= um:
            return float(trig_low)

    if um > 0:
        pla = float(r.get("pct_perdida_arriba", 0.0)) / 100.0
        psa = float(r.get("pct_suma_arriba", 0.0)) / 100.0
        mna = float(r.get("minimo_arriba", 0.0))
        if fi > pla:
            return float(max(um / sb, max(mna, psa * suma) / eff))

    return None


def liquidar(matriz, suma, peligro, perdida, val_total=None, val_cubierto_real=None):
    """Aplica cobertura por peligro, alcance de bienes, regla proporcional de infraseguro y deducible."""
    if val_total is not None and val_cubierto_real is not None and val_total > 0:
        share_bienes = float(np.clip(val_cubierto_real / val_total, 0.0, 1.0))
        factor_infra = float(np.clip(suma / max(val_cubierto_real, 1e-6), 0.0, 1.0)) if val_cubierto_real > 0 else 1.0
    else:
        share_bienes = 1.0
        factor_infra = 1.0

    n = len(perdida)
    cub = np.zeros(n, bool)
    ded = np.zeros(n)
    perdida_bienes_bruta = perdida * share_bienes
    for _, r in matriz.iterrows():
        mk = peligro == r["peligro"]
        if mk.any():
            cub[mk] = bool(r["cubre"])
            ded[mk] = _ded(r, perdida_bienes_bruta[mk], suma)

    perdida_bienes_cub = np.where(cub, perdida_bienes_bruta, 0.0)
    no_cub_bienes = np.where(cub, perdida * (1.0 - share_bienes), 0.0)
    perdida_ajustada = perdida_bienes_cub * factor_infra
    penalizacion_infra = perdida_bienes_cub - perdida_ajustada

    pagado = np.where(cub, np.clip(perdida_ajustada - ded, 0.0, suma), 0.0)
    ded_efectivo = np.where(cub, np.minimum(ded, perdida_ajustada), 0.0)
    exceso = np.where(cub, np.maximum(perdida_ajustada - ded - suma, 0.0), 0.0)
    no_cub_peligro = np.where(~cub, perdida, 0.0)

    return {
        "cubre": cub,
        "pagado": pagado,
        "no_cubierto": no_cub_peligro,
        "no_cubierto_bienes": no_cub_bienes,
        "infraseguro": penalizacion_infra,
        "deducible": ded_efectivo,
        "exceso": exceso,
        "share_bienes": share_bienes,
        "factor_infra": factor_infra,
    }


def tvar(x, p=0.95):
    if len(x) == 0:
        return 0.0
    xs = np.sort(np.asarray(x, dtype=float))
    n = len(xs)
    idx = p * n
    k = int(np.floor(idx))
    if k >= n:
        return float(xs[-1])
    frac = idx - k
    tail_sum = (1.0 - frac) * xs[k] + xs[k + 1 :].sum()
    return float(tail_sum / ((1.0 - p) * n))


def comparar(ev, polizas, matriz, anios, aversion=0.25, horizonte=1, perfil=None):
    """Costo total esperado en `horizonte` años de contrato (prima constante, sin inflación)."""
    H = max(int(horizonte), 1)
    filas, por_peligro = [], {}
    per, pel = ev["perdida"].values, ev["peligro"].values
    val_tot = valor_total_patrimonio(perfil) if perfil is not None else None

    for _, p in polizas.iterrows():
        sub = matriz[matriz["aseguradora"] == p["aseguradora"]]
        val_cub = valor_bienes_cubiertos(perfil, p) if perfil is not None else None
        L = liquidar(sub, p["suma_asegurada"], pel, per, val_total=val_tot, val_cubierto_real=val_cub)
        ret = per - L["pagado"]
        ret_a = np.bincount(ev["anio"].values, weights=ret, minlength=anios)
        if H == 1 or anios < H:
            ret_h = ret_a * H
        else:
            ret_h = np.lib.stride_tricks.sliding_window_view(ret_a, H).sum(axis=1)
        m_ret = float(ret_a.mean() * H)
        cola = aversion * max(tvar(ret_h) - float(ret_h.mean()), 0.0)
        filas.append({
            "aseguradora": p["aseguradora"],
            "Prima": p["prima_total"] * H,
            "Deducible": L["deducible"].sum() / anios * H,
            "No cubierto (peligros excluidos)": L["no_cubierto"].sum() / anios * H,
            "No cubierto (bienes sin cobertura)": L["no_cubierto_bienes"].sum() / anios * H,
            "Penalización por infraseguro": L["infraseguro"].sum() / anios * H,
            "Exceso sobre suma asegurada": L["exceso"].sum() / anios * H,
            "Costo de cola": cola,
            "Retención esperada": m_ret,
            "TVaR95 retenido": tvar(ret_h),
            "Recuperación esperada": L["pagado"].sum() / anios * H,
            "Costo total esperado": p["prima_total"] * H + m_ret + cola,
            "rc_limite": p["rc_limite"],
            "solidez": p["solidez"],
            "servicio": p["servicio"],
        })
        por_peligro[p["aseguradora"]] = pd.Series(ret).groupby(pel).sum() / anios * H
    return pd.DataFrame(filas), pd.DataFrame(por_peligro).fillna(0)


def topsis(df, pesos):
    cols = list(pesos)
    X = df[cols].astype(float).values
    X = X / np.sqrt((X**2).sum(0) + 1e-12)
    w = np.array([pesos[c][0] for c in cols], float)
    V = X * (w / max(w.sum(), 1e-12))
    mejor = np.array([V[:, j].max() if pesos[c][1] == "max" else V[:, j].min() for j, c in enumerate(cols)])
    peor = np.array([V[:, j].min() if pesos[c][1] == "max" else V[:, j].max() for j, c in enumerate(cols)])
    dm, dp = np.sqrt(((V - mejor) ** 2).sum(1)), np.sqrt(((V - peor) ** 2).sum(1))
    return dp / (dm + dp + 1e-12)


def escenario(matriz, suma, peligro, perdida, perfil=None, row_poliza=None):
    val_tot = valor_total_patrimonio(perfil) if perfil is not None else None
    val_cub = valor_bienes_cubiertos(perfil, row_poliza) if (perfil is not None and row_poliza is not None) else None
    L = liquidar(matriz, suma, np.array([peligro]), np.array([float(perdida)]), val_total=val_tot, val_cubierto_real=val_cub)
    return {
        "pagado": float(L["pagado"][0]),
        "retenido": float(perdida - L["pagado"][0]),
        "cubre": bool(L["cubre"][0]),
        "deducible": float(L["deducible"][0]),
        "infraseguro": float(L["infraseguro"][0]),
        "no_cubierto_bienes": float(L["no_cubierto_bienes"][0]),
        "exceso": float(L["exceso"][0]),
    }


def diagnosticar_coherencia(
    perfil: dict,
    polizas: pd.DataFrame,
    matriz: pd.DataFrame,
    ev: pd.DataFrame,
    res: pd.DataFrame,
    sims: int,
    horizonte: int = 1,
    fmt_fn=None,
    fmt2_fn=None,
) -> dict:
    """Auditoría calibrada + beneficios incluidos + efectos prácticos en la vida real."""
    if fmt_fn is None:
        fmt_fn = lambda x: f"${x:,.0f}"
    if fmt2_fn is None:
        fmt2_fn = lambda x: f"${x:,.2f}"

    H = max(int(horizonte), 1)
    val_tot = valor_total_patrimonio(perfil)
    val_edif = float(perfil.get("val_edificio", 0.0))
    val_cont = float(perfil.get("val_inventario", 0.0) + perfil.get("val_mobiliario", 0.0))
    val_lucro = float(perfil.get("val_lucro", 0.0))

    bruto_anual = np.bincount(ev["anio"].values, weights=ev["perdida"].values, minlength=int(sims))
    golpe_p99 = float(np.quantile(bruto_anual, 0.99)) if len(bruto_anual) > 0 else val_tot * 0.25

    auditoria_polizas = []
    alertas = []
    beneficios_por_poliza = []

    for _, p in polizas.iterrows():
        aseg = p["aseguradora"]
        val_cub = valor_bienes_cubiertos(perfil, p)
        pct_infra = (p["suma_asegurada"] / val_cub * 100.0) if val_cub > 0 else 100.0
        share_bienes = float(np.clip(val_cub / max(val_tot, 1e-6), 0.0, 1.0)) if val_tot > 0 else 1.0
        factor_infra = float(np.clip(p["suma_asegurada"] / max(val_cub, 1e-6), 0.0, 1.0)) if val_cub > 0 else 1.0

        r_sim = res[res["aseguradora"] == aseg].iloc[0]
        recup_anual = float(r_sim["Recuperación esperada"]) / H
        costo_excl_anual = float(r_sim["No cubierto (peligros excluidos)"]) / H
        costo_bienes_anual = float(r_sim["No cubierto (bienes sin cobertura)"]) / H
        penal_infra_anual = float(r_sim["Penalización por infraseguro"]) / H
        exceso_anual = float(r_sim["Exceso sobre suma asegurada"]) / H
        ded_anual = float(r_sim["Deducible"]) / H
        costo_total_anual = float(r_sim["Costo total esperado"]) / H
        loss_ratio = (recup_anual / p["prima_neta"] * 100.0) if p["prima_neta"] > 0 else 0.0

        sub = matriz[matriz["aseguradora"] == aseg]
        cubiertos = list(sub[sub["cubre"] == 1]["peligro"])
        excluidos = list(sub[sub["cubre"] == 0]["peligro"])

        per_ev, pel_ev = ev["perdida"].values, ev["peligro"].values
        L_all = liquidar(sub, p["suma_asegurada"], pel_ev, per_ev, val_total=val_tot, val_cubierto_real=val_cub)
        ev_cubiertos = L_all["cubre"] & (per_ev > 0)
        pct_absorbido_global = float((L_all["pagado"][ev_cubiertos] <= 0).mean() * 100.0) if ev_cubiertos.any() else 0.0

        pag_anual_ev = np.bincount(ev["anio"].values, weights=L_all["pagado"], minlength=int(sims))
        idx_p99 = int(np.argsort(bruto_anual)[int(0.99 * (len(bruto_anual) - 1))]) if len(bruto_anual) > 0 else 0
        ahorro_en_crisis = float(pag_anual_ev[idx_p99]) if len(pag_anual_ev) > 0 else 0.0

        costo_diario = float(p["prima_total"]) / 365.0
        multiplicador_proteccion = (float(p["suma_asegurada"]) / max(float(p["prima_total"]), 1.0))

        auditoria_polizas.append({
            "aseguradora": aseg,
            "suma_asegurada": float(p["suma_asegurada"]),
            "val_cubierto_real": val_cub,
            "pct_cobertura_infra": pct_infra,
            "share_bienes": share_bienes,
            "factor_infra": factor_infra,
            "cubre_edificio": bool(p.get("cubre_edificio", True)),
            "cubre_contenidos": bool(p.get("cubre_contenidos", False)),
            "cubre_lucro": bool(p.get("cubre_lucro", False)),
            "cubiertos": cubiertos,
            "excluidos": excluidos,
            "costo_exclusiones_anual": costo_excl_anual,
            "costo_bienes_no_cub_anual": costo_bienes_anual,
            "penalizacion_infra_anual": penal_infra_anual,
            "exceso_anual": exceso_anual,
            "deducible_anual": ded_anual,
            "recuperacion_anual": recup_anual,
            "prima_neta": float(p["prima_neta"]),
            "prima_total": float(p["prima_total"]),
            "costo_diario": costo_diario,
            "multiplicador_proteccion": multiplicador_proteccion,
            "ahorro_en_crisis": ahorro_en_crisis,
            "costo_total_anual": costo_total_anual,
            "loss_ratio_implicito": loss_ratio,
            "pct_absorbido_global": pct_absorbido_global,
            "rc_limite": float(p.get("rc_limite", 0.0)),
        })

        lista_ben = [
            f"**Escudo patrimonial de {fmt_fn(p['suma_asegurada'])}** por solo **{fmt2_fn(costo_diario)}/día** ({fmt2_fn(p['prima_total'])}/año): cada unidad invertida en prima respalda **{multiplicador_proteccion:,.0f}x** en activos."
        ]
        if len(excluidos) == 0:
            lista_ben.append(
                "**Cobertura integral (9 de 9 riesgos):** Protege tanto eventos catastróficos (incendio, sismo, huracán, inundación) como incidentes cotidianos del inmueble (rotura de tuberías, lluvias/filtraciones, fallas eléctricas y actos maliciosos)."
            )
        else:
            lista_ben.append(
                f"**Cobertura ante {len(cubiertos)} de 9 riesgos clave:** Respalda {', '.join(cubiertos[:4])}{' y más' if len(cubiertos) > 4 else ''}."
            )

        ded_blandos = []
        for _, r_m in sub.iterrows():
            if not bool(r_m["cubre"]):
                continue
            trig = _punto_disparo(r_m, p["suma_asegurada"], share_bienes, factor_infra)
            if trig is not None and trig <= min(600.0, val_tot * 0.008):
                ded_blandos.append(f"{r_m['peligro']} (empieza a pagar desde {fmt_fn(trig)})")
        if ded_blandos:
            lista_ben.append(
                f"**Deducibles accesibles en siniestros medianos:** {', '.join(ded_blandos[:3])}."
            )

        rc_lim = float(p.get("rc_limite", 0.0))
        if rc_lim > 0:
            lista_ben.append(
                f"**Protección ante terceros ({fmt_fn(rc_lim)} en Responsabilidad Civil):** Si un incendio, explosión o fuga daña propiedades vecinas o a terceros, la aseguradora cubre los reclamos."
            )

        if len(polizas) > 1 and float(p["prima_total"]) == float(polizas["prima_total"].min()):
            lista_ben.append(
                f"**Prima anual más baja del comparador ({fmt2_fn(p['prima_total'])}/año):** Maximiza liquidez inmediata si buscas proteger eventos mayores al menor costo fijo."
            )

        beneficios_por_poliza.append({
            "aseguradora": aseg,
            "beneficios": lista_ben,
            "excluidos": excluidos,
        })

        if val_cub > 0 and pct_infra < 95.0:
            sev = "critica" if pct_infra < 85.0 else "advertencia"
            alertas.append({
                "severidad": sev,
                "aseguradora": aseg,
                "titulo": f"Infraseguro ({pct_infra:.1f}% del valor real)",
                "detalle": f"Suma asegurada ({fmt_fn(p['suma_asegurada'])}) inferior al valor real de partidas cubiertas ({fmt_fn(val_cub)}). Se aplicará regla proporcional en siniestros parciales.",
                "cliente_txt": f"En {aseg}, el monto asegurado es menor al valor real de los bienes incluidos ({pct_infra:.0f}%). Si ocurre un daño parcial, la aseguradora descontará esa misma proporción del pago.",
            })

        if val_cub > 0 and pct_infra > 105.0:
            alertas.append({
                "severidad": "advertencia",
                "aseguradora": aseg,
                "titulo": f"Posible sobreseguro ({pct_infra:.1f}% del valor real)",
                "detalle": f"La suma asegurada supera en {pct_infra - 100:.1f}% el valor de reposición declarado. En pérdida total solo se indemniza el valor real.",
                "cliente_txt": f"En {aseg} estás pagando prima por encima del valor real de reposición del bien; conviene ajustar la suma asegurada para no pagar de más.",
            })

        faltantes = []
        monto_descubierto = 0.0
        if val_edif > 0 and not bool(p.get("cubre_edificio", True)):
            faltantes.append("Edificio / Local")
            monto_descubierto += val_edif
        if val_cont > 0 and not bool(p.get("cubre_contenidos", False)):
            faltantes.append("Inventario y Mobiliario")
            monto_descubierto += val_cont
        if val_lucro > 0 and not bool(p.get("cubre_lucro", False)):
            faltantes.append("Lucro Cesante")
            monto_descubierto += val_lucro

        if faltantes:
            sev = "critica" if (val_tot > 0 and monto_descubierto / val_tot > 0.30) else "advertencia"
            alertas.append({
                "severidad": sev,
                "aseguradora": aseg,
                "titulo": f"Bienes declarados fuera de póliza: {', '.join(faltantes)}",
                "detalle": f"Quedan {fmt_fn(monto_descubierto)} sin respaldo en esta oferta (impacto esperado: {fmt2_fn(costo_bienes_anual)}/año).",
                "cliente_txt": f"La cotización de {aseg} deja sin protección {', '.join(faltantes)} por {fmt_fn(monto_descubierto)}. Conviene cotizarlos para no quedar descubierto.",
            })

        if excluidos:
            sev = "advertencia" if costo_excl_anual > 60.0 else "info"
            alertas.append({
                "severidad": sev,
                "aseguradora": aseg,
                "titulo": f"Excluye {len(excluidos)} riesgo(s): {', '.join(excluidos)}",
                "detalle": f"Las pérdidas por estos eventos ({fmt2_fn(costo_excl_anual)}/año esperados) corren 100% por cuenta del cliente.",
                "cliente_txt": f"{aseg} no cubre daños por {', '.join(excluidos)}; si ocurre uno de esos eventos, el negocio asume el 100% de la reparación.",
            })

        if pct_absorbido_global >= 70.0:
            alertas.append({
                "severidad": "info",
                "aseguradora": aseg,
                "titulo": f"Deducibles absorben {pct_absorbido_global:.0f}% de eventos esperados",
                "detalle": "La mayoría de incidentes menores no superan el deducible; la póliza actúa como protección para eventos medianos y graves.",
                "cliente_txt": f"En {aseg}, los daños pequeños quedan dentro del deducible (~{pct_absorbido_global:.0f}% de incidentes leves); la póliza te protege principalmente ante siniestros de mayor tamaño.",
            })

        if val_tot > 0 and (rc_lim < 0.20 * val_tot or rc_lim < 20000.0):
            alertas.append({
                "severidad": "advertencia",
                "aseguradora": aseg,
                "titulo": f"Límite de Responsabilidad Civil acotado ({fmt_fn(rc_lim)})",
                "detalle": "Representa menos del 20% del patrimonio expuesto; ante daños a terceros o propiedades vecinas puede resultar insuficiente.",
                "cliente_txt": f"El respaldo de Responsabilidad Civil en {aseg} ({fmt_fn(rc_lim)}) es acotado frente al tamaño del patrimonio si un incidente afecta a vecinos o terceros.",
            })

        if loss_ratio > 120.0:
            alertas.append({
                "severidad": "info",
                "aseguradora": aseg,
                "titulo": f"Recuperación esperada alta frente a prima neta ({loss_ratio:.0f}%)",
                "detalle": f"Recuperación anual simulada ({fmt2_fn(recup_anual)}) supera 1.2x la prima neta ({fmt2_fn(p['prima_neta'])}). Verificar que no existan sublímites no registrados.",
                "cliente_txt": f"Para el nivel de riesgo configurado, la cobertura que entrega {aseg} es muy favorable frente a la prima cobrada (conviene confirmar que no existan sublímites ocultos).",
            })
        elif loss_ratio < 15.0 and p["prima_neta"] > 150.0:
            alertas.append({
                "severidad": "info",
                "aseguradora": aseg,
                "titulo": f"Recuperación esperada baja frente a prima neta ({loss_ratio:.0f}%)",
                "detalle": f"Recuperación anual simulada ({fmt2_fn(recup_anual)}) es baja frente a la prima neta ({fmt2_fn(p['prima_neta'])}), por deducibles altos o exclusiones.",
                "cliente_txt": f"En {aseg}, gran parte de la prima paga protección catastrófica que rara vez se activa por el nivel de deducibles.",
            })

    dano_moderado = max(2500.0, round(val_tot * 0.03, -2))
    dano_severo = max(12000.0, round(val_tot * 0.25, -2))

    peligros_analizar = [
        "Sismo",
        "Huracán / viento / granizo",
        "Inundación",
        "Incendio / rayo",
        "Agua: lluvia / filtración / aguas negras",
    ]
    tabla_efectos = []
    explicaciones_practicas = []

    for pel in peligros_analizar:
        ev_p = ev[ev["peligro"] == pel]["perdida"].values
        respuestas_pel = []

        for _, p in polizas.iterrows():
            aseg = p["aseguradora"]
            val_cub = valor_bienes_cubiertos(perfil, p)
            share_b = float(np.clip(val_cub / max(val_tot, 1e-6), 0.0, 1.0)) if val_tot > 0 else 1.0
            f_inf = float(np.clip(p["suma_asegurada"] / max(val_cub, 1e-6), 0.0, 1.0)) if val_cub > 0 else 1.0
            sub = matriz[(matriz["aseguradora"] == aseg) & (matriz["peligro"] == pel)]
            if sub.empty:
                continue
            r = sub.iloc[0]
            cub = bool(r["cubre"])
            trig = _punto_disparo(r, p["suma_asegurada"], share_b, f_inf)

            esc_mod = escenario(sub, p["suma_asegurada"], pel, dano_moderado, perfil=perfil, row_poliza=p)
            esc_sev = escenario(sub, p["suma_asegurada"], pel, dano_severo, perfil=perfil, row_poliza=p)

            if not cub or len(ev_p) == 0:
                pct_abs = 100.0 if not cub else 0.0
                ded_med = 0.0
            else:
                ev_p_cub = ev_p * share_b
                ded_ev = _ded(r, ev_p_cub, p["suma_asegurada"])
                pct_abs = float(((ev_p_cub * f_inf) <= ded_ev).mean() * 100.0)
                ded_med = float(np.median(ded_ev))

            if not cub:
                rol_practico = "Sin cobertura (el cliente asume el 100%)"
            elif pct_abs >= 65.0:
                rol_practico = f"Escudo catastrófico (absorbe ~{pct_abs:.0f}% de daños leves; protege en eventos medianos/graves)"
            elif pct_abs >= 30.0:
                rol_practico = f"Protección intermedia (empieza a responder desde {fmt_fn(trig or ded_med)})"
            else:
                rol_practico = f"Cobertura muy activa (empieza a responder desde daños leves de {fmt_fn(trig or ded_med)})"

            tabla_efectos.append({
                "peligro": pel,
                "aseguradora": aseg,
                "cubierto": cub,
                "punto_disparo": trig,
                "deducible_tipico": ded_med,
                "pct_eventos_absorbidos": pct_abs,
                "rol_practico": rol_practico,
                "paga_moderado": esc_mod["pagado"],
                "cliente_moderado": esc_mod["retenido"],
                "paga_severo": esc_sev["pagado"],
                "cliente_severo": esc_sev["retenido"],
            })
            respuestas_pel.append({
                "aseguradora": aseg,
                "cubierto": cub,
                "trig": trig,
                "paga_mod": esc_mod["pagado"],
                "cli_mod": esc_mod["retenido"],
                "paga_sev": esc_sev["pagado"],
                "cli_sev": esc_sev["retenido"],
            })

        if respuestas_pel:
            cubren = [x for x in respuestas_pel if x["cubierto"]]
            no_cubren = [x for x in respuestas_pel if not x["cubierto"]]
            partes = []

            if len(cubren) == 0:
                partes.append(f"Ninguna de las cotizaciones cargadas cubre **{pel}**: cualquier daño correría 100% por cuenta del cliente.")
            elif len(respuestas_pel) == 1:
                x = respuestas_pel[0]
                partes.append(
                    f"**{x['aseguradora']}** empieza a indemnizar a partir de **{fmt_fn(x['trig'] or 0)}**. "
                    f"Ante un daño moderado de **{fmt_fn(dano_moderado)}**, la aseguradora paga **{fmt_fn(x['paga_mod'])}** y tú asumes **{fmt_fn(x['cli_mod'])}**; "
                    f"pero ante un golpe fuerte de **{fmt_fn(dano_severo)}**, la póliza absorbe **{fmt_fn(x['paga_sev'])}** y protege tu capital."
                )
            else:
                mejor_mod = max(respuestas_pel, key=lambda item: item["paga_mod"])
                peor_mod = min(respuestas_pel, key=lambda item: item["paga_mod"])
                dif_mod = mejor_mod["paga_mod"] - peor_mod["paga_mod"]

                if no_cubren and cubren:
                    partes.append(
                        f"**Diferencia clave de cobertura:** {', '.join(x['aseguradora'] for x in cubren)} **sí cubre** este riesgo "
                        f"(empieza a pagar desde **{fmt_fn(cubren[0]['trig'] or 0)}**), mientras que {', '.join(x['aseguradora'] for x in no_cubren)} lo deja **excluido**. "
                        f"Ante un daño moderado de **{fmt_fn(dano_moderado)}**, {mejor_mod['aseguradora']} te reembolsa **{fmt_fn(mejor_mod['paga_mod'])}** frente a **$0** en la opción excluida."
                    )
                elif dif_mod >= 250.0:
                    partes.append(
                        f"**Ventaja práctica en deducible:** Ambas cubren el riesgo, pero **{mejor_mod['aseguradora']}** tiene un deducible más favorable "
                        f"(empieza a pagar desde **{fmt_fn(mejor_mod['trig'] or 0)}** vs. **{fmt_fn(peor_mod['trig'] or 0)}** en {peor_mod['aseguradora']}). "
                        f"En un evento moderado de **{fmt_fn(dano_moderado)}**, **{mejor_mod['aseguradora']}** paga **{fmt_fn(mejor_mod['paga_mod'])}** (tú asumes **{fmt_fn(mejor_mod['cli_mod'])}**), "
                        f"mientras que {peor_mod['aseguradora']} paga **{fmt_fn(peor_mod['paga_mod'])}** — una ventaja de **{fmt_fn(dif_mod)}** a tu favor."
                    )
                else:
                    x = cubren[0]
                    partes.append(
                        f"Todas las cotizaciones responden de forma similar (empiezan a pagar desde **{fmt_fn(x['trig'] or 0)}**). "
                        f"Los daños leves menores a ese monto los asume el cliente; pero ante un evento severo de **{fmt_fn(dano_severo)}**, "
                        f"la póliza absorbe **{fmt_fn(x['paga_sev'])}** y evita descapitalizar el patrimonio."
                    )

            explicaciones_practicas.append({
                "peligro": pel,
                "texto": " ".join(partes),
            })

    return {
        "cliente": perfil.get("cliente", ""),
        "val_total": val_tot,
        "golpe_p99": golpe_p99,
        "dano_moderado": dano_moderado,
        "dano_severo": dano_severo,
        "auditoria_polizas": auditoria_polizas,
        "beneficios_por_poliza": beneficios_por_poliza,
        "alertas": alertas,
        "tabla_efectos": tabla_efectos,
        "explicaciones_practicas": explicaciones_practicas,
    }


def generar_resumen_cliente(perfil: dict, res: pd.DataFrame, diag: dict, fmt_fn, fmt2_fn) -> str:
    """Redacta una propuesta persuasiva en lenguaje cotidiano, 100% autónoma para cualquier cliente y pólizas."""
    cliente = perfil.get("cliente", "Cliente")
    mejor_costo = res.loc[res["Costo total esperado"].idxmin(), "aseguradora"]
    mejor_topsis = res.loc[res["Puntaje multicriterio"].idxmax(), "aseguradora"]

    lineas = [
        f"PROPUESTA Y ANÁLISIS DE PROTECCIÓN PATRIMONIAL — {cliente}",
        "",
        "1. ¿POR QUÉ ES IMPORTANTE ASEGURAR TU PATRIMONIO HOY?",
        f"Tu patrimonio expuesto asciende a {fmt2_fn(diag['val_total'])} "
        f"(Edificio: {fmt_fn(perfil['val_edificio'])}, Inventario: {fmt_fn(perfil['val_inventario'])}, "
        f"Mobiliario/Equipo: {fmt_fn(perfil['val_mobiliario'])}, Lucro cesante: {fmt_fn(perfil['val_lucro'])}). "
        f"En un escenario crítico (como un incendio fuerte, sismo o tormenta severa), una pérdida puede superar los {fmt_fn(diag['golpe_p99'])} de golpe. "
        f"Con una póliza bien estructurada, transfieres ese riesgo catastrófico por una inversión diaria mínima y proteges tu continuidad.",
        "",
        "2. BENEFICIOS CLAVE QUE TE INCLUYE CADA COTIZACIÓN",
    ]

    for ben in diag["beneficios_por_poliza"]:
        lineas.append(f"\n[{ben['aseguradora']}]")
        for b in ben["beneficios"]:
            lineas.append(f"  ✓ {b.replace('**', '')}")
        if ben["excluidos"]:
            lineas.append(f"  ! No incluye: {', '.join(ben['excluidos'])}.")

    lineas.append("")
    lineas.append(f"3. EFECTOS PRÁCTICOS EN LA VIDA REAL (EJEMPLOS CON TUS PROPIOS MONTOS)")
    lineas.append(f"Para que veas cómo responde cada póliza en la práctica ante un daño moderado ({fmt_fn(diag['dano_moderado'])}) o severo ({fmt_fn(diag['dano_severo'])}):")
    for exp in diag["explicaciones_practicas"]:
        lineas.append(f"• {exp['peligro']}: {exp['texto'].replace('**', '')}")

    lineas.append("")
    if mejor_costo == mejor_topsis:
        lineas.append(
            f"4. RECOMENDACIÓN PRINCIPAL\n"
            f"La alternativa más conveniente es {mejor_topsis}: logra el menor costo total esperado "
            f"(sumando prima anual y lo que asumirías en un siniestro) junto con el mejor respaldo integral."
        )
    else:
        lineas.append(
            f"4. RECOMENDACIÓN PRINCIPAL\n"
            f"• Si buscas el menor costo total esperado en el tiempo: {mejor_costo}.\n"
            f"• Si buscas el mejor equilibrio entre amplitud de coberturas, menores deducibles y Responsabilidad Civil: {mejor_topsis}."
        )

    puntos_cliente = [a["cliente_txt"] for a in diag["alertas"] if a["severidad"] in ("critica", "advertencia")]
    if puntos_cliente:
        lineas.append("")
        lineas.append("5. PUNTOS IMPORTANTES A CONSIDERAR ANTES DE CONTRATAR")
        for txt in puntos_cliente[:5]:
            lineas.append(f"• {txt}")

    return "\n".join(lineas)


# ---------- Cotizaciones sintéticas de ejemplo (escala porcentual 0-100, sin datos reales) ----------
COLS = [
    "aseguradora", "peligro", "cubre", "pct_perdida", "pct_suma", "minimo",
    "umbral_perdida", "pct_perdida_arriba", "pct_suma_arriba", "minimo_arriba",
]


def _fila(aseg, peligro, cubre=1, pl=0.0, ps=0.0, mn=0.0, um=0.0, pla=0.0, psa=0.0, mna=0.0):
    return [aseg, peligro, bool(cubre), float(pl), float(ps), float(mn), float(um), float(pla), float(psa), float(mna)]


def cotizaciones_ejemplo(tc=26.0):
    """Carga dos cotizaciones ficticias de demostración para resguardar la privacidad de clientes reales."""
    P = list(PELIGROS_DEFECTO.index)
    inc, exp, ag1, ag2, ele, sis, hur, inu, mal = P
    A, B = "Aseguradora A (Cobertura Amplia)", "Aseguradora B (Cobertura Básica)"
    filas = []
    for p in (inc, exp, ag1, ag2, ele, mal):
        filas.append(_fila(A, p, 1, pl=5.0, mn=500.0))
    for p in (sis, hur):
        filas.append(_fila(A, p, 1, ps=2.0, mn=500.0))
    filas.append(_fila(A, inu, 1, pl=2.0, mn=400.0, um=35000.0, psa=2.0, mna=500.0))

    for p in (inc, exp, ag1, mal):
        filas.append(_fila(B, p, 1, mn=400.0))
    for p in (ag2, ele):
        filas.append(_fila(B, p, 0))
    for p in (sis, hur, inu):
        filas.append(_fila(B, p, 1, ps=2.0, mn=400.0))

    matriz = pd.DataFrame(filas, columns=COLS)
    polizas = pd.DataFrame(
        [
            [A, 680.00, 815.00, 250000.0, 50000.0, True, False, False, 5, 5],
            [B, 540.00, 650.00, 250000.0, 25000.0, True, False, False, 5, 5],
        ],
        columns=[
            "aseguradora", "prima_neta", "prima_total", "suma_asegurada", "rc_limite",
            "cubre_edificio", "cubre_contenidos", "cubre_lucro", "solidez", "servicio",
        ],
    )
    return polizas, matriz


# Alias de compatibilidad hacia atrás
cotizaciones_reales = cotizaciones_ejemplo


def plantilla_matriz(aseg):
    return pd.DataFrame([_fila(aseg, p, 1, mn=0.0) for p in PELIGROS_DEFECTO.index], columns=COLS)


PELIGROS_RANGO = calibrar_perfil(perfil_defecto())


def _pert(rng, a, b, c, lamb=4.0):
    """Distribución Beta-PERT: respeta la moda calibrada sin el sesgo extremo de la Triangular."""
    lo, mo, hi = sorted([float(a), float(b), float(c)])
    if hi - lo < 1e-12:
        return mo
    alpha = 1.0 + lamb * (mo - lo) / (hi - lo)
    beta = 1.0 + lamb * (hi - mo) / (hi - lo)
    return lo + rng.beta(alpha, beta) * (hi - lo)


def priors_puntuales(rangos):
    return pd.DataFrame({"freq_anual": rangos.freq_prob, "dano_medio": rangos.dano_prob, "prob_total": rangos.ptot_prob})


def muestrear_priors(rangos, rng):
    d = {
        n: [
            _pert(rng, r.freq_min, r.freq_prob, r.freq_max),
            _pert(rng, r.dano_min, r.dano_prob, r.dano_max),
            _pert(rng, r.ptot_min, r.ptot_prob, r.ptot_max),
        ]
        for n, r in rangos.iterrows()
    }
    return pd.DataFrame.from_dict(d, orient="index", columns=["freq_anual", "dano_medio", "prob_total"])


def con_incertidumbre(valor, rangos, polizas, matriz, draws=200, anios=2000, aversion=0.25, horizonte=1, seed=7, perfil=None):
    rng = np.random.default_rng(seed)
    filas = []
    for i in range(draws):
        ev = simular(valor, muestrear_priors(rangos, rng), anios, int(rng.integers(1_000_000_000)))
        aal = np.bincount(ev["anio"].values, weights=ev["perdida"].values, minlength=anios)
        res, _ = comparar(ev, polizas, matriz, anios, aversion, horizonte, perfil=perfil)
        for _, r in res.iterrows():
            filas.append({
                "corrida": i,
                "aseguradora": r["aseguradora"],
                "Costo total esperado": r["Costo total esperado"],
                "Retención esperada": r["Retención esperada"],
                "AAL": aal.mean(),
                "p99": np.quantile(aal, 0.99),
            })
    return pd.DataFrame(filas)


def resumen_incertidumbre(inc):
    cost = inc.pivot(index="corrida", columns="aseguradora", values="Costo total esperado")
    q = cost.quantile([0.1, 0.5, 0.9]).T
    q.columns = ["p10", "mediana", "p90"]
    q["Prob. de ser la más barata"] = cost.idxmin(axis=1).value_counts(normalize=True).reindex(q.index).fillna(0)
    return cost, q


# ---------- Persistencia de expedientes de cliente (.json) ----------
def exportar_expediente(perfil: dict, polizas: pd.DataFrame, matriz: pd.DataFrame, priors: pd.DataFrame, bloquear_priors: bool) -> str:
    payload = {
        "version": 3.6,
        "perfil": perfil,
        "polizas": polizas.to_dict(orient="records"),
        "matriz": matriz.to_dict(orient="records"),
        "priors": priors.reset_index().to_dict(orient="records"),
        "bloquear_priors": bool(bloquear_priors),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def importar_expediente(raw: str) -> dict:
    data = json.loads(raw)
    ver = float(data.get("version", 3.0))
    perfil = perfil_defecto()
    perfil_cargado = data.get("perfil", {})
    prots = perfil["protecciones"].copy()
    prots.update(perfil_cargado.get("protecciones", {}))
    perfil.update(perfil_cargado)
    perfil["protecciones"] = prots

    polizas = pd.DataFrame(data.get("polizas", []))
    matriz = pd.DataFrame(data.get("matriz", []))
    if not matriz.empty:
        pct_cols = ["pct_perdida", "pct_suma", "pct_perdida_arriba", "pct_suma_arriba"]
        for col in pct_cols:
            if col not in matriz.columns:
                matriz[col] = 0.0
            matriz[col] = pd.to_numeric(matriz[col], errors="coerce").fillna(0.0)
        max_pct = matriz[pct_cols].max().max()
        if ver < 3.4 and 0 < max_pct <= 1.0:
            matriz[pct_cols] = matriz[pct_cols] * 100.0
        matriz["cubre"] = matriz["cubre"].astype(bool)

    priors_df = pd.DataFrame(data.get("priors", []))
    if "peligro" in priors_df.columns:
        priors_df = priors_df.set_index("peligro")
    else:
        priors_df = calibrar_perfil(perfil)
    return {
        "perfil": perfil,
        "polizas": polizas,
        "matriz": matriz,
        "priors": priors_df,
        "bloquear_priors": bool(data.get("bloquear_priors", False)),
    }
