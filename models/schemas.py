from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=100)


class UsuarioCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=100)
    rol: Literal["admin", "vocero"] = "vocero"


class UsuarioOut(BaseModel):
    id: int
    username: str
    rol: str


class CalleCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre(cls, v: str) -> str:
        return v.strip()


class CalleOut(BaseModel):
    id: int
    nombre: str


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
    gas_tipo_bombona: Literal["10 kg", "18 kg", "43 kg", "Ninguno"] = "Ninguno"
    gas_cantidad: int = Field(default=0, ge=0)
    agua_cantidad_tanques: int = Field(default=0, ge=0)
    agua_litros_total: int = Field(default=0, ge=0)


class ViviendaCreate(ViviendaBase):
    pass


class ViviendaUpdate(BaseModel):
    estado_inmueble: Optional[
        Literal["Casa Habitada", "Casa Deshabitada", "Terreno Baldío"]
    ] = None
    documentos_casa: Optional[str] = None
    corpoelec_contrato: Optional[bool] = None
    corpoelec_medidor: Optional[bool] = None
    hidrofalcon_contrato: Optional[bool] = None
    hidrofalcon_medidor: Optional[bool] = None
    gas_tipo_bombona: Optional[Literal["10 kg", "18 kg", "43 kg", "Ninguno"]] = None
    gas_cantidad: Optional[int] = Field(default=None, ge=0)
    agua_cantidad_tanques: Optional[int] = Field(default=None, ge=0)
    agua_litros_total: Optional[int] = Field(default=None, ge=0)


class ViviendaOut(ViviendaBase):
    id: int
    calle_nombre: Optional[str] = None


class FamiliaCreate(BaseModel):
    vivienda_id: int = Field(..., gt=0)
    nombre_nucleo: str = Field(..., min_length=2, max_length=100)
    observaciones: str = ""


class FamiliaUpdate(BaseModel):
    nombre_nucleo: Optional[str] = Field(default=None, min_length=2, max_length=100)
    observaciones: Optional[str] = None


class FamiliaOut(BaseModel):
    id: int
    vivienda_id: int
    nombre_nucleo: str
    observaciones: str


class HabitanteBase(BaseModel):
    familia_id: int = Field(..., gt=0)
    es_jefe_familia: bool = False
    nombres: str = Field(..., min_length=1, max_length=100)
    apellidos: str = Field(..., min_length=1, max_length=100)
    cedula: Optional[str] = Field(default=None, max_length=20)
    fecha_nacimiento: date
    sexo: Literal["M", "F"]
    parentesco: str = Field(default="Integrante", min_length=1, max_length=50)
    telefono: str = ""
    ocupacion: str = ""
    grado_instruccion: str = ""
    institucion_educativa: str = ""
    condicion_salud: str = "Sano"
    tratamiento_medicamentos: str = ""
    mision_pension: str = ""
    centro_votacion: str = ""
    observacion_electoral: str = ""

    @field_validator("cedula")
    @classmethod
    def normalizar_cedula(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        limpia = v.strip()
        return limpia if limpia else None

    @field_validator("fecha_nacimiento")
    @classmethod
    def validar_fecha_no_futura(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("La fecha de nacimiento no puede ser futura.")
        return v


class HabitanteCreate(HabitanteBase):
    pass


class HabitanteUpdate(BaseModel):
    es_jefe_familia: Optional[bool] = None
    nombres: Optional[str] = Field(default=None, min_length=1, max_length=100)
    apellidos: Optional[str] = Field(default=None, min_length=1, max_length=100)
    cedula: Optional[str] = Field(default=None, max_length=20)
    fecha_nacimiento: Optional[date] = None
    sexo: Optional[Literal["M", "F"]] = None
    parentesco: Optional[str] = None
    telefono: Optional[str] = None
    ocupacion: Optional[str] = None
    grado_instruccion: Optional[str] = None
    institucion_educativa: Optional[str] = None
    condicion_salud: Optional[str] = None
    tratamiento_medicamentos: Optional[str] = None
    mision_pension: Optional[str] = None
    centro_votacion: Optional[str] = None
    observacion_electoral: Optional[str] = None


class HabitanteOut(HabitanteBase):
    id: int
    edad: int
    nombre_nucleo: Optional[str] = None
    numero_casa: Optional[str] = None
    calle_nombre: Optional[str] = None
