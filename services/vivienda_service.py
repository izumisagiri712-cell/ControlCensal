import sqlite3
from typing import Optional
from database.connection import db_session
from models.schemas import (
    CalleCreate,
    CalleUpdate,
    ViviendaCreate,
    ViviendaUpdate,
)


# --- Calles ---
def _row_to_calle(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["activa"] = bool(d["activa"])
    return d


def listar_calles(solo_activas: bool = True) -> list[dict]:
    with db_session() as conn:
        sql = "SELECT id, nombre, activa FROM calles"
        if solo_activas:
            sql += " WHERE activa = 1"
        sql += " ORDER BY nombre"
        return [_row_to_calle(r) for r in conn.execute(sql).fetchall()]


def crear_calle(data: CalleCreate) -> dict:
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO calles (nombre) VALUES (?)", (data.nombre,)
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"La calle '{data.nombre}' ya está registrada.")
        row = conn.execute(
            "SELECT id, nombre, activa FROM calles WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return _row_to_calle(row)


def actualizar_calle(calle_id: int, data: CalleUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        with db_session() as conn:
            row = conn.execute(
                "SELECT id, nombre, activa FROM calles WHERE id = ?", (calle_id,)
            ).fetchone()
            return _row_to_calle(row) if row else None

    if "nombre" in updates and updates["nombre"] is not None:
        updates["nombre"] = updates["nombre"].strip()
    if "activa" in updates and updates["activa"] is not None:
        updates["activa"] = int(updates["activa"])

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [calle_id]
    with db_session() as conn:
        try:
            cur = conn.execute(
                f"UPDATE calles SET {set_clause} WHERE id = ?", values
            )
        except sqlite3.IntegrityError:
            raise ValueError("Ya existe otra calle con ese nombre.")
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT id, nombre, activa FROM calles WHERE id = ?", (calle_id,)
        ).fetchone()
        return _row_to_calle(row)


def eliminar_calle(calle_id: int) -> bool:
    with db_session() as conn:
        try:
            cur = conn.execute("DELETE FROM calles WHERE id = ?", (calle_id,))
            return cur.rowcount > 0
        except sqlite3.IntegrityError:
            raise ValueError(
                "No se puede eliminar la calle porque tiene viviendas registradas."
            )


# --- Viviendas ---
def _hidratar_viviendas(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict]:
    if not rows:
        return []

    ids = [r["id"] for r in rows]
    placeholders = ",".join("?" for _ in ids)

    bombonas_map: dict[int, list[dict]] = {vid: [] for vid in ids}
    for b in conn.execute(
        f"""
        SELECT vivienda_id, tipo_bombona, cantidad
        FROM vivienda_bombonas
        WHERE vivienda_id IN ({placeholders})
        ORDER BY tipo_bombona
        """,
        ids,
    ).fetchall():
        bombonas_map[b["vivienda_id"]].append(
            {"tipo_bombona": b["tipo_bombona"], "cantidad": b["cantidad"]}
        )

    conteos_map: dict[int, tuple[int, int]] = {}
    for c in conn.execute(
        f"""
        SELECT
            f.vivienda_id,
            COUNT(DISTINCT CASE WHEN f.activa = 1 THEN f.id END) AS total_familias,
            COUNT(DISTINCT CASE WHEN f.activa = 1 AND h.activo = 1 THEN h.id END) AS total_habitantes
        FROM familias f
        LEFT JOIN habitantes h ON h.familia_id = f.id
        WHERE f.vivienda_id IN ({placeholders})
        GROUP BY f.vivienda_id
        """,
        ids,
    ).fetchall():
        conteos_map[c["vivienda_id"]] = (c["total_familias"], c["total_habitantes"])

    resultado = []
    for row in rows:
        d = dict(row)
        for field in (
            "corpoelec_contrato",
            "corpoelec_medidor",
            "hidrofalcon_contrato",
            "hidrofalcon_medidor",
        ):
            d[field] = bool(d[field])
        d["bombonas"] = bombonas_map.get(d["id"], [])
        fam_count, hab_count = conteos_map.get(d["id"], (0, 0))
        d["total_familias"] = fam_count
        d["total_habitantes"] = hab_count
        resultado.append(d)
    return resultado


def _obtener_vivienda_conn(
    conn: sqlite3.Connection, vivienda_id: int
) -> Optional[dict]:
    row = conn.execute(
        """
        SELECT v.*, c.nombre AS calle_nombre
        FROM viviendas v
        JOIN calles c ON c.id = v.calle_id
        WHERE v.id = ?
        """,
        (vivienda_id,),
    ).fetchone()
    if not row:
        return None
    return _hidratar_viviendas(conn, [row])[0]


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
        return _hidratar_viviendas(conn, rows)


def obtener_vivienda(vivienda_id: int) -> Optional[dict]:
    with db_session() as conn:
        return _obtener_vivienda_conn(conn, vivienda_id)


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
                    agua_cantidad_tanques, agua_litros_total, observaciones
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.calle_id,
                    data.numero_casa.strip(),
                    data.estado_inmueble,
                    data.documentos_casa.strip(),
                    int(data.corpoelec_contrato),
                    int(data.corpoelec_medidor),
                    int(data.hidrofalcon_contrato),
                    int(data.hidrofalcon_medidor),
                    data.agua_cantidad_tanques,
                    data.agua_litros_total,
                    data.observaciones.strip(),
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError(
                f"Ya existe la casa/parcela '{data.numero_casa}' en esa calle."
            )

        vivienda_id = cur.lastrowid
        if data.bombonas:
            conn.executemany(
                """
                INSERT INTO vivienda_bombonas (vivienda_id, tipo_bombona, cantidad)
                VALUES (?, ?, ?)
                """,
                [(vivienda_id, b.tipo_bombona, b.cantidad) for b in data.bombonas],
            )
        return _obtener_vivienda_conn(conn, vivienda_id)  # type: ignore[return-value]


def actualizar_vivienda(vivienda_id: int, data: ViviendaUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    bombonas = updates.pop("bombonas", None)

    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM viviendas WHERE id = ?", (vivienda_id,)
        ).fetchone():
            return None

        if updates:
            for bool_field in (
                "corpoelec_contrato",
                "corpoelec_medidor",
                "hidrofalcon_contrato",
                "hidrofalcon_medidor",
            ):
                if bool_field in updates and updates[bool_field] is not None:
                    updates[bool_field] = int(updates[bool_field])

            for str_field in ("numero_casa", "documentos_casa", "observaciones"):
                if str_field in updates and updates[str_field] is not None:
                    updates[str_field] = updates[str_field].strip()

            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            values = list(updates.values()) + [vivienda_id]
            try:
                conn.execute(
                    f"""
                    UPDATE viviendas
                    SET {set_clause}, updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    values,
                )
            except sqlite3.IntegrityError:
                raise ValueError(
                    "Conflicto al actualizar: la calle no existe o el número de casa ya está ocupado."
                )

        if bombonas is not None:
            conn.execute(
                "DELETE FROM vivienda_bombonas WHERE vivienda_id = ?", (vivienda_id,)
            )
            if bombonas:
                conn.executemany(
                    """
                    INSERT INTO vivienda_bombonas (vivienda_id, tipo_bombona, cantidad)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (vivienda_id, b["tipo_bombona"], b["cantidad"])
                        for b in bombonas
                    ],
                )

        return _obtener_vivienda_conn(conn, vivienda_id)


def eliminar_vivienda(vivienda_id: int) -> bool:
    with db_session() as conn:
        try:
            cur = conn.execute("DELETE FROM viviendas WHERE id = ?", (vivienda_id,))
            return cur.rowcount > 0
        except sqlite3.IntegrityError:
            raise ValueError(
                "No se puede eliminar la vivienda porque tiene núcleos familiares registrados."
            )