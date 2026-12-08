from pydantic import BaseModel


class MetadadosPaginacaoAnalise(BaseModel):
    total: int
    pagina: int
    limite: int
    total_paginas: int


class PublicacoesPorAno(BaseModel):
    ano_publicacao: int
    total_publicacoes: int
    total_citacoes: int
    media_citacoes: float


class InstituicaoAnalise(BaseModel):
    instituicao_id: str
    instituicao: str
    cidade: str | None = None
    estado_regiao: str | None = None
    total_publicacoes: int
    total_citacoes: int


class AutorAnalise(BaseModel):
    autor_id: str
    autor: str
    orcid: str | None = None
    instituicao: str | None = None
    indice_h: int | None = None
    total_publicacoes: int
    soma_citacoes_artigos: int


class PeriodicoAnalise(BaseModel):
    periodico_id: str
    periodico: str
    editora: str | None = None
    tipo: str
    acesso_aberto: bool
    total_publicacoes: int
    total_citacoes: int


class AreaPesquisaAnalise(BaseModel):
    area_id: str
    area: str
    campo: str
    subcampo: str
    total_publicacoes: int
    total_citacoes: int


class PaginaPublicacoesPorAno(MetadadosPaginacaoAnalise):
    dados: list[PublicacoesPorAno]


class PaginaInstituicoesAnalise(MetadadosPaginacaoAnalise):
    dados: list[InstituicaoAnalise]


class PaginaAutoresAnalise(MetadadosPaginacaoAnalise):
    dados: list[AutorAnalise]


class PaginaPeriodicosAnalise(MetadadosPaginacaoAnalise):
    dados: list[PeriodicoAnalise]


class PaginaAreasPesquisaAnalise(MetadadosPaginacaoAnalise):
    dados: list[AreaPesquisaAnalise]
