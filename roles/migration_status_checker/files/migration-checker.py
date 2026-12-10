#!/usr/bin/env python3
"""Weekly authentication statistics from journalctl.

By default this calculates the statistics of the previous calendar week
(Monday to Sunday) and writes login_counts_<first day of that week>.json
and .csv next to this script. Afterwards it rebuilds login_counts_total.json
and .csv, which combine all weeks that have been calculated so far. The
total csv lists every service from the services csv, by name.

    ./count_journal_matches.py                    # previous week
    ./count_journal_matches.py --date 2026-12-03  # week before this day
    ./count_journal_matches.py --fill-missing     # plus older weeks
"""

import argparse
import csv
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

EDUTEAMS_LOGIN = "INFO:base:user: eduteams, Path /api/users/proxy_authz POST"
ENGINEBLOCK_LOGIN = "INFO:base:user: ext_api, Path /api/users/authz_eb POST"

JOURNAL_DIR = "/var/log/journal/prd"
JOURNAL_UNIT = "sram-sbs"
RETENTION_DAYS = 180

OUTPUT_DIR = Path(__file__).resolve().parent
TOTAL_JSON = OUTPUT_DIR / "login_counts_total.json"
TOTAL_CSV = OUTPUT_DIR / "login_counts_total.csv"
# All known services: a header row, then entity id and name per row
SERVICES_CSV = OUTPUT_DIR / "services_202612101400.csv"
SERVICE_ID_RE = re.compile(r"'service_id': '([^']*)'")


@dataclass
class WeekStats:
    """The numbers we collect for one week of journal lines."""

    total_lines: int
    eduteams_total: int
    engineblock_total: int
    # Authentications per service, for example {"some-service-id": 12}
    eduteams_per_service: dict[str, int]
    engineblock_per_service: dict[str, int]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Weekly eduTEAMS / EngineBlock authentication statistics."
    )
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="calculate the week before the week containing this day "
        "(default: today)",
    )
    parser.add_argument(
        "--fill-missing",
        action="store_true",
        help=(
            "after the first week, keep going back week by week until the "
            f"{RETENTION_DAYS}-day retention limit is reached, and "
            "calculate every week that has no output files yet"
        ),
    )
    return parser.parse_args()


def previous_week_start(day: date) -> date:
    """Monday of the calendar week before the week containing `day`."""
    monday = day - timedelta(days=day.weekday())
    return monday - timedelta(days=7)


def output_paths(week_start: date) -> tuple[Path, Path]:
    stem = f"login_counts_{week_start.isoformat()}"
    return OUTPUT_DIR / f"{stem}.json", OUTPUT_DIR / f"{stem}.csv"


def add_count(counts: dict[str, int], service_id: str, amount: int) -> None:
    """Add authentications to the count of this service."""
    counts[service_id] = counts.get(service_id, 0) + amount


def read_service_names() -> dict[str, str]:
    """Read all known services from the services csv: {entity id: name}."""
    if not SERVICES_CSV.exists():
        sys.exit(f"Services file not found: {SERVICES_CSV}")
    with SERVICES_CSV.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # skip the header row
        return {row[0]: row[1] for row in reader if row}


def write_service_csv(
    csv_path: Path,
    first_column: str,
    names: dict[str, str],
    eduteams: dict[str, int],
    engineblock: dict[str, int],
) -> None:
    """Write one csv row per service, most authentications first.

    A service is shown by its name if `names` has one, otherwise by its
    entity id. Services in `names` without authentications get a row too.
    """
    rows: list[tuple[str, int, int, int]] = []
    for service_id in names.keys() | eduteams.keys() | engineblock.keys():
        eb_count = engineblock.get(service_id, 0)
        edu_count = eduteams.get(service_id, 0)
        label = names.get(service_id, service_id)
        rows.append((label, eb_count, edu_count, eb_count + edu_count))
    # Services with equal totals are sorted by name
    rows.sort(key=lambda row: (-row[3], row[0]))

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                first_column,
                "engineblock_authentications",
                "eduteams_authentications",
                "total_authentications",
            ]
        )
        writer.writerows(rows)


