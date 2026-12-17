import sqlite3
from typing import Optional
from database.connection import db_session
from models.schemas import UsuarioCreate
from services.security import hash_password, verify_password


def _row_to_user(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["activo"] = bool(d["activo"])
    return d


def autenticar_usuario(username: str, password: str) -> Optional[dict]:
    """Valida credenciales contra PBKDF2 solo para usuarios activos."""
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, username, password_hash, nombre_completo, rol, activo
            FROM usuarios
            WHERE username = ? AND activo = 1
            """,
            (username.strip(),),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "nombre_completo": row["nombre_completo"],
            "rol": row["rol"],
            "activo": bool(row["activo"]),
        }


def crear_usuario(data: UsuarioCreate) -> dict:
    """Registra un nuevo usuario con contraseña hasheada."""
    with db_session() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO usuarios (username, password_hash, nombre_completo, rol)
                VALUES (?, ?, ?, ?)
                """,
                (
                    data.username.strip(),
                    hash_password(data.password),
                    data.nombre_completo.strip(),
                    data.rol,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"El usuario '{data.username}' ya existe.")
        row = conn.execute(
            "SELECT id, username, nombre_completo, rol, activo FROM usuarios WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return _row_to_user(row)


def listar_usuarios() -> list[dict]:
    """Lista los usuarios registrados sin exponer hashes."""
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, username, nombre_completo, rol, activo FROM usuarios ORDER BY id"
        ).fetchall()
        return [_row_to_user(r) for r in rows]