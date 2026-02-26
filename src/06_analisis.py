import numpy as np
import pandas as pd
import re

from src.config import MIN_N_BARRIO, MIN_N_PRIORIZACION_COMUNA, TABLAS_DIR
from src.utils import pretty_territorio

COL_COMUNA = "comuna_corregimiento"


def _normalizar_nombre_territorial(x: str) -> str:
    s = str(x).strip()
    m = re.match(r"(?i)^nodo\s*([a-z0-9]+)$", s)
    if m:
        return f"Sector {m.group(1).upper()}"
    return s


def build_priority_tables(resumen: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    resumen = resumen.copy()
    resumen[COL_COMUNA] = resumen[COL_COMUNA].astype(str).str.strip()

    local_all = resumen[resumen[COL_COMUNA] != "99"].copy()
    insuficientes = local_all[local_all["n_total"] < MIN_N_PRIORIZACION_COMUNA].copy()
    local = local_all[local_all["n_total"] >= MIN_N_PRIORIZACION_COMUNA].copy()

    insuficientes.to_csv(TABLAS_DIR / "comunas_n_insuficiente.csv", index=False)
    insuficientes.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "n_total": "N encuestas",
            "n_validas_score_total": "N válidas score total",
            "score_total": "Score total",
        }
    ).to_csv(TABLAS_DIR / "comunas_n_insuficiente_presentacion.csv", index=False)

    vuln_hi = local["score_vulnerabilidad"].quantile(0.75)
    cap_lo = local["score_capacitacion"].quantile(0.25)

    local["indice_criticidad"] = local["score_vulnerabilidad"] - local["score_capacitacion"]
    local["prioritaria_estrategica"] = np.where(
        (local["score_vulnerabilidad"] >= vuln_hi) & (local["score_capacitacion"] <= cap_lo),
        "Sí",
        "No",
    )

    criticas = local.sort_values(
        ["prioritaria_estrategica", "indice_criticidad", "score_vulnerabilidad"],
        ascending=[False, False, False],
        na_position="last",
    ).copy()

    criticas["rank_criticidad"] = criticas["indice_criticidad"].rank(ascending=False, method="dense", na_option="bottom").round().astype("Int64")
    top5 = criticas.head(5).copy()

    criticas.to_csv(TABLAS_DIR / "resumen_comuna_filtrado.csv", index=False)
    top5.to_csv(TABLAS_DIR / "top5_priorizadas.csv", index=False)

    criticas.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "score_conocimiento": "Score conocimiento",
            "score_vulnerabilidad": "Score vulnerabilidad",
            "score_preparacion": "Score preparación",
            "score_comunicacion": "Score comunicación",
            "score_capacitacion": "Score capacitación",
            "score_total": "Score total",
            "indice_criticidad": "Índice de criticidad",
            "prioritaria_estrategica": "Prioritaria estratégica",
            "rank_criticidad": "Ranking criticidad",
        }
    ).to_csv(TABLAS_DIR / "resumen_comuna_filtrado_presentacion.csv", index=False)

    top5.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "indice_criticidad": "Índice de criticidad",
            "score_vulnerabilidad": "Score vulnerabilidad",
            "score_capacitacion": "Score capacitación",
            "prioritaria_estrategica": "Prioritaria estratégica",
        }
    ).to_csv(TABLAS_DIR / "top5_priorizadas_presentacion.csv", index=False)
    return criticas, top5


def build_quadrants(criticas: pd.DataFrame) -> pd.DataFrame:
    q = criticas[[COL_COMUNA, "n_total", "score_conocimiento", "score_vulnerabilidad"]].copy()
    k_th = q["score_conocimiento"].median()
    v_th = q["score_vulnerabilidad"].median()

    def label(row):
        k = row["score_conocimiento"]
        v = row["score_vulnerabilidad"]
        if pd.isna(k) or pd.isna(v):
            return "Sin dato"
        if k >= k_th and v < v_th:
            return "Favorable (alto conocimiento / baja vulnerabilidad)"
        if k < k_th and v >= v_th:
            return "Crítico (bajo conocimiento / alta vulnerabilidad)"
        if k >= k_th and v >= v_th:
            return "Riesgo latente (alto conocimiento / alta vulnerabilidad)"
        return "Acompañamiento (bajo conocimiento / baja vulnerabilidad)"

    q["cuadrante"] = q.apply(label, axis=1)
    q["umbral_conocimiento"] = k_th
    q["umbral_vulnerabilidad"] = v_th
    q.to_csv(TABLAS_DIR / "cuadrantes_conocimiento_vulnerabilidad.csv", index=False)
    q.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "n_total": "N encuestas",
            "score_conocimiento": "Score conocimiento",
            "score_vulnerabilidad": "Score vulnerabilidad",
            "cuadrante": "Cuadrante",
            "umbral_conocimiento": "Umbral conocimiento",
            "umbral_vulnerabilidad": "Umbral vulnerabilidad",
        }
    ).to_csv(TABLAS_DIR / "cuadrantes_conocimiento_vulnerabilidad_presentacion.csv", index=False)
    return q


