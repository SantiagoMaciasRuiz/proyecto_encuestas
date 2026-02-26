import numpy as np
import pandas as pd
import re
from unidecode import unidecode

from src.config import TABLAS_DIR
from src.utils import pretty_territorio, semaforo_label_from_score_fortaleza, semaforo_color
from src.config import PALETA_SEMAFORO

COL_COMUNA = "comuna_corregimiento"
COL_FACTORES = "cuales_de_los_siguientes_factores_considera_que_hacen_a_su_comunidad_mas_vulnerables_inseguros_o_expuestos_ante_los_desastres_seleccione_todos_los_que_apliquen"

FACTORES_OBJETIVO = ["ubicacion", "pobreza", "falta_conocimiento", "def_constructiva", "crec_urbano"]

RENOMBRES_RESUMEN = {
    "comuna_corregimiento": "Comuna/Corregimiento",
    "n_total": "N encuestas",
    "n_validas_conocimiento": "N válidas conocimiento",
    "n_validas_vulnerabilidad": "N válidas vulnerabilidad",
    "n_validas_preparacion": "N válidas preparación",
    "n_validas_comunicacion": "N válidas comunicación",
    "n_validas_score_total": "N válidas score total",
    "score_conocimiento": "Score conocimiento (0-100)",
    "score_vulnerabilidad": "Score vulnerabilidad (0-100; alto=peor)",
    "score_preparacion": "Score preparación (0-100)",
    "score_comunicacion": "Score comunicación (0-100)",
    "score_capacitacion": "Score capacitación (0-100)",
    "score_total": "Score total ponderado (0-100)",
    "score_riesgo": "Score riesgo (0-100; alto=peor)",
    "rank_total": "Ranking",
    "semaforo_total": "Semáforo",
    "semaforo_hex": "Color semáforo (HEX)",
    "territorio_lbl": "Etiqueta territorio",
}

RENOMBRES_QC = {
    "comuna_corregimiento": "Comuna/Corregimiento",
    "n_total": "N total",
    "n_validas_conocimiento": "N válidas conocimiento",
    "n_validas_vulnerabilidad": "N válidas vulnerabilidad",
    "n_validas_preparacion": "N válidas preparación",
    "n_validas_comunicacion": "N válidas comunicación",
    "n_validas_score_total": "N válidas score total",
    "pct_validas_score_total": "% válidas score total",
}


def norm_text(x: str) -> str:
    return unidecode(str(x).strip().lower())


def split_multi(x):
    if pd.isna(x):
        return []
    s = norm_text(x)
    if not s:
        return []
    parts = re.split(r"[,;/|]+", s)
    return [p.strip() for p in parts if p.strip()]


def entropy_weights(df: pd.DataFrame, cols: list[str]) -> dict[str, float]:
    x = df[cols].copy().astype(float)
    for c in cols:
        med = x[c].median()
        x[c] = x[c].fillna(med)

    mins = x.min(axis=0)
    maxs = x.max(axis=0)
    denom = (maxs - mins).replace(0, np.nan)
    z = (x - mins) / denom
    z = z.fillna(0.0)

    eps = 1e-12
    p = z.div(z.sum(axis=0).replace(0, np.nan), axis=1).fillna(0.0)
    n = len(z)
    if n <= 1:
        return {c: 1 / len(cols) for c in cols}

    k = 1.0 / np.log(n)
    e = -(k * (p.replace(0, eps) * np.log(p.replace(0, eps))).sum(axis=0))
    d = 1 - e
    if float(d.sum()) <= 0:
        return {c: 1 / len(cols) for c in cols}

    w = d / d.sum()
    return {c: float(w[c]) for c in cols}


