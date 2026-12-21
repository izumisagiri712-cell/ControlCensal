from pathlib import Path
from typing import Optional
from config import DEFAULT_ADMIN_PASS, DEFAULT_ADMIN_USER, MODO_PRUEBA
from database.connection import create_tables, db_session
from services.security import hash_password

MISIONES_BASE = [
    ("Amor Mayor", "Pensión"),
    ("Pensión IVSS", "Pensión"),
    ("Misión José Gregorio Hernández", "Misión"),
    ("Hogares de la Patria", "Programa"),
    ("Parto Humanizado", "Misión"),
    ("Lactancia Materna", "Misión"),
    ("Beca Universitaria", "Programa"),
]


def ensure_base_records(db_path: Optional[Path] = None) -> None:
    """Crea el admin por defecto, la configuración inicial y el catálogo base de misiones."""
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO usuarios (username, password_hash, nombre_completo, rol)
            VALUES (?, ?, 'Administrador del Sistema', 'admin')
            """,
            (DEFAULT_ADMIN_USER, hash_password(DEFAULT_ADMIN_PASS)),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO config_comunidad (id, nombre_consejo, sector, estado)
            VALUES (1, 'Consejo Comunal (Por configurar)', 'Sector Acosta', 'Falcón')
            """
        )
        conn.executemany(
            "INSERT OR IGNORE INTO misiones (nombre, tipo) VALUES (?, ?)",
            MISIONES_BASE,
        )


def clear_database(db_path: Optional[Path] = None) -> None:
    """Limpia todas las tablas respetando llaves foráneas RESTRICT y restablece registros base."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM habitante_salud;
            DELETE FROM habitante_misiones;
            DELETE FROM habitantes;
            DELETE FROM familias;
            DELETE FROM vivienda_bombonas;
            DELETE FROM viviendas;
            DELETE FROM calles;
            DELETE FROM centros_votacion;
            DELETE FROM misiones;
            DELETE FROM usuarios;
            """
        )
        has_seq = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
        ).fetchone()
        if has_seq:
            conn.execute("DELETE FROM sqlite_sequence")
    ensure_base_records(db_path)


