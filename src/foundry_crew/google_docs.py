"""Create a native Google Doc from an HTML report and check its contents."""

from contextlib import closing
from http.client import HTTPSConnection
import json
from pathlib import Path
import re
from uuid import uuid4


def request(host: str, path: str, token: str, body: bytes | None = None,
            content_type: str = "") -> bytes:
    headers = {"Authorization": f"Bearer {token}"}
    if body is not None:
        headers["Content-Type"] = content_type
    with closing(HTTPSConnection(host, timeout=45)) as conn:
        conn.request("POST" if body is not None else "GET", path, body=body, headers=headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError(f"Google returned HTTP {response.status}.")
        return response.read()


def validate_document(document: dict, links: set[str]) -> None:
    text = []
    urls = set()
    tables = 0
    for block in document["body"]["content"]:
        if "table" in block:
            tables += 1
        for element in block.get("paragraph", {}).get("elements", []):
            run = element.get("textRun", {})
            text.append(run.get("content", ""))
            urls.add(run.get("textStyle", {}).get("link", {}).get("url"))
    headings = ("Competitor offers and pricing", "Proposed strategy", "Launch plan",
                "Sources and evidence")
    if tables < 5 or not links.issubset(urls) or any(h not in "".join(text) for h in headings):
        raise ValueError("Incomplete Google document.")


def publish(directory: Path, links: set[str], token: str, pdf: bool) -> str:
    marker = directory / "google-doc.txt"
    if marker.exists():
        url = marker.read_text(encoding="utf-8").strip()
        match = re.fullmatch(r"https://docs\.google\.com/document/d/([\w-]+)/edit", url)
        if not match:
            raise ValueError("Invalid saved Google document reference.")
        doc_id = match[1]
    else:
        boundary = uuid4().hex
        metadata = json.dumps({"name": f"GTM report - {directory.name}",
                               "mimeType": "application/vnd.google-apps.document"})
        html = (directory / "report.html").read_bytes()
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                f"{metadata}\r\n--{boundary}\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n"
                ).encode() + html + f"\r\n--{boundary}--\r\n".encode()
        result = request("www.googleapis.com", "/upload/drive/v3/files?uploadType=multipart",
                         token, body, f"multipart/related; boundary={boundary}")
        doc_id = json.loads(result)["id"]
        if not re.fullmatch(r"[\w-]+", doc_id):
            raise ValueError("Invalid document ID.")
        url = f"https://docs.google.com/document/d/{doc_id}/edit"
        marker.write_text(url + "\n", encoding="utf-8")
    document = json.loads(request("docs.googleapis.com", f"/v1/documents/{doc_id}", token))
    validate_document(document, links)
    if pdf:
        data = request("www.googleapis.com",
                       f"/drive/v3/files/{doc_id}/export?mimeType=application%2Fpdf", token)
        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF response.")
        (directory / "report.pdf").write_bytes(data)
    return url
