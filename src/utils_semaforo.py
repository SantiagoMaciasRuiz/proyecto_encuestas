from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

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