"""Assemble a portable application directory using locally installed runtime images."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def assemble(target, backend):
    target = target.resolve()
    if target.exists():
        raise SystemExit("Choose a new package directory.")
    images = {}
    for key, ref in {
        "API": backend,
        "DB": "pgvector/pgvector:pg16",
        "WEB": "nginx:1.27-alpine",
    }.items():
        digest = subprocess.check_output(
            ["docker", "image", "inspect", ref, "--format", "{{.Id}}"], text=True
        ).strip()
        tag = f"personreid/{key.lower()}:{digest[7:23]}"
        subprocess.run(["docker", "tag", digest, tag], check=True)
        images[key] = {"tag": tag, "id": digest}
    web = ROOT / "web"
    subprocess.run(
        [
            shutil.which("npm") or "npm",
            "run",
            "build",
            "--",
            "--outDir",
            str(target / "frontend"),
        ],
        cwd=web,
        env=dict(os.environ, VITE_LOCAL_INSTALL="1"),
        check=True,
    )
    for folder in (
        "app",
        "configs",
        "alembic",
        "docker/postgres/init",
        "scripts/processing",
    ):
        shutil.copytree(
            ROOT / folder,
            target / folder,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for file in (
        "alembic.ini",
        "requirements-worker.lock",
        "deployment/compose.yaml",
        "deployment/local.py",
        "deployment/recovery.py",
    ):
        shutil.copy2(ROOT / file, target)
    nginx = (web / "nginx.conf").read_text()
    # The archive application has no Streamlit dependency.
    nginx = (
        nginx[: nginx.index("    location = /offline")]
        + nginx[nginx.index("    location ^~ /v1/sessions") :]
    )
    (target / "nginx.conf").write_text(nginx, encoding="utf8")
    manifest = {
        "images": images,
        "files": {
            p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in target.rglob("*")
            if p.is_file()
        },
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument(
        "--backend", required=True, help="Installed backend image or image ID"
    )
    args = parser.parse_args()
    assemble(args.target, args.backend)
