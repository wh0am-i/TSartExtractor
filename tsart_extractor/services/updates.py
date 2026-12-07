"""Compara a distribuição em código-fonte com a versão pública do GitHub."""

import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen


GITHUB_URL = "https://github.com/wh0am-i/TSartExtractor"
TREE_URL = "https://api.github.com/repos/wh0am-i/TSartExtractor/git/trees/main?recursive=1"
ROOT_FILES = {"main.py", "requirements.txt", "TSartExtractor.bat"}


def _app_file(path: str) -> bool:
    return (
        path in ROOT_FILES
        or (path.startswith("tsart_extractor/") and path.endswith(".py"))
        or path.startswith("assets/images/")
    )


def _blob_hash(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def matches_github(project_dir: Path) -> bool:
    request = Request(TREE_URL, headers={"Accept": "application/vnd.github+json"})
    with urlopen(request, timeout=5) as response:
        payload = json.load(response)
    if payload.get("truncated") is not False:
        raise ValueError("A lista de arquivos do GitHub está incompleta.")
    remote = {
        item["path"]: item["sha"] for item in payload["tree"]
        if item["type"] == "blob" and _app_file(item["path"])
    }

    paths = [project_dir / name for name in ROOT_FILES]
    paths.extend((project_dir / "tsart_extractor").rglob("*.py"))
    paths.extend((project_dir / "assets" / "images").rglob("*"))
    local = {path.relative_to(project_dir).as_posix(): path for path in paths if path.is_file()}
    if local.keys() != remote.keys():
        return False

    for name, path in local.items():
        data = path.read_bytes()
        expected = remote[name]
        if _blob_hash(data) == expected:
            continue
        if not name.startswith("assets/") and _blob_hash(data.replace(b"\r\n", b"\n")) == expected:
            continue
        return False
    return True
