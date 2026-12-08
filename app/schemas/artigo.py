from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

TituloArtigo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
TextoCurto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
TagTexto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

CAMPOS_OBRIGATORIOS_ARTIGO = {
    "titulo",
    "ano_publicacao",
    "data_publicacao",
    "citacoes",
    "tipo",
    "autor_ids",
    "area_ids",
    "acesso_aberto",
    "palavras_chave",
    "ativo",
}

CAMPOS_OBRIGATORIOS_ACESSO_ABERTO = {
    "is_oa",
    "status_oa",
    "em_repositorio",
}


class AcessoAbertoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_oa: bool = False
    status_oa: TextoCurto = "closed"
    url_acesso: str | None = Field(default=None, max_length=500)
    em_repositorio: bool = False


class AcessoAbertoAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_oa: bool | None = None
    status_oa: TextoCurto | None = None
    url_acesso: str | None = Field(default=None, max_length=500)
    em_repositorio: bool | None = None

    @model_validator(mode="after")
    def rejeitar_nulos_em_obrigatorios(self):
        enviados = self.model_dump(exclude_unset=True)
        for campo in CAMPOS_OBRIGATORIOS_ACESSO_ABERTO:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo 'acesso_aberto.{campo}' não pode ser nulo.")
        return self


class AcessoAbertoLeitura(BaseModel):
    is_oa: bool
    status_oa: str
    url_acesso: str | None = None
    em_repositorio: bool


class ArtigoCriacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doi: str | None = Field(default=None, max_length=200)
    titulo: TituloArtigo
    ano_publicacao: int = Field(ge=1900, le=2100)
    data_publicacao: date
    citacoes: int = Field(default=0, ge=0)
    idioma: str | None = Field(default=None, min_length=2, max_length=10)
    tipo: TextoCurto = "article"
    periodico_id: str | None = None
    autor_ids: list[str] = Field(default_factory=list)
    area_ids: list[str] = Field(default_factory=list)
    acesso_aberto: AcessoAbertoEntrada = Field(default_factory=AcessoAbertoEntrada)
    palavras_chave: list[TagTexto] = Field(default_factory=list)
    ativo: bool = True

    @model_validator(mode="after")
    def validar_consistencia_ano(self):
        if self.data_publicacao.year != self.ano_publicacao:
            raise ValueError("O campo 'ano_publicacao' deve corresponder ao ano de 'data_publicacao'.")
        return self


class ArtigoAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doi: str | None = Field(default=None, max_length=200)
    titulo: TituloArtigo | None = None
    ano_publicacao: int | None = Field(default=None, ge=1900, le=2100)
    data_publicacao: date | None = None
    citacoes: int | None = Field(default=None, ge=0)
    idioma: str | None = Field(default=None, min_length=2, max_length=10)
    tipo: TextoCurto | None = None
    periodico_id: str | None = None
    autor_ids: list[str] | None = None
    area_ids: list[str] | None = None
    acesso_aberto: AcessoAbertoAtualizacao | None = None
    palavras_chave: list[TagTexto] | None = None
    ativo: bool | None = None

    @model_validator(mode="after")
    def validar_atualizacao(self):
        enviados = self.model_dump(exclude_unset=True)
        for campo in CAMPOS_OBRIGATORIOS_ARTIGO:
            if campo in enviados and enviados[campo] is None:
                raise ValueError(f"O campo '{campo}' não pode ser nulo.")
        if self.data_publicacao is not None and self.ano_publicacao is not None:
            if self.data_publicacao.year != self.ano_publicacao:
                raise ValueError("O campo 'ano_publicacao' deve corresponder ao ano de 'data_publicacao'.")
        return self


class ArtigoLeitura(BaseModel):
    id: str
    openalex_id: str
    doi: str | None = None
    titulo: str
    ano_publicacao: int
    data_publicacao: datetime
    citacoes: int
    idioma: str | None = None
    tipo: str
    periodico_id: str | None = None
    autor_ids: list[str] = Field(default_factory=list)
    area_ids: list[str] = Field(default_factory=list)
    acesso_aberto: AcessoAbertoLeitura
    palavras_chave: list[str] = Field(default_factory=list)
    ativo: bool


class PaginaArtigos(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int
    dados: list[ArtigoLeitura]


class AtualizacaoLoteArtigos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ano_publicacao: int | None = Field(default=None, ge=1900, le=2100)
    tipo: TextoCurto | None = None
    is_oa: bool | None = None
    ativo_filtro: bool | None = None
    novo_ativo: bool | None = None
    nova_palavra_chave: TagTexto | None = None

    @model_validator(mode="after")
    def validar_criterios_e_alteracoes(self):
        if (
            self.ano_publicacao is None
            and self.tipo is None
            and self.is_oa is None
            and self.ativo_filtro is None
        ):
            raise ValueError("Informe pelo menos um critério de filtro para atualização em lote.")
        if self.novo_ativo is None and self.nova_palavra_chave is None:
            raise ValueError("Informe 'novo_ativo' ou 'nova_palavra_chave' para aplicar em lote.")
        return self


class ResultadoLoteArtigos(BaseModel):
    documentos_encontrados: int
    documentos_modificados: int