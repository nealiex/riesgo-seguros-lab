"""Lectura de cotizaciones PDF en memoria RAM (sin envío de datos a terceros)."""

from __future__ import annotations

import json
import re
import urllib.request

from pypdf import PdfReader

from riesgo.core.catalogos import PELIGROS_INDEX
from riesgo.core.moneda import convertir_monto

# Soporta montos con comas o enteros con/sin decimales (ej. 250,000.00, 250,000, 50000.50)
NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?)"
MONEDA_PREF = r"(?:US\$|USD|\$|Lps\.?|HNL|L\.|\bL\s)"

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

# Patrones por peligro estándar del motor actuarial
PATRONES_PELIGRO: list[tuple[str, str]] = [
    ("Incendio / rayo", r"incendio|rayo|fuego|cobertura\s+b[aá]sica"),
    ("Explosión", r"explosi[oó]n|implosi[oó]n"),
    ("Agua: tuberías / tanques / derrames", r"tuber[ií]as?|ca[ñn]er[ií]as?|tanques?|derrames?|rotura\s+de\s+tub|escape\s+de\s+agua|da[ñn]os?\s+por\s+agua"),
    ("Agua: lluvia / filtración / aguas negras", r"lluvias?|filtraci[oó]n|aguas?\s+negras?|desbordamiento\s+de\s+canales"),
    ("Daño eléctrico", r"da[ñn]os?\s+el[eé]ctricos?|corto\s*circuito|equipos?\s+el[eé]ctricos?|sobrevoltaje|corriente\s+el[eé]ctrica"),
    ("Sismo", r"sismo|terremoto|temblor|erupci[oó]n\s+volc[aá]nica|movimiento\s+tel[uú]rico"),
    ("Huracán / viento / granizo", r"hurac[aá]n|vientos?|tempestad|tormenta|granizo|cicl[oó]n|tif[oó]n"),
    ("Inundación", r"inundaci[oó]n|maremoto|marejada|anegaci[oó]n|desbordamiento"),
    ("Daño malicioso / motín / colisión", r"da[ñn]o\s+malicioso|mot[ií]n|huelga|disturbio|conmoci[oó]n\s+civil|colisi[oó]n|impacto\s+de\s+veh[ií]culos?|vandalismo"),
]

PELIGROS_CATASTROFICOS = ["Sismo", "Huracán / viento / granizo", "Inundación"]
_RE_CATASTROFICO = re.compile(r"catastr[oó]fic|fen[oó]menos?\s+de\s+la\s+naturaleza|riesgos?\s+de\s+la\s+naturaleza", re.I)
_RE_GENERAL = re.compile(r"dem[aá]s\s+(?:riesgos?|coberturas?|peligros?)|otros?\s+riesgos?|resto\s+de\s+(?:coberturas?|riesgos?)|deducible\s+general|toda\s+otra\s+p[eé]rdida", re.I)
_RE_EXCLUIDO = re.compile(r"\b(?:no\s+cubierto|excluid[oa]s?|sin\s+cobertura|no\s+incluye|no\s+incluido|no\s+amparado|no\s+cubre)\b", re.I)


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


def _moneda_token(pref: str, moneda_def: str) -> str:
    tok = pref.strip().upper()
    if tok.startswith(("L", "H")):
        return "HNL"
    if tok.startswith(("$", "U")):
        return "USD"
    return moneda_def


