from datetime import date, datetime
from typing import Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.artigo import (
    ArtigoAtualizacao,
    ArtigoCriacao,
    ArtigoLeitura,
    AtualizacaoLoteArtigos,
    PaginaArtigos,
    ResultadoLoteArtigos,
)
from app.utils import (
    filtro_regex,
    gerar_openalex_id_manual,
    montar_filtro_data,
    object_id,
    paginar_resultado,
    serializar_documento,
)

router = APIRouter(prefix="/artigos", tags=["Artigos"])


def _converter_data_para_datetime(data: date) -> datetime:
    return datetime(data.year, data.month, data.day, 0, 0, 0)


def _validar_periodico(db: Database, periodico_id: str | None) -> ObjectId | None:
    if periodico_id is None:
        return None
    oid = object_id(periodico_id)
    if db.periodicos.find_one({"_id": oid}) is None:
        raise HTTPException(status_code=404, detail="Periódico não encontrado.")
    return oid


def _validar_lista_referencias(
    db: Database,
    colecao: str,
    ids_str: list[str],
    campo: str,
) -> list[ObjectId]:
    oids_unicos: list[ObjectId] = []
    vistos: set[ObjectId] = set()
    for item in ids_str:
        oid = object_id(item)
        if oid not in vistos:
            vistos.add(oid)
            oids_unicos.append(oid)

    if oids_unicos:
        encontrados = db[colecao].count_documents({"_id": {"$in": oids_unicos}})
        if encontrados != len(oids_unicos):
            raise HTTPException(
                status_code=404,
                detail=f"Um ou mais IDs informados em '{campo}' não foram encontrados.",
            )
    return oids_unicos


def _extrair_detalhes_plano(plano: dict[str, Any]) -> tuple[str, str | None]:
    atual = plano
    while isinstance(atual, dict):
        if "indexName" in atual:
            return atual.get("stage", "IXSCAN"), atual.get("indexName")
        if "inputStage" in atual:
            atual = atual["inputStage"]
        elif "inputStages" in atual and atual["inputStages"]:
            atual = atual["inputStages"][0]
        else:
            return atual.get("stage", "DESCONHECIDO"), None
    return "DESCONHECIDO", None


@router.post("", response_model=ArtigoLeitura, status_code=201)
def criar_artigo(dados: ArtigoCriacao, db: Database = Depends(get_db)):
    periodico_oid = _validar_periodico(db, dados.periodico_id)
    autor_oids = _validar_lista_referencias(db, "autores", dados.autor_ids, "autor_ids")
    area_oids = _validar_lista_referencias(db, "areas_pesquisa", dados.area_ids, "area_ids")

    documento = dados.model_dump()
    documento["openalex_id"] = gerar_openalex_id_manual()
    documento["data_publicacao"] = _converter_data_para_datetime(dados.data_publicacao)
    documento["periodico_id"] = periodico_oid
    documento["autor_ids"] = autor_oids
    documento["area_ids"] = area_oids

    try:
        resultado = db.artigos.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe um artigo cadastrado com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)


