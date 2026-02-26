import numpy as np
import pandas as pd
from pathlib import Path
import re
from difflib import SequenceMatcher
from unidecode import unidecode

from src.config import EXCEL_PATH, SHEET_NAME, TABLAS_DIR
from src.metodologia import map_bool_01

def snake_case(s: str) -> str:
    s = unidecode(str(s)).lower().strip()
    s = s.replace("\n", " ").replace("\t", " ")
    s = s.replace("/", " ").replace("-", " ")
    s = " ".join(s.split())
    s = s.replace(" ", "_")
    s = "".join([c for c in s if c.isalnum() or c == "_"])
    return s

def make_bool_01(series: pd.Series) -> pd.Series:
    """
    Normaliza respuestas Sí/No/Yes/No a 1/0. Si no reconoce, devuelve NaN.
    """
    return series.apply(map_bool_01).astype("float")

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


def _clean_textual_sector(x):
    s = _clean_text(x)
    if not s:
        return ""
    has_letter = any(ch.isalpha() for ch in s)
    return s if has_letter else ""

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


def _map_nivel_conocimiento_1a5(x):
    s = _clean_text(x).lower().replace(" ", "_")
    mapping = {
        "muy_bajo": 1,
        "bajo": 2,
        "medio": 3,
        "alto": 4,
        "muy_alto": 5,
    }
    return mapping.get(s, np.nan)


def _map_participacion_1a2(x):
    s = _clean_text(x).lower().replace(" ", "_")
    mapping = {
        "poco_activa": 1,
        "activa": 2,
    }
    return mapping.get(s, np.nan)


def _map_efectividad_0a2(x):
    s = _clean_text(x).lower().replace(" ", "_")
    mapping = {
        "no_conozco": 0,
        "poco_efectivo": 1,
        "efectivo": 2,
    }
    return mapping.get(s, np.nan)


def _map_preparacion_1a3(x):
    s = _clean_text(x).lower().replace(" ", "_")
    mapping = {
        "no": 1,
        "parcialmente": 2,
        "si": 3,
    }
    return mapping.get(s, np.nan)


def _normalize_place_name(x):
    s = _clean_text(x)
    if not s:
        return ""
    s = unidecode(s).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    typo_map = {
        "manrrique": "manrique",
        "manriqe": "manrique",
        "berlinn": "berlin",
        "alamos uno": "alamos uno",
    }
    return typo_map.get(s, s)


def _to_title_place_name(s: str) -> str:
    if not s:
        return ""
    nodo_match = re.fullmatch(r"nodo\s*([a-z0-9]+)", s.strip())
    if nodo_match:
        sufijo = nodo_match.group(1).upper()
        return f"Sector {sufijo}"
    small = {"de", "del", "la", "las", "los", "y", "el"}
    words = s.split()
    out = []
    for i, w in enumerate(words):
        if i > 0 and w in small:
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def _collapse_similar_short_names(series_norm: pd.Series, min_similarity: float = 0.9) -> dict[str, str]:
    counts = series_norm[series_norm != ""].value_counts()
    canonicals: list[str] = []
    mapping: dict[str, str] = {}

    for name in counts.index:
        if len(name.split()) > 2 or len(name) < 5:
            mapping[name] = name
            continue

        assigned = None
        for c in canonicals:
            if len(c.split()) <= 2 and abs(len(c) - len(name)) <= 3:
                sim = SequenceMatcher(None, name, c).ratio()
                if sim >= min_similarity:
                    assigned = c
                    break
        if assigned is None:
            canonicals.append(name)
            mapping[name] = name
        else:
            mapping[name] = assigned
    return mapping

