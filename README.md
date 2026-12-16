<div align="center">

# 🏛️ PNCP Serverless Lakehouse & MCP Server

**Serverless Data Lakehouse na AWS (Terraform IaC) + Servidor MCP (Model Context Protocol) para análise de licitações públicas brasileiras em linguagem natural.**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-Package_Manager-DE5FE9?style=for-the-badge&logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![AWS](https://img.shields.io/badge/AWS-S3_%7C_Glue_%7C_Athena-232F3E?style=for-the-badge&logo=amazonaws&logoColor=FF9900)](https://aws.amazon.com/)
[![Terraform](https://img.shields.io/badge/Terraform-IaC-7B42BC?style=for-the-badge&logo=terraform&logoColor=white)](https://www.terraform.io/)
[![MCP SDK v2](https://img.shields.io/badge/MCP-SDK_v2-000000?style=for-the-badge)](https://modelcontextprotocol.io/)
[![CI](https://img.shields.io/github/actions/workflow/status/jsantos-aie/pncp-lakehouse-mcp/ci.yml?style=for-the-badge&label=CI%20%7C%20Pytest)](https://github.com/jsantos-aie/pncp-lakehouse-mcp/actions/workflows/ci.yml)
[![Daily PNCP Extraction](https://img.shields.io/github/actions/workflow/status/jsantos-aie/pncp-lakehouse-mcp/extract_pncp.yml?style=for-the-badge&label=Daily%20Pipeline)](https://github.com/jsantos-aie/pncp-lakehouse-mcp/actions/workflows/extract_pncp.yml)
[![M8ven Score](https://m8ven.ai/badge/mcp/jsantos-aie-pncp-lakehouse-mcp-deeyg8?v=b41e352e27bf020da252b0e8567ec216)](https://m8ven.ai/mcp/jsantos-aie-pncp-lakehouse-mcp-deeyg8?s=readme)

[Fluxo de Execução](#-fluxo-de-execução-end-to-end) • [Segurança & Guardrails](#-segurança--guardrails-by-design) • [Tools MCP](#-mcp-tools-expostas) • [Camada Silver](#-camada-silver-apache-iceberg) • [Como Rodar](#-como-rodar) • [Roadmap](#-roadmap)

</div>

---

## 🎯 Visão Geral

Este projeto resolve um problema real de Engenharia de Dados e IA: **como expor dados públicos governamentais (PNCP — Santa Catarina) para LLMs de forma automatizada, barata, reproduzível e segura**, sem dar acesso destrutivo ao Data Lake e sem estourar a janela de contexto do modelo.

* **Ingestão Resiliente & Completa:** Pipeline diário via GitHub Actions (autenticado por **OIDC**, sem chaves estáticas) com paginação completa, múltiplas modalidades, deduplicação por `numeroControlePNCP`, *retry/backoff* exponencial e suporte a *backfill* via CLI.
* **Infraestrutura como Código (Terraform):** Bucket S3 privado (resultados do Athena expiram em 7 dias), AWS Glue com **Partition Projection** (dispensando Crawler/`MSCK`) e Workgroups do Athena com corte rígido de scan (**100 MB por query** para o MCP).
* **Camada Silver em Apache Iceberg:** Parquet + `zstd`, atualizada todo dia por `MERGE` idempotente. A mesma consulta lê cerca de **200× menos bytes** que na camada bruta.
* **AI-Native (MCP):** Servidor MCP em Python (`stdio`) com validador SQL em passagem única, dicionário de dados exposto ao modelo, ferramentas marcadas como somente leitura e suíte de testes em CI (`pytest`).

---

## 🔄 Fluxo de Execução End-to-End

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Usuário (Claude Desktop / Code)
    participant GA as ⚙️ GitHub Actions (OIDC)
    participant PNCP as 🌐 API Pública PNCP (SC)
    participant S3 as 🪣 Amazon S3 (Raw + Silver)
    participant LLM as 🤖 Claude (MCP Client)
    participant MCP as 🛡️ MCP Server (Python / SDK v2)
    participant Glue as 📚 AWS Glue Catalog
    participant Athena as ⚡ Amazon Athena

    rect rgba(59, 130, 246, 0.12)
        Note over GA, Athena: FASE 1 — Ingestão Diária via OIDC (Paginação completa + Retry/Backoff + Deduplicação)
        GA->>PNCP: extract_pncp.py (GET modalidades 4, 5, 6, 7, 8, 9, 12 — todas as páginas)
        PNCP-->>GA: Payloads JSON paginados
        GA->>S3: Upload JSONL particionado em s3://pncp-lakehouse-jsantos/raw/uf=SC/dt=YYYY-MM-DD/
        GA->>Athena: build_silver.py (MERGE INTO silver_contratacoes, workgroup pncp_etl)
        Athena->>S3: Parquet/Iceberg em s3://pncp-lakehouse-jsantos/silver/contratacoes/
    end

    rect rgba(16, 185, 129, 0.12)
        Note over User, Glue: FASE 2 — Descoberta Autônoma de Schema via MCP
        User->>LLM: "Quais as 5 maiores contratações em SC?"
        LLM->>MCP: Tool call: read_data_dictionary()
        MCP-->>LLM: Tabelas, modalidades e armadilhas conhecidas dos dados
        LLM->>MCP: Tool call: list_tables()
        MCP->>Glue: get_tables(DatabaseName="pncp_lakehouse")
        Glue-->>MCP: ["raw_contratacoes", "silver_contratacoes"]
        MCP-->>LLM: Lista de tabelas disponíveis
        LLM->>MCP: Tool call: describe_table("silver_contratacoes")
        MCP->>Glue: get_table() -> Columns + PartitionKeys
        Glue-->>MCP: Schema completo
        MCP-->>LLM: Metadados estruturados
    end

    rect rgba(245, 158, 11, 0.12)
        Note over LLM, Athena: FASE 3 — Validador Single-Pass, Guardrails e Workgroup com Scan Cutoff (100 MB)
        LLM->>MCP: Tool call: run_read_only_query(sql)
        Note over MCP: Tokenizer de passagem única (strings, aspas duplas, comentários)<br/>Bloqueia múltiplas queries e DDL/DML (DROP, UNLOAD, CTAS, MSCK...)

        alt Query bloqueada pelo Validador
            MCP-->>LLM: Raise ToolError("Operação bloqueada: ...")
            Note over LLM: Modelo recebe o motivo exato e reescreve a SQL sozinho
        else Query Read-Only válida (SELECT / WITH / SHOW / DESCRIBE)
            MCP->>Athena: start_query_execution(sql, WorkGroup="pncp_mcp_readonly")
            loop Polling de Status (Timeout rígido de 60s)
                MCP->>Athena: get_query_execution(QueryExecutionId)
                Athena-->>MCP: QUEUED / RUNNING / SUCCEEDED
            end
            Note over MCP: Proteção de Contexto: MaxResults = 50 linhas (preservando NULL)
            Athena-->>MCP: ResultSet estruturado (até 50 registros)
            MCP-->>LLM: JSON com linhas tipadas, truncated, data_scanned_bytes e execution_time_ms
            LLM-->>User: 📊 Resposta analítica consolidada em linguagem natural
        end
    end
```

---

## 🛡️ Segurança & Guardrails by Design

| Camada | Mecanismo Implementado | Proteção Garantida |
| :--- | :--- | :--- |
| **Autenticação CI/CD** | **GitHub OIDC** (`role-to-assume` em `infra/iam.tf` e `infra/silver_iam.tf`) | Sem chaves estáticas. Escreve só em `raw/*` e `silver/*`; Athena só no workgroup `pncp_etl`; Glue só no database `pncp_lakehouse`. |
| **IAM (MCP Read-Only)** | Role `pncp-mcp-readonly` assumida pelo perfil local `pncp-mcp` (Terraform) | Restringe leitura ao database `pncp_lakehouse`, workgroup `pncp_mcp_readonly` e prefixos S3 `raw/*` e `silver/*`. |
| **Validador SQL** | *Tokenizer* de passagem única + 19 testes em `pytest` | Bloqueia *multi-statements* e DDL/DML sem falhar em `'a--' ; DROP` ou identificadores `"update"`. |
| **Controle de Custo** | Workgroup Athena (`bytes_scanned_cutoff_per_query = 100 MB`) + Timeout 60s | Cancela queries pesadas ou travadas (`stop_query_execution`) e limpa `athena-results/` em 7 dias. |
| **Proteção de Contexto** | `MAX_ROWS = 50` + `ToolError` (MCP SDK v2) | Impede estouro de tokens no LLM e devolve erros estruturados para autocorreção da query. |

---

## 🛠️ MCP Tools Expostas

O servidor (`src/mcp_server.py`) expõe 4 ferramentas, todas marcadas como somente leitura (`readOnlyHint`), e 1 resource:

| Tool | Parâmetros | Descrição |
| :--- | :--- | :--- |
| `read_data_dictionary` | — | Retorna o dicionário de dados: tabelas, códigos de modalidade e armadilhas conhecidas de qualidade. |
| `list_tables` | — | Consulta o AWS Glue Data Catalog e lista todas as tabelas do Lakehouse. |
| `describe_table` | `table_name: str` | Retorna colunas e tipos (`struct` aninhados inclusos) e as `PartitionKeys` da camada bruta (`uf`, `dt`). |
| `run_read_only_query` | `sql: str` | Valida a consulta, executa no Workgroup do Athena com timeout de 60s e retorna até 50 linhas, com `truncated`, `data_scanned_bytes` e `execution_time_ms`. |

O mesmo dicionário também é publicado como resource MCP em `pncp://schema/dictionary`.

---

## 🧊 Camada Silver (Apache Iceberg)

A tabela `silver_contratacoes` (Parquet + compressão `zstd`, particionada por `uf` e `dt_referencia`) é deduplicada com `MERGE` idempotente, que só grava o dado mais novo a partir de `dataAtualizacaoGlobal`. O pipeline diário atualiza a Silver logo depois da extração.

**Ganho medido (benchmark de custo das consultas de referência, 29/11/2026):** a mesma soma de `valor_total_estimado` para SC em `2026-11-27` lê **869.213 bytes** na `raw_contratacoes` (JSONL) contra **4.152 bytes** na `silver_contratacoes` (Iceberg/Parquet), cerca de **200× menos**.

---

## 🚀 Como Rodar

### Pré-requisitos
* [`uv`](https://docs.astral.sh/uv/getting-started/installation/) e [`terraform`](https://developer.hashicorp.com/terraform/downloads) (>= 1.6)
* Credenciais AWS configuradas localmente (`aws configure`) em `us-east-2`

### 1. Clone, instale e rode os testes
```bash
git clone https://github.com/jsantos-aie/pncp-lakehouse-mcp.git
cd pncp-lakehouse-mcp
uv sync --dev
uv run pytest -v
```

### 2. Provisione a infraestrutura na AWS (Terraform)
```bash
cd infra
terraform init
terraform apply
```

### 3. Execute o extrator e a Silver (ou faça backfill de uma data específica)
```bash
# Dry-run local (sem upload para o S3)
uv run python src/extract_pncp.py --date 2026-11-27 --dry-run

# Upload real para o S3
uv run python src/extract_pncp.py --date 2026-11-27

# Atualiza a Silver (Iceberg) para a mesma data
uv run python src/build_silver.py --date 2026-11-27
```

### 4. Crie o perfil AWS somente leitura do MCP

O servidor MCP não usa suas credenciais diretamente: ele assume a role `pncp-mcp-readonly`, criada pelo Terraform. Pegue o ARN:

```bash
terraform -chdir=infra output -raw mcp_readonly_role_arn
```

E adicione ao `~/.aws/config`, trocando o ARN:

```ini
[profile pncp-mcp]
role_arn = arn:aws:iam::<ID_DA_CONTA>:role/pncp-mcp-readonly
source_profile = default
region = us-east-2
```

### 5. Conecte ao Claude Code ou Claude Desktop

<details>
<summary><b>Opção A — Claude Code (CLI)</b></summary>

```bash
claude mcp add-json -s user pncp-athena '{"command":"uv","args":["--directory","/caminho/absoluto/para/pncp-lakehouse-mcp","run","python","-m","src.mcp_server"],"env":{"AWS_PROFILE":"pncp-mcp","AWS_DEFAULT_REGION":"us-east-2","ATHENA_WORKGROUP":"pncp_mcp_readonly"}}'
```

</details>

<details>
<summary><b>Opção B — Claude Desktop (macOS)</b></summary>

Com o app fechado (`Cmd + Q`), adicione ao `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "pncp-athena": {
      "command": "/caminho/completo/para/uv",
      "args": [
        "--directory",
        "/caminho/absoluto/para/pncp-lakehouse-mcp",
        "run",
        "python",
        "-m", "src.mcp_server"
      ],
      "env": {
        "AWS_PROFILE": "pncp-mcp",
        "AWS_DEFAULT_REGION": "us-east-2",
        "ATHENA_WORKGROUP": "pncp_mcp_readonly"
      }
    }
  }
}
```

</details>

### 6. Rode o benchmark de custo
```bash
AWS_PROFILE=pncp-mcp uv run python -m evals.run_eval
```

---

## 📂 Estrutura do Projeto

```text
pncp-lakehouse-mcp/
├── .github/workflows/
│   ├── ci.yml                    # Checagem de sintaxe + testes (pytest) em todo push e PR
│   └── extract_pncp.yml          # Pipeline diário via OIDC: extração + Silver (cron + backfill manual)
├── infra/
│   ├── versions.tf               # Provider AWS e versão mínima do Terraform
│   ├── variables.tf              # Parâmetros do Lakehouse e limite de scan
│   ├── s3.tf                     # Bucket privado + lifecycle de 7 dias em athena-results/
│   ├── glue_athena.tf            # Glue com Partition Projection + Workgroups Athena (MCP 100 MB, ETL 1 GB)
│   ├── iam.tf                    # OIDC GitHub Actions + Role Read-Only do MCP
│   ├── silver_iam.tf             # Permissões mínimas da Silver (pipeline e MCP)
│   ├── outputs.tf                # ARNs e nomes dos recursos provisionados
│   └── terraform.tfvars.example  # Exemplo de variáveis para outro ambiente
├── src/
│   ├── extract_pncp.py           # Extrator paginado com retry, deduplicação e CLI de backfill
│   ├── build_silver.py           # MERGE idempotente da raw para a Silver em Iceberg
│   ├── data_dictionary.py        # Dicionário de dados exposto ao modelo
│   └── mcp_server.py             # Servidor MCP (Glue + Athena + Validador SQL single-pass)
├── evals/
│   ├── questions.json            # 15 perguntas de referência com SQL e comportamento esperado
│   └── run_eval.py               # Benchmark de custo das consultas de referência
├── tests/
│   ├── test_extract_pncp.py      # Testes de paginação, 204 e deduplicação
│   ├── test_sql_validator.py     # 19 cenários de segurança do validador SQL
│   ├── test_athena_parsing.py    # Leitura de resultados DDL/DML, tipos e truncamento
│   └── test_server_startup.py    # Sobe o servidor e confere ferramentas e resource via MCP
├── pyproject.toml                # Dependências, uv e configuração do pytest
├── uv.lock                       # Árvore determinística de pacotes
└── .python-version               # Python 3.13
```

---

## 🗺️ Roadmap

- [x] Ingestão diária automatizada com paginação completa, retry/backoff e backfill (PNCP → S3 Raw)
- [x] Infraestrutura como Código (Terraform) com Partition Projection no Glue, Workgroup com limite de scan e OIDC
- [x] Servidor MCP local (`stdio`) com validador SQL em passagem única, `PartitionKeys`, `ToolError` e CI com `pytest`
- [x] Camada Silver em Apache Iceberg com `MERGE` idempotente
- [ ] Captura de atualizações via `/contratacoes/atualizacao`
- [ ] Camada Gold (agregações analíticas por órgão/modalidade)
- [ ] **Deploy Remoto MCP:** Expor o servidor via `streamable-http` com autenticação Bearer na AWS (App Runner / Lambda)

## ⚠️ Limitações conhecidas

- **Valor homologado nulo em modalidades com disputa:** licitações como Pregão Eletrônico são publicadas sem valor homologado na foto D-2; o valor só aparece semanas depois via endpoint de atualização.
- **Escopo geográfico:** a ingestão atual cobre apenas `SC` (expansível alterando a lista de UFs).
- **Execução do MCP:** o servidor MCP roda apenas localmente via `stdio`.

---

<div align="center">
Desenvolvido por <b>José Santos</b> — Data & AI Engineer • <a href="https://github.com/jsantos-aie">GitHub</a>
</div>
