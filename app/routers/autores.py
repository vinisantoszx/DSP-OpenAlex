from typing import Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.autor import AutorAtualizacao, AutorCriacao, AutorLeitura, PaginaAutores
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    object_id,
    paginar_resultado,
    serializar_documento,
)

router = APIRouter(prefix="/autores", tags=["Autores"])


def _validar_instituicao_existente(db: Database, instituicao_id: str) -> ObjectId:
    oid = object_id(instituicao_id)
    if db.instituicoes.find_one({"_id": oid}, {"_id": 1}) is None:
        raise HTTPException(status_code=404, detail="Instituição informada não encontrada.")
    return oid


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


@router.post("", response_model=AutorLeitura, status_code=201)
def criar_autor(dados: AutorCriacao, db: Database = Depends(get_db)):
    documento = dados.model_dump()

    if documento["instituicao_id"] is not None:
        documento["instituicao_id"] = _validar_instituicao_existente(
            db,
            documento["instituicao_id"],
        )

    documento["openalex_id"] = gerar_openalex_id_manual()

    try:
        resultado = db.autores.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe um autor cadastrado com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)


@router.get("", response_model=PaginaAutores)
def listar_autores(
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    nome: str | None = Query(default=None),
    orcid: str | None = Query(default=None),
    instituicao_id: str | None = Query(default=None),
    min_publicacoes: int | None = Query(default=None, ge=0),
    max_publicacoes: int | None = Query(default=None, ge=0),
    min_citacoes: int | None = Query(default=None, ge=0),
    max_citacoes: int | None = Query(default=None, ge=0),
    min_indice_h: int | None = Query(default=None, ge=0),
    ativo: bool | None = Query(default=None),
    ordenar_por: Literal[
        "nome",
        "total_publicacoes",
        "total_citacoes",
        "metricas_impacto.indice_h",
    ] = Query(default="nome"),
    ordem: Literal["asc", "desc"] = Query(default="asc"),
    db: Database = Depends(get_db),
):
    filtros: dict[str, Any] = {}

    if nome:
        filtros["nome"] = filtro_regex(nome)
    if orcid:
        filtros["orcid"] = filtro_regex(orcid, exato=True)
    if instituicao_id:
        filtros["instituicao_id"] = object_id(instituicao_id)

    filtro_pub = _montar_filtro_intervalo(min_publicacoes, max_publicacoes, "publicacoes")
    if filtro_pub is not None:
        filtros["total_publicacoes"] = filtro_pub

    filtro_cit = _montar_filtro_intervalo(min_citacoes, max_citacoes, "citacoes")
    if filtro_cit is not None:
        filtros["total_citacoes"] = filtro_cit

    if min_indice_h is not None:
        filtros["metricas_impacto.indice_h"] = {"$gte": min_indice_h}
    if ativo is not None:
        filtros["ativo"] = ativo

    total = db.autores.count_documents(filtros)
    direcao = ASCENDING if ordem == "asc" else DESCENDING
    pular = (pagina - 1) * limite

    cursor = (
        db.autores.find(filtros)
        .sort([(ordenar_por, direcao), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    itens = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=itens)


@router.get("/{autor_id}", response_model=AutorLeitura)
def buscar_autor(autor_id: str, db: Database = Depends(get_db)):
    oid = object_id(autor_id)
    doc = db.autores.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Autor não encontrado.")
    return serializar_documento(doc)


@router.get("/{autor_id}/artigos")
def listar_artigos_do_autor(
    autor_id: str,
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    oid = object_id(autor_id)
    autor = db.autores.find_one({"_id": oid}, {"_id": 1})
    if autor is None:
        raise HTTPException(status_code=404, detail="Autor não encontrado.")

    filtro_artigos = {"autor_ids": oid}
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


@router.patch("/{autor_id}", response_model=AutorLeitura)
def atualizar_autor(
    autor_id: str,
    dados: AutorAtualizacao,
    db: Database = Depends(get_db),
):
    oid = object_id(autor_id)
    alteracoes = dados.model_dump(exclude_unset=True)

    if not alteracoes:
        raise HTTPException(
            status_code=422,
            detail="Informe pelo menos um campo para atualizar.",
        )

    if db.autores.find_one({"_id": oid}, {"_id": 1}) is None:
        raise HTTPException(status_code=404, detail="Autor não encontrado.")

    if "instituicao_id" in alteracoes and alteracoes["instituicao_id"] is not None:
        alteracoes["instituicao_id"] = _validar_instituicao_existente(
            db,
            alteracoes["instituicao_id"],
        )

    metricas = alteracoes.pop("metricas_impacto", None)
    if metricas is not None:
        for campo, valor in metricas.items():
            alteracoes[f"metricas_impacto.{campo}"] = valor

    db.autores.update_one({"_id": oid}, {"$set": alteracoes})
    atualizado = db.autores.find_one({"_id": oid})
    return serializar_documento(atualizado)


@router.delete("/{autor_id}", status_code=204)
def deletar_autor(autor_id: str, db: Database = Depends(get_db)):
    oid = object_id(autor_id)
    autor = db.autores.find_one({"_id": oid}, {"_id": 1})
    if autor is None:
        raise HTTPException(status_code=404, detail="Autor não encontrado.")

    dependentes = db.artigos.count_documents({"autor_ids": oid, "ativo": True})
    if dependentes > 0:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Não é possível excluir o autor pois existem {dependentes} "
                "artigo(s) ativo(s) vinculado(s) a ele."
            ),
        )

    db.autores.delete_one({"_id": oid})
    return Response(status_code=204)
