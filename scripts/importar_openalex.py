"""Importa uma amostra de produção científica da API OpenAlex para o MongoDB.

Execução:
    python -m scripts.importar_openalex --origem api --limite 250
    python -m scripts.importar_openalex --origem arquivo --limite 250

A opção `api` consulta o OpenAlex e salva as respostas JSON completas em
`dados/openalex_cache.json`. A opção `arquivo` utiliza esse cache sem acessar
a internet e sem exigir uma chave da API.
"""

import argparse
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import BulkWriteError, DuplicateKeyError

from app.config import openalex_api_key
from app.database import criar_indices, get_db

BASE_URL = "https://api.openalex.org"
PASTA_DADOS = Path("dados")
ARQUIVO_CACHE = PASTA_DADOS / "openalex_cache.json"
VERSAO_CACHE = 1
ITENS_POR_PAGINA = 100
TAMANHO_LOTE_IDS = 100
TAMANHO_LOTE_MONGO = 500
CAMPO_CIENCIA_COMPUTACAO = "17"
ANO_INICIAL = 2015
ANO_FINAL = 2026

INSTITUICOES_FIXAS = {
    "I243754102",  # Universidade Federal do Ceará (UFC)
    "I3018325552",  # Instituto Federal do Ceará (IFCE)
}

TERMOS_INSTITUICOES = [
    "Ceara",
    "Universidade Estadual do Ceara",
    "Universidade de Fortaleza",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("importar_openalex")


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================


def normalizar_openalex_id(valor: Any) -> str | None:
    """Retira o prefixo https://openalex.org/ de um identificador."""
    if not isinstance(valor, str) or not valor.strip():
        return None

    return valor.strip().rstrip("/").rsplit("/", 1)[-1]


def obter_id(registro: dict[str, Any] | None) -> str | None:
    if not isinstance(registro, dict):
        return None
    return normalizar_openalex_id(registro.get("id"))


def dividir_lista(valores: list[str], tamanho: int):
    for inicio in range(0, len(valores), tamanho):
        yield valores[inicio:inicio + tamanho]


def converter_inteiro(valor: Any, padrao: int = 0) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def converter_float(valor: Any, padrao: float = 0.0) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def lista_de_textos(valores: Any) -> list[str]:
    if not isinstance(valores, list):
        return []

    resultado = []
    for valor in valores:
        if isinstance(valor, str) and valor.strip():
            resultado.append(valor.strip())
        elif isinstance(valor, dict):
            texto = valor.get("display_name") or valor.get("name")
            if isinstance(texto, str) and texto.strip():
                resultado.append(texto.strip())

    return list(dict.fromkeys(resultado))


def salvar_cache(
    respostas: list[dict[str, Any]],
    arquivo: Path,
    limite: int,
    trabalhos_selecionados: list[str],
) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)

    cache = {
        "versao": VERSAO_CACHE,
        "criado_em": datetime.now().isoformat(timespec="seconds"),
        "fonte": BASE_URL,
        "limite_solicitado": limite,
        "trabalhos_selecionados": trabalhos_selecionados,
        "respostas": respostas,
    }

    with arquivo.open("w", encoding="utf-8") as file:
        json.dump(cache, file, ensure_ascii=False, indent=2)

    logger.info("Cache salvo em %s", arquivo)


def carregar_cache(arquivo: Path) -> dict[str, Any]:
    if not arquivo.exists():
        raise FileNotFoundError(
            f"Cache não encontrado: {arquivo}. Execute primeiro com --origem api."
        )

    with arquivo.open("r", encoding="utf-8") as file:
        cache = json.load(file)

    if cache.get("versao") != VERSAO_CACHE:
        raise ValueError(
            "Versão do cache incompatível. Gere novamente com --origem api."
        )

    if not isinstance(cache.get("respostas"), list):
        raise ValueError("O cache não contém a lista de respostas esperada.")

    return cache


def obter_resultados_cache(
    respostas: list[dict[str, Any]],
    endpoint: str,
) -> list[dict[str, Any]]:
    resultados = []

    for item in respostas:
        endpoint_item = item.get("endpoint", "")
        if endpoint_item != endpoint and not (
            endpoint == "works" and endpoint_item.startswith("works/")
        ):
            continue

        resposta = item.get("resposta", {})
        if isinstance(resposta, dict) and isinstance(resposta.get("results"), list):
            resultados.extend(resposta["results"])
        elif (
            endpoint == "works"
            and item.get("endpoint", "").startswith("works/")
            and isinstance(resposta, dict)
            and resposta.get("id")
        ):
            resultados.append(resposta)

    return resultados


