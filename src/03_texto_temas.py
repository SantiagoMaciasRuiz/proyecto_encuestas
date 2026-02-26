import re
import pandas as pd
from unidecode import unidecode

from src.config import TABLAS_DIR

def clean_text(x):
    if pd.isna(x):
        return ""
    s = unidecode(str(x).lower())
    s = re.sub(r"\s+", " ", s).strip()
    return s

TEMAS = {
    "capacitacion": [r"capacit", r"taller", r"charla", r"simulacr", r"pedagog", r"sensibil"],
    "infraestructura": [r"muro", r"obra", r"canal", r"drenaje", r"alcantar", r"talud", r"estabiliz", r"quebrada", r"inunda", r"reforest"],
    "comunicacion": [r"comunic", r"difus", r"redes", r"whatsapp", r"radio", r"tv", r"alerta", r"sirena", r"monitore"],
    "participacion": [r"jac", r"lider", r"organiza", r"comite", r"mesa", r"particip", r"comunidad", r"brigad"],
}

def tag_temas(text):
    t = clean_text(text)
    if not t:
        return []
    found = []
    for tema, patterns in TEMAS.items():
        for p in patterns:
            if re.search(p, t):
                found.append(tema)
                break
    return found

def main():
    df = pd.read_parquet(TABLAS_DIR / "datos_con_scores.parquet")

    col_comuna = "comuna_corregimiento"
    col_sug = "que_sugerencias_tiene_para_mejorar_la_gestion_del_riesgo_de_desastres_en_su_comunidad"
    col_acc = "que_acciones_cree_que_deberian_tomar_las_autoridades_y_la_comunidad_para_mejorar_la_preparacion_ante_desastres"
    col_apoyo = "especifique_el_tipo_de_apoyo"

    for c in [col_sug, col_acc, col_apoyo]:
        if c not in df.columns:
            df[c] = ""

    df["temas_texto"] = (
        df[col_sug].fillna("") + " " + df[col_acc].fillna("") + " " + df[col_apoyo].fillna("")
    ).apply(tag_temas)

    temas = df[[col_comuna, "temas_texto"]].explode("temas_texto")
    temas = temas.dropna(subset=["temas_texto"])
    resumen = temas.groupby([col_comuna, "temas_texto"]).size().reset_index(name="menciones")

    tot = resumen.groupby(col_comuna)["menciones"].transform("sum")
    resumen["pct"] = resumen["menciones"] / tot * 100
    resumen = resumen.sort_values([col_comuna, "menciones"], ascending=[True, False])

    out = TABLAS_DIR / "temas_por_comuna.csv"
    resumen.to_csv(out, index=False)
    print(f"OK: {out}")

if __name__ == "__main__":
    main()