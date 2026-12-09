from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NomePeriodico = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
TipoPeriodico = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
IssnStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
EditoraStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
CodigoPais = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2)]

CAMPOS_OBRIGATORIOS_PERIODICO = {
    "nome",
    "tipo",
    "acesso_aberto",
    "indexado_doaj",
    "total_publicacoes",
    "total_citacoes",
    "ativo",
}


class PeriodicoCriacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomePeriodico
    issn_l: IssnStr | None = None
    editora: EditoraStr | None = None
    tipo: TipoPeriodico
    acesso_aberto: bool = False
    indexado_doaj: bool = False
    pais_codigo: CodigoPais | None = None
    total_publicacoes: int = Field(default=0, ge=0)
    total_citacoes: int = Field(default=0, ge=0)
    ativo: bool = True

    @field_validator("pais_codigo")
    @classmethod
    def normalizar_pais(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        if not valor.isalpha():
            raise ValueError("O código do país deve conter apenas 2 letras (ex.: 'BR').")
        return valor.upper()


class PeriodicoAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomePeriodico | None = None
    issn_l: IssnStr | None = None
    editora: EditoraStr | None = None
    tipo: TipoPeriodico | None = None
    acesso_aberto: bool | None = None
    indexado_doaj: bool | None = None
    pais_codigo: CodigoPais | None = None
    total_publicacoes: int | None = Field(default=None, ge=0)
    total_citacoes: int | None = Field(default=None, ge=0)
    ativo: bool | None = None

    @field_validator("pais_codigo")
    @classmethod
    def normalizar_pais(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        if not valor.isalpha():
            raise ValueError("O código do país deve conter apenas 2 letras (ex.: 'BR').")
        return valor.upper()

    @model_validator(mode="after")
    def rejeitar_nulos_em_obrigatorios(self):
        enviados = self.model_dump(exclude_unset=True)
        for campo in CAMPOS_OBRIGATORIOS_PERIODICO:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo '{campo}' não pode ser nulo.")
        return self


class PeriodicoLeitura(BaseModel):
    id: str
    openalex_id: str
    nome: str
    issn_l: str | None = None
    editora: str | None = None
    tipo: str
    acesso_aberto: bool
    indexado_doaj: bool
    pais_codigo: str | None = None
    total_publicacoes: int
    total_citacoes: int
    ativo: bool


class PaginaPeriodicos(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    dados: list[PeriodicoLeitura]
