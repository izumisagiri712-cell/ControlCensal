from pathlib import Path

APP_NAME = "CensoAcosta"
APP_SLOGAN = "Simple, Fácil y Ordenado"
APP_VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "censo_acosta.db"

# Bandera de modo prueba:
# True -> Pobla la BD con datos 100% ficticios al iniciar.
# False -> Crea únicamente el usuario admin y deja las tablas vacías para producción.
MODO_PRUEBA = True

DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASS = "1234"
