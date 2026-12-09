from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NomeArea = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]
HierarquiaArea = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
DescricaoArea = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
PalavraChave = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

CAMPOS_OBRIGATORIOS_AREA = {
    "nome",
    "dominio",
    "campo",
    "subcampo",
    "palavras_chave",
    "total_trabalhos",
    "total_citacoes",
    "ativa",
}


class AreaPesquisaCriacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomeArea
    dominio: HierarquiaArea
    campo: HierarquiaArea
    subcampo: HierarquiaArea
    descricao: DescricaoArea | None = None
    palavras_chave: list[PalavraChave] = Field(default_factory=list)
    total_trabalhos: int = Field(default=0, ge=0)
    total_citacoes: int = Field(default=0, ge=0)
    ativa: bool = True

    @field_validator("palavras_chave")
    @classmethod
    def deduplicar_palavras_chave(cls, valores: list[str]) -> list[str]:
        vistos: set[str] = set()
        resultado: list[str] = []
        for palavra in valores:
            if palavra not in vistos:
                vistos.add(palavra)
                resultado.append(palavra)
        return resultado


class AreaPesquisaAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: NomeArea | None = None
    dominio: HierarquiaArea | None = None
    campo: HierarquiaArea | None = None
    subcampo: HierarquiaArea | None = None
    descricao: DescricaoArea | None = None
    palavras_chave: list[PalavraChave] | None = None
    total_trabalhos: int | None = Field(default=None, ge=0)
    total_citacoes: int | None = Field(default=None, ge=0)
    ativa: bool | None = None

    @field_validator("palavras_chave")
    @classmethod
    def deduplicar_palavras_chave(cls, valores: list[str] | None) -> list[str] | None:
        if valores is None:
            return None
        vistos: set[str] = set()
        resultado: list[str] = []
        for palavra in valores:
            if palavra not in vistos:
                vistos.add(palavra)
                resultado.append(palavra)
        return resultado

    @model_validator(mode="after")
    def rejeitar_nulos_em_obrigatorios(self):
        enviados = self.model_dump(exclude_unset=True)
        for campo in CAMPOS_OBRIGATORIOS_AREA:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo '{campo}' não pode ser nulo.")
        return self


class AreaPesquisaLeitura(BaseModel):
    id: str
    openalex_id: str
    nome: str
    dominio: str
    campo: str
    subcampo: str
    descricao: str | None = None
    palavras_chave: list[str] = Field(default_factory=list)
    total_trabalhos: int
    total_citacoes: int
    ativa: bool


class PaginaAreasPesquisa(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    dados: list[AreaPesquisaLeitura]
