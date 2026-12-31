#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""daemon_cmd.py -- Remote command listener service (systemd USER service).

Listens on two channels and executes remote-control commands:

  * MQTT  -- subscribes fmd/<own>/cmd, verifies the command-bound HMAC token
             (secret = own PIN), executes, and replies on fmd/<own>/cmd/ack.
  * SMS   -- via ofono (sms_command_listener); SMS PIN, TOTP or backup code
             (fmd/auth.py), optionally limited to a sender whitelist.

Commands: RING, LOCK, GPS, CAMERA, DELETE. Each is gated by its feature toggle
in Settings; a disabled feature yields result "disabled". Every executed action
posts a local lock-screen notification (spec).

The daemon is never started/stopped from outside. It runs permanently and
steers itself from the shared SQLite DB (fmd/runtime.py):

  * If no remote feature is enabled it IDLES: all connections down, short poll
    timer, heartbeat state "idle".
  * When active, a watchdog timer keeps the heartbeat fresh and rebuilds the
    listeners when the UI bumped the settings generation counter.
  * It also forwards the UI's queued "enable system location" requests to the
    root priv service (the sandboxed UI must not touch the spool itself).

ExecStart: python3 /usr/share/harbour-find-my-device-daemon/daemon_cmd.py
"""

import logging
import logging.handlers
import os
import queue
import signal
import subprocess
import sys
import threading
import time

# Make sibling modules + the fmd package importable regardless of CWD.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fmd import (auth, devices, features, gpsstore, migrations, runtime, settings,
                 tokens)
import fixed_location
import notification_translations
import location_control
import mqtt_client
import notify
from notification_translations import _t

log = logging.getLogger("fmd.daemon.cmd")

# If ANY of these is on, the daemon listens (MQTT and/or SMS channel);
# otherwise it idles. Must match the UI's expectation (api.get_daemon_status).
_ACTIVE_KEYS = (
    settings.RING_ENABLED, settings.LOCK_ENABLED, settings.DELETE_ENABLED,
    settings.CAMERA_ENABLED, settings.SMS_REMOTE_ENABLED, settings.SMS_GPS_ENABLED,
)

IDLE_POLL_SECONDS = 15        # how often to re-check toggles while idle
# Photos whose WebDAV upload failed wait in photos/pending/. They are retried
# right away when the network comes back, otherwise at most this often (a
# server-side failure would just repeat).
UPLOAD_RETRY_SECONDS = 300
WATCHDOG_SECONDS = 5          # active-phase housekeeping timer

# How long each kind of MQTT defect may persist before the watchdog forces a
# reconnect. Not one number, because the defects differ in who else is trying
# to fix them:
#   * a dead network thread never recovers on its own -- act almost at once
#   * "disconnected" is exactly what paho's auto-reconnect exists for, and it
#     backs off up to 60s; stepping in early would only fight it, and while
#     the device is genuinely offline every attempt is a wasted radio wakeup
#   * an unconfirmed subscription has no owner at all: the SUBACK either
#     arrives within a second or two of the CONNACK or it never will. The
#     window still has to clear a slow TLS connect (CONNACK_TIMEOUT_S is 25s)
#     so a healthy but sluggish handover is not mistaken for a defect.
MQTT_REPAIR_GRACE_S = {
    "no client": 60,
    "network thread dead": 10,
    "disconnected": 300,
    "subscription unconfirmed": 45,
    # healthcheck_stale() already waited HEALTHCHECK_TIMEOUT_S before saying this,
    # so the watchdog only needs enough to see it on two consecutive ticks.
    # Worst case from a silently dead link to the reconnect: one beat interval
    # (60s) + the echo timeout (45s) + this = ~2 minutes.
    "healthcheck stale": 15,
}

# Version of the installed daemon package; written into every heartbeat so the
# UI can offer an update when the bundled RPM is newer.
VERSION_FILE = "/usr/share/harbour-find-my-device-daemon/VERSION"
DAEMON_VERSION = ""

# Set by SIGTERM/SIGINT; waits block on this event instead of polling a flag
# once per second. The GLib loop reference is kept so the signal can also quit
# a running active phase immediately.
_stop = threading.Event()
_running = {"loop": None}
_sms_failure_notified = threading.Event()


def _handle_signal(signum, _frame):
    log.info("signal %s received, shutting down", signum)
    _stop.set()
    loop = _running.get("loop")
    if loop is not None:
        loop.quit()


def _install_dbus_mainloop():
    """Make GLib the default D-Bus main loop before anything opens the bus.

    dbus.SystemBus() hands out one shared connection per process, and that
    connection keeps the main loop that was default when it was created.
    Whoever touches the bus first (fixed_location, _network_state, ...)
    would otherwise create it without one, and every later
    add_signal_receiver (SMS listener, ConnMan watcher) fails with "D-Bus
    connections must be attached to a main loop"."""
    try:
        from dbus.mainloop.glib import DBusGMainLoop
        DBusGMainLoop(set_as_default=True)
    except Exception as exc:
        log.warning("could not install the D-Bus main loop: %s", exc)


def _features_active():
    return any(settings.get_bool(k) for k in _ACTIVE_KEYS)


def _connman_manager():
    import dbus
    return dbus.Interface(dbus.SystemBus().get_object("net.connman", "/"),
                          "net.connman.Manager")


def _network_state():
    """ConnMan global state plus the connected service types, e.g.
    'online (wifi)'; best effort, for log lines only."""
    try:
        mgr = _connman_manager()
        state = str(mgr.GetProperties().get("State", "?"))
        active = [str(props.get("Type", "?"))
                  for _path, props in mgr.GetServices()
                  if str(props.get("State", "")) in ("ready", "online")]
        return "%s (%s)" % (state, ",".join(active) or "no active service")
    except Exception as exc:
        return "unknown (%s)" % exc


def _network_online():
    """False only when ConnMan positively reports no connectivity (idle /
    offline). If ConnMan cannot be asked, assume online so nothing is skipped
    that used to be attempted."""
    try:
        return str(_connman_manager().GetProperties().get("State", "")) \
            in ("ready", "online")
    except Exception:
        return True


