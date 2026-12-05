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
