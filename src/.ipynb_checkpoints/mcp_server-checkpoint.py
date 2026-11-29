import re
import time
import boto3
from mcp.server.mcpserver import MCPServer

DATABASE = "pncp_lakehouse"
OUTPUT_LOCATION = "s3://pncp-lakehouse-jsantos/athena-results/"
MAX_ROWS = 50

# Palavras bloqueadas para garantir execução estritamente read-only
FORBIDDEN_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|MSCK)\b",
    re.IGNORECASE,
)

mcp = MCPServer("pncp-athena-server")
athena = boto3.client("athena")
glue = boto3.client("glue")


def _execute_athena_query(sql: str, timeout_sec: int = 30) -> list[dict]:
    """Dispara uma query no Athena, aguarda finalizar e retorna lista de dicts."""
    response = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": DATABASE},
        ResultConfiguration={"OutputLocation": OUTPUT_LOCATION},
    )
    execution_id = response["QueryExecutionId"]

    elapsed = 0
    while elapsed < timeout_sec:
        status = athena.get_query_execution(QueryExecutionId=execution_id)
        state = status["QueryExecution"]["Status"]["State"]
        if state == "SUCCEEDED":
            break
        if state in ("FAILED", "CANCELLED"):
            reason = status["QueryExecution"]["Status"].get(
                "StateChangeReason", "Erro desconhecido"
            )
            raise RuntimeError(f"Query {state}: {reason}")
        time.sleep(1)
        elapsed += 1
    else:
        raise TimeoutError(f"Query excedeu o limite de {timeout_sec}s.")

    results = athena.get_query_results(
        QueryExecutionId=execution_id,
        MaxResults=MAX_ROWS + 1,  # +1 para a linha de cabeçalho
    )
    rows = results["ResultSet"]["Rows"]
    if len(rows) <= 1:
        return []

    headers = [col.get("VarCharValue", "") for col in rows[0]["Data"]]
    data = []
    for row in rows[1:]:
        values = [col.get("VarCharValue", None) for col in row["Data"]]
        data.append(dict(zip(headers, values)))
    return data


@mcp.tool()
def list_tables() -> list[str]:
    """Lista todas as tabelas disponíveis no banco pncp_lakehouse."""
    response = glue.get_tables(DatabaseName=DATABASE)
    return [table["Name"] for table in response.get("TableList", [])]


@mcp.tool()
def describe_table(table_name: str) -> list[dict]:
    """Retorna o schema (colunas e tipos) de uma tabela do pncp_lakehouse."""
    response = glue.get_table(DatabaseName=DATABASE, Name=table_name)
    columns = response["Table"]["StorageDescriptor"]["Columns"]
    return [{"name": c["Name"], "type": c["Type"]} for c in columns]


@mcp.tool()
def run_read_only_query(sql: str) -> list[dict]:
    """
    Executa uma consulta SQL somente leitura (SELECT) no Amazon Athena.
    Retorna no máximo 50 linhas.
    """
    cleaned_sql = sql.strip().rstrip(";")

    if not re.match(r"^(SELECT|WITH)\b", cleaned_sql, re.IGNORECASE):
        raise ValueError("Apenas consultas SELECT ou WITH são permitidas.")

    if FORBIDDEN_KEYWORDS.search(cleaned_sql):
        raise ValueError("Consulta bloqueada: contém comandos de escrita/DDL.")

    return _execute_athena_query(cleaned_sql)


if __name__ == "__main__":
    mcp.run()