def seed_database(db_path: Optional[Path] = None, force: bool = False) -> None:
    """
    Inicializa tablas y registros base.
    Si MODO_PRUEBA=True (o force=True) y no hay calles, carga datos 100% ficticios.
    """
    create_tables(db_path)
    ensure_base_records(db_path)

    if not MODO_PRUEBA and not force:
        return

    with db_session(db_path) as conn:
        if conn.execute("SELECT COUNT(*) FROM calles").fetchone()[0] > 0:
            return

        # Vocero ficticio
        conn.execute(
            """
            INSERT OR IGNORE INTO usuarios (username, password_hash, nombre_completo, rol)
            VALUES ('vocero1', ?, 'Vocero de Prueba', 'vocero')
            """,
            (hash_password("1234"),),
        )

        # Calles ficticias
        calle1_id = conn.execute(
            "INSERT INTO calles (nombre) VALUES ('Calle Ejemplo 1')"
        ).lastrowid
        conn.execute("INSERT INTO calles (nombre) VALUES ('Calle Ejemplo 2')")

        # Centro de votación ficticio
        cv_id = conn.execute(
            "INSERT INTO centros_votacion (nombre) VALUES ('Centro Electoral Ejemplo')"
        ).lastrowid

        # Vivienda 1: Terreno Baldío
        conn.execute(
            """
            INSERT INTO viviendas (calle_id, numero_casa, estado_inmueble, documentos_casa)
            VALUES (?, '1', 'Terreno Baldío', 'Parcela sin construcción')
            """,
            (calle1_id,),
        )

        # Vivienda 2: Casa Habitada con 2 tipos de bombona y 2 núcleos familiares
        vivienda2_id = conn.execute(
            """
            INSERT INTO viviendas (
                calle_id, numero_casa, estado_inmueble, documentos_casa,
                corpoelec_contrato, corpoelec_medidor,
                hidrofalcon_contrato, hidrofalcon_medidor,
                agua_cantidad_tanques, agua_litros_total
            ) VALUES (?, '2', 'Casa Habitada', 'Título supletorio', 1, 1, 1, 0, 2, 2000)
            """,
            (calle1_id,),
        ).lastrowid

        conn.executemany(
            """
            INSERT INTO vivienda_bombonas (vivienda_id, tipo_bombona, cantidad)
            VALUES (?, ?, ?)
            """,
            [
                (vivienda2_id, "18 kg", 2),
                (vivienda2_id, "10 kg", 1),
            ],
        )

        familia1_id = conn.execute(
            """
            INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones)
            VALUES (?, 'Familia Pérez Ejemplo', 'Núcleo principal de la vivienda')
            """,
            (vivienda2_id,),
        ).lastrowid

        familia2_id = conn.execute(
            """
            INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones)
            VALUES (?, 'Familia Gómez Ejemplo', 'Segundo núcleo en anexo')
            """,
            (vivienda2_id,),
        ).lastrowid

        # Habitante 1: adulto mayor con 2 condiciones médicas y 2 misiones
        carlos_id = conn.execute(
            """
            INSERT INTO habitantes (
                familia_id, es_jefe_familia, nombres, apellidos,
                nacionalidad, cedula, fecha_nacimiento, sexo, parentesco,
                telefono, ocupacion, grado_instruccion, institucion_educativa,
                centro_votacion_id, observacion_electoral
            ) VALUES (?, 1, 'Carlos', 'Pérez', 'V', '5000001', '1954-03-15', 'M',
                      'Jefe de Familia', '0414-0000001', 'Jubilado', 'Secundaria', '',
                      ?, 'Votante activo')
            """,
            (familia1_id, cv_id),
        ).lastrowid

        conn.executemany(
            """
            INSERT INTO habitante_salud (habitante_id, condicion, tratamiento, es_prioritario)
            VALUES (?, ?, ?, ?)
            """,
            [
                (carlos_id, "Hipertensión arterial", "Losartán 50mg", 1),
                (carlos_id, "Úlcera varicosa", "Control ambulatorio", 1),
            ],
        )

        mision_ids = {
            row["nombre"]: row["id"]
            for row in conn.execute("SELECT id, nombre FROM misiones").fetchall()
        }
        conn.executemany(
            """
            INSERT INTO habitante_misiones (habitante_id, mision_id, observacion)
            VALUES (?, ?, ?)
            """,
            [
                (carlos_id, mision_ids["Amor Mayor"], "Beneficiario activo"),
                (carlos_id, mision_ids["Misión José Gregorio Hernández"], "Certificado"),
            ],
        )

        # Otros habitantes ficticios (adulto + jefe segundo núcleo + menor sin cédula)
        conn.executemany(
            """
            INSERT INTO habitantes (
                familia_id, es_jefe_familia, nombres, apellidos,
                nacionalidad, cedula, fecha_nacimiento, sexo, parentesco,
                telefono, ocupacion, grado_instruccion, institucion_educativa,
                centro_votacion_id, observacion_electoral
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    familia1_id, 0, "María", "Pérez", "V", "15000002", "1986-07-20", "F",
                    "Hija", "0412-0000002", "Comerciante", "Universitaria", "",
                    cv_id, "Votante activo",
                ),
                (
                    familia2_id, 1, "Luis", "Gómez", "V", "18000003", "1990-11-05", "M",
                    "Jefe de Familia", "0424-0000003", "Técnico", "TSU", "",
                    cv_id, "Votante activo",
                ),
                (
                    familia2_id, 0, "Sofía", "Gómez", None, None, "2018-05-10", "F",
                    "Hija", "", "Estudiante", "Primaria", "Escuela Ejemplo",
                    None, "Menor de edad",
                ),
            ],
        )