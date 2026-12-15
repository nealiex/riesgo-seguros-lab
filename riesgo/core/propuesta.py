"""Orquestación del diagnóstico de coherencia, beneficios y propuesta comercial."""

from __future__ import annotations

import numpy as np
import pandas as pd

from riesgo.core.auditoria import alertas_poliza, auditar_poliza, efectos_practicos
from riesgo.core.liquidacion import punto_disparo
from riesgo.core.perfil import valor_total_patrimonio


def _beneficios_poliza(aud: dict, sub: pd.DataFrame, val_tot: float, es_mas_barata: bool, fmt_fn, fmt2_fn) -> dict:
    ben = [
        f"**Escudo patrimonial de {fmt_fn(aud['suma_asegurada'])}** por solo **{fmt2_fn(aud['costo_diario'])}/día** "
        f"({fmt2_fn(aud['prima_total'])}/año): cada unidad invertida respalda **{aud['multiplicador_proteccion']:,.0f}x** en activos."
    ]
    cub, excl = aud["cubiertos"], aud["excluidos"]
    if not excl:
        ben.append("**Cobertura integral (9 de 9 riesgos):** Protege eventos catastróficos e incidentes cotidianos del inmueble.")
    else:
        ben.append(f"**Cobertura ante {len(cub)} de 9 riesgos clave:** Respalda {', '.join(cub[:4])}{' y más' if len(cub) > 4 else ''}.")

    blandos = [
        f"{rm['peligro']} (desde {fmt_fn(trig)})"
        for _, rm in sub[sub["cubre"]].iterrows()
        if (trig := punto_disparo(rm, aud["suma_asegurada"], aud["share_bienes"], aud["factor_infra"])) is not None
        and trig <= min(600.0, val_tot * 0.008)
    ]
    if blandos:
        ben.append(f"**Deducibles accesibles en siniestros medianos:** {', '.join(blandos[:3])}.")
    if aud["rc_limite"] > 0:
        ben.append(f"**Protección ante terceros ({fmt_fn(aud['rc_limite'])} en Responsabilidad Civil):** Respalda reclamos por daños a vecinos o terceros.")
    if es_mas_barata:
        ben.append(f"**Prima anual más baja del comparador ({fmt2_fn(aud['prima_total'])}/año):** Maximiza liquidez protegiendo eventos mayores.")
    return {"aseguradora": aud["aseguradora"], "beneficios": ben, "excluidos": excl}


def diagnosticar_coherencia(
    perfil: dict, polizas: pd.DataFrame, matriz: pd.DataFrame, ev: pd.DataFrame,
    res: pd.DataFrame, sims: int, horizonte: int = 1, fmt_fn=None, fmt2_fn=None,
) -> dict:
    """Auditoría calibrada, beneficios incluidos y efectos prácticos."""
    fmt_fn = fmt_fn or (lambda x: f"${x:,.0f}")
    fmt2_fn = fmt2_fn or (lambda x: f"${x:,.2f}")
    H = max(int(horizonte), 1)
    val_tot = valor_total_patrimonio(perfil)
    bruto_anual = np.bincount(ev["anio"].values, weights=ev["perdida"].values, minlength=int(sims))
    golpe_p99 = float(np.quantile(bruto_anual, 0.99)) if len(bruto_anual) else val_tot * 0.25
    prima_min = float(polizas["prima_total"].min()) if len(polizas) > 1 else None

    auditoria, beneficios, alertas = [], [], []
    for _, p in polizas.iterrows():
        aseg = p["aseguradora"]
        sub = matriz[matriz["aseguradora"] == aseg]
        r_sim = res[res["aseguradora"] == aseg].iloc[0]
        aud = auditar_poliza(p, perfil, sub, r_sim, ev, bruto_anual, int(sims), H)
        auditoria.append(aud)
        beneficios.append(_beneficios_poliza(aud, sub, val_tot, prima_min is not None and float(p["prima_total"]) == prima_min, fmt_fn, fmt2_fn))
        alertas.extend(alertas_poliza(aud, perfil, val_tot, fmt_fn, fmt2_fn))

    dano_mod = max(2500.0, round(val_tot * 0.03, -2))
    dano_sev = max(12000.0, round(val_tot * 0.25, -2))
    tabla_ef, explicaciones = efectos_practicos(perfil, polizas, matriz, ev, dano_mod, dano_sev, fmt_fn)

    return {
        "cliente": perfil.get("cliente", ""),
        "val_total": val_tot,
        "golpe_p99": golpe_p99,
        "dano_moderado": dano_mod,
        "dano_severo": dano_sev,
        "auditoria_polizas": auditoria,
        "beneficios_por_poliza": beneficios,
        "alertas": alertas,
        "tabla_efectos": tabla_ef,
        "explicaciones_practicas": explicaciones,
    }


