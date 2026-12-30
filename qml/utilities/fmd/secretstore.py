#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""secretstore.py -- Store for secrets (table `secrets`).

Values are kept through obfuscation.py, like the older secrets in the `devices`
table (remote PIN, TOTP): the app has to be able to show them again. That keeps
them out of plain sight, it is no protection against somebody who can read the
database. Values are never logged.
"""

import logging

from . import db, devices
from .obfuscation import deobfuscate, obfuscate

log = logging.getLogger("fmd.secretstore")

KIND_OBFUSCATED = "obfuscated"

SMS_PIN = "sms_pin"


def _read(name, conn):
    return conn.execute("SELECT Kind, Value FROM secrets WHERE Name = ?",
                        (name,)).fetchone()


def _write(name, kind, value, conn):
    conn.execute(
        "INSERT INTO secrets (Name, Kind, Value, Updated_Utc) "
        "VALUES (?, ?, ?, ?) ON CONFLICT(Name) DO UPDATE SET "
        "Kind = excluded.Kind, Value = excluded.Value, "
        "Updated_Utc = excluded.Updated_Utc",
        (name, kind, value, devices.iso_utc()))
    log.info("secret stored: %s (%s)", name, kind)


def set_obfuscated(name, plaintext, conn=None):
    with db.using(conn) as c:
        _write(name, KIND_OBFUSCATED, obfuscate(plaintext), c)


def get_obfuscated(name, conn=None):
    """Plaintext of a secret, or None if there is none."""
    with db.using(conn) as c:
        row = _read(name, c)
    if row is None or row["Kind"] != KIND_OBFUSCATED:
        return None
    return deobfuscate(row["Value"])


def delete(name, conn=None):
    with db.using(conn) as c:
        c.execute("DELETE FROM secrets WHERE Name = ?", (name,))
    log.info("secret removed: %s", name)
