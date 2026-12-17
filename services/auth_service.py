import sqlite3
from typing import Optional
from database.connection import db_session
from models.schemas import UsuarioCreate


def autenticar_usuario(username: str, password: str) -> Optional[dict]:
    """Valida credenciales y retorna los datos del usuario si son correctas."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, username, rol FROM usuarios WHERE username = ? AND password = ?",
            (username.strip(), password),
        ).fetchone()
        return dict(row) if row else None


def crear_usuario(data: UsuarioCreate) -> dict:
    """Registra un nuevo usuario en el sistema."""
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO usuarios (username, password, rol) VALUES (?, ?, ?)",
                (data.username.strip(), data.password, data.rol),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"El usuario '{data.username}' ya existe.")
        row = conn.execute(
            "SELECT id, username, rol FROM usuarios WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def listar_usuarios() -> list[dict]:
    """Lista todos los usuarios registrados sin exponer contraseñas."""
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, username, rol FROM usuarios ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