def build_barrio_findings(df: pd.DataFrame) -> pd.DataFrame:
    if "barrio_vereda_display" not in df.columns:
        df["barrio_vereda_display"] = np.nan

    rb = (
        df.groupby([COL_COMUNA, "barrio_vereda_display"], dropna=False)
        .agg(
            n=("score_vulnerabilidad_row", "size"),
            score_vulnerabilidad=("score_vulnerabilidad_row", "mean"),
            score_capacitacion=("score_capacitacion_row", "mean"),
            score_conocimiento=("score_conocimiento_row", "mean"),
        )
        .reset_index()
        .rename(columns={"barrio_vereda_display": "barrio_vereda"})
    )

    rb["barrio_vereda"] = rb["barrio_vereda"].where(rb["barrio_vereda"].notna(), "Sin dato")
    rb["barrio_vereda"] = rb["barrio_vereda"].astype(str).str.strip()
    rb["barrio_vereda"] = rb["barrio_vereda"].map(_normalizar_nombre_territorial)
    rb = rb[
        (rb["barrio_vereda"] != "")
        & (rb["barrio_vereda"].str.lower() != "sin dato")
        & (~rb["barrio_vereda"].str.lower().str.startswith("codigo"))
    ].copy()
    rb = rb[rb["n"] >= MIN_N_BARRIO].copy()
    rb["indice_criticidad_barrio"] = rb["score_vulnerabilidad"] - rb["score_capacitacion"]

    if len(rb):
        rb["rank_in_comuna"] = (
            rb.groupby(COL_COMUNA)["indice_criticidad_barrio"]
            .rank(ascending=False, method="dense", na_option="bottom")
            .round()
            .astype("Int64")
        )

    top_barrio = (
        rb.sort_values([COL_COMUNA, "rank_in_comuna", "n"], ascending=[True, True, False], na_position="last")
        .groupby(COL_COMUNA)
        .head(5)
    )

    top_barrio.to_csv(TABLAS_DIR / "top_barrio_por_comuna.csv", index=False)
    top_barrio.rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "barrio_vereda": "Barrio/Vereda",
            "n": "N encuestas",
            "score_vulnerabilidad": "Score vulnerabilidad",
            "score_capacitacion": "Score capacitación",
            "score_conocimiento": "Score conocimiento",
            "indice_criticidad_barrio": "Índice de criticidad",
            "rank_in_comuna": "Ranking en comuna",
        }
    ).to_csv(TABLAS_DIR / "top_barrio_por_comuna_presentacion.csv", index=False)
    return top_barrio


def write_text_outputs(criticas: pd.DataFrame):
    lines = []
    if len(criticas):
        peor = criticas.iloc[0]
        lines.append(
            f"- Comuna con mayor criticidad: {pretty_territorio(peor[COL_COMUNA])} (índice={float(peor['indice_criticidad']):.1f})."
        )
        pct_prioritarias = float((criticas["prioritaria_estrategica"] == "Sí").mean() * 100)
        lines.append(f"- Comunas prioritarias estratégicas (alta vulnerabilidad + baja capacitación): {pct_prioritarias:.1f}%.")
        lines.append(
            f"- Promedio score total (comunas con N válidas≥{MIN_N_PRIORIZACION_COMUNA}): {float(criticas['score_total'].mean()):.1f}/100."
        )
    (TABLAS_DIR / "hallazgos_transversales.txt").write_text("\n".join(lines), encoding="utf-8")

    lim = [
        "- La vulnerabilidad se aproxima con factores reportados por encuesta (autopercepción).",
        "- El índice de criticidad combina alta vulnerabilidad y baja capacitación, no sustituye estudios de amenaza física.",
        "- Para barrios/veredas con baja muestra, se recomienda ampliar levantamiento antes de intervención focalizada.",
    ]
    (TABLAS_DIR / "limitaciones_metodologicas.txt").write_text("\n".join(lim), encoding="utf-8")


def main():
    df = pd.read_parquet(TABLAS_DIR / "datos_con_scores.parquet")
    resumen = pd.read_csv(TABLAS_DIR / "resumen_comuna.csv")

    criticas, top5 = build_priority_tables(resumen)
    build_quadrants(criticas)
    build_barrio_findings(df)
    write_text_outputs(criticas)

    marco = []
    for _, r in top5.iterrows():
        marco.append(
            {
                "comuna_corregimiento": r[COL_COMUNA],
                "dimension_critica": "vulnerabilidad/capacitacion",
                "accion_sugerida": "Fortalecer capacitación comunitaria y acciones de mitigación en puntos críticos.",
                "indicador_seguimiento": "% población capacitada y reducción de factores de vulnerabilidad reportados.",
            }
        )
    pd.DataFrame(marco).to_csv(TABLAS_DIR / "marco_logico_top5.csv", index=False)

    print("OK: análisis estratégico generado en output/tablas/")


if __name__ == "__main__":
    main()
