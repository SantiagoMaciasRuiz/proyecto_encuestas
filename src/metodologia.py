from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from unidecode import unidecode


@dataclass(frozen=True)
class DimensionDef:
    key: str
    nombre: str
    significado: str
    columnas_base: tuple[str, ...]


COL_CONOCE_EMERGENCIAS_01 = "conoce_usted_los_tipos_de_emergencias_o_desastres_que_pueden_ocurrir_en_su_comunidad_01"
COL_CAPACITACION_GRD_01 = "ha_recibido_alguna_capacitacion_taller_pedagogico_charla_simulacro_sobre_gestion_del_riesgo_de_desastres_01"
COL_FAMILIARIDAD_SAT_01 = "esta_familiarizadao_con_los_sistemas_de_monitoreo_y_alerta_temprana_en_su_comunidad_01"
COL_PERTENECE_JAC_01 = "pertenence_jac_01"
COL_VARIABILIDAD_AUMENTA_01 = "considera_que_la_variabilidad_climatica_esta_aumentando_la_vulnerabilidad_de_su_comunidad_ante_los_desastres_01"
COL_NOTO_CAMBIOS_01 = "ha_notado_algun_cambio_en_la_frecuencia_o_intensidad_de_los_desastres_en_su_comunidad_que_podria_estar_relacionado_con_la_variabilidad_climatica_01"

COL_NIVEL_CONOCIMIENTO = "como_calificaria_su_nivel_de_conocimiento_sobre_la_gestion_del_riesgo_de_desastres"
COL_PERCEPCION_VULNERABILIDAD = "percepcion_de_la_vulnerabilidad"
COL_COMUNIDAD_PREPARADA = "cree_que_su_comunidad_esta_preparada_para_enfrentar_una_emergencia_yo_desastre"
COL_PARTICIPACION_COMUNITARIA = "como_calificaria_la_participacion_de_su_comunidad_en_actividades_relacionadas_con_la_gestion_del_riesgo"
COL_COMUNIDAD_INFORMADA = "considera_que_la_comunidad_esta_informada_y_preparada_para_actuar_en_caso_de_una_emergencia_yo_desastre"
COL_EFECTIVIDAD_SAT = "que_tan_efectivo_cree_que_es_el_sistema_de_monitoreo_y_alerta_temprana_en_su_comunidad"

DIMENSIONES = (
    DimensionDef(
        key="capacidad_grd",
        nombre="Capacidad (conocimiento y formación en GRD)",
        significado="Mide nivel de conocimiento y formación comunitaria en gestión del riesgo de desastres.",
        columnas_base=(COL_CONOCE_EMERGENCIAS_01, COL_NIVEL_CONOCIMIENTO, COL_CAPACITACION_GRD_01),
    ),
    DimensionDef(
        key="preparacion_tejido",
        nombre="Preparación/Tejido (organización y disposición comunitaria)",
        significado="Mide preparación percibida, participación y organización social comunitaria.",
        columnas_base=(COL_COMUNIDAD_PREPARADA, COL_PARTICIPACION_COMUNITARIA, COL_PERTENECE_JAC_01),
    ),
    DimensionDef(
        key="alertas_comunicacion",
        nombre="Alertas/Comunicación (apropiación y efectividad percibida)",
        significado="Mide apropiación del SAT, efectividad percibida y capacidad de actuar con información.",
        columnas_base=(COL_FAMILIARIDAD_SAT_01, COL_EFECTIVIDAD_SAT, COL_COMUNIDAD_INFORMADA),
    ),
    DimensionDef(
        key="presion_percibida",
        nombre="Presión percibida (vulnerabilidad y clima percibidos)",
        significado="Mide vulnerabilidad percibida y señales de presión asociadas a variabilidad climática.",
        columnas_base=(COL_PERCEPCION_VULNERABILIDAD, COL_VARIABILIDAD_AUMENTA_01, COL_NOTO_CAMBIOS_01),
    ),
)


def norm_str(x: Any) -> str:
    if pd.isna(x):
        return ""
    return unidecode(str(x).strip().lower())


def map_bool_01(x: Any) -> float:
    s = norm_str(x)
    if not s:
        return np.nan
    if s in {"si", "s", "1", "true", "verdadero", "yes", "y"}:
        return 1.0
    if s in {"no", "n", "0", "false", "falso"}:
        return 0.0
    try:
        v = float(str(x).replace(",", "."))
        if v in {0.0, 1.0}:
            return v
    except Exception:
        pass
    return np.nan


def map_ordinal_general_0100(x: Any) -> float:
    s = norm_str(x)
    if not s:
        return np.nan

    try:
        v = float(str(x).replace(",", "."))
        if 1 <= v <= 5:
            return (v - 1) / 4 * 100
        if 1 <= v <= 3:
            return (v - 1) / 2 * 100
    except Exception:
        pass

    mapping = {
        "muy bajo": 0,
        "bajo": 25,
        "medio": 50,
        "regular": 50,
        "alto": 75,
        "muy alto": 100,
        "malo": 25,
        "bueno": 75,
        "excelente": 100,
        "inefectivo": 25,
        "poco efectivo": 40,
        "efectivo": 75,
        "muy efectivo": 100,
        "no": 0,
        "si": 100,
        "parcialmente": 50,
        "a": 100,
        "b": 50,
        "c": 0,
        "d": 25,
        "e": 75,
        "f": 0,
    }
    return float(mapping.get(s, np.nan))


def map_preparacion_0100(x: Any) -> float:
    s = norm_str(x)
    if not s:
        return np.nan
    if s in {"no"}:
        return 0.0
    if s in {"parcialmente"}:
        return 50.0
    if s in {"si"}:
        return 100.0
    return map_ordinal_general_0100(x)
