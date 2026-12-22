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
MONEDA_PREF = r"(?:US\$|USD|\$|Lps\.?|HNL|L\.|(?<![A-Za-z])L(?=\s*\d))"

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
    ("lafise", "Seguros LAFISE"),
    ("equidad", "Seguros Equidad"),
    ("crefisa", "Seguros Crefisa"),
    ("bolivar", "Seguros Bolívar"),
    ("bolívar", "Seguros Bolívar"),
]

MAPEO_GIROS = [
    (["clínica", "clinica", "cínica", "cinica", "odontol", "médic", "medic", "consultorio", "oficina", "despacho", "condominio", "torre", "servicio"], "Oficinas / Servicios profesionales / Clínicas"),
    (["restaurante", "cocina", "panader", "cafeter", "alimentos preparados"], "Restaurante / Panadería / Cocina industrial"),
    (["supermercado", "abarrot", "frigor", "carnic", "lacte"], "Supermercado / Abarrotería / Cadena de frío"),
    (["taller", "manufactura", "fábrica", "fabrica", "imprenta", "metalmec"], "Taller / Manufactura ligera / Imprenta"),
    (["bodega", "almacen", "almacén", "logístic", "logistic", "distribu"], "Bodega logística / Almacenamiento general"),
    (["mueble", "mobiliario", "madera", "carpinter", "papel", "textil", "colchon"], "Venta o bodega de mobiliario, madera, papel o textiles"),
]

PATRONES_PELIGRO: list[tuple[str, str]] = [
    ("Incendio / rayo", r"\bincendio\b|\brayo\b|\bfuego\b|cobertura\s+b[aá]sica"),
    ("Explosión", r"explosi[oó]n|implosi[oó]n"),
    ("Agua: tuberías / tanques / derrames", r"tuber[ií]as?|ca[ñn]er[ií]as?|tanques?|derrames?|rotura\s+de\s+tub|escape\s+de\s+agua|da[ñn]os?\s+por\s+agua"),
    ("Agua: lluvia / filtración / aguas negras", r"lluvias?|filtraci[oó]n|aguas?\s+negras?|desbordamiento\s+de\s+canales"),
    ("Daño eléctrico", r"da[ñn]os?\s+el[eé]ctricos?|corto\s*circuito|sobrevoltaje|corrientes?\s+el[eé]ctricas?|aparatos?\s+el[eé]ctricos?"),
    ("Sismo", r"\bsismo\b|terremoto|temblor|erupci[oó]n\s+volc[aá]nica|movimiento\s+tel[uú]rico"),
    ("Huracán / viento / granizo", r"hurac[aá]n|vientos?|tempestad|tormenta|granizo|cicl[oó]n|tif[oó]n"),
    ("Inundación", r"inundaci[oó]n|maremoto|marejada|anegaci[oó]n|desbordamiento"),
    ("Daño malicioso / motín / colisión", r"da[ñn]o\s+malicioso|mot[ií]n|huelga|disturbio|conmoci[oó]n\s+civil|colisi[oó]n|impacto\s+de\s+veh[ií]culos?|vandalismo"),
]

PELIGROS_CATASTROFICOS = ["Sismo", "Huracán / viento / granizo", "Inundación"]
_RE_CATASTROFICO = re.compile(r"catastr[oó]fic|fen[oó]menos?\s+de\s+la\s+naturaleza|riesgos?\s+de\s+la\s+naturaleza", re.I)
_RE_GENERAL = re.compile(r"dem[aá]s\s+(?:riesgos?|coberturas?|peligros?)|otros?\s+riesgos?|resto\s+de\s+(?:coberturas?|riesgos?)|deducible\s+general|toda\s+otra\s+p[eé]rdida", re.I)
_RE_EXCLUIDO = re.compile(r"\b(?:no\s+cubierto|excluid[oa]s?|sin\s+cobertura|no\s+incluye|no\s+incluido|no\s+amparado|no\s+cubre)\b", re.I)
_RE_SUBLIMITE_AJENO = re.compile(
    r"^(?:(?:sub|td)\d+\s*[-–]\s*)?(?:responsabilidad\s+(?:civil|legal)|r\.?\s*c\.?\b|robo\b|rotura\s+de\s+(?:maquinaria|cristales)|(?:ca[ií]da\s+de\s+)?r[oó]tulos|calles,\s*patios|transporte\s+incidental|equipo\s+electr[oó]nico)",
    re.I,
)


