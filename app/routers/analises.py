from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.database import get_db
from app.schemas.analise import (
    PaginaAreasPesquisaAnalise,
    PaginaAutoresAnalise,
    PaginaInstituicoesAnalise,
    PaginaPeriodicosAnalise,
    PaginaPublicacoesPorAno,
)
from app.utils import paginar_resultado, serializar_documento

router = APIRouter(
    prefix="/analises",
    tags=["Análises"],
)


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================


def montar_filtro_artigos(
    ano_inicio: int,
    ano_fim: int,
) -> dict[str, Any]:
    if ano_inicio > ano_fim:
        raise HTTPException(
            status_code=422,
            detail="O ano inicial não pode ser maior que o ano final.",
        )

    return {
        "ativo": True,
        "ano_publicacao": {
            "$gte": ano_inicio,
            "$lte": ano_fim,
        },
    }


def executar_analise(
    db: Database,
    nome_colecao: str,
    pipeline: list[dict[str, Any]],
    ordenar_por: dict[str, int],
    pagina: int,
    limite: int,
) -> dict[str, Any]:
    resultado_total = list(
        db[nome_colecao].aggregate(
            pipeline + [{"$count": "total"}]
        )
    )

    total = resultado_total[0]["total"] if resultado_total else 0
    deslocamento = (pagina - 1) * limite

    cursor = db[nome_colecao].aggregate(
        pipeline
        + [
            {"$sort": ordenar_por},
            {"$skip": deslocamento},
            {"$limit": limite},
        ]
    )

    dados = [
        serializar_documento(documento)
        for documento in cursor
    ]

    return paginar_resultado(
        total=total,
        pagina=pagina,
        limite=limite,
        dados=dados,
    )


# ============================================================
# PUBLICAÇÕES POR ANO
# ============================================================


