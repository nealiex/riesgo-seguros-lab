"""Auditoría técnica de coherencia, alertas de suscripción y efectos prácticos."""

from __future__ import annotations

import numpy as np
import pandas as pd

from riesgo.core.liquidacion import calcular_deducible, escenario, liquidar, punto_disparo
from riesgo.core.perfil import factores_alcance, valor_bienes_cubiertos, valor_total_patrimonio

PELIGROS_PRACTICOS = [
    "Sismo",
    "Huracán / viento / granizo",
    "Inundación",
    "Incendio / rayo",
    "Agua: lluvia / filtración / aguas negras",
]


def _alerta(sev: str, aseg: str, titulo: str, detalle: str, cliente_txt: str) -> dict:
    return {"severidad": sev, "aseguradora": aseg, "titulo": titulo, "detalle": detalle, "cliente_txt": cliente_txt}


def auditar_poliza(
    p: pd.Series, perfil: dict, sub: pd.DataFrame, r_sim: pd.Series,
    ev: pd.DataFrame, bruto_anual: np.ndarray, sims: int, horizonte: int,
) -> dict:
    aseg, suma = p["aseguradora"], float(p["suma_asegurada"])
    val_tot, val_cub = valor_total_patrimonio(perfil), valor_bienes_cubiertos(perfil, p)
    share_b, factor_inf = factores_alcance(perfil, p, suma)
    prima_neta, prima_total = float(p["prima_neta"]), float(p["prima_total"])
    recup_anual = float(r_sim["Recuperación esperada"]) / horizonte

    per_ev, pel_ev = ev["perdida"].values, ev["peligro"].values
    liq = liquidar(sub, suma, pel_ev, per_ev, val_total=val_tot, val_cubierto_real=val_cub)
    ev_cub = liq["cubre"] & (per_ev > 0)
    pag_anual = np.bincount(ev["anio"].values, weights=liq["pagado"], minlength=sims)
    idx_p99 = int(np.argsort(bruto_anual)[int(0.99 * (len(bruto_anual) - 1))]) if len(bruto_anual) else 0

    return {
        "aseguradora": aseg,
        "suma_asegurada": suma,
        "val_cubierto_real": val_cub,
        "pct_cobertura_infra": (suma / val_cub * 100.0) if val_cub > 0 else 100.0,
        "share_bienes": share_b,
        "factor_infra": factor_inf,
        "cubre_edificio": bool(p.get("cubre_edificio", True)),
        "cubre_contenidos": bool(p.get("cubre_contenidos", False)),
        "cubre_lucro": bool(p.get("cubre_lucro", False)),
        "cubiertos": list(sub[sub["cubre"]]["peligro"]),
        "excluidos": list(sub[~sub["cubre"]]["peligro"]),
        "costo_exclusiones_anual": float(r_sim["No cubierto (peligros excluidos)"]) / horizonte,
        "costo_bienes_no_cub_anual": float(r_sim["No cubierto (bienes sin cobertura)"]) / horizonte,
        "penalizacion_infra_anual": float(r_sim["Penalización por infraseguro"]) / horizonte,
        "exceso_anual": float(r_sim["Exceso sobre suma asegurada"]) / horizonte,
        "deducible_anual": float(r_sim["Deducible"]) / horizonte,
        "recuperacion_anual": recup_anual,
        "prima_neta": prima_neta,
        "prima_total": prima_total,
        "costo_diario": prima_total / 365.0,
        "multiplicador_proteccion": suma / max(prima_total, 1.0),
        "ahorro_en_crisis": float(pag_anual[idx_p99]) if len(pag_anual) else 0.0,
        "costo_total_anual": float(r_sim["Costo total esperado"]) / horizonte,
        "loss_ratio_implicito": (recup_anual / prima_neta * 100.0) if prima_neta > 0 else 0.0,
        "pct_absorbido_global": float((liq["pagado"][ev_cub] <= 0).mean() * 100.0) if ev_cub.any() else 0.0,
        "rc_limite": float(p.get("rc_limite", 0.0)),
    }


