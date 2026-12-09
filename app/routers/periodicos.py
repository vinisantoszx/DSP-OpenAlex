from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.periodico import PeriodicoCriacao, PeriodicoLeitura
from app.utils import gerar_openalex_id_manual, serializar_documento

router = APIRouter(prefix="/periodicos", tags=["Periódicos"])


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