@router.get(
    "/publicacoes-por-ano",
    response_model=PaginaPublicacoesPorAno,
)
def analisar_publicacoes_por_ano(
    ano_inicio: int = Query(default=2015, ge=2015, le=2026),
    ano_fim: int = Query(default=2026, ge=2015, le=2026),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    filtro = montar_filtro_artigos(ano_inicio, ano_fim)

    pipeline = [
        {"$match": filtro},
        {
            "$group": {
                "_id": "$ano_publicacao",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
                "media_citacoes": {"$avg": "$citacoes"},
            }
        },
        {
            "$project": {
                "_id": 0,
                "ano_publicacao": "$_id",
                "total_publicacoes": 1,
                "total_citacoes": 1,
                "media_citacoes": {"$round": ["$media_citacoes", 2]},
            }
        },
    ]

    return executar_analise(
        db,
        "artigos",
        pipeline,
        {"ano_publicacao": DESCENDING},
        pagina,
        limite,
    )


# ============================================================
# PUBLICAÇÕES POR INSTITUIÇÃO
# ============================================================


@router.get(
    "/producao-por-instituicao",
    response_model=PaginaInstituicoesAnalise,
)
def analisar_producao_por_instituicao(
    ano_inicio: int = Query(default=2015, ge=2015, le=2026),
    ano_fim: int = Query(default=2026, ge=2015, le=2026),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    filtro = montar_filtro_artigos(ano_inicio, ano_fim)

    pipeline = [
        {"$match": filtro},
        {"$unwind": "$autor_ids"},
        {
            "$lookup": {
                "from": "autores",
                "localField": "autor_ids",
                "foreignField": "_id",
                "as": "autor",
            }
        },
        {"$unwind": "$autor"},
        {
            "$match": {
                "autor.ativo": True,
                "autor.instituicao_id": {"$ne": None},
            }
        },
        {
            "$group": {
                "_id": {
                    "artigo_id": "$_id",
                    "instituicao_id": "$autor.instituicao_id",
                },
                "citacoes": {"$first": "$citacoes"},
            }
        },
        {
            "$group": {
                "_id": "$_id.instituicao_id",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
            }
        },
        {
            "$lookup": {
                "from": "instituicoes",
                "localField": "_id",
                "foreignField": "_id",
                "as": "instituicao",
            }
        },
        {"$unwind": "$instituicao"},
        {
            "$project": {
                "_id": 0,
                "instituicao_id": "$instituicao._id",
                "instituicao": "$instituicao.nome",
                "cidade": "$instituicao.cidade",
                "estado_regiao": "$instituicao.estado_regiao",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
    ]

    return executar_analise(
        db,
        "artigos",
        pipeline,
        {
            "total_publicacoes": DESCENDING,
            "total_citacoes": DESCENDING,
            "instituicao_id": ASCENDING,
        },
        pagina,
        limite,
    )


# ============================================================
# AUTORES MAIS PRODUTIVOS
# ============================================================


@router.get(
    "/autores-mais-produtivos",
    response_model=PaginaAutoresAnalise,
)
def analisar_autores(
    ano_inicio: int = Query(default=2015, ge=2015, le=2026),
    ano_fim: int = Query(default=2026, ge=2015, le=2026),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    filtro = montar_filtro_artigos(ano_inicio, ano_fim)

    pipeline = [
        {"$match": filtro},
        {"$unwind": "$autor_ids"},
        {
            "$group": {
                "_id": "$autor_ids",
                "total_publicacoes": {"$sum": 1},
                "soma_citacoes_artigos": {"$sum": "$citacoes"},
            }
        },
        {
            "$lookup": {
                "from": "autores",
                "localField": "_id",
                "foreignField": "_id",
                "as": "autor",
            }
        },
        {"$unwind": "$autor"},
        {
            "$lookup": {
                "from": "instituicoes",
                "localField": "autor.instituicao_id",
                "foreignField": "_id",
                "as": "instituicao",
            }
        },
        {
            "$unwind": {
                "path": "$instituicao",
                "preserveNullAndEmptyArrays": True,
            }
        },
        {
            "$project": {
                "_id": 0,
                "autor_id": "$autor._id",
                "autor": "$autor.nome",
                "orcid": "$autor.orcid",
                "instituicao": {"$ifNull": ["$instituicao.nome", None]},
                "indice_h": "$autor.metricas_impacto.indice_h",
                "total_publicacoes": 1,
                "soma_citacoes_artigos": 1,
            }
        },
    ]

    return executar_analise(
        db,
        "artigos",
        pipeline,
        {
            "total_publicacoes": DESCENDING,
            "soma_citacoes_artigos": DESCENDING,
            "autor_id": ASCENDING,
        },
        pagina,
        limite,
    )


# ============================================================
# PUBLICAÇÕES POR PERIÓDICO
# ============================================================


@router.get(
    "/publicacoes-por-periodico",
    response_model=PaginaPeriodicosAnalise,
)
def analisar_periodicos(
    ano_inicio: int = Query(default=2015, ge=2015, le=2026),
    ano_fim: int = Query(default=2026, ge=2015, le=2026),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    filtro = montar_filtro_artigos(ano_inicio, ano_fim)
    filtro["periodico_id"] = {"$ne": None}

    pipeline = [
        {"$match": filtro},
        {
            "$group": {
                "_id": "$periodico_id",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
            }
        },
        {
            "$lookup": {
                "from": "periodicos",
                "localField": "_id",
                "foreignField": "_id",
                "as": "periodico",
            }
        },
        {"$unwind": "$periodico"},
        {
            "$project": {
                "_id": 0,
                "periodico_id": "$periodico._id",
                "periodico": "$periodico.nome",
                "editora": "$periodico.editora",
                "tipo": "$periodico.tipo",
                "acesso_aberto": "$periodico.acesso_aberto",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
    ]

    return executar_analise(
        db,
        "artigos",
        pipeline,
        {
            "total_publicacoes": DESCENDING,
            "total_citacoes": DESCENDING,
            "periodico_id": ASCENDING,
        },
        pagina,
        limite,
    )


# ============================================================
# PUBLICAÇÕES POR ÁREA DE PESQUISA
# ============================================================


@router.get(
    "/publicacoes-por-area",
    response_model=PaginaAreasPesquisaAnalise,
)
def analisar_areas_pesquisa(
    ano_inicio: int = Query(default=2015, ge=2015, le=2026),
    ano_fim: int = Query(default=2026, ge=2015, le=2026),
    pagina: int = Query(default=1, ge=1),
    limite: int = Query(default=10, ge=1, le=100),
    campo: str | None = Query(default=None, min_length=1),
    db: Database = Depends(get_db),
):
    filtro = montar_filtro_artigos(ano_inicio, ano_fim)
    filtro["area_ids"] = {"$exists": True, "$ne": []}

    pipeline = [
        {"$match": filtro},
        {"$unwind": "$area_ids"},
        {
            "$group": {
                "_id": "$area_ids",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
            }
        },
        {
            "$lookup": {
                "from": "areas_pesquisa",
                "localField": "_id",
                "foreignField": "_id",
                "as": "area",
            }
        },
        {"$unwind": "$area"},
    ]

    if campo:
        pipeline.append(
            {"$match": {"area.campo": campo.strip()}}
        )

    pipeline.append(
        {
            "$project": {
                "_id": 0,
                "area_id": "$area._id",
                "area": "$area.nome",
                "campo": "$area.campo",
                "subcampo": "$area.subcampo",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        }
    )

    return executar_analise(
        db,
        "artigos",
        pipeline,
        {
            "total_publicacoes": DESCENDING,
            "total_citacoes": DESCENDING,
            "area_id": ASCENDING,
        },
        pagina,
        limite,
    )