def alertas_poliza(aud: dict, perfil: dict, val_tot: float, fmt_fn, fmt2_fn) -> list[dict]:
    aseg, pct_inf, val_cub = aud["aseguradora"], aud["pct_cobertura_infra"], aud["val_cubierto_real"]
    alertas: list[dict] = []

    if val_cub > 0 and pct_inf < 95.0:
        alertas.append(_alerta(
            "critica" if pct_inf < 85.0 else "advertencia", aseg,
            f"Infraseguro ({pct_inf:.1f}% del valor real)",
            f"Suma asegurada ({fmt_fn(aud['suma_asegurada'])}) inferior al valor real cubierto ({fmt_fn(val_cub)}). Se aplicará regla proporcional en siniestros parciales.",
            f"En {aseg}, el monto asegurado es menor al valor real de los bienes incluidos ({pct_inf:.0f}%). En un daño parcial se descontará esa proporción del pago.",
        ))
    elif val_cub > 0 and pct_inf > 105.0:
        alertas.append(_alerta(
            "advertencia", aseg, f"Posible sobreseguro ({pct_inf:.1f}% del valor real)",
            f"La suma asegurada supera en {pct_inf - 100:.1f}% el valor declarado. En pérdida total solo se indemniza el valor real.",
            f"En {aseg} estás pagando prima por encima del valor real de reposición; conviene ajustar la suma asegurada.",
        ))

    partidas = [
        ("Edificio / Local", float(perfil.get("val_edificio", 0.0)), aud["cubre_edificio"]),
        ("Inventario y Mobiliario", float(perfil.get("val_inventario", 0.0) + perfil.get("val_mobiliario", 0.0)), aud["cubre_contenidos"]),
        ("Lucro Cesante", float(perfil.get("val_lucro", 0.0)), aud["cubre_lucro"]),
    ]
    faltantes = [n for n, m, c in partidas if m > 0 and not c]
    monto_desc = sum(m for _, m, c in partidas if m > 0 and not c)
    if faltantes:
        alertas.append(_alerta(
            "critica" if (val_tot > 0 and monto_desc / val_tot > 0.30) else "advertencia", aseg,
            f"Bienes declarados fuera de póliza: {', '.join(faltantes)}",
            f"Quedan {fmt_fn(monto_desc)} sin respaldo en esta oferta (impacto esperado: {fmt2_fn(aud['costo_bienes_no_cub_anual'])}/año).",
            f"La cotización de {aseg} deja sin protección {', '.join(faltantes)} por {fmt_fn(monto_desc)}. Conviene cotizarlos.",
        ))

    if aud["excluidos"]:
        alertas.append(_alerta(
            "advertencia" if aud["costo_exclusiones_anual"] > 60.0 else "info", aseg,
            f"Excluye {len(aud['excluidos'])} riesgo(s): {', '.join(aud['excluidos'])}",
            f"Las pérdidas por estos eventos ({fmt2_fn(aud['costo_exclusiones_anual'])}/año esperados) corren 100% por cuenta del cliente.",
            f"{aseg} no cubre daños por {', '.join(aud['excluidos'])}; el negocio asume el 100% de la reparación.",
        ))

    if aud["pct_absorbido_global"] >= 70.0:
        alertas.append(_alerta(
            "info", aseg, f"Deducibles absorben {aud['pct_absorbido_global']:.0f}% de eventos esperados",
            "La mayoría de incidentes menores no superan el deducible; la póliza actúa para eventos medianos y graves.",
            f"En {aseg}, los daños pequeños quedan dentro del deducible (~{aud['pct_absorbido_global']:.0f}% de incidentes leves).",
        ))

    if val_tot > 0 and (aud["rc_limite"] < 0.20 * val_tot or aud["rc_limite"] < 20000.0):
        alertas.append(_alerta(
            "advertencia", aseg, f"Límite de Responsabilidad Civil acotado ({fmt_fn(aud['rc_limite'])})",
            "Representa menos del 20% del patrimonio expuesto; ante daños a terceros o vecinos puede resultar insuficiente.",
            f"El respaldo de Responsabilidad Civil en {aseg} ({fmt_fn(aud['rc_limite'])}) es acotado frente al patrimonio.",
        ))

    lr = aud["loss_ratio_implicito"]
    if lr > 120.0:
        alertas.append(_alerta(
            "info", aseg, f"Recuperación esperada alta frente a prima neta ({lr:.0f}%)",
            f"Recuperación anual simulada ({fmt2_fn(aud['recuperacion_anual'])}) supera 1.2x la prima neta ({fmt2_fn(aud['prima_neta'])}). Verificar sublímites.",
            f"La cobertura de {aseg} es muy favorable frente a la prima (confirmar que no existan sublímites ocultos).",
        ))
    elif lr < 15.0 and aud["prima_neta"] > 150.0:
        alertas.append(_alerta(
            "info", aseg, f"Recuperación esperada baja frente a prima neta ({lr:.0f}%)",
            f"Recuperación anual simulada ({fmt2_fn(aud['recuperacion_anual'])}) es baja frente a la prima neta ({fmt2_fn(aud['prima_neta'])}).",
            f"En {aseg}, gran parte de la prima paga protección catastrófica por el nivel de deducibles.",
        ))

    return alertas