@router.get("", response_model=PaginaArtigos)
def listar_artigos(
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    busca: str | None = Query(default=None),
    titulo: str | None = Query(default=None),
    ano_publicacao: int | None = Query(default=None, ge=1900, le=2100),
    data_inicio: date | None = Query(default=None),
    data_fim: date | None = Query(default=None),
    citacoes_maior_que: int | None = Query(default=None, ge=0),
    citacoes_menor_que: int | None = Query(default=None, ge=1),
    tipos: list[str] | None = Query(default=None),
    tipo_diferente: str | None = Query(default=None),
    periodico_id: str | None = Query(default=None),
    autor_ids: list[str] | None = Query(default=None),
    area_ids: list[str] | None = Query(default=None),
    palavras_chave: list[str] | None = Query(default=None),
    is_oa: bool | None = Query(default=None),
    status_oa: str | None = Query(default=None),
    idioma: str | None = Query(default=None),
    ativo: bool | None = Query(default=None),
    ordenar_por: Literal["data_publicacao", "citacoes", "titulo", "ano_publicacao"] = Query(
        default="data_publicacao"
    ),
    ordem: Literal["asc", "desc"] = Query(default="desc"),
    db: Database = Depends(get_db),
):
    condicoes: list[dict[str, Any]] = []

    if busca:
        regex_busca = filtro_regex(busca)
        condicoes.append({"$or": [{"titulo": regex_busca}, {"palavras_chave": regex_busca}]})

    if titulo:
        condicoes.append({"titulo": filtro_regex(titulo)})

    if ano_publicacao is not None:
        condicoes.append({"ano_publicacao": ano_publicacao})

    if data_inicio is not None or data_fim is not None:
        filtro_data = montar_filtro_data(data_inicio, data_fim)
        if filtro_data:
            condicoes.append({"data_publicacao": filtro_data})

    filtro_citacoes: dict[str, int] = {}
    if citacoes_maior_que is not None:
        filtro_citacoes["$gt"] = citacoes_maior_que
    if citacoes_menor_que is not None:
        filtro_citacoes["$lt"] = citacoes_menor_que
    if filtro_citacoes:
        condicoes.append({"citacoes": filtro_citacoes})

    filtro_tipo: dict[str, Any] = {}
    if tipos:
        lista_tipos = [item.strip() for item in tipos if item.strip()]
        if lista_tipos:
            filtro_tipo["$in"] = lista_tipos
    if tipo_diferente:
        filtro_tipo["$ne"] = tipo_diferente.strip()
    if filtro_tipo:
        condicoes.append({"tipo": filtro_tipo})

    if periodico_id:
        condicoes.append({"periodico_id": object_id(periodico_id)})

    if autor_ids:
        oids_autores = [object_id(aid) for aid in autor_ids]
        condicoes.append({"autor_ids": {"$in": oids_autores}})

    if area_ids:
        oids_areas = [object_id(aid) for aid in area_ids]
        condicoes.append({"area_ids": {"$in": oids_areas}})

    if palavras_chave:
        tags = [tag.strip() for tag in palavras_chave if tag.strip()]
        if tags:
            condicoes.append({"palavras_chave": {"$in": tags}})

    if is_oa is not None:
        condicoes.append({"acesso_aberto.is_oa": is_oa})

    if status_oa:
        condicoes.append({"acesso_aberto.status_oa": filtro_regex(status_oa, exato=True)})

    if idioma:
        condicoes.append({"idioma": filtro_regex(idioma, exato=True)})

    if ativo is not None:
        condicoes.append({"ativo": ativo})

    filtros: dict[str, Any] = {"$and": condicoes} if condicoes else {}

    total = db.artigos.count_documents(filtros)
    direcao = ASCENDING if ordem == "asc" else DESCENDING
    pular = (pagina - 1) * limite

    cursor = (
        db.artigos.find(filtros)
        .sort([(ordenar_por, direcao), ("_id", ASCENDING)])
        .skip(pular)
        .limit(limite)
    )
    itens = [serializar_documento(doc) for doc in cursor]
    return paginar_resultado(total=total, pagina=pagina, limite=limite, dados=itens)


