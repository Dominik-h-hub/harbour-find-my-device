#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""db.py -- SQLite access layer for harbour-find-my-device.

Owns the connection settings and the schema. Every connection enables WAL and
foreign keys.
"""

import contextlib
import logging
import sqlite3

from . import paths

log = logging.getLogger("fmd.db")

_BUSY_TIMEOUT_MS = 5000

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
_SCHEMA = r"""
CREATE TABLE IF NOT EXISTS gpsdata (
    Id              INTEGER PRIMARY KEY AUTOINCREMENT,
    Device_Id       TEXT    NOT NULL,
    Timestamp_utc   TEXT    NOT NULL,
    Timestamp_local TEXT,
    Latitude        REAL,
    Longitude       REAL,
    Altitude        REAL,
    Speed           REAL,
    Accuracy        REAL,
    Battery_level   INTEGER
);

-- own device + any added remote devices. Secrets stored OBFUSCATED.
CREATE TABLE IF NOT EXISTS devices (
    Id                INTEGER PRIMARY KEY AUTOINCREMENT,
    Device_Id         TEXT    NOT NULL UNIQUE
                              CHECK (Device_Id NOT LIKE '% %' AND Device_Id <> ''),
    Device_Label      TEXT,
    Is_Own            INTEGER NOT NULL DEFAULT 0 CHECK (Is_Own IN (0, 1)),
    Pin               TEXT,
    Totp_Secret       TEXT,
    Last_Auth_Result  TEXT    CHECK (Last_Auth_Result IN
                              ('ok', 'auth_failed', 'disabled') OR Last_Auth_Result IS NULL),
    Deleted           INTEGER NOT NULL DEFAULT 0 CHECK (Deleted IN (0, 1)),
    Last_Ack_Utc      TEXT,
    Hidden_Commands   TEXT,
    Created_Utc       TEXT    NOT NULL,
    Updated_Utc       TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_devices_single_own
    ON devices (Is_Own) WHERE Is_Own = 1;

CREATE TRIGGER IF NOT EXISTS trg_devices_updated
AFTER UPDATE ON devices
FOR EACH ROW
BEGIN
    UPDATE devices SET Updated_Utc = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
    WHERE Id = OLD.Id;
END;

CREATE TABLE IF NOT EXISTS backup_codes (
    Id           INTEGER PRIMARY KEY AUTOINCREMENT,
    Device_Id    TEXT    NOT NULL,
    Code_Hash    TEXT    NOT NULL UNIQUE,
    Used         INTEGER NOT NULL DEFAULT 0 CHECK (Used IN (0, 1)),
    Used_Utc     TEXT,
    Created_Utc  TEXT    NOT NULL,
    FOREIGN KEY (Device_Id) REFERENCES devices (Device_Id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_backup_codes_lookup
    ON backup_codes (Device_Id, Used);

-- key/value settings; the daemons read the feature toggles from here too.
CREATE TABLE IF NOT EXISTS settings (
    Key   TEXT PRIMARY KEY,
    Value TEXT
);

-- transient cross-process state (daemon heartbeats, settings generation,
-- privileged-action requests). Separate from `settings` so runtime records
-- never appear in the user-facing settings dump. See fmd/runtime.py.
CREATE TABLE IF NOT EXISTS runtime (
    Key   TEXT PRIMARY KEY,
    Value TEXT
);

-- secrets by type, see fmd/secretstore.py
CREATE TABLE IF NOT EXISTS secrets (
    Name        TEXT PRIMARY KEY,
    Kind        TEXT NOT NULL CHECK (Kind IN ('hashed', 'obfuscated')),
    Value       TEXT NOT NULL,
    Updated_Utc TEXT NOT NULL
);

-- failed attempts and lock per authentication method, see fmd/auth.py
CREATE TABLE IF NOT EXISTS auth_state (
    Method          TEXT PRIMARY KEY,
    Failed_Attempts INTEGER NOT NULL DEFAULT 0,
    Locked          INTEGER NOT NULL DEFAULT 0 CHECK (Locked IN (0, 1)),
    Updated_Utc     TEXT NOT NULL
);
"""


def _migrate(conn):
    """Upgrade an existing DB in place (CREATE IF NOT EXISTS keeps old tables)."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(devices)")]
    if "Deleted" not in cols:
        try:
            conn.execute("ALTER TABLE devices ADD COLUMN Deleted INTEGER "
                         "NOT NULL DEFAULT 0 CHECK (Deleted IN (0, 1))")
            log.info("migrated devices table: added Deleted column")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise
    if "Hidden_Commands" not in cols:
        # Commands the user hid on the Devices tab for this device (CSV).
        try:
            conn.execute("ALTER TABLE devices ADD COLUMN Hidden_Commands TEXT")
            log.info("migrated devices table: added Hidden_Commands column")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise


def connect(path=None):
    """Open a connection with the project-wide pragmas applied.

    Caller is responsible for closing it (or use the `connection()` context
    manager). Row access is by name via sqlite3.Row.
    """
    path = path or paths.db_path()
    conn = sqlite3.connect(path, timeout=_BUSY_TIMEOUT_MS / 1000.0)
    conn.row_factory = sqlite3.Row
    # WAL keeps reads from blocking the daemon's writes; FK ON enables cascade.
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = %d;" % _BUSY_TIMEOUT_MS)
    # Make sure the schema exists. Checked per connection via sqlite_master (a
    # cheap read) instead of a process-wide flag: three long-running processes
    # share this file and it can be replaced underneath a process (e.g. by the
    # one-time data migration), which a cached flag would never notice. Applied
    # directly on this connection (not via init_schema) to avoid recursing back
    # into connect(). Probes the newest table, so an older DB gets upgraded too.
    have_schema = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='auth_state'"
    ).fetchone() is not None
    if not have_schema:
        conn.executescript(_SCHEMA)
        _migrate(conn)
        conn.commit()
        log.info("schema ensured at %s (on connect)", path)
    return conn


class connection(object):
    """Context manager: `with connection() as conn:` -- commits on success."""

    def __init__(self, path=None):
        self._path = path
        self._conn = None

    def __enter__(self):
        self._conn = connect(self._path)
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self._conn.commit()
        finally:
            self._conn.close()
        return False


@contextlib.contextmanager
def using(conn=None):
    """Work on the caller's connection (who then commits), or on an own one that
    is committed and closed here."""
    if conn is not None:
        yield conn
        return
    with connection() as own:
        yield own


def init_schema(path=None):
    """Create all tables/indexes/triggers if missing. Safe to call repeatedly."""
    with connection(path) as conn:
        conn.executescript(_SCHEMA)
        _migrate(conn)
    log.info("schema ensured at %s", path or paths.db_path())
