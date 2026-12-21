"""Load non-secret YAML configuration and environment-specific settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ConfigurationError(ValueError):
    """Raised when project configuration is missing or invalid."""


@dataclass(frozen=True)
class ProjectSettings:
    """Resolved settings used by application entry points."""

    project_root: Path
    config_dir: Path
    scout_root: Path | None
    data_root: Path
    model_root: Path
    api_base_url: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    app_config: dict[str, Any]
    camera_config: dict[str, Any]
    model_config: dict[str, Any]

    @property
    def database_url(self) -> str:
        """Build the SQLAlchemy URL from environment-backed database values."""
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    def validate_credentials(self) -> None:
        """Reject placeholder credentials when a real database is required."""
        if not self.postgres_password or self.postgres_password == "change_me":
            raise ConfigurationError(
                "POSTGRES_PASSWORD must be set to a non-placeholder value before "
                "connecting to a shared or non-development database."
            )


def _load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    if not path.is_file():
        raise ConfigurationError(f"Configuration file does not exist: {path}")

    with path.open("r", encoding="utf-8") as file:
        content = yaml.safe_load(file) or {}

    if not isinstance(content, dict):
        raise ConfigurationError(f"Configuration root must be a mapping: {path}")
    return content


def load_settings(project_root: Path | None = None) -> ProjectSettings:
    """Load repository configuration without importing ML or database clients."""
    from dotenv import load_dotenv

    root = (project_root or Path(__file__).resolve().parents[2]).resolve()
    load_dotenv(root / ".env")
    config_dir = root / "configs"

    app_config = _load_yaml(config_dir / "app.yaml")
    camera_config = _load_yaml(config_dir / "cameras.yaml")
    model_config = _load_yaml(config_dir / "models.yaml")

    try:
        postgres_port = int(os.getenv("POSTGRES_PORT", "5432"))
    except ValueError as error:
        raise ConfigurationError("POSTGRES_PORT must be an integer") from error

    return ProjectSettings(
        project_root=root,
        config_dir=config_dir,
        scout_root=(
            Path(os.environ["SCOUT_ROOT"]).resolve()
            if os.getenv("SCOUT_ROOT")
            else None
        ),
        data_root=Path(os.getenv("DATA_ROOT", root / "data")).resolve(),
        model_root=Path(os.getenv("MODEL_ROOT", root / "models")).resolve(),
        api_base_url=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"),
        postgres_host=os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=postgres_port,
        postgres_db=os.getenv("POSTGRES_DB", "reid_db"),
        postgres_user=os.getenv("POSTGRES_USER", "reid_user"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", "change_me"),
        app_config=app_config,
        camera_config=camera_config,
        model_config=model_config,
    )
