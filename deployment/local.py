"""Run the installed PersonReId package with an offline CPU worker."""

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from importlib import metadata
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

PACKAGE = Path(__file__).resolve().parent
DETECTOR = "d288c000c6f2502c6fb6879c84d1f7f97d65819a99cc4d8e2801abe8af4c1e0f"


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def verify(path, expected):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Fingerprint mismatch: {path}")


@contextmanager
def worker_lock(state):
    import msvcrt

    with (state / "worker.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise ValueError("Stop the existing worker with Ctrl+C first") from error
        yield


def preflight(manifest, state, recordings, reserve):
    if sys.version_info[:2] != (3, 11):
        raise ValueError("Use the installed Python 3.11 worker environment")
    for path, expected in manifest["files"].items():
        verify(PACKAGE / path, expected)
    # Native tracking and photo queries read this file relative to the asset root.
    verify(Path("configs/pipeline.yaml"), manifest["files"]["configs/pipeline.yaml"])
    for image in manifest["images"].values():
        if (
            output("docker", "image", "inspect", image["tag"], "--format", "{{.Id}}")
            != image["id"]
        ):
            raise ValueError("Image differs from the package manifest: " + image["tag"])
    lock = (PACKAGE / "requirements-worker.lock").read_text(encoding="utf8")
    for name, version in re.findall(r"^([\w.-]+)==([^ ;\n]+)", lock, re.M):
        if metadata.version(name) != version:
            raise ValueError(f"Install {name}=={version} in the worker environment")
    if not recordings.is_dir():
        raise ValueError(f"Recording folder unavailable: {recordings}")
    with os.scandir(recordings) as entries:
        next(entries, None)
    if state.is_relative_to(recordings) or recordings.is_relative_to(state):
        raise ValueError("Keep installation state separate from the recording folder")
    if shutil.disk_usage(state).free <= reserve:
        raise ValueError("Insufficient free space for the configured evidence reserve")
    for folder in ("media", "videos"):
        directory = state / folder
        directory.mkdir(exist_ok=True)
        with tempfile.TemporaryFile(dir=directory):
            pass
    import yaml

    cfg = yaml.safe_load((PACKAGE / "configs/models.yaml").read_text())["reid"]
    reference = Path("artifacts/clip_reference")
    if (
        output("git", "-C", str(reference), "rev-parse", "HEAD")
        != cfg["upstream_revision"]
    ):
        raise ValueError("Unexpected CLIP-ReID source revision")
    if output("git", "-C", str(reference), "status", "--porcelain", "--", "model/clip"):
        raise ValueError("CLIP-ReID model source has local changes")
    verify(Path("models") / cfg["weights_path"], cfg["weights_sha256"])
    verify(Path("models/yolov8n.pt"), DETECTOR)
    from app.reid.semantic import VOCAB

    verify(reference / "model/clip/bpe_simple_vocab_16e6.txt.gz", VOCAB)


def run(args):
    state = args.state.resolve() if args.state else None
    manifest = json.loads((PACKAGE / "manifest.json").read_text())
    if __package__:
        from .recovery import backup, restore, separate, validate
    else:
        from recovery import backup, restore, separate, validate

    if args.action in {"backup", "restore", "verify-backup"}:
        if not args.snapshot:
            raise ValueError("Specify --snapshot with the backup directory")
        args.snapshot = args.snapshot.resolve()
    if args.action in {"restore", "verify-backup"}:
        report = validate(args.snapshot, PACKAGE)
        if args.action == "verify-backup":
            print("Backup checksums verified", report["summary"])
            return
        if not args.archive:
            raise ValueError("Choose the external recordings folder with --archive")
        if not state:
            raise ValueError("Specify an unused --state")
        separate(args.snapshot, state, args.archive.resolve())
        args.reserve = max(args.reserve, report["reserve"])
    if not args.state:
        raise ValueError("Specify --state")
    settings = state / "installation.json"
    if args.action in {"init", "restore"}:
        if not args.archive or settings.exists():
            raise ValueError(
                "Use init once with --archive and an unused state directory"
            )
        if state.is_relative_to(
            args.archive.resolve()
        ) or args.archive.resolve().is_relative_to(state):
            raise ValueError("Choose a state directory outside the recording folder")
        if state.exists() and any(state.iterdir()):
            raise ValueError("Use an empty state directory for first installation")
        state.mkdir(parents=True, exist_ok=True)
        cfg = {
            "project": "personreid-" + secrets.token_hex(6),
            "secret": secrets.token_hex(24),
            "archive": str(args.archive.resolve()),
            "api": args.api,
            "web": args.web,
            "reserve": args.reserve,
        }
        if (
            args.reserve < 1
            or not 1024 <= args.api <= 65535
            or not 1024 <= args.web <= 65535
            or args.api == args.web
        ):
            raise ValueError(
                "Use two distinct unprivileged ports and a positive disk reserve"
            )
    else:
        cfg = json.loads(settings.read_text())

    def credential(label):
        return hmac.digest(cfg["secret"].encode(), label, "sha256").hex()

    if args.action == "setup-code":
        print(credential(b"initial administrator")[:24])
        return
    volume = cfg["project"] + "-database"
    env = dict(
        os.environ,
        LOCAL_DB_SECRET=cfg["secret"],
        PERSONREID_SETUP_CODE=credential(b"initial administrator")[:24],
        PERSONREID_WORKER_KEY=credential(b"archive worker"),
        STATE_DIR=str(state),
        DB_VOLUME=volume,
        RECORDINGS=cfg["archive"],
        RESERVE_BYTES=str(cfg["reserve"]),
        LOCAL_API_PORT=str(cfg["api"]),
        LOCAL_WEB_PORT=str(cfg["web"]),
    )
    for key, image in manifest["images"].items():
        env[key + "_IMAGE"] = image["tag"]
    compose = [
        "docker",
        "compose",
        "-p",
        cfg["project"],
        "-f",
        str(PACKAGE / "compose.yaml"),
    ]

    def service(*command, **options):
        return subprocess.run([*compose, *command], env=env, check=True, **options)

    if args.action == "stop":
        with worker_lock(state):
            service("stop")
        return
    if args.action == "status":
        service("ps")
        check_services(cfg)
        request = Request(
            f"http://127.0.0.1:{cfg['api']}/v2/processing/health",
            headers={"Authorization": "Bearer " + env["PERSONREID_WORKER_KEY"]},
        )
        with build_opener(ProxyHandler({})).open(request, timeout=10) as reply:
            print(
                "Workers seen in the last two minutes:",
                json.load(reply)["recent_workers"],
            )
        return
    if args.action == "backup" and not all(
        (state / folder).is_dir() for folder in ("media", "videos")
    ):
        raise ValueError("Missing managed files directory. Check the state drive.")
    preflight(manifest, state, Path(cfg["archive"]), cfg["reserve"])
    service("config", "--quiet")
    if args.action == "backup":
        output("docker", "volume", "inspect", volume, "--format", "{{.Name}}")
        separate(args.snapshot, state, Path(cfg["archive"]).resolve())
        with worker_lock(state):
            backup(service, state, args.snapshot, cfg, PACKAGE)
        return
    if args.action in {"init", "restore"}:
        if (
            volume
            in output("docker", "volume", "ls", "--format", "{{.Name}}").splitlines()
        ):
            raise ValueError("Database volume already exists")
        if args.action == "restore":
            from shutil import disk_usage

            if disk_usage(state).free < cfg["reserve"] + sum(
                size
                for path, (size, _) in report["files"].items()
                if path != "database.dump"
            ):
                raise ValueError(
                    "Insufficient free space for restored media and reserve"
                )
            (state / "restore-incomplete.txt").write_text(
                f"Unverified restore. Do not start. Database volume: {volume}",
                encoding="utf8",
            )
        subprocess.run(["docker", "volume", "create", volume], check=True)
        if args.action == "restore":
            with worker_lock(state):
                restore(service, state, args.snapshot, report)

        with settings.open("x", encoding="utf8") as stream:
            json.dump(cfg, stream, indent=2)
        if args.action == "restore":
            (state / "restore-incomplete.txt").unlink()
            print("Restore verified. Run start with the new --state.")
    output("docker", "volume", "inspect", volume, "--format", "{{.Name}}")
    if args.action in {"check", "restore"}:
        print("Offline prerequisites verified")
        return
    with worker_lock(state):
        start_services(
            service, cfg, state, args.services_only, env["PERSONREID_WORKER_KEY"]
        )


def start_services(service, cfg, state, services_only, worker_key):
    service(
        "up", "-d", "--pull", "never", "--no-build", "--wait", "--wait-timeout", "180"
    )
    service(
        "exec",
        "-T",
        "backend",
        "python",
        "-c",
        "import os; next(os.scandir('/archive'),None); print('Archive readable')",
    )
    check_services(cfg)
    if services_only:
        return
    worker = dict(
        os.environ,
        ARCHIVE_HOST_ROOT=cfg["archive"],
        ARCHIVE_MEDIA_ROOT=str(state / "media"),
        ARCHIVE_ROLE="all",
        ARCHIVE_WARM_TEXT="1",
        PERSONREID_WORKER_KEY=worker_key,
        ARCHIVE_DEVICE="cpu",
        API_BASE_URL=f"http://127.0.0.1:{cfg['api']}",
        PYTHONPATH=str(PACKAGE),
        PYTHON_DOTENV_DISABLED="1",
        YOLO_OFFLINE="true",
        YOLO_AUTOINSTALL="false",
        OMP_NUM_THREADS="2",
    )
    os.environ.update(worker)
    sys.path.insert(0, str(PACKAGE))
    from scripts.processing.archive_worker import main

    main()


def check_services(cfg):
    client = build_opener(ProxyHandler({}))
    for port, path in [
        (cfg["api"], "/v1/ready"),
        (cfg["web"], "/"),
        (cfg["web"], "/v2/access/session"),
    ]:
        with client.open(f"http://127.0.0.1:{port}{path}", timeout=10) as reply:
            print(port, path, reply.status, flush=True)
            if path == "/v2/access/session":
                mode = json.load(reply)["mode"]
                if mode not in {"setup", "login"}:
                    raise ValueError("Installed API must require sign-in")
                if mode == "setup":
                    print("Run setup-code with the same --state to set up access.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "setup-code",
            "init",
            "check",
            "start",
            "status",
            "stop",
            "backup",
            "restore",
            "verify-backup",
        ],
    )
    parser.add_argument("--state", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--api", type=int, default=8093)
    parser.add_argument("--web", type=int, default=5193)
    parser.add_argument("--reserve", type=int, default=1073741824)
    parser.add_argument("--services-only", action="store_true")
    try:
        run(parser.parse_args())
    except (
        ValueError,
        OSError,
        subprocess.CalledProcessError,
        metadata.PackageNotFoundError,
    ) as exc:
        sys.exit(f"Installation check failed: {exc}")
