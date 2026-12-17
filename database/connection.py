import sqlite3
from contextlib import contextmanager
from pathlib import Path
from config import DB_PATH


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Retorna una conexión SQLite con llaves foráneas habilitadas y filas tipo diccionario."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Path = DB_PATH):
    """Context manager para manejar transacciones SQLite de forma segura."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_tables(db_path: Path = DB_PATH) -> None:
    """Crea automáticamente las 5 tablas del modelo relacional si no existen."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                rol TEXT NOT NULL CHECK (rol IN ('admin', 'vocero')) DEFAULT 'vocero'
            );

            CREATE TABLE IF NOT EXISTS calles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS viviendas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                calle_id INTEGER NOT NULL,
                numero_casa TEXT NOT NULL,
                estado_inmueble TEXT NOT NULL CHECK (
                    estado_inmueble IN ('Casa Habitada', 'Casa Deshabitada', 'Terreno Baldío')
                ) DEFAULT 'Casa Habitada',
                documentos_casa TEXT DEFAULT '',
                corpoelec_contrato INTEGER NOT NULL DEFAULT 0 CHECK (corpoelec_contrato IN (0, 1)),
                corpoelec_medidor INTEGER NOT NULL DEFAULT 0 CHECK (corpoelec_medidor IN (0, 1)),
                hidrofalcon_contrato INTEGER NOT NULL DEFAULT 0 CHECK (hidrofalcon_contrato IN (0, 1)),
                hidrofalcon_medidor INTEGER NOT NULL DEFAULT 0 CHECK (hidrofalcon_medidor IN (0, 1)),
                gas_tipo_bombona TEXT NOT NULL CHECK (
                    gas_tipo_bombona IN ('10 kg', '18 kg', '43 kg', 'Ninguno')
                ) DEFAULT 'Ninguno',
                gas_cantidad INTEGER NOT NULL DEFAULT 0 CHECK (gas_cantidad >= 0),
                agua_cantidad_tanques INTEGER NOT NULL DEFAULT 0 CHECK (agua_cantidad_tanques >= 0),
                agua_litros_total INTEGER NOT NULL DEFAULT 0 CHECK (agua_litros_total >= 0),
                FOREIGN KEY (calle_id) REFERENCES calles(id) ON DELETE CASCADE,
                UNIQUE (calle_id, numero_casa)
            );

            CREATE TABLE IF NOT EXISTS familias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vivienda_id INTEGER NOT NULL,
                nombre_nucleo TEXT NOT NULL,
                observaciones TEXT DEFAULT '',
                FOREIGN KEY (vivienda_id) REFERENCES viviendas(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS habitantes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                familia_id INTEGER NOT NULL,
                es_jefe_familia INTEGER NOT NULL DEFAULT 0 CHECK (es_jefe_familia IN (0, 1)),
                nombres TEXT NOT NULL,
                apellidos TEXT NOT NULL,
                cedula TEXT UNIQUE,
                fecha_nacimiento DATE NOT NULL,
                sexo TEXT NOT NULL CHECK (sexo IN ('M', 'F')),
                parentesco TEXT NOT NULL DEFAULT 'Integrante',
                telefono TEXT DEFAULT '',
                ocupacion TEXT DEFAULT '',
                grado_instruccion TEXT DEFAULT '',
                institucion_educativa TEXT DEFAULT '',
                condicion_salud TEXT DEFAULT 'Sano',
                tratamiento_medicamentos TEXT DEFAULT '',
                mision_pension TEXT DEFAULT '',
                centro_votacion TEXT DEFAULT '',
                observacion_electoral TEXT DEFAULT '',
                FOREIGN KEY (familia_id) REFERENCES familias(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_viviendas_calle ON viviendas(calle_id);
            CREATE INDEX IF NOT EXISTS idx_familias_vivienda ON familias(vivienda_id);
            CREATE INDEX IF NOT EXISTS idx_habitantes_familia ON habitantes(familia_id);
            CREATE INDEX IF NOT EXISTS idx_habitantes_cedula ON habitantes(cedula);
            CREATE INDEX IF NOT EXISTS idx_habitantes_nombres ON habitantes(nombres, apellidos);
            """
        )
