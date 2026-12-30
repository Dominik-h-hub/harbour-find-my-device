#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""features.py -- Which commands does this device accept?

Shared by the command daemon (every channel), the readiness checklist and the
emergency card, so all of them agree on the same switches.
"""

from . import settings

# Commands a person can send, in display order.
COMMANDS = ("GPS", "RING", "LOCK", "CAMERA", "DELETE")

_FEATURE_KEY = {
    "GPS": settings.SMS_GPS_ENABLED,
    "RING": settings.RING_ENABLED,
    "STOP_RING": settings.RING_ENABLED,  # stopping a ring uses the same toggle
    "LOCK": settings.LOCK_ENABLED,
    "CAMERA": settings.CAMERA_ENABLED,
    "DELETE": settings.DELETE_ENABLED,
}


def enabled(cmd, conn=None):
    key = _FEATURE_KEY.get((cmd or "").upper())
    return bool(key and settings.get_bool(key, conn=conn))


def enabled_commands(conn=None):
    return [c for c in COMMANDS if enabled(c, conn=conn)]
