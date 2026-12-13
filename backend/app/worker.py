"""Run the AI batch outside the API process.

    python -m app.worker --once     # process every uploaded call, then exit
    python -m app.worker --loop     # every PIPELINE_INTERVAL_HOURS, blocking
"""

from __future__ import annotations

import argparse
import logging
import time

from .ai.pipeline import purge_old_audio, run_pending
from .config import get_settings
from .db import Base, SessionLocal, engine

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("worker")


def once() -> dict:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        result = run_pending(db)
        purge_old_audio(db)
        log.info("processed %s calls", result["processed"])
        return result
    finally:
        db.close()


def loop() -> None:
    interval = max(1, settings.pipeline_interval_hours) * 3600
    while True:
        try:
            once()
        except Exception:  # noqa: BLE001
            log.exception("batch failed, retrying next cycle")
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    if args.loop:
        loop()
    else:
        once()