def leer_pdf(archivo) -> str:
    """Extrae texto del PDF directamente en memoria RAM sin escribir archivos temporales."""
    if hasattr(archivo, "seek"):
        archivo.seek(0)
    pags = PdfReader(archivo).pages
    try:
        return "\n".join((p.extract_text(extraction_mode="layout") or "") for p in pags)
    except TypeError:
        return "\n".join((p.extract_text() or "") for p in pags)


def _normalizar_texto(t: str) -> str:
    """Colapsa espacios horizontales excesivos y repara separadores rotos en números."""
    lineas = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.splitlines()]
    out = "\n".join(ln for ln in lineas if ln)
    out = re.sub(r"(\d),\s+(\d{3}\b)", r"\1,\2", out)
    out = re.sub(r"(\d)\.\s+(\d)", r"\1.\2", out)
    return out


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _sugerir_giro(giro_explicit: str, texto_completo: str = "") -> str:
    for fuente in (giro_explicit, texto_completo):
        low = (fuente or "").lower()
        if not low.strip():
            continue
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

    n_lps = len(re.findall(r"(?:(?<![A-Za-z])L\.?\s*\d|\bLps\.?(?:\s|\d|$)|\bHNL\b|\blempiras?\b)", texto, re.I))
    n_usd = len(re.findall(r"(?:\bUSD\b|US\$|\$\s*\d|\bd[oó]lares?\b)", texto, re.I))
    return "HNL" if n_lps > n_usd else "USD"


def _moneda_token(pref: str, moneda_def: str) -> str:
    tok = pref.strip().upper()
    if tok.startswith(("L", "H")):
        return "HNL"
    if tok.startswith(("$", "U")):
        return "USD"
    return moneda_def


def _elegir_monto_en_moneda(frag: str, moneda_pol: str, tc: float) -> float | None:
    """Si un texto lista dos monedas (ej. 'Lps. 10,000.00 o $ 500.00'), elige la que coincide con moneda_pol."""
    pares = re.findall(r"(" + MONEDA_PREF + r")\s*" + NUM, frag, re.I)
    if not pares:
        m_solo = re.search(NUM, frag)
        return _num(m_solo.group(1)) if m_solo else None
    convertidos = [(_moneda_token(pref, moneda_pol), _num(num_s)) for pref, num_s in pares]
    for mon_m, val in convertidos:
        if mon_m == moneda_pol:
            return round(val, 2)
    mon_m, val = convertidos[0]
    return round(convertir_monto(val, mon_m, moneda_pol, tc), 2)


