"""Lectura de cotizaciones PDF en memoria RAM (sin envío de datos a terceros)."""

from __future__ import annotations

import json
import re
import urllib.request

from pypdf import PdfReader

from riesgo.core.catalogos import PELIGROS_INDEX

# Soporta montos con comas o enteros con/sin decimales (ej. 250,000.00, 250,000, 50000.50)
NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?)"

ASEGURADORAS_HN = [
    ("davivienda", "Davivienda Seguros"),
    ("seguros del pa", "BI Seguros del País"),
    ("banpais", "BI Seguros del País"),
    ("ficohsa", "Ficohsa Seguros"),
    ("mapfre", "Mapfre Honduras"),
    ("atlantida", "Seguros Atlántida"),
    ("atlántida", "Seguros Atlántida"),
    ("pan-american", "Pan-American Life"),
    ("assa", "ASSA Compañía de Seguros"),
]

MAPEO_GIROS = [
    (["mueble", "mobiliario", "madera", "carpinter", "papel", "textil", "colchon"], "Venta o bodega de mobiliario, madera, papel o textiles"),
    (["restaurante", "cocina", "panader", "cafeter", "alimentos preparados"], "Restaurante / Panadería / Cocina industrial"),
    (["supermercado", "abarrot", "frigor", "carnic", "lacte"], "Supermercado / Abarrotería / Cadena de frío"),
    (["taller", "manufactura", "fábrica", "fabrica", "imprenta", "metalmec"], "Taller / Manufactura ligera / Imprenta"),
    (["bodega", "almacen", "almacén", "logístic", "logistic", "distribu"], "Bodega logística / Almacenamiento general"),
    (["oficina", "clínica", "clinica", "consultorio", "servicio", "despacho", "condominio", "torre"], "Oficinas / Servicios profesionales / Clínicas"),
]


def leer_pdf(archivo) -> str:
    """Extrae texto del PDF directamente en memoria RAM sin escribir archivos temporales."""
    if hasattr(archivo, "seek"):
        archivo.seek(0)
    pags = PdfReader(archivo).pages
    try:
        return "\n".join((p.extract_text(extraction_mode="layout") or "") for p in pags)
    except TypeError:
        return "\n".join((p.extract_text() or "") for p in pags)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _sugerir_giro(texto: str) -> str:
    low = texto.lower()
    for claves, categoria in MAPEO_GIROS:
        if any(c in low for c in claves):
            return categoria
    return "Comercio minorista general"


def detectar_moneda(texto: str) -> str:
    """Detecta si una cotización está expresada en HNL (Lempiras) o USD (Dólares)."""
    m_exp = re.search(r"moneda\s*[:\-]?\s*(lempiras?|hnl|lps\.?|d[oó]lares?|usd|us\$)", texto, re.I)
    if m_exp:
        tok = m_exp.group(1).lower()
        return "HNL" if tok.startswith(("l", "h")) else "USD"

    n_lps = len(re.findall(r"(?:(?<!\w)L\.?\s*\d|\bLps\.?(?:\s|\d|$)|\bHNL\b|\blempiras?\b)", texto, re.I))
    n_usd = len(re.findall(r"(?:\bUSD\b|US\$|\$\s*\d|\bd[oó]lares?\b)", texto, re.I))
    return "HNL" if n_lps > n_usd else "USD"


def extraer_campos(t: str, tc: float = 26.0, convertir_a_usd: bool = False) -> dict:
    """Extrae campos conservando la moneda nativa detectada (HNL o USD) sin convertir automáticamente."""
    low = t.lower()
    moneda = detectar_moneda(t)
    es_lempiras = moneda == "HNL"
    div = tc if (es_lempiras and convertir_a_usd) else 1.0

    pt = re.findall(r"prima\s+total(?:\s+anual)?[^0-9\n]{0,80}?" + NUM, t, re.I)
    pn = re.findall(r"prima\s+neta[^0-9\n]{0,40}?" + NUM, t, re.I)
    sa = re.findall(r"suma\s+asegurada[^0-9\n]{0,40}?" + NUM, t, re.I)

    mt_aseg = re.search(r"(?:asegurado|cliente):\s*(.+)", t, re.I)
    mt_giro = re.search(r"giro\s+del\s+negocio:?\s*(.+)", t, re.I)
    giro_txt = mt_giro.group(1).strip() if mt_giro else ""

    mt_rc = (
        re.search(r"responsabilidad\s+civil[^\n]{0,80}?(?:US\$|USD|\$|L\.|Lps\.?|HNL|\bL\s)\s*" + NUM, t, re.I)
        or re.search(r"responsabilidad\s+civil\s+predios[^\n]*?" + NUM, t, re.I)
    )

    etiqueta_moneda = (
        "HNL (convertido a USD)" if (es_lempiras and convertir_a_usd)
        else ("HNL (Lempiras)" if es_lempiras else "USD (Dólares)")
    )

    return {
        "aseguradora": next((nombre for clave, nombre in ASEGURADORAS_HN if clave in low), ""),
        "moneda": "USD" if convertir_a_usd else moneda,
        "moneda_detectada": etiqueta_moneda,
        "prima_total": round(max(map(_num, pt)) / div, 2) if pt else None,
        "prima_neta": round(_num(pn[0]) / div, 2) if pn else None,
        "suma_asegurada": round(_num(sa[0]) / div, 2) if sa else None,
        "asegurado": mt_aseg.group(1).strip() if mt_aseg else "",
        "giro": giro_txt,
        "giro_sugerido": _sugerir_giro(giro_txt + " " + t[:1500]),
        "rc_limite": round(_num(mt_rc.group(1)) / div, 2) if mt_rc else None,
        "lineas_deducible": [ln.strip() for ln in t.splitlines() if re.search(r"deducible|m[ií]nimo", ln, re.I)][:15],
    }


def extraer_con_llm(
    texto: str,
    modelo: str = "qwen2.5:7b",
    url: str = "http://localhost:11434/api/generate",
    moneda: str = "USD",
):
    """Opcional: consulta únicamente un modelo local en localhost (Ollama), sin enviar datos a internet."""
    prompt = (
        "Extrae de esta cotización de seguro un JSON con la clave 'deducibles': lista de objetos con "
        "peligro (uno exacto de " + json.dumps(PELIGROS_INDEX, ensure_ascii=False) + "), cubre (1 si el texto lo cubre, 0 si no), "
        f"pct_perdida, pct_suma (en porcentaje 0 a 100, ejemplo: 2% = 2.0, 5% = 5.0) y minimo (en {moneda}, sin convertir de moneda). "
        "Si un peligro no aparece cubierto, cubre=0. Responde SOLO JSON.\n\n" + texto[:12000]
    )
    try:
        req = urllib.request.Request(
            url,
            json.dumps({"model": modelo, "prompt": prompt, "stream": False, "format": "json"}).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(json.loads(resp.read())["response"]).get("deducibles")
    except Exception:
        return None
