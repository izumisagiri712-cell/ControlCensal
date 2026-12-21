import multiprocessing
import os
import socket
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from config import APP_NAME, APP_SLOGAN, APP_VERSION, DATA_DIR, FRONTEND_DIR
from database.seed import seed_database
from routes.api_routes import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed_database()
    yield


app = FastAPI(
    title=APP_NAME,
    description=f"{APP_NAME} — {APP_SLOGAN}",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.include_router(router)
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


def _open_browser_when_ready(host: str, port: int) -> None:
    """Espera a que el puerto responda y abre la app en el navegador predeterminado."""
    url = f"http://{host}:{port}"
    for _ in range(40):
        try:
            with socket.create_connection((host, port), timeout=0.25):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.25)


def run_server() -> None:
    host = os.environ.get("CENSO_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("CENSO_PORT", "8000"))
    is_frozen = getattr(sys, "frozen", False)

    if is_frozen:
        print("=" * 56)
        print(f"  {APP_NAME} v{APP_VERSION} — {APP_SLOGAN}")
        print(f"  Direccion local : http://{host}:{port}")
        print(f"  Carpeta de datos: {DATA_DIR}")
        print("  No cierres esta ventana mientras uses el sistema.")
        print("  Presiona Ctrl + C para detener el servidor.")
        print("=" * 56)
        threading.Thread(
            target=_open_browser_when_ready, args=(host, port), daemon=True
        ).start()
        uvicorn.run(app, host=host, port=port, reload=False, log_level="warning")
    else:
        uvicorn.run("main:app", host=host, port=port, reload=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    run_server()