def _parsear_tramo_deducible(frag: str, moneda_pol: str, tc: float) -> dict | None:
    """Extrae (pct_perdida, pct_suma, minimo) de un fragmento de texto de deducible."""
    if re.search(r"\bsin\s+deducible\b", frag, re.I):
        return {"pct_perdida": 0.0, "pct_suma": 0.0, "minimo": 0.0}

    pct_perdida, pct_suma, minimo = 0.0, 0.0, 0.0
    encontro = False

    # Porcentajes sobre suma asegurada
    m_ps = re.search(
        r"(\d+(?:\.\d+)?)\s*%\s*(?:sobre|de|del)?\s*(?:la\s+|el\s+)?(?:suma\s+asegurada|s\.?\s*a\.?|valor\s+(?:total\s+)?asegurado|l[ií]mite\s+asegurado)",
        frag,
        re.I,
    )
    if m_ps:
        pct_suma = min(float(m_ps.group(1)), 100.0)
        encontro = True

    # Porcentajes sobre pérdida / reclamo / siniestro
    m_pl = re.search(
        r"(\d+(?:\.\d+)?)\s*%\s*(?:sobre|de|del|por)?\s*(?:la\s+|el\s+)?(?:p[eé]rdida|reclamo|siniestro|da[ñn]o|valor\s+del\s+siniestro|evento)",
        frag,
        re.I,
    )
    if m_pl:
        pct_perdida = min(float(m_pl.group(1)), 100.0)
        encontro = True

    # Porcentaje genérico si no especificó base (ej. "Deducible: 5%, mínimo $500")
    if not encontro:
        m_pgen = re.search(r"(\d+(?:\.\d+)?)\s*%", frag)
        if m_pgen:
            val_p = min(float(m_pgen.group(1)), 100.0)
            if re.search(r"suma\s+asegurada|valor\s+asegurado", frag, re.I):
                pct_suma = val_p
            else:
                pct_perdida = val_p
            encontro = True

    # Monto mínimo o deducible fijo
    m_min = (
        re.search(r"m[ií]n(?:imo|\.?)\s*(?:de\s*)?(" + MONEDA_PREF + r")?\s*" + NUM, frag, re.I)
        or re.search(r"(?:deducible(?:\s+fijo)?|fijo)\s*(?:de|:)?\s*(" + MONEDA_PREF + r")\s*" + NUM, frag, re.I)
        or re.search(r"(" + MONEDA_PREF + r")\s*" + NUM + r"\s*(?:m[ií]n(?:imo|\.?)|por\s+(?:evento|siniestro|reclamo|ocurrencia))", frag, re.I)
    )
    if m_min:
        pref_m, num_m = m_min.group(1) or "", _num(m_min.group(2))
        mon_m = _moneda_token(pref_m, moneda_pol)
        minimo = round(convertir_monto(num_m, mon_m, moneda_pol, tc), 2)
        encontro = True
    elif not encontro:
        # Línea corta estilo "Incendio: $500" o "Incendio: L. 10,000"
        m_fijo = re.search(r"(" + MONEDA_PREF + r")\s*" + NUM, frag, re.I)
        if m_fijo:
            mon_m = _moneda_token(m_fijo.group(1), moneda_pol)
            val_fijo = round(convertir_monto(_num(m_fijo.group(2)), mon_m, moneda_pol, tc), 2)
            # Evitar confundir sumas aseguradas grandes con deducibles fijos
            if convertir_monto(val_fijo, moneda_pol, "USD", tc) <= 15000.0:
                minimo = val_fijo
                encontro = True

    return {"pct_perdida": pct_perdida, "pct_suma": pct_suma, "minimo": minimo} if encontro else None


def _parsear_regla_deducible(texto_regla: str, moneda_pol: str, tc: float) -> dict | None:
    """Parsea deducible simple o escalonado por umbral (ej. 'hasta $35,000 ... arriba de $35,000 ...')."""
    m_um = re.search(
        r"(?:arriba\s+de|mayor(?:es)?\s+(?:a|de)|sobre|en\s+exceso\s+de|superior(?:es)?\s+a)\s*(" + MONEDA_PREF + r")?\s*" + NUM,
        texto_regla,
        re.I,
    )
    if m_um:
        parte_baja = texto_regla[: m_um.start()]
        parte_alta = texto_regla[m_um.end() :]
        tramo_b = _parsear_tramo_deducible(parte_baja, moneda_pol, tc)
        tramo_a = _parsear_tramo_deducible(parte_alta, moneda_pol, tc)
        if tramo_b and tramo_a:
            mon_u = _moneda_token(m_um.group(1) or "", moneda_pol)
            umbral = round(convertir_monto(_num(m_um.group(2)), mon_u, moneda_pol, tc), 2)
            return {
                **tramo_b,
                "umbral_perdida": umbral,
                "pct_perdida_arriba": tramo_a["pct_perdida"],
                "pct_suma_arriba": tramo_a["pct_suma"],
                "minimo_arriba": tramo_a["minimo"],
            }

    tramo = _parsear_tramo_deducible(texto_regla, moneda_pol, tc)
    if not tramo:
        return None
    return {**tramo, "umbral_perdida": 0.0, "pct_perdida_arriba": 0.0, "pct_suma_arriba": 0.0, "minimo_arriba": 0.0}


