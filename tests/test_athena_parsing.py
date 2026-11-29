from unittest.mock import patch
from src.mcp_server import MAX_ROWS, run_read_only_query


def _mock_athena_flow(stmt_type: str, rows: list[dict], col_info: list[dict], next_token: str | None = None):
    payload = {
        "ResultSet": {
            "ResultSetMetadata": {"ColumnInfo": col_info},
            "Rows": rows,
        }
    }
    if next_token:
        payload["NextToken"] = next_token

    with (
        patch("src.mcp_server.athena_client.start_query_execution", return_value={"QueryExecutionId": "qid-1"}),
        patch(
            "src.mcp_server.athena_client.get_query_execution",
            return_value={
                "QueryExecution": {
                    "Status": {"State": "SUCCEEDED"},
                    "StatementType": stmt_type, "Statistics": {"DataScannedInBytes": 1024, "EngineExecutionTimeInMillis": 250},
                }
            },
        ),
        patch("src.mcp_server.athena_client.get_query_results", return_value=payload),
    ):
        return run_read_only_query("SHOW TABLES" if stmt_type == "DDL" else "SELECT 1")


def test_ddl_keeps_first_row() -> None:
    res = _mock_athena_flow(
        "DDL",
        [{"Data": [{"VarCharValue": "raw_contratacoes"}]}],
        [{"Name": "tab_name", "Type": "varchar"}],
    )
    assert res == {
        "rows": [{"tab_name": "raw_contratacoes"}],
        "row_count": 1,
        "truncated": False,
        "max_rows": MAX_ROWS,
        "data_scanned_bytes": 1024,
        "execution_time_ms": 250,
    }


def test_dml_casts_numeric_and_skips_header() -> None:
    rows = [
        {"Data": [{"VarCharValue": "qtd"}, {"VarCharValue": "total"}]},
        {"Data": [{"VarCharValue": "42"}, {"VarCharValue": "1.4779915048E8"}]},
        {"Data": [{}, {}]},
    ]
    cols = [{"Name": "qtd", "Type": "bigint"}, {"Name": "total", "Type": "double"}]
    res = _mock_athena_flow("DML", rows, cols)
    assert res["rows"] == [{"qtd": 42, "total": 147799150.48}, {"qtd": None, "total": None}]
    assert res["truncated"] is False


def test_dml_flags_truncation() -> None:
    header = [{"Data": [{"VarCharValue": "id"}]}]
    data = [{"Data": [{"VarCharValue": str(i)}]} for i in range(MAX_ROWS + 1)]
    res = _mock_athena_flow("DML", header + data, [{"Name": "id", "Type": "integer"}])
    assert res["row_count"] == MAX_ROWS
    assert res["truncated"] is True
