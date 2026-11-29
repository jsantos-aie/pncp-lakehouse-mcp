from unittest.mock import patch
from src.mcp_server import run_read_only_query


def _mock_athena_flow(stmt_type: str, rows: list[dict], col_name: str):
    with (
        patch("src.mcp_server.athena_client.start_query_execution", return_value={"QueryExecutionId": "qid-1"}),
        patch(
            "src.mcp_server.athena_client.get_query_execution",
            return_value={
                "QueryExecution": {
                    "Status": {"State": "SUCCEEDED"},
                    "StatementType": stmt_type,
                }
            },
        ),
        patch(
            "src.mcp_server.athena_client.get_query_results",
            return_value={
                "ResultSet": {
                    "ResultSetMetadata": {"ColumnInfo": [{"Name": col_name}]},
                    "Rows": rows,
                }
            },
        ),
    ):
        return run_read_only_query("SHOW TABLES" if stmt_type == "DDL" else "SELECT 1")


def test_ddl_keeps_first_row() -> None:
    res = _mock_athena_flow("DDL", [{"Data": [{"VarCharValue": "raw_contratacoes"}]}], "tab_name")
    assert res == [{"tab_name": "raw_contratacoes"}]


def test_dml_skips_header_row() -> None:
    rows = [
        {"Data": [{"VarCharValue": "col"}]},
        {"Data": [{"VarCharValue": "42"}]},
        {"Data": [{}]},
    ]
    res = _mock_athena_flow("DML", rows, "col")
    assert res == [{"col": "42"}, {"col": None}]
