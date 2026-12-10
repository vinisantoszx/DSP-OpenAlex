# DSP-OpenAlex

## Produção científica do Ceará em Computação e Engenharia de Software (2015–2026)

Projeto acadêmico desenvolvido com Python, FastAPI e MongoDB para coletar, armazenar, consultar e analisar dados científicos abertos disponibilizados pela [API OpenAlex](https://api.openalex.org/).

O estudo utiliza um recorte temático de Ciência da Computação (campo 17 do OpenAlex), considerando trabalhos publicados entre 2015 e 2026 e instituições relacionadas ao estado do Ceará.

## Objetivos

- Coletar trabalhos científicos e seus metadados na API OpenAlex.
- Organizar instituições, autores, fontes de publicação, áreas de pesquisa e artigos em cinco coleções MongoDB.
- Disponibilizar operações de consulta e gerenciamento por meio de uma API REST.
- Produzir análises agregadas e gráficos para explorar a amostra coletada.

## Tecnologias

- Python 3.10+
- FastAPI e Uvicorn
- MongoDB e PyMongo
- Pydantic
- HTTPX
- Matplotlib
- API OpenAlex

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

## Modelagem de dados

O banco utilizado é `openalex_dados_abertos`. Os dados são organizados nas cinco coleções abaixo.

| Coleção | Conteúdo principal |
| --- | --- |
| `instituicoes` | Identificador OpenAlex, nome, país, cidade, região e situação da instituição. |
| `autores` | Identificador OpenAlex, nome, ORCID, métricas e referência à instituição associada ao cadastro do autor. |
| `periodicos` | Periódicos e outras fontes de publicação, com identificador, nome e metadados da fonte. |
| `areas_pesquisa` | Tópicos e classificações de pesquisa disponibilizados pelo OpenAlex. |
| `artigos` | Trabalhos científicos, título, ano, data, citações, tipo, autores, áreas, fonte e informações de acesso aberto. |

### Relacionamentos e cardinalidade

Os relacionamentos entre coleções são implementados por referências `ObjectId`, evitando duplicar os dados completos de uma entidade em vários documentos.

- **Instituições 1:N autores:** uma instituição pode estar associada a vários autores; cada documento de autor mantém uma referência `instituicao_id` para a instituição associada ao seu cadastro.
- **Autores N:N artigos:** um artigo pode possuir vários autores e um autor pode participar de vários artigos. A relação é armazenada em `artigos.autor_ids`.
- **Áreas de pesquisa N:N artigos:** um artigo pode estar classificado em várias áreas e uma área pode classificar vários artigos. A relação é armazenada em `artigos.area_ids`.
- **Fontes de publicação 1:N artigos:** uma fonte pode estar relacionada a vários artigos; cada artigo pode referenciar uma fonte por `periodico_id`, quando essa informação estiver disponível.
- **Correspondência 1:1 com a origem:** para cada entidade importada, o identificador externo `openalex_id` identifica seu documento correspondente no MongoDB. Índices únicos impedem duplicações desse identificador dentro de cada coleção.

A associação entre artigos e instituições é **derivada**, percorrendo `artigos.autor_ids` até `autores.instituicao_id` e, em seguida, consultando `instituicoes`. Portanto, o contrato da coleção `artigos` não possui o campo `instituicao_ids`. Essa estratégia mantém a instituição vinculada ao cadastro do autor em um único local e permite que as análises sejam realizadas por agregações com `$unwind` e `$lookup`.

### Justificativa da modelagem

A separação em coleções reduz redundância e facilita a atualização de instituições, autores, fontes e áreas sem replicar seus dados em cada artigo. As referências por identificadores mantêm os relacionamentos explícitos. As relações N:N são representadas por listas de referências no documento de artigo, enquanto a instituição do autor é mantida como referência no documento de autor. Índices em identificadores externos e campos consultados com frequência ajudam a preservar a integridade e melhorar as consultas.

> **Limitação de interpretação:** `autores.instituicao_id` representa a instituição associada ao cadastro do autor na coleta. Esse vínculo não garante, necessariamente, que seja a instituição do autor na época de cada publicação. As análises institucionais devem ser interpretadas considerando essa limitação.

## Instalação e configuração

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

### 5. Configurar o arquivo .env

Crie uma cópia de `.env.example` com o nome `.env` na raiz do projeto. Ajuste as variáveis para o ambiente local:

```env
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DB=openalex_dados_abertos
OPENALEX_API_KEY=sua_chave_openalex
```

A variável `MONGODB_URI` informa o endereço do servidor MongoDB; `MONGODB_DB` define o banco utilizado; e `OPENALEX_API_KEY` recebe a chave de acesso da API, quando disponível. Não compartilhe a chave e não envie o arquivo `.env` ao GitHub. O arquivo `.env.example` serve apenas como modelo.

## Importação dos dados: etapa obrigatória

**Antes de iniciar a API ou gerar os gráficos, execute o ETL.** Além de importar e relacionar os documentos, o processo cria os índices utilizados pelo projeto. Sem essa etapa, o banco pode não conter as coleções e os índices esperados.

Com o MongoDB em execução e o ambiente virtual ativado, execute na raiz do projeto:

```bash
python -m scripts.importar_openalex
```

Por padrão, o script consulta a API OpenAlex e utiliza o limite configurado no próprio ETL (250 trabalhos). Para escolher explicitamente a origem:

**Consultar a API e atualizar o cache local:**

```bash
python -m scripts.importar_openalex --origem api --limite 250
```

**Importar a partir do cache existente, sem realizar novas consultas à API:**

```bash
python -m scripts.importar_openalex --origem arquivo --limite 250
```

O cache fica em `dados/openalex_cache.json`. A opção `arquivo` permite repetir a importação usando os dados já coletados. O ETL sincroniza os registros por identificador OpenAlex, resolve as referências entre as coleções e cria os índices necessários.

## Executar a API

Somente depois de concluir a importação, inicie a aplicação:

```bash
python -m uvicorn app.main:app --reload
```

Endereços locais:

- API: http://127.0.0.1:8000/
- Verificação da conexão MongoDB: http://127.0.0.1:8000/health
- Documentação interativa Swagger: http://127.0.0.1:8000/docs

### Exemplo de requisição

Listar instituições:

```bash
curl http://127.0.0.1:8000/instituicoes/
```

Consultar a produção por instituição:

```bash
curl "http://127.0.0.1:8000/analises/producao-por-instituicao?ano_inicio=2015&ano_fim=2026&pagina=1&limite=10"
```

Exemplo ilustrativo de resposta resumida de uma análise paginada (os valores dependem dos dados existentes no MongoDB):

```json
{
  "total": 1,
  "pagina": 1,
  "limite": 10,
  "total_paginas": 1,
  "dados": [
    {
      "instituicao_id": "65f1a2b3c4d5e6f789012345",
      "instituicao": "Nome da instituição",
      "cidade": "Fortaleza",
      "estado_regiao": "Ceará",
      "total_publicacoes": 12,
      "total_citacoes": 85
    }
  ]
}
```

Os nomes exatos dos campos e os modelos completos de resposta podem ser consultados no Swagger em `/docs`.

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

Os endpoints de análise aceitam, quando aplicável, `ano_inicio`, `ano_fim`, `pagina` e `limite`.

| Método | Endpoint | Resultado |
| --- | --- | --- |
| GET | `/analises/publicacoes-por-ano` | Quantidade de publicações e citações por ano, com média de citações. |
| GET | `/analises/producao-por-instituicao` | Publicações e citações agrupadas por instituição localizada no Ceará. |
| GET | `/analises/autores-mais-produtivos` | Autores ordenados por quantidade de publicações e citações, vinculados a instituições do Ceará. |
| GET | `/analises/publicacoes-por-periodico` | Publicações agrupadas por periódico ou fonte de publicação. |
| GET | `/analises/publicacoes-por-area` | Publicações agrupadas por área; permite filtrar pelo parâmetro `campo`. |

## Geração dos gráficos

Com o ETL concluído e o MongoDB em execução, execute:

```bash
python -m scripts.gerar_graficos
```

Os cinco gráficos são salvos em `graficos/`:

### Publicações por ano

![Distribuição da amostra de artigos por ano](graficos/publicacoes_por_ano.png)

### Produção por instituição

![Instituições do Ceará com maior produção científica](graficos/producao_por_instituicao.png)

### Autores mais produtivos

![Autores mais produtivos vinculados a instituições do Ceará](graficos/autores_mais_produtivos.png)

### Fontes de publicação

![Fontes de publicação com mais artigos](graficos/publicacoes_por_periodico.png)

### Publicações por área de pesquisa

![Áreas de pesquisa com mais publicações](graficos/publicacoes_por_area.png)

Os gráficos apresentam os dez primeiros resultados das respectivas consultas, quando disponíveis. As consultas de produção por instituição e de autores mais produtivos consideram instituições brasileiras cujo estado/região corresponde ao Ceará.

> **Nota metodológica:** a amostra é distribuída entre os anos de 2015 e 2026 para permitir comparação temporal. O gráfico anual apresenta a composição da amostra coletada, e não o total de toda a produção científica publicada em cada ano. Os resultados também dependem da cobertura e dos registros disponíveis no OpenAlex.

## Fonte dos dados

- [API OpenAlex](https://api.openalex.org/)
- [Documentação oficial OpenAlex](https://docs.openalex.org/)

## Observações finais

- O projeto utiliza dados abertos do OpenAlex; nomes, vínculos e métricas refletem os registros disponíveis no momento da coleta.
- A instituição associada ao autor no cadastro não representa necessariamente seu vínculo histórico em cada publicação.
- As fontes do OpenAlex podem incluir repositórios e plataformas, além de periódicos tradicionais.
- Para reproduzir os resultados, utilize o cache existente ou execute novamente o ETL. Uma nova coleta pode produzir resultados diferentes porque os dados da API são atualizados.
