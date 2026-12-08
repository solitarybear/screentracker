# Database

SQLite in WAL mode at `~/.local/share/ScreenTracker/database/screentracker.db`
(override the root with `SCREENTRACKER_HOME`). All timestamps are Unix epoch seconds (UTC); days are local.

## activity
One row per continuous session of the same window and state.

| column | type | notes |
|---|---|---|
| id | INTEGER PK | |
| start_ts, end_ts | REAL | session bounds |
| app | TEXT | human name, e.g. `Firefox` |
| app_id | TEXT | desktop id / WM_CLASS, e.g. `firefox_firefox` |
| title | TEXT | window title (empty when title recording is off or state is idle) |
| state | TEXT | `active` or `idle` |

Indexes on `start_ts` and `end_ts`. Range queries use `start_ts < :end AND end_ts > :start`.

## app_runtime
How long each app had at least one open window, per local day (sampled every 60 s).
`(day TEXT, app TEXT, seconds REAL)`, primary key `(day, app)`.

## meta
Key/value: `schema_version`, `heartbeat` (epoch of the last daemon write), `backend`, `tracker_state`.
