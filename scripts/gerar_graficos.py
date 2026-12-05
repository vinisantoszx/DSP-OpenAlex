from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_db

PASTA_GRAFICOS = Path(__file__).resolve().parents[1] / "graficos"
LIMITE_GRAFICOS = 10


def obter_publicacoes_por_ano(db: Database) -> list[dict]:
    pipeline = [
        {"$match": {"ativo": True}},
        {
            "$group": {
                "_id": "$ano_publicacao",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
            }
        },
        {"$sort": {"_id": 1}},
        {
            "$project": {
                "_id": 0,
                "nome": {"$toString": "$_id"},
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
    ]
    return list(db.artigos.aggregate(pipeline))
def obter_producao_por_instituicao(db: Database) -> list[dict]:
    pipeline = [
    {"$match": {"ativo": True}},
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
    {"$match": {"autor.ativo": True, "autor.instituicao_id": {"$ne": None}}},
    {
        "$group": {
            "_id": {
                "artigo": "$_id",
                "instituicao": "$autor.instituicao_id",
            },
            "citacoes": {"$first": "$citacoes"},
        }
    },
    {
        "$group": {
            "_id": "$_id.instituicao",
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
    {"$match": {"instituicao.estado_regiao": "Ceará"}},
    {
        "$project": {
            "_id": 0,
            "nome": "$instituicao.nome",
            "total_publicacoes": 1,
            "total_citacoes": 1,
        }
    },
    {"$sort": {"total_publicacoes": -1, "total_citacoes": -1}},
    {"$limit": LIMITE_GRAFICOS},
]
    return list(db.artigos.aggregate(pipeline, allowDiskUse=True))
def obter_autores_mais_produtivos(db: Database) -> list[dict]:
    pipeline = [
        {"$match": {"ativo": True}},
        {"$unwind": "$autor_ids"},
        {
            "$group": {
                "_id": "$autor_ids",
                "total_publicacoes": {"$sum": 1},
                "total_citacoes": {"$sum": "$citacoes"},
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
        {"$match": {"autor.ativo": True}},
        {
            "$project": {
                "_id": 0,
                "nome": "$autor.nome",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
        {"$sort": {"total_publicacoes": -1, "total_citacoes": -1}},
        {"$limit": LIMITE_GRAFICOS},
    ]
    return list(db.artigos.aggregate(pipeline, allowDiskUse=True))


def obter_publicacoes_por_periodico(db: Database) -> list[dict]:
    pipeline = [
        {"$match": {"ativo": True, "periodico_id": {"$ne": None}}},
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
                "nome": "$periodico.nome",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
        {"$sort": {"total_publicacoes": -1, "total_citacoes": -1}},
        {"$limit": LIMITE_GRAFICOS},
    ]
    return list(db.artigos.aggregate(pipeline, allowDiskUse=True))


def obter_publicacoes_por_area(db: Database) -> list[dict]:
    pipeline = [
        {"$match": {"ativo": True}},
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
        {
            "$project": {
                "_id": 0,
                "nome": "$area.nome",
                "total_publicacoes": 1,
                "total_citacoes": 1,
            }
        },
        {"$sort": {"total_publicacoes": -1, "total_citacoes": -1}},
        {"$limit": LIMITE_GRAFICOS},
    ]
    return list(db.artigos.aggregate(pipeline, allowDiskUse=True))


def salvar_grafico_barras(
    dados: list[dict],
    titulo: str,
    eixo_x: str,
    eixo_y: str,
    nome_arquivo: str,
    horizontal: bool = True,
) -> None:
    PASTA_GRAFICOS.mkdir(parents=True, exist_ok=True)
    figura, eixo = plt.subplots(figsize=(11, 6))

    if not dados:
        eixo.text(
            0.5,
            0.5,
            "Nenhum dado disponÃ­vel",
            ha="center",
            va="center",
            transform=eixo.transAxes,
        )
        eixo.set_axis_off()
    else:
        nomes = [str(item["nome"]) for item in dados]
        valores = [int(item.get("total_publicacoes", 0)) for item in dados]

        if horizontal:
            eixo.barh(nomes[::-1], valores[::-1])
            eixo.set_xlabel(eixo_x)
            eixo.set_ylabel(eixo_y)
        else:
            eixo.bar(nomes, valores)
            eixo.set_xlabel(eixo_y)
            eixo.set_ylabel(eixo_x)
            eixo.tick_params(axis="x", rotation=45)

        eixo.set_title(titulo)
        eixo.grid(axis="x" if horizontal else "y", alpha=0.3)
        eixo.set_axisbelow(True)

    figura.tight_layout()
    caminho = PASTA_GRAFICOS / nome_arquivo
    figura.savefig(caminho, dpi=150, bbox_inches="tight")
    plt.close(figura)
    print(f"GrÃ¡fico gerado: {caminho}")


def gerar_graficos(db: Database) -> None:
    salvar_grafico_barras(
        obter_publicacoes_por_ano(db),
        "PublicaÃ§Ãµes por ano",
        "Quantidade de publicaÃ§Ãµes",
        "Ano de publicaÃ§Ã£o",
        "publicacoes_por_ano.png",
        horizontal=False,
    )
    salvar_grafico_barras(
        obter_producao_por_instituicao(db),
        "InstituiÃ§Ãµes com maior produÃ§Ã£o cientÃ­fica",
        "Quantidade de publicaÃ§Ãµes",
        "InstituiÃ§Ã£o",
        "producao_por_instituicao.png",
    )
    salvar_grafico_barras(
        obter_autores_mais_produtivos(db),
        "Autores mais produtivos",
        "Quantidade de publicaÃ§Ãµes",
        "Autor",
        "autores_mais_produtivos.png",
    )
    salvar_grafico_barras(
        obter_publicacoes_por_periodico(db),
        "PeriÃ³dicos com mais publicaÃ§Ãµes",
        "Quantidade de publicaÃ§Ãµes",
        "PeriÃ³dico",
        "publicacoes_por_periodico.png",
    )
    salvar_grafico_barras(
        obter_publicacoes_por_area(db),
        "Ãreas de pesquisa com mais publicaÃ§Ãµes",
        "Quantidade de publicaÃ§Ãµes",
        "Ãrea de pesquisa",
        "publicacoes_por_area.png",
    )


