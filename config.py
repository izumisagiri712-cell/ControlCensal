import os
import secrets
import sys
from pathlib import Path

APP_NAME = "CensoAcosta"
APP_SLOGAN = "Simple, Fácil y Ordenado"
APP_VERSION = "1.0.0"

# Soporta ejecución normal en Python y empaquetado futuro con PyInstaller (sys.frozen)
if getattr(sys, "frozen", False):
    BASE_DIR = Path(getattr(sys, "_MEIPASS"))
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
    DATA_DIR = BASE_DIR


def _load_env_file(env_path: Path) -> None:
    """Carga variables simples KEY=VALUE desde .env sin dependencias externas."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)


def _get_or_create_secret_key() -> str:
    env_key = os.environ.get("CENSO_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    key_file = DATA_DIR / ".secret_key"
    if key_file.is_file():
        saved = key_file.read_text(encoding="utf-8").strip()
        if len(saved) >= 32:
            return saved
    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    return generated


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "si", "sí", "on")


_load_env_file(DATA_DIR / ".env")

DB_PATH = DATA_DIR / "censo_acosta.db"
FRONTEND_DIR = BASE_DIR / "frontend"

# True -> Pobla la BD con datos ficticios si no hay calles.
# False -> Crea únicamente el usuario admin y catálogos base para producción.
MODO_PRUEBA = _env_bool("CENSO_MODO_PRUEBA", True)

DEFAULT_ADMIN_USER = os.environ.get("CENSO_ADMIN_USER", "admin").strip() or "admin"
DEFAULT_ADMIN_PASS = os.environ.get("CENSO_ADMIN_PASS", "1234")

TOKEN_EXPIRE_HOURS = max(1, int(os.environ.get("CENSO_TOKEN_HOURS", "12")))
SECRET_KEY = _get_or_create_secret_key()