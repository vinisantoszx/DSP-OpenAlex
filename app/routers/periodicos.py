from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.periodico import (
    PaginaPeriodicos,
    PeriodicoAtualizacao,
    PeriodicoCriacao,
    PeriodicoLeitura,
)
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    object_id,
    paginar_resultado,
    serializar_documento,
)

router = APIRouter(prefix="/periodicos", tags=["Periódicos"])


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


@router.post("", response_model=PeriodicoLeitura, status_code=201)
def criar_periodico(dados: PeriodicoCriacao, db: Database = Depends(get_db)):
    documento = dados.model_dump()
    documento["openalex_id"] = gerar_openalex_id_manual()

    try:
        resultado = db.periodicos.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe um periódico cadastrado com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)


@router.get("", response_model=PaginaPeriodicos)
def listar_periodicos(
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    nome: str | None = Query(default=None),
    editora: str | None = Query(default=None),
    issn_l: str | None = Query(default=None),
    tipo: str | None = Query(default=None),
    pais_codigo: str | None = Query(default=None, min_length=2, max_length=2),
    acesso_aberto: bool | None = Query(default=None),
    indexado_doaj: bool | None = Query(default=None),
    min_publicacoes: int | None = Query(default=None, ge=0),
    max_publicacoes: int | None = Query(default=None, ge=0),
    min_citacoes: int | None = Query(default=None, ge=0),
    max_citacoes: int | None = Query(default=None, ge=0),
    ativo: bool | None = Query(default=None),
    ordenar_por: Literal["nome", "total_publicacoes", "total_citacoes", "tipo"] = Query(default="nome"),
    ordem: Literal["asc", "desc"] = Query(default="asc"),
    db: Database = Depends(get_db),
):
    filtros: dict[str, Any] = {}

    if nome:
        filtros["nome"] = filtro_regex(nome)
    if editora:
        filtros["editora"] = filtro_regex(editora)
    if issn_l:
        filtros["issn_l"] = filtro_regex(issn_l, exato=True)
    if tipo:
        filtros["tipo"] = filtro_regex(tipo, exato=True)
    if pais_codigo:
        filtros["pais_codigo"] = pais_codigo.strip().upper()
    if acesso_aberto is not None:
        filtros["acesso_aberto"] = acesso_aberto
    if indexado_doaj is not None:
        filtros["indexado_doaj"] = indexado_doaj

    filtro_pub = _montar_filtro_intervalo(min_publicacoes, max_publicacoes, "publicacoes")
    if filtro_pub is not None:
        filtros["total_publicacoes"] = filtro_pub

    filtro_cit = _montar_filtro_intervalo(min_citacoes, max_citacoes, "citacoes")
    if filtro_cit is not None:
        filtros["total_citacoes"] = filtro_cit

    if ativo is not None:
        filtros["ativo"] = ativo

    total = db.periodicos.count_documents(filtros)
    direcao = ASCENDING if ordem == "asc" else DESCENDING
    pular = (pagina - 1) * limite

    cursor = (
        db.periodicos.find(filtros)
        .sort([(ordenar_por, direcao), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    itens = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=itens)


@router.get("/{periodico_id}", response_model=PeriodicoLeitura)
def buscar_periodico(periodico_id: str, db: Database = Depends(get_db)):
    oid = object_id(periodico_id)
    doc = db.periodicos.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Periódico não encontrado.")
    return serializar_documento(doc)


@router.get("/{periodico_id}/artigos")
def listar_artigos_do_periodico(
    periodico_id: str,
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    oid = object_id(periodico_id)
    periodico = db.periodicos.find_one({"_id": oid}, {"_id": 1})
    if periodico is None:
        raise HTTPException(status_code=404, detail="Periódico não encontrado.")

    filtro_artigos = {"periodico_id": oid}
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


@router.patch("/{periodico_id}", response_model=PeriodicoLeitura)
def atualizar_periodico(
    periodico_id: str,
    dados: PeriodicoAtualizacao,
    db: Database = Depends(get_db),
):
    oid = object_id(periodico_id)
    alteracoes = dados.model_dump(exclude_unset=True)

    if not alteracoes:
        raise HTTPException(
            status_code=422,
            detail="Informe pelo menos um campo para atualizar.",
        )

    resultado = db.periodicos.update_one({"_id": oid}, {"$set": alteracoes})
    if resultado.matched_count == 0:
        raise HTTPException(status_code=404, detail="Periódico não encontrado.")

    atualizado = db.periodicos.find_one({"_id": oid})
    return serializar_documento(atualizado)


@router.delete("/{periodico_id}", status_code=204)
def deletar_periodico(periodico_id: str, db: Database = Depends(get_db)):
    oid = object_id(periodico_id)
    periodico = db.periodicos.find_one({"_id": oid}, {"_id": 1})
    if periodico is None:
        raise HTTPException(status_code=404, detail="Periódico não encontrado.")

    dependentes = db.artigos.count_documents({"periodico_id": oid, "ativo": True})
    if dependentes > 0:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Não é possível excluir o periódico pois existem {dependentes} "
                "artigo(s) ativo(s) vinculado(s) a ele."
            ),
        )

    db.periodicos.delete_one({"_id": oid})
    return Response(status_code=204)
