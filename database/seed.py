from pathlib import Path
from config import DB_PATH, DEFAULT_ADMIN_PASS, DEFAULT_ADMIN_USER, MODO_PRUEBA
from database.connection import create_tables, db_session


def ensure_default_admin(db_path: Path = DB_PATH) -> None:
    """Crea el usuario administrador por defecto si no existe."""
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO usuarios (username, password, rol)
            VALUES (?, ?, 'admin')
            """,
            (DEFAULT_ADMIN_USER, DEFAULT_ADMIN_PASS),
        )


def clear_database(db_path: Path = DB_PATH) -> None:
    """Limpia todas las tablas y reinicia los autoincrementales manteniendo el usuario admin."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM habitantes;
            DELETE FROM familias;
            DELETE FROM viviendas;
            DELETE FROM calles;
            DELETE FROM usuarios;
            DELETE FROM sqlite_sequence WHERE name IN ('habitantes', 'familias', 'viviendas', 'calles', 'usuarios');
            """
        )
    ensure_default_admin(db_path)


def seed_database(db_path: Path = DB_PATH, force: bool = False) -> None:
    """
    Pobla la base de datos según MODO_PRUEBA:
    - Si MODO_PRUEBA=False: solo crea el usuario admin y deja las tablas vacías.
    - Si MODO_PRUEBA=True: crea un lote de prueba 100% ficticio si aún no hay calles registradas.
    """
    create_tables(db_path)
    ensure_default_admin(db_path)

    if not MODO_PRUEBA and not force:
        return

    with db_session(db_path) as conn:
        if conn.execute("SELECT COUNT(*) FROM calles").fetchone()[0] > 0:
            return

        # Usuario vocero ficticio adicional
        conn.execute(
            "INSERT OR IGNORE INTO usuarios (username, password, rol) VALUES ('vocero1', '1234', 'vocero')"
        )

        # Calles ficticias
        cur = conn.execute("INSERT INTO calles (nombre) VALUES ('Calle Ejemplo 1')")
        calle1_id = cur.lastrowid
        conn.execute("INSERT INTO calles (nombre) VALUES ('Calle Ejemplo 2')")

        # Vivienda 1: Terreno Baldío
        conn.execute(
            """
            INSERT INTO viviendas (calle_id, numero_casa, estado_inmueble, documentos_casa)
            VALUES (?, '1', 'Terreno Baldío', 'Parcela sin construcción')
            """,
            (calle1_id,),
        )

        # Vivienda 2: Casa Habitada con dos núcleos familiares
        cur = conn.execute(
            """
            INSERT INTO viviendas (
                calle_id, numero_casa, estado_inmueble, documentos_casa,
                corpoelec_contrato, corpoelec_medidor,
                hidrofalcon_contrato, hidrofalcon_medidor,
                gas_tipo_bombona, gas_cantidad,
                agua_cantidad_tanques, agua_litros_total
            ) VALUES (?, '2', 'Casa Habitada', 'Título supletorio', 1, 1, 1, 0, '18 kg', 2, 2, 2000)
            """,
            (calle1_id,),
        )
        vivienda2_id = cur.lastrowid

        # Núcleo familiar 1
        cur = conn.execute(
            """
            INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones)
            VALUES (?, 'Familia Pérez Ejemplo', 'Núcleo principal de la vivienda')
            """,
            (vivienda2_id,),
        )
        familia1_id = cur.lastrowid

        # Núcleo familiar 2
        cur = conn.execute(
            """
            INSERT INTO familias (vivienda_id, nombre_nucleo, observaciones)
            VALUES (?, 'Familia Gómez Ejemplo', 'Segundo núcleo en anexo')
            """,
            (vivienda2_id,),
        )
        familia2_id = cur.lastrowid

        # Habitantes ficticios: adulto mayor con tratamiento, adulto, y menor sin cédula
        habitantes_ficticios = [
            (
                familia1_id, 1, "Carlos", "Pérez", "V-5000001", "1954-03-15", "M",
                "Jefe de Familia", "0414-0000001", "Jubilado", "Secundaria", "",
                "Hipertensión arterial", "Losartán 50mg", "Pensión IVSS",
                "Centro Electoral Ejemplo", "Votante activo",
            ),
            (
                familia1_id, 0, "María", "Pérez", "V-15000002", "1986-07-20", "F",
                "Hija", "0412-0000002", "Comerciante", "Universitaria", "",
                "Sano", "", "",
                "Centro Electoral Ejemplo", "Votante activo",
            ),
            (
                familia2_id, 1, "Luis", "Gómez", "V-18000003", "1990-11-05", "M",
                "Jefe de Familia", "0424-0000003", "Técnico", "TSU", "",
                "Sano", "", "",
                "Centro Electoral Ejemplo", "Votante activo",
            ),
            (
                familia2_id, 0, "Sofía", "Gómez", None, "2018-05-10", "F",
                "Hija", "", "Estudiante", "Primaria", "Escuela Ejemplo",
                "Sano", "", "",
                "", "Menor de edad",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO habitantes (
                familia_id, es_jefe_familia, nombres, apellidos, cedula,
                fecha_nacimiento, sexo, parentesco, telefono, ocupacion,
                grado_instruccion, institucion_educativa, condicion_salud,
                tratamiento_medicamentos, mision_pension, centro_votacion,
                observacion_electoral
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            habitantes_ficticios,
        )
