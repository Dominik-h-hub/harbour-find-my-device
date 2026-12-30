#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""readiness.py -- Data behind the readiness checklist and the emergency card.

Both return plain lists; the QML only shows what is in them, so a new channel
just adds its entries here. Texts are English source strings that the QML
translates (context "Backend", listed in qml/components/BackendStrings.js).

`target` is one of the fixed jump targets (see SettingsPage.qml).
"""

from . import auth, devices, features, settings

OK, WARN, INFO = "ok", "warn", "info"


def _item(id_, state, label, target):
    return {"id": id_, "state": state, "label": label, "target": target}


def _mqtt_configured():
    return bool(settings.get_bool(settings.MQTT_ENABLED)
                and settings.get(settings.MQTT_SERVER))


def checklist(service_installed, service_update=False):
    """[{id, state, label, target}] -- 'warn' entries still need attention."""
    codes = auth.status()
    own = devices.get_own() or {}
    remote_pin = own.get("pin") or ""
    commands = features.enabled_commands()
    sms_on = settings.get_bool(settings.SMS_REMOTE_ENABLED)
    mqtt = _mqtt_configured()
    # Whoever deliberately uses only MQTT is reachable; do not nag about SMS.
    sms_optional = not sms_on and mqtt and bool(remote_pin) and bool(commands)
    sms_missing = INFO if sms_optional else WARN

    items = []
    if not service_installed:
        items.append(_item("service", WARN,
                           "Background service is not running", "status"))
    elif service_update:
        items.append(_item("service", WARN,
                           "Background service needs an update", "status"))
    else:
        items.append(_item("service", OK,
                           "Background service installed and running", "status"))

    items.append(_item("sms", OK, "Remote control via SMS is on", "sms")
                 if sms_on else
                 _item("sms", sms_missing, "Remote control via SMS is off", "sms"))

    items.append(_item("code", OK, "Code for SMS commands set up", "sms-pin")
                 if auth.has_method(codes) else
                 _item("code", sms_missing,
                       "No code for SMS commands set up", "sms-pin"))

    if codes["pin_set"]:
        items.append(_item("sms-pin-lock", WARN,
                           "SMS PIN is locked, unlock it", "sms-pin")
                     if codes["pin_locked"] else
                     _item("sms-pin-lock", OK, "SMS PIN is not locked", "sms-pin"))

    items.append(_item("commands", OK, "At least one command is allowed", "commands")
                 if commands else
                 _item("commands", WARN, "No command is allowed", "commands"))

    if remote_pin:
        items.append(_item("remote-pin", OK,
                           "Remote PIN is long enough", "remote-pin")
                     if len(remote_pin) >= auth.PIN_MIN_LENGTH else
                     _item("remote-pin", WARN,
                           "Remote PIN is shorter than 4 characters, change it",
                           "remote-pin"))

    items.append(_item("channel-mqtt", OK, "MQTT configured", "channel-mqtt")
                 if mqtt else
                 _item("channel-mqtt", INFO,
                       "MQTT: optional, for locating and control over the internet",
                       "channel-mqtt"))
    return items


def summary(items):
    """One line for the whole list, or '' while something is missing."""
    states = {i["id"]: i["state"] for i in items}
    if WARN in states.values():
        return ""
    if states.get("sms") == OK:
        return "Radar is ready – your phone can be found via SMS."
    return "Radar is ready – your phone can be found over the internet."


_SMS_EFFECT = {
    "GPS": "replies with the position",
    "RING": "rings for 60 seconds",
    "LOCK": "locks the screen",
    "CAMERA": "takes a photo and uploads it",
    "DELETE": "wipes all user data",
}


def emergency_card():
    """{phone, ways: [{channel, title, lines: [{text, label}]}]}. The PIN itself
    is never part of it."""
    ways = []
    if settings.get_bool(settings.SMS_REMOTE_ENABLED):
        placeholder = "<PIN>" if auth.status()["pin_set"] else "<CODE>"
        lines = [{"text": "%s %s" % (cmd, placeholder), "label": _SMS_EFFECT[cmd]}
                 for cmd in features.enabled_commands()]
        if lines:
            ways.append({"channel": "sms",
                         "title": "Send an SMS from any phone", "lines": lines})
    return {"phone": settings.get(settings.EMERGENCY_PHONE_NUMBER) or "",
            "ways": ways}
