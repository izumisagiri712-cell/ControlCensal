import re
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


def normalizar_documento(
    nacionalidad: Optional[str], cedula: Optional[str]
) -> tuple[Optional[str], Optional[str]]:
    """Limpia puntos/espacios de la cédula y extrae o asigna nacionalidad ('V' por defecto)."""
    if cedula is None or not cedula.strip():
        return None, None

    raw = cedula.strip().upper()
    nac = nacionalidad.strip().upper() if nacionalidad else None

    match = re.match(r"^([VE])[\s\-]*(.+)$", raw)
    if match:
        nac = nac or match.group(1)
        raw = match.group(2)

    solo_digitos = re.sub(r"[.\s\-]", "", raw)
    if not solo_digitos.isdigit() or not (4 <= len(solo_digitos) <= 12):
        raise ValueError("La cédula debe contener entre 4 y 12 dígitos válidos.")

    nac = nac or "V"
    if nac not in ("V", "E"):
        raise ValueError("La nacionalidad debe ser 'V' o 'E'.")
    return nac, solo_digitos


# --- Autenticación y Usuarios ---
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=100)


class UsuarioCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=100)
    nombre_completo: str = Field(default="", max_length=120)
    rol: Literal["admin", "vocero"] = "vocero"


class UsuarioOut(BaseModel):
    id: int
    username: str
    nombre_completo: str
    rol: str
    activo: bool


class UsuarioUpdate(BaseModel):
    nombre_completo: Optional[str] = Field(default=None, max_length=120)
    rol: Optional[Literal["admin", "vocero"]] = None
    activo: Optional[bool] = None


class PasswordChangeRequest(BaseModel):
    password_actual: str = Field(..., min_length=1, max_length=100)
    password_nueva: str = Field(..., min_length=4, max_length=100)


class PasswordResetRequest(BaseModel):
    password_nueva: str = Field(..., min_length=4, max_length=100)


# --- Configuración del Consejo Comunal ---
class ConfigComunidadOut(BaseModel):
    nombre_consejo: str
    rif: str
    sector: str
    parroquia: str
    municipio: str
    estado: str


class ConfigComunidadUpdate(BaseModel):
    nombre_consejo: Optional[str] = Field(default=None, min_length=2, max_length=150)
    rif: Optional[str] = Field(default=None, max_length=30)
    sector: Optional[str] = Field(default=None, max_length=120)
    parroquia: Optional[str] = Field(default=None, max_length=120)
    municipio: Optional[str] = Field(default=None, max_length=120)
    estado: Optional[str] = Field(default=None, max_length=80)


# --- Catálogos ---
class CalleCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str) -> str:
        return v.strip()


class CalleUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=2, max_length=100)
    activa: Optional[bool] = None


class CalleOut(BaseModel):
    id: int
    nombre: str
    activa: bool


class CentroVotacionCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=150)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str) -> str:
        return v.strip()


class CentroVotacionOut(BaseModel):
    id: int
    nombre: str


class MisionCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=120)
    tipo: Literal["Misión", "Pensión", "Programa"] = "Misión"

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str) -> str:
        return v.strip()


class MisionOut(BaseModel):
    id: int
    nombre: str
    tipo: str


# --- Viviendas y Bombonas ---
class BombonaItem(BaseModel):
    tipo_bombona: Literal["10 kg", "18 kg", "27 kg", "43 kg"]
    cantidad: int = Field(..., gt=0, le=50)


class ViviendaBase(BaseModel):
    calle_id: int = Field(..., gt=0)
    numero_casa: str = Field(..., min_length=1, max_length=20)
    estado_inmueble: Literal[
        "Casa Habitada", "Casa Deshabitada", "Terreno Baldío"
    ] = "Casa Habitada"
    documentos_casa: str = ""
    corpoelec_contrato: bool = False
    corpoelec_medidor: bool = False
    hidrofalcon_contrato: bool = False
    hidrofalcon_medidor: bool = False
    agua_cantidad_tanques: int = Field(default=0, ge=0)
    agua_litros_total: int = Field(default=0, ge=0)
    observaciones: str = ""


class ViviendaCreate(ViviendaBase):
    bombonas: list[BombonaItem] = Field(default_factory=list)

    @field_validator("bombonas")
    @classmethod
    def sin_tipos_repetidos(cls, v: list[BombonaItem]) -> list[BombonaItem]:
        tipos = [b.tipo_bombona for b in v]
        if len(tipos) != len(set(tipos)):
            raise ValueError("No repitas el mismo tamaño de bombona en una vivienda.")
        return v


class ViviendaUpdate(BaseModel):
    calle_id: Optional[int] = Field(default=None, gt=0)
    numero_casa: Optional[str] = Field(default=None, min_length=1, max_length=20)
    estado_inmueble: Optional[
        Literal["Casa Habitada", "Casa Deshabitada", "Terreno Baldío"]
    ] = None
    documentos_casa: Optional[str] = None
    corpoelec_contrato: Optional[bool] = None
    corpoelec_medidor: Optional[bool] = None
    hidrofalcon_contrato: Optional[bool] = None
    hidrofalcon_medidor: Optional[bool] = None
    agua_cantidad_tanques: Optional[int] = Field(default=None, ge=0)
    agua_litros_total: Optional[int] = Field(default=None, ge=0)
    observaciones: Optional[str] = None
    bombonas: Optional[list[BombonaItem]] = None

    @field_validator("bombonas")
    @classmethod
    def sin_tipos_repetidos(
        cls, v: Optional[list[BombonaItem]]
    ) -> Optional[list[BombonaItem]]:
        if v is not None:
            tipos = [b.tipo_bombona for b in v]
            if len(tipos) != len(set(tipos)):
                raise ValueError("No repitas el mismo tamaño de bombona en una vivienda.")
        return v


