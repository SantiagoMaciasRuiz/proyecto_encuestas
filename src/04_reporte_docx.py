import datetime as dt
from pathlib import Path
import re

import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt

try:
    from docx2pdf import convert
except Exception:
    convert = None

from src.config import FIGURAS_DIR, INFORME_DIR, MIN_N_BARRIO, MIN_N_PRIORIZACION_COMUNA, TABLAS_DIR
from src.utils import fmt_value, pretty_territorio

COL_COMUNA = "comuna_corregimiento"

GLOSARIO_FACTORES = [
    {
        "Factor": "Ubicación",
        "Definición simple": "Riesgo por localización en laderas, rondas hídricas u otras zonas expuestas.",
        "Cómo leerlo en el heatmap": "Valor alto = más personas reportan este factor en la comuna.",
    },
    {
        "Factor": "Pobreza",
        "Definición simple": "Limitaciones socioeconómicas que reducen capacidad de prevención y respuesta.",
        "Cómo leerlo en el heatmap": "Valor alto = mayor mención de vulnerabilidad económica.",
    },
    {
        "Factor": "Falta de conocimiento",
        "Definición simple": "Déficit de información o formación sobre gestión del riesgo.",
        "Cómo leerlo en el heatmap": "Valor alto = necesidad de más capacitación comunitaria.",
    },
    {
        "Factor": "Deficiencia constructiva",
        "Definición simple": "Condiciones de vivienda/infraestructura que aumentan exposición a daños.",
        "Cómo leerlo en el heatmap": "Valor alto = más reporte de fragilidad física del entorno.",
    },
    {
        "Factor": "Crecimiento urbano no planificado",
        "Definición simple": "Expansión urbana sin ordenamiento suficiente en zonas sensibles.",
        "Cómo leerlo en el heatmap": "Valor alto = presión urbanística percibida como riesgo.",
    },
]

TABLA_CONSTANTES_FORMULAS = pd.DataFrame(
    [
        {"Número/constante": "4", "Dónde aparece": "(nivel - 1) / 4", "Por qué se usa": "La escala de conocimiento va de 1 a 5; el rango útil es 5-1=4 para normalizar a 0-1."},
        {"Número/constante": "5", "Dónde aparece": "factores_marcados / 5", "Por qué se usa": "Se evalúan 5 factores binarios de vulnerabilidad; se divide por el máximo posible de factores marcados."},
        {"Número/constante": "2", "Dónde aparece": "(participación + preparación) / 2", "Por qué se usa": "Se promedian dos subcomponentes de preparación para darles el mismo peso dentro del componente."},
        {"Número/constante": "2", "Dónde aparece": "efectividad_alerta / 2", "Por qué se usa": "La variable de efectividad está codificada de 0 a 2; dividir por 2 la lleva a escala 0-1."},
        {"Número/constante": "100", "Dónde aparece": "normalizaciones * 100", "Por qué se usa": "Convierte los resultados a escala porcentual 0-100 para facilitar la interpretación operativa."},
        {"Número/constante": "Σ (sumatoria)", "Dónde aparece": "Score_total = Σ(wj*componentej)", "Por qué se usa": "El score total integra todos los componentes ponderados por los pesos de entropía."},
    ]
)


def configure_page_layout(doc: Document):
    for section in doc.sections:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
        section.left_margin = Cm(1.6)
        section.right_margin = Cm(1.6)
        section.top_margin = Cm(1.6)
        section.bottom_margin = Cm(1.6)


def shade_cell(cell, fill_hex: str = "D9E1F2"):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def format_table_header(table):
    for c in table.rows[0].cells:
        shade_cell(c)
        for p in c.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.bold = True
                run.font.size = Pt(8)


def format_table_body_cell(cell, is_numeric=False):
    for p in cell.paragraphs:
        if is_numeric:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.font.size = Pt(8)


