"""SerpAPI discovery and a read-only MCP server restricted to approved hosts."""

import argparse
import asyncio
from contextlib import closing
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import sys
from time import perf_counter
from urllib.parse import parse_qsl, urlencode, urlsplit

import certifi
from mcp import ClientSession
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from .metrics import count_research, current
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


PUBLIC_FIELDS = set("id page offset limit county city state zip region year type category "
                    "providerid facilityid countyid service location q search filter sort".split())


def public_url(url: str, *, unwrap: bool = False) -> str:
    """Normalize discovery links without forwarding credentials or tracking fields."""
    if not url.isascii() or not url.isprintable() or " " in url or "\\" in url or len(url) > 2048:
        count_research("invalid_url")
        return ""
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.port not in (None, 443)):
            count_research("invalid_origin")
            return ""
        params = parse_qsl(parts.query, keep_blank_values=True,
                           strict_parsing=True, max_num_fields=16)
        if unwrap and parts.hostname in {"www.google.com", "google.com"} and parts.path == "/url":
            targets = [v for k, v in params if k in {"q", "url"}]
            if len(targets) == 1:
                count_research("search_wrappers")
                return public_url(targets[0])
        fields = []
        for key, value in params:
            if key.lower().startswith("utm_") or key.lower() in {"gclid", "fbclid"}:
                continue
            if (key.lower() not in PUBLIC_FIELDS
                    or not re.fullmatch(r"[\w .,'-]{1,100}", value, re.ASCII)):
                count_research("restricted_query")
                return ""
            fields.append((key, value))
        return parts._replace(query=urlencode(fields), fragment="").geturl()
    except ValueError:
        count_research("invalid_url")
        return ""


def allowed(url: str, hosts: set[str]) -> bool:
    return bool(url and public_url(url) and urlsplit(url).hostname in hosts)


def pdf_text(data: bytes) -> str:
    """Keep PDF parsing outside the workflow process and bound run time."""
    if len(data) > 5_000_000 or not data.startswith(b"%PDF-"):
        count_research("invalid_or_large_pdf")
        return ""
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c",
             "import io, sys; from pdfminer.high_level import extract_text; "
             "text = extract_text(io.BytesIO(sys.stdin.buffer.read()), maxpages=20); "
             "sys.stdout.buffer.write(text[:60000].encode('utf-8'))"],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
        )
    except subprocess.TimeoutExpired:
        count_research("pdf_timeout")
        return ""
    text = result.stdout.decode("utf-8", errors="replace").strip() if not result.returncode else ""
    count_research("pdf_readable" if text else "pdf_no_text")
    return text


class PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0
        self.skip = {"script", "style", "noscript", "title", "nav", "footer", "svg"}
        self.blocks = {"p", "li", "tr", "article", "section", "h1", "h2", "h3", "br", "div"}
        self.in_row = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "tr" and not self.hidden:
            self.parts.append("\n")
            self.in_row = True
        elif tag in self.skip:
            self.hidden += 1
        elif tag in self.blocks and not self.hidden and not self.in_row:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "tr" and not self.hidden:
            self.in_row = False
        if tag in self.skip:
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.blocks and not self.hidden and not self.in_row:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(" ".join(data.split()))


def fetch_page(url: str) -> str:
    parts = urlsplit(public_url(url))
    host = parts.hostname
    if not host or any(not ipaddress.ip_address(addr[4][0]).is_global
                       for addr in socket.getaddrinfo(host, 443)):
        count_research("blocked_address")
        return ""
    with closing(connection(host)) as client:
        path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        client.request("GET", path, headers={"User-Agent": "MarketResearch/1.0"})
        response = client.getresponse()
        if response.status != 200:
            count_research(f"http_{response.status}")
            return ""
        content_type = response.headers.get_content_type()
        if content_type == "application/pdf":
            return pdf_text(response.read(5_000_001))
        if content_type not in {"text/html", "application/xhtml+xml"}:
            count_research("unsupported_content")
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
            count_research("read_error")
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
