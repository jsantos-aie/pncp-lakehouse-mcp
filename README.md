cat <<'EOF' > ~/pncp-lakehouse-mcp/README.md
<div align="center">

# 🏛️ PNCP Serverless Lakehouse & MCP Server

**Serverless Data Lakehouse na AWS + Servidor MCP (Model Context Protocol) para análise de licitações públicas brasileiras em linguagem natural.**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-Package_Manager-DE5FE9?style=for-the-badge&logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![AWS](https://img.shields.io/badge/AWS-S3_%7C_Glue_%7C_Athena-232F3E?style=for-the-badge&logo=amazonaws&logoColor=FF9900)](https://aws.amazon.com/)
[![MCP SDK v2](https://img.shields.io/badge/MCP-SDK_v2-000000?style=for-the-badge)](https://modelcontextprotocol.io/)
[![Daily PNCP Extraction](https://img.shields.io/github/actions/workflow/status/jsantos-aie/pncp-lakehouse-mcp/extract_pncp.yml?style=for-the-badge&label=Daily%20Pipeline)](https://github.com/jsantos-aie/pncp-lakehouse-mcp/actions/workflows/extract_pncp.yml)

[Fluxo de Execução](#-fluxo-de-execução-end-to-end) • [Segurança & Guardrails](#-segurança--guardrails-by-design) • [Tools MCP](#-mcp-tools-expostas) • [Como Rodar](#-como-rodar) • [Roadmap](#-roadmap)

</div>

---

## 🎯 Visão Geral

Este projeto resolve um problema real de Engenharia de Dados e IA: **como expor dados públicos governamentais (PNCP — Santa Catarina) para LLMs de forma automatizada, barata e segura**, sem dar acesso destrutivo ao Data Lake e sem estourar a janela de contexto do modelo.

* **Ingestão 100% Automatizada:** Pipeline diário via GitHub Actions (08:00 BRT) gravando JSON na camada `raw/` do Amazon S3.
* **Arquitetura Zero-Idle:** Custo próximo de zero usando apenas serviços Serverless da AWS (`S3`, `Glue Data Catalog` e `Athena` em `us-east-2`).
* **AI-Native (MCP):** Servidor MCP em Python (`stdio`) que permite ao Claude descobrir schemas e gerar consultas SQL otimizadas de forma autônoma.

---

## 🔄 Fluxo de Execução End-to-End

```mermaid
sequenceDiagram
    autonumber
    actor User as 👤 Usuário (Claude Desktop / Code)
    participant GA as ⚙️ GitHub Actions (Cron 08h BRT)
    participant PNCP as 🌐 API Pública PNCP (SC)
    participant S3 as 🪣 Amazon S3 (Raw Zone)
    participant LLM as 🤖 Claude (MCP Client)
    participant MCP as 🛡️ MCP Server (Python / SDK v2)
    participant Glue as 📚 AWS Glue Catalog
    participant Athena as ⚡ Amazon Athena

    rect rgb(235, 245, 255)
        Note over GA, S3: FASE 1 — Ingestão Automatizada Diária (IAM Least Privilege: apenas s3:PutObject em raw/*)
        GA->>PNCP: Executa extract_pncp.py (GET contratações SC)
        PNCP-->>GA: Retorna payload JSON das licitações
        GA->>S3: Upload particionado em s3://pncp-lakehouse-jsantos/raw/
    end

    rect rgb(240, 253, 244)
        Note over User, Glue: FASE 2 — Descoberta Autônoma de Schema via MCP
        User->>LLM: "Quais as 5 maiores contratações em SC?"
        LLM->>MCP: Tool call: list_tables()
        MCP->>Glue: get_tables(DatabaseName="pncp_lakehouse")
        Glue-->>MCP: ["raw_contratacoes"]
        MCP-->>LLM: Lista de tabelas disponíveis
        LLM->>MCP: Tool call: describe_table("raw_contratacoes")
        MCP->>Glue: get_table() -> colunas e structs aninhados
        Glue-->>MCP: Schema completo da tabela
        MCP-->>LLM: Metadados estruturados
    end

    rect rgb(254, 249, 231)
        Note over LLM, Athena: FASE 3 — Validação Read-Only, Guardrails e Execução no Athena
        LLM->>MCP: Tool call: run_read_only_query(sql)
        Note over MCP: Remove comentários (--, /* */) e literais ('...')<br/>Bloqueia múltiplas queries e DDL/DML (DROP, UNLOAD, CTAS...)

        alt Query bloqueada pelo Validador
            MCP-->>LLM: Raise ToolError("Operação bloqueada: ...")
            Note over LLM: Modelo recebe o motivo exato e reescreve a SQL sozinho
        else Query Read-Only válida (SELECT / WITH / SHOW / DESCRIBE)
            MCP->>Athena: start_query_execution(sql)
            loop Polling de Status (Timeout rígido de 60s)
                MCP->>Athena: get_query_execution(QueryExecutionId)
                Athena-->>MCP: QUEUED / RUNNING / SUCCEEDED
            end
            Note over MCP: Proteção de Contexto: MaxResults = 50 linhas
            Athena-->>MCP: ResultSet estruturado (até 50 registros)
            MCP-->>LLM: JSON limpo com os dados
            LLM-->>User: 📊 Resposta analítica consolidada em linguagem natural
        end
    end
```

---

## 🛡️ Segurança & Guardrails by Design

| Camada | Mecanismo Implementado | Proteção Garantida |
| :--- | :--- | :--- |
| **IAM (Ingestão)** | Política *Least Privilege* no usuário `github-actions-pncp` | Permissão restrita exclusivamente a `s3:PutObject` no prefixo `raw/*`. |
| **Validador SQL** | *Sanitizer* de comentários/strings + Regex com `\b` | Bloqueia `DROP`, `DELETE`, `CTAS`, `UNLOAD` e *multi-statements* sem gerar falsos positivos em `LIKE '%update%'`. |
| **Feedback para IA** | Exceções via `ToolError` (MCP SDK v2) | O cliente recebe a causa exata do bloqueio/erro e consegue corrigir a query automaticamente. |
| **Resiliência & Custo** | `QUERY_TIMEOUT_SECONDS = 60` + `MAX_ROWS = 50` | Cancela queries travadas no Athena (`stop_query_execution`) e impede estouro de tokens no LLM. |

---

## 🛠️ MCP Tools Expostas

O servidor (`src/mcp_server.py`) expõe 3 ferramentas padronizadas para qualquer cliente compatível com MCP:

| Tool | Parâmetros | Descrição |
| :--- | :--- | :--- |
| `list_tables` | — | Consulta o AWS Glue Data Catalog e lista todas as tabelas do Lakehouse. |
| `describe_table` | `table_name: str` | Retorna colunas e tipos (incluindo `struct` aninhados) para geração precisa de SQL. |
| `run_read_only_query` | `sql: str` | Valida a consulta, executa no Amazon Athena com timeout de 60s e retorna até 50 linhas. |

---

## 🚀 Como Rodar

### Pré-requisitos
* [`uv`](https://docs.astral.sh/uv/getting-started/installation/) instalado
* Credenciais AWS configuradas localmente (`aws configure`) com leitura em Glue, Athena e S3 (`us-east-2`)

### 1. Clone e sincronize o ambiente
```bash
git clone [https://github.com/jsantos-aie/pncp-lakehouse-mcp.git](https://github.com/jsantos-aie/pncp-lakehouse-mcp.git)
cd pncp-lakehouse-mcp
uv sync
```

### 2. Conecte ao Claude Code ou Claude Desktop

<details>
<summary><b>Opção A — Claude Code (CLI)</b></summary>

```bash
claude mcp add pncp-athena -- uv --directory /caminho/absoluto/para/pncp-lakehouse-mcp run python src/mcp_server.py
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
        "src/mcp_server.py"
      ],
      "env": {
        "AWS_PROFILE": "default",
        "AWS_DEFAULT_REGION": "us-east-2"
      }
    }
  }
}
```

</details>

---

## 📂 Estrutura do Projeto

```text
pncp-lakehouse-mcp/
├── .github/workflows/
│   └── extract_pncp.yml      # Pipeline diário (cron 11:00 UTC + dispatch manual)
├── src/
│   ├── extract_pncp.py       # Extrator da API PNCP -> Amazon S3 (Raw)
│   └── mcp_server.py         # Servidor MCP (Glue + Athena + Guardrails SQL)
├── pyproject.toml            # Dependências e configuração uv
├── uv.lock                   # Árvore determinística de pacotes
└── .python-version           # Python 3.13
```

---

## 🗺️ Roadmap

- [x] Ingestão diária automatizada (PNCP → S3 Raw) via GitHub Actions
- [x] Catálogo AWS Glue e camada analítica serverless no Amazon Athena
- [x] Servidor MCP local (`stdio`) com guardrails *read-only*, `ToolError`, timeout e limite de linhas
- [ ] **Arquitetura Medallion:** Camadas Silver/Gold em Apache Parquet particionado por data para reduzir custos de scan no Athena
- [ ] **Deploy Remoto MCP:** Expor o servidor via `streamable-http` com autenticação Bearer na AWS (App Runner / Lambda)

---

<div align="center">
Desenvolvido por <b>José Santos</b> — Data & AI Engineer • <a href="https://github.com/jsantos-aie">GitHub</a>
</div>
EOF