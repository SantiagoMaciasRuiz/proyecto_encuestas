from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Tuple

import numpy as np
import pandas as pd

SIN_DATO = "Sin dato"

@dataclass(frozen=True)
class SemaforoPalette:
    rojo: str
    amarillo: str
    verde: str
    gris: str

def is_missing(x: Any) -> bool:
    if x is None:
        return True
    if isinstance(x, float) and math.isnan(x):
        return True
    if pd.isna(x):
        return True
    s = str(x).strip().lower()
    return s in {"nan", "none", ""}

def fmt_value(x: Any, decimals: int = 1) -> str:
    if is_missing(x):
        return SIN_DATO
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if isinstance(x, (float, np.floating)):
        return f"{float(x):.{decimals}f}"
    return str(x)

def pretty_territorio(comuna_corregimiento: Any) -> str:
    s = str(comuna_corregimiento).strip()
    if s == "99":
        return "Distrito (Total)"
    if s.isdigit():
        return f"Comuna {int(s)}"
    return s

def semaforo_label_from_score_fortaleza(score_0_100: Any) -> str:
    if is_missing(score_0_100):
        return SIN_DATO
    x = float(score_0_100)
    if x < 40:
        return "Rojo"
    if x < 70:
        return "Amarillo"
    return "Verde"

def semaforo_label_from_score_brecha(score_0_100: Any) -> str:
    if is_missing(score_0_100):
        return SIN_DATO
    x = float(score_0_100)
    if x < 40:
        return "Verde"
    if x < 70:
        return "Amarillo"
    return "Rojo"

def semaforo_color(label: str, palette: SemaforoPalette) -> str:
    if label == "Rojo":
        return palette.rojo
    if label == "Amarillo":
        return palette.amarillo
    if label == "Verde":
        return palette.verde
    return palette.gris

def prioridad_from_brecha(brecha: Any) -> str:
    if is_missing(brecha):
        return SIN_DATO
    x = float(brecha)
    if x >= 70:
        return "Alta"
    if x >= 40:
        return "Media"
    return "Baja"

def estado_from_fortaleza(score: Any) -> str:
    if is_missing(score):
        return SIN_DATO
    x = float(score)
    if x < 40:
        return "Crítico"
    if x < 70:
        return "Medio"
    return "Adecuado"

def cuadrante_brecha_presion(brecha: Any, presion: Any, umbral_brecha: float = 70, umbral_presion: float = 50) -> str:
    if is_missing(brecha) or is_missing(presion):
        return SIN_DATO
    b = float(brecha)
    p = float(presion)
    if b >= umbral_brecha and p >= umbral_presion:
        return "Intervención urgente"
    if b >= umbral_brecha and p < umbral_presion:
        return "Intervención pedagógica"
    if b < umbral_brecha and p >= umbral_presion:
        return "Comunicación/acompañamiento"
    return "Mantenimiento"

def cuadrante_brecha_n(brecha: Any, n: Any, umbral_brecha: float = 70, umbral_n: int = 30) -> str:
    if is_missing(brecha) or is_missing(n):
        return SIN_DATO
    b = float(brecha)
    nn = int(float(n))
    if nn < umbral_n and b >= umbral_brecha:
        return "Alta brecha / poca muestra (levantar información)"
    if nn >= umbral_n and b >= umbral_brecha:
        return "Alta brecha / muestra suficiente (actuar)"
    if nn < umbral_n and b < umbral_brecha:
        return "Baja brecha / poca muestra (monitorear)"
    return "Baja brecha / muestra suficiente (mantenimiento)"

def marco_logico_para_dimension(dimension: str) -> Tuple[str, str]:
    d = dimension.lower().strip()
    if d == "capacidad":
        return (
            "Realizar talleres pedagógicos y simulacros comunitarios; socializar escenarios y rutas de actuación.",
            "% de participantes que identifican rutas/acciones; # talleres/simulacros; % mejora en conocimiento (encuesta).",
        )
    if d == "preparacion":
        return (
            "Fortalecer tejido social: articulación con JAC/líderes, comités barriales y acuerdos de preparación.",
            "# organizaciones activas; % hogares con plan básico; # ejercicios de coordinación comunitaria.",
        )
    if d == "alertas":
        return (
            "Mejorar apropiación del SAT y comunicaciones: canales dominantes, mensajes claros y pruebas de activación.",
            "% población que reconoce señal/alerta; alcance por canal; # activaciones de prueba.",
        )
    if d == "presion":
        return (
            "Acompañamiento comunitario y gestión de expectativas; orientar mensajes según percepción y riesgo.",
            "% población con claridad sobre qué hacer; # espacios de diálogo; reducción de desinformación.",
        )
    return ("Definir acción específica", "Definir indicador")

def pct_menciones(temas_por_comuna: pd.DataFrame, tema: str) -> float:
    if temas_por_comuna is None or temas_por_comuna.empty:
        return float("nan")
    tot = float(temas_por_comuna["menciones"].sum())
    if tot <= 0:
        return float("nan")
    t = float(temas_por_comuna.loc[temas_por_comuna["temas_texto"] == tema, "menciones"].sum())
    return t / tot * 100