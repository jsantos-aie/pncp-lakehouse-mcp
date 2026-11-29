import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_server_starts_and_exposes_tools_and_dictionary() -> None:
    async def handshake():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "src.mcp_server"],
            env={**os.environ, "AWS_DEFAULT_REGION": "us-east-2"},
            cwd=str(REPO_ROOT),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                resources = [str(r.uri) for r in (await session.list_resources()).resources]
        return tools, resources

    tools, resources = anyio.run(handshake)
    assert tools == {
        "list_tables",
        "describe_table",
        "run_read_only_query",
        "read_data_dictionary",
    }
    assert resources == ["pncp://schema/dictionary"]
