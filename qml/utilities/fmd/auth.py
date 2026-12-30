#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auth.py -- Channel-neutral check of the code sent with a command.

authorize() accepts every method the user has set up; there is no mode switch:

  sms_pin   the SMS PIN, if one is set and not locked
  totp      a TOTP code, if switched on and a secret exists
  backup    an unused one-time backup code

They are tried in this order, so a backup code is only consumed when nothing
else matched.

After SMS_PIN_MAX_FAILURES rejected codes the PIN is locked until it is set
again in the app. TOTP and backup codes keep working then, so the owner can
still reach the device. Counter and lock live in `auth_state` and survive
restarts. Neither codes nor PINs are ever logged.
"""

import hmac
import logging
import re

from . import db, devices, features, secretstore, settings, tokens

log = logging.getLogger("fmd.auth")

METHOD_SMS_PIN = "sms_pin"
METHOD_TOTP = "totp"
METHOD_BACKUP = "backup"

REASON_WRONG_CODE = "wrong_code"
REASON_LOCKED = "locked"
REASON_DISABLED = "disabled"
REASON_NO_METHOD = "no_method"

SMS_PIN_MAX_FAILURES = 10
PIN_MIN_LENGTH = 4

# Master switch per channel; a channel without an entry is always on.
_CHANNEL_SWITCH = {"sms": settings.SMS_REMOTE_ENABLED}

_PIN_RE = re.compile(r"^[A-Z0-9]+$")


class Result(object):
    """Outcome of authorize(). `just_locked` is True only for the one attempt
    that locked the PIN."""

    def __init__(self, ok, method=None, reason=None, just_locked=False):
        self.ok = ok
        self.method = method
        self.reason = reason
        self.just_locked = just_locked


# --- PIN rules -------------------------------------------------------------
def normalize_pin(pin):
    """PINs are compared without regard to case."""
    return str(pin or "").strip().upper()


def set_sms_pin(pin, remote_pin=None, conn=None):
    """Store the SMS PIN and unlock it. Returns an error code or None:
    'too_short' | 'bad_chars' | 'same_as_remote'.

    `remote_pin` is the MQTT PIN to compare with (default: the stored one); the
    SMS PIN stays readable in other people's phones, so it must differ.
    """
    normalized = normalize_pin(pin)
    if len(normalized) < PIN_MIN_LENGTH:
        return "too_short"
    if not _PIN_RE.match(normalized):
        return "bad_chars"
    with db.using(conn) as c:
        if remote_pin is None:
            own = devices.get_own(conn=c)
            remote_pin = own.get("pin") if own else None
        if remote_pin and normalize_pin(remote_pin) == normalized:
            return "same_as_remote"
        secretstore.set_obfuscated(secretstore.SMS_PIN, str(pin).strip(), conn=c)
        _write_state(METHOD_SMS_PIN, 0, 0, c)
    return None


def get_sms_pin(conn=None):
    """The stored PIN as it was typed, or ''."""
    return secretstore.get_obfuscated(secretstore.SMS_PIN, conn=conn) or ""


def _is_sms_pin(code, conn):
    pin = normalize_pin(get_sms_pin(conn=conn))
    return bool(pin) and hmac.compare_digest(
        pin.encode("utf-8"), normalize_pin(code).encode("utf-8"))


def clear_sms_pin(conn=None):
    with db.using(conn) as c:
        secretstore.delete(secretstore.SMS_PIN, conn=c)
        _write_state(METHOD_SMS_PIN, 0, 0, c)


def check_remote_pin(pin, conn=None):
    """Validate a new remote (MQTT) PIN. Returns 'too_short' | 'same_as_sms' or
    None. An unchanged PIN always passes: rejecting an old short one would
    break existing pairings (the checklist asks to change it instead)."""
    pin = str(pin or "")
    with db.using(conn) as c:
        own = devices.get_own(conn=c)
        if pin == "" or (own and pin == (own.get("pin") or "")):
            return None
        if len(pin) < PIN_MIN_LENGTH:
            return "too_short"
        if _is_sms_pin(pin, c):
            return "same_as_sms"
    return None


# --- state -----------------------------------------------------------------
def _read_state(method, conn):
    row = conn.execute("SELECT Failed_Attempts, Locked FROM auth_state "
                       "WHERE Method = ?", (method,)).fetchone()
    return (int(row["Failed_Attempts"]), bool(row["Locked"])) if row else (0, False)


def _write_state(method, failed, locked, conn):
    conn.execute(
        "INSERT INTO auth_state (Method, Failed_Attempts, Locked, Updated_Utc) "
        "VALUES (?, ?, ?, ?) ON CONFLICT(Method) DO UPDATE SET "
        "Failed_Attempts = excluded.Failed_Attempts, Locked = excluded.Locked, "
        "Updated_Utc = excluded.Updated_Utc",
        (method, failed, 1 if locked else 0, devices.iso_utc()))


def status(conn=None):
    """What is set up, for the UI and the checklist."""
    with db.using(conn) as c:
        failed, locked = _read_state(METHOD_SMS_PIN, c)
        own = devices.get_own(conn=c)
        return {
            "pin_set": bool(get_sms_pin(conn=c)),
            "pin_locked": locked,
            "pin_failed_attempts": failed,
            "pin_max_attempts": SMS_PIN_MAX_FAILURES,
            "totp": bool(settings.get_bool(settings.SMS_TOTP_ENABLED, conn=c)
                         and own and own.get("totp_secret")),
            "backup_codes": (tokens.count_unused_backup_codes(
                own["device_id"], conn=c) if own else 0),
        }


def has_method(state):
    """True if status() names at least one method that is set up (a locked PIN
    counts: it is reported separately)."""
    return bool(state["pin_set"] or state["totp"] or state["backup_codes"])


# --- check -----------------------------------------------------------------
def authorize(channel, cmd, code, sender=None, conn=None):
    """Check `code` for `cmd`. Returns a Result; anything but ok=True must not
    be executed."""
    with db.using(conn) as c:
        result = _authorize(channel, (cmd or "").upper(), str(code or ""), c)
    if result.ok:
        log.info("%s %s from %s authorized via %s", channel, cmd, sender,
                 result.method)
    else:
        log.warning("%s %s from %s rejected: %s%s", channel, cmd, sender,
                    result.reason,
                    " (SMS PIN is now locked)" if result.just_locked else "")
    return result


def _authorize(channel, cmd, code, conn):
    switch = _CHANNEL_SWITCH.get(channel)
    if (switch and not settings.get_bool(switch, conn=conn)) \
            or not features.enabled(cmd, conn=conn):
        return Result(False, reason=REASON_DISABLED)

    state = status(conn=conn)
    if not has_method(state):
        return Result(False, reason=REASON_NO_METHOD)

    pin_matches = _is_sms_pin(code, conn)
    method = None
    if pin_matches and not state["pin_locked"]:
        method = METHOD_SMS_PIN
    elif state["totp"] and tokens.verify_totp(
            devices.get_own(conn=conn)["totp_secret"], code):
        method = METHOD_TOTP
    elif state["backup_codes"] and tokens.consume_backup_code(code, conn=conn):
        method = METHOD_BACKUP

    if method:
        # Only setting the PIN again in the app unlocks it.
        if state["pin_failed_attempts"] and not state["pin_locked"]:
            _write_state(METHOD_SMS_PIN, 0, 0, conn)
        return Result(True, method=method)

    if state["pin_locked"]:
        return Result(False, reason=REASON_LOCKED if pin_matches
                      else REASON_WRONG_CODE)
    just_locked = False
    if state["pin_set"]:
        failed = state["pin_failed_attempts"] + 1
        just_locked = failed >= SMS_PIN_MAX_FAILURES
        _write_state(METHOD_SMS_PIN, failed, just_locked, conn)
    return Result(False, reason=REASON_WRONG_CODE, just_locked=just_locked)
