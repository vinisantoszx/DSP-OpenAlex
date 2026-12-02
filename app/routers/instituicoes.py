from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.instituicao import (
    InstituicaoCriacao,
    InstituicaoLeitura,
    PaginaInstituicoes,
)
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    paginar_resultado,
    serializar_documento,
)

router = APIRouter(prefix="/instituicoes", tags=["Instituições"])


@router.post("", response_model=InstituicaoLeitura, status_code=201)
def criar_instituicao(dados: InstituicaoCriacao, db: Database = Depends(get_db)):
    documento = dados.model_dump()
    documento["openalex_id"] = gerar_openalex_id_manual()

    try:
        resultado = db.instituicoes.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe uma instituição cadastrada com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)


@router.get("", response_model=PaginaInstituicoes)
def listar_instituicoes(
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    nome: str | None = Query(default=None),
    pais_codigo: str | None = Query(default=None, min_length=2, max_length=2),
    tipo: str | None = Query(default=None),
    cidade: str | None = Query(default=None),
    min_publicacoes: int | None = Query(default=None, ge=0),
    ativa: bool | None = Query(default=None),
    ordenar_por: Literal["nome", "total_publicacoes", "total_citacoes", "pais_codigo"] = Query(default="nome"),
    ordem: Literal["asc", "desc"] = Query(default="asc"),
    db: Database = Depends(get_db),
):
    filtros: dict[str, Any] = {}

    if nome:
        filtros["nome"] = filtro_regex(nome)
    if pais_codigo:
        filtros["pais_codigo"] = pais_codigo.strip().upper()
    if tipo:
        filtros["tipo"] = filtro_regex(tipo, exato=True)
    if cidade:
        filtros["cidade"] = filtro_regex(cidade)
    if min_publicacoes is not None:
        filtros["total_publicacoes"] = {"$gte": min_publicacoes}
    if ativa is not None:
        filtros["ativa"] = ativa

    total = db.instituicoes.count_documents(filtros)
    direcao = ASCENDING if ordem == "asc" else DESCENDING
    pular = (pagina - 1) * limite

    cursor = (
        db.instituicoes.find(filtros)
        .sort([(ordenar_por, direcao), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    itens = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=itens)