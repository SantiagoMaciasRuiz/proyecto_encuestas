from pathlib import Path
from src.utils_semaforo import SemaforoPalette

PROJECT_ROOT = Path(r"C:/Users/santi/OneDrive/Escritorio/Chamba/Documentos/Comunales/proyecto_encuestas")

DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
TABLAS_DIR = OUTPUT_DIR / "tablas"
FIGURAS_DIR = OUTPUT_DIR / "figuras"
INFORME_DIR = OUTPUT_DIR / "informe"

for p in [OUTPUT_DIR, TABLAS_DIR, FIGURAS_DIR, INFORME_DIR]:
    p.mkdir(parents=True, exist_ok=True)

EXCEL_PATH = DATA_DIR / "encuestas.xlsx"
SHEET_NAME = "Datos"

MIN_N_PRIORIZACION_COMUNA = 20
MIN_N_BARRIO = 30
MIN_N_SECTOR = 30

# Pesos (fortaleza total)
PESOS = {
    "capacidad_grd": 0.30,
    "preparacion_tejido": 0.30,
    "alertas_comunicacion": 0.25,
    "presion_percibida": 0.15,
}

# Paleta semáforo (hex) + gris para Sin dato
PALETA_SEMAFORO = SemaforoPalette(
    rojo="C00000",
    amarillo="FFC000",
    verde="00B050",
    gris="D9D9D9",
)

# Rangos (fijos según tu requerimiento)
RANGO_ROJO = (0, 39)
RANGO_AMARILLO = (40, 69)
RANGO_VERDE = (70, 100)

# Cuadrantes (umbral configurable)
UMBRAL_BRECHA_ALTA = 70
UMBRAL_PRESION_ALTA = 50
UMBRAL_N_SUFFICIENTE = 30