def _fmt_accuracy(acc):
    try:
        return "+/-%d m" % round(float(acc))
    except (TypeError, ValueError):
        return _t("accuracy unknown")


def _shorten(text, limit=80):
    text = str(text or "unknown error")
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _mobile_data():
    """Context manager: mobile data on for the enclosed network action if the
    user opted in and it is off (see mobiledata_control); off again after."""
    import mobiledata_control
    return mobiledata_control.temporarily_enabled(
        settings.get_bool(settings.AUTO_ENABLE_MOBILE_DATA))


def _process_location_requests():
    """Forward a queued UI 'enable system location' wish to the priv service."""
    try:
        if runtime.consume_location_enable_request():
            log.info("processing UI location enable request")
            location_control.set_location_enabled(enable=True)
    except Exception:
        log.exception("location enable request failed")


def _process_publish_requests(submit=None):
    """Serve a queued UI 'publish my newest fix' wish (UI publish failed while
    offline). `submit` hands the job to the command worker while serving --
    the publish can take ~30s with mobile data and must not block the GLib
    loop; idle, it runs inline."""
    try:
        if not runtime.consume_location_publish_request():
            return
        log.info("processing UI location publish request")
        if submit is not None:
            submit()
        else:
            _publish_latest_own_fix()
    except Exception:
        log.exception("location publish request failed")


def _publish_latest_own_fix():
    """Publish the newest stored own fix with a one-shot client, mobile data
    on for it if opted in (see mobiledata_control)."""
    if not settings.get_bool(settings.MQTT_ENABLED):
        return
    server = settings.get(settings.MQTT_SERVER)
    if not server or not mqtt_client.paho_available():
        return
    if not settings.get_bool(settings.AUTO_ENABLE_MOBILE_DATA):
        # Only ever requested for this; without it the UI's own client
        # delivers the fix on its next reconnect.
        log.info("UI publish request ignored: mobile data auto-enable is off")
        return
    own_id = devices.own_device_id()
    last = gpsstore.get_latest(own_id)
    if last is None:
        log.info("UI publish request: no stored fix")
        return
    payload = {
        "device_id": own_id,
        "timestamp_utc": last["timestamp_utc"],
        "timestamp_local": last["timestamp_local"],
        "lat": last["latitude"], "lon": last["longitude"],
        "alt": last["altitude"], "speed": last["speed"],
        "accuracy": last["accuracy"], "battery": last["battery_level"],
    }
    tls = settings.get_bool(settings.MQTT_TLS)
    port = settings.get_int(settings.MQTT_PORT, 8883 if tls else 1883)
    # The mobile data lock also keeps this one-shot "pub" client apart from
    # the GPS daemon's, which uses the same client id.
    with _mobile_data() as md:
        ok = mqtt_client.publish_location_once(
            server, port, tls,
            settings.get(settings.MQTT_USERNAME),
            settings.get(settings.MQTT_PASSWORD),
            own_id, payload)
    log.info("UI fix from %s published via MQTT -> %s%s",
             last["timestamp_local"], "ok" if ok else "FAILED",
             " (%s)" % md.note if md.note else "")


