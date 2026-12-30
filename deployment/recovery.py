"""Offline snapshots of a stopped local installation. Restore to fresh state only."""

import hashlib
import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

FORMAT = "personreid-offline-v1"
DB = ("exec", "-T", "postgres")
LOGIN = ("-U", "personreid", "-d", "personreid")
TABLES = (
    "archive_sites",
    "archive_cameras",
    "archive_recording_revisions",
    "archive_topology_revisions",
    "archive_topology_drafts",
    "archive_cache_policies",
    "archive_media",
    "archive_feature_work",
    "archive_processing_requests",
    "archive_journeys",
    "local_accounts",
    "local_camera_grants",
    "local_access_events",
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def separate(snapshot, state, archive):
    for path in (state, archive):
        if snapshot.is_relative_to(path) or path.is_relative_to(snapshot):
            raise ValueError("Keep backup, state and original recordings separate")


def payload(root):
    for folder in ("media", "videos"):
        base = root / folder
        if not base.is_dir() or base.resolve() != base.absolute():
            raise ValueError(f"Missing {folder} directory")
        for directory, folders, files in os.walk(base, onerror=raise_error):
            for name in [*folders, *files]:
                path = Path(directory) / name
                if path.is_symlink() or path.resolve() != path.absolute():
                    raise ValueError(f"Unsupported link: {path}")
            for name in files:
                yield (Path(directory) / name).relative_to(root)


def raise_error(error):
    raise error


def check_space(path, needed, reserve):
    if shutil.disk_usage(path).free < needed + reserve:
        raise ValueError(f"Insufficient free space for {needed} bytes plus reserve")


def inventory(root):
    files = [Path("database.dump"), *payload(root)]
    return {
        key.as_posix(): [(root / key).stat().st_size, digest(root / key)]
        for key in files
    }


def validate(snapshot, package):
    report = json.loads((snapshot / "snapshot.json").read_text(encoding="utf8"))
    if not isinstance(report, dict) or report.get("format") != FORMAT:
        raise ValueError("Unsupported snapshot version")
    if not isinstance(report.get("summary"), dict) or any(
        type(report.get(key)) is not int or report[key] < 1
        for key in ("reserve", "database_bytes")
    ):
        raise ValueError("Missing recovery metadata")
    if report.get("package") != digest(package / "manifest.json"):
        raise ValueError("Use the exact release package that created this backup")
    if (snapshot / "database.dump").is_symlink() or inventory(snapshot) != report.get(
        "files"
    ):
        raise ValueError("Backup contents or checksums differ from the manifest")
    return report


def sql(service, query):
    return service(
        *DB,
        "psql",
        *LOGIN,
        "-XAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        query,
        stdout=subprocess.PIPE,
        text=True,
    ).stdout.strip()


def summary(service):
    pairs = ", ".join(f"'{table}',(SELECT count(*) FROM {table})" for table in TABLES)
    return json.loads(
        sql(
            service,
            f"SELECT json_build_object('schema',"
            f"(SELECT version_num FROM alembic_version),{pairs})",
        )
    )


@contextmanager
def database(service):
    running = service(
        "ps", "--services", "--status", "running", stdout=subprocess.PIPE, text=True
    ).stdout.strip()
    if running:
        raise ValueError("Stop this installation before offline recovery")
    try:
        service(
            "up",
            "-d",
            "--pull",
            "never",
            "--no-build",
            "--wait",
            "--wait-timeout",
            "120",
            "postgres",
        )
        yield
    finally:
        service("stop", "postgres")


def copy_state(source, target):
    for folder in ("media", "videos"):
        (target / folder).mkdir(exist_ok=True)
    for name in payload(source):
        dst = target / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, dst)
        if digest(source / name) != digest(dst):
            raise ValueError(f"Copy verification failed: {name}")


def backup(service, state, snapshot, cfg, package):
    started = monotonic()
    partial = snapshot.with_name(snapshot.name + ".incomplete")
    if snapshot.exists() or partial.exists():
        raise ValueError("Use a new backup destination")
    separate(partial, state, Path(cfg["archive"]).resolve())
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    with database(service):
        needed = sum((state / name).stat().st_size for name in payload(state))
        db_size = int(sql(service, "SELECT pg_database_size(current_database())"))
        check_space(snapshot.parent, needed + db_size, cfg["reserve"])
        info = summary(service)
        partial.mkdir()
        with (partial / "database.dump").open("xb") as stream:
            service(
                *DB,
                "pg_dump",
                *LOGIN,
                "-Fc",
                "--no-owner",
                "--no-acl",
                "--exclude-table-data=public.local_sessions",
                stdout=stream,
            )
        copy_state(state, partial)
        report = dict(
            format=FORMAT,
            created=datetime.now(UTC).isoformat(),
            package=digest(package / "manifest.json"),
            summary=info,
            reserve=cfg["reserve"],
            database_bytes=db_size,
            files=inventory(partial),
        )
        (partial / "snapshot.json").write_text(
            json.dumps(report, indent=2), encoding="utf8"
        )
    partial.rename(snapshot)
    print(f"Backup complete in {monotonic() - started:.1f}s", snapshot, info)


def restore(service, state, snapshot, report):
    started = monotonic()
    needed = sum(
        data[0] for name, data in report["files"].items() if name != "database.dump"
    )
    check_space(state, needed, report["reserve"])
    with database(service):
        if sql(service, "SELECT to_regclass('public.alembic_version')"):
            raise ValueError("Refusing to restore into an initialized database")
        free = (
            service(
                *DB,
                "df",
                "-Pk",
                "/var/lib/postgresql/data",
                stdout=subprocess.PIPE,
                text=True,
            )
            .stdout.splitlines()[-1]
            .split()[3]
        )
        check = report["database_bytes"] * 2 + report["reserve"]
        if int(free) * 1024 < check:
            raise ValueError("Insufficient free space in the PostgreSQL volume")
        with (snapshot / "database.dump").open("rb") as dump:
            service(
                *DB,
                "pg_restore",
                *LOGIN,
                "--no-acl",
                "--no-owner",
                "--single-transaction",
                "--exit-on-error",
                stdin=dump,
            )
        if summary(service) != report["summary"]:
            raise ValueError("Restored schema or row counts differ")
        sql(
            service,
            """DELETE FROM local_sessions;
            UPDATE archive_feature_work SET expires=clock_timestamp()
            WHERE state='leased'""",
        )
        copy_state(snapshot, state)
        service(
            "run",
            "--rm",
            "--no-deps",
            "--pull",
            "never",
            "-T",
            "backend",
            "python",
            "-m",
            "app.storage.reconcile_archive",
        )
    print(f"Restore complete in {monotonic() - started:.1f}s", report["summary"])
