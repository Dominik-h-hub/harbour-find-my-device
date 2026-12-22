#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ring_control.py -- Make the device ring loudly for the RING command.

The ring plays the user-selected ringtone file on a loop via GStreamer (playbin),
bounded to ~60 seconds and stopped cleanly. Volume is pushed to max via the
profiled D-Bus interface so a silenced device still rings; when the ring ends
(RING_STOP or timeout) the previous profile and volumes are restored, unless
the user changed them meanwhile. If the ringtone file cannot be played a raw
sine tone is used as a last resort.

Run from the (user) command daemon. Never raises; returns True if a ring was
started.
"""

import json
import logging
import os
import threading
import time
from fmd import paths, settings

log = logging.getLogger("fmd.ring")

RING_SECONDS = 60

# Cross-process ring state. The command daemon runs the actual ring, but the UI
# process needs to know the own device is ringing so it can show the STOP button
# on the own-device row. We share that fact through a tiny file holding the
# ring's expiry timestamp; any process can check is_ringing().
_STATE_FILE = "ring_active"

PROFILED_NAME = "com.nokia.profiled"
PROFILED_PATH = "/com/nokia/profiled"
PROFILED_IFACE = "com.nokia.profiled"
LOUD_PROFILE = "general"
VOLUME_KEYS = ("ringing.alert.volume", "system.sound.level.volume")

# Profile + volumes from before a ring, kept on disk until restored so a
# daemon restart in the middle of a ring still puts them back (see
# recover_volume()). {"previous": {...}, "applied": {...}}; each dict holds
# "profile" and the VOLUME_KEYS that could be read.
_RESTORE_FILE = "ring_volume_restore.json"
_volume_lock = threading.Lock()

_active = {"stop": None, "timer": None}
_preview = {"stop": None, "timer": None}


def _state_path():
    return os.path.join(paths.data_dir(), _STATE_FILE)


def _write_state(duration):
    """Record that a ring is active until now+duration (cross-process flag)."""
    try:
        with open(_state_path(), "w") as fh:
            fh.write(str(time.time() + duration))
    except OSError as exc:
        log.info("could not write ring state: %s", exc)


def _clear_state():
    try:
        os.remove(_state_path())
    except OSError:
        pass


def is_ringing():
    """True if a ring is currently active on this device. Lets the UI process show
    the STOP button for a ring the command daemon started. Self-healing: an expired
    or stale state file is treated as 'not ringing' and removed."""
    try:
        with open(_state_path()) as fh:
            until = float(fh.read().strip() or "0")
    except (OSError, ValueError):
        return False
    if time.time() < until:
        return True
    _clear_state()
    return False


def _profiled():
    import dbus
    return dbus.Interface(dbus.SessionBus().get_object(PROFILED_NAME,
                                                       PROFILED_PATH),
                          PROFILED_IFACE)


def _read_volume_state(prof):
    """Current profile and loud-profile volumes; unreadable entries are left
    out (they are then neither compared nor restored)."""
    state = {}
    try:
        state["profile"] = str(prof.get_profile())
    except Exception as exc:
        log.info("could not read profile: %s", exc)
    for key in VOLUME_KEYS:
        try:
            state[key] = str(prof.get_value(LOUD_PROFILE, key))
        except Exception as exc:
            log.info("could not read %s: %s", key, exc)
    return state


def _restore_path():
    return os.path.join(paths.data_dir(), _RESTORE_FILE)


def _save_restore(record):
    try:
        with open(_restore_path(), "w") as fh:
            json.dump(record, fh)
    except OSError as exc:
        log.info("could not save volume restore state: %s", exc)


def _load_restore():
    try:
        with open(_restore_path()) as fh:
            record = json.load(fh)
        return record if isinstance(record, dict) else None
    except (OSError, ValueError):
        return None


def _drop_restore():
    try:
        os.remove(_restore_path())
    except OSError:
        pass


def _force_volume_max():
    """Best-effort: raise ringtone/system volume so a silent device still
    rings, remembering the previous state for _restore_volume()."""
    with _volume_lock:
        try:
            prof = _profiled()
            # A restore still pending (ring restarted, or a daemon restart
            # mid-ring) already holds the user's real state: keep it instead
            # of saving the forced 100% as "previous".
            pending = _load_restore()
            previous = pending["previous"] if pending else \
                _read_volume_state(prof)
            # Switch to the 'general' (loud) profile and max the volumes.
            try:
                prof.set_profile(LOUD_PROFILE)
            except Exception:
                pass
            for key in VOLUME_KEYS:
                try:
                    prof.set_value(LOUD_PROFILE, key, "100")
                except Exception:
                    pass
            # Read back what was applied: the restore compares against it to
            # notice a change by the user during the ring.
            applied = _read_volume_state(prof)
            _save_restore({"previous": previous, "applied": applied})
            log.info("forced loud profile / max volume (was %s)", previous)
        except Exception as exc:
            log.info("could not force volume: %s", exc)


def _restore_volume():
    """Put profile and volumes from before the ring back. Entries the user
    changed during the ring are kept. Never raises."""
    with _volume_lock:
        record = _load_restore()
        if record is None:
            return
        try:
            prof = _profiled()
        except Exception as exc:
            # Keep the record: the next start (recover_volume) retries.
            log.info("could not restore volume: %s", exc)
            return
        previous = record.get("previous") or {}
        applied = record.get("applied") or {}
        now = _read_volume_state(prof)
        restored, kept = [], []
        # Volumes first, the profile last: switching back to "silent" before
        # the volumes would not matter, but this keeps "general" consistent.
        for key in VOLUME_KEYS + ("profile",):
            if key not in previous or key not in applied:
                continue
            if previous[key] == applied[key]:
                continue  # nothing was changed by the ring
            if now.get(key) != applied[key]:
                kept.append(key)  # changed by the user meanwhile
                continue
            try:
                if key == "profile":
                    prof.set_profile(previous[key])
                else:
                    prof.set_value(LOUD_PROFILE, key, previous[key])
                restored.append("%s=%s" % (key, previous[key]))
            except Exception as exc:
                log.info("could not restore %s: %s", key, exc)
        _drop_restore()
        if restored:
            log.info("restored after ring: %s", ", ".join(restored))
        if kept:
            log.info("changed during ring, kept: %s", ", ".join(kept))


def recover_volume():
    """Call once at daemon start: restores the volume a ring left at max when
    the daemon was stopped/killed before the ring ended. Never raises."""
    if _load_restore() is None:
        return
    log.info("ring volume restore pending from an interrupted ring")
    _clear_state()
    _restore_volume()


def _gst_init():
    """Import and initialise GStreamer, or return None if unavailable."""
    try:
        import gi
        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
        Gst.init(None)
        return Gst
    except Exception as exc:
        log.warning("GStreamer not available: %s", exc)
        return None


def _play_file(path, loop, volume=None):
    """Play a sound file via playbin.

    `volume` is the playbin stream volume (0.0..1.0). Pass None to leave it
    untouched so the stream follows the system media volume -- setting it forces
    the PulseAudio stream to that level and overrides the user's volume keys, which
    we only want for a real (loud) ring, not for the Settings preview.

    Returns a stop() callable, or None if the file/pipeline could not be set up."""
    Gst = _gst_init()
    if Gst is None:
        return None
    if not path or not os.path.isfile(path):
        log.warning("ringtone file not found: %s", path)
        return None
    try:
        playbin = Gst.ElementFactory.make("playbin", None)
        if playbin is None:
            log.warning("could not create playbin element")
            return None
        playbin.set_property("uri", "file://" + os.path.abspath(path))
        if volume is not None:
            try:
                playbin.set_property("volume", volume)
            except Exception:
                pass
        bus = playbin.get_bus()
        playbin.set_state(Gst.State.PLAYING)
        log.info("ringtone playing: %s (loop=%s)", path, loop)

        stop_event = threading.Event()

        def watch():
            while not stop_event.is_set():
                msg = bus.timed_pop_filtered(
                    100 * Gst.MSECOND,
                    Gst.MessageType.EOS | Gst.MessageType.ERROR)
                if msg is None:
                    continue
                if msg.type == Gst.MessageType.ERROR:
                    err, _dbg = msg.parse_error()
                    log.warning("ringtone playback error: %s", err)
                    break
                # EOS: loop by seeking to the start, or finish.
                if loop and not stop_event.is_set():
                    playbin.seek_simple(
                        Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0)
                else:
                    break

        threading.Thread(target=watch, name="ring-bus", daemon=True).start()

        def stop():
            stop_event.set()
            try:
                playbin.set_state(Gst.State.NULL)
            except Exception:
                pass
        return stop
    except Exception as exc:
        log.warning("ringtone playback failed (%s): %s", path, exc)
        return None


def _play_sine():
    #Fallback: a raw 1 kHz sine, no media files needed. Returns a stop() callable or None.
    Gst = _gst_init()
    if Gst is None:
        return None
    try:
        pipeline = Gst.parse_launch(
            "audiotestsrc wave=sine freq=1000 volume=0.9 "
            "! audioconvert ! autoaudiosink")
        pipeline.set_state(Gst.State.PLAYING)
        log.info("sine fallback ring started")

        def stop():
            try:
                pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass
        return stop
    except Exception as exc:
        log.warning("sine fallback failed: %s", exc)
        return None


def ring(duration=RING_SECONDS):
    #Start ringing for `duration` seconds in a background timer. Returns bool.
    stop_current()
    _force_volume_max()
    tone = settings.get(settings.RING_TONE) or ""
    # lost/silenced device still rings loudly.
    stop = _play_file(tone, loop=True, volume=1.0) if tone else None
    if stop is None:
        log.warning("falling back to sine tone (tone=%r unplayable)", tone)
        stop = _play_sine()
    if stop is None:
        log.error("no ring mechanism available")
        _restore_volume()
        return False

    _active["stop"] = stop
    _write_state(duration)
    timer = threading.Timer(duration, stop_current)
    timer.daemon = True
    _active["timer"] = timer
    timer.start()
    log.info("ringing for %ds (tone=%s)", duration, tone or "sine")
    return True


def stop_current():
    """Stop any active ring."""
    _clear_state()
    timer = _active.get("timer")
    if timer is not None:
        timer.cancel()
        _active["timer"] = None
    stop = _active.get("stop")
    if stop:
        try:
            stop()
        except Exception:
            pass
        _active["stop"] = None
        log.info("ring stopped")
    # Also covers a ring that never started (no ring mechanism) after the
    # volume was already forced.
    _restore_volume()

def preview(path, duration=6):
    """Play `path` once for up to `duration` seconds for the Settings audition.
    Independent of a real ring (own _preview slot). Unlike a real ring it does NOT
    force the loud profile / max volume -- it just auditions at the current volume.
    Returns bool."""
    stop_preview()
    stop = _play_file(path, loop=False)
    if stop is None:
        return False
    _preview["stop"] = stop
    timer = threading.Timer(duration, stop_preview)
    timer.daemon = True
    _preview["timer"] = timer
    timer.start()
    return True


def stop_preview():
    """Stop a running Settings preview (and cancel its auto-stop timer)."""
    timer = _preview.get("timer")
    if timer is not None:
        timer.cancel()
        _preview["timer"] = None
    stop = _preview.get("stop")
    if stop:
        try:
            stop()
        except Exception:
            pass
        _preview["stop"] = None


def _main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if ring(10):
        time.sleep(12)


if __name__ == "__main__":
    _main()