# ===========================================================================
class CommandExecutor(object):
    """Executes commands and reports results. Shared by the MQTT and SMS paths."""

    def __init__(self, own_id=None):
        self._mqtt = None
        self._own_id = own_id
        # Why the last command failed; only for the ack log line (diagnostics).
        # Set and read on the command worker thread only.
        self._reason = None
        # Pending photo uploads: earliest time for the next automatic retry,
        # and whether a retry job is already queued or running.
        self.upload_retry_at = 0.0
        self.upload_job_queued = False

    def set_mqtt(self, client):
        self._mqtt = client

    # -- helpers --
    def own_id(self):
        if self._own_id is None:
            self._own_id = devices.own_device_id()
        return self._own_id

    def own_pin(self):
        own = devices.get_own()
        return own.get("pin") if own else None

    def feature_enabled(self, cmd):
        return features.enabled(cmd)

    def publish_ack(self, cmd, result):
        """Publish {cmd, result} on fmd/<own>/cmd/ack (also for local/SMS actions).

        Verified publish (waits for the PUBACK, self-repairs a dead
        connection) -- must only run on the command worker thread, never on
        the paho network thread or the GLib main loop. No
        is_really_connected() pre-check: a stale flag would silently drop
        acks, while publish_ack() repairs the connection itself."""
        if self._mqtt is not None:
            # Offline (ConnMan idle/offline) the verified publish would only
            # spend up to ~40s reconnecting to nowhere and hold up every
            # command queued behind it -- fire and forget instead.
            online = _network_online()
            if not online:
                log.info("ack %s: network offline, sending without delivery "
                         "check", cmd)
            self._mqtt.publish_ack(self.own_id(), {"cmd": cmd, "result": result},
                                   wait=online)
        reason, self._reason = self._reason, None
        if reason and result != "ok":
            log.info("ack: %s -> %s (%s)", cmd, result, reason)
        else:
            log.info("ack: %s -> %s", cmd, result)

    # -- dispatch --
    def execute(self, cmd, arg, channel, sender=None, modem=None):
        """Run one command. Returns 'ok' | 'disabled' | 'error'. Notifies owner.
        `modem`: ofono path an SMS command came in on, the reply uses it too."""
        cmd = (cmd or "").upper()
        self._reason = None
        if not self.feature_enabled(cmd):
            log.warning("command %s disabled in settings", cmd)
            return "disabled"
        try:
            if cmd == "RING":
                return self._do_ring()
            if cmd == "STOP_RING":
                return self._do_stop_ring()
            if cmd == "LOCK":
                return self._do_lock()
            if cmd == "GPS":
                return self._do_gps(channel, sender, modem)
            if cmd == "CAMERA":
                return self._do_camera(arg)
            if cmd == "DELETE":
                return self._do_delete()
            log.warning("unknown command %s", cmd)
            return "error"
        except Exception:
            log.exception("command %s failed", cmd)
            return "error"

    # -- individual commands --
    def _do_ring(self):
        import ring_control
        ok = ring_control.ring()
        notify.notify_event("ring", "RING activated remotely")
        return "ok" if ok else "error"

    def _do_stop_ring(self):
        import ring_control
        ring_control.stop_current()
        notify.notify_event("stop-ring", "RING stopped remotely")
        return "ok"

    def _do_lock(self):
        import lock_control
        result = lock_control.lock()
        if result:
            notify.notify_event("lock", "Device locked remotely ({method})",
                                {"method": result})
        else:
            notify.notify_event("lock", "Device could not be locked remotely")
        return "ok" if result else "error"

    def _do_gps(self, channel, sender, modem=None):
        """One-off fix: store + publish to own topic; reply by SMS on SMS trigger."""
        own_id = self.own_id()
        fix_dt = None
        lat = lon = None
        fix = None
        battery = None
        loc_note = None
        # Connected to the configured WiFi: push the fixed coordinates, no
        # GPS query and no location auto-enable.
        fixed = fixed_location.get()
        # Same rule as the GPS daemon (daemon_gps.tick): turn the system
        # location on only if it is off AND the user opted in; with location
        # off and no opt-in, skip the fix (it would just time out after 90s)
        # and fall back to the last DB position below.
        try_fix = fixed is None
        # On in a network-only mode counts as off for auto-enable: without a
        # connection it gives no fix (see location_control.needs_enable).
        why = location_control.needs_enable() if fixed is None else None
        if fixed is not None:
            log.info("GPS command: connected to configured WiFi; sending "
                     "fixed coordinates instead of a GPS fix")
        elif why is not None:
            if settings.get_bool(settings.AUTO_ENABLE_LOCATION):
                log.info("GPS command: location %s; auto-enabling "
                         "location services", why)
                location_control.set_location_enabled(enable=True)
                # The priv service applies it asynchronously.
                enabled = location_control.wait_until_enabled()
                log.info("GPS command: location enabled=%s", enabled)
                time.sleep(3)   # allow the provider to start before the fix
                loc_note = (_t("Location services were off, enabled automatically")
                            if why == "off" else
                            _t("GPS positioning was off, enabled automatically"))
            elif why == "off":
                log.info("GPS command: location disabled and auto-enable off; "
                         "skipping fix")
                loc_note = _t("Location services are off "
                              "(auto-enable not allowed in Settings)")
                try_fix = False
        try:
            import gps_reader
            if try_fix:
                # should_abort: don't block shutdown for up to 90s, or systemd's
                # stop timeout SIGKILLs the daemon and leaves the unit "failed".
                fix = gps_reader.get_fix(timeout=90, should_abort=_stop.is_set)
            battery = gps_reader.read_battery_level()
        except Exception as exc:
            log.warning("gps_reader unavailable: %s", exc)

        payload = None
        if fixed is not None:
            import gps_reader
            lat, lon = fixed
            now = time.time()
            ts_utc, fix_dt = gps_reader.iso_utc(now), gps_reader.iso_local(now)
            gpsstore.store_fix(own_id, ts_utc, fix_dt, lat, lon,
                               speed=fixed_location.SPEED,
                               accuracy=fixed_location.ACCURACY_M,
                               battery=battery)
            payload = {
                "device_id": own_id,
                "timestamp_utc": ts_utc,
                "timestamp_local": fix_dt,
                "lat": lat, "lon": lon, "alt": None,
                "speed": fixed_location.SPEED,
                "accuracy": fixed_location.ACCURACY_M,
                "battery": battery, "source": "wifi",
            }
            lines = [_t("Connected to configured WiFi, sent fixed coordinates")]
        elif fix and fix.success:
            lat, lon, fix_dt = fix.lat, fix.lon, fix.timestamp_local
            gpsstore.store_fix(own_id, fix.timestamp_utc, fix.timestamp_local,
                               fix.lat, fix.lon, fix.alt, fix.speed,
                               fix.accuracy_h, battery)
            payload = {
                "device_id": own_id,
                "timestamp_utc": fix.timestamp_utc,
                "timestamp_local": fix.timestamp_local,
                "lat": fix.lat, "lon": fix.lon, "alt": fix.alt,
                "speed": fix.speed, "accuracy": fix.accuracy_h,
                "battery": battery, "source": "live",
            }
            lines = [_t("Current fix {time} ({accuracy})",
                        time=fix.timestamp_local,
                        accuracy=_fmt_accuracy(fix.accuracy_h))]
        else:
            # Fall back to the last DB position, on every channel. It keeps its
            # original timestamp, so the receiver can tell it is not fresh.
            last = gpsstore.get_latest(own_id)
            if last:
                lat, lon = last["latitude"], last["longitude"]
                payload = {
                    "device_id": own_id,
                    "timestamp_utc": last["timestamp_utc"],
                    "timestamp_local": last["timestamp_local"],
                    "lat": lat, "lon": lon, "alt": last["altitude"],
                    "speed": last["speed"], "accuracy": last["accuracy"],
                    "battery": last["battery_level"], "source": "db",
                }
                log.info("no current fix; using last fix from DB (%s)",
                         last["timestamp_local"])
                lines = [_t("No current fix, last fix from DB ({time})",
                            time=last["timestamp_local"])]
            else:
                log.warning("no current fix and no stored position")
                lines = [_t("No current fix and no stored position, nothing sent")]

        if loc_note:
            lines.append(loc_note)
        if payload is not None and settings.get_bool(settings.MQTT_ENABLED):
            with _mobile_data() as md:
                published = self._publish_location(own_id, payload)
            lines.append(_t("Sent via MQTT") if published
                         else _t("MQTT publish failed"))
            if md.note:
                lines.append(_t(md.note))
        if channel == "sms" and sender:
            self._reply_gps_sms(sender, lat, lon, fix_dt,
                                None if fix_dt else self._db_time(own_id),
                                modem, lines)
        else:
            self._notify_gps(lines)
        return "ok" if (lat is not None) else "error"

    def _do_camera(self, arg):
        which = arg if arg in ("front", "back") else "back"
        url = (settings.get(settings.WEBDAV_URL) or "").strip()
        user = settings.get(settings.WEBDAV_USERNAME)
        password = settings.get(settings.WEBDAV_PASSWORD)
        # Presence only -- never log the values.
        log.info("camera: arg=%r -> camera=%s; webdav url set=%s user set=%s "
                 "password set=%s", arg, which, bool(url), bool(user),
                 bool(password))
        if not (url and user):
            log.warning("camera: WebDAV credentials not set")
            self._reason = "webdav credentials not set"
            notify.notify_event(
                "camera", "Photo ({camera} camera) requested remotely",
                {"camera": which},
                extra_lines=[_t("Not taken: WebDAV upload is not configured")])
            return "error"
        import camera_capture
        from fmd import paths
        own_id = self.own_id()
        fname = camera_capture.build_filename(own_id, which)
        out_path = os.path.join(paths.photos_dir(), fname)
        res = camera_capture.capture_to_file(which, out_path)
        if not res.success:
            log.error("camera capture failed: %s", res.error)
            self._reason = "capture: %s" % res.error
            notify.notify_event(
                "camera", "Photo ({camera} camera) requested remotely",
                {"camera": which},
                extra_lines=[_t("Capture failed: {error}",
                                error=_shorten(res.error))])
            return "error"
        dav_url = url.rstrip("/") + "/" + fname
        with _mobile_data() as md:
            log.info("camera: network before upload: %s", _network_state())
            uploaded = camera_capture.upload_webdav(out_path, dav_url, user,
                                                    password)
            # Judged while a temporarily enabled connection is still up.
            online = uploaded or _network_online()
            net_state = _network_state()
        data_note = [_t(md.note)] if md.note else []
        if uploaded:
            notify.notify_event(
                "camera", "Photo ({camera} camera) captured remotely",
                {"camera": which}, extra_lines=[_t("Uploaded")] + data_note)
            return "ok"
        self._reason = "upload failed (network: %s)" % net_state
        pending = self._park_for_retry(out_path)
        lines = [_t("Upload failed (server error); stored on the device") if online
                 else _t("Upload failed (no network); stored on the device")]
        if pending:
            lines.append(_t("The upload will be retried automatically"))
        notify.notify_event(
            "camera", "Photo ({camera} camera) captured remotely",
            {"camera": which}, extra_lines=lines + data_note)
        return "error"

    # -- pending photo uploads --
    @staticmethod
    def _pending_dir():
        from fmd import paths
        return os.path.join(paths.photos_dir(), "pending")

    def _park_for_retry(self, path):
        """Move a photo whose upload failed to photos/pending/. True on success."""
        pending_dir = self._pending_dir()
        try:
            os.makedirs(pending_dir, exist_ok=True)
            target = os.path.join(pending_dir, os.path.basename(path))
            os.rename(path, target)
        except OSError as exc:
            log.error("camera: could not queue %s for upload retry: %s", path, exc)
            return False
        self.upload_retry_at = time.time() + UPLOAD_RETRY_SECONDS
        log.info("camera: upload failed, photo queued for retry at %s", target)
        return True

    def pending_uploads(self):
        try:
            return sorted(f for f in os.listdir(self._pending_dir())
                          if f.endswith(".jpg"))
        except OSError:
            return []

    def retry_uploads(self):
        """Upload the photos in photos/pending/ (command worker thread).
        The flag stays set until the job is done: cleared earlier, the 5s
        watchdog would queue another retry during a slow upload, and after a
        failure that job would run at once, bypassing UPLOAD_RETRY_SECONDS."""
        try:
            self._retry_uploads()
        finally:
            self.upload_job_queued = False

    def _retry_uploads(self):
        """Stops at the first failure: the next one would almost surely fail too."""
        files = self.pending_uploads()
        if not files:
            return
        url = (settings.get(settings.WEBDAV_URL) or "").strip()
        user = settings.get(settings.WEBDAV_USERNAME)
        password = settings.get(settings.WEBDAV_PASSWORD)
        if not (url and user):
            log.warning("camera: %d pending upload(s), but WebDAV is not "
                        "configured", len(files))
            self.upload_retry_at = time.time() + UPLOAD_RETRY_SECONDS
            return
        # Same temporary connection (and cross-daemon lock) as the first upload.
        with _mobile_data() as md:
            self._upload_pending(files, url, user, password)
        if md.note:
            log.info("camera: pending uploads: %s", md.note)

    def _upload_pending(self, files, url, user, password):
        import camera_capture
        from fmd import paths
        log.info("camera: retrying %d pending upload(s), network %s",
                 len(files), _network_state())
        for fname in files:
            src = os.path.join(self._pending_dir(), fname)
            if not camera_capture.upload_webdav(
                    src, url.rstrip("/") + "/" + fname, user, password):
                self.upload_retry_at = time.time() + UPLOAD_RETRY_SECONDS
                log.warning("camera: pending upload of %s failed again; next "
                            "attempt in %ds or when the network comes back",
                            fname, UPLOAD_RETRY_SECONDS)
                return
            try:
                # Keep the local copy where successful uploads live.
                os.rename(src, os.path.join(paths.photos_dir(), fname))
            except OSError as exc:
                log.error("camera: uploaded %s but could not move it out of "
                          "pending (%s); removing it", fname, exc)
                try:
                    os.remove(src)
                except OSError:
                    pass
            log.info("camera: pending upload of %s done", fname)
            notify.notify_event("camera-upload", "Photo {file} uploaded (delayed)",
                                {"file": fname})

    def _do_delete(self):
        """Wipe user data, then reboot via the root priv service (queued request)."""
        notify.notify_event("delete", "REMOTE WIPE started")
        log.warning("DELETE: wiping user data now")
        home = os.path.realpath(os.path.expanduser("~"))
        if not home.startswith("/home/"):
            log.error("DELETE aborted: unexpected home directory %r", home)
            return "error"
        try:
            subprocess.call(["find", home, "-mindepth", "1", "-delete"])
        except Exception as exc:
            log.error("wipe command error: %s", exc)
        log.warning("DELETE: requesting reboot via priv service")
        try:
            import priv_client
            priv_client.reboot()
        except Exception as exc:
            log.error("reboot request failed: %s", exc)
        return "ok"

    # -- gps helpers --
    def _publish_location(self, own_id, payload):
        """Publish a location payload; True if the broker confirmed it."""
        # No is_really_connected() pre-check: publish_location() repairs a
        # dead/stale connection itself; gating on the wrapper flag dropped
        # the fix whenever the flag had gone stale.
        if self._mqtt is None:
            log.warning("MQTT client not running; GPS fix not published")
            return False
        ok = bool(self._mqtt.publish_location(own_id, payload))
        log.info("location (%s fix) published via MQTT -> %s",
                 payload.get("source"), "ok" if ok else "FAILED")
        return ok

    @staticmethod
    def _notify_gps(lines, **kwargs):
        return notify.notify_event("gps", "GPS location requested remotely",
                                   extra_lines=lines, **kwargs)

    def _reply_gps_sms(self, sender, lat, lon, fix_dt, db_time, modem, lines):
        """Send the GPS reply SMS and post the notification with `lines`.

        Sent SMS do not show in the Messages history (raw ofono bypasses
        commhistory), so the notification records the reply. It is posted right
        away and updated once the outcome is known: waiting for that here would
        hold up the next command for up to a minute."""
        failed = _t("SMS reply to {sender} failed", sender=sender)
        if lat is None or lon is None:
            log.warning("no coordinates available for GPS SMS reply")
            self._notify_gps(lines + [failed])
            return
        nid = self._notify_gps(
            lines + [_t("SMS reply to {sender} is being sent", sender=sender)])

        def on_result(sent):
            if sent:
                line = _t("Reply sent by SMS to {sender}", sender=sender)
            elif sent is None:
                line = _t("SMS reply to {sender}: sending not confirmed",
                          sender=sender)
            else:
                line = failed
            self._notify_gps(lines + [line], replaces_id=nid, quiet=bool(sent))

        import sms_sender
        res = sms_sender.send_gps_sms(sender, lat, lon, fix_datetime=fix_dt,
                                      db_timestamp_local=db_time, modem=modem,
                                      on_result=on_result)
        if not res.success:
            on_result(False)

    @staticmethod
    def _db_time(own_id):
        last = gpsstore.get_latest(own_id)
        return last["timestamp_local"] if last else None


