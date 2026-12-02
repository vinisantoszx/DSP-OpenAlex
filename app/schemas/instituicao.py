from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

TextoObrigatorio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
TipoInstituicao = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
CodigoPais = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2)]

CAMPOS_OBRIGATORIOS_INSTITUICAO = {
    "nome",
    "pais_codigo",
    "tipo",
    "total_publicacoes",
    "total_citacoes",
    "ativa",
}


class InstituicaoCriacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio
    ror: str | None = Field(default=None, max_length=200)
    pais_codigo: CodigoPais
    cidade: str | None = Field(default=None, max_length=120)
    estado_regiao: str | None = Field(default=None, max_length=120)
    tipo: TipoInstituicao
    site_oficial: str | None = Field(default=None, max_length=300)
    total_publicacoes: int = Field(default=0, ge=0)
    total_citacoes: int = Field(default=0, ge=0)
    ativa: bool = True

    @field_validator("pais_codigo")
    @classmethod
    def normalizar_pais(cls, valor: str) -> str:
        if not valor.isalpha():
            raise ValueError("O código do país deve conter apenas 2 letras (ex.: 'BR').")
        return valor.upper()


class InstituicaoAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: TextoObrigatorio | None = None
    ror: str | None = Field(default=None, max_length=200)
    pais_codigo: CodigoPais | None = None
    cidade: str | None = Field(default=None, max_length=120)
    estado_regiao: str | None = Field(default=None, max_length=120)
    tipo: TipoInstituicao | None = None
    site_oficial: str | None = Field(default=None, max_length=300)
    total_publicacoes: int | None = Field(default=None, ge=0)
    total_citacoes: int | None = Field(default=None, ge=0)
    ativa: bool | None = None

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
        for campo in CAMPOS_OBRIGATORIOS_INSTITUICAO:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo '{campo}' não pode ser nulo.")
        return self


class InstituicaoLeitura(BaseModel):
    id: str
    openalex_id: str
    nome: str
    ror: str | None = None
    pais_codigo: str
    cidade: str | None = None
    estado_regiao: str | None = None
    tipo: str
    site_oficial: str | None = None
    total_publicacoes: int
    total_citacoes: int
    ativa: bool


class PaginaInstituicoes(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    dados: list[InstituicaoLeitura]