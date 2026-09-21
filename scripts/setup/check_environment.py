"""Report local foundation readiness without downloading data or models."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_PACKAGES = ("fastapi", "sqlalchemy", "alembic", "pytest", "yaml")
REQUIRED_FILES = (".env.example", "requirements.txt", "requirements-dev.txt")


def report(label: str, ready: bool, detail: str) -> bool:
    status = "READY" if ready else "MISSING"
    print(f"[{status}] {label}: {detail}")
    return ready


def main() -> int:
    checks = [
        report(
            "Python",
            sys.version_info[:2] == (3, 11),
            f"found {sys.version_info.major}.{sys.version_info.minor}; required 3.11",
        )
    ]

    for package in REQUIRED_PACKAGES:
        checks.append(
            report(
                f"Package {package}",
                importlib.util.find_spec(package) is not None,
                "importable" if importlib.util.find_spec(package) else "install requirements",
            )
        )

    for relative_path in REQUIRED_FILES:
        path = PROJECT_ROOT / relative_path
        checks.append(report(f"File {relative_path}", path.is_file(), str(path)))

    docker_ready = shutil.which("docker") is not None
    checks.append(report("Docker", docker_ready, "command available" if docker_ready else "install Docker Desktop"))

    print("Environment check complete.")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