# ===========================================================================
class _CommandWorker(object):
    """Executes queued commands on one dedicated thread, in arrival order.

    Both command channels deliver on threads that must not block: MQTT
    commands arrive on the paho network thread (a verified publish_ack there
    waits for a PUBACK that exact thread would have to process -> guaranteed
    5s timeout + forced reconnect per command), SMS commands on the GLib main
    loop (a GPS fix can block up to 90s, stalling watchdog, heartbeat and
    D-Bus signal delivery). The callbacks therefore only enqueue; execution
    and the verified ack publish happen here. The queue is unbounded --
    command rate is human-scale."""

    _SHUTDOWN = object()

    def __init__(self, executor):
        self._executor = executor
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="fmd-cmd-worker")
        self._thread.start()

    def submit(self, cmd, arg, channel, sender=None, modem=None):
        """Queue one command: execute, then publish the ack."""
        self._queue.put(("execute", cmd, arg, channel, (sender, modem)))

    def submit_ack(self, cmd, result):
        """Queue a bare ack without executing (e.g. auth_failed)."""
        self._queue.put(("ack", cmd, result, None, None))

    def submit_uploads(self):
        """Queue a retry of the pending photo uploads (runs between commands,
        so an upload never races a capture writing into the same directory)."""
        self._queue.put(("uploads", None, None, None, None))

    def submit_publish(self):
        """Queue publishing the newest own fix on behalf of the UI."""
        self._queue.put(("publish", None, None, None, None))

    def stop(self, timeout=5):
        """Signal shutdown and wait briefly. A worker stuck in a long job is
        abandoned (daemon thread); it drains the queue up to the sentinel and
        exits on its own. The phase teardown nulls the executor's MQTT client
        and close()s it, so late jobs only log their ack."""
        self._queue.put(self._SHUTDOWN)
        self._thread.join(timeout)
        if self._thread.is_alive():
            log.warning("command worker still busy; abandoned")

    def _run(self):
        while True:
            job = self._queue.get()
            if job is self._SHUTDOWN:
                return
            kind, cmd, a, b, origin = job
            try:
                if kind == "ack":
                    self._executor.publish_ack(cmd, a)
                elif kind == "uploads":
                    self._executor.retry_uploads()
                elif kind == "publish":
                    _publish_latest_own_fix()
                else:
                    sender, modem = origin
                    result = self._executor.execute(cmd, a, channel=b,
                                                    sender=sender, modem=modem)
                    self._executor.publish_ack(cmd, result)
            except Exception:
                log.exception("command worker job failed (%s %s)", kind, cmd)


