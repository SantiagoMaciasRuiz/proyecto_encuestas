import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from src.config import FIGURAS_DIR, TABLAS_DIR, PALETA_SEMAFORO
from src.utils import pretty_territorio

sns.set_theme(style="whitegrid")
COL_COMUNA = "comuna_corregimiento"

FACTOR_LABELS = {
    "ubicacion_01": "Ubicación\n(zona expuesta)",
    "pobreza_01": "Pobreza\n(condición socioeconómica)",
    "falta_conocimiento_01": "Falta de\nconocimiento",
    "def_constructiva_01": "Deficiencia\nconstructiva",
    "crec_urbano_01": "Crecimiento urbano\nno planificado",
}


def color_from_label(lbl: str) -> str:
    if lbl == "Verde":
        return f"#{PALETA_SEMAFORO.verde}"
    if lbl == "Amarillo":
        return f"#{PALETA_SEMAFORO.amarillo}"
    if lbl == "Rojo":
        return f"#{PALETA_SEMAFORO.rojo}"
    return f"#{PALETA_SEMAFORO.gris}"


def plot_ranking(resumen: pd.DataFrame):
    top = resumen.sort_values("score_total", ascending=False, na_position="last").head(12).copy()
    top["territorio_lbl"] = top[COL_COMUNA].apply(pretty_territorio)
    top["color"] = top["semaforo_total"].apply(color_from_label)

    plt.figure(figsize=(11, 6))
    ax = sns.barplot(data=top, x="score_total", y="territorio_lbl", hue="territorio_lbl", dodge=False, legend=False, palette=top["color"].tolist())
    ax.set_title("Ranking de comunas por score total (alto = mejor)", fontsize=14, pad=12)
    ax.set_xlabel("Score total (0–100)", fontsize=12)
    ax.set_ylabel("Comuna", fontsize=12)

    for container in ax.containers:
        ax.bar_label(container, fmt="%.1f", padding=4, fontsize=9)

    plt.tight_layout()
    plt.savefig(FIGURAS_DIR / "ranking_comunas_score_total.png", dpi=250, bbox_inches="tight")
    plt.close()


def plot_heatmap_factores(freq_factores: pd.DataFrame):
    data = freq_factores.copy()
    data["territorio_lbl"] = data[COL_COMUNA].apply(pretty_territorio)
    factor_cols = [c for c in data.columns if c.startswith("freq_") and c != "freq_total"]
    if not factor_cols:
        return

    hm = data.set_index("territorio_lbl")[factor_cols]
    hm.columns = [c.replace("freq_factor_", "").replace("freq_", "") for c in hm.columns]
    hm = hm.rename(columns={k: v for k, v in FACTOR_LABELS.items() if k in hm.columns})
    hm = hm.dropna(how="all")
    if hm.empty:
        return

    plt.figure(figsize=(13, max(5.5, len(hm) * 0.38)))
    ax = sns.heatmap(hm, cmap="YlOrRd", linewidths=0.2, linecolor="white", cbar_kws={"label": "% de menciones"})
    ax.set_title("Mapa de calor de factores de vulnerabilidad por comuna", fontsize=14, pad=12)
    ax.set_xlabel("Factores de vulnerabilidad (definición resumida)")
    ax.set_ylabel("Comuna")
    ax.set_xticklabels(ax.get_xticklabels(), rotation=0, ha="center", fontsize=9)
    ax.set_yticklabels(ax.get_yticklabels(), fontsize=8)
    ax.text(
        0.0,
        -0.18,
        "Cada celda muestra el % de encuestados de la comuna que reportó ese factor como causa de vulnerabilidad.",
        transform=ax.transAxes,
        fontsize=9,
        color="#444444",
    )
    plt.subplots_adjust(bottom=0.24)
    plt.tight_layout()
    plt.savefig(FIGURAS_DIR / "heatmap_factores_vulnerabilidad.png", dpi=250, bbox_inches="tight")
    plt.close()


def plot_scatter(resumen_filtrado: pd.DataFrame):
    d = resumen_filtrado.copy()
    d["territorio_lbl"] = d[COL_COMUNA].apply(pretty_territorio)

    plt.figure(figsize=(10.5, 6))
    ax = plt.gca()
    ax.scatter(d["score_conocimiento"], d["score_vulnerabilidad"], color="#2C7FB8", s=70, alpha=0.85, edgecolor="white", linewidth=0.6)

    for _, r in d.iterrows():
        ax.text(float(r["score_conocimiento"]) + 0.5, float(r["score_vulnerabilidad"]) + 0.5, r["territorio_lbl"], fontsize=8)

    ax.set_title("Conocimiento vs Vulnerabilidad por comuna", fontsize=14, pad=12)
    ax.set_xlabel("Score conocimiento (0–100)")
    ax.set_ylabel("Score vulnerabilidad (0–100; alto = peor)")
    ax.grid(True, linestyle="--", alpha=0.25)

    plt.tight_layout()
    plt.savefig(FIGURAS_DIR / "scatter_conocimiento_vs_vulnerabilidad.png", dpi=250, bbox_inches="tight")
    plt.close()


def plot_priorizadas(top5: pd.DataFrame):
    for _, r in top5.iterrows():
        comuna = str(r[COL_COMUNA]).strip()
        comuna_lbl = pretty_territorio(comuna)

        plot_df = pd.DataFrame(
            {
                "dimension": ["Conocimiento", "Vulnerabilidad", "Preparación", "Comunicación"],
                "score": [
                    r.get("score_conocimiento"),
                    r.get("score_vulnerabilidad"),
                    r.get("score_preparacion"),
                    r.get("score_comunicacion"),
                ],
            }
        )

        plt.figure(figsize=(7.6, 4.4))
        ax = sns.barplot(data=plot_df, x="score", y="dimension", color="#41B6C4")
        ax.set_xlim(0, 100)
        ax.set_title(f"Perfil de dimensiones – {comuna_lbl}", fontsize=12, pad=10)
        ax.set_xlabel("Puntaje (0–100)")
        ax.set_ylabel("")
        for container in ax.containers:
            ax.bar_label(container, fmt="%.1f", padding=4, fontsize=9)
        plt.tight_layout()
        plt.savefig(FIGURAS_DIR / f"perfil_comuna_{comuna}.png", dpi=250, bbox_inches="tight")
        plt.close()


def main():
    FIGURAS_DIR.mkdir(parents=True, exist_ok=True)

    resumen = pd.read_csv(TABLAS_DIR / "resumen_comuna.csv")
    resumen_filtrado = pd.read_csv(TABLAS_DIR / "resumen_comuna_filtrado.csv")
    top5 = pd.read_csv(TABLAS_DIR / "top5_priorizadas.csv")
    freq_factores = pd.read_csv(TABLAS_DIR / "frecuencia_factores_comuna.csv")

    plot_ranking(resumen)
    plot_heatmap_factores(freq_factores)
    plot_scatter(resumen_filtrado)
    plot_priorizadas(top5)

    print(f"OK: gráficas generadas en {FIGURAS_DIR}")


if __name__ == "__main__":
    main()
