from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from models.schemas import (
    CalleCreate,
    CalleOut,
    CalleUpdate,
    CentroVotacionCreate,
    CentroVotacionOut,
    ConfigComunidadOut,
    ConfigComunidadUpdate,
    FamiliaCreate,
    FamiliaOut,
    FamiliaUpdate,
    HabitanteCreate,
    HabitanteOut,
    HabitanteUpdate,
    LoginRequest,
    MisionCreate,
    MisionOut,
    UsuarioCreate,
    UsuarioOut,
    UsuarioUpdate,
    PasswordChangeRequest,
    PasswordResetRequest,
    ViviendaCreate,
    ViviendaOut,
    ViviendaUpdate,
)
from routes.deps import get_current_user, require_admin
from services import (
    auth_service,
    catalogo_service,
    document_service,
    export_service,
    habitante_service,
    vivienda_service,
)
from services.security import create_access_token

router = APIRouter()


# --- Auth ---
@router.post("/auth/login", tags=["Autenticación"])
def login(payload: LoginRequest):
    user = auth_service.autenticar_usuario(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas.",
        )
    token = create_access_token(user)
    return {
        "mensaje": "Inicio de sesión exitoso",
        "access_token": token,
        "token_type": "bearer",
        "usuario": user,
    }


@router.get("/auth/me", tags=["Autenticación"])
def obtener_sesion_actual(current_user: dict = Depends(get_current_user)):
    return current_user


@router.get(
    "/auth/usuarios",
    response_model=list[UsuarioOut],
    dependencies=[Depends(require_admin)],
    tags=["Autenticación"],
)
def listar_usuarios():
    return auth_service.listar_usuarios()


