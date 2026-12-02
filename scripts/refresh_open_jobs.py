"""Refresh Tamil Nadu live open jobs snapshot from public ATS feeds."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.jobs_fetcher import DEFAULT_SNAPSHOT_PATH, collect_live_open_jobs, save_open_jobs_snapshot


def main() -> None:
    jobs = collect_live_open_jobs(city="", query="", include_web=True)
    if not jobs:
        print("No live jobs fetched during this run; keeping existing snapshot if present.")
        return
    saved = save_open_jobs_snapshot(jobs, DEFAULT_SNAPSHOT_PATH)
    print(f"Saved {saved['count']} Tamil Nadu job postings to {DEFAULT_SNAPSHOT_PATH} at {saved['updated_at']}")


if __name__ == "__main__":
    main()
