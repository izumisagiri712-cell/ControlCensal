import re
import sqlite3
from datetime import date
from typing import Optional
from database.connection import db_session
from models.schemas import (
    FamiliaCreate,
    FamiliaUpdate,
    HabitanteCreate,
    HabitanteUpdate,
)


def calcular_edad(fecha_nacimiento: str | date) -> int:
    """Calcula la edad exacta en años cumplidos a partir de la fecha de nacimiento."""
    nac = (
        date.fromisoformat(fecha_nacimiento)
        if isinstance(fecha_nacimiento, str)
        else fecha_nacimiento
    )
    hoy = date.today()
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


def _interpretar_error_habitante(exc: sqlite3.IntegrityError) -> ValueError:
    msg = str(exc).lower()
    if (
        "uq_jefe_activo_familia" in msg
        or "es_jefe_familia" in msg
        or "habitantes.familia_id" in msg
    ):
        return ValueError("Ya existe un Jefe de Familia activo en este núcleo familiar.")
    if "uq_habitante_cedula" in msg or "cedula" in msg:
        return ValueError("La cédula proporcionada ya está registrada en otro habitante.")
    if "foreign key" in msg:
        return ValueError(
            "Referencia inválida: verifica que la familia, centro de votación y misiones existan."
        )
    return ValueError(f"Error de integridad en los datos del habitante: {exc}")