@router.post(
    "/auth/usuarios",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    tags=["Autenticación"],
)
def crear_usuario(payload: UsuarioCreate):
    try:
        return auth_service.crear_usuario(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
@router.put(
    "/auth/me/password",
    tags=["Autenticación"],
)
def cambiar_mi_password(
    payload: PasswordChangeRequest,
    current_user: dict = Depends(get_current_user),
):
    try:
        auth_service.cambiar_password_propia(
            current_user["id"], payload.password_actual, payload.password_nueva
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"mensaje": "Contraseña actualizada correctamente."}


@router.put(
    "/auth/usuarios/{user_id}",
    response_model=UsuarioOut,
    tags=["Autenticación"],
)
def actualizar_usuario(
    user_id: int,
    payload: UsuarioUpdate,
    current_user: dict = Depends(require_admin),
):
    try:
        updated = auth_service.actualizar_usuario(
            user_id, payload, actor_id=current_user["id"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return updated


@router.put(
    "/auth/usuarios/{user_id}/password",
    dependencies=[Depends(require_admin)],
    tags=["Autenticación"],
)
def resetear_password_usuario(user_id: int, payload: PasswordResetRequest):
    if not auth_service.resetear_password(user_id, payload.password_nueva):
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return {"mensaje": "Contraseña restablecida correctamente."}

# --- Configuración del Consejo Comunal ---
@router.get(
    "/config-comunidad",
    response_model=ConfigComunidadOut,
    dependencies=[Depends(get_current_user)],
    tags=["Configuración"],
)
def obtener_config_comunidad():
    return catalogo_service.obtener_config_comunidad()


@router.put(
    "/config-comunidad",
    response_model=ConfigComunidadOut,
    dependencies=[Depends(require_admin)],
    tags=["Configuración"],
)
def actualizar_config_comunidad(payload: ConfigComunidadUpdate):
    return catalogo_service.actualizar_config_comunidad(payload)


# --- Catálogos ---
@router.get(
    "/centros-votacion",
    response_model=list[CentroVotacionOut],
    dependencies=[Depends(get_current_user)],
    tags=["Catálogos"],
)
def listar_centros_votacion():
    return catalogo_service.listar_centros_votacion()


@router.post(
    "/centros-votacion",
    response_model=CentroVotacionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    tags=["Catálogos"],
)
def crear_centro_votacion(payload: CentroVotacionCreate):
    try:
        return catalogo_service.crear_centro_votacion(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete(
    "/centros-votacion/{cv_id}",
    dependencies=[Depends(require_admin)],
    tags=["Catálogos"],
)
def eliminar_centro_votacion(cv_id: int):
    if not catalogo_service.eliminar_centro_votacion(cv_id):
        raise HTTPException(status_code=404, detail="Centro de votación no encontrado.")
    return {"eliminado": True}


@router.get(
    "/misiones",
    response_model=list[MisionOut],
    dependencies=[Depends(get_current_user)],
    tags=["Catálogos"],
)
def listar_misiones():
    return catalogo_service.listar_misiones()


@router.post(
    "/misiones",
    response_model=MisionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    tags=["Catálogos"],
)
def crear_mision(payload: MisionCreate):
    try:
        return catalogo_service.crear_mision(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete(
    "/misiones/{mision_id}",
    dependencies=[Depends(require_admin)],
    tags=["Catálogos"],
)
def eliminar_mision(mision_id: int):
    try:
        eliminado = catalogo_service.eliminar_mision(mision_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if not eliminado:
        raise HTTPException(status_code=404, detail="Misión o pensión no encontrada.")
    return {"eliminado": True}


# --- Calles ---
@router.get(
    "/calles",
    response_model=list[CalleOut],
    dependencies=[Depends(get_current_user)],
    tags=["Calles"],
)
def listar_calles(solo_activas: bool = Query(default=True)):
    return vivienda_service.listar_calles(solo_activas=solo_activas)


@router.post(
    "/calles",
    response_model=CalleOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    tags=["Calles"],
)
def crear_calle(payload: CalleCreate):
    try:
        return vivienda_service.crear_calle(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put(
    "/calles/{calle_id}",
    response_model=CalleOut,
    dependencies=[Depends(require_admin)],
    tags=["Calles"],
)
def actualizar_calle(calle_id: int, payload: CalleUpdate):
    try:
        calle = vivienda_service.actualizar_calle(calle_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not calle:
        raise HTTPException(status_code=404, detail="Calle no encontrada.")
    return calle


@router.delete(
    "/calles/{calle_id}",
    dependencies=[Depends(require_admin)],
    tags=["Calles"],
)
def eliminar_calle(calle_id: int):
    try:
        eliminado = vivienda_service.eliminar_calle(calle_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if not eliminado:
        raise HTTPException(status_code=404, detail="Calle no encontrada.")
    return {"eliminado": True}


# --- Viviendas ---
@router.get(
    "/viviendas",
    response_model=list[ViviendaOut],
    dependencies=[Depends(get_current_user)],
    tags=["Viviendas"],
)
def listar_viviendas(calle_id: Optional[int] = Query(default=None)):
    return vivienda_service.listar_viviendas(calle_id=calle_id)


@router.get(
    "/viviendas/{vivienda_id}",
    response_model=ViviendaOut,
    dependencies=[Depends(get_current_user)],
    tags=["Viviendas"],
)
def obtener_vivienda(vivienda_id: int):
    vivienda = vivienda_service.obtener_vivienda(vivienda_id)
    if not vivienda:
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return vivienda


@router.post(
    "/viviendas",
    response_model=ViviendaOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
    tags=["Viviendas"],
)
def crear_vivienda(payload: ViviendaCreate):
    try:
        return vivienda_service.crear_vivienda(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put(
    "/viviendas/{vivienda_id}",
    response_model=ViviendaOut,
    dependencies=[Depends(get_current_user)],
    tags=["Viviendas"],
)
def actualizar_vivienda(vivienda_id: int, payload: ViviendaUpdate):
    try:
        vivienda = vivienda_service.actualizar_vivienda(vivienda_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not vivienda:
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return vivienda


@router.delete(
    "/viviendas/{vivienda_id}",
    dependencies=[Depends(require_admin)],
    tags=["Viviendas"],
)
def eliminar_vivienda(vivienda_id: int):
    try:
        eliminado = vivienda_service.eliminar_vivienda(vivienda_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if not eliminado:
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return {"eliminado": True}


# --- Familias ---
@router.get(
    "/familias",
    response_model=list[FamiliaOut],
    dependencies=[Depends(get_current_user)],
    tags=["Familias"],
)
def listar_familias(
    vivienda_id: Optional[int] = Query(default=None),
    solo_activas: bool = Query(default=True),
):
    return habitante_service.listar_familias(
        vivienda_id=vivienda_id, solo_activas=solo_activas
    )


@router.post(
    "/familias",
    response_model=FamiliaOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
    tags=["Familias"],
)
def crear_familia(payload: FamiliaCreate):
    try:
        return habitante_service.crear_familia(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put(
    "/familias/{familia_id}",
    response_model=FamiliaOut,
    dependencies=[Depends(get_current_user)],
    tags=["Familias"],
)
def actualizar_familia(familia_id: int, payload: FamiliaUpdate):
    familia = habitante_service.actualizar_familia(familia_id, payload)
    if not familia:
        raise HTTPException(status_code=404, detail="Núcleo familiar no encontrado.")
    return familia


@router.delete(
    "/familias/{familia_id}",
    dependencies=[Depends(require_admin)],
    tags=["Familias"],
)
def eliminar_familia(familia_id: int):
    try:
        eliminado = habitante_service.eliminar_familia(familia_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if not eliminado:
        raise HTTPException(status_code=404, detail="Núcleo familiar no encontrado.")
    return {"eliminado": True}


# --- Habitantes ---
@router.get(
    "/habitantes",
    response_model=list[HabitanteOut],
    dependencies=[Depends(get_current_user)],
    tags=["Habitantes"],
)
def listar_habitantes(
    q: Optional[str] = Query(
        default=None, description="Buscar por nombre, apellido, cédula o calle"
    ),
    calle_id: Optional[int] = Query(default=None),
    vivienda_id: Optional[int] = Query(default=None),
    familia_id: Optional[int] = Query(default=None),
    solo_jefes: bool = Query(default=False),
    solo_prioritarios: bool = Query(default=False),
    mision_id: Optional[int] = Query(default=None),
    incluir_inactivos: bool = Query(default=False),
):
    return habitante_service.listar_habitantes(
        q=q,
        calle_id=calle_id,
        vivienda_id=vivienda_id,
        familia_id=familia_id,
        solo_jefes=solo_jefes,
        solo_prioritarios=solo_prioritarios,
        mision_id=mision_id,
        incluir_inactivos=incluir_inactivos,
    )


@router.get(
    "/habitantes/{habitante_id}",
    response_model=HabitanteOut,
    dependencies=[Depends(get_current_user)],
    tags=["Habitantes"],
)
def obtener_habitante(habitante_id: int):
    habitante = habitante_service.obtener_habitante(habitante_id)
    if not habitante:
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return habitante


@router.post(
    "/habitantes",
    response_model=HabitanteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_user)],
    tags=["Habitantes"],
)
def crear_habitante(payload: HabitanteCreate):
    try:
        return habitante_service.crear_habitante(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put(
    "/habitantes/{habitante_id}",
    response_model=HabitanteOut,
    dependencies=[Depends(get_current_user)],
    tags=["Habitantes"],
)
def actualizar_habitante(habitante_id: int, payload: HabitanteUpdate):
    try:
        habitante = habitante_service.actualizar_habitante(habitante_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not habitante:
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return habitante


@router.delete(
    "/habitantes/{habitante_id}",
    dependencies=[Depends(require_admin)],
    tags=["Habitantes"],
)
def eliminar_habitante(habitante_id: int):
    if not habitante_service.eliminar_habitante(habitante_id):
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return {"eliminado": True}


# --- Estadísticas ---
@router.get(
    "/estadisticas",
    dependencies=[Depends(get_current_user)],
    tags=["Estadísticas"],
)
def obtener_estadisticas():
    return habitante_service.obtener_estadisticas()

# --- Documentos PDF y Exportación ---
@router.get(
    "/documentos/constancia/{habitante_id}",
    dependencies=[Depends(get_current_user)],
    tags=["Documentos y Exportación"],
)
def descargar_constancia_residencia(
    habitante_id: int,
    motivo: str = Query(default="", max_length=250),
):
    try:
        pdf_bytes, filename = document_service.generar_constancia_residencia(
            habitante_id=habitante_id, motivo=motivo
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/documentos/ficha-familiar/{familia_id}",
    dependencies=[Depends(get_current_user)],
    tags=["Documentos y Exportación"],
)
def descargar_ficha_familiar(familia_id: int):
    try:
        pdf_bytes, filename = document_service.generar_ficha_familiar(
            familia_id=familia_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/exportar/excel",
    dependencies=[Depends(get_current_user)],
    tags=["Documentos y Exportación"],
)
def descargar_excel_censo(calle_id: Optional[int] = Query(default=None)):
    try:
        xlsx_bytes, filename = export_service.generar_excel_censo(calle_id=calle_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/exportar/respaldo-bd",
    dependencies=[Depends(require_admin)],
    tags=["Documentos y Exportación"],
)
def descargar_respaldo_bd():
    db_bytes, filename = export_service.generar_respaldo_bd()
    return Response(
        content=db_bytes,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )