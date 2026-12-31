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


# --- internet channels ------------------------------------------------------
# One function per channel: {"item", "on", "commands"}. The id and target of the
# item are "channel-<name>"; "commands" is False for a channel that only sends
# the position. A new channel is added to INTERNET_CHANNELS, the rest of the
# checklist and the summary follow from that.
def _channel_mqtt():
    on = settings.get_bool(settings.MQTT_ENABLED)
    if not on:
        state, label = INFO, "Internet connection (MQTT) is off"
    elif settings.get(settings.MQTT_SERVER):
        state, label = OK, "Internet connection (MQTT) is set up"
    else:
        state, label = WARN, "Internet connection (MQTT): no server entered"
    return {"item": _item("channel-mqtt", state, label, "channel-mqtt"),
            "on": on, "commands": True}


INTERNET_CHANNELS = (_channel_mqtt,)


def checklist(service_installed, service_update=False):
    """[{id, state, label, target}] -- 'warn' entries still need attention.

    SMS and every internet channel are equal ways to find the phone. One of them
    is enough: a way that is off is only listed as INFO, and its details are left
    out. A way that is on but cannot work is a WARN.
    """
    codes = auth.status()
    remote_pin = (devices.get_own() or {}).get("pin") or ""
    commands = features.enabled_commands()
    sms_on = settings.get_bool(settings.SMS_REMOTE_ENABLED)
    channels = [channel() for channel in INTERNET_CHANNELS]
    internet_on = any(c["on"] for c in channels)
    internet_commands = any(c["on"] and c["commands"] for c in channels)
    # Reports the position by itself, needs neither a PIN nor a command.
    reporting = internet_on and settings.get_bool(settings.BACKGROUND_ENABLED)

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

    if not sms_on and not internet_on:
        items.append(_item("way", WARN,
                           "Turn on SMS or the internet connection, one is enough",
                           "status"))

    if sms_on or not internet_on or (internet_commands and not reporting):
        items.append(_item("commands", OK, "At least one command is allowed",
                           "commands")
                     if commands else
                     _item("commands", WARN, "No command is allowed", "commands"))

    if sms_on:
        items.append(_item("sms", OK, "Remote control via SMS is on", "sms"))
        items.append(_item("code", OK, "Code for SMS commands set up", "sms-pin")
                     if auth.has_method(codes) else
                     _item("code", WARN,
                           "No code for SMS commands set up", "sms-pin"))
        if codes["pin_locked"]:
            items.append(_item("sms-pin-lock", WARN,
                               "SMS PIN is locked, unlock it", "sms-pin"))
    else:
        items.append(_item("sms", INFO, "Remote control via SMS is off", "sms"))

    items.extend(c["item"] for c in channels)
    if not internet_on:
        return items

    # Missing reports or a missing PIN are only a problem if the phone cannot be
    # found in any other way.
    items.append(_item("reporting", OK,
                       "Position is sent regularly over the internet", "background")
                 if reporting else
                 _item("reporting",
                       INFO if sms_on or internet_commands else WARN,
                       "Position is not sent regularly over the internet",
                       "background"))
    if not internet_commands:
        return items
    if not remote_pin:
        items.append(_item("remote-pin", INFO if sms_on or reporting else WARN,
                           "No remote PIN: commands over the internet are rejected",
                           "remote-pin"))
    elif len(remote_pin) < auth.PIN_MIN_LENGTH:
        items.append(_item("remote-pin", WARN,
                           "Remote PIN is shorter than 4 characters, change it",
                           "remote-pin"))
    else:
        items.append(_item("remote-pin", OK,
                           "Remote PIN for commands over the internet is set",
                           "remote-pin"))
    return items


def summary(items):
    """One line for the whole list, or '' while something is missing."""
    states = {i["id"]: i["state"] for i in items}
    if WARN in states.values():
        return ""
    sms = states.get("sms") == OK
    internet = OK in [s for i, s in states.items() if i.startswith("channel-")] \
        and OK in (states.get("reporting"), states.get("remote-pin"))
    if sms and internet:
        return "Radar is ready – your phone can be found via SMS and over the internet."
    if internet:
        return "Radar is ready – your phone can be found over the internet."
    return "Radar is ready – your phone can be found via SMS."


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
