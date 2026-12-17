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
    if isinstance(fecha_nacimiento, str):
        nac = date.fromisoformat(fecha_nacimiento)
    else:
        nac = fecha_nacimiento
    hoy = date.today()
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


# --- Familias ---
def listar_familias(vivienda_id: Optional[int] = None) -> list[dict]:
    with db_session() as conn:
        sql = "SELECT id, vivienda_id, nombre_nucleo, observaciones FROM familias"
        params: list = []
        if vivienda_id is not None:
            sql += " WHERE vivienda_id = ?"
            params.append(vivienda_id)
        sql += " ORDER BY id"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def crear_familia(data: FamiliaCreate) -> dict:
    with db_session() as conn:
        if not conn.execute(
            "SELECT 1 FROM viviendas WHERE id = ?", (data.vivienda_id,)
        ).fetchone():
            raise ValueError("La vivienda especificada no existe.")
        cur = conn.execute(
            "INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones) VALUES (?, ?, ?)",
            (data.vivienda_id, data.nombre_nucleo.strip(), data.observaciones),
        )
        row = conn.execute(
            "SELECT id, vivienda_id, nombre_nucleo, observaciones FROM familias WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def actualizar_familia(familia_id: int, data: FamiliaUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        with db_session() as conn:
            row = conn.execute(
                "SELECT id, vivienda_id, nombre_nucleo, observaciones FROM familias WHERE id = ?",
                (familia_id,),
            ).fetchone()
            return dict(row) if row else None

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [familia_id]
    with db_session() as conn:
        cur = conn.execute(f"UPDATE familias SET {set_clause} WHERE id = ?", values)
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT id, vivienda_id, nombre_nucleo, observaciones FROM familias WHERE id = ?",
            (familia_id,),
        ).fetchone()
        return dict(row)


def eliminar_familia(familia_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM familias WHERE id = ?", (familia_id,))
        return cur.rowcount > 0


# --- Habitantes ---
def _row_to_habitante(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["es_jefe_familia"] = bool(d["es_jefe_familia"])
    d["edad"] = calcular_edad(d["fecha_nacimiento"])
    return d


def listar_habitantes(
    q: Optional[str] = None,
    calle_id: Optional[int] = None,
    familia_id: Optional[int] = None,
) -> list[dict]:
    with db_session() as conn:
        sql = """
            SELECT h.*, f.nombre_nucleo, v.numero_casa, c.nombre AS calle_nombre
            FROM habitantes h
            JOIN familias f ON f.id = h.familia_id
            JOIN viviendas v ON v.id = f.vivienda_id
            JOIN calles c ON c.id = v.calle_id
            WHERE 1=1
        """
        params: list = []
        if q:
            like = f"%{q.strip()}%"
            sql += " AND (h.nombres LIKE ? OR h.apellidos LIKE ? OR h.cedula LIKE ? OR c.nombre LIKE ?)"
            params.extend([like, like, like, like])
        if calle_id is not None:
            sql += " AND c.id = ?"
            params.append(calle_id)
        if familia_id is not None:
            sql += " AND f.id = ?"
            params.append(familia_id)
        sql += " ORDER BY c.nombre, CAST(v.numero_casa AS INTEGER), h.es_jefe_familia DESC, h.id"
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_habitante(r) for r in rows]


def obtener_habitante(habitante_id: int) -> Optional[dict]:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT h.*, f.nombre_nucleo, v.numero_casa, c.nombre AS calle_nombre
            FROM habitantes h
            JOIN familias f ON f.id = h.familia_id
            JOIN viviendas v ON v.id = f.vivienda_id
            JOIN calles c ON c.id = v.calle_id
            WHERE h.id = ?
            """,
            (habitante_id,),
        ).fetchone()
        return _row_to_habitante(row) if row else None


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
                    familia_id, es_jefe_familia, nombres, apellidos, cedula,
                    fecha_nacimiento, sexo, parentesco, telefono, ocupacion,
                    grado_instruccion, institucion_educativa, condicion_salud,
                    tratamiento_medicamentos, mision_pension, centro_votacion,
                    observacion_electoral
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.familia_id,
                    int(data.es_jefe_familia),
                    data.nombres.strip(),
                    data.apellidos.strip(),
                    data.cedula,
                    data.fecha_nacimiento.isoformat(),
                    data.sexo,
                    data.parentesco.strip(),
                    data.telefono,
                    data.ocupacion,
                    data.grado_instruccion,
                    data.institucion_educativa,
                    data.condicion_salud,
                    data.tratamiento_medicamentos,
                    data.mision_pension,
                    data.centro_votacion,
                    data.observacion_electoral,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"La cédula '{data.cedula}' ya está registrada.")
        return obtener_habitante(cur.lastrowid)  # type: ignore[return-value]


def actualizar_habitante(habitante_id: int, data: HabitanteUpdate) -> Optional[dict]:
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        return obtener_habitante(habitante_id)

    if "es_jefe_familia" in updates and updates["es_jefe_familia"] is not None:
        updates["es_jefe_familia"] = int(updates["es_jefe_familia"])
    if "fecha_nacimiento" in updates and updates["fecha_nacimiento"] is not None:
        updates["fecha_nacimiento"] = updates["fecha_nacimiento"].isoformat()
    if "cedula" in updates and updates["cedula"] is not None:
        updates["cedula"] = updates["cedula"].strip() or None

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    values = list(updates.values()) + [habitante_id]

    with db_session() as conn:
        try:
            cur = conn.execute(
                f"UPDATE habitantes SET {set_clause} WHERE id = ?", values
            )
        except sqlite3.IntegrityError:
            raise ValueError("La cédula proporcionada ya pertenece a otro habitante.")
        if cur.rowcount == 0:
            return None
    return obtener_habitante(habitante_id)


def eliminar_habitante(habitante_id: int) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM habitantes WHERE id = ?", (habitante_id,))
        return cur.rowcount > 0


# --- Estadísticas ---
def obtener_estadisticas() -> dict:
    """Retorna conteos generales de calles, viviendas por estado, familias y demografía."""
    with db_session() as conn:
        total_calles = conn.execute("SELECT COUNT(*) FROM calles").fetchone()[0]
        total_familias = conn.execute("SELECT COUNT(*) FROM familias").fetchone()[0]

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
            "SELECT fecha_nacimiento, sexo, condicion_salud FROM habitantes"
        ).fetchall()

    por_sexo = {"M": 0, "F": 0}
    adultos_mayores = 0
    menores_edad = 0
    con_condicion_medica = 0

    for h in habitantes:
        por_sexo[h["sexo"]] = por_sexo.get(h["sexo"], 0) + 1
        edad = calcular_edad(h["fecha_nacimiento"])
        if edad >= 60:
            adultos_mayores += 1
        if edad < 18:
            menores_edad += 1
        cond = (h["condicion_salud"] or "").strip().lower()
        if cond and cond not in ("sano", "sana", "ninguna", "ninguno"):
            con_condicion_medica += 1

    return {
        "total_calles": total_calles,
        "total_viviendas": sum(viviendas_por_estado.values()),
        "viviendas_por_estado": viviendas_por_estado,
        "total_familias": total_familias,
        "total_habitantes": len(habitantes),
        "habitantes_por_sexo": por_sexo,
        "adultos_mayores_60_mas": adultos_mayores,
        "menores_de_edad": menores_edad,
        "personas_con_condicion_medica": con_condicion_medica,
    }
