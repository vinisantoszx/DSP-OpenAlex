import re
from datetime import date, datetime
from typing import Any
from uuid import uuid4

from bson import ObjectId
from fastapi import HTTPException


def object_id(valor: str) -> ObjectId:
    if not ObjectId.is_valid(valor):
        raise HTTPException(
            status_code=422,
            detail=f"Identificador inválido: '{valor}'. Deve ser um ObjectId hexadecimal válido.",
        )
    return ObjectId(valor)


def gerar_openalex_id_manual() -> str:
    return f"manual_{uuid4().hex}"


def converter_valores(valor: Any) -> Any:
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, list):
        return [converter_valores(item) for item in valor]
    if isinstance(valor, dict):
        return {chave: converter_valores(item) for chave, item in valor.items()}
    return valor


def serializar_documento(doc: dict[str, Any]) -> dict[str, Any]:
    resultado = converter_valores(dict(doc))
    if "_id" in resultado:
        resultado["id"] = str(resultado.pop("_id"))
    return resultado


def filtro_regex(texto: str, exato: bool = False) -> dict[str, str]:
    escapado = re.escape(texto.strip())
    padrao = f"^{escapado}$" if exato else escapado
    return {"$regex": padrao, "$options": "i"}


def montar_filtro_data(
    data_inicio: date | None = None,
    data_fim: date | None = None,
) -> dict[str, datetime] | None:
    if data_inicio and data_fim and data_fim < data_inicio:
        raise HTTPException(
            status_code=422,
            detail="O parâmetro 'data_fim' deve ser maior ou igual a 'data_inicio'.",
        )

    condicao: dict[str, datetime] = {}
    if data_inicio is not None:
        condicao["$gte"] = datetime(
            data_inicio.year,
            data_inicio.month,
            data_inicio.day,
            0,
            0,
            0,
            0,
        )
    if data_fim is not None:
        condicao["$lte"] = datetime(
            data_fim.year,
            data_fim.month,
            data_fim.day,
            23,
            59,
            59,
            999999,
        )

    return condicao or None


def paginar_resultado(
    total: int,
    pagina: int,
    limite: int,
    dados: list[dict[str, Any]],
) -> dict[str, Any]:
    total_paginas = (total + limite - 1) // limite if total > 0 else 0
    return {
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "total_paginas": total_paginas,
        "dados": dados,
    }