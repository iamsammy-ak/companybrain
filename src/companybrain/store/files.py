"""Stored files: every uploaded or generated file lives under ``<home>/files/<company>/<document id><ext>``.

The path is always built from a generated document id and an allow-listed extension, never from a name a user sent.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

_SAFE_ID = re.compile(r"^[A-Za-z0-9_\-]{1,80}$")
_SAFE_EXT = re.compile(r"^\.[a-z0-9]{1,8}$")

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


class FileStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, company_id: str, document_id: str, ext: str) -> Path:
        if not _SAFE_ID.match(company_id) or not _SAFE_ID.match(document_id) or not _SAFE_EXT.match(ext):
            raise ValueError("unsafe file reference")
        folder = self.root / company_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{document_id}{ext}"

    def write(self, company_id: str, document_id: str, ext: str, data: bytes) -> Path:
        target = self.path(company_id, document_id, ext)
        target.write_bytes(data)
        return target

    def delete(self, company_id: str, document_id: str, ext: str) -> None:
        self.path(company_id, document_id, ext).unlink(missing_ok=True)

    def delete_company(self, company_id: str) -> None:
        if _SAFE_ID.match(company_id):
            shutil.rmtree(self.root / company_id, ignore_errors=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