def explain_entropy_weights(resumen: pd.DataFrame, cols: list[str], pesos: dict[str, float]) -> pd.DataFrame:
    x = resumen[cols].copy().astype(float)
    for c in cols:
        med = x[c].median()
        x[c] = x[c].fillna(med)

    mins = x.min(axis=0)
    maxs = x.max(axis=0)
    rangos = (maxs - mins)

    denom = rangos.replace(0, np.nan)
    z = (x - mins) / denom
    z = z.fillna(0.0)

    eps = 1e-12
    p = z.div(z.sum(axis=0).replace(0, np.nan), axis=1).fillna(0.0)
    n = len(z)
    k = 1.0 / np.log(n) if n > 1 else np.nan
    e = -(k * (p.replace(0, eps) * np.log(p.replace(0, eps))).sum(axis=0)) if n > 1 else pd.Series([np.nan] * len(cols), index=cols)
    d = 1 - e

    nombres = {
        "score_conocimiento": "Conocimiento",
        "score_vulnerabilidad_invertida": "Vulnerabilidad invertida",
        "score_preparacion": "Preparación",
        "score_comunicacion": "Comunicación",
    }

    rows = []
    for c in cols:
        rows.append(
            {
                "componente": c,
                "componente_legible": nombres.get(c, c),
                "min": float(mins[c]) if pd.notna(mins[c]) else np.nan,
                "max": float(maxs[c]) if pd.notna(maxs[c]) else np.nan,
                "rango": float(rangos[c]) if pd.notna(rangos[c]) else np.nan,
                "entropia_ej": float(e[c]) if pd.notna(e[c]) else np.nan,
                "diversidad_dj": float(d[c]) if pd.notna(d[c]) else np.nan,
                "peso_wj": float(pesos[c]),
                "interpretacion": "Mayor peso = mayor capacidad discriminante entre comunas (más información útil para priorizar).",
            }
        )
    return pd.DataFrame(rows)


def add_vulnerability_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    parsed = df[COL_FACTORES].apply(split_multi) if COL_FACTORES in df.columns else pd.Series([[]] * len(df), index=df.index)

    for f in FACTORES_OBJETIVO:
        df[f"factor_{f}_01"] = parsed.apply(lambda lst: 1.0 if f in lst else 0.0)

    factor_cols = [f"factor_{f}_01" for f in FACTORES_OBJETIVO]
    df["score_vulnerabilidad_row"] = df[factor_cols].sum(axis=1, skipna=True) / len(FACTORES_OBJETIVO) * 100
    return df


