"""Poll recording jobs and ephemeral image queries independently."""

import json
import logging
import os
import subprocess
import threading
import time

from app.api.client import Client
from app.core.config import load_settings
from scripts.processing.job import execute, interpreter


def images(url):
    with Client(url) as client:
        while True:
            try:
                job = client.request(dict | None, "image-worker/poll", {})
                if job:
                    try:
                        proc = subprocess.run(
                            [
                                interpreter(".venv-worker"),
                                "-m",
                                "scripts.processing.image_query",
                            ],
                            input=json.dumps(job).encode(),
                            stdout=subprocess.PIPE,
                            timeout=105,
                            check=True,
                        )
                        result = json.loads(proc.stdout.splitlines()[-1])
                    except Exception:
                        logging.exception("Image inference failed")
                        result = {
                            "error": "Detector unavailable or invalid image."
                            if job["action"] == "detect"
                            else "Cannot encode crop. Check the recording checkpoint."
                        }
                    client.request(type(None), "image-worker/" + job["token"], result)
                    del job, result
            except Exception:
                logging.exception("Image queue failed")
                time.sleep(4)
            time.sleep(1)


def semantic_worker(url):
    while True:
        try:
            subprocess.run(
                [
                    interpreter(".venv-worker"),
                    "-m",
                    "scripts.processing.semantic_worker",
                    str(os.getpid()),
                ],
                env=dict(os.environ, API_BASE_URL=url),
                check=True,
            )
        except (OSError, subprocess.CalledProcessError):
            logging.exception("Semantic worker stopped")
        time.sleep(10)


def archive_worker(url):
    while True:
        try:
            subprocess.run(
                [
                    interpreter(".venv-worker"),
                    "-m",
                    "scripts.processing.archive_worker",
                ],
                env=dict(os.environ, API_BASE_URL=url),
                check=True,
            )
        except (OSError, subprocess.CalledProcessError):
            logging.exception("V2 archive worker stopped")
        time.sleep(10)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    settings = load_settings()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    threading.Thread(
        target=archive_worker, args=(settings.api_base_url,), daemon=True
    ).start()
    threading.Thread(
        target=semantic_worker, args=(settings.api_base_url,), daemon=True
    ).start()
    threading.Thread(target=images, args=(settings.api_base_url,), daemon=True).start()
    with Client(settings.api_base_url) as client:
        while True:
            try:
                candidates = client.request(list[str], "queue/poll", {})
                if candidates:
                    rid = candidates[0]
                    logging.info("Claiming %s", rid)
                    job = execute(client, rid, settings, queued=True)
                    logging.info("%s %s", rid, job.status)
                    continue
            except Exception:
                logging.exception("Queue request or job failed")
                time.sleep(5)
            time.sleep(3)


if __name__ == "__main__":
    main()