def _parsear_tramo_deducible(frag: str, moneda_pol: str, tc: float) -> dict | None:
    """Extrae (pct_perdida, pct_suma, minimo) de un fragmento de deducible."""
    if re.search(r"\bsin\s+deducible\b", frag, re.I):
        return {"pct_perdida": 0.0, "pct_suma": 0.0, "minimo": 0.0}

    pct_perdida, pct_suma, minimo = 0.0, 0.0, 0.0
    encontro = False

    m_ps = re.search(
        r"(\d+(?:\.\d+)?)\s*%\s*(?:\([^)]{1,30}\)\s*)?(?:sobre|de|del)?\s*(?:el\s+valor\s+(?:de\s+la\s+|del\s+)?|la\s+|el\s+)?(?:suma\s+asegurada|s\.?\s*a\.?|valor\s+(?:total\s+)?asegurado|l[ií]mite\s+asegurado)",
        frag,
        re.I,
    )
    if m_ps:
        pct_suma = min(float(m_ps.group(1)), 100.0)
        encontro = True

    m_pl = re.search(
        r"(\d+(?:\.\d+)?)\s*%\s*(?:\([^)]{1,30}\)\s*)?(?:sobre|de|del|por)?\s*(?:el\s+valor\s+(?:del\s+)?(?:de\s+la\s+|del\s+)?|la\s+|el\s+)?(?:p[eé]rdida|reclamo|siniestro|da[ñn]o|evento)",
        frag,
        re.I,
    )
    if m_pl:
        pct_perdida = min(float(m_pl.group(1)), 100.0)
        encontro = True

    if not encontro:
        m_pgen = re.search(r"(\d+(?:\.\d+)?)\s*%", frag)
        if m_pgen:
            val_p = min(float(m_pgen.group(1)), 100.0)
            if re.search(r"suma\s+asegurada|valor\s+asegurado", frag, re.I):
                pct_suma = val_p
            else:
                pct_perdida = val_p
            encontro = True

    # Buscar mínimo (respetando pares duales como "mínimo de Lps. 10,000.00 o $ 500.00")
    m_min_hdr = re.search(
        r"m[ií]n(?:imo|\.?)\s*(?:de\s*)?((?:" + MONEDA_PREF + r"\s*)?" + NUM + r"(?:\s*(?:o|\/)\s*(?:" + MONEDA_PREF + r"\s*)?" + NUM + r")?)",
        frag,
        re.I,
    )
    if m_min_hdr:
        val_min = _elegir_monto_en_moneda(m_min_hdr.group(1), moneda_pol, tc)
        if val_min is not None:
            minimo = val_min
            encontro = True
    else:
        m_fijo = re.search(r"(" + MONEDA_PREF + r")\s*" + NUM + r"(?:\s*(?:toda\s+y\s+cada|por\s+(?:evento|siniestro|reclamo|ocurrencia)|fijo))?", frag, re.I)
        if m_fijo and not encontro:
            mon_m = _moneda_token(m_fijo.group(1), moneda_pol)
            val_fijo = round(convertir_monto(_num(m_fijo.group(2)), mon_m, moneda_pol, tc), 2)
            if convertir_monto(val_fijo, moneda_pol, "USD", tc) <= 15000.0:
                minimo = val_fijo
                encontro = True

    return {"pct_perdida": pct_perdida, "pct_suma": pct_suma, "minimo": minimo} if encontro else None


