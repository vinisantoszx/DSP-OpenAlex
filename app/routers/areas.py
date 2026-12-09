from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.area import (
    AreaPesquisaAtualizacao,
    AreaPesquisaCriacao,
    AreaPesquisaLeitura,
    PaginaAreasPesquisa,
)
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    object_id,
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


@router.get("/{area_id}", response_model=AreaPesquisaLeitura)
def buscar_area_pesquisa(area_id: str, db: Database = Depends(get_db)):
    oid = object_id(area_id)
    doc = db.areas_pesquisa.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Área de pesquisa não encontrada.")
    return serializar_documento(doc)


@router.get("/{area_id}/artigos")
def listar_artigos_da_area(
    area_id: str,
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    oid = object_id(area_id)
    area = db.areas_pesquisa.find_one({"_id": oid}, {"_id": 1})
    if area is None:
        raise HTTPException(status_code=404, detail="Área de pesquisa não encontrada.")

    filtro_artigos = {"area_ids": oid}
    total = db.artigos.count_documents(filtro_artigos)
    pular = (pagina - 1) * limite

    cursor = (
        db.artigos.find(filtro_artigos)
        .sort([("data_publicacao", DESCENDING), ("citacoes", DESCENDING), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    artigos = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=artigos)


@router.patch("/{area_id}", response_model=AreaPesquisaLeitura)
def atualizar_area_pesquisa(
    area_id: str,
    dados: AreaPesquisaAtualizacao,
    db: Database = Depends(get_db),
):
    oid = object_id(area_id)
    alteracoes = dados.model_dump(exclude_unset=True)

    if not alteracoes:
        raise HTTPException(
            status_code=422,
            detail="Informe pelo menos um campo para atualizar.",
        )

    resultado = db.areas_pesquisa.update_one({"_id": oid}, {"$set": alteracoes})
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Área de pesquisa não encontrada.")

    atualizado = db.areas_pesquisa.find_one({"_id": oid})
    return serializar_documento(atualizado)


@router.delete("/{area_id}", status_code=204)
def deletar_area_pesquisa(area_id: str, db: Database = Depends(get_db)):
    oid = object_id(area_id)
    area = db.areas_pesquisa.find_one({"_id": oid}, {"_id": 1})
    if area is None:
        raise HTTPException(status_code=404, detail="Área de pesquisa não encontrada.")

    dependentes = db.artigos.count_documents({"area_ids": oid, "ativo": True})
    if dependentes > 0:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Não é possível excluir a área de pesquisa pois existem {dependentes} "
                "artigo(s) ativo(s) vinculado(s) a ela."
            ),
        )

    db.areas_pesquisa.delete_one({"_id": oid})
    return Response(status_code=204)
