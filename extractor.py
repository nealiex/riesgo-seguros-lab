"""Lectura de cotizaciones PDF: procesamiento local en memoria (sin envío de datos a terceros)."""
import json
import re
import urllib.request
from pypdf import PdfReader

NUM = r"(\d{1,3}(?:,\d{3})*\.\d{2})"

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
    pags = PdfReader(archivo).pages
    try:
        return "\n".join((p.extract_text(extraction_mode="layout") or "") for p in pags)
    except TypeError:
        return "\n".join((p.extract_text() or "") for p in pags)


def _num(s):
    return float(s.replace(",", ""))


def _sugerir_giro(texto_giro: str) -> str:
    low = texto_giro.lower()
    for claves, categoria in MAPEO_GIROS:
        if any(c in low for c in claves):
            return categoria
    return "Comercio minorista general"


def extraer_campos(t: str, tc: float = 26.0) -> dict:
    d = {}
    low = t.lower()
    d["aseguradora"] = next((nombre for clave, nombre in ASEGURADORAS_HN if clave in low), "")

    n_lps = len(re.findall(r"(?:\bL\.|\bLps\.?|\bHNL\b)", t))
    n_usd = len(re.findall(r"(?:\bUSD\b|\$)", t))
    es_lempiras = n_lps > n_usd
    div = tc if es_lempiras else 1.0
    d["moneda_detectada"] = "HNL (convertido a USD)" if es_lempiras else "USD"

    pt = re.findall(r"prima\s+total(?:\s+anual)?[^0-9\n]{0,80}?" + NUM, t, re.I)
    pn = re.findall(r"prima\s+neta[^0-9\n]{0,40}?" + NUM, t, re.I)
    sa = re.findall(r"suma\s+asegurada[^0-9\n]{0,40}?" + NUM, t, re.I)
    d["prima_total"] = round(max(map(_num, pt)) / div, 2) if pt else None
    d["prima_neta"] = round(_num(pn[0]) / div, 2) if pn else None
    d["suma_asegurada"] = round(_num(sa[0]) / div, 2) if sa else None

    for clave, rx in {"asegurado": r"(?:asegurado|cliente):\s*(.+)", "giro": r"giro\s+del\s+negocio:?\s*(.+)"}.items():
        mt = re.search(rx, t, re.I)
        d[clave] = mt.group(1).strip() if mt else ""
    d["giro_sugerido"] = _sugerir_giro(d["giro"] + " " + t[:1500])

    mt = (
        re.search(r"responsabilidad\s+civil[^\n]{0,80}?(?:USD|\$|L\.|HNL)\s*" + NUM, t, re.I)
        or re.search(r"responsabilidad\s+civil\s+predios[^\n]*?" + NUM, t, re.I)
    )
    d["rc_limite"] = round(_num(mt.group(1)) / div, 2) if mt else None
    d["lineas_deducible"] = [l.strip() for l in t.splitlines() if re.search(r"deducible|m[ií]nimo", l, re.I)][:15]
    return d


def extraer_con_llm(texto, modelo="qwen2.5:7b", url="http://localhost:11434/api/generate"):
    """Opcional: consulta únicamente un modelo local en localhost (Ollama), sin enviar datos a internet."""
    from motor import PELIGROS_DEFECTO

    peligros = list(PELIGROS_DEFECTO.index)
    prompt = (
        "Extrae de esta cotización de seguro un JSON con la clave 'deducibles': lista de objetos con "
        "peligro (uno exacto de " + json.dumps(peligros, ensure_ascii=False) + "), cubre (1 si el texto lo cubre, 0 si no), "
        "pct_perdida, pct_suma (en porcentaje 0 a 100, ejemplo: 2% = 2.0, 5% = 5.0) y minimo (USD). Si un peligro no aparece cubierto, cubre=0. "
        "Responde SOLO JSON.\n\n" + texto[:12000]
    )
    try:
        req = urllib.request.Request(
            url,
            json.dumps({"model": modelo, "prompt": prompt, "stream": False, "format": "json"}).encode(),
            {"Content-Type": "application/json"},
        )
        resp = json.loads(urllib.request.urlopen(req, timeout=300).read())
        return json.loads(resp["response"]).get("deducibles")
    except Exception:
        return None