def _parsear_regla_deducible(texto_regla: str, moneda_pol: str, tc: float, regla_cat: dict | None = None) -> dict | None:
    """Parsea deducible simple o escalonado por umbral (incluyendo referencia a deducible catastrófico)."""
    # Caso A: "reclamos menores (y/o iguales) a <UMBRAL> ... <TRAMO_BAJO> ... mayor ... <TRAMO_ALTO|catastrófico>"
    m_menor = re.search(
        r"(?:reclamos?|p[eé]rdidas?|siniestros?)\s+menores\s+(?:y/o\s+iguales\s+)?a\s*((?:" + MONEDA_PREF + r"\s*)?" + NUM + r"(?:\s*(?:o|\/)\s*(?:" + MONEDA_PREF + r"\s*)?" + NUM + r")?)",
        texto_regla,
        re.I,
    )
    if m_menor:
        umbral = _elegir_monto_en_moneda(m_menor.group(1), moneda_pol, tc)
        resto = texto_regla[m_menor.end() :]
        m_mayor = re.search(r"(?:si\s+la\s+reclamaci[oó]n[^\n]{0,30}mayor|para\s+reclamos?\s+mayores|arriba\s+de|en\s+exceso\s+de)", resto, re.I)
        parte_baja = resto[: m_mayor.start()] if m_mayor else resto
        parte_alta = resto[m_mayor.start() :] if m_mayor else ""
        tramo_b = _parsear_tramo_deducible(parte_baja, moneda_pol, tc)
        if tramo_b and umbral:
            if re.search(r"catastr[oó]fic|inundaci[oó]n\s+y\s+reboso|deducible\s+que\s+se\s+establece", parte_alta, re.I) and regla_cat:
                tramo_a = {k: regla_cat[k] for k in ("pct_perdida", "pct_suma", "minimo")}
            else:
                tramo_a = _parsear_tramo_deducible(parte_alta, moneda_pol, tc) or (
                    {k: regla_cat[k] for k in ("pct_perdida", "pct_suma", "minimo")} if regla_cat else None
                )
            if tramo_a:
                return {
                    **tramo_b,
                    "umbral_perdida": umbral,
                    "pct_perdida_arriba": tramo_a["pct_perdida"],
                    "pct_suma_arriba": tramo_a["pct_suma"],
                    "minimo_arriba": tramo_a["minimo"],
                }

    # Caso B: "<TRAMO_BAJO> ... arriba de / mayores a <UMBRAL> ... <TRAMO_ALTO>"
    m_um = re.search(
        r"(?:arriba\s+de|mayor(?:es)?\s+(?:a|de)|en\s+exceso\s+de|superior(?:es)?\s+a)\s*(" + MONEDA_PREF + r")?\s*" + NUM,
        texto_regla,
        re.I,
    )
    if m_um:
        parte_baja = texto_regla[: m_um.start()]
        parte_alta = texto_regla[m_um.end() :]
        tramo_b = _parsear_tramo_deducible(parte_baja, moneda_pol, tc)
        tramo_a = _parsear_tramo_deducible(parte_alta, moneda_pol, tc)
        if not tramo_a and regla_cat and re.search(r"catastr[oó]fic|inundaci[oó]n\s+y\s+reboso", parte_alta, re.I):
            tramo_a = {k: regla_cat[k] for k in ("pct_perdida", "pct_suma", "minimo")}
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


def _extraer_items_deducibles(t_norm: str) -> list[str]:
    """Aísla la sección de deducibles y agrupa cada viñeta/cláusula multilínea en un solo bloque."""
    lineas = t_norm.splitlines()
    idx_ini = next((i for i, ln in enumerate(lineas) if re.search(r"(?:^|\b)deducibles?\s*:", ln, re.I) or re.match(r"^[•●\-]\s*(?:coberturas?\s+)?catastr[oó]fic", ln, re.I)), None)
    if idx_ini is None:
        idx_ini = next((i for i, ln in enumerate(lineas) if re.match(r"^deducibles?\b", ln, re.I)), None)
    if idx_ini is None:
        return [ln for ln in lineas if re.search(r"deducible|m[ií]n(?:imo|\.?)|%|no\s+cubierto|excluid", ln, re.I)]

    # Recortar en el encabezado de la siguiente sección principal
    re_fin = re.compile(
        r"^(?:detalle\s+de\s+la\s+prima|inversi[oó]n\s+en\s+prima|prima\s*:|pagos?\s+fraccionados?|vencimiento\s+de\s+cotizaci[oó]n|ley\s+y\s+jurisdicci[oó]n|condiciones\s+(?:de\s+seguro|especiales)|forma\s+de\s+pago|requisitos\s+para\s+tramitar)",
        re.I,
    )
    seccion = []
    for ln in lineas[idx_ini:]:
        if seccion and re_fin.match(ln):
            break
        # Ignorar pies de página repetidos (ej. "Código: SPN-F.DTD-02", "GVFR-013 V.11")
        if re.match(r"^(?:c[oó]digo\s*:|gvfr-|dc-confidencial|estos\s+deducibles\s+se\s+aplicar)", ln, re.I):
            continue
        limpia = re.sub(r"^deducibles?\s*:\s*", "", ln, flags=re.I).strip()
        if limpia:
            seccion.append(limpia)

    items: list[str] = []
    actual = ""
    re_bullet = re.compile(r"^(?:[•●▪]|-\s+)")
    for ln in seccion:
        if re_bullet.match(ln):
            if actual:
                items.append(actual.strip())
            actual = re_bullet.sub("", ln).strip()
        else:
            # Si no hay viñetas en absoluto (texto plano por líneas), separar cuando inicia otro peligro con ':'
            tiene_pel = any(re.match(r"^(?:deducible\s+)?" + rx, ln, re.I) for _, rx in PATRONES_PELIGRO) or _RE_CATASTROFICO.match(ln) or _RE_GENERAL.match(ln)
            if actual and tiene_pel and (":" in ln or not any(re_bullet.match(x) for x in seccion)):
                items.append(actual.strip())
                actual = ln
            else:
                actual = f"{actual} {ln}".strip() if actual else ln
    if actual:
        items.append(actual.strip())
    return items


