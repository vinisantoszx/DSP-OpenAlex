from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from app.config import mongo_db_name, mongo_uri


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    return MongoClient(mongo_uri(), serverSelectionTimeoutMS=4000)


def get_db() -> Database:
    return get_client()[mongo_db_name()]


def criar_indices(db: Database) -> None:
    db.instituicoes.create_index([("openalex_id", ASCENDING)], unique=True)
    db.instituicoes.create_index([("nome", ASCENDING)])
    db.instituicoes.create_index([("pais_codigo", ASCENDING)])

    db.autores.create_index([("openalex_id", ASCENDING)], unique=True)
    db.autores.create_index([("nome", ASCENDING)])
    db.autores.create_index([("instituicao_id", ASCENDING)])

    db.periodicos.create_index([("openalex_id", ASCENDING)], unique=True)
    db.periodicos.create_index([("nome", ASCENDING)])
    db.periodicos.create_index([("acesso_aberto", ASCENDING)])

    db.areas_pesquisa.create_index([("openalex_id", ASCENDING)], unique=True)
    db.areas_pesquisa.create_index([("campo", ASCENDING)])
    db.areas_pesquisa.create_index([("nome", ASCENDING)])

    db.artigos.create_index([("openalex_id", ASCENDING)], unique=True)
    db.artigos.create_index(
        [("data_publicacao", DESCENDING), ("citacoes", DESCENDING)],
        name="idx_artigos_data_citacoes",
    )
    db.artigos.create_index([("periodico_id", ASCENDING)])
    db.artigos.create_index([("autor_ids", ASCENDING)])
    db.artigos.create_index([("area_ids", ASCENDING)])
    db.artigos.create_index([("palavras_chave", ASCENDING)])