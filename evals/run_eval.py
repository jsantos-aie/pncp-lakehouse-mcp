"""Executa o benchmark de custo das consultas de referência contra o servidor MCP."""

import json
from pathlib import Path
from src.mcp_server import run_read_only_query


def main() -> None:
    questions = json.loads(Path("evals/questions.json").read_text(encoding="utf-8"))
    total_bytes = 0

    for item in questions:
        sql = item["sql_reference"]
        if not sql:
            continue
        res = run_read_only_query(sql)
        scanned = res.get("data_scanned_bytes", 0)
        total_bytes += scanned
        print(
            f"{item['id']} [{item['category']:<17}] | rows={res['row_count']:>2} | "
            f"truncated={str(res['truncated']):<5} | scanned={scanned:>7} B | {res.get('execution_time_ms', 0)} ms"
        )

    print(f"\nTotal escaneado no benchmark de custo das consultas de referência: {total_bytes:,} bytes ({total_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
