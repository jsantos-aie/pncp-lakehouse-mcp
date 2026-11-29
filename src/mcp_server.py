from mcp.types import ToolAnnotations
from src.data_dictionary import DATA_DICTIONARY_MD
import os
import re
import time
from typing import Any
import boto3
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

AWS_REGION = os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION") or "us-east-2"
DATABASE = os.getenv("ATHENA_DATABASE", "pncp_lakehouse")
WORKGROUP = os.getenv("ATHENA_WORKGROUP", "pncp_mcp_readonly")
OUTPUT_LOCATION = os.getenv(
    "ATHENA_OUTPUT_LOCATION", "s3://pncp-lakehouse-jsantos/athena-results/"
)
QUERY_TIMEOUT_SECONDS = int(os.getenv("ATHENA_QUERY_TIMEOUT", "60"))
MAX_ROWS = int(os.getenv("ATHENA_MAX_ROWS", "50"))

glue_client = boto3.client("glue", region_name=AWS_REGION)
athena_client = boto3.client("athena", region_name=AWS_REGION)

mcp = MCPServer("pncp-athena-server")

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|TRUNCATE|MERGE|GRANT|REVOKE|UNLOAD|MSCK|CALL|EXECUTE)\b",
    re.IGNORECASE,
)

# Varredura em passagem única: preserva a precedência correta entre strings,
# identificadores entre aspas duplas e comentários SQL.
_SQL_TOKEN_PATTERN = re.compile(
    r"""
    '(?:''|[^'])*'      |  # string literal
    "(?:""|[^"])*"      |  # identificador com aspas duplas
    --[^\n]*            |  # comentário de linha
    /\*.*?\*/              # comentário de bloco
    """,
    re.VERBOSE | re.DOTALL,
)


def _sanitize_sql(sql: str) -> str:
    """Substitui strings, identificadores entre aspas e comentários em uma única passagem."""
    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith("'"):
            return "''"
        if token.startswith('"'):
            return '""'
        return " "

    return _SQL_TOKEN_PATTERN.sub(_replace, sql)


def _validate_read_only_sql(sql: str) -> None:
    cleaned = _sanitize_sql(sql).strip()
    if not cleaned:
        raise ToolError("A query SQL está vazia.")

    cleaned_no_trailing_semi = cleaned.rstrip(";").strip()
    if ";" in cleaned_no_trailing_semi:
        raise ToolError(
            "Múltiplas instruções SQL não são permitidas. Envie apenas uma consulta por vez."
        )

    normalized_start = cleaned_no_trailing_semi.lstrip("(").strip()
    if not re.match(r"^(SELECT|WITH|SHOW|DESCRIBE)\b", normalized_start, re.IGNORECASE):
        raise ToolError(
            "Apenas consultas de leitura iniciadas por SELECT, WITH, SHOW ou DESCRIBE são permitidas."
        )

    forbidden = FORBIDDEN_KEYWORDS.search(cleaned_no_trailing_semi)
    if forbidden:
        raise ToolError(
            f"Operação bloqueada: a palavra-chave '{forbidden.group(0).upper()}' não é permitida em modo somente leitura."
        )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
def list_tables() -> list[str]:
    """Lista todas as tabelas disponíveis no database do Lakehouse no AWS Glue."""
    try:
        response = glue_client.get_tables(DatabaseName=DATABASE)
        return [table["Name"] for table in response.get("TableList", [])]
    except Exception as e:
        raise ToolError(f"Erro ao listar tabelas no Glue: {e}")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
def describe_table(table_name: str) -> list[dict[str, Any]]:
    """Retorna colunas e partition keys (com tipos) de uma tabela no AWS Glue."""
    try:
        response = glue_client.get_table(DatabaseName=DATABASE, Name=table_name)
        table = response["Table"]
        columns = [
            {"name": col["Name"], "type": col["Type"], "partition_key": False}
            for col in table["StorageDescriptor"].get("Columns", [])
        ]
        partitions = [
            {"name": col["Name"], "type": col["Type"], "partition_key": True}
            for col in table.get("PartitionKeys", [])
        ]
        return columns + partitions
    except Exception as e:
        raise ToolError(f"Erro ao descrever a tabela '{table_name}': {e}")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
