# DSP-OpenAlex

## Produção científica do Ceará em Computação e Engenharia de Software (2015–2026)

Projeto acadêmico desenvolvido com Python, FastAPI e MongoDB para coletar, armazenar, consultar e analisar dados científicos abertos disponibilizados pela [OpenAlex](https://openalex.org/).

O estudo utiliza um recorte temático de **Ciência da Computação (campo 17 do OpenAlex)**, relacionado a instituições identificadas no Ceará, considerando o período de **2015 a 2026**.

## Objetivos

- Coletar trabalhos científicos e seus metadados na API OpenAlex.
- Persistir instituições, autores, fontes de publicação, áreas de pesquisa e artigos em coleções MongoDB.
- Disponibilizar operações de consulta e gerenciamento por meio de uma API REST.
- Oferecer análises agregadas e gráficos para explorar a amostra coletada.

## Tecnologias

- Python
- FastAPI e Uvicorn
- MongoDB e PyMongo
- Pydantic
- HTTPX
- Matplotlib
- OpenAlex API

## Estrutura do projeto

```text
DSP-OpenAlex/
├── app/
│   ├── routers/
│   │   ├── analises.py
│   │   ├── areas.py
│   │   ├── artigos.py
│   │   ├── autores.py
│   │   ├── instituicoes.py
│   │   └── periodicos.py
│   ├── schemas/
│   │   ├── analise.py
│   │   ├── area.py
│   │   ├── artigo.py
│   │   ├── autor.py
│   │   ├── instituicao.py
│   │   └── periodico.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   └── utils.py
├── dados/
│   └── openalex_cache.json
├── graficos/
│   ├── autores_mais_produtivos.png
│   ├── producao_por_instituicao.png
│   ├── publicacoes_por_ano.png
│   ├── publicacoes_por_area.png
│   └── publicacoes_por_periodico.png
├── scripts/
│   ├── gerar_graficos.py
│   └── importar_openalex.py
├── .env.example
├── .gitignore
└── requirements.txt
```

## Modelo de dados

O banco padrão é `openalex_dados_abertos` e utiliza cinco coleções:

| Coleção | Conteúdo |
| --- | --- |
| `instituicoes` | Instituições identificadas pelo OpenAlex, incluindo nome, país, cidade e região. |
| `autores` | Autores, identificadores, métricas e instituição associada no cadastro do autor. |
| `periodicos` | Periódicos e outras fontes de publicação. |
| `areas_pesquisa` | Tópicos e classificações de pesquisa do OpenAlex. |
| `artigos` | Trabalhos científicos, datas, citações, autores, áreas e informações de acesso aberto. |

As relações entre documentos são armazenadas por identificadores MongoDB (`ObjectId`). O ETL registra no artigo referências para autores, áreas e fonte de publicação; os autores possuem uma referência para a instituição associada ao respectivo cadastro.

## Configuração do ambiente

### 1. Pré-requisitos

- Python 3.10 ou superior.
- MongoDB Community Server em execução local ou uma instância MongoDB acessível.
- Git.

### 2. Clonar o repositório

```bash
git clone https://github.com/vinisantoszx/DSP-OpenAlex.git
cd DSP-OpenAlex
```

### 3. Criar e ativar o ambiente virtual

No Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

No Linux ou macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 4. Instalar as dependências

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configurar as variáveis de ambiente

Copie `.env.example` para um arquivo chamado `.env` e ajuste os valores conforme seu ambiente:

```env
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DB=openalex_dados_abertos
OPENALEX_API_KEY=
```

A chave da API OpenAlex pode ser informada em `OPENALEX_API_KEY` quando disponível. O arquivo `.env` contém configurações locais e não deve ser enviado ao repositório.

## Importação dos dados

O script `scripts/importar_openalex.py` oferece duas origens.

**Consultar a API OpenAlex e atualizar o cache local:**

```bash
python -m scripts.importar_openalex --origem api --limite 250
```

**Importar a partir do cache salvo, sem fazer novas consultas à API:**

```bash
python -m scripts.importar_openalex --origem arquivo --limite 250
```

O limite padrão é 250 artigos. A seleção distribui a amostra entre os anos de 2015 a 2026, consultando o campo de Ciência da Computação e instituições relacionadas ao recorte do estudo. O processo sincroniza os registros por identificador OpenAlex, resolve referências entre as coleções e cria os índices necessários.

O cache utilizado pelo projeto fica em `dados/openalex_cache.json`. A opção `--origem arquivo` permite repetir a importação sem depender de uma nova consulta à API.

> **Nota metodológica:** a quantidade de artigos selecionados por ano é uma distribuição da amostra para permitir comparação entre os anos. Portanto, o gráfico anual apresenta a composição da amostra coletada, e não o total de toda a produção científica publicada em cada ano. Os resultados também dependem da cobertura e dos registros disponíveis no OpenAlex.

## Executar a API

Com o ambiente virtual ativo e o MongoDB em execução:

```bash
python -m uvicorn app.main:app --reload
```

A API ficará disponível localmente em:

- Raiz: http://127.0.0.1:8000/
- Verificação do MongoDB: http://127.0.0.1:8000/health
- Documentação interativa Swagger: http://127.0.0.1:8000/docs

### Recursos da API

| Grupo | Prefixo | Operações principais |
| --- | --- | --- |
| Instituições | `/instituicoes` | Criar, listar, buscar, atualizar e excluir instituições; listar autores vinculados. |
| Autores | `/autores` | Criar, listar, buscar, atualizar e excluir autores; consultar artigos do autor. |
| Periódicos/fontes | `/periodicos` | Criar, listar, buscar, atualizar e excluir fontes; consultar artigos da fonte. |
| Áreas de pesquisa | `/areas-pesquisa` | Criar, listar, buscar, atualizar e excluir áreas; consultar artigos da área. |
| Artigos | `/artigos` | Criar, listar, buscar, atualizar e excluir artigos; operações em lote e análise do plano de execução. |
| Análises | `/analises` | Consultas agregadas e paginadas da produção científica. |

### Endpoints de análise

Todos os endpoints de análise aceitam, quando aplicável, os parâmetros `ano_inicio`, `ano_fim`, `pagina` e `limite`.

| Método | Endpoint | Resultado |
| --- | --- | --- |
| GET | `/analises/publicacoes-por-ano` | Quantidade de publicações e citações por ano, com média de citações. |
| GET | `/analises/producao-por-instituicao` | Publicações e citações agrupadas por instituição localizada no Ceará. |
| GET | `/analises/autores-mais-produtivos` | Autores ordenados por quantidade de publicações e citações dos artigos. |
| GET | `/analises/publicacoes-por-periodico` | Publicações agrupadas por periódico ou fonte de publicação. |
| GET | `/analises/publicacoes-por-area` | Publicações agrupadas por área; permite filtrar pelo parâmetro `campo`. |

Os parâmetros e formatos completos de entrada e saída podem ser consultados no Swagger em `/docs`.

## Geração dos gráficos

Com o MongoDB em execução, execute:

```bash
python -m scripts.gerar_graficos
```

Os arquivos PNG são salvos no diretório `graficos/`:

1. `publicacoes_por_ano.png`
2. `producao_por_instituicao.png`
3. `autores_mais_produtivos.png`
4. `publicacoes_por_periodico.png`
5. `publicacoes_por_area.png`

Os gráficos apresentam os dez primeiros resultados das respectivas consultas, quando disponíveis. O gráfico anual deve ser interpretado conforme a nota metodológica sobre a amostra balanceada.

## Fonte dos dados

Os dados científicos são obtidos da [API OpenAlex](https://api.openalex.org/). Consulte também a [documentação oficial da API](https://docs.openalex.org/).

## Observações

- O projeto utiliza dados abertos disponibilizados pelo OpenAlex; nomes, vínculos e métricas refletem os registros existentes na fonte no momento da coleta.
- A instituição associada ao autor no cadastro não representa necessariamente o vínculo histórico do autor em cada publicação.
- A classificação de fontes do OpenAlex pode incluir repositórios e plataformas, além de periódicos tradicionais.
- Para reproduzir os resultados, utilize o cache versionado ou execute novamente o processo de importação, observando que os dados da API podem mudar ao longo do tempo.
