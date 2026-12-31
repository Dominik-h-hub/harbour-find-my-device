#!/usr/bin/env python3
"""Send one Radar command over MQTT, for use from a home automation system.

    python3 radar_command.py RING
    python3 radar_command.py CAMERA front

Example, not part of the app. Needs paho-mqtt and a radar_command.ini next to
this file (see radar_command.ini.example). The device answers on
fmd/<device-id>/cmd/ack. DELETE is left out on purpose.
"""

import configparser
import hashlib
import hmac
import json
import os
import sys
import time

COMMANDS = ("RING", "STOP_RING", "LOCK", "GPS", "CAMERA")


def make_command_token(pin, cmd, arg="", when=None):
    """Same as qml/utilities/fmd/tokens.py: valid for about 30 seconds, so
    create it right before sending and never store it."""
    bucket = int((time.time() if when is None else when) // 30)
    message = "{}:{}:{}".format(cmd.upper(), arg.lower(), bucket)
    return hmac.new(pin.encode(), message.encode(),
                    hashlib.sha256).hexdigest()[:16]


def make_payload(pin, cmd, arg=""):
    payload = {"cmd": cmd, "token": make_command_token(pin, cmd, arg)}
    if arg:
        payload["arg"] = arg
    return json.dumps(payload)


def main(argv):
    cmd = argv[0].upper() if argv else ""
    arg = argv[1].lower() if len(argv) > 1 else ""
    if cmd == "CAMERA":
        arg = arg or "back"
    if (cmd not in COMMANDS or len(argv) > 2
            or arg not in (("front", "back") if cmd == "CAMERA" else ("",))):
        sys.exit("usage: radar_command.py {} | CAMERA front|back".format(
            " | ".join(COMMANDS[:-1])))

    ini = configparser.ConfigParser(interpolation=None)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "radar_command.ini")
    if not ini.read(path, encoding="utf-8"):
        sys.exit("missing " + path)
    radar = ini["radar"]

    import paho.mqtt.publish
    paho.mqtt.publish.single(
        "fmd/{}/cmd".format(radar["device_id"]),
        make_payload(radar["pin"], cmd, arg), qos=1,
        hostname=radar["host"], port=radar.getint("port", 8883),
        auth={"username": radar["username"], "password": radar["password"]},
        tls={} if radar.getboolean("tls", True) else None)


if __name__ == "__main__":
    main(sys.argv[1:])
