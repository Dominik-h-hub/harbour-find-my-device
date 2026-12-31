# Radar in your home automation

These files are examples to start from, not ready-made integrations. They show the position, the battery level and the online state of a phone with Radar and let it ring.

| File | Purpose |
| --- | --- |
| `openhab/radar.things`, `radar.items`, `radar.rules` | openHAB (MQTT binding, JSONPATH and JINJA transformations) |
| `home-assistant/configuration.yaml` | Home Assistant (MQTT integration) |
| `radar_command.py` | Sends a command, called by both systems |
| `radar_command.ini.example` | Broker data, Device-Id and remote PIN for the script |

## Setup

1. On the phone, set up the [internet connection](../../USER-GUIDE.md#internet-connection) in Radar.
2. Copy the files for your system and replace the broker data and the Device-Id `IdqgCUotmY`.
3. To send commands as well, copy `radar_command.py`, copy `radar_command.ini.example` to `radar_command.ini` next to it, fill it in and restrict its access rights (`chmod 600`). The script needs `paho-mqtt` (`pip install paho-mqtt`).

Showing the position needs no PIN. Commands need a token that is computed from the remote PIN and the current time, so it cannot be written into the configuration as a fixed text. See [Command Authentication](../../TECHNICAL-INFOS.md#command-authentication-hmac-token).

The online state (`fmd/<device-id>/hc`) is only sent while the command service runs with MQTT, that is while at least one command is allowed on the phone.

Anyone who can read `radar_command.ini` can control the phone. `DELETE` is left out of the script on purpose.
