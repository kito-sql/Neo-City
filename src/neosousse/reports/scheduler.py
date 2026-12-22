"""APScheduler cron runner for the Neo-Sousse 2030 daily air quality report."""

from __future__ import annotations

import argparse
import json
import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from neosousse.config import REPORTS_DIR, TUNIS_TZ
from neosousse.reports.daily_air_quality import generate_daily_air_quality_report

logger = logging.getLogger(__name__)


def _job() -> None:
    logger.info("Scheduled daily air quality report triggered (Africa/Tunis)")
    result = generate_daily_air_quality_report(output_dir=REPORTS_DIR)
    logger.info("Scheduled report #%s completed: %s", result["report_id"], result["html_path"])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Schedule the Neo-Sousse daily air quality report."
    )
    parser.add_argument("--once", action="store_true", help="Execute immediately once and exit.")
    parser.add_argument(
        "--hour", type=int, default=7, help="Cron hour in Africa/Tunis (default: 7)."
    )
    parser.add_argument("--minute", type=int, default=0, help="Cron minute (default: 0).")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    if args.once:
        res = generate_daily_air_quality_report(output_dir=REPORTS_DIR)
        print(json.dumps(res, indent=2))
        return

    scheduler = BlockingScheduler(timezone=TUNIS_TZ)
    scheduler.add_job(
        _job,
        trigger=CronTrigger(hour=args.hour, minute=args.minute, timezone=TUNIS_TZ),
        id="daily_air_quality_report",
        replace_existing=True,
    )
    logger.info(
        "Starting APScheduler daily air quality job at %02d:%02d Africa/Tunis",
        args.hour,
        args.minute,
    )
    scheduler.start()


if __name__ == "__main__":
    main()