# --- Familias ---
def _row_to_familia(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["activa"] = bool(d["activa"])
    return d


def listar_familias(
    vivienda_id: Optional[int] = None, solo_activas: bool = True
) -> list[dict]:
    with db_session() as conn:
        sql = """
            SELECT
                f.id, f.vivienda_id, f.nombre_nucleo, f.observaciones, f.activa,
                COUNT(CASE WHEN h.activo = 1 THEN 1 END) AS total_habitantes
            FROM familias f
            LEFT JOIN habitantes h ON h.familia_id = f.id
            WHERE 1=1
        """
        params: list = []
        if vivienda_id is not None:
            sql += " AND f.vivienda_id = ?"
            params.append(vivienda_id)
        if solo_activas:
            sql += " AND f.activa = 1"
        sql += " GROUP BY f.id ORDER BY f.id"
        return [_row_to_familia(r) for r in conn.execute(sql, params).fetchall()]


def crear_familia(data: FamiliaCreate) -> dict:
    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM viviendas WHERE id = ?", (data.vivienda_id,)
        ).fetchone():
            raise ValueError("La vivienda especificada no existe.")
        cur = conn.execute(
            "INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones) VALUES (?, ?, ?)",
            (data.vivienda_id, data.nombre_nucleo.strip(), data.observaciones.strip()),
        )
        row = conn.execute(
            """
            SELECT id, vivienda_id, nombre_nucleo, observaciones, activa, 0 AS total_habitantes
            FROM familias WHERE id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
        return _row_to_familia(row)


def actualizar_familia(familia_id: int, data: FamiliaUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    with db_session() as conn:
        if updates:
            if "nombre_nucleo" in updates and updates["nombre_nucleo"] is not None:
                updates["nombre_nucleo"] = updates["nombre_nucleo"].strip()
            if "activa" in updates and updates["activa"] is not None:
                updates["activa"] = int(updates["activa"])
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            values = list(updates.values()) + [familia_id]
            cur = conn.execute(f"UPDATE familias SET {set_clause} WHERE id = ?", values)
            if cur.rowcount == 0:
                return None

        row = conn.execute(
            """
            SELECT
                f.id, f.vivienda_id, f.nombre_nucleo, f.observaciones, f.activa,
                COUNT(CASE WHEN h.activo = 1 THEN 1 END) AS total_habitantes
            FROM familias f
            LEFT JOIN habitantes h ON h.familia_id = f.id
            WHERE f.id = ?
            GROUP BY f.id
            """,
            (familia_id,),
        ).fetchone()
        return _row_to_familia(row) if row else None


def eliminar_familia(familia_id: int) -> bool:
    with db_session() as conn:
        try:
            cur = conn.execute("DELETE FROM familias WHERE id = ?", (familia_id,))
            return cur.rowcount > 0
        except sqlite3.IntegrityError:
            raise ValueError(
                "No se puede eliminar el núcleo familiar porque tiene habitantes registrados."
            )


# --- Habitantes ---
def _hidratar_habitantes(
    conn: sqlite3.Connection, rows: list[sqlite3.Row]
) -> list[dict]:
    if not rows:
        return []

    ids = [r["id"] for r in rows]
    placeholders = ",".join("?" for _ in ids)

    salud_map: dict[int, list[dict]] = {hid: [] for hid in ids}
    for s in conn.execute(
        f"""
        SELECT id, habitante_id, condicion, tratamiento, es_prioritario
        FROM habitante_salud
        WHERE habitante_id IN ({placeholders})
        ORDER BY es_prioritario DESC, id
        """,
        ids,
    ).fetchall():
        salud_map[s["habitante_id"]].append(
            {
                "id": s["id"],
                "condicion": s["condicion"],
                "tratamiento": s["tratamiento"],
                "es_prioritario": bool(s["es_prioritario"]),
            }
        )

    misiones_map: dict[int, list[dict]] = {hid: [] for hid in ids}
    for m in conn.execute(
        f"""
        SELECT hm.habitante_id, hm.mision_id, m.nombre, m.tipo, hm.observacion
        FROM habitante_misiones hm
        JOIN misiones m ON m.id = hm.mision_id
        WHERE hm.habitante_id IN ({placeholders})
        ORDER BY m.tipo, m.nombre
        """,
        ids,
    ).fetchall():
        misiones_map[m["habitante_id"]].append(
            {
                "mision_id": m["mision_id"],
                "nombre": m["nombre"],
                "tipo": m["tipo"],
                "observacion": m["observacion"],
            }
        )

    resultado = []
    for row in rows:
        d = dict(row)
        d["es_jefe_familia"] = bool(d["es_jefe_familia"])
        d["activo"] = bool(d["activo"])
        d["edad"] = calcular_edad(d["fecha_nacimiento"])
        d["cedula_completa"] = (
            f"{d['nacionalidad']}-{d['cedula']}" if d["cedula"] else None
        )
        d["salud"] = salud_map.get(d["id"], [])
        d["misiones"] = misiones_map.get(d["id"], [])
        d["es_prioritario"] = any(item["es_prioritario"] for item in d["salud"])
        resultado.append(d)
    return resultado


def _obtener_habitante_conn(
    conn: sqlite3.Connection, habitante_id: int
) -> Optional[dict]:
    row = conn.execute(
        """
        SELECT
            h.*,
            f.nombre_nucleo,
            f.vivienda_id,
            v.numero_casa,
            v.calle_id,
            c.nombre AS calle_nombre,
            cv.nombre AS centro_votacion_nombre
        FROM habitantes h
        JOIN familias f ON f.id = h.familia_id
        JOIN viviendas v ON v.id = f.vivienda_id
        JOIN calles c ON c.id = v.calle_id
        LEFT JOIN centros_votacion cv ON cv.id = h.centro_votacion_id
        WHERE h.id = ?
        """,
        (habitante_id,),
    ).fetchone()
    if not row:
        return None
    return _hidratar_habitantes(conn, [row])[0]


def listar_habitantes(
    q: Optional[str] = None,
    calle_id: Optional[int] = None,
    vivienda_id: Optional[int] = None,
    familia_id: Optional[int] = None,
    solo_jefes: bool = False,
    solo_prioritarios: bool = False,
    mision_id: Optional[int] = None,
    incluir_inactivos: bool = False,
) -> list[dict]:
    with db_session() as conn:
        sql = """
            SELECT
                h.*,
                f.nombre_nucleo,
                f.vivienda_id,
                v.numero_casa,
                v.calle_id,
                c.nombre AS calle_nombre,
                cv.nombre AS centro_votacion_nombre
            FROM habitantes h
            JOIN familias f ON f.id = h.familia_id
            JOIN viviendas v ON v.id = f.vivienda_id
            JOIN calles c ON c.id = v.calle_id
            LEFT JOIN centros_votacion cv ON cv.id = h.centro_votacion_id
            WHERE 1=1
        """
        params: list = []

        if not incluir_inactivos:
            sql += " AND h.activo = 1"

        if q and q.strip():
            raw = q.strip()
            like = f"%{raw}%"
            solo_digitos = re.sub(r"[^0-9]", "", raw)
            if solo_digitos:
                sql += (
                    " AND (h.nombres LIKE ? OR h.apellidos LIKE ?"
                    " OR (h.nombres || ' ' || h.apellidos) LIKE ?"
                    " OR h.cedula LIKE ? OR c.nombre LIKE ?)"
                )
                params.extend([like, like, like, f"%{solo_digitos}%", like])
            else:
                sql += (
                    " AND (h.nombres LIKE ? OR h.apellidos LIKE ?"
                    " OR (h.nombres || ' ' || h.apellidos) LIKE ?"
                    " OR c.nombre LIKE ?)"
                )
                params.extend([like, like, like, like])

        if calle_id is not None:
            sql += " AND c.id = ?"
            params.append(calle_id)
        if vivienda_id is not None:
            sql += " AND v.id = ?"
            params.append(vivienda_id)
        if familia_id is not None:
            sql += " AND f.id = ?"
            params.append(familia_id)
        if solo_jefes:
            sql += " AND h.es_jefe_familia = 1"
        if solo_prioritarios:
            sql += """
                AND EXISTS (
                    SELECT 1 FROM habitante_salud hs
                    WHERE hs.habitante_id = h.id AND hs.es_prioritario = 1
                )
            """
        if mision_id is not None:
            sql += """
                AND EXISTS (
                    SELECT 1 FROM habitante_misiones hm
                    WHERE hm.habitante_id = h.id AND hm.mision_id = ?
                )
            """
            params.append(mision_id)

        sql += " ORDER BY c.nombre, CAST(v.numero_casa AS INTEGER), v.numero_casa, f.id, h.es_jefe_familia DESC, h.id"
        rows = conn.execute(sql, params).fetchall()
        return _hidratar_habitantes(conn, rows)


def obtener_habitante(habitante_id: int) -> Optional[dict]:
    with db_session() as conn:
        return _obtener_habitante_conn(conn, habitante_id)


def crear_habitante(data: HabitanteCreate) -> dict:
    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM familias WHERE id = ?", (data.familia_id,)
        ).fetchone():
            raise ValueError("El núcleo familiar especificado no existe.")

        try:
            cur = conn.execute(
                """
                INSERT INTO habitantes (
                    familia_id, es_jefe_familia, nombres, apellidos,
                    nacionalidad, cedula, fecha_nacimiento, sexo, parentesco,
                    telefono, ocupacion, grado_instruccion, institucion_educativa,
                    centro_votacion_id, observacion_electoral
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.familia_id,
                    int(data.es_jefe_familia),
                    data.nombres.strip(),
                    data.apellidos.strip(),
                    data.nacionalidad,
                    data.cedula,
                    data.fecha_nacimiento.isoformat(),
                    data.sexo,
                    data.parentesco.strip(),
                    data.telefono.strip(),
                    data.ocupacion.strip(),
                    data.grado_instruccion.strip(),
                    data.institucion_educativa.strip(),
                    data.centro_votacion_id,
                    data.observacion_electoral.strip(),
                ),
            )
            habitante_id = cur.lastrowid

            if data.salud:
                conn.executemany(
                    """
                    INSERT INTO habitante_salud (habitante_id, condicion, tratamiento, es_prioritario)
                    VALUES (?, ?, ?, ?)
                    """,
                    [
                        (habitante_id, s.condicion, s.tratamiento.strip(), int(s.es_prioritario))
                        for s in data.salud
                    ],
                )

            if data.misiones:
                conn.executemany(
                    """
                    INSERT INTO habitante_misiones (habitante_id, mision_id, observacion)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (habitante_id, m.mision_id, m.observacion.strip())
                        for m in data.misiones
                    ],
                )
        except sqlite3.IntegrityError as exc:
            raise _interpretar_error_habitante(exc)

        return _obtener_habitante_conn(conn, habitante_id)  # type: ignore[return-value]


def actualizar_habitante(
    habitante_id: int, data: HabitanteUpdate
) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    salud = updates.pop("salud", None)
    misiones = updates.pop("misiones", None)

    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM habitantes WHERE id = ?", (habitante_id,)
        ).fetchone():
            return None

        try:
            if updates:
                for bool_col in ("es_jefe_familia", "activo"):
                    if bool_col in updates and updates[bool_col] is not None:
                        updates[bool_col] = int(updates[bool_col])
                if "fecha_nacimiento" in updates and updates["fecha_nacimiento"] is not None:
                    updates["fecha_nacimiento"] = updates["fecha_nacimiento"].isoformat()
                for str_col in (
                    "nombres",
                    "apellidos",
                    "parentesco",
                    "telefono",
                    "ocupacion",
                    "grado_instruccion",
                    "institucion_educativa",
                    "observacion_electoral",
                ):
                    if str_col in updates and updates[str_col] is not None:
                        updates[str_col] = updates[str_col].strip()

                set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
                values = list(updates.values()) + [habitante_id]
                conn.execute(
                    f"""
                    UPDATE habitantes
                    SET {set_clause}, updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    values,
                )

            if salud is not None:
                conn.execute(
                    "DELETE FROM habitante_salud WHERE habitante_id = ?", (habitante_id,)
                )
                if salud:
                    conn.executemany(
                        """
                        INSERT INTO habitante_salud (habitante_id, condicion, tratamiento, es_prioritario)
                        VALUES (?, ?, ?, ?)
                        """,
                        [
                            (
                                habitante_id,
                                s["condicion"],
                                s["tratamiento"].strip(),
                                int(s["es_prioritario"]),
                            )
                            for s in salud
                        ],
                    )

            if misiones is not None:
                conn.execute(
                    "DELETE FROM habitante_misiones WHERE habitante_id = ?",
                    (habitante_id,),
                )
                if misiones:
                    conn.executemany(
                        """
                        INSERT INTO habitante_misiones (habitante_id, mision_id, observacion)
                        VALUES (?, ?, ?)
                        """,
                        [
                            (habitante_id, m["mision_id"], m["observacion"].strip())
                            for m in misiones
                        ],
                    )
        except sqlite3.IntegrityError as exc:
            raise _interpretar_error_habitante(exc)

        return _obtener_habitante_conn(conn, habitante_id)


