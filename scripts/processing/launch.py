"""Start the trusted local stack and keep one native queue worker per API port."""

import argparse
import os
import subprocess
import webbrowser
from pathlib import Path

from dotenv import dotenv_values


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    private = Path("artifacts/phase7.env")
    env = private if private.exists() else Path(".env")
    if not env.exists():
        raise SystemExit(
            "Configure the local environment first. See docs/guides/local_execution_and_api.md"
        )
    config = dotenv_values(env)
    api = int(os.getenv("API_PORT") or config.get("API_PORT") or 8000)
    web = int(os.getenv("WEB_PORT") or config.get("WEB_PORT") or 5173)
    os.environ["API_BASE_URL"] = f"http://127.0.0.1:{api}"
    os.environ["DATA_ROOT"] = str(Path("data").resolve())
    command = ["docker", "compose", "--env-file", str(env)]
    if env == private:
        command.extend(["-p", "scout7"])
    subprocess.run([*command, "up", "-d", "--build", "--wait"], check=True)
    url = f"http://127.0.0.1:{web}/"
    Path("artifacts").mkdir(exist_ok=True)
    with Path(f"artifacts/worker-{api}.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                if not args.no_browser:
                    webbrowser.open(url)
                return
        from scripts.processing.queue_worker import main as worker

        if not args.no_browser:
            webbrowser.open(url)
        print("Keep this window open for processing. Press Ctrl+C to stop the worker.")
        worker()


if __name__ == "__main__":
    main()
