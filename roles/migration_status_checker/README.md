# Migration Checker
## Purpose
This role is used to keep track of the migration of all of our applications from eduTEAMS as their primary authentication proxy to EngineBlock.

## Deployment
This role is deployed using `./surf-deploy bhr --diff --limit 'bhr2'`. To make sure changes to the role behaves as you expect, run `./surf-deploy bhr --diff --limit 'bhr2' --check` first.

## Metrics
The Python script `files/migration-checker.py` is run every day, as seen in `templates/migration-checker.timer.j2`. It takes all production log lines from last week,
and counts the log lines indicating a successful eduTEAMS login and those indicating a successful EB login.
It prints those statistics to `/opt/migration_checker/login_counts.txt` on the `bhr2` machine. 