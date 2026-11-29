# 🏛️ PNCP Serverless Lakehouse & MCP Server

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9?style=flat-square)
![AWS](https://img.shields.io/badge/AWS-S3%20%7C%20Glue%20%7C%20Athena-FF9900?style=flat-square&logo=amazonaws&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-SDK%20v2-000000?style=flat-square)
[![Daily PNCP Extraction](https://github.com/jsantos-aie/pncp-lakehouse-mcp/actions/workflows/extract_pncp.yml/badge.svg)](https://github.com/jsantos-aie/pncp-lakehouse-mcp/actions/workflows/extract_pncp.yml)

An end-to-end **Serverless Data Lakehouse** and **Model Context Protocol (MCP)** server that ingests Brazilian public procurement data from the [PNCP API](https://pncp.gov.br/) (Santa Catarina) into AWS and exposes it safely to LLMs like Claude Code for natural-language SQL analytics.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Orchestration["GitHub Actions (CI/CD)"]
        GA["Daily Cron (08:00 BRT)<br/>& Manual Dispatch"]
    end

    subgraph Source["External Data Source"]
        API["PNCP Public API<br/>(Santa Catarina)"]
    end

    subgraph AWS["AWS Serverless Lakehouse (us-east-2)"]
        S3["Amazon S3<br/>(Raw Zone)"]
        Glue["AWS Glue<br/>Data Catalog"]
        Athena["Amazon Athena<br/>(Serverless SQL)"]
    end

    subgraph AI["AI Interface"]
        MCP["MCP Server<br/>(Python / MCP SDK v2)"]
        LLM["Claude Code /<br/>MCP Client"]
    end

    GA -->|Runs extract_pncp.py| API
    API -->|JSON Payload| S3
    S3 -->|Schema Metadata| Glue
    Glue --- Athena
    S3 -->|Scans Data| Athena
    Athena <-->|Read-Only SQL| MCP
    MCP <-->|stdio / Tools| LLM
```

---

## ✨ Key Engineering Highlights

* **Zero-Idle Serverless Stack:** Built entirely on pay-per-use AWS services (S3, Glue Data Catalog, and Athena) with automated ingestion via GitHub Actions.
* **Modern Python Tooling:** Managed with [`uv`](https://docs.astral.sh/uv/) and Python 3.13 for deterministic, sub-second dependency resolution (`uv.lock`).
* **AI-Native Data Access (MCP):** Implements the Model Context Protocol (`MCPServer` v2) so LLMs can autonomously discover schemas and execute analytical queries without manual SQL writing.
* **Security & Governance by Design:**
  * **IAM Least Privilege:** Automated ingestion runs under a dedicated IAM user (`github-actions-pncp`) restricted exclusively to `s3:PutObject` on the `raw/*` prefix.
  * **Read-Only SQL Guardrails:** The MCP server enforces strict read-only query validation before dispatching SQL to Amazon Athena, preventing destructive DDL/DML operations.

---

## 🛠️ MCP Tools Exposed

The server (`src/mcp_server.py`) exposes three tools to any compatible MCP client:

| Tool | Description |
| :--- | :--- |
| `list_tables` | Queries AWS Glue Data Catalog to list all available tables in the Lakehouse database. |
| `describe_table` | Returns column names and nested data types (including `struct` schemas) for a given table. |
| `run_read_only_query` | Validates and executes read-only `SELECT` queries on Amazon Athena and returns structured results. |

---

## 📂 Project Structure

```text
pncp-lakehouse-mcp/
├── .github/
│   └── workflows/
│       └── extract_pncp.yml   # Daily automated ingestion pipeline (11:00 UTC)
├── src/
│   ├── extract_pncp.py        # PNCP API extractor & S3 loader
│   └── mcp_server.py          # MCP Server (Glue + Athena integration)
├── pyproject.toml             # Project dependencies & uv configuration
├── uv.lock                    # Locked dependency tree
└── .python-version            # Python 3.13
```

---

## 🚀 Getting Started

### Prerequisites
* [uv](https://docs.astral.sh/uv/getting-started/installation/) installed
* AWS credentials configured locally (`aws configure`) with read access to Glue, Athena, and S3 (`us-east-2`)

### 1. Clone & Install Dependencies
```bash
git clone [https://github.com/jsantos-aie/pncp-lakehouse-mcp.git](https://github.com/jsantos-aie/pncp-lakehouse-mcp.git)
cd pncp-lakehouse-mcp
uv sync
```

### 2. Run Ingestion Locally (Optional)
```bash
uv run python src/extract_pncp.py
```

### 3. Connect to Claude Code
Register the MCP server directly in Claude Code:

```bash
claude mcp add pncp-athena -- uv --directory /absolute/path/to/pncp-lakehouse-mcp run python src/mcp_server.py
```

Verify the connection with `claude mcp list`, launch `claude`, and try asking:
> *"Using the pncp-athena server, inspect the available tables and summarize the top 5 highest-value public procurements in Santa Catarina."*

---

## 🗺️ Roadmap

- [x] Automated daily ingestion from PNCP API to S3 Raw Zone via GitHub Actions
- [x] AWS Glue Catalog & Amazon Athena querying layer (`raw_contratacoes`)
- [x] Local MCP Server (`stdio`) with read-only SQL guardrails
- [ ] **Medallion Architecture:** Add Silver/Gold layers in Apache Parquet (partitioned by date) for cost-optimized Athena scans
- [ ] **Remote MCP Deployment:** Expose the server via `streamable-http` with Bearer token auth on AWS App Runner / Lambda

---

## 👤 Author

**José Santos** — Data & AI Engineer  
[GitHub](https://github.com/jsantos-aie)
