"""SerpAPI discovery and a read-only MCP server restricted to approved hosts."""

import argparse
import asyncio
from contextlib import closing
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import ipaddress
import json
import socket
import ssl
import sys
from time import perf_counter
from urllib.parse import urlencode, urlsplit

import certifi
from mcp import ClientSession
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from .metrics import current
from .settings import search_key


def connection(host: str) -> HTTPSConnection:
    context = ssl.create_default_context(cafile=certifi.where())
    return HTTPSConnection(host, timeout=20, context=context)


def search(query: str, key: str) -> list[str]:
    """Return organic links only. Never log a request URL containing the key."""
    params = urlencode({"engine": "google", "q": query, "api_key": key, "num": 5})
    with closing(connection("serpapi.com")) as client:
        client.request("GET", "/search.json?" + params)
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Search unavailable")
        data = json.loads(response.read(2_000_000))
    if not isinstance(data, dict) or data.get("error"):
        raise ValueError("Search failed")
    results = data.get("organic_results", [])
    if not isinstance(results, list):
        raise ValueError("Invalid search results")
    return [r["link"] for r in results
            if isinstance(r, dict) and isinstance(r.get("link"), str)]


def allowed(url: str, hosts: set[str]) -> bool:
    try:
        parts = urlsplit(url)
        return (parts.scheme == "https" and parts.hostname in hosts
                and parts.username is None and parts.port in (None, 443)
                and not parts.query and not parts.fragment and "\\" not in url)
    except ValueError:
        return False


class PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0
        self.skip = {"script", "style", "noscript", "title", "nav", "footer", "svg"}
        self.blocks = {"p", "li", "tr", "article", "section", "h1", "h2", "h3", "br"}

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.skip:
            self.hidden += 1
        elif tag in self.blocks and not self.hidden:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.skip:
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.blocks and not self.hidden:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(" ".join(data.split()))


def fetch_page(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname
    if not host or any(not ipaddress.ip_address(addr[4][0]).is_global
                       for addr in socket.getaddrinfo(host, 443)):
        return ""
    with closing(connection(host)) as client:
        client.request("GET", parts.path or "/", headers={"User-Agent": "MarketResearch/1.0"})
        response = client.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            return ""
        parser = PageText()
        parser.feed(response.read(500_000).decode(
            response.headers.get_content_charset() or "utf-8", errors="replace"
        ))
        rows = (" ".join(row.split()) for row in " ".join(parser.parts).splitlines())
        return "\n".join(row for row in rows if row)[:60000]


def page_server(hosts: set[str]) -> FastMCP:
    server = FastMCP("Research pages", log_level="WARNING")

    @server.tool()
    def read_page(url: str) -> str:
        """Read visible text from a public HTTPS page on an approved host."""
        if not allowed(url, hosts):
            return ""
        try:
            return fetch_page(url)
        except (OSError, HTTPException, ValueError, LookupError):
            return ""

    return server


async def read_page(client: ClientSession, url: str) -> str:
    result = await client.call_tool("read_page", {"url": url})
    if result.isError or not result.content:
        return ""
    return getattr(result.content[0], "text", "")


def approve(message: str) -> bool:
    print(message + " [y/N]", file=sys.stderr)
    start = perf_counter()
    answer = sys.stdin.readline().strip().lower()
    if stage := current.get():
        stage.approval_seconds += perf_counter() - start
    return answer in {"y", "yes"}


async def check_mcp(url: str) -> int:
    host = urlsplit(url).hostname
    if not host or not allowed(url, {host}):
        raise ValueError("Invalid source")
    async with create_connected_server_and_client_session(page_server({host})) as client:
        return len(await read_page(client, url))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check one integration without model inference.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mcp", metavar="URL")
    mode.add_argument("--serpapi", metavar="QUERY")
    args = parser.parse_args()
    try:
        if args.mcp:
            size = asyncio.run(check_mcp(args.mcp))
            print(f"MCP returned {size} characters.")
            return 0 if size else 1
        key = search_key()
        if not key or not args.serpapi or not args.serpapi.strip():
            parser.error("Provide a query and set SERPAPI_API_KEY.")
        if not approve("Approve one potentially paid SerpAPI search?"):
            return 2
        links = search(args.serpapi, key)
        print(f"SerpAPI returned {len(links)} organic links.")
        return 0 if links else 1
    except (OSError, HTTPException, ValueError):
        print("Integration check failed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
