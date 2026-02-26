import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from src.config import (
    TABLAS_DIR,
    FIGURAS_DIR,
    PALETA_SEMAFORO,
    MIN_N_PRIORIZACION_COMUNA,
    UMBRAL_BRECHA_ALTA,
    UMBRAL_PRESION_ALTA,
)

from src.utils import (
    pretty_territorio,
    semaforo_label_from_score_brecha,
    semaforo_color,
    cuadrante_brecha_presion,
)

sns.set_theme(style="whitegrid")

COL_COMUNA = "comuna_corregimiento"
COL_MEDIOS = "que_medios_de_comunicacion_utiliza_principalmente_para_informarse_sobre_posibles_desastres"

def split_multi(x):
    if pd.isna(x):
        return []
    s = str(x).strip()
    if not s:
        return []
    parts = re.split(r"[,;/\|]+", s)
    return [p.strip() for p in parts if p.strip()]

def main():
    FIGURAS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(TABLAS_DIR / "datos_con_scores.parquet")
    resumen = pd.read_csv(TABLAS_DIR / "resumen_comuna.csv")
    resumen[COL_COMUNA] = resumen[COL_COMUNA].astype(str).str.strip()

    # Excluir 99 del ranking visual
    res_99 = resumen[resumen[COL_COMUNA] == "99"].copy()
    res_local = resumen[resumen[COL_COMUNA] != "99"].copy()

    # Top 10 por brecha (independiente de N, pero si quieres también puedes filtrar por N>=5)
    top10 = res_local.sort_values("brecha", ascending=False).head(10).copy()
    top10["territorio_lbl"] = top10[COL_COMUNA].apply(pretty_territorio)

    # Colores semáforo según brecha (alto=peor)
    top10["semaforo_brecha"] = top10["brecha"].apply(semaforo_label_from_score_brecha)
    top10["color_hex"] = top10["semaforo_brecha"].apply(lambda x: semaforo_color(x, PALETA_SEMAFORO))
    palette_map = {r["territorio_lbl"]: f"#{r['color_hex']}" for _, r in top10.iterrows()}

    plt.figure(figsize=(11, 6))
    ax = sns.barplot(
        data=top10,
        x="brecha",
        y="territorio_lbl",
        palette=palette_map,
        hue="territorio_lbl",
        dodge=False,
        legend=False,
    )
    ax.set_title("Panorama general: Top 10 comunas por Brecha de Prioridad (alto = peor)", fontsize=14, pad=12)
    ax.set_xlabel("Brecha promedio (0–100)", fontsize=12)
    ax.set_ylabel("Comuna", fontsize=12)
    ax.xaxis.grid(True, linestyle="--", alpha=0.35)
    ax.yaxis.grid(False)

    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f", padding=4, fontsize=10)

    if len(res_99):
        brecha_99 = float(res_99["brecha"].iloc[0])
        ax.text(
            0.99, -0.12,
            f"Referencia: Distrito (Total) brecha={brecha_99:.1f} (no incluido en Top 10)",
            transform=ax.transAxes, ha="right", va="top", fontsize=10, color="#444444"
        )

    plt.tight_layout()
    plt.savefig(FIGURAS_DIR / "ranking_top10_brecha.png", dpi=250, bbox_inches="tight")
    plt.close()

    # ---------- Scatter Brecha vs Presión (solo N suficiente) ----------
    scatter_df = res_local[res_local["n"] >= MIN_N_PRIORIZACION_COMUNA].copy()
    scatter_df["territorio_lbl"] = scatter_df[COL_COMUNA].apply(pretty_territorio)
    scatter_df["cuadrante"] = scatter_df.apply(
        lambda r: cuadrante_brecha_presion(r["brecha"], r["presion"], UMBRAL_BRECHA_ALTA, UMBRAL_PRESION_ALTA),
        axis=1
    )

    plt.figure(figsize=(10.5, 6))
    ax = plt.gca()
    ax.scatter(scatter_df["presion"], scatter_df["brecha"], s=70, alpha=0.85, color="#2C7FB8", edgecolor="white", linewidth=0.6)

    # Umbrales / cuadrantes
    ax.axhline(UMBRAL_BRECHA_ALTA, color="#666666", linestyle="--", linewidth=1)
    ax.axvline(UMBRAL_PRESION_ALTA, color="#666666", linestyle="--", linewidth=1)

    # Etiquetas
    for _, r in scatter_df.iterrows():
        ax.text(float(r["presion"]) + 0.6, float(r["brecha"]) + 0.6, r["territorio_lbl"], fontsize=9)

    ax.set_title("Modelo en dos ejes: Brecha vs Presión (alto brecha = peor)", fontsize=14, pad=12)
    ax.set_xlabel("Presión percibida (0–100; alto = mayor score)", fontsize=12)
    ax.set_ylabel("Brecha (0–100; alto = peor)", fontsize=12)
    ax.grid(True, linestyle="--", alpha=0.25)

    # Leyenda textual de cuadrantes (esquina)
    ax.text(0.01, 0.02, f"Umbrales: brecha≥{UMBRAL_BRECHA_ALTA}, presión≥{UMBRAL_PRESION_ALTA}\n(Se muestran solo comunas con N≥{MIN_N_PRIORIZACION_COMUNA})",
            transform=ax.transAxes, fontsize=9, color="#444444", va="bottom")

    plt.tight_layout()
    plt.savefig(FIGURAS_DIR / "scatter_brecha_vs_presion.png", dpi=250, bbox_inches="tight")
    plt.close()

    # ---------- Top5 priorizadas (solo N suficiente y según ranking filtrado si existe) ----------
    top5_path = TABLAS_DIR / "top5_priorizadas.csv"
    if top5_path.exists():
        top5_list = pd.read_csv(top5_path)[COL_COMUNA].astype(str).str.strip().tolist()
    else:
        top5_list = (
            res_local[res_local["n"] >= MIN_N_PRIORIZACION_COMUNA]
            .sort_values("brecha", ascending=False)
            .head(5)[COL_COMUNA]
            .astype(str)
            .tolist()
        )

    dims = ["dim_capacidad_grd", "dim_preparacion_tejido", "dim_alertas_comunicacion", "dim_presion_percibida"]
    dim_labels = {
        "dim_capacidad_grd": "Capacidad GRD (alto=mejor)",
        "dim_preparacion_tejido": "Preparación/Tejido (alto=mejor)",
        "dim_alertas_comunicacion": "Alertas/Comunicación (alto=mejor)",
        "dim_presion_percibida": "Presión percibida (alto=mayor score)",
    }

    for comuna in top5_list:
        dfx = df[df[COL_COMUNA].astype(str) == str(comuna)].copy()
        if dfx.empty:
            continue

        comuna_lbl = pretty_territorio(comuna)

        # Dimensiones
        vals = {d: float(np.nanmean(dfx[d])) for d in dims if d in dfx.columns}
        plot_df = pd.DataFrame({"dimension": [dim_labels[k] for k in vals.keys()], "score": list(vals.values())}).sort_values("score")

        plt.figure(figsize=(7.6, 4.4))
        ax = sns.barplot(data=plot_df, x="score", y="dimension", color="#1D91C0")
        ax.set_xlim(0, 100)
        ax.set_title(f"Dimensiones (0–100) – {comuna_lbl}", fontsize=12, pad=10)
        ax.set_xlabel("Puntaje promedio", fontsize=11)
        ax.set_ylabel("")
        for container in ax.containers:
            ax.bar_label(container, fmt="%.1f", padding=4, fontsize=10)
        plt.tight_layout()
        plt.savefig(FIGURAS_DIR / f"dimensiones_comuna_{comuna}.png", dpi=250, bbox_inches="tight")
        plt.close()

        # Top factores
        if "factores_list" in dfx.columns:
            tmp = dfx[["factores_list"]].explode("factores_list").dropna()
            tmp["factores_list"] = tmp["factores_list"].astype(str).str.strip()
            tmp = tmp[tmp["factores_list"] != ""]
            if not tmp.empty:
                vc = tmp["factores_list"].value_counts().head(8)
                plt.figure(figsize=(7.6, 4.4))
                ax = sns.barplot(x=vc.values, y=vc.index, color="#41B6C4")
                ax.set_title(f"Top factores de vulnerabilidad – {comuna_lbl}", fontsize=12, pad=10)
                ax.set_xlabel("Menciones", fontsize=11)
                ax.set_ylabel("")
                for container in ax.containers:
                    ax.bar_label(container, padding=4, fontsize=10)
                plt.tight_layout()
                plt.savefig(FIGURAS_DIR / f"factores_top_{comuna}.png", dpi=250, bbox_inches="tight")
                plt.close()

        # Top medios
        if COL_MEDIOS in dfx.columns:
            m = dfx[COL_MEDIOS].dropna().astype(str).str.strip()
            m2 = m.apply(split_multi).explode().dropna()
            m2 = m2[m2.astype(str).str.strip() != ""]
            if len(m2):
                vc = m2.value_counts().head(8)
                plt.figure(figsize=(7.6, 4.4))
                ax = sns.barplot(x=vc.values, y=vc.index, color="#7FCDBB")
                ax.set_title(f"Top medios de comunicación – {comuna_lbl}", fontsize=12, pad=10)
                ax.set_xlabel("Menciones", fontsize=11)
                ax.set_ylabel("")
                for container in ax.containers:
                    ax.bar_label(container, padding=4, fontsize=10)
                plt.tight_layout()
                plt.savefig(FIGURAS_DIR / f"medios_top_{comuna}.png", dpi=250, bbox_inches="tight")
                plt.close()

    print(f"OK: gráficas generadas en {FIGURAS_DIR}")

if __name__ == "__main__":
    main()