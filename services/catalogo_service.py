import sqlite3
from database.connection import db_session
from models.schemas import (
    CentroVotacionCreate,
    ConfigComunidadUpdate,
    MisionCreate,
)


# --- Centros de Votación ---
def listar_centros_votacion() -> list[dict]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, nombre FROM centros_votacion ORDER BY nombre"
        ).fetchall()
        return [dict(r) for r in rows]


def crear_centro_votacion(data: CentroVotacionCreate) -> dict:
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO centros_votacion (nombre) VALUES (?)", (data.nombre,)
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"El centro de votación '{data.nombre}' ya existe.")
        row = conn.execute(
            "SELECT id, nombre FROM centros_votacion WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def eliminar_centro_votacion(cv_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM centros_votacion WHERE id = ?", (cv_id,))
        return cur.rowcount > 0


# --- Misiones / Pensiones ---
def listar_misiones() -> list[dict]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, nombre, tipo FROM misiones ORDER BY tipo, nombre"
        ).fetchall()
        return [dict(r) for r in rows]


def crear_mision(data: MisionCreate) -> dict:
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO misiones (nombre, tipo) VALUES (?, ?)",
                (data.nombre, data.tipo),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"La misión/pensión '{data.nombre}' ya existe.")
        row = conn.execute(
            "SELECT id, nombre, tipo FROM misiones WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def eliminar_mision(mision_id: int) -> bool:
    with db_session() as conn:
        try:
            cur = conn.execute("DELETE FROM misiones WHERE id = ?", (mision_id,))
            return cur.rowcount > 0
        except sqlite3.IntegrityError:
            raise ValueError(
                "No se puede eliminar la misión porque tiene habitantes asignados."
            )


# --- Configuración del Consejo Comunal ---
def obtener_config_comunidad() -> dict:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT nombre_consejo, rif, sector, parroquia, municipio, estado
            FROM config_comunidad
            WHERE id = 1
            """
        ).fetchone()
        return dict(row) if row else {
            "nombre_consejo": "Consejo Comunal (Por configurar)",
            "rif": "",
            "sector": "",
            "parroquia": "",
            "municipio": "",
            "estado": "Falcón",
        }


def actualizar_config_comunidad(data: ConfigComunidadUpdate) -> dict:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        return obtener_config_comunidad()

    updates = {k: v.strip() for k, v in updates.items() if v is not None}
    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values())

    with db_session() as conn:
        conn.execute(
            f"""
            UPDATE config_comunidad
            SET {set_clause}, updated_at = datetime('now', 'localtime')
            WHERE id = 1
            """,
            values,
        )
        row = conn.execute(
            """
            SELECT nombre_consejo, rif, sector, parroquia, municipio, estado
            FROM config_comunidad
            WHERE id = 1
            """
        ).fetchone()
        return dict(row)