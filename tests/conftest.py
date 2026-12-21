import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from fastapi.testclient import TestClient

import config
from database import seed as seed_module
from main import app
from services import export_service


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Levanta la API contra una base SQLite temporal limpia para cada prueba."""
    test_db = tmp_path / "test_censo.db"
    monkeypatch.setattr(config, "DB_PATH", test_db)
    monkeypatch.setattr(export_service, "DB_PATH", test_db)
    monkeypatch.setattr(seed_module, "MODO_PRUEBA", False, raising=False)

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_headers(client):
    res = client.post(
        "/auth/login",
        json={
            "username": config.DEFAULT_ADMIN_USER,
            "password": config.DEFAULT_ADMIN_PASS,
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def vocero_headers(client, admin_headers):
    create_res = client.post(
        "/auth/usuarios",
        headers=admin_headers,
        json={
            "username": "vocero_qa",
            "password": "clave_vocero",
            "nombre_completo": "Vocero de Prueba",
            "rol": "vocero",
        },
    )
    assert create_res.status_code in (200, 201), create_res.text

    login_res = client.post(
        "/auth/login",
        json={"username": "vocero_qa", "password": "clave_vocero"},
    )
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}