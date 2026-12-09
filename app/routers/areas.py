from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.schemas.area import AreaPesquisaCriacao, AreaPesquisaLeitura
from app.utils import gerar_openalex_id_manual, serializar_documento

router = APIRouter(prefix="/areas-pesquisa", tags=["Áreas de Pesquisa"])


@router.post("", response_model=AreaPesquisaLeitura, status_code=201)
def criar_area_pesquisa(dados: AreaPesquisaCriacao, db: Database = Depends(get_db)):
    documento = dados.model_dump()
    documento["openalex_id"] = gerar_openalex_id_manual()

    try:
        resultado = db.areas_pesquisa.insert_one(documento)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="Já existe uma área de pesquisa cadastrada com este openalex_id.",
        )

    documento["_id"] = resultado.inserted_id
    return serializar_documento(documento)
