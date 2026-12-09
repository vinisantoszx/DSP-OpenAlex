from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.autor import AutorCriacao, AutorLeitura
from app.utils import gerar_openalex_id_manual, object_id, serializar_documento

router = APIRouter(prefix="/autores", tags=["Autores"])


def _validar_instituicao_existente(db: Database, instituicao_id: str) -> ObjectId:
    oid = object_id(instituicao_id)
    if db.instituicoes.find_one({"_id": oid}, {"_id": 1}) is None:
        raise HTTPException(status_code=404, detail="Instituição informada não encontrada.")
    return oid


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
