import numpy as np
import pandas as pd

from src.config import (
    TABLAS_DIR,
    MIN_N_BARRIO,
    MIN_N_SECTOR,
    MIN_N_PRIORIZACION_COMUNA,
    UMBRAL_BRECHA_ALTA,
    UMBRAL_PRESION_ALTA,
    UMBRAL_N_SUFFICIENTE,
)

from src.utils import (
    pretty_territorio,
    cuadrante_brecha_presion,
    cuadrante_brecha_n,
    pct_menciones,
    marco_logico_para_dimension,
)

COL_COMUNA = "comuna_corregimiento"

def acciones_e_indicadores_por_comuna(row):
    items = []
    umbral_bajo = 40

    for dim_key, col in [("capacidad", "capacidad"), ("preparacion", "preparacion"), ("alertas", "alertas")]:
        try:
            v = float(row[col])
        except Exception:
            v = np.nan
        if np.isfinite(v) and v < umbral_bajo:
            accion, indicador = marco_logico_para_dimension(dim_key)
            items.append({"dimension": dim_key, "accion_sugerida": accion, "indicador_seguimiento": indicador})

    if not items:
        items.append({
            "dimension": "mantenimiento",
            "accion_sugerida": "Mantener acciones y monitorear; focalizar según factores/medios y texto libre.",
            "indicador_seguimiento": "Seguimiento trimestral de indicadores y actualización de encuesta."
        })
    return items
