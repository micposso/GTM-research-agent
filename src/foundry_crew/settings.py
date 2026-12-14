from dataclasses import dataclass, field
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class FoundrySettings:
    base_url: str
    deployment: str
    api_key: str = field(repr=False)

    @classmethod
    def load(cls, agent_name: str = "") -> "FoundrySettings":
        load_dotenv(Path.cwd() / ".env")
        names = ("FOUNDRY_BASE_URL", "FOUNDRY_MODEL_DEPLOYMENT", "FOUNDRY_API_KEY")
        values = {name: os.getenv(name, "").strip() for name in names}
        if agent_name:
            override = os.getenv(f"{agent_name.upper()}_MODEL", "").strip()
            if override:
                deployment = override.removeprefix("foundry/")
                if not deployment or "/" in deployment:
                    raise ValueError("DEV requires a Foundry deployment name.")
                values["FOUNDRY_MODEL_DEPLOYMENT"] = deployment
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ValueError(f"Set {', '.join(missing)} in .env or the environment.")

        base_url = values["FOUNDRY_BASE_URL"].rstrip("/")
        url = urlsplit(base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.hostname.startswith("your-resource.")
            or not url.path.endswith("/openai/v1")
            or url.query
            or url.fragment
        ):
            raise ValueError("Set FOUNDRY_BASE_URL to your HTTPS Foundry URL ending in /openai/v1/.")
        return cls(base_url + "/", values["FOUNDRY_MODEL_DEPLOYMENT"], values["FOUNDRY_API_KEY"])


def ollama_settings() -> tuple[str, str]:
    load_dotenv(Path.cwd() / ".env")
    model = os.getenv("OLLAMA_MODEL", "llama3.2:1b").strip().removeprefix("ollama/")
    endpoint = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").strip().rstrip("/")
    url = urlsplit(endpoint)
    if (url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username is not None or url.path not in {"", "/v1"}
            or url.query or url.fragment):
        raise ValueError("TEST requires a local Ollama endpoint.")
    if not model or model.lower().endswith(("-cloud", ":cloud")):
        raise ValueError("TEST requires a local Ollama model.")
    return model, endpoint if url.path else endpoint + "/v1"


def search_key() -> str:
    load_dotenv(Path.cwd() / ".env")
    return os.getenv("SERPAPI_API_KEY", "").strip()


def search_mcp_dir() -> Path:
    load_dotenv(Path.cwd() / ".env")
    path = Path(os.getenv("SEARCH_MCP_DIR", "").strip() or "../search-MCP").resolve()
    if not all((path / name).is_file() for name in ("server.py", "uv.lock", ".env")):
        raise ValueError("Check SEARCH_MCP_DIR and the server's .env and uv.lock.")
    return path


def google_directory() -> Path:
    return Path.cwd() / ".google"


def google_folder_id() -> str:
    load_dotenv(Path.cwd() / ".env")
    folder = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    path = google_directory() / "folder-id"
    if not folder and path.is_file():
        folder = path.read_text(encoding="utf-8").strip()
    if not folder or folder == "root" or not folder.isascii() or not folder.replace(
            "-", "").replace("_", "").isalnum():
        raise ValueError("Set GOOGLE_DRIVE_FOLDER_ID to an accessible report folder ID.")
    return folder


def google_access_token() -> str:
    from .google_auth import cached_token

    load_dotenv(Path.cwd() / ".env")
    token = os.getenv("GOOGLE_ACCESS_TOKEN", "").strip()
    return token or cached_token(google_directory())