def extraer_matriz_deducibles(t: str, moneda: str | None = None, tc: float = 26.0) -> list[dict]:
    """Detecta automáticamente coberturas y deducibles por peligro desde el texto del PDF."""
    mon_pol = moneda or detectar_moneda(t)
    lineas = [ln.strip() for ln in t.splitlines() if ln.strip()]

    especificos: dict[str, dict] = {}
    excluidos: set[str] = set()
    regla_cat: dict | None = None
    regla_gen: dict | None = None

    en_seccion_ded = False
    i = 0
    while i < len(lineas):
        ln = lineas[i]
        if re.search(r"^\s*deducibles?\b", ln, re.I):
            en_seccion_ded = True
        elif re.search(r"^\s*(?:prima\s+total|forma\s+de\s+pago|vigencia|observaciones\s+generales)\b", ln, re.I):
            en_seccion_ded = False

        pels_ln = [nombre for nombre, rx in PATRONES_PELIGRO if re.search(rx, ln, re.I)]
        es_cat = bool(_RE_CATASTROFICO.search(ln))
        es_gen = bool(_RE_GENERAL.search(ln))

        # Si la línea menciona un peligro pero el deducible está en la línea siguiente, unirlas
        bloque = ln
        if (pels_ln or es_cat or es_gen) and not re.search(r"%|\bdeducible\b|m[ií]n|no\s+cubierto|excluid", ln, re.I):
            if i + 1 < len(lineas):
                sig = lineas[i + 1]
                pels_sig = [nombre for nombre, rx in PATRONES_PELIGRO if re.search(rx, sig, re.I)]
                if not pels_sig and re.search(r"%|m[ií]n|deducible|no\s+cubierto|excluid|" + MONEDA_PREF, sig, re.I):
                    bloque = f"{ln} {sig}"
                    i += 1

        # Exclusión explícita en línea/bloque
        if pels_ln and _RE_EXCLUIDO.search(bloque):
            for pel in pels_ln:
                excluidos.add(pel)
            i += 1
            continue

        regla = None
        if en_seccion_ded or re.search(r"deducible|m[ií]n(?:imo|\.?)|%|sin\s+deducible", bloque, re.I):
            regla = _parsear_regla_deducible(bloque, mon_pol, tc)

        if regla:
            if pels_ln:
                for pel in pels_ln:
                    especificos[pel] = regla
            if es_cat:
                regla_cat = regla
            elif es_gen and not pels_ln:
                regla_gen = regla

        i += 1

    resultados = []
    for pel in PELIGROS_INDEX:
        if pel in excluidos and pel not in especificos:
            resultados.append({
                "peligro": pel, "cubre": False, "detectado": True,
                "pct_perdida": 0.0, "pct_suma": 0.0, "minimo": 0.0,
                "umbral_perdida": 0.0, "pct_perdida_arriba": 0.0, "pct_suma_arriba": 0.0, "minimo_arriba": 0.0,
            })
        elif pel in especificos:
            resultados.append({"peligro": pel, "cubre": True, "detectado": True, **especificos[pel]})
        elif pel in PELIGROS_CATASTROFICOS and regla_cat is not None:
            resultados.append({"peligro": pel, "cubre": True, "detectado": True, **regla_cat})
        elif regla_gen is not None:
            resultados.append({"peligro": pel, "cubre": True, "detectado": True, **regla_gen})
        else:
            resultados.append({
                "peligro": pel, "cubre": True, "detectado": False,
                "pct_perdida": 0.0, "pct_suma": 0.0, "minimo": 0.0,
                "umbral_perdida": 0.0, "pct_perdida_arriba": 0.0, "pct_suma_arriba": 0.0, "minimo_arriba": 0.0,
            })
    return resultados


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
    moneda_salida = "USD" if convertir_a_usd else moneda
    deducibles = extraer_matriz_deducibles(t, moneda=moneda_salida, tc=tc)

    return {
        "aseguradora": next((nombre for clave, nombre in ASEGURADORAS_HN if clave in low), ""),
        "moneda": moneda_salida,
        "moneda_detectada": etiqueta_moneda,
        "prima_total": round(max(map(_num, pt)) / div, 2) if pt else None,
        "prima_neta": round(_num(pn[0]) / div, 2) if pn else None,
        "suma_asegurada": round(_num(sa[0]) / div, 2) if sa else None,
        "asegurado": mt_aseg.group(1).strip() if mt_aseg else "",
        "giro": giro_txt,
        "giro_sugerido": _sugerir_giro(giro_txt + " " + t[:1500]),
        "rc_limite": round(_num(mt_rc.group(1)) / div, 2) if mt_rc else None,
        "lineas_deducible": [ln.strip() for ln in t.splitlines() if re.search(r"deducible|m[ií]nimo", ln, re.I)][:15],
        "deducibles_detectados": deducibles,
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
