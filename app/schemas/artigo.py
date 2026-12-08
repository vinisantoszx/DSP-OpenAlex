from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

TituloArtigo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
TextoCurto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
TagTexto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class AcessoAbertoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_oa: bool = False
    status_oa: TextoCurto = "closed"
    url_acesso: str | None = Field(default=None, max_length=500)
    em_repositorio: bool = False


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