def run_read_only_query(sql: str) -> dict:
    """Valida e executa uma consulta SQL somente leitura no Amazon Athena (máximo de 50 linhas). Prefira `silver_contratacoes` e filtre por `uf` e `dt_referencia` (na `raw_contratacoes`, por `uf` e `dt`). Leia antes o resource `pncp://schema/dictionary`, com modalidades e armadilhas dos dados. Se vier `truncated: true`, refaça com GROUP BY ou LIMIT em vez de listar linhas."""
    _validate_read_only_sql(sql)

    try:
        execution = athena_client.start_query_execution(
            QueryString=sql,
            QueryExecutionContext={"Database": DATABASE},
            WorkGroup=WORKGROUP,
            ResultConfiguration={"OutputLocation": OUTPUT_LOCATION},
        )
        query_execution_id = execution["QueryExecutionId"]

        deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
        while True:
            status_resp = athena_client.get_query_execution(
                QueryExecutionId=query_execution_id
            )
            state = status_resp["QueryExecution"]["Status"]["State"]
            if state == "SUCCEEDED":
                break
            if state in ("FAILED", "CANCELLED"):
                reason = status_resp["QueryExecution"]["Status"].get(
                    "StateChangeReason", "Motivo desconhecido"
                )
                raise ToolError(f"A query falhou no Athena ({state}): {reason}")
            if time.monotonic() >= deadline:
                athena_client.stop_query_execution(QueryExecutionId=query_execution_id)
                raise ToolError(
                    f"Timeout: a query excedeu o limite de {QUERY_TIMEOUT_SECONDS}s no Athena e foi cancelada."
                )
            time.sleep(1)

        stmt_type = status_resp["QueryExecution"].get("StatementType", "DML")
        # Pede MAX_ROWS + 2 (1 cabeçalho DML + 1 linha extra para detectar truncamento)
        results = athena_client.get_query_results(
            QueryExecutionId=query_execution_id, MaxResults=MAX_ROWS + 2
        )
        result_set = results["ResultSet"]
        col_info = result_set["ResultSetMetadata"]["ColumnInfo"]
        headers = [col["Name"] for col in col_info]
        col_types = [col.get("Type", "varchar").lower() for col in col_info]

        all_rows = result_set.get("Rows", [])
        data_rows = all_rows[1:] if stmt_type == "DML" else all_rows
        truncated = len(data_rows) > MAX_ROWS or bool(results.get("NextToken"))

        def _cast(val: str | None, col_type: str):
            if val is None:
                return None
            try:
                if col_type in {"tinyint", "smallint", "integer", "int", "bigint"}:
                    return int(val)
                if col_type in {"float", "double", "real", "decimal"}:
                    return round(float(val), 4)
                if col_type == "boolean":
                    return val.lower() == "true"
            except ValueError:
                return val
            return val

        parsed_rows: list[dict] = []
        for row in data_rows[:MAX_ROWS]:
            raw_vals = [col.get("VarCharValue") for col in row.get("Data", [])]
            typed_vals = [_cast(v, t) for v, t in zip(raw_vals, col_types)]
            parsed_rows.append(dict(zip(headers, typed_vals)))

        stats = status_resp["QueryExecution"].get("Statistics", {})
        return {
            "rows": parsed_rows,
            "row_count": len(parsed_rows),
            "truncated": truncated,
            "max_rows": MAX_ROWS,
            "data_scanned_bytes": stats.get("DataScannedInBytes", 0),
            "execution_time_ms": stats.get("EngineExecutionTimeInMillis", 0),
        }
    except ToolError:
        raise
    except Exception as e:
        raise ToolError(f"Erro ao executar query no Athena: {e}")





@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True))
def read_data_dictionary() -> str:
    """Retorna o dicionário de dados (tabelas, modalidades e armadilhas). Chame antes da primeira consulta."""
    return DATA_DICTIONARY_MD

@mcp.resource("pncp://schema/dictionary")
def get_data_dictionary() -> str:
    """Retorna o dicionário de dados, mapa de modalidades e armadilhas do PNCP."""
    return DATA_DICTIONARY_MD


if __name__ == "__main__":
    mcp.run()