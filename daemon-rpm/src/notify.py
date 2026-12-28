#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notify.py -- Local push notifications to the lock screen.
For every executed remote action notifies the device owner
via a local push notification (Nemo Notification API). From a headless user
service the simplest reliable path is the freedesktop Notifications D-Bus service
on the USER SESSION bus, which Lipstick implements on Sailfish OS.
"""

import base64
import logging
import os
import struct
import threading
import time

from notification_translations import _t

log = logging.getLogger("fmd.notify")

_FDN_NAME = "org.freedesktop.Notifications"
_FDN_PATH = "/org/freedesktop/Notifications"
_FDN_IFACE = "org.freedesktop.Notifications"

APP_NAME = "harbour-find-my-device"  # icon name
TITLE = "Radar"

# D-Bus address of the app (qml/components/AppService.qml). The bus name is
# fixed by Sailjail: <OrganizationName>.<ApplicationName>; a call starts the app
# if it is not running (ExecDBus in the .desktop file).
_APP_CALL = ("harbour-find-my-device.harbour-find-my-device "
             "/harbour/findmydevice harbour.findmydevice openTarget ")

# The app logo, installed by the app package
_APP_ICON_SIZES = ("172x172", "128x128", "108x108", "86x86")
_APP_ICON_PATH = "/usr/share/icons/hicolor/{}/apps/" + APP_NAME + ".png"
# Theme icon used when the app package (and with it the logo) is not installed.
_FALLBACK_ICON = "icon-lock-information"

# Rejected commands within this time share one notification per channel.
REJECTED_WINDOW_S = 600

_ids = {}         # replaces_key -> id of the notification to update
_rejected = {}    # channel -> (start of the window, count)
_lock = threading.Lock()


def _app_icon():
    for size in _APP_ICON_SIZES:
        path = _APP_ICON_PATH.format(size)
        if os.path.isfile(path):
            return path
    return _FALLBACK_ICON


def _encode_string_arg(text):
    """A string argument in Lipstick's remote-action format: the QVariant
    written by QDataStream, base64 encoded (nemo-qml-plugin-notifications,
    encodeDBusCall)."""
    data = text.encode("utf-16-be")
    qstring_type, not_null = 10, 0
    return base64.b64encode(struct.pack(">IBI", qstring_type, not_null, len(data))
                            + data).decode("ascii")


def notify(summary, body="", icon=None, replaces_id=0, open_target=None,
           quiet=False):
    """Post a local notification. Returns the notification id (int) or 0.

    open_target: tapping opens the app there. quiet: only update the entry in
    the notification list, no banner."""
    icon = icon or _app_icon()
    try:
        import dbus
        bus = dbus.SessionBus()
        obj = bus.get_object(_FDN_NAME, _FDN_PATH)
        iface = dbus.Interface(obj, _FDN_IFACE)
        hints = {
            # Nemo categories drive lock-screen presentation.
            "x-nemo-icon": icon,
            "category": "x-nemo.general",
            # The preview pair is what makes the banner appear.
            "x-nemo-preview-summary": "" if quiet else str(summary),
            "x-nemo-preview-body": "" if quiet else str(body),
        }
        actions = []
        if open_target:
            actions = ["default", ""]
            hints["x-nemo-remote-action-default"] = \
                _APP_CALL + _encode_string_arg(open_target)
        nid = iface.Notify(
            "Radar",             # app_name, heads the group in the events view
            dbus.UInt32(replaces_id),
            icon,                # app_icon
            str(summary),        # summary
            str(body),           # body
            dbus.Array(actions, signature="s"),
            dbus.Dictionary(hints, signature="sv"),
            dbus.Int32(-1))      # expire_timeout (default)
        log.info("notification posted: %s", summary)
        return int(nid)
    except Exception as exc:
        log.warning("could not post notification (%s): %s", summary, exc)
        return 0


def notify_event(key, template, params=None, open_target=None,
                 replaces_key=None, extra_lines=(), quiet=False, replaces_id=0):
    """Notification from a translatable text.

    key          : event name, for the log only
    template     : English source text (qml/components/NotificationStrings.js)
    params       : values for its placeholders
    open_target  : jump target in the app (SettingsPage.qml)
    replaces_key : update the previous notification with the same key
    extra_lines  : more lines, already translated
    replaces_id  : update this notification (an id returned by this function)
    """
    body = "\n".join([_t(template, **(params or {}))] + list(extra_lines))
    log.info("event %s", key)
    with _lock:
        old = _ids.get(replaces_key, 0) if replaces_key else replaces_id
    nid = notify(TITLE, body, replaces_id=old, open_target=open_target,
                 quiet=quiet)
    if replaces_key and nid:
        with _lock:
            _ids[replaces_key] = nid
    return nid


def notify_rejected(channel, template, params, now=None):
    """Report a rejected command. Anyone can send one, so all rejections of a
    channel within REJECTED_WINDOW_S go into a single notification; only the
    first shows a banner."""
    now = time.time() if now is None else now
    replaces_key = "rejected-" + channel
    with _lock:
        start, count = _rejected.get(channel, (0, 0))
        if not 0 <= now - start < REJECTED_WINDOW_S:
            start, count = now, 0
            _ids.pop(replaces_key, None)
        count += 1
        _rejected[channel] = (start, count)
    if count == 1:
        notify_event("rejected", template, params, replaces_key=replaces_key)
    elif params.get("sender"):
        notify_event("rejected",
                     "{count} rejected Radar commands via {channel}, last from {sender}",
                     {"count": count, "channel": channel,
                      "sender": params["sender"]},
                     replaces_key=replaces_key, quiet=True)
    else:
        notify_event("rejected", "{count} rejected Radar commands via {channel}",
                     {"count": count, "channel": channel},
                     replaces_key=replaces_key, quiet=True)