def eliminar_habitante(habitante_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM habitantes WHERE id = ?", (habitante_id,))
        return cur.rowcount > 0


# --- Estadísticas ---
def obtener_estadisticas() -> dict:
    """Retorna conteos generales, demografía, casos prioritarios, bombonas y misiones."""
    with db_session() as conn:
        total_calles = conn.execute(
            "SELECT COUNT(*) FROM calles WHERE activa = 1"
        ).fetchone()[0]
        total_familias = conn.execute(
            "SELECT COUNT(*) FROM familias WHERE activa = 1"
        ).fetchone()[0]

        viviendas_por_estado = {
            "Casa Habitada": 0,
            "Casa Deshabitada": 0,
            "Terreno Baldío": 0,
        }
        for row in conn.execute(
            "SELECT estado_inmueble, COUNT(*) AS total FROM viviendas GROUP BY estado_inmueble"
        ).fetchall():
            viviendas_por_estado[row["estado_inmueble"]] = row["total"]

        habitantes = conn.execute(
            "SELECT fecha_nacimiento, sexo FROM habitantes WHERE activo = 1"
        ).fetchall()

        casos_prioritarios = conn.execute(
            """
            SELECT COUNT(DISTINCT hs.habitante_id)
            FROM habitante_salud hs
            JOIN habitantes h ON h.id = hs.habitante_id
            WHERE h.activo = 1 AND hs.es_prioritario = 1
            """
        ).fetchone()[0]

        con_condicion_medica = conn.execute(
            """
            SELECT COUNT(DISTINCT hs.habitante_id)
            FROM habitante_salud hs
            JOIN habitantes h ON h.id = hs.habitante_id
            WHERE h.activo = 1
            """
        ).fetchone()[0]

        bombonas_por_tipo = {
            row["tipo_bombona"]: row["total"]
            for row in conn.execute(
                """
                SELECT tipo_bombona, SUM(cantidad) AS total
                FROM vivienda_bombonas
                GROUP BY tipo_bombona
                ORDER BY tipo_bombona
                """
            ).fetchall()
        }

        misiones_resumen = [
            {"nombre": row["nombre"], "tipo": row["tipo"], "total": row["total"]}
            for row in conn.execute(
                """
                SELECT m.nombre, m.tipo, COUNT(hm.habitante_id) AS total
                FROM misiones m
                LEFT JOIN habitante_misiones hm ON hm.mision_id = m.id
                LEFT JOIN habitantes h ON h.id = hm.habitante_id AND h.activo = 1
                GROUP BY m.id
                HAVING total > 0
                ORDER BY total DESC, m.nombre
                """
            ).fetchall()
        ]

    por_sexo = {"M": 0, "F": 0}
    adultos_mayores = 0
    menores_edad = 0

    for h in habitantes:
        por_sexo[h["sexo"]] = por_sexo.get(h["sexo"], 0) + 1
        edad = calcular_edad(h["fecha_nacimiento"])
        if edad >= 60:
            adultos_mayores += 1
        if edad < 18:
            menores_edad += 1

    return {
        "total_calles": total_calles,
        "total_viviendas": sum(viviendas_por_estado.values()),
        "viviendas_por_estado": viviendas_por_estado,
        "total_familias": total_familias,
        "total_habitantes": len(habitantes),
        "casos_prioritarios": casos_prioritarios,
        "personas_con_condicion_medica": con_condicion_medica,
        "habitantes_por_sexo": por_sexo,
        "adultos_mayores_60_mas": adultos_mayores,
        "menores_de_edad": menores_edad,
        "bombonas_por_tipo": bombonas_por_tipo,
        "misiones_resumen": misiones_resumen,
    }