class ViviendaOut(ViviendaBase):
    id: int
    calle_nombre: Optional[str] = None
    bombonas: list[BombonaItem] = Field(default_factory=list)
    total_familias: int = 0
    total_habitantes: int = 0


# --- Familias ---
class FamiliaCreate(BaseModel):
    vivienda_id: int = Field(..., gt=0)
    nombre_nucleo: str = Field(..., min_length=2, max_length=100)
    observaciones: str = ""


class FamiliaUpdate(BaseModel):
    nombre_nucleo: Optional[str] = Field(default=None, min_length=2, max_length=100)
    observaciones: Optional[str] = None
    activa: Optional[bool] = None


class FamiliaOut(BaseModel):
    id: int
    vivienda_id: int
    nombre_nucleo: str
    observaciones: str
    activa: bool = True
    total_habitantes: int = 0


# --- Salud y Misiones del Habitante ---
class SaludItemIn(BaseModel):
    condicion: str = Field(..., min_length=1, max_length=150)
    tratamiento: str = Field(default="", max_length=250)
    es_prioritario: bool = True

    @field_validator("condicion")
    @classmethod
    def limpiar_condicion(cls, v: str) -> str:
        return v.strip()


class SaludItemOut(SaludItemIn):
    id: int


class HabitanteMisionIn(BaseModel):
    mision_id: int = Field(..., gt=0)
    observacion: str = Field(default="", max_length=150)


class HabitanteMisionOut(BaseModel):
    mision_id: int
    nombre: str
    tipo: str
    observacion: str = ""


# --- Habitantes ---
class HabitanteBase(BaseModel):
    familia_id: int = Field(..., gt=0)
    es_jefe_familia: bool = False
    nombres: str = Field(..., min_length=1, max_length=100)
    apellidos: str = Field(..., min_length=1, max_length=100)
    nacionalidad: Optional[Literal["V", "E"]] = None
    cedula: Optional[str] = Field(default=None, max_length=20)
    fecha_nacimiento: date
    sexo: Literal["M", "F"]
    parentesco: str = Field(default="Integrante", min_length=1, max_length=50)
    telefono: str = ""
    ocupacion: str = ""
    grado_instruccion: str = ""
    institucion_educativa: str = ""
    centro_votacion_id: Optional[int] = Field(default=None, gt=0)
    observacion_electoral: str = ""

    @field_validator("fecha_nacimiento")
    @classmethod
    def validar_fecha_no_futura(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("La fecha de nacimiento no puede ser futura.")
        return v

    @model_validator(mode="after")
    def validar_documento(self):
        self.nacionalidad, self.cedula = normalizar_documento(
            self.nacionalidad, self.cedula
        )
        return self


class HabitanteCreate(HabitanteBase):
    salud: list[SaludItemIn] = Field(default_factory=list)
    misiones: list[HabitanteMisionIn] = Field(default_factory=list)

    @field_validator("misiones")
    @classmethod
    def sin_misiones_repetidas(cls, v: list[HabitanteMisionIn]) -> list[HabitanteMisionIn]:
        ids = [m.mision_id for m in v]
        if len(ids) != len(set(ids)):
            raise ValueError("No repitas la misma misión para un habitante.")
        return v


class HabitanteUpdate(BaseModel):
    familia_id: Optional[int] = Field(default=None, gt=0)
    es_jefe_familia: Optional[bool] = None
    nombres: Optional[str] = Field(default=None, min_length=1, max_length=100)
    apellidos: Optional[str] = Field(default=None, min_length=1, max_length=100)
    nacionalidad: Optional[Literal["V", "E"]] = None
    cedula: Optional[str] = Field(default=None, max_length=20)
    fecha_nacimiento: Optional[date] = None
    sexo: Optional[Literal["M", "F"]] = None
    parentesco: Optional[str] = None
    telefono: Optional[str] = None
    ocupacion: Optional[str] = None
    grado_instruccion: Optional[str] = None
    institucion_educativa: Optional[str] = None
    centro_votacion_id: Optional[int] = Field(default=None, gt=0)
    observacion_electoral: Optional[str] = None
    activo: Optional[bool] = None
    salud: Optional[list[SaludItemIn]] = None
    misiones: Optional[list[HabitanteMisionIn]] = None

    @field_validator("fecha_nacimiento")
    @classmethod
    def validar_fecha_no_futura(cls, v: Optional[date]) -> Optional[date]:
        if v is not None and v > date.today():
            raise ValueError("La fecha de nacimiento no puede ser futura.")
        return v

    @field_validator("misiones")
    @classmethod
    def sin_misiones_repetidas(
        cls, v: Optional[list[HabitanteMisionIn]]
    ) -> Optional[list[HabitanteMisionIn]]:
        if v is not None:
            ids = [m.mision_id for m in v]
            if len(ids) != len(set(ids)):
                raise ValueError("No repitas la misma misión para un habitante.")
        return v

    @model_validator(mode="after")
    def validar_documento(self):
        if "cedula" in self.model_fields_set:
            self.nacionalidad, self.cedula = normalizar_documento(
                self.nacionalidad, self.cedula
            )
            self.model_fields_set.add("nacionalidad")
        return self


class HabitanteOut(HabitanteBase):
    id: int
    edad: int
    cedula_completa: Optional[str] = None
    activo: bool = True
    vivienda_id: Optional[int] = None
    calle_id: Optional[int] = None
    nombre_nucleo: Optional[str] = None
    numero_casa: Optional[str] = None
    calle_nombre: Optional[str] = None
    centro_votacion_nombre: Optional[str] = None
    salud: list[SaludItemOut] = Field(default_factory=list)
    misiones: list[HabitanteMisionOut] = Field(default_factory=list)
    es_prioritario: bool = False