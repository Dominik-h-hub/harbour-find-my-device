#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""migrations.py -- Numbered, one-time changes to the stored settings.

App and daemons call prepare() at startup. The steps run inside one write
transaction, and the version is read again in there, so exactly one process
does the work. A missing version means "before versioning".
"""

import logging

from . import db, settings

log = logging.getLogger("fmd.migrations")

VERSION_KEY = "settings_schema_version"


def _set_if_missing(key, value, conn):
    if conn.execute("SELECT 1 FROM settings WHERE Key = ?",
                    (key,)).fetchone() is None:
        settings.set(key, value, conn=conn)


def migrate_to_2(conn):
    """SMS simplification: keep existing setups working as they were."""
    if (settings.get(settings.SMS_WHITELIST, conn=conn) or "").strip():
        _set_if_missing(settings.SMS_WHITELIST_ENABLED, "1", conn)
    if settings.get_bool(settings.SMS_REMOTE_ENABLED, conn=conn):
        _set_if_missing(settings.SMS_TOTP_ENABLED, "1", conn)
    # The setup assistant is new, so it also opens once for existing setups. It
    # then starts from their settings instead of suggesting some.
    used = (settings.MQTT_ENABLED, settings.BACKGROUND_ENABLED,
            settings.SMS_REMOTE_ENABLED, settings.SMS_GPS_ENABLED,
            settings.RING_ENABLED, settings.LOCK_ENABLED,
            settings.CAMERA_ENABLED, settings.DELETE_ENABLED)
    if any(settings.get_bool(k, conn=conn) for k in used):
        _set_if_missing(settings.ONBOARDING_DONE,
                        settings.ONBOARDING_UPDATE, conn)


_STEPS = {2: migrate_to_2}
CURRENT_VERSION = max(_STEPS)


def _version(conn):
    try:
        return int(settings.get(VERSION_KEY, "1", conn=conn))
    except (TypeError, ValueError):
        return 1


def run():
    conn = db.connect()
    try:
        if _version(conn) >= CURRENT_VERSION:
            return
        conn.execute("BEGIN IMMEDIATE")
        for version in range(_version(conn) + 1, CURRENT_VERSION + 1):
            _STEPS[version](conn)
            settings.set(VERSION_KEY, version, conn=conn)
            log.info("settings migrated to version %d", version)
        conn.commit()
    finally:
        conn.close()   # rolls back if a step failed


def prepare():
    """Bring schema and settings up to date (call once per process start)."""
    db.init_schema()
    run()
