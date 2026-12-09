from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.area import AreaPesquisaCriacao, AreaPesquisaLeitura, PaginaAreasPesquisa
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    paginar_resultado,
    serializar_documento,
)

router = APIRouter(prefix="/areas-pesquisa", tags=["Áreas de Pesquisa"])


def _montar_filtro_intervalo(
    minimo: int | None,
    maximo: int | None,
    nome_campo: str,
) -> dict[str, int] | None:
    if minimo is not None and maximo is not None and maximo < minimo:
        raise HTTPException(
            status_code=422,
            detail=f"O valor máximo de '{nome_campo}' deve ser maior ou igual ao mínimo.",
        )

    condicao: dict[str, int] = {}
    if minimo is not None:
        condicao["$gte"] = minimo
    if maximo is not None:
        condicao["$lte"] = maximo
    return condicao or None


@router.post("", response_model=AreaPesquisaLeitura, status_code=201)
def criar_area_pesquisa(dados: AreaPesquisaCriacao, db: Database = Depends(get_db)):
    documento = dados.model_dump()
    documento["openalex_id"] = gerar_openalex_id_manual()

    try:
        resultado = db.areas_pesquisa.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe uma área de pesquisa cadastrada com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)


@router.get("", response_model=PaginaAreasPesquisa)
def listar_areas_pesquisa(
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    nome: str | None = Query(default=None),
    dominio: str | None = Query(default=None),
    campo: str | None = Query(default=None),
    subcampo: str | None = Query(default=None),
    palavra_chave: str | None = Query(default=None),
    min_trabalhos: int | None = Query(default=None, ge=0),
    max_trabalhos: int | None = Query(default=None, ge=0),
    min_citacoes: int | None = Query(default=None, ge=0),
    max_citacoes: int | None = Query(default=None, ge=0),
    ativa: bool | None = Query(default=None),
    ordenar_por: Literal["nome", "campo", "total_trabalhos", "total_citacoes"] = Query(default="nome"),
    ordem: Literal["asc", "desc"] = Query(default="asc"),
    db: Database = Depends(get_db),
):
    filtros: dict[str, Any] = {}

    if nome:
        filtros["nome"] = filtro_regex(nome)
    if dominio:
        filtros["dominio"] = filtro_regex(dominio)
    if campo:
        filtros["campo"] = filtro_regex(campo)
    if subcampo:
        filtros["subcampo"] = filtro_regex(subcampo)
    if palavra_chave:
        filtros["palavras_chave"] = filtro_regex(palavra_chave)

    filtro_trab = _montar_filtro_intervalo(min_trabalhos, max_trabalhos, "trabalhos")
    if filtro_trab is not None:
        filtros["total_trabalhos"] = filtro_trab

    filtro_cit = _montar_filtro_intervalo(min_citacoes, max_citacoes, "citacoes")
    if filtro_cit is not None:
        filtros["total_citacoes"] = filtro_cit

    if ativa is not None:
        filtros["ativa"] = ativa

    total = db.areas_pesquisa.count_documents(filtros)
    direcao = ASCENDING if ordem == "asc" else DESCENDING
    pular = (pagina - 1) * limite

    cursor = (
        db.areas_pesquisa.find(filtros)
        .sort([(ordenar_por, direcao), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    itens = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=itens)