def collect_stats(week_start: date) -> WeekStats:
    """Read one week of journal lines and count the authentications."""
    week_end = week_start + timedelta(days=7)
    proc = subprocess.Popen(
        [
            "journalctl",
            "--no-pager",
            "-q",
            "-D",
            JOURNAL_DIR,
            "-u",
            JOURNAL_UNIT,
            "--since",
            f"{week_start} 00:00:00",
            "--until",
            f"{week_end} 00:00:00",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    # Both pipes always exist because of the PIPE arguments above. This
    # check is only here to keep the type checker happy.
    if proc.stdout is None or proc.stderr is None:
        raise RuntimeError("journalctl pipes were not created")

    total_lines = 0
    eduteams_total = 0
    engineblock_total = 0
    eduteams_per_service: dict[str, int] = {}
    engineblock_per_service: dict[str, int] = {}

    for line in proc.stdout:
        total_lines += 1
        is_eduteams = EDUTEAMS_LOGIN in line
        is_engineblock = ENGINEBLOCK_LOGIN in line
        if not is_eduteams and not is_engineblock:
            continue

        match = SERVICE_ID_RE.search(line)
        service_id = match.group(1) if match else None

        if is_eduteams:
            eduteams_total += 1
            if service_id:
                add_count(eduteams_per_service, service_id, 1)
        if is_engineblock:
            engineblock_total += 1
            if service_id:
                add_count(engineblock_per_service, service_id, 1)

    stderr = proc.stderr.read()
    if proc.wait() != 0:
        sys.exit(f"journalctl failed: {stderr.strip()}")

    return WeekStats(
        total_lines,
        eduteams_total,
        engineblock_total,
        eduteams_per_service,
        engineblock_per_service,
    )


def process_week(week_start: date) -> bool:
    """Calculate one week and write its json and csv files.

    Returns False (and writes nothing) if the journal has no lines for
    that week.
    """
    last_day = week_start + timedelta(days=6)
    started = time.monotonic()

    stats = collect_stats(week_start)
    if stats.total_lines == 0:
        print(f"Week {week_start}: no log lines found")
        return False

    elapsed = time.monotonic() - started
    eduteams = stats.eduteams_per_service
    engineblock = stats.engineblock_per_service
    # A service with at least one EngineBlock authentication counts as an
    # EngineBlock service, even if it also had eduTEAMS authentications.
    # Only services without any EngineBlock authentication count as
    # eduTEAMS services.
    eduteams_only = eduteams.keys() - engineblock.keys()
    json_path, csv_path = output_paths(week_start)

    summary = {
        "week_start": week_start.isoformat(),
        "week_end": last_day.isoformat(),
        "eduteams_authentications": stats.eduteams_total,
        "engineblock_authentications": stats.engineblock_total,
        "engineblock_services": len(engineblock),
        "eduteams_only_services": len(eduteams_only),
        "processing_seconds": round(elapsed, 2),
    }
    json_path.write_text(json.dumps(summary, indent=2) + "\n")
    # The weekly csv keeps the entity ids, so no names are passed
    write_service_csv(csv_path, "service_id", {}, eduteams, engineblock)

    print(f"Week {week_start}: wrote {json_path.name} and {csv_path.name}")
    return True


def write_totals() -> None:
    """Combine all calculated weeks into login_counts_total.json and .csv.

    This is rebuilt from the weekly files on every run, so it is simply
    overwritten and never counts a week twice.
    """
    weeks: list[str] = []
    eduteams_total = 0
    engineblock_total = 0
    eduteams: dict[str, int] = {}
    engineblock: dict[str, int] = {}

    # The pattern leaves out login_counts_total.json itself
    for json_path in sorted(OUTPUT_DIR.glob("login_counts_????-??-??.json")):
        csv_path = json_path.with_suffix(".csv")
        if not csv_path.exists():
            continue  # this week was not written completely

        week = json.loads(json_path.read_text())
        weeks.append(str(week["week_start"]))
        eduteams_total += int(week["eduteams_authentications"])
        engineblock_total += int(week["engineblock_authentications"])

        # The totals above also count lines without a service id, so the
        # per-service numbers have to come from the csv.
        with csv_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                service_id = row["service_id"]
                edu_count = int(row["eduteams_authentications"])
                eb_count = int(row["engineblock_authentications"])
                # Only add services that really have authentications of
                # this kind, a 0 would make the service show up in the dict
                if edu_count > 0:
                    add_count(eduteams, service_id, edu_count)
                if eb_count > 0:
                    add_count(engineblock, service_id, eb_count)

    if not weeks:
        print("No weekly files found, no totals written")
        return

    names = read_service_names()

    # Same rule as for a single week, now over all weeks together: a
    # service that used EngineBlock in any week is an EngineBlock service.
    eduteams_only = eduteams.keys() - engineblock.keys()
    summary = {
        "weeks_included": weeks,
        "eduteams_authentications": eduteams_total,
        "engineblock_authentications": engineblock_total,
        "engineblock_services": len(engineblock),
        "eduteams_only_services": len(eduteams_only),
    }
    TOTAL_JSON.write_text(json.dumps(summary, indent=2) + "\n")
    write_service_csv(TOTAL_CSV, "name", names, eduteams, engineblock)

    print(
        f"Totals over {len(weeks)} weeks: wrote {TOTAL_JSON.name} "
        f"and {TOTAL_CSV.name}"
    )


def main() -> None:
    args = parse_args()
    today = date.today()
    week_start = previous_week_start(args.date or today)

    if not args.fill_missing:
        found_logs = process_week(week_start)
        write_totals()
        sys.exit(0 if found_logs else 1)

    # Go back one week at a time, until a week lies completely before the
    # journal retention limit. Weeks that already have both output files
    # are skipped, and so are weeks without log lines (nothing is written
    # for those). Neither of them ends the run.
    oldest_day = date(2026, 10, 19)
    while week_start + timedelta(days=7) > oldest_day:
        json_path, csv_path = output_paths(week_start)
        if json_path.exists() and csv_path.exists():
            print(f"Week {week_start}: already calculated, skipping")
        else:
            print(f"Processing week {week_start}...")
            process_week(week_start)
            print(f"Done processing week {week_start}")
        week_start -= timedelta(days=7)

    write_totals()


if __name__ == "__main__":
    main()
