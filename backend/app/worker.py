"""Local background worker: `python -m app.worker` runs the scheduler tick every minute.

On Vercel the same tick is triggered by Vercel Cron (see /api/v1/internal/cron).
`python -m app.worker --once` runs a single tick and exits.
"""

import logging
import sys
import time

from app.tasks.runner import tick

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("foodverse.worker")


def main() -> None:
    once = "--once" in sys.argv
    while True:
        result = tick()
        for r in result["ran"]:
            log.info("%s -> %s (%s ms)", r["pipeline"], r["status"], r.get("duration_ms"))
        if once:
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
