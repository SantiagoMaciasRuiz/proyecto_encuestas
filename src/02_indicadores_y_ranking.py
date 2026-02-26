import numpy as np
import pandas as pd
from unidecode import unidecode

from src.config import TABLAS_DIR, PESOS, MIN_N_BARRIO, MIN_N_SECTOR, PALETA_SEMAFORO
from src.utils import (
    prioridad_from_brecha,
    estado_from_fortaleza,
    semaforo_label_from_score_brecha,
    semaforo_color,
    pretty_territorio,
)

def norm_str(x):
    if pd.isna(x):
        return ""
    return unidecode(str(x).strip().lower())

def map_ordinal_general(x):
    """
    Convierte respuestas ordinales a escala 0-100 (alto=mejor).
    Ajusta mapping según output/tablas/control_valores_unicos.csv.
    """
    s = norm_str(x)
    if not s:
        return np.nan

    # numérico directo (1-5 o 1-3)
    try:
        v = float(str(x).replace(",", "."))
        if 1 <= v <= 5:
            return (v - 1) / 4 * 100
        if 1 <= v <= 3:
            return (v - 1) / 2 * 100
    except Exception:
        pass

    mapping = {
        "muy bajo": 0, "bajo": 25, "medio": 50, "regular": 50, "alto": 75, "muy alto": 100,
        "malo": 25, "bueno": 75, "excelente": 100,
        "inefectivo": 25, "poco efectivo": 40, "efectivo": 75, "muy efectivo": 100,
        # a..f u otros códigos (ajustar si aplica)
        "a": 100, "b": 50, "c": 0, "d": 25, "e": 75, "f": 0,
        # respuestas frecuentes
        "si": 100, "sí": 100, "no": 0,
        "parcialmente": 50,
    }
    return mapping.get(s, np.nan)

def map_preparacion(x):
    s = norm_str(x)
    if not s:
        return np.nan
    mapping = {"no": 0, "parcialmente": 50, "si": 100, "sí": 100}
    return mapping.get(s, map_ordinal_general(x))

def to_0100(df, cols):
    """Convierte bool 0/1 a 0/100 y deja ordinal ya en 0/100."""
    out = pd.DataFrame(index=df.index)
    for c in cols:
        if c in df.columns:
            if c.endswith("_01"):
                out[c] = df[c] * 100
            else:
                out[c] = df[c]
    return out

def build_scores(df):
    df = df.copy()

    # bool 0/1 (si existen)
    conoce = "conoce_usted_los_tipos_de_emergencias_o_desastres_que_pueden_ocurrir_en_su_comunidad_01"
    cap_grd = "ha_recibido_alguna_capacitacion_taller_pedagogico_charla_simulacro_sobre_gestion_del_riesgo_de_desastres_01"
    fam_alerta = "esta_familiarizadao_con_los_sistemas_de_monitoreo_y_alerta_temprana_en_su_comunidad_01"
    jac = "pertenence_jac_01"

    clima_aum = "considera_que_la_variabilidad_climatica_esta_aumentando_la_vulnerabilidad_de_su_comunidad_ante_los_desastres_01"
    cambio_des = "ha_notado_algun_cambio_en_la_frecuencia_o_intensidad_de_los_desastres_en_su_comunidad_que_podria_estar_relacionado_con_la_variabilidad_climatica_01"

    # ordinal raw
    col_nivel_con = "como_calificaria_su_nivel_de_conocimiento_sobre_la_gestion_del_riesgo_de_desastres"
    col_percep_vuln = "percepcion_de_la_vulnerabilidad"
    col_prep = "cree_que_su_comunidad_esta_preparada_para_enfrentar_una_emergencia_yo_desastre"
    col_part = "como_calificaria_la_participacion_de_su_comunidad_en_actividades_relacionadas_con_la_gestion_del_riesgo"
    col_info = "considera_que_la_comunidad_esta_informada_y_preparada_para_actuar_en_caso_de_una_emergencia_yo_desastre"
    col_efec = "que_tan_efectivo_cree_que_es_el_sistema_de_monitoreo_y_alerta_temprana_en_su_comunidad"

    # recodificaciones 0-100
    if col_nivel_con in df.columns:
        df["score_nivel_conocimiento"] = df[col_nivel_con].apply(map_ordinal_general)
    if col_percep_vuln in df.columns:
        df["score_percepcion_vuln"] = df[col_percep_vuln].apply(map_ordinal_general)
    if col_prep in df.columns:
        df["score_preparacion"] = df[col_prep].apply(map_preparacion)
    if col_part in df.columns:
        df["score_participacion"] = df[col_part].apply(map_ordinal_general)
    if col_info in df.columns:
        df["score_comunidad_informada"] = df[col_info].apply(map_ordinal_general)
    if col_efec in df.columns:
        df["score_efectividad_alerta"] = df[col_efec].apply(map_ordinal_general)

    # dimensiones (0-100 alto=mejor)
    dim1_cols = [c for c in [conoce, cap_grd, "score_nivel_conocimiento"] if c in df.columns]
    dim2_cols = [c for c in ["score_preparacion", "score_participacion", jac] if c in df.columns]
    dim3_cols = [c for c in [fam_alerta, "score_efectividad_alerta", "score_comunidad_informada"] if c in df.columns]
    dim4_cols = [c for c in [clima_aum, cambio_des, "score_percepcion_vuln"] if c in df.columns]

    df["dim_capacidad_grd"] = to_0100(df, dim1_cols).mean(axis=1, skipna=True)
    df["dim_preparacion_tejido"] = to_0100(df, dim2_cols).mean(axis=1, skipna=True)
    df["dim_alertas_comunicacion"] = to_0100(df, dim3_cols).mean(axis=1, skipna=True)
    df["dim_presion_percibida"] = to_0100(df, dim4_cols).mean(axis=1, skipna=True)

    # score total (alto=mejor)
    df["score_fortaleza_total"] = (
        df["dim_capacidad_grd"] * PESOS["capacidad_grd"] +
        df["dim_preparacion_tejido"] * PESOS["preparacion_tejido"] +
        df["dim_alertas_comunicacion"] * PESOS["alertas_comunicacion"] +
        df["dim_presion_percibida"] * PESOS["presion_percibida"]
    )

    # brecha (alto=peor)
    df["score_brecha_prioridad"] = 100 - df["score_fortaleza_total"]
    return df