def efectos_practicos(
    perfil: dict, polizas: pd.DataFrame, matriz: pd.DataFrame, ev: pd.DataFrame,
    dano_mod: float, dano_sev: float, fmt_fn,
) -> tuple[list[dict], list[dict]]:
    tabla, explicaciones = [], []
    for pel in PELIGROS_PRACTICOS:
        ev_p = ev[ev["peligro"] == pel]["perdida"].values
        respuestas = []
        for _, p in polizas.iterrows():
            aseg, suma = p["aseguradora"], float(p["suma_asegurada"])
            sub = matriz[(matriz["aseguradora"] == aseg) & (matriz["peligro"] == pel)]
            if sub.empty:
                continue
            r = sub.iloc[0]
            cub = bool(r["cubre"])
            sb, fi = factores_alcance(perfil, p, suma)
            trig = punto_disparo(r, suma, sb, fi)
            esc_mod = escenario(sub, suma, pel, dano_mod, perfil=perfil, row_poliza=p)
            esc_sev = escenario(sub, suma, pel, dano_sev, perfil=perfil, row_poliza=p)

            if not cub or len(ev_p) == 0:
                pct_abs, ded_med = (100.0 if not cub else 0.0), 0.0
            else:
                ev_cub = ev_p * sb
                ded_ev = calcular_deducible(r, ev_cub, suma)
                pct_abs = float(((ev_cub * fi) <= ded_ev).mean() * 100.0)
                ded_med = float(np.median(ded_ev))

            rol = (
                "Sin cobertura (el cliente asume el 100%)" if not cub else
                f"Escudo catastrófico (absorbe ~{pct_abs:.0f}% de daños leves)" if pct_abs >= 65.0 else
                f"Protección intermedia (desde {fmt_fn(trig or ded_med)})" if pct_abs >= 30.0 else
                f"Cobertura muy activa (desde daños leves de {fmt_fn(trig or ded_med)})"
            )
            tabla.append({
                "peligro": pel, "aseguradora": aseg, "cubierto": cub, "punto_disparo": trig,
                "deducible_tipico": ded_med, "pct_eventos_absorbidos": pct_abs, "rol_practico": rol,
                "paga_moderado": esc_mod["pagado"], "cliente_moderado": esc_mod["retenido"],
                "paga_severo": esc_sev["pagado"], "cliente_severo": esc_sev["retenido"],
            })
            respuestas.append({
                "aseguradora": aseg, "cubierto": cub, "trig": trig,
                "paga_mod": esc_mod["pagado"], "cli_mod": esc_mod["retenido"], "paga_sev": esc_sev["pagado"],
            })

        if respuestas:
            explicaciones.append({"peligro": pel, "texto": _narrativa_peligro(pel, respuestas, dano_mod, dano_sev, fmt_fn)})
    return tabla, explicaciones


def _narrativa_peligro(pel: str, respuestas: list[dict], dano_mod: float, dano_sev: float, fmt_fn) -> str:
    cubren = [x for x in respuestas if x["cubierto"]]
    no_cubren = [x for x in respuestas if not x["cubierto"]]
    if not cubren:
        return f"Ninguna de las cotizaciones cubre **{pel}**: cualquier daño correría 100% por cuenta del cliente."
    if len(respuestas) == 1:
        x = respuestas[0]
        return (
            f"**{x['aseguradora']}** empieza a indemnizar desde **{fmt_fn(x['trig'] or 0)}**. "
            f"Ante un daño moderado de **{fmt_fn(dano_mod)}**, paga **{fmt_fn(x['paga_mod'])}** (asumes **{fmt_fn(x['cli_mod'])}**); "
            f"ante un golpe severo de **{fmt_fn(dano_sev)}**, absorbe **{fmt_fn(x['paga_sev'])}**."
        )
    mejor = max(respuestas, key=lambda i: i["paga_mod"])
    peor = min(respuestas, key=lambda i: i["paga_mod"])
    dif = mejor["paga_mod"] - peor["paga_mod"]
    if no_cubren:
        return (
            f"**Diferencia clave:** {', '.join(x['aseguradora'] for x in cubren)} **sí cubre** este riesgo "
            f"(desde **{fmt_fn(cubren[0]['trig'] or 0)}**), mientras que {', '.join(x['aseguradora'] for x in no_cubren)} lo **excluye**. "
            f"Ante **{fmt_fn(dano_mod)}**, {mejor['aseguradora']} reembolsa **{fmt_fn(mejor['paga_mod'])}** frente a **$0**."
        )
    if dif >= 250.0:
        return (
            f"**Ventaja en deducible:** **{mejor['aseguradora']}** responde antes (**{fmt_fn(mejor['trig'] or 0)}** vs. **{fmt_fn(peor['trig'] or 0)}** en {peor['aseguradora']}). "
            f"Ante **{fmt_fn(dano_mod)}**, paga **{fmt_fn(mejor['paga_mod'])}** frente a **{fmt_fn(peor['paga_mod'])}** — ventaja de **{fmt_fn(dif)}**."
        )
    x = cubren[0]
    return (
        f"Todas responden de forma similar (desde **{fmt_fn(x['trig'] or 0)}**). "
        f"Ante un evento severo de **{fmt_fn(dano_sev)}**, la póliza absorbe **{fmt_fn(x['paga_sev'])}**."
    )
