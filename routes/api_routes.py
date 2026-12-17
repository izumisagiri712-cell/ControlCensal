from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status
from models.schemas import (
    CalleCreate,
    CalleOut,
    FamiliaCreate,
    FamiliaOut,
    FamiliaUpdate,
    HabitanteCreate,
    HabitanteOut,
    HabitanteUpdate,
    LoginRequest,
    UsuarioCreate,
    UsuarioOut,
    ViviendaCreate,
    ViviendaOut,
    ViviendaUpdate,
)
from services import auth_service, habitante_service, vivienda_service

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
    return {"mensaje": "Inicio de sesión exitoso", "usuario": user}


@router.get("/auth/usuarios", response_model=list[UsuarioOut], tags=["Autenticación"])
def listar_usuarios():
    return auth_service.listar_usuarios()


@router.post(
    "/auth/usuarios",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Autenticación"],
)
def crear_usuario(payload: UsuarioCreate):
    try:
        return auth_service.crear_usuario(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# --- Calles ---
@router.get("/calles", response_model=list[CalleOut], tags=["Calles"])
def listar_calles():
    return vivienda_service.listar_calles()


@router.post(
    "/calles",
    response_model=CalleOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Calles"],
)
def crear_calle(payload: CalleCreate):
    try:
        return vivienda_service.crear_calle(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/calles/{calle_id}", tags=["Calles"])
def eliminar_calle(calle_id: int):
    if not vivienda_service.eliminar_calle(calle_id):
        raise HTTPException(status_code=404, detail="Calle no encontrada.")
    return {"eliminado": True}


# --- Viviendas ---
@router.get("/viviendas", response_model=list[ViviendaOut], tags=["Viviendas"])
def listar_viviendas(calle_id: Optional[int] = Query(default=None)):
    return vivienda_service.listar_viviendas(calle_id=calle_id)


@router.get("/viviendas/{vivienda_id}", response_model=ViviendaOut, tags=["Viviendas"])
def obtener_vivienda(vivienda_id: int):
    vivienda = vivienda_service.obtener_vivienda(vivienda_id)
    if not vivienda:
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return vivienda


@router.post(
    "/viviendas",
    response_model=ViviendaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Viviendas"],
)
def crear_vivienda(payload: ViviendaCreate):
    try:
        return vivienda_service.crear_vivienda(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/viviendas/{vivienda_id}", response_model=ViviendaOut, tags=["Viviendas"])
def actualizar_vivienda(vivienda_id: int, payload: ViviendaUpdate):
    vivienda = vivienda_service.actualizar_vivienda(vivienda_id, payload)
    if not vivienda:
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return vivienda


@router.delete("/viviendas/{vivienda_id}", tags=["Viviendas"])
def eliminar_vivienda(vivienda_id: int):
    if not vivienda_service.eliminar_vivienda(vivienda_id):
        raise HTTPException(status_code=404, detail="Vivienda no encontrada.")
    return {"eliminado": True}


# --- Familias ---
@router.get("/familias", response_model=list[FamiliaOut], tags=["Familias"])
def listar_familias(vivienda_id: Optional[int] = Query(default=None)):
    return habitante_service.listar_familias(vivienda_id=vivienda_id)


@router.post(
    "/familias",
    response_model=FamiliaOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Familias"],
)
def crear_familia(payload: FamiliaCreate):
    try:
        return habitante_service.crear_familia(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/familias/{familia_id}", response_model=FamiliaOut, tags=["Familias"])
def actualizar_familia(familia_id: int, payload: FamiliaUpdate):
    familia = habitante_service.actualizar_familia(familia_id, payload)
    if not familia:
        raise HTTPException(status_code=404, detail="Núcleo familiar no encontrado.")
    return familia


@router.delete("/familias/{familia_id}", tags=["Familias"])
def eliminar_familia(familia_id: int):
    if not habitante_service.eliminar_familia(familia_id):
        raise HTTPException(status_code=404, detail="Núcleo familiar no encontrado.")
    return {"eliminado": True}


# --- Habitantes ---
@router.get("/habitantes", response_model=list[HabitanteOut], tags=["Habitantes"])
def listar_habitantes(
    q: Optional[str] = Query(default=None, description="Buscar por nombre, apellido, cédula o calle"),
    calle_id: Optional[int] = Query(default=None),
    familia_id: Optional[int] = Query(default=None),
):
    return habitante_service.listar_habitantes(q=q, calle_id=calle_id, familia_id=familia_id)


@router.get("/habitantes/{habitante_id}", response_model=HabitanteOut, tags=["Habitantes"])
def obtener_habitante(habitante_id: int):
    habitante = habitante_service.obtener_habitante(habitante_id)
    if not habitante:
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return habitante


@router.post(
    "/habitantes",
    response_model=HabitanteOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Habitantes"],
)
def crear_habitante(payload: HabitanteCreate):
    try:
        return habitante_service.crear_habitante(payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.put("/habitantes/{habitante_id}", response_model=HabitanteOut, tags=["Habitantes"])
def actualizar_habitante(habitante_id: int, payload: HabitanteUpdate):
    try:
        habitante = habitante_service.actualizar_habitante(habitante_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not habitante:
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return habitante


@router.delete("/habitantes/{habitante_id}", tags=["Habitantes"])
def eliminar_habitante(habitante_id: int):
    if not habitante_service.eliminar_habitante(habitante_id):
        raise HTTPException(status_code=404, detail="Habitante no encontrado.")
    return {"eliminado": True}


# --- Estadísticas ---
@router.get("/estadisticas", tags=["Estadísticas"])
def obtener_estadisticas():
    return habitante_service.obtener_estadisticas()
