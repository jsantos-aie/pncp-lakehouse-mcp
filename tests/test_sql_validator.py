import pytest
from mcp.server.mcpserver.exceptions import ToolError
from src.mcp_server import _validate_read_only_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM raw_contratacoes LIMIT 5",
        "SELECT * FROM raw_contratacoes WHERE objeto LIKE '%update%'",
        'SELECT "update", "delete" FROM raw_contratacoes',
        "-- comentário inicial\nSELECT 1;",
        "(SELECT 1) UNION (SELECT 2)",
        "WITH cte AS (SELECT 1) SELECT * FROM cte",
        "SHOW TABLES",
        "DESCRIBE raw_contratacoes",
        "SELECT 'a;b' AS texto",
    ],
)
def test_valid_read_only_queries(sql: str) -> None:
    _validate_read_only_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   -- só comentário",
        "DROP TABLE raw_contratacoes",
        "SELECT 1; DROP TABLE raw_contratacoes",
        "SELECT 'a--' ; DROP TABLE raw_contratacoes",
        "SELECT 'a/*' ; DROP TABLE raw_contratacoes",
        "CREATE TABLE x AS SELECT 1",
        "UNLOAD (SELECT 1) TO 's3://bucket/'",
        "MSCK REPAIR TABLE raw_contratacoes",
        "-- ok\nDELETE FROM raw_contratacoes",
    ],
)
def test_blocked_queries(sql: str) -> None:
    with pytest.raises(ToolError):
        _validate_read_only_sql(sql)
