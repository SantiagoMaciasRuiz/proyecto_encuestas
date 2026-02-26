import datetime as dt
import pandas as pd
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx2pdf import convert

from src.config import (
    TABLAS_DIR,
    FIGURAS_DIR,
    INFORME_DIR,
    PESOS,
    MIN_N_BARRIO,
    MIN_N_SECTOR,
    MIN_N_PRIORIZACION_COMUNA,
    UMBRAL_BRECHA_ALTA,
    UMBRAL_PRESION_ALTA,
)

from src.utils import pretty_territorio, fmt_value

COL_COMUNA = "comuna_corregimiento"

def shade_cell(cell, fill_hex="D9D9D9"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)

def format_table_header(table, fill="D9E1F2"):
    hdr = table.rows[0].cells
    for c in hdr:
        shade_cell(c, fill)
        for p in c.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.bold = True
                run.font.size = Pt(10)

def add_hr(doc):
    p = doc.add_paragraph()
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "B0B0B0")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)

def set_doc_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for name, size in [("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12)]:
        st = doc.styles[name]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True

def add_picture_if_exists(doc, path: Path, width_inches=6.7, caption=None):
    if path.exists():
        doc.add_picture(str(path), width=Inches(width_inches))
        if caption:
            cap = doc.add_paragraph(caption)
            if cap.runs:
                cap.runs[0].italic = True
                cap.runs[0].font.size = Pt(9)

def list_bullets(doc, items):
    for it in items:
        p = doc.add_paragraph(str(it), style="List Bullet")
        p.paragraph_format.space_after = Pt(0)

def add_table(doc, df, title, max_rows=None, col_formats=None):
    doc.add_heading(title, level=2)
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
            val = row[col]
            if col_formats and col in col_formats:
                txt = col_formats[col](val)
            else:
                if isinstance(val, (int, float)) and not pd.isna(val):
                    txt = f"{float(val):.1f}"
                else:
                    txt = fmt_value(val)
            cells[j].text = txt
            for p in cells[j].paragraphs:
                if isinstance(val, (int, float)) and not pd.isna(val):
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

def load_optional(path: Path):
    return pd.read_csv(path) if path.exists() else None

def main():
    hoy = dt.date.today().strftime("%Y-%m-%d")

    ranking_filtrado = pd.read_csv(TABLAS_DIR / "resumen_comuna_filtrado.csv")
    ranking_filtrado[COL_COMUNA] = ranking_filtrado[COL_COMUNA].astype(str).str.strip()

    top5 = pd.read_csv(TABLAS_DIR / "top5_priorizadas.csv")
    top5[COL_COMUNA] = top5[COL_COMUNA].astype(str).str.strip()

    insuf = load_optional(TABLAS_DIR / "comunas_n_insuficiente.csv")
    distrito99 = load_optional(TABLAS_DIR / "distrito_total_99.csv")

    hallazgos_path = TABLAS_DIR / "hallazgos_transversales.txt"
    hallazgos_lines = hallazgos_path.read_text(encoding="utf-8").splitlines() if hallazgos_path.exists() else []

    limit_path = TABLAS_DIR / "limitaciones_metodologicas.txt"
    limit_lines = limit_path.read_text(encoding="utf-8").splitlines() if limit_path.exists() else []

    rank_alertas = load_optional(TABLAS_DIR / "rank_dim_peor_alertas.csv")
    rank_prep = load_optional(TABLAS_DIR / "rank_dim_peor_preparacion.csv")
    rank_cap = load_optional(TABLAS_DIR / "rank_dim_menor_capacidad.csv")

    cuad_bp = load_optional(TABLAS_DIR / "cuadrantes_brecha_presion.csv")
    marco_logico = load_optional(TABLAS_DIR / "marco_logico_top5.csv")

    top_barrio = load_optional(TABLAS_DIR / "top_barrio_por_comuna.csv")
    top_sector = load_optional(TABLAS_DIR / "top_sector_por_comuna.csv")
    temas = load_optional(TABLAS_DIR / "temas_por_comuna.csv")

    doc = Document()
    set_doc_styles(doc)

    title = doc.add_paragraph("DAGRD Medellín")
    title.runs[0].bold = True
    title.runs[0].font.size = Pt(20)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    sub = doc.add_paragraph("Informe de priorización social\nEncuestas de percepción – Gestión del Riesgo de Desastres")
    for run in sub.runs:
        run.font.size = Pt(14)
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

    datep = doc.add_paragraph(f"Fecha de generación: {hoy}")
    datep.runs[0].italic = True
    datep.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_page_break()

    doc.add_heading("1. Resumen ejecutivo", level=1)
    doc.add_paragraph(
        f"Este informe prioriza comunas con base en una brecha (0–100) donde ALTO = PEOR. "
        f"El ranking oficial incluye solo comunas con N ≥ {MIN_N_PRIORIZACION_COMUNA}."
    )
    doc.add_paragraph("Top 5 comunas priorizadas:")
    list_bullets(doc, [pretty_territorio(x) for x in top5[COL_COMUNA].tolist()])

    if distrito99 is not None and len(distrito99):
        try:
            doc.add_paragraph(f"Referencia: Distrito (Total, 99) brecha={float(distrito99['brecha'].iloc[0]):.1f}. No entra al ranking.")
        except Exception:
            doc.add_paragraph("Referencia: Distrito (Total, 99). No entra al ranking.")

    if hallazgos_lines:
        doc.add_paragraph("Hallazgos transversales (automáticos):")
        list_bullets(doc, hallazgos_lines)

    doc.add_paragraph("Este informe constituye línea base para medición comparativa futura por comuna y por dimensión.")
    add_hr(doc)

    doc.add_heading("2. Metodología (cómo se calculó)", level=1)
    doc.add_paragraph("Dimensiones 0–100 (ALTO = MEJOR). Brecha 0–100 (ALTO = PEOR).")
    doc.add_paragraph("Brecha = 100 - fortaleza ponderada.")
    doc.add_paragraph(
        f"Pesos: Capacidad={PESOS['capacidad_grd']:.2f}, Preparación={PESOS['preparacion_tejido']:.2f}, "
        f"Alertas={PESOS['alertas_comunicacion']:.2f}, Presión={PESOS['presion_percibida']:.2f}."
    )
    doc.add_paragraph(f"Focos internos solo si cumplen N mínimo: barrio N≥{MIN_N_BARRIO}, sector N≥{MIN_N_SECTOR}.")
    doc.add_page_break()

    doc.add_heading("3. Resultados generales", level=1)
    add_picture_if_exists(
        doc,
        FIGURAS_DIR / "ranking_top10_brecha.png",
        width_inches=6.8,
        caption="Figura 1. Top 10 comunas por brecha (alto = peor).",
    )

    add_table(
        doc,
        ranking_filtrado[
            [COL_COMUNA, "n", "brecha", "nivel_prioridad", "capacidad", "estado_capacidad",
             "preparacion", "estado_preparacion", "alertas", "estado_alertas", "rank_prioridad"]
        ],
        "Tabla 1. Ranking oficial (solo N suficiente) + estados",
        col_formats={
            "n": lambda x: fmt_value(x, 0),
            "brecha": lambda x: fmt_value(x, 1),
            "capacidad": lambda x: fmt_value(x, 1),
            "preparacion": lambda x: fmt_value(x, 1),
            "alertas": lambda x: fmt_value(x, 1),
            "rank_prioridad": lambda x: fmt_value(x, 0),
        },
    )

    if rank_alertas is not None and len(rank_alertas):
        add_table(doc, rank_alertas, "Tabla 2. Top 5 comunas con peores Alertas/Comunicación (menor puntaje)", max_rows=5)
    if rank_prep is not None and len(rank_prep):
        add_table(doc, rank_prep, "Tabla 3. Top 5 comunas con peor Preparación/Tejido (menor puntaje)", max_rows=5)
    if rank_cap is not None and len(rank_cap):
        add_table(doc, rank_cap, "Tabla 4. Top 5 comunas con menor Capacidad GRD (menor puntaje)", max_rows=5)

    doc.add_heading("3.4 Modelo de priorización en dos ejes", level=2)
    add_picture_if_exists(
        doc,
        FIGURAS_DIR / "scatter_brecha_vs_presion.png",
        width_inches=6.8,
        caption=f"Figura 2. Dispersión Brecha vs Presión. Umbrales: brecha≥{UMBRAL_BRECHA_ALTA}, presión≥{UMBRAL_PRESION_ALTA}.",
    )
    if cuad_bp is not None and len(cuad_bp):
        add_table(doc, cuad_bp[[COL_COMUNA, "n", "brecha", "presion", "cuadrante"]], "Tabla 5. Clasificación por cuadrantes (Brecha vs Presión)")

    if insuf is not None and len(insuf):
        doc.add_heading(f"3.5 Comunas con información insuficiente (N < {MIN_N_PRIORIZACION_COMUNA})", level=2)
        add_table(
            doc,
            insuf[[COL_COMUNA, "n", "brecha", "capacidad", "preparacion", "alertas", "presion"]],
            "Tabla 6. Indicadores disponibles (interpretar con cautela)",
            col_formats={
                "n": lambda x: fmt_value(x, 0),
                "brecha": lambda x: fmt_value(x, 1),
                "capacidad": lambda x: fmt_value(x, 1),
                "preparacion": lambda x: fmt_value(x, 1),
                "alertas": lambda x: fmt_value(x, 1),
                "presion": lambda x: fmt_value(x, 1),
            },
        )

    doc.add_page_break()

    doc.add_heading("4. Fichas por comuna priorizada (Top 5)", level=1)

    for _, row in top5.iterrows():
        comuna = str(row[COL_COMUNA]).strip()
        comuna_lbl = pretty_territorio(comuna)
        doc.add_heading(comuna_lbl, level=2)

        list_bullets(doc, [
            f"N encuestas: {fmt_value(row.get('n'), 0)}",
            f"Brecha: {fmt_value(row.get('brecha'), 1)} (ALTO=PEOR) → Prioridad: {fmt_value(row.get('nivel_prioridad'))}",
            f"Capacidad: {fmt_value(row.get('capacidad'), 1)} /100 → {fmt_value(row.get('estado_capacidad'))}",
            f"Preparación: {fmt_value(row.get('preparacion'), 1)} /100 → {fmt_value(row.get('estado_preparacion'))}",
            f"Alertas: {fmt_value(row.get('alertas'), 1)} /100 → {fmt_value(row.get('estado_alertas'))}",
            f"Presión: {fmt_value(row.get('presion'), 1)} /100",
        ])

        add_picture_if_exists(doc, FIGURAS_DIR / f"dimensiones_comuna_{comuna}.png", caption="Figura. Dimensiones (ALTO=MEJOR).")
        add_picture_if_exists(doc, FIGURAS_DIR / f"factores_top_{comuna}.png", caption="Figura. Top factores (menciones).")
        add_picture_if_exists(doc, FIGURAS_DIR / f"medios_top_{comuna}.png", caption="Figura. Top medios de comunicación (menciones).")

        if marco_logico is not None and len(marco_logico):
            ml = marco_logico[marco_logico[COL_COMUNA].astype(str).str.strip() == comuna]
            if len(ml):
                add_table(doc, ml[["dimension_critica", "accion_sugerida", "indicador_seguimiento"]], "Marco lógico de intervención (auto)", max_rows=10)

        if temas is not None and len(temas):
            gt = temas[temas[COL_COMUNA].astype(str).str.strip() == comuna].sort_values("menciones", ascending=False).head(3)
            if len(gt):
                doc.add_paragraph("Texto libre (Top 3 temas):")
                items = []
                for t in gt.itertuples(index=False):
                    items.append(f"{fmt_value(getattr(t, 'temas_texto'))} ({float(getattr(t, 'pct')):.1f}%)")
                list_bullets(doc, items)

        if top_barrio is not None and len(top_barrio):
            gtb = top_barrio[top_barrio[COL_COMUNA].astype(str).str.strip() == comuna].sort_values("rank_in_comuna").head(5)
            if len(gtb):
                doc.add_paragraph("Focos internos (Top 5 barrios/veredas; solo si N mínimo se cumple):")
                items = []
                for t in gtb.itertuples(index=False):
                    items.append(f"{fmt_value(getattr(t, 'barrio_vereda'))} (N={int(getattr(t, 'n'))}, brecha={float(getattr(t, 'brecha')):.1f})")
                list_bullets(doc, items)

        if top_sector is not None and len(top_sector):
            gts = top_sector[top_sector[COL_COMUNA].astype(str).str.strip() == comuna].sort_values("rank_in_comuna").head(5)
            if len(gts):
                doc.add_paragraph("Focos internos (Top 5 sectores; solo si N mínimo se cumple):")
                items = []
                for t in gts.itertuples(index=False):
                    items.append(f"{fmt_value(getattr(t, 'sector'))} (N={int(getattr(t, 'n'))}, brecha={float(getattr(t, 'brecha')):.1f})")
                list_bullets(doc, items)

        doc.add_page_break()

    doc.add_heading("5. Limitaciones metodológicas", level=1)
    if limit_lines:
        list_bullets(doc, limit_lines)

    INFORME_DIR.mkdir(parents=True, exist_ok=True)
    docx_path = INFORME_DIR / "informe_priorizacion.docx"
    pdf_path = INFORME_DIR / "informe_priorizacion.pdf"
    doc.save(docx_path)
    convert(str(docx_path), str(pdf_path))

    print(f"OK: {docx_path}")
    print(f"OK: {pdf_path}")

if __name__ == "__main__":
    main()