def add_component_scores(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["score_conocimiento_row"] = np.where(
        df["nivel_conocimiento"].notna(),
        (df["nivel_conocimiento"].astype(float) - 1.0) / 4.0 * 100.0,
        np.nan,
    )

    part_100 = np.where(
        df["participacion_comunitaria"].notna(),
        (df["participacion_comunitaria"].astype(float) - 1.0) / 1.0 * 100.0,
        np.nan,
    )
    prep_100 = np.where(
        df["percepcion_preparacion"].notna(),
        (df["percepcion_preparacion"].astype(float) - 1.0) / 2.0 * 100.0,
        np.nan,
    )
    prep_df = pd.DataFrame({"participacion": part_100, "percepcion": prep_100}, index=df.index)
    df["score_preparacion_row"] = prep_df.mean(axis=1, skipna=True)

    df["score_comunicacion_row"] = np.where(
        df["efectividad_alerta"].notna(),
        df["efectividad_alerta"].astype(float) / 2.0 * 100.0,
        np.nan,
    )

    df["score_capacitacion_row"] = np.where(df["capacitacion_riesgo"].notna(), df["capacitacion_riesgo"] * 100.0, np.nan)
    return df


def build_summary_comuna(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    resumen = (
        df.groupby(COL_COMUNA, dropna=False)
        .agg(
            n_total=("conocimiento_emergencias", "size"),
            n_validas_conocimiento=("score_conocimiento_row", lambda s: int(s.notna().sum())),
            n_validas_vulnerabilidad=("score_vulnerabilidad_row", lambda s: int(s.notna().sum())),
            n_validas_preparacion=("score_preparacion_row", lambda s: int(s.notna().sum())),
            n_validas_comunicacion=("score_comunicacion_row", lambda s: int(s.notna().sum())),
            score_conocimiento=("score_conocimiento_row", "mean"),
            score_vulnerabilidad=("score_vulnerabilidad_row", "mean"),
            score_preparacion=("score_preparacion_row", "mean"),
            score_comunicacion=("score_comunicacion_row", "mean"),
            score_capacitacion=("score_capacitacion_row", "mean"),
        )
        .reset_index()
    )

    resumen["score_vulnerabilidad_invertida"] = 100 - resumen["score_vulnerabilidad"]
    componentes = ["score_conocimiento", "score_vulnerabilidad_invertida", "score_preparacion", "score_comunicacion"]
    pesos = entropy_weights(resumen, componentes)

    resumen["score_total"] = (
        resumen["score_conocimiento"] * pesos["score_conocimiento"]
        + resumen["score_vulnerabilidad_invertida"] * pesos["score_vulnerabilidad_invertida"]
        + resumen["score_preparacion"] * pesos["score_preparacion"]
        + resumen["score_comunicacion"] * pesos["score_comunicacion"]
    )

    resumen["score_riesgo"] = 100 - resumen["score_total"]
    resumen["n_validas_score_total"] = resumen[
        [
            "n_validas_conocimiento",
            "n_validas_vulnerabilidad",
            "n_validas_preparacion",
            "n_validas_comunicacion",
        ]
    ].min(axis=1)

    rank = resumen["score_total"].rank(ascending=False, method="dense", na_option="bottom")
    resumen["rank_total"] = rank.round().astype("Int64")
    resumen = resumen.sort_values(["rank_total", "n_validas_score_total", "n_total"], ascending=[True, False, False], na_position="last")

    resumen["semaforo_total"] = resumen["score_total"].apply(semaforo_label_from_score_fortaleza)
    resumen["semaforo_hex"] = resumen["semaforo_total"].apply(lambda x: semaforo_color(x, PALETA_SEMAFORO))
    resumen["territorio_lbl"] = resumen[COL_COMUNA].apply(pretty_territorio)

    return resumen, pesos


def build_factor_frequency(df: pd.DataFrame) -> pd.DataFrame:
    factor_cols = [f"factor_{f}_01" for f in FACTORES_OBJETIVO]
    out = (
        df.groupby(COL_COMUNA, dropna=False)[factor_cols]
        .mean()
        .reset_index()
        .rename(columns={c: c.replace("factor_", "freq_") for c in factor_cols})
    )
    for c in out.columns:
        if c.startswith("freq_"):
            out[c] = out[c] * 100
    return out


def build_qc_comuna(resumen: pd.DataFrame) -> pd.DataFrame:
    qc_cols = [
        COL_COMUNA,
        "n_total",
        "n_validas_conocimiento",
        "n_validas_vulnerabilidad",
        "n_validas_preparacion",
        "n_validas_comunicacion",
        "n_validas_score_total",
    ]
    qc = resumen[qc_cols].copy()
    qc["pct_validas_score_total"] = np.where(
        qc["n_total"] > 0,
        qc["n_validas_score_total"] / qc["n_total"] * 100,
        np.nan,
    )
    return qc


def build_metodologia_tabla(pesos: dict[str, float], entropy_detail: pd.DataFrame) -> pd.DataFrame:
    peso_map = {r["componente"]: float(r["peso_wj"]) for _, r in entropy_detail.iterrows()}
    rows = [
        {
            "componente": "Conocimiento",
            "que_mide": "Conocimiento comunitario sobre GRD",
            "columnas_excel": "como_calificaria_su_nivel_de_conocimiento_sobre_la_gestion_del_riesgo_de_desastres",
            "transformacion": "muy_bajo=1,bajo=2,medio=3,alto=4,muy_alto=5; luego escala a 0-100 con ((x-1)/4)*100",
            "agregacion": "Promedio por comuna",
            "peso_entropia": peso_map.get("score_conocimiento", np.nan),
        },
        {
            "componente": "Vulnerabilidad",
            "que_mide": "Exposición percibida por factores de vulnerabilidad",
            "columnas_excel": COL_FACTORES,
            "transformacion": "Se marca 1/0 para factores: ubicacion,pobreza,falta_conocimiento,def_constructiva,crec_urbano; score fila = (suma/5)*100",
            "agregacion": "Promedio por comuna; para score total se usa vulnerable invertida = 100 - vulnerabilidad",
            "peso_entropia": peso_map.get("score_vulnerabilidad_invertida", np.nan),
        },
        {
            "componente": "Preparación",
            "que_mide": "Disposición y organización comunitaria para responder",
            "columnas_excel": "como_calificaria_la_participacion_de_su_comunidad_en_actividades_relacionadas_con_la_gestion_del_riesgo | cree_que_su_comunidad_esta_preparada_para_enfrentar_una_emergencia_y_o_desastre",
            "transformacion": "participacion: poco_activa=1,activa=2→0-100; percepcion: no=1,parcialmente=2,si=3→0-100; score fila=promedio",
            "agregacion": "Promedio por comuna",
            "peso_entropia": peso_map.get("score_preparacion", np.nan),
        },
        {
            "componente": "Comunicación",
            "que_mide": "Efectividad percibida del sistema de alerta",
            "columnas_excel": "que_tan_efectivo_cree_que_es_el_sistema_de_monitoreo_y_alerta_temprana_en_su_comunidad",
            "transformacion": "no_conozco=0,poco_efectivo=1,efectivo=2; luego escala a 0-100 con (x/2)*100",
            "agregacion": "Promedio por comuna",
            "peso_entropia": peso_map.get("score_comunicacion", np.nan),
        },
        {
            "componente": "Score total",
            "que_mide": "Síntesis de capacidad territorial para priorización",
            "columnas_excel": "Deriva de los 4 componentes anteriores",
            "transformacion": "score_total = Σ(wj*componente_j), con Σwj=1",
            "agregacion": "Cálculo por comuna",
            "peso_entropia": 1.0,
        },
    ]
    return pd.DataFrame(rows)


def export_presentacion_tables(resumen: pd.DataFrame, factor_freq: pd.DataFrame, qc: pd.DataFrame):
    resumen.rename(columns=RENOMBRES_RESUMEN).to_csv(TABLAS_DIR / "resumen_comuna_presentacion.csv", index=False)
    qc.rename(columns=RENOMBRES_QC).to_csv(TABLAS_DIR / "qc_n_validas_comuna_presentacion.csv", index=False)

    ff = factor_freq.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "freq_ubicacion_01": "% ubicación",
            "freq_pobreza_01": "% pobreza",
            "freq_falta_conocimiento_01": "% falta de conocimiento",
            "freq_def_constructiva_01": "% deficiencia constructiva",
            "freq_crec_urbano_01": "% crecimiento urbano",
        }
    )
    ff.to_csv(TABLAS_DIR / "frecuencia_factores_comuna_presentacion.csv", index=False)


