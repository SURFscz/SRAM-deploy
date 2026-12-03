#!/usr/bin/env python3
import subprocess
import time
from pathlib import Path

EDUTEAMS_LOGIN = "DEBUG:user_api:user: eduteams, proxy_authz called with"
ENGINEBLOCK_LOGIN = "DEBUG:user_login_eb:authz_eb called with"

start = time.monotonic()

proc = subprocess.Popen(
    [
        "journalctl",
        "--no-pager",
        "-q",
        "-D", "/var/log/journal/prd",
        "-u", "sram-sbs",
        "--since", "1 week ago",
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