#!/usr/bin/env python3
import subprocess
import time
from pathlib import Path

EDUTEAMS_LOGIN = "proxy_authz"
ENGINEBLOCK_LOGIN = "authz_eb"

start = time.monotonic()

proc = subprocess.Popen(
    [
        "journalctl",
        "--no-pager",
        "-q",
        "-D", "/var/log/journal/tst",
        "-u", "sram-sbs",
        "--since", "2026-12-01 00:00:00",
    ],
    stdout=subprocess.PIPE,
    text=True,
    errors="replace",
)

count_eduteams = 0
count_eb = 0
for line in proc.stdout:
    if EDUTEAMS_LOGIN in line:
        count_eduteams += 1
    if ENGINEBLOCK_LOGIN in line:
        count_eb += 1
proc.wait()

print(f"{count_eduteams} lines contain {EDUTEAMS_LOGIN!r}")
print(f"{count_eb} lines contain {ENGINEBLOCK_LOGIN!r}")

elapsed = time.monotonic() - start

OUTPUT_FILE = Path(__file__).resolve().parent / "login_counts.txt"
OUTPUT_FILE.write_text(
    f"{count_eduteams} lines contain {EDUTEAMS_LOGIN!r}\n"
    f"{count_eb} lines contain {ENGINEBLOCK_LOGIN!r}\n"
    f"Processing took {elapsed:.2f} seconds\n"
)