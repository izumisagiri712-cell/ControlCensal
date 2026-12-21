import io
from openpyxl import load_workbook


def _crear_escenario_base(client, admin_headers):
    """Crea calle, vivienda (con gas 10/18/43 kg) y núcleo familiar para pruebas."""
    calle = client.post(
        "/calles",
        headers=admin_headers,
        json={"nombre": "Calle Principal QA"},
    )
    assert calle.status_code in (200, 201), calle.text
    calle_id = calle.json()["id"]

    vivienda = client.post(
        "/viviendas",
        headers=admin_headers,
        json={
            "calle_id": calle_id,
            "numero_casa": "14-A",
            "estado_inmueble": "Casa Habitada",
            "documentos_casa": "Título supletorio",
            "corpoelec_contrato": True,
            "corpoelec_medidor": True,
            "hidrofalcon_contrato": True,
            "hidrofalcon_medidor": False,
            "agua_cantidad_tanques": 2,
            "agua_litros_total": 2000,
            "observaciones": "Casa de prueba",
            "bombonas": [
                {"tipo_bombona": "10 kg", "cantidad": 1},
                {"tipo_bombona": "18 kg", "cantidad": 2},
                {"tipo_bombona": "43 kg", "cantidad": 1},
            ],
        },
    )
    assert vivienda.status_code in (200, 201), vivienda.text
    vivienda_id = vivienda.json()["id"]

    familia = client.post(
        "/familias",
        headers=admin_headers,
        json={
            "vivienda_id": vivienda_id,
            "nombre_nucleo": "Familia Acosta QA",
            "observaciones": "Núcleo principal",
        },
    )
    assert familia.status_code in (200, 201), familia.text
    familia_id = familia.json()["id"]

    return calle_id, vivienda_id, familia_id