def deduplicar_registros(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unicos = {}

    for registro in registros:
        identificador = obter_id(registro)
        if identificador:
            unicos[identificador] = registro

    return list(unicos.values())


# ============================================================
# COMUNICAÇÃO COM A API OPENALEX
# ============================================================


def consultar_api(
    cliente: httpx.Client,
    endpoint: str,
    parametros: dict[str, Any],
    chave: str,
    respostas: list[dict[str, Any]],
) -> dict[str, Any]:
    parametros_requisicao = dict(parametros)
    if chave:
        parametros_requisicao["api_key"] = chave

    url = f"{BASE_URL}/{endpoint.lstrip('/')}"

    for tentativa in range(4):
        try:
            resposta_http = cliente.get(url, params=parametros_requisicao)

            if resposta_http.status_code in (429, 500, 502, 503, 504):
                if tentativa == 3:
                    resposta_http.raise_for_status()

                espera = resposta_http.headers.get("Retry-After")
                try:
                    segundos = float(espera) if espera else 2 ** tentativa
                except ValueError:
                    segundos = 2 ** tentativa

                logger.warning(
                    "OpenAlex respondeu HTTP %s. Nova tentativa em %.1f segundo(s).",
                    resposta_http.status_code,
                    segundos,
                )
                time.sleep(segundos)
                continue

            resposta_http.raise_for_status()
            dados = resposta_http.json()

            if not isinstance(dados, dict) or "results" not in dados:
                raise ValueError(
                    f"Resposta inesperada da API OpenAlex no endpoint /{endpoint}."
                )

            # A chave de API não é gravada no cache.
            respostas.append(
                {
                    "endpoint": endpoint.lstrip("/"),
                    "parametros": dict(parametros),
                    "resposta": dados,
                }
            )

            return dados

        except httpx.HTTPStatusError as erro:
            status = erro.response.status_code
            raise RuntimeError(
                f"OpenAlex retornou HTTP {status} no endpoint /{endpoint}. "
                "Confira a chave da API e os parâmetros da consulta."
            ) from erro
        except httpx.RequestError as erro:
            if tentativa == 3:
                raise RuntimeError(
                    f"Não foi possível acessar o OpenAlex: {erro}"
                ) from erro
            time.sleep(2 ** tentativa)

    raise RuntimeError(f"Falha ao consultar o endpoint /{endpoint}.")


def buscar_instituicoes_alvo(
    cliente: httpx.Client,
    chave: str,
    respostas: list[dict[str, Any]],
) -> list[str]:
    """Resolve IDs de instituições brasileiras antes de consultar os trabalhos."""
    identificadores = set(INSTITUICOES_FIXAS)

    for termo in TERMOS_INSTITUICOES:
        parametros = {
            "filter": "country_code:BR",
            "search": termo,
            "per_page": ITENS_POR_PAGINA,
            "page": 1,
        }
        dados = consultar_api(
            cliente,
            "institutions",
            parametros,
            chave,
            respostas,
        )

        encontrados = 0
        for instituicao in dados.get("results", []):
            identificador = obter_id(instituicao)
            if identificador:
                identificadores.add(identificador)
                encontrados += 1

        logger.info(
            "Busca de instituições por '%s': %d resultado(s).",
            termo,
            encontrados,
        )

    return sorted(identificadores)


def buscar_trabalhos(
    cliente: httpx.Client,
    chave: str,
    respostas: list[dict[str, Any]],
    instituicao_ids: list[str],
    limite: int,
) -> list[dict[str, Any]]:
    """Busca trabalhos distribuindo a quantidade entre os anos do período."""
    grupos = list(dividir_lista(instituicao_ids, TAMANHO_LOTE_IDS))
    anos = list(range(ANO_FINAL, ANO_INICIAL - 1, -1))

    quantidade_base, resto = divmod(limite, len(anos))
    limites_por_ano = {
        ano: quantidade_base + (1 if indice < resto else 0)
        for indice, ano in enumerate(anos)
    }

    trabalhos_por_ano = {ano: {} for ano in anos}

    for ano in anos:
        limite_ano = limites_por_ano[ano]

        if limite_ano == 0:
            continue

        for grupo in grupos:
            pagina = 1

            while len(trabalhos_por_ano[ano]) < limite_ano:
                restante = limite_ano - len(trabalhos_por_ano[ano])
                por_pagina = min(ITENS_POR_PAGINA, restante)

                filtro = (
                    f"authorships.institutions.id:{'|'.join(grupo)},"
                    f"primary_topic.field.id:{CAMPO_CIENCIA_COMPUTACAO},"
                    f"publication_year:{ano}"
                )

                parametros = {
                    "filter": filtro,
                    "per_page": por_pagina,
                    "page": pagina,
                    "sort": "publication_date:desc",
                }

                dados = consultar_api(
                    cliente,
                    "works",
                    parametros,
                    chave,
                    respostas,
                )

                resultados = dados.get("results", [])

                if not resultados:
                    break

                for trabalho in resultados:
                    identificador = obter_id(trabalho)

                    if identificador:
                        trabalhos_por_ano[ano][identificador] = trabalho

                if len(resultados) < por_pagina:
                    break

                pagina += 1

            if len(trabalhos_por_ano[ano]) >= limite_ano:
                break

        logger.info(
            "Ano %d: %d de %d trabalho(s) selecionado(s).",
            ano,
            len(trabalhos_por_ano[ano]),
            limite_ano,
        )

    trabalhos = [
        trabalho
        for ano in anos
        for trabalho in trabalhos_por_ano[ano].values()
    ]

    trabalhos.sort(
        key=lambda item: item.get("publication_date") or "0000-00-00",
        reverse=True,
    )

    return trabalhos[:limite]



def consultar_trabalho_completo(
    cliente: httpx.Client,
    identificador: str,
    chave: str,
    respostas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Busca o registro completo quando a listagem sinaliza autores truncados."""
    endpoint = f"works/{identificador}"
    parametros = {"api_key": chave} if chave else {}

    for tentativa in range(4):
        try:
            resposta_http = cliente.get(
                f"{BASE_URL}/{endpoint}",
                params=parametros,
            )

            if resposta_http.status_code in (429, 500, 502, 503, 504):
                if tentativa == 3:
                    resposta_http.raise_for_status()
                espera = resposta_http.headers.get("Retry-After")
                try:
                    segundos = float(espera) if espera else 2 ** tentativa
                except ValueError:
                    segundos = 2 ** tentativa
                time.sleep(segundos)
                continue

            resposta_http.raise_for_status()
            dados = resposta_http.json()
            if not isinstance(dados, dict) or not dados.get("id"):
                raise ValueError(f"Resposta inválida ao consultar /{endpoint}.")

            respostas.append(
                {
                    "endpoint": endpoint,
                    "parametros": {},
                    "resposta": dados,
                }
            )
            return dados

        except httpx.HTTPStatusError as erro:
            raise RuntimeError(
                f"OpenAlex retornou HTTP {erro.response.status_code} em /{endpoint}."
            ) from erro
        except httpx.RequestError as erro:
            if tentativa == 3:
                raise RuntimeError(
                    f"Não foi possível consultar o trabalho {identificador}: {erro}"
                ) from erro
            time.sleep(2 ** tentativa)

    raise RuntimeError(f"Falha ao consultar /{endpoint}.")


def buscar_entidades_por_ids(
    cliente: httpx.Client,
    chave: str,
    respostas: list[dict[str, Any]],
    endpoint: str,
    identificadores: list[str],
) -> list[dict[str, Any]]:
    """Busca entidades em lotes de no máximo 100 IDs OpenAlex."""
    resultados = []
    ids = sorted(set(identificadores))

    for grupo in dividir_lista(ids, TAMANHO_LOTE_IDS):
        parametros = {
            "filter": f"ids.openalex:{'|'.join(grupo)}",
            "per_page": ITENS_POR_PAGINA,
            "page": 1,
        }
        dados = consultar_api(
            cliente,
            endpoint,
            parametros,
            chave,
            respostas,
        )
        resultados.extend(dados.get("results", []))

    return deduplicar_registros(resultados)


def coletar_dados_api(
    limite: int,
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    chave = openalex_api_key().strip()
    if chave.lower() in {"chave_gratuita_openalex", "sua_chave", "sua_api_key"}:
        logger.warning("OPENALEX_API_KEY contém um texto de exemplo; a consulta seguirá sem chave.")
        chave = ""

    respostas: list[dict[str, Any]] = []

    cabecalhos = {
        "User-Agent": "DSP-OpenAlex-UFCQuixada/1.0 (projeto academico)",
        "Accept": "application/json",
    }

    with httpx.Client(timeout=40.0, headers=cabecalhos, follow_redirects=True) as cliente:
        instituicoes_alvo = buscar_instituicoes_alvo(
            cliente,
            chave,
            respostas,
        )

        trabalhos = buscar_trabalhos(
            cliente,
            chave,
            respostas,
            instituicoes_alvo,
            limite,
        )

        # A API limita a 100 autorias nas listagens. Busca o objeto individual
        # quando o próprio registro informa que a lista de autores foi truncada.
        for indice, trabalho in enumerate(trabalhos):
            if trabalho.get("is_authors_truncated"):
                identificador = obter_id(trabalho)
                if identificador:
                    trabalhos[indice] = consultar_trabalho_completo(
                        cliente,
                        identificador,
                        chave,
                        respostas,
                    )

        autores_ids = set()
        instituicoes_ids = set(instituicoes_alvo)
        periodicos_ids = set()
        areas_ids = set()

        for trabalho in trabalhos:
            for autoria in trabalho.get("authorships", []):
                autor_id = obter_id(autoria.get("author"))
                if autor_id:
                    autores_ids.add(autor_id)

                for instituicao in autoria.get("institutions", []):
                    instituicao_id = obter_id(instituicao)
                    if instituicao_id:
                        instituicoes_ids.add(instituicao_id)

            localizacao = trabalho.get("primary_location") or {}
            fonte = localizacao.get("source") or {}
            if not obter_id(fonte):
                localizacao_oa = trabalho.get("best_oa_location") or {}
                fonte = localizacao_oa.get("source") or {}

            periodico_id = obter_id(fonte)
            if periodico_id:
                periodicos_ids.add(periodico_id)

            topicos = trabalho.get("topics") or []
            if trabalho.get("primary_topic"):
                topicos = list(topicos) + [trabalho["primary_topic"]]

            for topico in topicos:
                area_id = obter_id(topico)
                if area_id:
                    areas_ids.add(area_id)

        # Os autores são consultados antes da gravação para resolver também
        # suas instituições mais recentes e manter as referências válidas.
        autores = buscar_entidades_por_ids(
            cliente,
            chave,
            respostas,
            "authors",
            sorted(autores_ids),
        )

        for autor in autores:
            instituicoes_recentes = autor.get("last_known_institutions") or []
            for instituicao in instituicoes_recentes:
                instituicao_id = obter_id(instituicao)
                if instituicao_id:
                    instituicoes_ids.add(instituicao_id)

            if not instituicoes_recentes:
                for afiliacao in autor.get("affiliations", []):
                    instituicao_id = obter_id(afiliacao.get("institution"))
                    if instituicao_id:
                        instituicoes_ids.add(instituicao_id)

        instituicoes = buscar_entidades_por_ids(
            cliente,
            chave,
            respostas,
            "institutions",
            sorted(instituicoes_ids),
        )
        periodicos = buscar_entidades_por_ids(
            cliente,
            chave,
            respostas,
            "sources",
            sorted(periodicos_ids),
        )
        areas = buscar_entidades_por_ids(
            cliente,
            chave,
            respostas,
            "topics",
            sorted(areas_ids),
        )

    dados = {
        "instituicoes": instituicoes,
        "periodicos": periodicos,
        "areas_pesquisa": areas,
        "autores": autores,
        "artigos": trabalhos,
    }

    return dados, respostas


# ============================================================
# TRANSFORMAÇÃO DOS DADOS OPENALEX
# ============================================================


def transformar_instituicao(registro: dict[str, Any]) -> dict[str, Any] | None:
    identificador = obter_id(registro)
    geo = registro.get("geo") or {}
    pais_codigo = geo.get("country_code") or registro.get("country_code")
    nome = registro.get("display_name")

    # O contrato exige pais_codigo com duas letras. Registros sem país não
    # são inseridos para não gravar um valor inventado.
    if not identificador or not nome or not isinstance(pais_codigo, str) or len(pais_codigo) != 2:
        return None

    return {
        "openalex_id": identificador,
        "nome": nome,
        "ror": (registro.get("ids") or {}).get("ror"),
        "pais_codigo": pais_codigo.upper(),
        "cidade": geo.get("city"),
        "estado_regiao": geo.get("region"),
        "tipo": registro.get("type") or "other",
        "site_oficial": registro.get("homepage_url"),
        "total_publicacoes": converter_inteiro(registro.get("works_count")),
        "total_citacoes": converter_inteiro(registro.get("cited_by_count")),
        "ativa": registro.get("status") == "active",
    }


def transformar_periodico(registro: dict[str, Any]) -> dict[str, Any] | None:
    identificador = obter_id(registro)
    nome = registro.get("display_name")
    if not identificador or not nome:
        return None

    ids = registro.get("ids") or {}
    return {
        "openalex_id": identificador,
        "nome": nome,
        "issn_l": registro.get("issn_l") or ids.get("issn_l"),
        "editora": registro.get("host_organization_name"),
        "tipo": registro.get("type") or "other",
        "acesso_aberto": bool(registro.get("is_oa", False)),
        "indexado_doaj": bool(registro.get("is_in_doaj", False)),
        "pais_codigo": registro.get("country_code"),
        "total_publicacoes": converter_inteiro(registro.get("works_count")),
        "total_citacoes": converter_inteiro(registro.get("cited_by_count")),
        "ativo": not bool(registro.get("is_suspected_hijacked", False)),
    }


def transformar_area(registro: dict[str, Any]) -> dict[str, Any] | None:
    identificador = obter_id(registro)
    nome = registro.get("display_name")
    dominio = registro.get("domain") or {}
    campo = registro.get("field") or {}
    subcampo = registro.get("subfield") or {}

    if not identificador or not nome or not dominio.get("display_name") or not campo.get("display_name") or not subcampo.get("display_name"):
        return None

    return {
        "openalex_id": identificador,
        "nome": nome,
        "dominio": dominio.get("display_name"),
        "campo": campo.get("display_name"),
        "subcampo": subcampo.get("display_name"),
        "descricao": registro.get("description"),
        "palavras_chave": lista_de_textos(registro.get("keywords")),
        "total_trabalhos": converter_inteiro(registro.get("works_count")),
        "total_citacoes": converter_inteiro(registro.get("cited_by_count")),
        "ativa": converter_inteiro(registro.get("works_count")) > 0,
    }


def obter_instituicao_autor(autor: dict[str, Any]) -> str | None:
    recentes = autor.get("last_known_institutions") or []
    if recentes:
        return obter_id(recentes[0])

    afiliacoes = autor.get("affiliations") or []
    if not afiliacoes:
        return None

    # Quando não há last_known_institutions, escolhe a afiliação com ano mais recente.
    afiliacoes_ordenadas = sorted(
        afiliacoes,
        key=lambda item: max(item.get("years") or [0]),
        reverse=True,
    )
    return obter_id(afiliacoes_ordenadas[0].get("institution"))


def transformar_autor(
    registro: dict[str, Any],
    mapa_instituicoes: dict[str, ObjectId],
) -> dict[str, Any] | None:
    identificador = obter_id(registro)
    nome = registro.get("display_name")
    if not identificador or not nome:
        return None

    ids = registro.get("ids") or {}
    metricas = registro.get("summary_stats") or {}
    instituicao_openalex_id = obter_instituicao_autor(registro)

    instituicao_id = mapa_instituicoes.get(instituicao_openalex_id)

    nomes_alternativos = (
        registro.get("display_name_alternatives")
        or registro.get("raw_author_names")
        or []
    )

    return {
        "openalex_id": identificador,
        "nome": nome,
        "orcid": ids.get("orcid"),
        "instituicao_id": instituicao_id,
        "total_publicacoes": converter_inteiro(registro.get("works_count")),
        "total_citacoes": converter_inteiro(registro.get("cited_by_count")),
        "nomes_alternativos": lista_de_textos(nomes_alternativos),
        "metricas_impacto": {
            "indice_h": converter_inteiro(metricas.get("h_index")),
            "indice_i10": converter_inteiro(metricas.get("i10_index")),
            "media_citacoes_2anos": converter_float(metricas.get("2yr_mean_citedness")),
        },
        "ativo": converter_inteiro(registro.get("works_count")) > 0,
    }


def obter_ids_autores(trabalho: dict[str, Any]) -> list[str]:
    identificadores = []
    for autoria in trabalho.get("authorships", []):
        identificador = obter_id(autoria.get("author"))
        if identificador:
            identificadores.append(identificador)
    return list(dict.fromkeys(identificadores))


def obter_ids_instituicoes(trabalho: dict[str, Any]) -> list[str]:
    identificadores = []
    for autoria in trabalho.get("authorships", []):
        for instituicao in autoria.get("institutions", []):
            identificador = obter_id(instituicao)
            if identificador:
                identificadores.append(identificador)
    return list(dict.fromkeys(identificadores))


def obter_ids_areas(trabalho: dict[str, Any]) -> list[str]:
    topicos = list(trabalho.get("topics") or [])
    if trabalho.get("primary_topic"):
        topicos.append(trabalho["primary_topic"])

    identificadores = []
    for topico in topicos:
        identificador = obter_id(topico)
        if identificador:
            identificadores.append(identificador)

    return list(dict.fromkeys(identificadores))


def obter_id_periodico(trabalho: dict[str, Any]) -> str | None:
    localizacao = trabalho.get("primary_location") or {}
    fonte = localizacao.get("source") or {}

    if not obter_id(fonte):
        localizacao = trabalho.get("best_oa_location") or {}
        fonte = localizacao.get("source") or {}

    return obter_id(fonte)


def transformar_artigo(
    trabalho: dict[str, Any],
    mapa_periodicos: dict[str, ObjectId],
    mapa_autores: dict[str, ObjectId],
    mapa_areas: dict[str, ObjectId],
) -> dict[str, Any] | None:
    identificador = obter_id(trabalho)
    titulo = trabalho.get("title")
    data_publicacao = trabalho.get("publication_date")

    if not identificador or not titulo or not data_publicacao:
        return None

    try:
        data_convertida = datetime.strptime(data_publicacao, "%Y-%m-%d")
    except (TypeError, ValueError):
        logger.warning(
            "Artigo %s ignorado: data_publicacao inválida (%s).",
            identificador,
            data_publicacao,
        )
        return None

    periodo_id = obter_id_periodico(trabalho)
    acesso = trabalho.get("open_access") or {}
    melhor_localizacao = trabalho.get("best_oa_location") or {}
    fonte_melhor = melhor_localizacao.get("source") or {}

    url_acesso = acesso.get("oa_url")
    if not url_acesso:
        url_acesso = melhor_localizacao.get("landing_page_url") or melhor_localizacao.get("pdf_url")

    autores_resolvidos = [
        mapa_autores[autor_id]
        for autor_id in obter_ids_autores(trabalho)
        if autor_id in mapa_autores
    ]
    areas_resolvidas = [
        mapa_areas[area_id]
        for area_id in obter_ids_areas(trabalho)
        if area_id in mapa_areas
    ]

    palavras_chave = lista_de_textos(trabalho.get("keywords"))

    return {
        "openalex_id": identificador,
        "doi": trabalho.get("doi"),
        "titulo": titulo,
        "ano_publicacao": converter_inteiro(
            trabalho.get("publication_year"),
            data_convertida.year,
        ),
        "data_publicacao": data_convertida,
        "citacoes": converter_inteiro(trabalho.get("cited_by_count")),
        "idioma": trabalho.get("language"),
        "tipo": trabalho.get("type") or "other",
        "periodico_id": mapa_periodicos.get(periodo_id),
        "autor_ids": autores_resolvidos,
        "area_ids": areas_resolvidas,
        "acesso_aberto": {
            "is_oa": bool(acesso.get("is_oa", False)),
            "status_oa": acesso.get("oa_status") or "closed",
            "url_acesso": url_acesso,
            "em_repositorio": bool(
                acesso.get("any_repository_has_fulltext", False)
                or fonte_melhor.get("type") == "repository"
            ),
        },
        "palavras_chave": palavras_chave,
        "ativo": not bool(trabalho.get("is_retracted", False)),
    }


# ============================================================
# PERSISTÊNCIA NO MONGODB
# ============================================================


def buscar_mapa_ids(
    db: Database,
    nome_colecao: str,
    identificadores: list[str],
) -> dict[str, ObjectId]:
    """Busca os ObjectIds dos registros já persistidos para os IDs informados."""
    mapa = {}
    for grupo in dividir_lista(sorted(set(identificadores)), TAMANHO_LOTE_MONGO):
        cursor = db[nome_colecao].find(
            {"openalex_id": {"$in": grupo}},
            {"_id": 1, "openalex_id": 1},
        )
        for documento in cursor:
            mapa[documento["openalex_id"]] = documento["_id"]
    return mapa


def sincronizar_colecao(
    db: Database,
    nome_colecao: str,
    documentos: list[dict[str, Any]],
    tamanho_lote: int = TAMANHO_LOTE_MONGO,
) -> dict[str, ObjectId]:
    """Insere documentos novos e atualiza os existentes por openalex_id."""
    documentos_unicos = {}
    for documento in documentos:
        identificador = documento.get("openalex_id")
        if identificador:
            documentos_unicos[identificador] = documento

    colecao = db[nome_colecao]
    documentos = list(documentos_unicos.values())
    identificadores = list(documentos_unicos.keys())

    mapa_existentes = {}
    for grupo in dividir_lista(identificadores, tamanho_lote):
        cursor = colecao.find(
            {"openalex_id": {"$in": grupo}},
            {"_id": 1, "openalex_id": 1},
        )
        for documento in cursor:
            mapa_existentes[documento["openalex_id"]] = documento["_id"]

    novos = []
    atualizados = 0

    for documento in documentos:
        identificador = documento["openalex_id"]
        object_id_existente = mapa_existentes.get(identificador)

        if object_id_existente is None:
            novos.append(documento)
            continue

        colecao.update_one(
            {"_id": object_id_existente},
            {"$set": documento},
        )
        atualizados += 1

    inseridos = 0
    for grupo in dividir_lista(novos, tamanho_lote):
        try:
            resultado = colecao.insert_many(grupo, ordered=False)
            inseridos += len(resultado.inserted_ids)
        except BulkWriteError as erro:
            detalhes = erro.details or {}
            erros = detalhes.get("writeErrors", [])
            outros_erros = [item for item in erros if item.get("code") != 11000]
            if outros_erros:
                raise

            # Com ordered=False, os demais documentos do lote são inseridos.
            inseridos += detalhes.get("nInserted", 0)
            logger.warning(
                "%s: %d duplicidade(s) detectada(s) durante a inserção concorrente.",
                nome_colecao,
                len(erros),
            )
        except DuplicateKeyError:
            logger.warning(
                "%s: houve uma duplicidade durante a inserção do lote.",
                nome_colecao,
            )

    # Consulta novamente os IDs para incluir os recém-inseridos no mapa.
    mapa_final = {}
    for grupo in dividir_lista(identificadores, tamanho_lote):
        cursor = colecao.find(
            {"openalex_id": {"$in": grupo}},
            {"_id": 1, "openalex_id": 1},
        )
        for documento in cursor:
            mapa_final[documento["openalex_id"]] = documento["_id"]

    logger.info(
        "%s: %d inserido(s), %d atualizado(s), %d documento(s) preparado(s).",
        nome_colecao,
        inseridos,
        atualizados,
        len(documentos),
    )

    return mapa_final


def contar_referencias(
    referencias_por_artigo: list[list[str]],
    mapa: dict[str, ObjectId],
) -> dict[str, int]:
    total = sum(len(referencias) for referencias in referencias_por_artigo)
    resolvidas = sum(
        1
        for referencias in referencias_por_artigo
        for identificador in referencias
        if identificador in mapa
    )

    return {
        "referencias": total,
        "resolvidas": resolvidas,
        "descartadas": total - resolvidas,
    }


def imprimir_resumo_referencias(
    trabalhos: list[dict[str, Any]],
    mapas: dict[str, dict[str, ObjectId]],
) -> None:
    referencias = {
        "instituicoes": [obter_ids_instituicoes(item) for item in trabalhos],
        "periodicos": [
            [identificador] if (identificador := obter_id_periodico(item)) else []
            for item in trabalhos
        ],
        "areas_pesquisa": [obter_ids_areas(item) for item in trabalhos],
        "autores": [obter_ids_autores(item) for item in trabalhos],
    }

    print("\nResumo de integridade referencial (referências dos artigos):")
    for colecao, lista_referencias in referencias.items():
        resultado = contar_referencias(lista_referencias, mapas[colecao])
        print(
            f"- {colecao}: {resultado['referencias']} referência(s), "
            f"{resultado['resolvidas']} resolvida(s), "
            f"{resultado['descartadas']} descartada(s)."
        )


def importar_dados(
    db: Database,
    dados: dict[str, list[dict[str, Any]]],
    limite: int,
) -> None:
    trabalhos = dados["artigos"][:limite]

    # Prepara as instituições, incluindo as afiliadas mais recentes dos autores.
    instituicoes_brutas = deduplicar_registros(dados["instituicoes"])
    autores_brutos = deduplicar_registros(dados["autores"])
    periodicos_brutos = deduplicar_registros(dados["periodicos"])
    areas_brutas = deduplicar_registros(dados["areas_pesquisa"])

    # A ordem de gravação respeita as dependências entre as coleções.
    documentos_instituicoes = [
        documento
        for registro in instituicoes_brutas
        if (documento := transformar_instituicao(registro)) is not None
    ]
    mapa_instituicoes = sincronizar_colecao(
        db,
        "instituicoes",
        documentos_instituicoes,
    )
    mapa_instituicoes.update(
        buscar_mapa_ids(
            db,
            "instituicoes",
            [identificador for item in trabalhos for identificador in obter_ids_instituicoes(item)]
            + [
                identificador
                for autor in autores_brutos
                if (identificador := obter_instituicao_autor(autor))
            ],
        )
    )

    documentos_periodicos = [
        documento
        for registro in periodicos_brutos
        if (documento := transformar_periodico(registro)) is not None
    ]
    mapa_periodicos = sincronizar_colecao(
        db,
        "periodicos",
        documentos_periodicos,
    )
    mapa_periodicos.update(
        buscar_mapa_ids(
            db,
            "periodicos",
            [identificador for item in trabalhos if (identificador := obter_id_periodico(item))],
        )
    )

    documentos_areas = [
        documento
        for registro in areas_brutas
        if (documento := transformar_area(registro)) is not None
    ]
    mapa_areas = sincronizar_colecao(
        db,
        "areas_pesquisa",
        documentos_areas,
    )
    mapa_areas.update(
        buscar_mapa_ids(
            db,
            "areas_pesquisa",
            [identificador for item in trabalhos for identificador in obter_ids_areas(item)],
        )
    )

    documentos_autores = [
        documento
        for registro in autores_brutos
        if (documento := transformar_autor(registro, mapa_instituicoes)) is not None
    ]
    mapa_autores = sincronizar_colecao(
        db,
        "autores",
        documentos_autores,
    )
    mapa_autores.update(
        buscar_mapa_ids(
            db,
            "autores",
            [identificador for item in trabalhos for identificador in obter_ids_autores(item)],
        )
    )

    documentos_artigos = [
        documento
        for trabalho in trabalhos
        if (
            documento := transformar_artigo(
                trabalho,
                mapa_periodicos,
                mapa_autores,
                mapa_areas,
            )
        ) is not None
    ]
    sincronizar_colecao(
        db,
        "artigos",
        documentos_artigos,
    )

    mapas_referencias = {
        "instituicoes": mapa_instituicoes,
        "periodicos": mapa_periodicos,
        "areas_pesquisa": mapa_areas,
        "autores": mapa_autores,
    }
    imprimir_resumo_referencias(trabalhos, mapas_referencias)

    logger.info(
        "Importação concluída: %d artigo(s) consultado(s), %d artigo(s) preparado(s) para gravação.",
        len(trabalhos),
        len(documentos_artigos),
    )


# ============================================================
# EXECUÇÃO
# ============================================================


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Importar produção científica do OpenAlex para o MongoDB."
    )
    parser.add_argument(
        "--origem",
        choices=["api", "arquivo"],
        default="api",
        help="Origem dos dados: API OpenAlex ou cache JSON local.",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=250,
        help="Quantidade máxima de artigos a importar (padrão: 250).",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=ARQUIVO_CACHE,
        help="Caminho do arquivo de cache JSON.",
    )
    args = parser.parse_args()

    if args.limite < 1 or args.limite > 10000:
        parser.error("--limite deve estar entre 1 e 10000.")

    db = get_db()
    db.client.admin.command("ping")
    logger.info("Conexão com MongoDB validada.")

    if args.origem == "api":
        dados, respostas = coletar_dados_api(args.limite)
        salvar_cache(
            respostas,
            args.cache,
            args.limite,
            [obter_id(item) for item in dados["artigos"] if obter_id(item)],
        )
    else:
        cache = carregar_cache(args.cache)
        respostas = cache["respostas"]
        ids_selecionados = set(cache.get("trabalhos_selecionados", []))
        trabalhos_cache = deduplicar_registros(
            obter_resultados_cache(respostas, "works")
        )
        if ids_selecionados:
            trabalhos_cache = [
                item for item in trabalhos_cache if obter_id(item) in ids_selecionados
            ]

        dados = {
            "instituicoes": deduplicar_registros(
                obter_resultados_cache(respostas, "institutions")
            ),
            "periodicos": deduplicar_registros(
                obter_resultados_cache(respostas, "sources")
            ),
            "areas_pesquisa": deduplicar_registros(
                obter_resultados_cache(respostas, "topics")
            ),
            "autores": deduplicar_registros(
                obter_resultados_cache(respostas, "authors")
            ),
            "artigos": trabalhos_cache,
        }

        if not dados["artigos"]:
            raise ValueError(
                "O cache não contém trabalhos OpenAlex. Gere novamente com --origem api."
            )

        logger.info("Cache carregado: %d artigo(s) disponível(is).", len(dados["artigos"]))

    importar_dados(db, dados, args.limite)
    criar_indices(db)
    logger.info("Índices das cinco coleções verificados/criados.")
    print("Importação finalizada.")


if __name__ == "__main__":
    main()