def main():
    TABLAS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_excel(EXCEL_PATH, sheet_name=SHEET_NAME)
    df.columns = [snake_case(c) for c in df.columns]

    # ---- bools a *_01 (si existen) ----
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

    # ---- Variables solicitadas para modelo DRAGRD ----
    col_conoce = "conoce_usted_los_tipos_de_emergencias_o_desastres_que_pueden_ocurrir_en_su_comunidad"
    col_nivel = "como_calificaria_su_nivel_de_conocimiento_sobre_la_gestion_del_riesgo_de_desastres"
    col_cap = "ha_recibido_alguna_capacitacion_taller_pedagogico_charla_simulacro_sobre_gestion_del_riesgo_de_desastres"
    col_part = "como_calificaria_la_participacion_de_su_comunidad_en_actividades_relacionadas_con_la_gestion_del_riesgo"
    col_efec = "que_tan_efectivo_cree_que_es_el_sistema_de_monitoreo_y_alerta_temprana_en_su_comunidad"
    col_prep = "cree_que_su_comunidad_esta_preparada_para_enfrentar_una_emergencia_y_o_desastre"

    if col_conoce in df.columns:
        df["conocimiento_emergencias"] = df[col_conoce].apply(map_bool_01)
    if col_nivel in df.columns:
        df["nivel_conocimiento"] = df[col_nivel].apply(_map_nivel_conocimiento_1a5)
    if col_cap in df.columns:
        df["capacitacion_riesgo"] = df[col_cap].apply(map_bool_01)
    if col_part in df.columns:
        df["participacion_comunitaria"] = df[col_part].apply(_map_participacion_1a2)
    if col_efec in df.columns:
        df["efectividad_alerta"] = df[col_efec].apply(_map_efectividad_0a2)
    if col_prep in df.columns:
        df["percepcion_preparacion"] = df[col_prep].apply(_map_preparacion_1a3)

    # ---- barrio/vereda display (para reporte) ----
    # Regla robusta:
    # 1) usar nombre de sector normalizado/canónico
    # 2) si no existe nombre en fila, intentar inferir por código barrio_vereda
    # 3) si no hay nombre confiable, dejar NaN
    if "sector" in df.columns and "barrio_vereda" in df.columns:
        sec = df["sector"].apply(_clean_textual_sector)
        sec_norm = sec.apply(_normalize_place_name)
        sim_map = _collapse_similar_short_names(sec_norm)
        sec_norm = sec_norm.map(lambda x: sim_map.get(x, x))
        sec_can = sec_norm.apply(_to_title_place_name)

        cod = df["barrio_vereda"].apply(_clean_code)
        tmp = pd.DataFrame({"codigo": cod, "sector_canonico": sec_can})
        tmp = tmp[(tmp["codigo"] != "") & (tmp["sector_canonico"] != "")]
        code_name = (
            tmp.groupby(["codigo", "sector_canonico"]).size().reset_index(name="n").sort_values(["codigo", "n"], ascending=[True, False])
        )
        code_name = code_name.drop_duplicates(subset=["codigo"], keep="first")
        code_to_name = dict(zip(code_name["codigo"], code_name["sector_canonico"]))

        df["barrio_vereda_display"] = np.where(
            sec_can != "",
            sec_can,
            cod.map(code_to_name).replace({"": np.nan})
        )

        valid_names = pd.DataFrame(
            {
                "sector_original": sec,
                "sector_normalizado": sec_norm,
                "sector_canonico": sec_can,
            }
        )
        valid_names = (
            valid_names[valid_names["sector_original"] != ""]
            .value_counts()
            .reset_index(name="frecuencia")
            .sort_values("frecuencia", ascending=False)
        )
        valid_names.to_csv(TABLAS_DIR / "validacion_territorial_nombres.csv", index=False)

        code_name.rename(columns={"codigo": "barrio_vereda_codigo", "sector_canonico": "nombre_canonico", "n": "frecuencia"}).to_csv(
            TABLAS_DIR / "mapeo_codigo_a_nombre_territorial.csv", index=False
        )
    elif "sector" in df.columns:
        sec = df["sector"].apply(_clean_textual_sector)
        sec_norm = sec.apply(_normalize_place_name)
        sim_map = _collapse_similar_short_names(sec_norm)
        sec_norm = sec_norm.map(lambda x: sim_map.get(x, x))
        df["barrio_vereda_display"] = sec_norm.apply(_to_title_place_name).replace({"": np.nan})
    elif "barrio_vereda" in df.columns:
        df["barrio_vereda_display"] = np.nan
    else:
        df["barrio_vereda_display"] = np.nan

    if "comuna_corregimiento" in df.columns:
        comuna = df["comuna_corregimiento"].astype(str).str.strip()
        barrio = df["barrio_vereda_display"].fillna("Sin dato").astype(str).str.strip()
        df["comuna_barrio_display"] = comuna + " - " + barrio
    else:
        df["comuna_barrio_display"] = df["barrio_vereda_display"].fillna("Sin dato")

    export_valores_unicos(df, TABLAS_DIR / "control_valores_unicos.csv")

    out_path = TABLAS_DIR / "datos_limpios_base.parquet"
    df.to_parquet(out_path, index=False)

    print(f"OK: {out_path} (filas={len(df)})")
    print(f"OK: {TABLAS_DIR / 'control_valores_unicos.csv'} (para calibrar mapeos)")

if __name__ == "__main__":
    main()