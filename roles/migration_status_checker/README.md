# Migration Checker
## Purpose
This role is used to keep track of the migration of all of our applications from eduTEAMS as their primary authentication proxy to EngineBlock.

## Deployment
This role is deployed using `./surf-deploy bhr --diff --limit 'bhr2'`. To make sure changes to the role behaves as you expect, run `./surf-deploy bhr --diff --limit 'bhr2' --check` first.

## Metrics
The Python script `files/migration-checker.py` is run every week, as seen in `templates/migration-checker.timer.j2`. It takes all production log lines from last week,
and counts the log lines indicating a successful eduTEAMS login and those indicating a successful EB login.
It prints those statistics to `/opt/migration_checker/login_counts_<date>.json` on the `bhr2.internal.sram.surf.nl` machine, where the `<date>` is the monday of the week over which the statistics apply,
not the day when the logs were processed.
It also produces an overview per app in `/opt/migration_checker/login_counts_<date>.csv`, and a total aggregate of those statistics over all processed weeks in `login_counts_total.json` and `login_counts_total.csv`.