# ===========================================================================
class _ConnmanWatcher(object):
    """Force a cmd-client reconnect when ConnMan's connectivity state changes.

    The cmd daemon is the only process with a real standing connection and no
    natural wakeup point; without this it notices a WLAN<->mobile handover
    only via SO_KEEPALIVE (up to ~90s idle + probe time) -- too slow for a
    command listener someone is sending RING to. Purely event-driven, zero
    extra wakeups. Best effort: if ConnMan is unreachable (emulator), the
    keepalive path still covers detection. Note the ConnMan D-Bus API is
    upstream-stable but not a guaranteed app API -- it must never be the only
    detection mechanism.
    """

    # A handover walks the state machine (idle -> ready -> online) and the steps
    # can be ~10s apart, so a leading-edge debounce reconnected on the FIRST,
    # least useful state and then either suppressed or duplicated the reconnect
    # for the final one. Coalesce on the trailing edge instead: wait for the
    # state to settle, then do exactly one reconnect, on the state that lasts.
    SETTLE_S = 5
    # States worth reconnecting for. "idle"/"offline" mean there is no network
    # to connect to; reconnecting there only burns a TLS handshake.
    ACTIONABLE_STATES = ("ready", "online")

    def __init__(self, get_client):
        self._get_client = get_client
        self._match = None
        self._lock = threading.Lock()
        self._timer = None
        self._state = None

    def start(self):
        try:
            import dbus
            from dbus.mainloop.glib import DBusGMainLoop
            DBusGMainLoop(set_as_default=True)  # idempotent; ofono listener needs it too
            bus = dbus.SystemBus()
            self._match = bus.add_signal_receiver(
                self._on_property_changed,
                dbus_interface="net.connman.Manager",
                signal_name="PropertyChanged",
                bus_name="net.connman",
                path="/")
            log.info("ConnMan state watcher active")
        except Exception as exc:
            log.info("ConnMan watcher unavailable (%s); relying on TCP keepalive",
                     exc)

    def stop(self):
        try:
            if self._match is not None:
                self._match.remove()
                self._match = None
        except Exception:
            pass
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def _on_property_changed(self, name, value):
        try:
            if str(name) != "State":
                return
            state = str(value)
            if state not in self.ACTIONABLE_STATES:
                log.info("ConnMan state -> %s; no reconnect (no connectivity)",
                         state)
                return
            with self._lock:
                self._state = state
                if self._timer is not None:
                    self._timer.cancel()
                # Fires off the GLib main thread, which is what we want anyway:
                # force_reconnect can block ~2s tearing down the old network
                # thread and must not stall D-Bus signal delivery.
                self._timer = threading.Timer(self.SETTLE_S, self._reconnect)
                self._timer.daemon = True
                self._timer.start()
        except Exception:
            log.exception("ConnMan state handler failed")

    def _reconnect(self):
        with self._lock:
            state = self._state
            self._timer = None
        client = self._get_client()
        if client is None or _stop.is_set():
            return
        # A ConnMan state signal is not by itself evidence that our socket is
        # stranded: one handover walks the state machine several times, and
        # ConnMan reports "online" again for changes that never touched the
        # route we use. Reconnecting anyway is not free -- it costs a full TLS
        # handshake, kills the old network thread mid-syscall (which paho logs
        # as an EBADF traceback) and leaves the daemon without a confirmed
        # subscription until the next SUBACK lands. A field log showed four
        # such reconnects in eight minutes, every one on a healthy connection.
        # So act only when something actually changed: the channel is
        # defective, or the kernel would now route it via a different source
        # address.
        ip = client.local_ip()
        preferred = self._preferred_ip(client)
        defect = client.health_defect()
        # The comparison has to be live socket vs. *fresh route lookup*, never
        # socket vs. remembered socket address: a stranded socket keeps its old
        # source address until the kernel tears it down, so remembering the
        # previous value would report "unchanged" in exactly the case that
        # needs the reconnect. preferred_src_ip() asks the routing table what
        # the kernel would pick now -- that is what actually moves on handover.
        if defect is None and ip is not None and preferred == ip:
            log.info("ConnMan state settled at %s; connection healthy on %s, "
                     "no reconnect", state, ip)
            return
        # Anything inconclusive (no socket yet, DNS/route lookup failed) falls
        # through to the reconnect on purpose: the suppression above is only an
        # optimisation, and a cmd daemon that misses a RING is worse than one
        # extra TLS handshake.
        log.info("ConnMan state settled at %s (defect=%s, socket ip %s, "
                 "preferred ip %s); forcing cmd mqtt reconnect",
                 state, defect, ip, preferred)
        client.force_reconnect()

    @staticmethod
    def _preferred_ip(client):
        """Source address the kernel would use for the broker now, or None.

        None means "could not determine" (no broker configured, DNS failure,
        no route) and must never be read as "unchanged"."""
        try:
            import net_watch
        except ImportError:
            log.debug("net_watch unavailable; cannot compare routes")
            return None
        server = getattr(client, "server", None)
        if not server:
            return None
        try:
            return net_watch.preferred_src_ip(server, getattr(client, "port", 0))
        except Exception:
            log.exception("preferred source address lookup failed")
            return None


