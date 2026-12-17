import sqlite3
from typing import Optional
from database.connection import db_session
from models.schemas import CalleCreate, ViviendaCreate, ViviendaUpdate


# --- Calles ---
def listar_calles() -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT id, nombre FROM calles ORDER BY nombre").fetchall()
        return [dict(r) for r in rows]


def crear_calle(data: CalleCreate) -> dict:
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO calles (nombre) VALUES (?)", (data.nombre,)
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"La calle '{data.nombre}' ya está registrada.")
        row = conn.execute(
            "SELECT id, nombre FROM calles WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def eliminar_calle(calle_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM calles WHERE id = ?", (calle_id,))
        return cur.rowcount > 0


# --- Viviendas ---
def _row_to_vivienda(row: sqlite3.Row) -> dict:
    d = dict(row)
    for field in (
        "corpoelec_contrato",
        "corpoelec_medidor",
        "hidrofalcon_contrato",
        "hidrofalcon_medidor",
    ):
        d[field] = bool(d[field])
    return d


def listar_viviendas(calle_id: Optional[int] = None) -> list[dict]:
    with db_session() as conn:
        sql = """
            SELECT v.*, c.nombre AS calle_nombre
            FROM viviendas v
            JOIN calles c ON c.id = v.calle_id
        """
        params: list = []
        if calle_id is not None:
            sql += " WHERE v.calle_id = ?"
            params.append(calle_id)
        sql += " ORDER BY c.nombre, CAST(v.numero_casa AS INTEGER), v.numero_casa"
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_vivienda(r) for r in rows]


def obtener_vivienda(vivienda_id: int) -> Optional[dict]:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT v.*, c.nombre AS calle_nombre
            FROM viviendas v
            JOIN calles c ON c.id = v.calle_id
            WHERE v.id = ?
            """,
            (vivienda_id,),
        ).fetchone()
        return _row_to_vivienda(row) if row else None


def crear_vivienda(data: ViviendaCreate) -> dict:
    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM calles WHERE id = ?", (data.calle_id,)
        ).fetchone():
            raise ValueError("La calle especificada no existe.")
        try:
            cur = conn.execute(
                """
                INSERT INTO viviendas (
                    calle_id, numero_casa, estado_inmueble, documentos_casa,
                    corpoelec_contrato, corpoelec_medidor,
                    hidrofalcon_contrato, hidrofalcon_medidor,
                    gas_tipo_bombona, gas_cantidad,
                    agua_cantidad_tanques, agua_litros_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.calle_id,
                    data.numero_casa.strip(),
                    data.estado_inmueble,
                    data.documentos_casa,
                    int(data.corpoelec_contrato),
                    int(data.corpoelec_medidor),
                    int(data.hidrofalcon_contrato),
                    int(data.hidrofalcon_medidor),
                    data.gas_tipo_bombona,
                    data.gas_cantidad,
                    data.agua_cantidad_tanques,
                    data.agua_litros_total,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError(
                f"Ya existe la casa/parcela '{data.numero_casa}' en esa calle."
            )
        return obtener_vivienda(cur.lastrowid)  # type: ignore[return-value]


def actualizar_vivienda(vivienda_id: int, data: ViviendaUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        return obtener_vivienda(vivienda_id)

    for bool_field in (
        "corpoelec_contrato",
        "corpoelec_medidor",
        "hidrofalcon_contrato",
        "hidrofalcon_medidor",
    ):
        if bool_field in updates and updates[bool_field] is not None:
            updates[bool_field] = int(updates[bool_field])

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [vivienda_id]

    with db_session() as conn:
        cur = conn.execute(
            f"UPDATE viviendas SET {set_clause} WHERE id = ?", values
        )
        if cur.rowcount == 0:
            return None
    return obtener_vivienda(vivienda_id)


def eliminar_vivienda(vivienda_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM viviendas WHERE id = ?", (vivienda_id,))
        return cur.rowcount > 0