def aggregate_rankings(df):
    comuna = "comuna_corregimiento"
    # Para focos internos: usar display (Sector si existe, si no "Código XXXX")
    barrio = "barrio_vereda_display" if "barrio_vereda_display" in df.columns else "barrio_vereda"
    sector = "sector"

    # comuna
    resumen_comuna = (
        df.groupby(comuna, dropna=False)
          .agg(
              n=("score_brecha_prioridad", "size"),
              n_validas=("score_brecha_prioridad", lambda s: int(s.notna().sum())),
              brecha=("score_brecha_prioridad", "mean"),
              capacidad=("dim_capacidad_grd", "mean"),
              preparacion=("dim_preparacion_tejido", "mean"),
              alertas=("dim_alertas_comunicacion", "mean"),
              presion=("dim_presion_percibida", "mean"),
          )
          .reset_index()
    )

    # Rank seguro (brecha NaN -> rank NA)
    rank_c = resumen_comuna["brecha"].rank(ascending=False, method="dense", na_option="bottom")
    resumen_comuna["rank_prioridad"] = rank_c.round().astype("Int64")

    resumen_comuna = resumen_comuna.sort_values(
        by=["rank_prioridad", "n"],
        ascending=[True, False],
        na_position="last",
    )

    # etiquetas semáforo / estados
    resumen_comuna["nivel_prioridad"] = resumen_comuna["brecha"].apply(prioridad_from_brecha)
    resumen_comuna["estado_alertas"] = resumen_comuna["alertas"].apply(estado_from_fortaleza)
    resumen_comuna["estado_preparacion"] = resumen_comuna["preparacion"].apply(estado_from_fortaleza)
    resumen_comuna["estado_capacidad"] = resumen_comuna["capacidad"].apply(estado_from_fortaleza)

    resumen_comuna["semaforo_brecha"] = resumen_comuna["brecha"].apply(semaforo_label_from_score_brecha)
    resumen_comuna["color_brecha_hex"] = resumen_comuna["semaforo_brecha"].apply(lambda x: semaforo_color(x, PALETA_SEMAFORO))

    resumen_comuna["territorio_lbl"] = resumen_comuna[comuna].apply(pretty_territorio)

    # barrio (focos internos)
    resumen_barrio = (
        df.groupby([comuna, barrio], dropna=False)
          .agg(
              n=("score_brecha_prioridad", "size"),
              n_validas=("score_brecha_prioridad", lambda s: int(s.notna().sum())),
              brecha=("score_brecha_prioridad", "mean"),
          )
          .reset_index()
    )

    if barrio != "barrio_vereda":
        resumen_barrio = resumen_barrio.rename(columns={barrio: "barrio_vereda"})

    resumen_barrio = resumen_barrio[resumen_barrio["n"] >= MIN_N_BARRIO].copy()
    resumen_barrio = resumen_barrio[resumen_barrio["brecha"].notna()].copy()

    if len(resumen_barrio):
        rank_b = resumen_barrio.groupby(comuna)["brecha"].rank(ascending=False, method="dense", na_option="bottom")
        resumen_barrio["rank_in_comuna"] = rank_b.round().astype("Int64")

    # sector (si lo mantienes como subnivel)
    resumen_sector = (
        df.groupby([comuna, sector], dropna=False)
          .agg(
              n=("score_brecha_prioridad", "size"),
              n_validas=("score_brecha_prioridad", lambda s: int(s.notna().sum())),
              brecha=("score_brecha_prioridad", "mean"),
          )
          .reset_index()
    )
    resumen_sector = resumen_sector[resumen_sector[sector].notna() & (resumen_sector[sector].astype(str).str.strip() != "")]
    resumen_sector = resumen_sector[resumen_sector["n"] >= MIN_N_SECTOR].copy()
    resumen_sector = resumen_sector[resumen_sector["brecha"].notna()].copy()

    if len(resumen_sector):
        rank_s = resumen_sector.groupby(comuna)["brecha"].rank(
            ascending=False,
            method="dense",
            na_option="bottom",
        )
        resumen_sector["rank_in_comuna"] = rank_s.round().astype("Int64")

    return resumen_comuna, resumen_barrio, resumen_sector

def main():
    df = pd.read_parquet(TABLAS_DIR / "datos_limpios_base.parquet")
    df2 = build_scores(df)
    df2.to_parquet(TABLAS_DIR / "datos_con_scores.parquet", index=False)

    resumen_comuna, resumen_barrio, resumen_sector = aggregate_rankings(df2)

    resumen_comuna.to_csv(TABLAS_DIR / "resumen_comuna.csv", index=False)
    resumen_barrio.to_csv(TABLAS_DIR / "resumen_barrio.csv", index=False)
    resumen_sector.to_csv(TABLAS_DIR / "resumen_sector.csv", index=False)

    print("OK: output/tablas/resumen_comuna.csv")
    print("OK: output/tablas/resumen_barrio.csv (usa barrio_vereda como display legible)")
    print("OK: output/tablas/resumen_sector.csv (sin vacíos)")
    print("OK: output/tablas/datos_con_scores.parquet")

if __name__ == "__main__":
    main()