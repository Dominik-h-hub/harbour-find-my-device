#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fixedloc.py -- "GPS at Home": fixed coordinates instead of a GPS fix.

When both settings (WiFi name + "lat, lon") are filled and the phone is
connected to that WiFi network, every location path -- the GPS command
(daemon_cmd), the periodic GPS cycle (daemon_gps) and the app's foreground
poll / manual refresh (api.py) -- uses these coordinates instead of querying
GPS. In every other case the normal GPS flow runs unchanged.

Only the unsandboxed daemons can ask ConnMan for the connected WiFi (the GUI
must not use dbus). The cmd daemon therefore mirrors the connected SSIDs into
the runtime table (runtime.set_connected_wifi); the GUI reads them from there.
"""

import logging

from . import settings

log = logging.getLogger("fmd.fixedloc")

# Entered coordinates are by definition
ACCURACY_M = 1.0
SPEED = 0.0


def parse_ssids(value):
    """Comma-separated SSID list -> list of names (stripped, empties dropped).
    A single SSID without a comma stays a one-element list, so installs from
    before the list support keep working unchanged."""
    return [s.strip() for s in (value or "").split(",") if s.strip()]


def configured(warn=True):
    """(ssids, (lat, lon)) when both settings are filled and valid, else None.
    `ssids` is a non-empty list (several names cover e.g. a separate 5 GHz
    SSID). warn=False for periodic callers, so bad input does not flood the
    log."""
    ssids = parse_ssids(settings.get(settings.FIXED_LOCATION_WIFI))
    coords = (settings.get(settings.FIXED_LOCATION_COORDS) or "").strip()
    if not ssids or not coords:
        return None
    try:
        lat, lon = [float(p.strip()) for p in coords.split(",")]
    except ValueError:
        if warn:
            log.warning("fixed location coordinates invalid (expected "
                        "'lat, lon'); using GPS")
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        if warn:
            log.warning("fixed location coordinates out of range; using GPS")
        return None
    return ssids, (lat, lon)


def match(connected_ssids):
    """(lat, lon) to use instead of a GPS fix, or None.

    `connected_ssids` is a callable returning the currently connected WiFi
    names; it is only called when the feature is configured. Matches when any
    connected SSID is one of the configured ones (exact comparison)."""
    conf = configured()
    if conf is None:
        return None
    ssids, coords = conf
    if not set(ssids).intersection(connected_ssids()):
        return None
    return coords


def near_miss(connected, ssids):
    """Hint why no connected SSID matched, without revealing any name (logs
    are shared for support). None when nothing looks close."""
    def norm(s):
        return "".join(s.split()).casefold()
    for c in connected:
        for s in ssids:
            if norm(c) == norm(s):
                return "a connected SSID differs from a configured one only " \
                       "by case/whitespace"
    for c in connected:
        for s in ssids:
            if c.startswith(s) or s.startswith(c):
                return "a connected SSID and a configured one share a " \
                       "prefix (separate band SSID like -5G?)"
    return None
