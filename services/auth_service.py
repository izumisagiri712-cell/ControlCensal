import sqlite3
from typing import Optional
from database.connection import db_session
from models.schemas import UsuarioCreate, UsuarioUpdate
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


def actualizar_usuario(
    user_id: int, data: UsuarioUpdate, actor_id: int
) -> Optional[dict]:
    """Actualiza nombre, rol o estado activo con candados de protección para el admin."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, username, nombre_completo, rol, activo FROM usuarios WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None

        actual = _row_to_user(row)
        nuevo_nombre = (
            data.nombre_completo.strip()
            if data.nombre_completo is not None
            else actual["nombre_completo"]
        )
        nuevo_rol = data.rol if data.rol is not None else actual["rol"]
        nuevo_activo = data.activo if data.activo is not None else actual["activo"]

        if user_id == actor_id and not nuevo_activo:
            raise ValueError("No puedes desactivar tu propia cuenta.")

        if user_id == actor_id and actual["rol"] == "admin" and nuevo_rol != "admin":
            raise ValueError("No puedes quitarte el rol de administrador a ti mismo.")

        pierde_admin = actual["rol"] == "admin" and actual["activo"] and (
            nuevo_rol != "admin" or not nuevo_activo
        )
        if pierde_admin:
            otros_admins = conn.execute(
                "SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1 AND id != ?",
                (user_id,),
            ).fetchone()[0]
            if otros_admins == 0:
                raise ValueError(
                    "Debe permanecer al menos un administrador activo en el sistema."
                )

        conn.execute(
            """
            UPDATE usuarios
            SET nombre_completo = ?, rol = ?, activo = ?
            WHERE id = ?
            """,
            (nuevo_nombre, nuevo_rol, 1 if nuevo_activo else 0, user_id),
        )
        updated = conn.execute(
            "SELECT id, username, nombre_completo, rol, activo FROM usuarios WHERE id = ?",
            (user_id,),
        ).fetchone()
        return _row_to_user(updated)


def cambiar_password_propia(
    user_id: int, password_actual: str, password_nueva: str
) -> None:
    """Permite a cualquier usuario autenticado cambiar su propia contraseña."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT password_hash FROM usuarios WHERE id = ? AND activo = 1",
            (user_id,),
        ).fetchone()
        if not row:
            raise ValueError("Usuario no encontrado o inactivo.")
        if not verify_password(password_actual, row["password_hash"]):
            raise ValueError("La contraseña actual es incorrecta.")
        conn.execute(
            "UPDATE usuarios SET password_hash = ? WHERE id = ?",
            (hash_password(password_nueva), user_id),
        )


def resetear_password(user_id: int, password_nueva: str) -> bool:
    """Permite al admin asignar una nueva contraseña a cualquier usuario."""
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE usuarios SET password_hash = ? WHERE id = ?",
            (hash_password(password_nueva), user_id),
        )
        return cur.rowcount > 0