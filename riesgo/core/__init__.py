"""API pública del núcleo actuarial (sin dependencias de interfaz)."""

from riesgo.core.catalogos import (
    ALPHA_SEVERIDAD, COLS_MATRIZ, COLS_POLIZAS, DISP, ETIQUETAS_PROTECCIONES,
    GIROS, MACRO_ZONAS, MICRO_ZONAS, PELIGROS_CLIMA, PELIGROS_DEFECTO,
    PELIGROS_INDEX, SISTEMAS_ESTRUCTURALES, TIPOS_TECHO, TOPE,
)
from riesgo.core.expedientes import cotizaciones_ejemplo, exportar_expediente, importar_expediente, plantilla_matriz
from riesgo.core.liquidacion import calcular_deducible, comparar, escenario, liquidar, punto_disparo, topsis, tvar
from riesgo.core.perfil import PELIGROS_RANGO, calibrar_perfil, factores_alcance, perfil_defecto, valor_bienes_cubiertos, valor_total_patrimonio
from riesgo.core.propuesta import diagnosticar_coherencia, generar_resumen_cliente
from riesgo.core.simulacion import con_incertidumbre, muestrear_priors, priors_puntuales, resumen_incertidumbre, simular