def main():
    df = pd.read_parquet(TABLAS_DIR / "datos_limpios_base.parquet")

    df = add_vulnerability_features(df)
    df = add_component_scores(df)

    resumen_comuna, pesos = build_summary_comuna(df)
    factor_freq = build_factor_frequency(df)
    qc = build_qc_comuna(resumen_comuna)
    entropy_detail = explain_entropy_weights(
        resumen_comuna,
        ["score_conocimiento", "score_vulnerabilidad_invertida", "score_preparacion", "score_comunicacion"],
        {
            "score_conocimiento": pesos["score_conocimiento"],
            "score_vulnerabilidad_invertida": pesos["score_vulnerabilidad_invertida"],
            "score_preparacion": pesos["score_preparacion"],
            "score_comunicacion": pesos["score_comunicacion"],
        },
    )
    metodologia = build_metodologia_tabla(pesos, entropy_detail)

    resumen_comuna.to_csv(TABLAS_DIR / "resumen_comuna.csv", index=False)
    factor_freq.to_csv(TABLAS_DIR / "frecuencia_factores_comuna.csv", index=False)
    qc.to_csv(TABLAS_DIR / "qc_n_validas_comuna.csv", index=False)

    pd.DataFrame(
        [
            {"componente": "conocimiento", "peso": pesos["score_conocimiento"]},
            {"componente": "vulnerabilidad_invertida", "peso": pesos["score_vulnerabilidad_invertida"]},
            {"componente": "preparacion", "peso": pesos["score_preparacion"]},
            {"componente": "comunicacion", "peso": pesos["score_comunicacion"]},
        ]
    ).to_csv(TABLAS_DIR / "pesos_score_total.csv", index=False)
    entropy_detail.to_csv(TABLAS_DIR / "detalle_calculo_pesos_entropia.csv", index=False)
    metodologia.to_csv(TABLAS_DIR / "diccionario_metodologico_scores.csv", index=False)

    explicacion = [
        "Metodo de ponderacion: entropia de Shannon aplicada sobre componentes normalizados por comuna.",
        "Paso 1: normalizar cada componente j en [0,1] con z_ij=(x_ij-min_j)/(max_j-min_j).",
        "Paso 2: calcular p_ij=z_ij/sum_i(z_ij).",
        "Paso 3: entropia E_j=-k*sum_i(p_ij*ln(p_ij)), con k=1/ln(n).",
        "Paso 4: diversidad D_j=1-E_j.",
        "Paso 5: peso w_j=D_j/sum_j(D_j).",
        "Interpretacion: si un componente varia mas entre comunas, su D_j es mayor y recibe mayor peso por aportar mas informacion discriminante.",
    ]
    (TABLAS_DIR / "explicacion_pesos_metodo_entropia.txt").write_text("\n".join(explicacion), encoding="utf-8")

    export_presentacion_tables(resumen_comuna, factor_freq, qc)

    df.to_parquet(TABLAS_DIR / "datos_con_scores.parquet", index=False)

    print("OK: output/tablas/resumen_comuna.csv")
    print("OK: output/tablas/frecuencia_factores_comuna.csv")
    print("OK: output/tablas/qc_n_validas_comuna.csv")
    print("OK: output/tablas/pesos_score_total.csv")
    print("OK: output/tablas/detalle_calculo_pesos_entropia.csv")
    print("OK: output/tablas/diccionario_metodologico_scores.csv")
    print("OK: output/tablas/resumen_comuna_presentacion.csv")
    print("OK: output/tablas/datos_con_scores.parquet")


if __name__ == "__main__":
    main()
