import numpy as np
import pandas as pd
from pathlib import Path
from unidecode import unidecode

from src.config import EXCEL_PATH, SHEET_NAME, TABLAS_DIR

def snake_case(s: str) -> str:
    s = unidecode(str(s)).lower().strip()
    s = s.replace("\n", " ").replace("\t", " ")
    s = s.replace("/", " ").replace("-", " ")
    s = " ".join(s.split())
    s = s.replace(" ", "_")
    s = "".join([c for c in s if c.isalnum() or c == "_"])
    return s

def make_bool_01(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip().str.lower()
    s = s.replace({"sí": "si"})
    out = pd.Series(np.nan, index=series.index, dtype="float")
    out[s.isin(["si", "sí", "s", "1", "true", "verdadero", "yes"])] = 1
    out[s.isin(["no", "n", "0", "false", "falso"])] = 0
    # si ya venía 0/1 numérico
    try:
        num = pd.to_numeric(series, errors="coerce")
        out = out.where(out.notna(), num)
    except Exception:
        pass
    return out

def export_valores_unicos(df: pd.DataFrame, out_csv: Path, max_uniques=30):
    rows = []
    for c in df.columns:
        uniques = df[c].dropna().astype(str).str.strip().unique().tolist()
        uniques = [u for u in uniques if u != ""]
        if len(uniques) == 0:
            continue
        if len(uniques) > max_uniques:
            muestra = uniques[:max_uniques]
            muestra.append(f"... ({len(uniques)} valores)")
        else:
            muestra = uniques
        rows.append({"columna": c, "valores_unicos_muestra": " | ".join(muestra)})
    pd.DataFrame(rows).to_csv(out_csv, index=False, encoding="utf-8")

def _clean_text(x):
    if pd.isna(x):
        return ""
    s = str(x).strip()
    if s.lower() in {"nan", "none"}:
        return ""
    return s

def _clean_code(x):
    # Convierte 7007.0 -> 7007 y deja texto si no es numérico
    if pd.isna(x):
        return ""
    s = str(x).strip()
    if s.lower() in {"nan", "none"}:
        return ""
    try:
        v = float(s.replace(",", "."))
        if np.isfinite(v) and float(v).is_integer():
            return str(int(v))
        return str(v)
    except Exception:
        return s

def main():
    TABLAS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_excel(EXCEL_PATH, sheet_name=SHEET_NAME)
    df.columns = [snake_case(c) for c in df.columns]

    # Normalización de bools a *_01 (si existen)
    bool_candidates = [
        "conoce_usted_los_tipos_de_emergencias_o_desastres_que_pueden_ocurrir_en_su_comunidad",
        "ha_recibido_alguna_capacitacion_taller_pedagogico_charla_simulacro_sobre_gestion_del_riesgo_de_desastres",
        "esta_familiarizadao_con_los_sistemas_de_monitoreo_y_alerta_temprana_en_su_comunidad",
        "pertenence_jac",
        "considera_que_la_variabilidad_climatica_esta_aumentando_la_vulnerabilidad_de_su_comunidad_ante_los_desastres",
        "ha_notado_algun_cambio_en_la_frecuencia_o_intensidad_de_los_desastres_en_su_comunidad_que_podria_estar_relacionado_con_la_variabilidad_climatica",
    ]
    for c in bool_candidates:
        if c in df.columns and (c + "_01") not in df.columns:
            df[c + "_01"] = make_bool_01(df[c])

    # --- Construir nombre legible para focos internos ---
    # Prioridad: Sector (texto) -> Código Barrio/Vereda -> Sin dato
    if "sector" in df.columns and "barrio_vereda" in df.columns:
        sec = df["sector"].apply(_clean_text)
        cod = df["barrio_vereda"].apply(_clean_code)

        df["barrio_vereda_display"] = np.where(
            sec != "",
            sec,
            np.where(cod != "", "Código " + cod, np.nan)
        )
    elif "sector" in df.columns:
        sec = df["sector"].apply(_clean_text)
        df["barrio_vereda_display"] = sec.replace({"": np.nan})
    elif "barrio_vereda" in df.columns:
        cod = df["barrio_vereda"].apply(_clean_code)
        df["barrio_vereda_display"] = np.where(cod != "", "Código " + cod, np.nan)
    else:
        df["barrio_vereda_display"] = np.nan

    export_valores_unicos(df, TABLAS_DIR / "control_valores_unicos.csv")

    out_path = TABLAS_DIR / "datos_limpios_base.parquet"
    df.to_parquet(out_path, index=False)

    print(f"OK: {out_path} (filas={len(df)})")
    print(f"OK: {TABLAS_DIR / 'control_valores_unicos.csv'} (para calibrar mapeos)")

if __name__ == "__main__":
    main()