"""Process configuration.

Everything a deployment keeps (the SQLite database, stored files, the session secret, model credentials) lives under
one data folder: ``$COMPANYBRAIN_HOME`` or ``~/.companybrain``. Settings changed in the UI at runtime (the active
model, access policies, connector state) are stored in the database, not here.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_PORT = 8810
DEFAULT_EMBED_MODEL = "BAAI/bge-small-en-v1.5"
ALLOWED_EXTENSIONS = (".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md", ".pptx")


def default_home() -> Path:
    """``$COMPANYBRAIN_HOME`` if set, else ``~/.companybrain``."""
    env = os.environ.get("COMPANYBRAIN_HOME", "").strip()
    return Path(env).expanduser() if env else Path.home() / ".companybrain"


class Settings(BaseModel):
    """Configuration for the server, the CLI and the pipeline worker."""

    home: Path = Field(default_factory=default_home)
    host: str = "127.0.0.1"
    port: int = Field(default=DEFAULT_PORT, ge=1, le=65535)
    max_upload_mb: int = Field(default=25, ge=1)
    #: ``auto`` uses local embeddings when the semantic extra and the model are available; ``keyword`` never does.
    retrieval: str = "auto"
    embed_model: str = DEFAULT_EMBED_MODEL
    #: Run pipeline jobs in the calling thread (tests, the CLI and the seeder) instead of the background worker.
    inline_pipeline: bool = False
    #: Seed the NovaTech demo company when the data folder is empty.
    seed_demo: bool = True
    #: Pin "today" (tests and reproducible demos). ``None`` uses the system date.
    today: date | None = None
    #: Timeout and size cap for outbound HTTP made by connectors.
    outbound_timeout_s: float = 10.0
    outbound_max_bytes: int = 2 * 1024 * 1024

    @classmethod
    def from_env(cls, **overrides: object) -> Settings:
        """Settings with ``COMPANYBRAIN_*`` environment overrides applied, then explicit ``overrides``."""
        values: dict[str, object] = {}
        if os.environ.get("COMPANYBRAIN_RETRIEVAL", "").strip():
            values["retrieval"] = os.environ["COMPANYBRAIN_RETRIEVAL"].strip().lower()
        if os.environ.get("COMPANYBRAIN_EMBED_MODEL", "").strip():
            values["embed_model"] = os.environ["COMPANYBRAIN_EMBED_MODEL"].strip()
        if os.environ.get("COMPANYBRAIN_TODAY", "").strip():
            values["today"] = date.fromisoformat(os.environ["COMPANYBRAIN_TODAY"].strip())
        values.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**values)  # type: ignore[arg-type]

    @property
    def db_path(self) -> Path:
        return self.home / "companybrain.db"

    @property
    def files_dir(self) -> Path:
        return self.home / "files"

    @property
    def secret_path(self) -> Path:
        return self.home / "secret.key"

    @property
    def credentials_path(self) -> Path:
        return self.home / "credentials.json"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        """Create the data folder (owner-only on POSIX)."""
        self.home.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(self.home, 0o700)
