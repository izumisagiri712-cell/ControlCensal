# CensoAcosta — Sistema de Control Censal Comunitario

![CI Tests](https://github.com/izumisagiri712-cell/ControlCensal/actions/workflows/ci.yml/badge.svg)
![Build Executables](https://github.com/izumisagiri712-cell/ControlCensal/actions/workflows/build.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL%20Mode-003B57?logo=sqlite&logoColor=white)

> **Simple, fácil y ordenado.** Aplicación web **100% local y offline** diseñada para Consejos Comunales en Venezuela (adaptada a la realidad operativa de Falcón) para administrar calles, viviendas, servicios públicos, núcleos familiares, salud prioritaria `T(x)`, misiones y reportes listos para entregar e imprimir.

---

## Características Principales

- **Operación 100% Offline:** Cero dependencias de CDN externos; el frontend (HTML, CSS nativo con tema claro/oscuro, iconos SVG embebidos y JavaScript plano) y la base de datos SQLite en modo `WAL` corren completamente en local.
- **Dashboard Analítico en Tiempo Real:** Indicadores KPI, barra segmentada de ocupación de inmuebles, gráfico demográfico (M/F, menores, adultos, 60+), población por calle, inventario de gas doméstico (`10 kg`, `18 kg` y `43 kg`) y filtros interactivos por misión/pensión.
- **Vista Cuaderno por Calle:** Navegación jerárquica `Calle → Vivienda (colapsable) → Núcleo Familiar → Integrantes`, resaltando jefes de familia, servicios (Corpoelec, Hidrofalcón, tanques de agua, gas) y casos de salud prioritaria con su tratamiento `T(x)`.
- **Reporte Excel Integral (5 hojas con fórmulas reales):**
  1. `Resumen General` (indicadores globales + desglose por calle con `=SUM(...)`, gas y misiones)
  2. `Cuaderno Descriptivo` (formato jerárquico listo para imprimir en horizontal)
  3. `Padrón Habitantes` (tabla plana con filtros)
  4. `Viviendas y Servicios` (tabla plana con filtros y conteo por tipo de bombona)
  5. `Casos Prioritarios` (listado directo de salud prioritaria y `T(x)`)
- **Documentos PDF y Respaldo Seguro:** Generación de Constancias de Residencia y Fichas Familiares Censales con ReportLab, más respaldo atómico de la base SQLite (`.db`) desde la interfaz.
- **Seguridad y Control de Roles (`admin` vs. `vocero`):** Contraseñas hasheadas con PBKDF2-HMAC-SHA256, tokens firmados HMAC-SHA256 con expiración, panel de gestión de cuentas y candados para impedir que el administrador se desactive o degrade a sí mismo.
- **Distribución Multiplataforma:** Ejecutables portables para **Windows (`.exe`)** y **Linux** (equipos de software libre / Canaima / Debian / Ubuntu) compilados automáticamente vía GitHub Actions.

---

## Control de Permisos por Rol

| Funcionalidad                                                       | `admin` (Root) | `vocero` (Operador) |
| :------------------------------------------------------------------ | :------------: | :-----------------: |
| Ver inicio, estadísticas, gráficos y cuaderno                       |       Sí       |         Sí          |
| Registrar y editar viviendas, familias y habitantes                 |       Sí       |         Sí          |
| Descargar Constancias PDF, Fichas Familiares y Excel                |       Sí       |         Sí          |
| Cambiar su propia contraseña                                        |       Sí       |         Sí          |
| Eliminar viviendas, familias o habitantes (`DELETE`)                |       Sí       |         No          |
| Gestionar catálogos (calles, misiones, centros) y datos del consejo |       Sí       |         No          |
| Crear, suspender, cambiar rol o resetear claves de usuarios         |       Sí       |         No          |
| Descargar respaldo completo de base de datos (`.db`)                |       Sí       |         No          |

---

## Modelo Relacional (11 Tablas Normalizadas)

```mermaid
erDiagram
    usuarios {
        int id PK
        text username UK
        text password_hash
        text nombre_completo
        text rol
        int activo
    }

    config_comunidad {
        int id PK
        text nombre_consejo
        text rif
        text sector
        text parroquia
        text municipio
        text estado
    }

    calles ||--o{ viviendas : contiene
    viviendas ||--o{ vivienda_bombonas : tiene
    viviendas ||--o{ familias : aloja
    familias ||--o{ habitantes : agrupa
    centros_votacion ||--o{ habitantes : asignado_a
    habitantes ||--o{ habitante_salud : registra
    habitantes ||--o{ habitante_misiones : participa_en
    misiones ||--o{ habitante_misiones : vincula

    calles {
        int id PK
        text nombre UK
        int activa
    }

    viviendas {
        int id PK
        int calle_id FK
        text numero_casa
        text estado_inmueble
        int corpoelec_contrato
        int corpoelec_medidor
        int hidrofalcon_contrato
        int hidrofalcon_medidor
        int agua_cantidad_tanques
        int agua_litros_total
    }

    vivienda_bombonas {
        int id PK
        int vivienda_id FK
        text tipo_bombona
        int cantidad
    }

    familias {
        int id PK
        int vivienda_id FK
        text nombre_nucleo
        text observaciones
    }

    habitantes {
        int id PK
        int familia_id FK
        int es_jefe_familia
        text nombres
        text apellidos
        text nacionalidad
        text cedula UK
        text fecha_nacimiento
        text sexo
        text parentesco
        int centro_votacion_id FK
    }

    habitante_salud {
        int id PK
        int habitante_id FK
        text condicion
        text tratamiento
        int es_prioritario
    }

    centros_votacion {
        int id PK
        text nombre UK
    }

    misiones {
        int id PK
        text nombre UK
        text tipo
    }

    habitante_misiones {
        int habitante_id FK
        int mision_id FK
        text observacion
    }
```

---

## Estructura del Proyecto

```text
CensoAcosta/
├── main.py                     # Punto de entrada FastAPI + auto-apertura en modo ejecutable
├── config.py                   # Rutas BASE_DIR/DATA_DIR, carga .env y clave secreta local
├── CensoAcosta.spec            # Especificación PyInstaller (Windows y Linux)
├── database/
│   ├── connection.py           # Conexión SQLite (WAL, FK ON) y esquema de 11 tablas
│   └── seed.py                 # Inicialización de admin, catálogos base y modo prueba
├── models/
│   └── schemas.py              # Validación estricta Pydantic v2
├── routes/
│   ├── deps.py                 # Guardianes de autenticación y roles (admin / vocero)
│   └── api_routes.py           # Endpoints REST (CRUD, PDF, Excel, respaldo y usuarios)
├── services/
│   ├── security.py             # PBKDF2-HMAC-SHA256 y tokens firmados HMAC-SHA256
│   ├── auth_service.py         # Login, gestión de cuentas y candados de seguridad
│   ├── vivienda_service.py     # Calles, viviendas y bombonas (10/18/43 kg)
│   ├── habitante_service.py    # Familias, habitantes, salud T(x), misiones y estadísticas
│   ├── catalogo_service.py     # Catálogos y configuración del Consejo Comunal
│   ├── document_service.py     # Generación de PDFs (ReportLab)
│   └── export_service.py       # Excel integral de 5 hojas (Openpyxl) y respaldo .db
├── frontend/                   # SPA local sin dependencias externas (HTML + CSS + JS)
├── tests/                      # Suite automatizada con pytest y BD temporal aislada
└── .github/workflows/          # Pipelines CI (pytest) y Build (Windows + Linux)
```

---

## Instalación y Uso

### Opción A: Ejecutable Portable (Recomendado para Consejos Comunales)

Descarga el paquete correspondiente desde la pestaña **Releases** de GitHub:

- **Windows:** descomprime `CensoAcosta-Windows.zip` y haz doble clic en `CensoAcosta.exe`.
- **Linux:** descomprime `CensoAcosta-Linux.tar.gz` y ejecuta `./iniciar_censo.sh` (o `./CensoAcosta`).

El sistema iniciará el servidor local y abrirá automáticamente `http://127.0.0.1:8000` en tu navegador. La base de datos `censo_acosta.db` y el archivo `.env` se guardan junto al ejecutable para respaldarlos fácilmente.

> **Despliegue en producción:** copia `.env.example` como `.env` junto al ejecutable, configura `CENSO_MODO_PRUEBA=false` y define las credenciales iniciales del administrador (`CENSO_ADMIN_USER` / `CENSO_ADMIN_PASS`). Una vez dentro, cambia la contraseña desde **Seguridad y Usuarios**.

### Opción B: Ejecución desde Código Fuente (Desarrollo)

```bash
git clone [https://github.com/izumisagiri712-cell/ControlCensal.git](https://github.com/izumisagiri712-cell/ControlCensal.git)
cd ControlCensal
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

### Pruebas Automatizadas y Compilación Local

```bash
# Ejecutar suite completa de pruebas (usa BD temporal aislada)
pip install pytest httpx
pytest -v

# Compilar ejecutable portable para tu sistema operativo actual
pip install pyinstaller
pyinstaller --clean --noconfirm CensoAcosta.spec
```
