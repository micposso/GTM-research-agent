"""Client for the sibling SerpApi Search STDIO service."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

from .settings import search_mcp_dir

MAX_SEARCHES = 5
RESULT_LIMIT = 5


class SearchToolError(ValueError):
    """Safe diagnostics that never include raw provider output."""


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str


class SearchResponse(BaseModel):
    result: list[SearchResult] = Field(max_length=RESULT_LIMIT)


@asynccontextmanager
async def search_session(directory: Path) -> AsyncIterator[ClientSession]:
    params = StdioServerParameters(
        command="uv",
        args=["--directory", str(directory), "run", "--locked", "--env-file",
              ".env", "python", "server.py"],
    )
    # Use the SDK's limited child environment, not the parent's Foundry keys.
    with open(os.devnull, "w") as sink:
        async with stdio_client(params, errlog=sink) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                async with asyncio.timeout(20):
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    if not any(t.name == "web_search" and
                               {"query", "limit"} <= t.inputSchema.get("properties", {}).keys()
                               for t in tools):
                        raise ValueError("Missing web_search(query, limit).")
                yield client


async def web_search(client: ClientSession, query: str) -> list[str]:
    async with asyncio.timeout(45):
        response = await client.call_tool("web_search", {"query": query, "limit": RESULT_LIMIT})
    if response.isError:
        for block in response.content:
            detail = getattr(block, "text", "")
            if "SearchApi.io denied access" in detail or "Set SEARCHAPI_API_KEY" in detail:
                raise SearchToolError("Check SEARCHAPI_API_KEY in the search server environment.")
            if "SearchApi.io rate limit or quota" in detail:
                raise SearchToolError("SearchApi.io rate limit or quota reached.")
            if "SerpApi returned HTTP 401." in detail:
                raise SearchToolError("SerpAPI rejected authentication (401). Check the server key.")
            if "Set SERPAPI_API_KEY" in detail:
                raise SearchToolError("The search server needs SERPAPI_API_KEY.")
        raise ValueError("Search tool failed.")
    data = SearchResponse.model_validate(response.structuredContent)
    return [row.url for row in data.result]


async def check_connection() -> None:
    async with search_session(search_mcp_dir()):
        print("Connected to web_search(query, limit). No search submitted.")


def main() -> int:
    try:
        asyncio.run(check_connection())
    except Exception:
        print("Check uv, SEARCH_MCP_DIR and the server tool schema.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
