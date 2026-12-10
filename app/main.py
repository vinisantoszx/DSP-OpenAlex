import logging
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.database import get_client
from app.routers import (
    analises,
    areas,
    artigos,
    autores,
    instituicoes,
    periodicos,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger("api_openalex")

app = FastAPI(
    title="API OpenAlex — Produção Científica (Dados Abertos)",
    version="1.0.0",
    description=(
        "API RESTful desenvolvida com FastAPI e MongoDB (PyMongo) para consulta, "
        "persistência e análise de dados científicos abertos do OpenAlex."
    ),
)


@app.middleware("http")
async def registrar_requisicoes(request: Request, call_next):
    inicio = time.time()
    response = await call_next(request)
    duracao_ms = round((time.time() - inicio) * 1000, 2)
    logger.info(
        "%s %s - Status: %s (%.2fms)",
        request.method,
        request.url.path,
        response.status_code,
        duracao_ms,
    )
    return response


@app.exception_handler(PyMongoError)
async def tratar_erro_mongodb(request: Request, exc: PyMongoError):
    logger.exception("Falha no MongoDB durante %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "Banco de dados MongoDB indisponível no momento. "
                "Verifique se o serviço está ativo e confira as variáveis no .env."
            )
        },
    )


@app.get("/", tags=["Sistema"])
def raiz():
    return {
        "mensagem": "API OpenAlex — Dados Abertos de Produção Científica",
        "versao": "1.0.0",
        "documentacao": "/docs",
        "fonte_dados": "https://api.openalex.org/",
        "colecoes": [
            "instituicoes",
            "autores",
            "periodicos",
            "areas_pesquisa",
            "artigos",
        ],
    }


@app.get("/health", tags=["Sistema"])
def healthcheck():
    try:
        get_client().admin.command("ping")
    except PyMongoError:
        raise HTTPException(status_code=503, detail="MongoDB indisponível")
    return {"status": "ok", "mongodb": "conectado"}


app.include_router(instituicoes.router)
app.include_router(autores.router)
app.include_router(periodicos.router)
app.include_router(areas.router)
app.include_router(artigos.router)
app.include_router(analises.router)