def main():
    df = pd.read_parquet(TABLAS_DIR / "datos_con_scores.parquet")
    resumen = pd.read_csv(TABLAS_DIR / "resumen_comuna.csv")
    resumen[COL_COMUNA] = resumen[COL_COMUNA].astype(str).str.strip()

    # separar 99 (agregado distrital)
    distrito99 = resumen[resumen[COL_COMUNA] == "99"].copy()
    local = resumen[resumen[COL_COMUNA] != "99"].copy()

    # separar por N mínimo (para ranking operativo)
    suficientes = local[local["n"] >= MIN_N_PRIORIZACION_COMUNA].copy()
    insuficientes = local[local["n"] < MIN_N_PRIORIZACION_COMUNA].copy()

    # ---- RANK OFICIAL (seguro con NaN) ----
    # Si alguna comuna tiene brecha NaN, no debe entrar al ranking (no hay score calculable)
    suficientes = suficientes[suficientes["brecha"].notna()].copy()

    rank_c = suficientes["brecha"].rank(ascending=False, method="dense", na_option="bottom")
    suficientes["rank_prioridad"] = rank_c.round().astype("Int64")

    suficientes = suficientes.sort_values(
        ["rank_prioridad", "n"],
        ascending=[True, False],
        na_position="last",
    )

    # exportar tablas base
    suficientes.to_csv(TABLAS_DIR / "resumen_comuna_filtrado.csv", index=False)
    insuficientes.to_csv(TABLAS_DIR / "comunas_n_insuficiente.csv", index=False)
    if len(distrito99):
        distrito99.to_csv(TABLAS_DIR / "distrito_total_99.csv", index=False)

    # top5
    top5 = suficientes.sort_values("rank_prioridad").head(5).copy()
    top5.to_csv(TABLAS_DIR / "top5_priorizadas.csv", index=False)

    # rankings por dimensión (peores)
    rank_alertas = suficientes.sort_values("alertas", ascending=True).head(5)[[COL_COMUNA, "n", "alertas", "estado_alertas"]].copy()
    rank_prep = suficientes.sort_values("preparacion", ascending=True).head(5)[[COL_COMUNA, "n", "preparacion", "estado_preparacion"]].copy()
    rank_cap = suficientes.sort_values("capacidad", ascending=True).head(5)[[COL_COMUNA, "n", "capacidad", "estado_capacidad"]].copy()
    rank_alertas.to_csv(TABLAS_DIR / "rank_dim_peor_alertas.csv", index=False)
    rank_prep.to_csv(TABLAS_DIR / "rank_dim_peor_preparacion.csv", index=False)
    rank_cap.to_csv(TABLAS_DIR / "rank_dim_menor_capacidad.csv", index=False)

    # cuadrantes (Brecha vs Presión)
    cuad_bp = suficientes[[COL_COMUNA, "n", "brecha", "presion"]].copy()
    cuad_bp["territorio_lbl"] = cuad_bp[COL_COMUNA].apply(pretty_territorio)
    cuad_bp["cuadrante"] = cuad_bp.apply(
        lambda r: cuadrante_brecha_presion(r["brecha"], r["presion"], UMBRAL_BRECHA_ALTA, UMBRAL_PRESION_ALTA),
        axis=1
    )
    cuad_bp.to_csv(TABLAS_DIR / "cuadrantes_brecha_presion.csv", index=False)

    # cuadrantes (Brecha vs N)
    cuad_bn = suficientes[[COL_COMUNA, "n", "brecha"]].copy()
    cuad_bn["territorio_lbl"] = cuad_bn[COL_COMUNA].apply(pretty_territorio)
    cuad_bn["cuadrante"] = cuad_bn.apply(
        lambda r: cuadrante_brecha_n(r["brecha"], r["n"], UMBRAL_BRECHA_ALTA, UMBRAL_N_SUFFICIENTE),
        axis=1
    )
    cuad_bn.to_csv(TABLAS_DIR / "cuadrantes_brecha_n.csv", index=False)

    # ---- Focos internos ----
    rb = pd.read_csv(TABLAS_DIR / "resumen_barrio.csv") if (TABLAS_DIR / "resumen_barrio.csv").exists() else None
    rs = pd.read_csv(TABLAS_DIR / "resumen_sector.csv") if (TABLAS_DIR / "resumen_sector.csv").exists() else None

    if rb is None:
        # fallback (no debería pasar si corre 02)
        rb = (
            df.groupby([COL_COMUNA, "barrio_vereda_display"], dropna=False)
              .agg(n=("score_brecha_prioridad", "size"),
                   brecha=("score_brecha_prioridad", "mean"))
              .reset_index()
        ).rename(columns={"barrio_vereda_display": "barrio_vereda"})

    rb = rb[rb["n"] >= MIN_N_BARRIO].copy()
    rb = rb[rb["brecha"].notna()].copy()
    if len(rb) and "rank_in_comuna" not in rb.columns:
        rank_b = rb.groupby(COL_COMUNA)["brecha"].rank(ascending=False, method="dense", na_option="bottom")
        rb["rank_in_comuna"] = rank_b.round().astype("Int64")

    if rs is None:
        rs = (
            df.groupby([COL_COMUNA, "sector"], dropna=False)
              .agg(n=("score_brecha_prioridad", "size"),
                   brecha=("score_brecha_prioridad", "mean"))
              .reset_index()
        )

    # limpiar sectores vacíos
    rs = rs[rs["sector"].notna() & (rs["sector"].astype(str).str.strip() != "")]
    rs = rs[rs["n"] >= MIN_N_SECTOR].copy()
    rs = rs[rs["brecha"].notna()].copy()
    if len(rs) and "rank_in_comuna" not in rs.columns:
        rank_s = rs.groupby(COL_COMUNA)["brecha"].rank(ascending=False, method="dense", na_option="bottom")
        rs["rank_in_comuna"] = rank_s.round().astype("Int64")

    top_barrio = rb.sort_values([COL_COMUNA, "rank_in_comuna"]).groupby(COL_COMUNA).head(5)
    top_sector = rs.sort_values([COL_COMUNA, "rank_in_comuna"]).groupby(COL_COMUNA).head(5)
    top_barrio.to_csv(TABLAS_DIR / "top_barrio_por_comuna.csv", index=False)
    top_sector.to_csv(TABLAS_DIR / "top_sector_por_comuna.csv", index=False)

    # ---- Hallazgos transversales + limitaciones ----
    prom_cap = float(suficientes["capacidad"].mean()) if len(suficientes) else float("nan")
    prom_prep = float(suficientes["preparacion"].mean()) if len(suficientes) else float("nan")
    prom_ale = float(suficientes["alertas"].mean()) if len(suficientes) else float("nan")
    prom_pres = float(suficientes["presion"].mean()) if len(suficientes) else float("nan")
    dims = [
        ("Capacidad GRD", prom_cap),
        ("Preparación/Tejido", prom_prep),
        ("Alertas/Comunicación", prom_ale),
        ("Presión percibida", prom_pres),
    ]
    dim_peor, val_peor = sorted(dims, key=lambda x: x[1])[0]

    temas_path = TABLAS_DIR / "temas_por_comuna.csv"
    temas = pd.read_csv(temas_path) if temas_path.exists() else None
    pct_cap_sim = pct_menciones(temas, "capacitacion_simulacros") if temas is not None else float("nan")

    combo = suficientes[(suficientes["estado_preparacion"] == "Crítico") & (suficientes["estado_alertas"] == "Crítico")]
    k_combo = int(len(combo))
    pct_combo = float(k_combo / len(suficientes) * 100) if len(suficientes) else float("nan")

    lines = []
    lines.append(f"- Dimensión con menor promedio (comunas con N≥{MIN_N_PRIORIZACION_COMUNA}): {dim_peor} = {val_peor:.1f}/100.")
    if np.isfinite(pct_cap_sim):
        lines.append(f"- En texto libre, el tema 'capacitacion_simulacros' representa {pct_cap_sim:.1f}% de las menciones totales.")
    lines.append(f"- Combinación 'Preparación crítica + Alertas críticas': {k_combo} comunas ({pct_combo:.1f}%).")
    lines.append("- Este informe constituye una línea base para comparar cambios en mediciones futuras (por comuna y por dimensión).")
    (TABLAS_DIR / "hallazgos_transversales.txt").write_text("\n".join(lines), encoding="utf-8")

    lim = [
        "- Los resultados reflejan autopercepción (encuesta) y no sustituyen mediciones técnicas de capacidad o amenaza.",
        "- Puede existir sesgo de muestra: la representatividad depende de cobertura territorial, momentos de recolección y perfil de encuestados.",
        "- Existen variables no observadas (p. ej., exposición física, infraestructura, condiciones socioeconómicas detalladas) que pueden influir en el riesgo.",
        "- Para comunas con N bajo, los promedios pueden ser inestables; se recomienda ampliar muestra antes de decisiones operativas.",
    ]
    (TABLAS_DIR / "limitaciones_metodologicas.txt").write_text("\n".join(lim), encoding="utf-8")

    # ---- Marco lógico top5 ----
    rows_ml = []
    for _, r in top5.iterrows():
        comuna = str(r[COL_COMUNA]).strip()
        for item in acciones_e_indicadores_por_comuna(r):
            rows_ml.append({
                "comuna_corregimiento": comuna,
                "dimension_critica": item["dimension"],
                "accion_sugerida": item["accion_sugerida"],
                "indicador_seguimiento": item["indicador_seguimiento"],
            })
    pd.DataFrame(rows_ml).to_csv(TABLAS_DIR / "marco_logico_top5.csv", index=False)

    print("OK: análisis ampliado generado en output/tablas/")

if __name__ == "__main__":
    main()