# ==========================================================================
# 1. AUTENTICACIÓN, ROLES Y CANDADOS DE SEGURIDAD
# ==========================================================================
def test_auth_requiere_token_y_valida_credenciales(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/estadisticas").status_code == 401

    bad = client.post(
        "/auth/login",
        json={"username": "admin", "password": "clave_incorrecta"},
    )
    assert bad.status_code == 401


def test_vocero_bloqueado_en_rutas_admin(client, vocero_headers):
    assert (
        client.post(
            "/calles",
            headers=vocero_headers,
            json={"nombre": "Calle No Autorizada"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/auth/usuarios",
            headers=vocero_headers,
            json={"username": "otro", "password": "1234", "rol": "vocero"},
        ).status_code
        == 403
    )
    assert client.get("/exportar/respaldo-bd", headers=vocero_headers).status_code == 403


def test_gestion_usuarios_passwords_y_candados_admin(client, admin_headers, vocero_headers):
    me = client.get("/auth/me", headers=admin_headers).json()
    admin_id = me["id"]

    # Candado 1: el admin no puede desactivarse a sí mismo
    self_disable = client.put(
        f"/auth/usuarios/{admin_id}",
        headers=admin_headers,
        json={"activo": False},
    )
    assert self_disable.status_code == 400

    # Candado 2: el admin no puede degradarse a sí mismo
    self_demote = client.put(
        f"/auth/usuarios/{admin_id}",
        headers=admin_headers,
        json={"rol": "vocero"},
    )
    assert self_demote.status_code == 400

    # El vocero cambia su propia contraseña
    ch_pass = client.put(
        "/auth/me/password",
        headers=vocero_headers,
        json={"password_actual": "clave_vocero", "password_nueva": "nueva_5678"},
    )
    assert ch_pass.status_code == 200
    assert (
        client.post(
            "/auth/login",
            json={"username": "vocero_qa", "password": "nueva_5678"},
        ).status_code
        == 200
    )

    # El admin resetea la clave del vocero y luego lo suspende
    usuarios = client.get("/auth/usuarios", headers=admin_headers).json()
    vocero = next(u for u in usuarios if u["username"] == "vocero_qa")

    reset = client.put(
        f"/auth/usuarios/{vocero['id']}/password",
        headers=admin_headers,
        json={"password_nueva": "temp_9999"},
    )
    assert reset.status_code == 200
    assert (
        client.post(
            "/auth/login",
            json={"username": "vocero_qa", "password": "temp_9999"},
        ).status_code
        == 200
    )

    suspend = client.put(
        f"/auth/usuarios/{vocero['id']}",
        headers=admin_headers,
        json={"activo": False},
    )
    assert suspend.status_code == 200
    assert (
        client.post(
            "/auth/login",
            json={"username": "vocero_qa", "password": "temp_9999"},
        ).status_code
        == 401
    )


# ==========================================================================
# 2. REGLAS DEL DOMINIO CENSAL E INTEGRIDAD REFERENCIAL
# ==========================================================================
def test_bombona_27kg_es_rechazada(client, admin_headers):
    calle = client.post("/calles", headers=admin_headers, json={"nombre": "Calle Gas"})
    calle_id = calle.json()["id"]

    res = client.post(
        "/viviendas",
        headers=admin_headers,
        json={
            "calle_id": calle_id,
            "numero_casa": "99",
            "estado_inmueble": "Casa Habitada",
            "bombonas": [{"tipo_bombona": "27 kg", "cantidad": 1}],
        },
    )
    assert res.status_code == 422


def test_reglas_habitantes_jefe_unico_cedula_unica_y_restrict(
    client, admin_headers, vocero_headers
):
    calle_id, vivienda_id, familia_id = _crear_escenario_base(client, admin_headers)

    # Vocero sí puede registrar habitantes
    jefe = client.post(
        "/habitantes",
        headers=vocero_headers,
        json={
            "familia_id": familia_id,
            "es_jefe_familia": True,
            "nombres": "Carlos",
            "apellidos": "Acosta",
            "nacionalidad": "V",
            "cedula": "18555444",
            "fecha_nacimiento": "1985-05-10",
            "sexo": "M",
            "parentesco": "Jefe de Familia",
            "telefono": "0414-0001122",
            "salud": [
                {
                    "condicion": "Hipertensión",
                    "tratamiento": "Losartán 50mg",
                    "es_prioritario": True,
                }
            ],
            "misiones": [],
        },
    )
    assert jefe.status_code in (200, 201), jefe.text

    # No permite un segundo jefe de familia en el mismo núcleo
    segundo_jefe = client.post(
        "/habitantes",
        headers=vocero_headers,
        json={
            "familia_id": familia_id,
            "es_jefe_familia": True,
            "nombres": "Ana",
            "apellidos": "Acosta",
            "nacionalidad": "V",
            "cedula": "19555444",
            "fecha_nacimiento": "1988-03-12",
            "sexo": "F",
            "parentesco": "Cónyuge",
        },
    )
    assert segundo_jefe.status_code == 400

    # No permite cédula duplicada
    cedula_dup = client.post(
        "/habitantes",
        headers=vocero_headers,
        json={
            "familia_id": familia_id,
            "es_jefe_familia": False,
            "nombres": "Luis",
            "apellidos": "Acosta",
            "nacionalidad": "V",
            "cedula": "18555444",
            "fecha_nacimiento": "1992-01-20",
            "sexo": "M",
            "parentesco": "Hermano",
        },
    )
    assert cedula_dup.status_code == 400

    # Menor de edad sin cédula sí se permite
    menor = client.post(
        "/habitantes",
        headers=vocero_headers,
        json={
            "familia_id": familia_id,
            "es_jefe_familia": False,
            "nombres": "Mateo",
            "apellidos": "Acosta",
            "nacionalidad": None,
            "cedula": None,
            "fecha_nacimiento": "2018-07-04",
            "sexo": "M",
            "parentesco": "Hijo",
        },
    )
    assert menor.status_code in (200, 201), menor.text

    # Filtro de prioritarios y estadísticas
    prio_list = client.get(
        "/habitantes?solo_prioritarios=true", headers=vocero_headers
    ).json()
    assert len(prio_list) == 1
    assert prio_list[0]["nombres"] == "Carlos"

    stats = client.get("/estadisticas", headers=vocero_headers).json()
    assert stats["total_habitantes"] == 2
    assert stats["casos_prioritarios"] == 1
    assert stats["bombonas_por_tipo"] == {"10 kg": 1, "18 kg": 2, "43 kg": 1}

    # Integridad referencial RESTRICT: no se puede borrar con hijos activos
    assert client.delete(f"/familias/{familia_id}", headers=admin_headers).status_code in (400, 409)
    assert client.delete(f"/viviendas/{vivienda_id}", headers=admin_headers).status_code in (400, 409)
    assert client.delete(f"/calles/{calle_id}", headers=admin_headers).status_code in (400, 409)


# ==========================================================================
# 3. REPORTES PDF, EXCEL DE 5 HOJAS Y RESPALDO SQLITE
# ==========================================================================
def test_generacion_pdf_excel_y_respaldo(client, admin_headers, vocero_headers):
    _, _, familia_id = _crear_escenario_base(client, admin_headers)

    hab_res = client.post(
        "/habitantes",
        headers=admin_headers,
        json={
            "familia_id": familia_id,
            "es_jefe_familia": True,
            "nombres": "María",
            "apellidos": "González",
            "nacionalidad": "V",
            "cedula": "15222333",
            "fecha_nacimiento": "1960-02-14",
            "sexo": "F",
            "parentesco": "Jefe de Familia",
            "salud": [
                {
                    "condicion": "Diabetes",
                    "tratamiento": "Metformina",
                    "es_prioritario": True,
                }
            ],
        },
    )
    assert hab_res.status_code in (200, 201), hab_res.text
    hab_id = hab_res.json()["id"]

    # Constancia PDF y Ficha Familiar PDF
    pdf_const = client.get(
        f"/documentos/constancia/{hab_id}?motivo=Tramite+bancario",
        headers=vocero_headers,
    )
    assert pdf_const.status_code == 200
    assert pdf_const.content.startswith(b"%PDF-")

    pdf_ficha = client.get(
        f"/documentos/ficha-familiar/{familia_id}",
        headers=vocero_headers,
    )
    assert pdf_ficha.status_code == 200
    assert pdf_ficha.content.startswith(b"%PDF-")

    # Excel integral de 5 hojas (sin columna de 27 kg)
    xlsx_res = client.get("/exportar/excel", headers=vocero_headers)
    assert xlsx_res.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == [
        "Resumen General",
        "Cuaderno Descriptivo",
        "Padrón Habitantes",
        "Viviendas y Servicios",
        "Casos Prioritarios",
    ]
    viv_headers = [cell.value for cell in wb["Viviendas y Servicios"][1]]
    assert "Gas 27 kg" not in viv_headers
    assert "Gas 10 kg" in viv_headers
    assert "Gas 18 kg" in viv_headers
    assert "Gas 43 kg" in viv_headers

    # Respaldo SQLite válido para admin
    backup_res = client.get("/exportar/respaldo-bd", headers=admin_headers)
    assert backup_res.status_code == 200
    assert backup_res.content.startswith(b"SQLite format 3\x00")