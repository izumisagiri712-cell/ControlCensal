import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Optional
import config


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Retorna una conexión SQLite con integridad referencial, WAL y timeout configurados."""
    target = db_path or config.DB_PATH
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def db_session(db_path: Optional[Path] = None):
    """Context manager para manejar transacciones SQLite de forma atómica."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_tables(db_path: Optional[Path] = None) -> None:
    """Crea las 11 tablas normalizadas del modelo relacional y sus índices."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                nombre_completo TEXT NOT NULL DEFAULT '',
                rol TEXT NOT NULL CHECK (rol IN ('admin', 'vocero')) DEFAULT 'vocero',
                activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS config_comunidad (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                nombre_consejo TEXT NOT NULL DEFAULT 'Por configurar',
                rif TEXT NOT NULL DEFAULT '',
                sector TEXT NOT NULL DEFAULT 'Por configurar',
                parroquia TEXT NOT NULL DEFAULT '',
                municipio TEXT NOT NULL DEFAULT '',
                estado TEXT NOT NULL DEFAULT 'Falcón',
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS calles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                activa INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS viviendas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                calle_id INTEGER NOT NULL,
                numero_casa TEXT NOT NULL,
                estado_inmueble TEXT NOT NULL CHECK (
                    estado_inmueble IN ('Casa Habitada', 'Casa Deshabitada', 'Terreno Baldío')
                ) DEFAULT 'Casa Habitada',
                documentos_casa TEXT NOT NULL DEFAULT '',
                corpoelec_contrato INTEGER NOT NULL DEFAULT 0 CHECK (corpoelec_contrato IN (0, 1)),
                corpoelec_medidor INTEGER NOT NULL DEFAULT 0 CHECK (corpoelec_medidor IN (0, 1)),
                hidrofalcon_contrato INTEGER NOT NULL DEFAULT 0 CHECK (hidrofalcon_contrato IN (0, 1)),
                hidrofalcon_medidor INTEGER NOT NULL DEFAULT 0 CHECK (hidrofalcon_medidor IN (0, 1)),
                agua_cantidad_tanques INTEGER NOT NULL DEFAULT 0 CHECK (agua_cantidad_tanques >= 0),
                agua_litros_total INTEGER NOT NULL DEFAULT 0 CHECK (agua_litros_total >= 0),
                observaciones TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (calle_id) REFERENCES calles(id) ON DELETE RESTRICT,
                UNIQUE (calle_id, numero_casa)
            );

            CREATE TABLE IF NOT EXISTS vivienda_bombonas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vivienda_id INTEGER NOT NULL,
                tipo_bombona TEXT NOT NULL CHECK (
                   tipo_bombona IN ('10 kg', '18 kg', '43 kg')
                ),
                cantidad INTEGER NOT NULL CHECK (cantidad > 0),
                FOREIGN KEY (vivienda_id) REFERENCES viviendas(id) ON DELETE CASCADE,
                UNIQUE (vivienda_id, tipo_bombona)
            );

            CREATE TABLE IF NOT EXISTS familias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vivienda_id INTEGER NOT NULL,
                nombre_nucleo TEXT NOT NULL,
                observaciones TEXT NOT NULL DEFAULT '',
                activa INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (vivienda_id) REFERENCES viviendas(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS centros_votacion (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS misiones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                tipo TEXT NOT NULL CHECK (tipo IN ('Misión', 'Pensión', 'Programa')) DEFAULT 'Misión'
            );

            CREATE TABLE IF NOT EXISTS habitantes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                familia_id INTEGER NOT NULL,
                es_jefe_familia INTEGER NOT NULL DEFAULT 0 CHECK (es_jefe_familia IN (0, 1)),
                nombres TEXT NOT NULL,
                apellidos TEXT NOT NULL,
                nacionalidad TEXT CHECK (nacionalidad IN ('V', 'E')),
                cedula TEXT,
                fecha_nacimiento DATE NOT NULL,
                sexo TEXT NOT NULL CHECK (sexo IN ('M', 'F')),
                parentesco TEXT NOT NULL DEFAULT 'Integrante',
                telefono TEXT NOT NULL DEFAULT '',
                ocupacion TEXT NOT NULL DEFAULT '',
                grado_instruccion TEXT NOT NULL DEFAULT '',
                institucion_educativa TEXT NOT NULL DEFAULT '',
                centro_votacion_id INTEGER,
                observacion_electoral TEXT NOT NULL DEFAULT '',
                activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                CHECK (
                    (cedula IS NULL AND nacionalidad IS NULL)
                    OR (cedula IS NOT NULL AND nacionalidad IN ('V', 'E'))
                ),
                FOREIGN KEY (familia_id) REFERENCES familias(id) ON DELETE RESTRICT,
                FOREIGN KEY (centro_votacion_id) REFERENCES centros_votacion(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS habitante_misiones (
                habitante_id INTEGER NOT NULL,
                mision_id INTEGER NOT NULL,
                observacion TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (habitante_id, mision_id),
                FOREIGN KEY (habitante_id) REFERENCES habitantes(id) ON DELETE CASCADE,
                FOREIGN KEY (mision_id) REFERENCES misiones(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS habitante_salud (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habitante_id INTEGER NOT NULL,
                condicion TEXT NOT NULL,
                tratamiento TEXT NOT NULL DEFAULT '',
                es_prioritario INTEGER NOT NULL DEFAULT 1 CHECK (es_prioritario IN (0, 1)),
                FOREIGN KEY (habitante_id) REFERENCES habitantes(id) ON DELETE CASCADE
            );

            -- Índices de consulta
            CREATE INDEX IF NOT EXISTS idx_viviendas_calle ON viviendas(calle_id);
            CREATE INDEX IF NOT EXISTS idx_bombonas_vivienda ON vivienda_bombonas(vivienda_id);
            CREATE INDEX IF NOT EXISTS idx_familias_vivienda ON familias(vivienda_id);
            CREATE INDEX IF NOT EXISTS idx_habitantes_familia ON habitantes(familia_id);
            CREATE INDEX IF NOT EXISTS idx_habitantes_nombres ON habitantes(nombres, apellidos);
            CREATE INDEX IF NOT EXISTS idx_habitantes_cv ON habitantes(centro_votacion_id);
            CREATE INDEX IF NOT EXISTS idx_hab_salud_habitante ON habitante_salud(habitante_id);
            CREATE INDEX IF NOT EXISTS idx_hab_misiones_mision ON habitante_misiones(mision_id);

            -- Reglas de unicidad condicionales
            CREATE UNIQUE INDEX IF NOT EXISTS uq_jefe_activo_familia
                ON habitantes(familia_id)
                WHERE es_jefe_familia = 1 AND activo = 1;

            CREATE UNIQUE INDEX IF NOT EXISTS uq_habitante_cedula
                ON habitantes(nacionalidad, cedula)
                WHERE cedula IS NOT NULL;
            """
        )