def _notify_auth_result(channel, cmd, sender, result):
    """Tell the owner how the code check of a command ended."""
    params = {"cmd": cmd, "sender": sender, "channel": channel}
    if result.ok:
        # DELETE wipes the phone right away, nobody could act on a hint.
        if result.method == auth.METHOD_SMS_PIN and cmd != "DELETE":
            notify.notify_event(
                "pin-used", "{cmd} requested by {sender} via {channel} PIN – "
                "change your PIN now?", params, open_target="sms-pin")
        return
    if result.reason == auth.REASON_DISABLED:
        return   # no code was checked
    if result.just_locked:
        notify.notify_event(
            "pin-locked", "SMS PIN locked after {count} wrong attempts. "
            "Unlock it in Radar.",
            {"count": auth.SMS_PIN_MAX_FAILURES}, open_target="sms-pin",
            replaces_key="pin-locked")
    if result.reason == auth.REASON_LOCKED:
        notify.notify_rejected(
            channel, "Rejected {cmd} from {sender} (PIN locked)", params)
    else:
        notify.notify_rejected(
            channel, "Rejected {cmd} from {sender} (wrong code)", params)


def _run_active_phase(own_id, generation):
    """Bring up MQTT + SMS listeners and serve until settings change or shutdown.

    Returns when the GLib loop quits: either we are stopping (signal), or the
    watchdog saw a new settings generation / all features turned off and wants
    the caller to rebuild or idle.

    `generation` is the settings generation the caller read *before* the
    settings below, echoed into the heartbeats so the UI can tell an applied
    save from one the daemon has not seen yet.
    """
    # Beat before the listeners come up: the MQTT connect below can block for
    # ~30s (two CONNACK waits), and a heartbeat older than HEARTBEAT_FRESH_S
    # makes the UI report the daemon as stopped.
    runtime.write_heartbeat("cmd", "active", DAEMON_VERSION, generation)
    notification_translations.load()   # follows a changed system language with the next settings save

    executor = CommandExecutor(own_id=own_id)
    worker = _CommandWorker(executor)

    # --- MQTT command channel ---------------------------------------------
    def on_mqtt_command(device_id, payload):
        # Runs on the paho network thread: verify + enqueue only. Executing
        # or publishing the ack here would block the thread that has to
        # process the broker traffic (see _CommandWorker).
        # Anyone can publish here, so coerce before use: a numeric "cmd" or
        # "arg" would raise inside the network thread (tokens._hmac_message
        # calls .lower() on arg), and an exception on this thread used to take
        # the whole MQTT connection down with it.
        cmd = str(payload.get("cmd") or "").upper()
        arg = payload.get("arg")
        if arg is not None and not isinstance(arg, str):
            arg = str(arg)
        token = payload.get("token")
        pin = executor.own_pin()
        if not tokens.verify_command_token(pin, cmd, arg, token):
            log.warning("MQTT command %s: token verification FAILED", cmd)
            worker.submit_ack(cmd, "auth_failed")
            notify.notify_rejected("MQTT", "Rejected {cmd} (wrong PIN)",
                                   {"cmd": cmd})
            return
        log.info("MQTT command %s authorized -> queued", cmd)
        worker.submit(cmd, arg, channel="mqtt")

    mqtt = None
    if settings.get_bool(settings.MQTT_ENABLED) and mqtt_client.paho_available() \
            and settings.get(settings.MQTT_SERVER):
        tls = settings.get_bool(settings.MQTT_TLS)
        port = settings.get_int(settings.MQTT_PORT, 8883 if tls else 1883)
        mqtt = mqtt_client.FmdMqttClient(
            settings.get(settings.MQTT_SERVER), port, tls,
            settings.get(settings.MQTT_USERNAME),
            settings.get(settings.MQTT_PASSWORD),
            mqtt_client.client_id(own_id, mqtt_client.ROLE_CMD),
            on_command=on_mqtt_command)
        mqtt.connect()
        # Unconditionally, not gated on connect(): _add_sub just records the
        # topic while the connection is still coming up, and _handle_connect
        # sends it on every CONNACK. Gating meant a single failed dispatch
        # left the wish list empty for good -- every later reconnect then
        # built a perfectly healthy connection subscribed to nothing.
        mqtt.subscribe_commands(own_id)
        # Round-trip probe on fmd/<own>/hc. This is what notices that the
        # broker has stopped delivering to us -- neither the socket nor paho
        # nor the SUBACK can tell us that (see mqtt_client.HEALTHCHECK_*).
        mqtt.start_healthcheck(own_id)
        executor.set_mqtt(mqtt)
    else:
        log.info("MQTT command channel not started (disabled or unconfigured)")

    # --- SMS command channel ----------------------------------------------
    def sms_authorize(cmd, arg, code, sender):
        result = auth.authorize("sms", cmd, code, sender)
        _notify_auth_result("SMS", (cmd or "").upper(), sender, result)
        return result.ok

    def sms_on_command(cmd, arg, sender, modem):
        # Runs on the GLib main loop (D-Bus signal): enqueue only, a GPS fix
        # would otherwise stall watchdog/heartbeat for up to 90s.
        log.info("SMS command %s from %s -> queued", cmd, sender)
        worker.submit((cmd or "").upper(), arg, channel="sms", sender=sender,
                      modem=modem)

    sms_listener = None
    try:
        from sms_command_listener import SmsCommandListener
        whitelist = None   # any sender
        if settings.get_bool(settings.SMS_WHITELIST_ENABLED):
            whitelist = [s.strip() for s in
                         (settings.get(settings.SMS_WHITELIST) or "").splitlines()
                         if s.strip()]
        sms_listener = SmsCommandListener(whitelist, sms_authorize, sms_on_command)
        sms_listener.start()
    except Exception as exc:
        # None, so "serving (..., SMS off)" below tells the truth.
        sms_listener = None
        log.warning("SMS channel not started: %s", exc)
        if settings.get_bool(settings.SMS_REMOTE_ENABLED) \
                and not _sms_failure_notified.is_set():
            # Once per process: listeners are rebuilt on every settings save.
            _sms_failure_notified.set()
            notify.notify_event("sms-channel",
                                "SMS remote control is not working ({error})",
                                {"error": exc}, open_target="status")

    # --- network handover watcher (event-driven, no polling) --------------
    connman_watcher = _ConnmanWatcher(lambda: mqtt)
    if mqtt is not None:
        connman_watcher.start()

    # --- GLib main loop (D-Bus signal delivery) ---------------------------
    from gi.repository import GLib
    loop = GLib.MainLoop()
    _running["loop"] = loop

    state = {"last_beat": 0.0, "defect": None, "defect_since": 0.0,
             "repair": None, "repairs": 0}

    def check_mqtt(now):
        """Repair an MQTT channel that looks alive but no longer receives.

        Nothing else would. paho leaves its state at "connected" after its
        network thread dies, and a broker session that has lost the
        subscription is invisible from the client side: socket ESTABLISHED, no
        error, no traffic, is_connected() green -- the daemon simply stops
        hearing commands. With KEEPALIVE_S at 900s the reconnect that would
        repair it by accident is up to 22 minutes away, and every command sent
        in the meantime is silently dropped by the broker.
        """
        if mqtt is None:
            return
        repair = state["repair"]
        if repair is not None and repair.is_alive():
            return  # a reconnect is already running; let it finish
        defect = mqtt.health_defect()
        if defect is None:
            state["defect"] = None
            state["repairs"] = 0
            return
        if state["defect"] != defect:
            # First sighting of this defect: start its clock but do not act.
            # Most of these are transient and fix themselves.
            state["defect"] = defect
            state["defect_since"] = now
            return
        # Back off exponentially while repairs keep failing. A broker that
        # refuses the subscription outright would otherwise cost a full TLS
        # handshake every grace period, forever; capped at 16x so the channel
        # still recovers on its own once the cause goes away.
        grace = MQTT_REPAIR_GRACE_S.get(defect, 60) * 2 ** min(state["repairs"], 4)
        waited = now - state["defect_since"]
        if waited < grace:
            return
        log.warning("mqtt %s for %ds (repair #%d); forcing reconnect",
                    defect, int(waited), state["repairs"] + 1)
        state["defect"] = None
        state["repairs"] += 1
        # force_reconnect() blocks ~2s tearing down the old network thread, so
        # it must not run on the GLib loop -- that would stall the heartbeat
        # (the UI reports the daemon as stopped) and D-Bus signal delivery.
        thread = threading.Thread(target=mqtt.force_reconnect, daemon=True,
                                  name="fmd-mqtt-repair")
        state["repair"] = thread
        thread.start()

    def check_uploads(now):
        """Schedule a retry of pending photo uploads: at once when the network
        has come back, otherwise every UPLOAD_RETRY_SECONDS. ConnMan is only
        asked while photos are actually waiting. Offline, a due retry still
        runs if the user opted in to auto-enable mobile data: the failed
        upload switched it off again, so waiting for "online" would wait
        forever without WLAN."""
        if executor.upload_job_queued or not executor.pending_uploads():
            return
        if not _network_online():
            state["upload_offline"] = True
            if not settings.get_bool(settings.AUTO_ENABLE_MOBILE_DATA):
                return
        elif state.get("upload_offline"):
            state["upload_offline"] = False
            log.info("network back; retrying pending photo uploads now")
            executor.upload_retry_at = 0.0
        if now < executor.upload_retry_at:
            return
        executor.upload_job_queued = True
        worker.submit_uploads()

    def watchdog():
        """Housekeeping while serving: heartbeat, settings reload, priv wishes."""
        if _stop.is_set():
            loop.quit()
            return False
        now = time.time()
        if now - state["last_beat"] >= runtime.HEARTBEAT_INTERVAL_S:
            runtime.write_heartbeat("cmd", "active", DAEMON_VERSION, generation)
            state["last_beat"] = now
            fixed_location.publish_wifi_state()
        check_mqtt(now)
        check_uploads(now)
        _process_location_requests()
        _process_publish_requests(worker.submit_publish)
        if runtime.generation() != generation or not _features_active():
            log.info("settings changed; rebuilding listeners")
            loop.quit()
            return False
        return True

    runtime.write_heartbeat("cmd", "active", DAEMON_VERSION, generation)
    state["last_beat"] = time.time()
    GLib.timeout_add_seconds(WATCHDOG_SECONDS, watchdog)
    log.info("command daemon serving (MQTT %s, SMS %s)",
             "on" if mqtt else "off", "on" if sms_listener else "off")
    try:
        loop.run()
    finally:
        _running["loop"] = None
        connman_watcher.stop()
        if sms_listener:
            sms_listener.stop()
        # Stop the worker before MQTT goes down so a queued ack can still
        # get published.
        worker.stop()
        # An abandoned worker must not publish anymore: null the executor's
        # client and close() (not disconnect()) the wrapper, so a late
        # verified publish cannot revive it against the next phase's client.
        executor.set_mqtt(None)
        if mqtt:
            mqtt.close()
        log.info("command daemon listeners stopped")


