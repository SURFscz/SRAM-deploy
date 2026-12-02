#!/usr/bin/env python3
from datetime import datetime

with open("/tmp/heartbeat.log", "a") as f:
    f.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} heartbeat ok\n")