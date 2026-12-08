"""Project wide constants."""

DATABASE_NAME = "screentracker.db"

# Seconds between two samples of the focused window.
DEFAULT_TRACK_INTERVAL = 1.0

# Seconds without keyboard/mouse input after which the user counts as idle.
DEFAULT_IDLE_TIMEOUT = 300

# The daemon writes the in-progress session to disk this often (seconds).
FLUSH_INTERVAL = 15.0

# A gap between two samples longer than this means the machine was
# suspended or the daemon was stopped; the open session is closed.
MAX_SAMPLE_GAP = 20.0

# How often open windows are counted for "runtime" (seconds).
RUNTIME_INTERVAL = 60.0

# The daemon updates its heartbeat in the database at least this often.
HEARTBEAT_INTERVAL = 15.0

# GNOME Shell extension that exposes the focused window over D-Bus.
EXTENSION_UUID = "screentracker@screentracker.local"
EXTENSION_BUS_NAME = "org.gnome.Shell"
EXTENSION_OBJECT_PATH = "/org/screentracker/WindowInfo"
EXTENSION_INTERFACE = "org.screentracker.WindowInfo"