def _idle_sleep(seconds, generation=None):
    """Event-based idle nap; wakes early on shutdown or settings change.

    Single event wait instead of the former once-per-second flag polling; the
    settings generation is checked once per nap (<=15s reaction time). Callers
    that already read the generation pass it in so a save landing in between is
    not slept through; None re-reads it here."""
    gen = runtime.generation() if generation is None else generation
    deadline = time.time() + seconds
    while not _stop.is_set():
        remaining = deadline - time.time()
        if remaining <= 0:
            return
        _stop.wait(min(remaining, IDLE_POLL_SECONDS))
        if runtime.generation() != gen:
            return


def main():
    global DAEMON_VERSION
    _fh = logging.handlers.RotatingFileHandler(
        "/tmp/fmd-cmd.log", maxBytes=1_000_000, backupCount=3)
    _fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(
        level=getattr(logging, os.environ.get("FMD_LOG_LEVEL", "INFO"), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), _fh])
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    _install_dbus_mainloop()
    DAEMON_VERSION = runtime.read_version_file(VERSION_FILE)

    migrations.prepare()
    own = devices.ensure_own_device()
    own_id = own["device_id"]
    log.info("command daemon started (version %s)", DAEMON_VERSION or "?")
    try:
        import priv_client
        priv_client.log_status()
    except Exception:
        log.exception("could not read priv service state")
    # Shutdown abandons a worker busy after 5s, possibly inside a mobile data
    # window; undo what such a session left switched on.
    import mobiledata_control
    mobiledata_control.recover_interrupted()
    # Same for a ring cut short by a stop/crash: volume back to the old level.
    try:
        import ring_control
        ring_control.recover_volume()
    except Exception:
        log.exception("could not recover the ring volume")

    while not _stop.is_set():
        try:
            # Read the generation *before* the settings below: a save landing
            # between the two must not be reported as already applied.
            gen = runtime.generation()
            # The UI's location wish must be served even while idle (used by
            # the foreground GPS flow when no remote feature is on).
            _process_location_requests()
            _process_publish_requests()
            # The GUI's foreground poll needs the connected WiFi for
            # "GPS at Home" even while idle.
            fixed_location.publish_wifi_state()
            if _features_active():
                _run_active_phase(own_id, gen)
            else:
                runtime.write_heartbeat("cmd", "idle", DAEMON_VERSION, gen)
                _idle_sleep(IDLE_POLL_SECONDS, gen)
        except Exception:
            log.exception("error in command daemon loop; continuing")
            _idle_sleep(IDLE_POLL_SECONDS)

    log.info("command daemon stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