@router.get("/desempenho/explain")
def analisar_plano_execucao_artigos(
    data_inicio: date = Query(default=date(2015, 1, 1)),
    data_fim: date | None = Query(default=None),
    min_citacoes: int = Query(default=0, ge=0),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    filtro_data = montar_filtro_data(data_inicio, data_fim) or {}
    filtro: dict[str, Any] = {
        "data_publicacao": filtro_data,
        "citacoes": {"$gte": min_citacoes},
    }

    explicacao = (
        db.artigos.find(filtro)
        .sort([("data_publicacao", DESCENDING), ("citacoes", DESCENDING)])
        .limit(limite)
        .explain()
    )

    plano_vencedor = explicacao.get("queryPlanner", {}).get("winningPlan", {})
    estatisticas = explicacao.get("executionStats", {})
    estagio, indice_usado = _extrair_detalhes_plano(plano_vencedor)

    return {
        "estagio_execucao": estagio,
        "indice_utilizado": indice_usado,
        "documentos_retornados": estatisticas.get("nReturned"),
        "chaves_indice_examinadas": estatisticas.get("totalKeysExamined"),
        "documentos_examinados": estatisticas.get("totalDocsExamined"),
        "tempo_execucao_ms": estatisticas.get("executionTimeMillis"),
    }


@router.patch("/lote", response_model=ResultadoLoteArtigos)
def atualizar_artigos_em_lote(
    dados: AtualizacaoLoteArtigos,
    db: Database = Depends(get_db),
):
    filtro: dict[str, Any] = {}
    if dados.ano_publicacao is not None:
        filtro["ano_publicacao"] = dados.ano_publicacao
    if dados.tipo is not None:
        filtro["tipo"] = filtro_regex(dados.tipo, exato=True)
    if dados.is_oa is not None:
        filtro["acesso_aberto.is_oa"] = dados.is_oa
    if dados.ativo_filtro is not None:
        filtro["ativo"] = dados.ativo_filtro

    operacoes: dict[str, Any] = {}
    if dados.novo_ativo is not None:
        operacoes["$set"] = {"ativo": dados.novo_ativo}
    if dados.nova_palavra_chave is not None:
        operacoes["$addToSet"] = {"palavras_chave": dados.nova_palavra_chave}

    resultado = db.artigos.update_many(filtro, operacoes)
    return {
        "documentos_encontrados": resultado.matched_count,
        "documentos_modificados": resultado.modified_count,
    }


@router.delete("/lote")
def deletar_artigos_em_lote(
    ano_publicacao: int | None = Query(default=None, ge=1900, le=2100),
    tipo: str | None = Query(default=None),
    is_oa: bool | None = Query(default=None),
    ativo: bool | None = Query(default=None),
    db: Database = Depends(get_db),
):
    filtro: dict[str, Any] = {}
    if ano_publicacao is not None:
        filtro["ano_publicacao"] = ano_publicacao
    if tipo is not None:
        filtro["tipo"] = filtro_regex(tipo, exato=True)
    if is_oa is not None:
        filtro["acesso_aberto.is_oa"] = is_oa
    if ativo is not None:
        filtro["ativo"] = ativo

    if not filtro:
        raise HTTPException(
            status_code=422,
            detail="Informe pelo menos um filtro para exclusão em lote.",
        )

    resultado = db.artigos.delete_many(filtro)
    return {"documentos_removidos": resultado.deleted_count}


@router.get("/{artigo_id}", response_model=ArtigoLeitura)
def buscar_artigo(artigo_id: str, db: Database = Depends(get_db)):
    oid = object_id(artigo_id)
    doc = db.artigos.find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")
    return serializar_documento(doc)


@router.patch("/{artigo_id}", response_model=ArtigoLeitura)
def atualizar_artigo(
    artigo_id: str,
    dados: ArtigoAtualizacao,
    db: Database = Depends(get_db),
):
    oid = object_id(artigo_id)
    alteracoes = dados.model_dump(exclude_unset=True)

    if "acesso_aberto" in alteracoes:
        subdoc = alteracoes.pop("acesso_aberto")
        for subchave, subvalor in subdoc.items():
            alteracoes[f"acesso_aberto.{subchave}"] = subvalor

    if not alteracoes:
        raise HTTPException(
            status_code=422,
            detail="Informe pelo menos um campo para atualizar.",
        )

    artigo_atual = db.artigos.find_one({"_id": oid})
    if artigo_atual is None:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")

    ano_final = alteracoes.get("ano_publicacao", artigo_atual["ano_publicacao"])
    if "data_publicacao" in alteracoes:
        nova_data = _converter_data_para_datetime(alteracoes["data_publicacao"])
        if nova_data.year != ano_final:
            raise HTTPException(
                status_code=422,
                detail="O ano de 'data_publicacao' deve corresponder a 'ano_publicacao'.",
            )
        alteracoes["data_publicacao"] = nova_data
    elif "ano_publicacao" in alteracoes:
        data_existente = artigo_atual["data_publicacao"]
        if isinstance(data_existente, datetime) and data_existente.year != ano_final:
            raise HTTPException(
                status_code=422,
                detail="O campo 'ano_publicacao' deve corresponder ao ano de 'data_publicacao'.",
            )

    if "periodico_id" in alteracoes:
        alteracoes["periodico_id"] = _validar_periodico(db, alteracoes["periodico_id"])

    if "autor_ids" in alteracoes:
        alteracoes["autor_ids"] = _validar_lista_referencias(
            db, "autores", alteracoes["autor_ids"], "autor_ids"
        )

    if "area_ids" in alteracoes:
        alteracoes["area_ids"] = _validar_lista_referencias(
            db, "areas_pesquisa", alteracoes["area_ids"], "area_ids"
        )

    db.artigos.update_one({"_id": oid}, {"$set": alteracoes})
    atualizado = db.artigos.find_one({"_id": oid})
    return serializar_documento(atualizado)


@router.delete("/{artigo_id}", status_code=204)
def deletar_artigo(artigo_id: str, db: Database = Depends(get_db)):
    oid = object_id(artigo_id)
    resultado = db.artigos.delete_one({"_id": oid})
    if resultado.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Artigo não encontrado.")
    return Response(status_code=204)