from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NomeAutor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
NomeAlternativo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OrcidStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
IdReferencia = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]

CAMPOS_OBRIGATORIOS_METRICAS = {
    "indice_h",
    "indice_i10",
    "media_citacoes_2anos",
}

CAMPOS_OBRIGATORIOS_AUTOR = {
    "nome",
    "total_publicacoes",
    "total_citacoes",
    "nomes_alternativos",
    "metricas_impacto",
    "ativo",
}


class MetricasImpacto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indice_h: int = Field(default=0, ge=0)
    indice_i10: int = Field(default=0, ge=0)
    media_citacoes_2anos: float = Field(default=0.0, ge=0.0)


class AutorCriacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomeAutor
    orcid: OrcidStr | None = None
    instituicao_id: IdReferencia | None = None
    total_publicacoes: int = Field(default=0, ge=0)
    total_citacoes: int = Field(default=0, ge=0)
    nomes_alternativos: list[NomeAlternativo] = Field(default_factory=list)
    metricas_impacto: MetricasImpacto = Field(default_factory=MetricasImpacto)
    ativo: bool = True

    @field_validator("nomes_alternativos")
    @classmethod
    def deduplicar_nomes_alternativos(cls, valores: list[str]) -> list[str]:
        vistos: set[str] = set()
        resultado: list[str] = []
        for nome in valores:
            if nome not in vistos:
                vistos.add(nome)
                resultado.append(nome)
        return resultado


class MetricasImpactoAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indice_h: int | None = Field(default=None, ge=0)
    indice_i10: int | None = Field(default=None, ge=0)
    media_citacoes_2anos: float | None = Field(default=None, ge=0.0)

    @model_validator(mode="after")
    def validar_metricas_enviadas(self):
        enviados = self.model_dump(exclude_unset=True)
        if not enviados:
            raise ValueError("Informe pelo menos um campo em 'metricas_impacto'.")
        for campo in CAMPOS_OBRIGATORIOS_METRICAS:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo 'metricas_impacto.{campo}' não pode ser nulo.")
        return self


class AutorAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomeAutor | None = None
    orcid: OrcidStr | None = None
    instituicao_id: IdReferencia | None = None
    total_publicacoes: int | None = Field(default=None, ge=0)
    total_citacoes: int | None = Field(default=None, ge=0)
    nomes_alternativos: list[NomeAlternativo] | None = None
    metricas_impacto: MetricasImpactoAtualizacao | None = None
    ativo: bool | None = None

    @field_validator("nomes_alternativos")
    @classmethod
    def deduplicar_nomes_alternativos(cls, valores: list[str] | None) -> list[str] | None:
        if valores is None:
            return None
        vistos: set[str] = set()
        resultado: list[str] = []
        for nome in valores:
            if nome not in vistos:
                vistos.add(nome)
                resultado.append(nome)
        return resultado

    @model_validator(mode="after")
    def rejeitar_nulos_em_obrigatorios(self):
        enviados = self.model_dump(exclude_unset=True)
        for campo in CAMPOS_OBRIGATORIOS_AUTOR:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo '{campo}' não pode ser nulo.")
        return self


class AutorLeitura(BaseModel):
    id: str
    openalex_id: str
    nome: str
    orcid: str | None = None
    instituicao_id: str | None = None
    total_publicacoes: int
    total_citacoes: int
    nomes_alternativos: list[str] = Field(default_factory=list)
    metricas_impacto: MetricasImpacto
    ativo: bool


class PaginaAutores(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    dados: list[AutorLeitura]
