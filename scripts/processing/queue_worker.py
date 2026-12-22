"""Poll browser uploads only. Competing processes are fenced by the API lease."""

import logging
import time

from app.api.client import Client
from app.core.config import load_settings
from scripts.processing.job import execute


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    settings = load_settings()
    logging.getLogger("httpx").setLevel(logging.WARNING)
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
