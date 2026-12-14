"""Create a native Google Doc from an HTML report and check its contents."""

from contextlib import closing
from datetime import datetime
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


def upload(token: str, folder: str, name: str, data: bytes, pdf: bool) -> str:
    boundary = uuid4().hex
    mime = "application/pdf" if pdf else "application/vnd.google-apps.document"
    source = "application/pdf" if pdf else "text/html; charset=UTF-8"
    metadata = json.dumps({"name": name, "mimeType": mime, "parents": [folder]})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{metadata}\r\n--{boundary}\r\nContent-Type: {source}\r\n\r\n"
            ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    result = request("www.googleapis.com", "/upload/drive/v3/files?uploadType=multipart",
                     token, body, f"multipart/related; boundary={boundary}")
    file_id = json.loads(result)["id"]
    if not re.fullmatch(r"[\w-]+", file_id):
        raise ValueError("Invalid Google file ID.")
    return file_id


def verify_parent(token: str, file_id: str, folder: str) -> None:
    info = json.loads(request("www.googleapis.com",
                              f"/drive/v3/files/{file_id}?fields=parents,trashed", token))
    if info.get("trashed") or folder not in info.get("parents", []):
        raise ValueError("Saved file is outside the configured report folder.")


def run_folder(directory: Path, token: str, root: str) -> str:
    """Reuse a run's destination, including older exports directly under the root."""
    marker = directory / "google-folder.txt"
    if marker.exists():
        match = re.fullmatch(r"https://drive\.google\.com/drive/folders/([\w-]+)",
                             marker.read_text(encoding="utf-8").strip())
        if not match:
            raise ValueError("Invalid saved Google folder reference.")
        folder = match[1]
    elif (directory / "google-doc.txt").exists():
        return root
    else:
        stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H-%M-%S %z")
        metadata = {"name": f"{stamp} - {directory.name}",
                    "mimeType": "application/vnd.google-apps.folder", "parents": [root]}
        result = request("www.googleapis.com", "/drive/v3/files?fields=id", token,
                         json.dumps(metadata).encode(), "application/json")
        folder = json.loads(result)["id"]
        if not re.fullmatch(r"[\w-]+", folder):
            raise ValueError("Invalid Google folder ID.")
        marker.write_text(f"https://drive.google.com/drive/folders/{folder}\n", encoding="utf-8")
    verify_parent(token, folder, root)
    return folder


def publish(directory: Path, links: set[str], token: str, pdf: bool, folder: str) -> str:
    info = json.loads(request("www.googleapis.com",
                              f"/drive/v3/files/{folder}?fields=mimeType,trashed,capabilities(canAddChildren)",
                              token))
    if (info.get("mimeType") != "application/vnd.google-apps.folder" or info.get("trashed")
            or not info.get("capabilities", {}).get("canAddChildren")):
        raise ValueError("The configured Google Drive folder is unavailable or read-only.")
    folder = run_folder(directory, token, folder)
    name = f"GTM report - {directory.name}"
    marker = directory / "google-doc.txt"
    if marker.exists():
        url = marker.read_text(encoding="utf-8").strip()
        match = re.fullmatch(r"https://docs\.google\.com/document/d/([\w-]+)/edit", url)
        if not match:
            raise ValueError("Invalid saved Google document reference.")
        doc_id = match[1]
    else:
        doc_id = upload(token, folder, name, (directory / "report.html").read_bytes(), False)
        url = f"https://docs.google.com/document/d/{doc_id}/edit"
        marker.write_text(url + "\n", encoding="utf-8")
    verify_parent(token, doc_id, folder)
    document = json.loads(request("docs.googleapis.com", f"/v1/documents/{doc_id}", token))
    validate_document(document, links)
    if pdf:
        pdf_marker = directory / "google-pdf.txt"
        if pdf_marker.exists():
            match = re.fullmatch(r"https://drive\.google\.com/file/d/([\w-]+)/view",
                                 pdf_marker.read_text(encoding="utf-8").strip())
            if not match:
                raise ValueError("Invalid saved Google PDF reference.")
            verify_parent(token, match[1], folder)
            data = request("www.googleapis.com", f"/drive/v3/files/{match[1]}?alt=media", token)
        else:
            data = request("www.googleapis.com",
                           f"/drive/v3/files/{doc_id}/export?mimeType=application%2Fpdf", token)
        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF response.")
        (directory / "report.pdf").write_bytes(data)
        if not pdf_marker.exists():
            pdf_id = upload(token, folder, name + ".pdf", data, True)
            pdf_marker.write_text(f"https://drive.google.com/file/d/{pdf_id}/view\n", encoding="utf-8")
            verify_parent(token, pdf_id, folder)
    return url