def generar_resumen_cliente(perfil: dict, res: pd.DataFrame, diag: dict, fmt_fn, fmt2_fn) -> str:
    """Redacta una propuesta ejecutiva en lenguaje cotidiano lista para enviar al cliente."""
    mejor_costo = res.loc[res["Costo total esperado"].idxmin(), "aseguradora"]
    mejor_topsis = res.loc[res["Puntaje multicriterio"].idxmax(), "aseguradora"]

    lineas = [
        f"PROPUESTA Y ANÁLISIS DE PROTECCIÓN PATRIMONIAL — {perfil.get('cliente', 'Cliente')}",
        "",
        "1. ¿POR QUÉ ES IMPORTANTE ASEGURAR TU PATRIMONIO HOY?",
        f"Tu patrimonio expuesto asciende a {fmt2_fn(diag['val_total'])} "
        f"(Edificio: {fmt_fn(perfil['val_edificio'])}, Inventario: {fmt_fn(perfil['val_inventario'])}, "
        f"Mobiliario/Equipo: {fmt_fn(perfil['val_mobiliario'])}, Lucro cesante: {fmt_fn(perfil['val_lucro'])}). "
        f"En un escenario crítico, una pérdida puede superar los {fmt_fn(diag['golpe_p99'])} de golpe. "
        "Con una póliza bien estructurada, transfieres ese riesgo catastrófico por una inversión diaria mínima.",
        "",
        "2. BENEFICIOS CLAVE QUE TE INCLUYE CADA COTIZACIÓN",
    ]
    for ben in diag["beneficios_por_poliza"]:
        lineas.append(f"\n[{ben['aseguradora']}]")
        lineas.extend(f"  ✓ {b.replace('**', '')}" for b in ben["beneficios"])
        if ben["excluidos"]:
            lineas.append(f"  ! No incluye: {', '.join(ben['excluidos'])}.")

    lineas.extend([
        "",
        "3. EFECTOS PRÁCTICOS EN LA VIDA REAL (EJEMPLOS CON TUS PROPIOS MONTOS)",
        f"Cómo responde cada póliza ante un daño moderado ({fmt_fn(diag['dano_moderado'])}) o severo ({fmt_fn(diag['dano_severo'])}):",
        *(f"• {e['peligro']}: {e['texto'].replace('**', '')}" for e in diag["explicaciones_practicas"]),
        "",
    ])
    if mejor_costo == mejor_topsis:
        lineas.append(f"4. RECOMENDACIÓN PRINCIPAL\nLa alternativa más conveniente es {mejor_topsis}: logra el menor costo total esperado junto con el mejor respaldo integral.")
    else:
        lineas.append(f"4. RECOMENDACIÓN PRINCIPAL\n• Menor costo total esperado en el tiempo: {mejor_costo}.\n• Mejor equilibrio entre coberturas, deducibles y RC: {mejor_topsis}.")

    puntos = [a["cliente_txt"] for a in diag["alertas"] if a["severidad"] in ("critica", "advertencia")]
    if puntos:
        lineas.extend(["", "5. PUNTOS IMPORTANTES A CONSIDERAR ANTES DE CONTRATAR", *(f"• {t}" for t in puntos[:5])])
    return "\n".join(lineas)