def extraer_matriz_deducibles(t: str, moneda: str | None = None, tc: float = 26.0) -> list[dict]:
    """Detecta automáticamente coberturas y deducibles por peligro desde el texto del PDF."""
    t_norm = _normalizar_texto(t)
    mon_pol = moneda or detectar_moneda(t_norm)
    items = _extraer_items_deducibles(t_norm)

    especificos: dict[str, dict] = {}
    excluidos: set[str] = set()
    regla_cat: dict | None = None
    regla_gen: dict | None = None
    pendientes_umbral: list[tuple[str, str]] = []

    for item in items:
        if _RE_SUBLIMITE_AJENO.match(item):
            continue
        titulo = item.split(":", 1)[0] if ":" in item else item[:90]
        es_cat = bool(_RE_CATASTROFICO.search(titulo))
        es_gen = bool(_RE_GENERAL.search(titulo))
        pels = [nombre for nombre, rx in PATRONES_PELIGRO if re.search(rx, titulo, re.I)]

        if pels and _RE_EXCLUIDO.search(item) and not re.search(r"%|m[ií]n", item, re.I):
            excluidos.update(pels)
            continue

        # Si es una cláusula de Inundación Amplia que referencia al catastrófico aún no visto, procesarla al final
        if not es_cat and "Inundación" in pels and re.search(r"catastr[oó]fic|inundaci[oó]n\s+y\s+reboso", item, re.I) and regla_cat is None:
            pendientes_umbral.append(("Inundación", item))
            continue

        regla = _parsear_regla_deducible(item, mon_pol, tc, regla_cat=regla_cat)
        if not regla:
            continue

        if es_cat:
            regla_cat = regla
        elif es_gen and not pels:
            regla_gen = regla
        elif pels:
            for pel in pels:
                # Si Inundación Amplia solo repite 2% SA sin mencionar mínimo, heredar mínimo catastrófico si existe
                if pel == "Inundación" and regla["minimo"] == 0.0 and regla["umbral_perdida"] == 0.0 and regla_cat and regla_cat["minimo"] > 0:
                    regla = {**regla, "minimo": regla_cat["minimo"]}
                especificos[pel] = regla

    for pel, item in pendientes_umbral:
        regla = _parsear_regla_deducible(item, mon_pol, tc, regla_cat=regla_cat)
        if regla:
            especificos[pel] = regla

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


