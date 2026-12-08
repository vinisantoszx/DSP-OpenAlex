from datetime import date, datetime

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.artigo import ArtigoCriacao, ArtigoLeitura
from app.utils import (
    gerar_openalex_id_manual,
    object_id,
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