def set_doc_styles(doc: Document):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    for name, size in [("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12)]:
        style = doc.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.bold = True


def normalize_display_text(value):
    txt = str(value)
    txt = txt.replace("\n", " ").replace("\t", " ")
    txt = re.sub(r"\s+", " ", txt).strip()
    txt = re.sub(r"\b[Nn]odo\s+(\d+)\b", r"Sector \1", txt)
    return txt


def add_table(doc: Document, df: pd.DataFrame, title: str, col_formats: dict | None = None, max_rows: int | None = None):
    doc.add_heading(title, level=2)
    if df is None or df.empty:
        doc.add_paragraph("Sin datos para esta sección.")
        return

    if max_rows is not None:
        df = df.head(max_rows)

    table = doc.add_table(rows=1, cols=len(df.columns))
    table.style = "Table Grid"

    for j, col in enumerate(df.columns):
        table.cell(0, j).text = str(col)
    format_table_header(table)

    for _, row in df.iterrows():
        cells = table.add_row().cells
        for j, col in enumerate(df.columns):
            value = row[col]
            if col_formats and col in col_formats:
                txt = col_formats[col](value)
            else:
                txt = fmt_value(value, 1)
            txt = normalize_display_text(txt)
            cells[j].text = txt
            format_table_body_cell(cells[j], isinstance(value, (int, float)) and pd.notna(value))


def add_picture(doc: Document, path: Path, caption: str):
    if not path.exists():
        return
    doc.add_picture(str(path), width=Inches(6.8))
    p = doc.add_paragraph(caption)
    p.runs[0].italic = True
    p.runs[0].font.size = Pt(9)


def render_formula_image(path: Path, formula_lines: list[str], title: str | None = None):
    fig_h = max(2.6, 0.55 * len(formula_lines) + (0.5 if title else 0))
    fig, ax = plt.subplots(figsize=(10, fig_h))
    ax.axis("off")
    y = 0.95

    if title:
        ax.text(0.02, y, title, fontsize=12, weight="bold", va="top")
        y -= 0.14

    for line in formula_lines:
        ax.text(0.02, y, line, fontsize=12, va="top")
        y -= 0.14

    fig.tight_layout()
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def render_entropy_cards_image(path: Path, detalle_df: pd.DataFrame):
    if detalle_df is None or detalle_df.empty:
        return

    needed = ["componente_legible", "entropia_ej", "diversidad_dj", "peso_wj", "interpretacion"]
    present = [c for c in needed if c in detalle_df.columns]
    if len(present) < 4:
        return

    rows = detalle_df.copy()
    n = len(rows)
    cols = 2
    filas = (n + cols - 1) // cols

    fig, axes = plt.subplots(filas, cols, figsize=(14, max(4.0, filas * 2.9)))
    if filas == 1:
        axes = [axes] if cols == 1 else axes

    flat_axes = axes.flatten() if hasattr(axes, "flatten") else axes

    for i, ax in enumerate(flat_axes):
        ax.axis("off")
        if i >= n:
            continue

        r = rows.iloc[i]
        titulo = normalize_display_text(r.get("componente_legible", f"Componente {i+1}"))
        ej = fmt_value(r.get("entropia_ej", float("nan")), 4)
        dj = fmt_value(r.get("diversidad_dj", float("nan")), 4)
        wj = fmt_value(r.get("peso_wj", float("nan")), 4)
        interp = normalize_display_text(r.get("interpretacion", "Sin interpretación"))

        ax.text(0.02, 0.96, titulo, fontsize=11.5, weight="bold", va="top")
        ax.text(0.02, 0.78, f"$E_j={ej}$", fontsize=11, va="top")
        ax.text(0.35, 0.78, f"$D_j={dj}$", fontsize=11, va="top")
        ax.text(0.68, 0.78, f"$w_j={wj}$", fontsize=11, va="top")
        ax.text(0.02, 0.57, "Lectura:", fontsize=10, weight="bold", va="top")
        ax.text(0.02, 0.50, interp, fontsize=9.5, va="top", wrap=True)

        ax.add_patch(
            plt.Rectangle((0.005, 0.03), 0.99, 0.94, transform=ax.transAxes, fill=False, linewidth=0.8, edgecolor="#5B9BD5")
        )

    fig.suptitle("Detalle visual de pesos por entropía", fontsize=14, weight="bold", y=0.995)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def list_bullets(doc: Document, items: list[str]):
    for item in items:
        p = doc.add_paragraph(str(item), style="List Bullet")
        p.paragraph_format.space_after = Pt(0)


def load_optional(path: Path):
    return pd.read_csv(path) if path.exists() else None


def main():
    hoy = dt.date.today().strftime("%Y-%m-%d")

    resumen = pd.read_csv(TABLAS_DIR / "resumen_comuna.csv")
    resumen_filtrado = pd.read_csv(TABLAS_DIR / "resumen_comuna_filtrado.csv")
    top5 = pd.read_csv(TABLAS_DIR / "top5_priorizadas.csv")
    insuficientes = load_optional(TABLAS_DIR / "comunas_n_insuficiente.csv")
    qc = load_optional(TABLAS_DIR / "qc_n_validas_comuna.csv")
    pesos = load_optional(TABLAS_DIR / "pesos_score_total.csv")
    pesos_detalle = load_optional(TABLAS_DIR / "detalle_calculo_pesos_entropia.csv")
    dicc_met = load_optional(TABLAS_DIR / "diccionario_metodologico_scores.csv")
    cuad = load_optional(TABLAS_DIR / "cuadrantes_conocimiento_vulnerabilidad.csv")
    top_barrio = load_optional(TABLAS_DIR / "top_barrio_por_comuna.csv")
    temas = load_optional(TABLAS_DIR / "temas_por_comuna.csv")
    val_territorial = load_optional(TABLAS_DIR / "validacion_territorial_nombres.csv")
    map_codigo = load_optional(TABLAS_DIR / "mapeo_codigo_a_nombre_territorial.csv")

    hallazgos_path = TABLAS_DIR / "hallazgos_transversales.txt"
    hallazgos = hallazgos_path.read_text(encoding="utf-8").splitlines() if hallazgos_path.exists() else []

    lim_path = TABLAS_DIR / "limitaciones_metodologicas.txt"
    limitaciones = lim_path.read_text(encoding="utf-8").splitlines() if lim_path.exists() else []
    exp_path = TABLAS_DIR / "explicacion_pesos_metodo_entropia.txt"
    explicacion_pesos = exp_path.read_text(encoding="utf-8").splitlines() if exp_path.exists() else []

    doc = Document()
    configure_page_layout(doc)
    set_doc_styles(doc)

    t = doc.add_paragraph("DRAGRD Medellín")
    t.runs[0].bold = True
    t.runs[0].font.size = Pt(20)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER

    s = doc.add_paragraph("Informe profesional de priorización territorial\nEncuesta comunitaria de gestión del riesgo")
    for run in s.runs:
        run.font.size = Pt(14)
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER

    d = doc.add_paragraph(f"Fecha de generación: {hoy}")
    d.runs[0].italic = True
    d.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_page_break()

    doc.add_heading("1. Introducción", level=1)
    doc.add_paragraph(
        "Este informe apoya al DRAGRD en la focalización de acciones comunitarias de reducción del riesgo. "
        "La priorización combina percepción territorial, factores de vulnerabilidad y capacidades comunitarias."
    )

    doc.add_heading("2. Metodología", level=1)
    list_bullets(
        doc,
        [
            "Ingesta y limpieza de hoja Datos de encuestas.xlsx.",
            "Recodificación de variables binarias y ordinales en escalas comparables.",
            "Construcción de cuatro scores por comuna: conocimiento, vulnerabilidad, preparación y comunicación.",
            "Cálculo de score total ponderado con técnica matemática de entropía (pesos data-driven).",
            f"Control de calidad con N válidas por comuna y filtro operativo de priorización con N encuestas ≥ {MIN_N_PRIORIZACION_COMUNA}.",
        ],
    )

    doc.add_heading("2.1 Explicación simple de cada ponderado", level=2)
    list_bullets(
        doc,
        [
            "Conocimiento: mide qué tanto la comunidad entiende GRD. Sale de la pregunta de nivel de conocimiento (muy_bajo a muy_alto).",
            "Vulnerabilidad: mide exposición percibida según factores marcados en la encuesta (ubicación, pobreza, falta de conocimiento, etc.).",
            "Preparación: mide disposición para actuar; combina participación comunitaria y percepción de preparación.",
            "Comunicación: mide efectividad percibida del sistema de alerta temprana.",
            "Score total: combina los 4 componentes en una sola medida para priorizar comunas.",
        ],
    )

    doc.add_paragraph(
        "¿Por qué se usaron estas columnas? Porque son las preguntas del Excel que describen directamente capacidades y riesgos comunitarios útiles para priorización operativa del DRAGRD."
    )

    doc.add_paragraph(
        "¿Qué significa cada peso? Es la importancia matemática de cada componente dentro del score total. "
        "Si un componente diferencia mejor entre comunas, recibe mayor peso."
    )

    doc.add_paragraph("Fórmulas del modelo en formato visual:")

    formula_png = FIGURAS_DIR / "formulas_modelo_componentes.png"
    render_formula_image(
        formula_png,
        [
            r"$Score_{conocimiento,i}=\left(\frac{nivel_i-1}{4}\right)\cdot 100$",
            r"$Score_{vulnerabilidad,i}=\left(\frac{\sum_{k=1}^{5}factor_{ik}}{5}\right)\cdot 100$",
            r"$Score_{preparacion,i}=\frac{participacion_i+percepcion_i}{2}$",
            r"$Score_{comunicacion,i}=\left(\frac{efectividad_i}{2}\right)\cdot 100$",
            r"$Score_{total,c}=\sum_{j=1}^{4}(w_j\cdot Componente_{j,c})$",
            r"$Indice_{criticidad,c}=Vulnerabilidad_c-Capacitacion_c$",
        ],
        title="Ecuaciones de cálculo de componentes y score total",
    )
    add_picture(doc, formula_png, "Figura. Ecuaciones del modelo (cálculo por fila y por comuna).")

    doc.add_heading("2.1.1 Método de entropía: qué es y por qué se usa", level=3)
    doc.add_paragraph(
        "El método de entropía de Shannon calcula pesos de manera objetiva a partir de los datos observados. "
        "Si un componente cambia mucho entre comunas, aporta más información para distinguir territorios y recibe mayor peso; "
        "si casi no cambia, aporta menos diferenciación y su peso baja."
    )
    doc.add_paragraph(
        "En este informe sirve porque evita asignar pesos arbitrarios y mejora la trazabilidad técnica de la priorización: "
        "el score total refleja evidencia empírica de variabilidad territorial en conocimiento, vulnerabilidad, preparación y comunicación."
    )

    if explicacion_pesos:
        formula_entropia_png = FIGURAS_DIR / "formulas_modelo_entropia.png"
        formulas_entropia = [
            r"$z_{ij}=\frac{x_{ij}-\min(x_j)}{\max(x_j)-\min(x_j)}$",
            r"$p_{ij}=\frac{z_{ij}}{\sum_{i=1}^{n}z_{ij}}$",
            r"$k=\frac{1}{\ln(n)}$",
            r"$E_j=-k\sum_{i=1}^{n}\left(p_{ij}\ln(p_{ij})\right)$",
            r"$D_j=1-E_j$",
            r"$w_j=\frac{D_j}{\sum_{j=1}^{m}D_j}$",
            r"$Score_{total,c}=\sum_{j=1}^{m}(w_j\cdot Componente_{j,c})$",
        ]
        render_formula_image(
            formula_entropia_png,
            formulas_entropia,
            title="Pasos matemáticos del método de entropía",
        )
        add_picture(doc, formula_entropia_png, "Figura. Cálculo de pesos por entropía: normalización, entropía, diversidad y ponderación final.")

    add_table(doc, TABLA_CONSTANTES_FORMULAS, "Guía rápida: por qué se usa cada número")

    if pesos is not None and len(pesos):
        pesos_show = pesos.rename(columns={"componente": "Componente", "peso": "Peso"})
        add_table(
            doc,
            pesos_show,
            "Pesos matemáticos del score total",
            col_formats={"Peso": lambda x: fmt_value(x, 3)},
        )

    doc.add_paragraph(
        "Lectura práctica: un peso más alto NO significa que el tema sea 'más importante políticamente', "
        "sino que en esta base de datos aporta más información para distinguir comunas entre sí."
    )

    if pesos_detalle is not None and len(pesos_detalle):
        cards_png = FIGURAS_DIR / "detalle_entropia_componentes.png"
        render_entropy_cards_image(cards_png, pesos_detalle)
        add_picture(doc, cards_png, "Figura. Mini-fichas por componente con entropía (Ej), diversidad (Dj), peso final (Wj) e interpretación.")

    if dicc_met is not None and len(dicc_met):
        dicc_show = dicc_met.rename(
            columns={
                "componente": "Componente",
                "que_mide": "Qué representa",
                "columnas_excel": "Columnas del Excel usadas",
                "transformacion": "Cómo se transformó el dato",
                "agregacion": "Cómo se calculó por comuna",
                "peso_entropia": "Peso en score total",
            }
        )
        dicc_show = dicc_show[
            [
                "Componente",
                "Qué representa",
                "Columnas del Excel usadas",
                "Peso en score total",
            ]
        ]
        add_table(
            doc,
            dicc_show,
            "Trazabilidad resumida: origen de cada componente",
            col_formats={"Peso en score total": lambda x: fmt_value(x, 4)},
        )

    doc.add_heading("2.2 Validación territorial y depuración de nombres", level=2)
    doc.add_paragraph(
        "Se unificaron nombres escritos de forma diferente (por ejemplo, Manrique/Manrrique/MANRRIQUE) "
        "y se asignó nombre canónico por código cuando fue posible."
    )

    if val_territorial is not None and len(val_territorial):
        val_show = val_territorial.rename(
            columns={
                "sector_original": "Nombre original",
                "sector_normalizado": "Nombre normalizado",
                "sector_canonico": "Nombre canónico",
                "frecuencia": "Frecuencia",
            }
        )
        val_show = (
            val_show[["Nombre canónico", "Frecuencia"]]
            .groupby("Nombre canónico", as_index=False)["Frecuencia"]
            .sum()
            .sort_values("Frecuencia", ascending=False)
        )
        add_table(doc, val_show, "Nombres territoriales canónicos (depurados)", max_rows=20, col_formats={"Frecuencia": lambda x: fmt_value(x, 0)})

    if map_codigo is not None and len(map_codigo):
        map_show = map_codigo.rename(
            columns={
                "barrio_vereda_codigo": "Código barrio/vereda",
                "nombre_canonico": "Nombre asignado",
                "frecuencia": "Frecuencia observada",
            }
        )
        add_table(doc, map_show, "Mapa código → nombre territorial", max_rows=20, col_formats={"Frecuencia observada": lambda x: fmt_value(x, 0)})

    doc.add_heading("3. Resultados", level=1)

    if insuficientes is not None and len(insuficientes):
        doc.add_heading("3.0 Comunas no consideradas por baja muestra", level=2)
        doc.add_paragraph(
            f"Las siguientes comunas NO se consideran para priorización porque tienen menos de {MIN_N_PRIORIZACION_COMUNA} encuestas (N total)."
        )
        insuf_show = insuficientes[[c for c in [COL_COMUNA, "n_total", "n_validas_score_total", "score_total"] if c in insuficientes.columns]].rename(
            columns={
                "comuna_corregimiento": "Comuna/Corregimiento",
                "n_total": "N encuestas",
                "n_validas_score_total": "N válidas",
                "score_total": "Score total",
            }
        )
        add_table(
            doc,
            insuf_show,
            "Comunas excluidas del ranking oficial",
            col_formats={
                "N encuestas": lambda x: fmt_value(x, 0),
                "N válidas": lambda x: fmt_value(x, 0),
                "Score total": lambda x: fmt_value(x, 1),
            },
        )

    cols_rank = [
        COL_COMUNA,
        "n_total",
        "n_validas_score_total",
        "score_conocimiento",
        "score_vulnerabilidad",
        "score_preparacion",
        "score_comunicacion",
        "score_total",
        "semaforo_total",
        "rank_total",
    ]
    cols_rank = [c for c in cols_rank if c in resumen_filtrado.columns]

    ranking_show = resumen_filtrado[cols_rank].rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "n_total": "N encuestas",
            "n_validas_score_total": "N válidas",
            "score_conocimiento": "Conocimiento",
            "score_vulnerabilidad": "Vulnerabilidad",
            "score_preparacion": "Preparación",
            "score_comunicacion": "Comunicación",
            "score_total": "Score total",
            "semaforo_total": "Semáforo",
            "rank_total": "Ranking",
        }
    )
    add_table(
        doc,
        ranking_show,
        "Ranking de comunas por score total",
        col_formats={
            "N encuestas": lambda x: fmt_value(x, 0),
            "N válidas": lambda x: fmt_value(x, 0),
            "Conocimiento": lambda x: fmt_value(x, 1),
            "Vulnerabilidad": lambda x: fmt_value(x, 1),
            "Preparación": lambda x: fmt_value(x, 1),
            "Comunicación": lambda x: fmt_value(x, 1),
            "Score total": lambda x: fmt_value(x, 1),
            "Ranking": lambda x: fmt_value(x, 0),
        },
    )

    add_picture(doc, FIGURAS_DIR / "ranking_comunas_score_total.png", "Figura 1. Ranking de comunas con semáforo (verde=alto, amarillo=medio, rojo=bajo).")
    add_table(doc, pd.DataFrame(GLOSARIO_FACTORES), "Glosario de factores de vulnerabilidad")
    add_picture(doc, FIGURAS_DIR / "heatmap_factores_vulnerabilidad.png", "Figura 2. Mapa de calor de factores de vulnerabilidad con definición resumida de cada factor en el eje X.")
    add_picture(doc, FIGURAS_DIR / "scatter_conocimiento_vs_vulnerabilidad.png", "Figura 3. Dispersión conocimiento vs vulnerabilidad.")

    doc.add_heading("4. Análisis estratégico", level=1)
    doc.add_paragraph("Comunas prioritarias estratégicas: alta vulnerabilidad y baja capacitación.")
    top5_show = top5[[c for c in [COL_COMUNA, "indice_criticidad", "score_vulnerabilidad", "score_capacitacion", "prioritaria_estrategica"] if c in top5.columns]].rename(
        columns={
            "comuna_corregimiento": "Comuna/Corregimiento",
            "indice_criticidad": "Índice de criticidad",
            "score_vulnerabilidad": "Vulnerabilidad",
            "score_capacitacion": "Capacitación",
            "prioritaria_estrategica": "Prioritaria estratégica",
        }
    )
    add_table(
        doc,
        top5_show,
        "Top 5 comunas más críticas",
        col_formats={
            "Índice de criticidad": lambda x: fmt_value(x, 1),
            "Vulnerabilidad": lambda x: fmt_value(x, 1),
            "Capacitación": lambda x: fmt_value(x, 1),
        },
    )

    if cuad is not None and len(cuad):
        cuad_show = cuad[[c for c in [COL_COMUNA, "score_conocimiento", "score_vulnerabilidad", "cuadrante"] if c in cuad.columns]].rename(
            columns={
                "comuna_corregimiento": "Comuna/Corregimiento",
                "score_conocimiento": "Conocimiento",
                "score_vulnerabilidad": "Vulnerabilidad",
                "cuadrante": "Cuadrante",
            }
        )
        add_table(
            doc,
            cuad_show,
            "Cuadrantes conocimiento vs vulnerabilidad",
            col_formats={
                "Conocimiento": lambda x: fmt_value(x, 1),
                "Vulnerabilidad": lambda x: fmt_value(x, 1),
            },
        )

    doc.add_heading("5. Hallazgos por barrio/vereda", level=1)
    if top_barrio is not None and len(top_barrio):
        barrio_show = top_barrio[[c for c in [COL_COMUNA, "barrio_vereda", "n", "score_vulnerabilidad", "score_capacitacion", "indice_criticidad_barrio"] if c in top_barrio.columns]].rename(
            columns={
                "comuna_corregimiento": "Comuna/Corregimiento",
                "barrio_vereda": "Barrio/Vereda",
                "n": "N",
                "score_vulnerabilidad": "Vulnerabilidad",
                "score_capacitacion": "Capacitación",
                "indice_criticidad_barrio": "Índice de criticidad",
            }
        )
        add_table(
            doc,
            barrio_show,
            f"Focos internos (N≥{MIN_N_BARRIO})",
            col_formats={
                "N": lambda x: fmt_value(x, 0),
                "Vulnerabilidad": lambda x: fmt_value(x, 1),
                "Capacitación": lambda x: fmt_value(x, 1),
                "Índice de criticidad": lambda x: fmt_value(x, 1),
            },
            max_rows=30,
        )
    else:
        doc.add_paragraph("No hay focos internos con N mínimo.")

    if temas is not None and len(temas):
        add_table(doc, temas.sort_values("menciones", ascending=False).head(20), "Temas de texto libre más frecuentes", max_rows=20)

    doc.add_heading("6. Conclusiones y recomendaciones", level=1)
    if hallazgos:
        list_bullets(doc, hallazgos)
    list_bullets(
        doc,
        [
            "Fortalecer procesos de capacitación y simulacros en comunas críticas.",
            "Priorizar intervenciones en infraestructura local reportada como riesgosa.",
            "Consolidar estrategia de comunicación comunitaria multicanal.",
            "Mantener monitoreo trimestral para comparar evolución de scores.",
        ],
    )

    if qc is not None and len(qc):
        doc.add_heading("Anexo: Calidad de datos", level=1)
        qc_show = qc.sort_values("pct_validas_score_total", ascending=False).rename(
            columns={
                "comuna_corregimiento": "Comuna/Corregimiento",
                "n_total": "N total",
                "n_validas_conocimiento": "N válidas conocimiento",
                "n_validas_vulnerabilidad": "N válidas vulnerabilidad",
                "n_validas_preparacion": "N válidas preparación",
                "n_validas_comunicacion": "N válidas comunicación",
                "n_validas_score_total": "N válidas score total",
                "pct_validas_score_total": "% válidas score total",
            }
        )
        add_table(
            doc,
            qc_show,
            "N válidas por comuna",
            col_formats={
                "N total": lambda x: fmt_value(x, 0),
                "N válidas conocimiento": lambda x: fmt_value(x, 0),
                "N válidas vulnerabilidad": lambda x: fmt_value(x, 0),
                "N válidas preparación": lambda x: fmt_value(x, 0),
                "N válidas comunicación": lambda x: fmt_value(x, 0),
                "N válidas score total": lambda x: fmt_value(x, 0),
                "% válidas score total": lambda x: fmt_value(x, 1),
            },
        )

    if limitaciones:
        doc.add_heading("Limitaciones", level=1)
        list_bullets(doc, limitaciones)

    INFORME_DIR.mkdir(parents=True, exist_ok=True)
    docx_path = INFORME_DIR / "informe_priorizacion.docx"
    pdf_path = INFORME_DIR / "informe_priorizacion.pdf"

    doc.save(docx_path)

    if convert is not None:
        try:
            convert(str(docx_path), str(pdf_path))
            print(f"OK: {pdf_path}")
        except Exception as exc:
            print(f"WARN: no fue posible convertir a PDF ({exc})")
    else:
        print("WARN: docx2pdf no está instalado; se generó solo DOCX")

    print(f"OK: {docx_path}")


if __name__ == "__main__":
    main()