def _extraer_rc_limite(t_norm: str) -> float | None:
    """Extrae límite de Responsabilidad Civil ignorando la sección de Deducibles."""
    # Cortar sección de deducibles para no capturar el mínimo de deducible de RC
    sin_ded = re.split(r"(?im)^deducibles?\s*:", t_norm, maxsplit=1)[0]
    candidatos: list[float] = []
    patrones = [
        r"responsabilidad\s+civil[^\n]{0,120}?(?:hasta|l[ií]mite|luc)[\s\S]{0,60}?(?:" + MONEDA_PREF + r")\s*" + NUM,
        r"responsabilidad\s+civil[^\n]{0,90}?(?:" + MONEDA_PREF + r")\s*" + NUM,
        r"responsabilidad\s+civil\s+predios[^\n]{0,90}?" + NUM,
    ]
    for rx in patrones:
        for m in re.finditer(rx, sin_ded, re.I):
            candidatos.append(_num(m.group(1)))
    return max(candidatos) if candidatos else None


def extraer_campos(t: str, tc: float = 26.0, convertir_a_usd: bool = False) -> dict:
    """Extrae campos conservando la moneda nativa detectada (HNL o USD) sin convertir automáticamente."""
    t_norm = _normalizar_texto(t)
    low = t_norm.lower()
    moneda = detectar_moneda(t_norm)
    es_lempiras = moneda == "HNL"
    div = tc if (es_lempiras and convertir_a_usd) else 1.0

    pt = re.findall(r"prima\s+total(?:\s+anual)?[^0-9\n]{0,80}?" + NUM, t_norm, re.I)
    pn = re.findall(r"prima\s+neta(?:\s+anual)?[^0-9\n]{0,60}?" + NUM, t_norm, re.I)
    sa = (
        re.findall(r"(?:total\s+)?suma\s+asegurada(?:\s+(?:total|global))?[^0-9\n]{0,40}?" + NUM, t_norm, re.I)
    )

    mt_aseg = re.search(r"^(?:asegurado|cliente)\s*:\s*(.+)", t_norm, re.I | re.M)
    mt_giro = re.search(r"^giro(?:\s+del\s+negocio)?\s*:\s*(.+)", t_norm, re.I | re.M)
    giro_txt = mt_giro.group(1).strip() if mt_giro else ""

    rc_raw = _extraer_rc_limite(t_norm)
    etiqueta_moneda = (
        "HNL (convertido a USD)" if (es_lempiras and convertir_a_usd)
        else ("HNL (Lempiras)" if es_lempiras else "USD (Dólares)")
    )
    moneda_salida = "USD" if convertir_a_usd else moneda
    deducibles = extraer_matriz_deducibles(t_norm, moneda=moneda_salida, tc=tc)

    sin_excl = re.split(r"(?im)^(?:cl[aá]usulas?\s+de\s+)?exclusiones", t_norm, maxsplit=1)[0]
    cubre_contenidos = bool(re.search(r"\b(?:mobiliario|maquinaria|equipo\s+m[eé]dico|equipo\s+\(|inventario|mercader[ií]a|contenidos?)\b", sin_excl, re.I))
    cubre_lucro = bool(re.search(r"\b(?:lucro\s+cesante|p[eé]rdida\s+de\s+beneficios|interrupci[oó]n\s+de\s+negocios)\b", sin_excl, re.I))

    return {
        "aseguradora": next((nombre for clave, nombre in ASEGURADORAS_HN if clave in low), ""),
        "moneda": moneda_salida,
        "moneda_detectada": etiqueta_moneda,
        "prima_total": round(max(map(_num, pt)) / div, 2) if pt else None,
        "prima_neta": round(_num(pn[0]) / div, 2) if pn else None,
        "suma_asegurada": round(max(map(_num, sa)) / div, 2) if sa else None,
        "asegurado": mt_aseg.group(1).strip() if mt_aseg else "",
        "giro": giro_txt,
        "giro_sugerido": _sugerir_giro(giro_txt, t_norm[:1500]),
        "rc_limite": round(rc_raw / div, 2) if rc_raw is not None else None,
        "cubre_contenidos": cubre_contenidos,
        "cubre_lucro": cubre_lucro,
        "lineas_deducible": [ln for ln in t_norm.splitlines() if re.search(r"deducible|m[ií]n(?:imo|\.?)", ln, re.I)][:15],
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
