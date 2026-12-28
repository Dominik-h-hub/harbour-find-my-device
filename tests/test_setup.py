"""Migrations, checklist, emergency card."""
import re
import os
import sqlite3
import threading

import pytest

from conftest import ROOT
from fmd import auth, db, devices, migrations, readiness, runtime, settings


def old_install(path, values):
    """A database as version 2.3-dev and older left it: no new tables."""
    conn = sqlite3.connect(os.path.join(str(path), "findmydevice.db"))
    schema = db._SCHEMA[:db._SCHEMA.index("-- secrets by type")]
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(schema)
    conn.executemany("INSERT INTO settings VALUES (?, ?)", values.items())
    conn.commit()
    conn.close()


def test_fresh_install_defaults(database):
    migrations.prepare()
    for key in (settings.SMS_WHITELIST_ENABLED, settings.SMS_TOTP_ENABLED,
                settings.ONBOARDING_DONE, settings.DELETE_ENABLED):
        assert not settings.get_bool(key)


def test_update_keeps_whitelist_and_totp(database):
    old_install(database, {"sms_remote_enabled": "1", "sms_whitelist": "+49123\n"})
    migrations.prepare()
    assert settings.get_bool(settings.SMS_WHITELIST_ENABLED)
    assert settings.get_bool(settings.SMS_TOTP_ENABLED)
    # The assistant opens once, without suggesting settings.
    assert settings.get(settings.ONBOARDING_DONE) == settings.ONBOARDING_UPDATE


def test_update_without_sms_changes_nothing(database):
    old_install(database, {"mqtt_enabled": "1", "ring_enabled": "1",
                           "sms_whitelist": " \n"})
    migrations.prepare()
    assert not settings.get_bool(settings.SMS_WHITELIST_ENABLED)
    assert not settings.get_bool(settings.SMS_TOTP_ENABLED)
    # The assistant opens once, without suggesting settings.
    assert settings.get(settings.ONBOARDING_DONE) == settings.ONBOARDING_UPDATE


def test_migrations_run_once(database):
    old_install(database, {"sms_remote_enabled": "1"})
    migrations.prepare()
    settings.set(settings.SMS_TOTP_ENABLED, "0")
    migrations.prepare()
    assert not settings.get_bool(settings.SMS_TOTP_ENABLED)


def test_failed_step_is_rolled_back(database, monkeypatch):
    def broken(conn):
        settings.set("half", "done", conn=conn)
        raise RuntimeError
    monkeypatch.setitem(migrations._STEPS, 2, broken)
    with pytest.raises(RuntimeError):
        migrations.prepare()
    assert settings.get("half") is None
    assert settings.get(migrations.VERSION_KEY, "1") == "1"


def test_parallel_start_migrates_once(database, monkeypatch):
    old_install(database, {})
    calls = []
    monkeypatch.setitem(migrations._STEPS, 2, lambda conn: calls.append(1))
    errors = []

    def start():
        try:
            migrations.prepare()
        except Exception as exc:
            errors.append(exc)
    threads = [threading.Thread(target=start) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert calls == [1] and errors == []


def test_old_database_gets_new_tables_on_connect(database):
    old_install(database, {})
    runtime.bump_generation()
    assert auth.status()["pin_set"] is False


# --- checklist ---------------------------------------------------------------
def states(installed=True, **kw):
    return {i["id"]: i["state"] for i in readiness.checklist(installed, **kw)}


def simple_setup():
    """What the assistant's steps 1-4 leave behind."""
    devices.ensure_own_device()
    auth.set_sms_pin("4839")
    settings.set_many({settings.SMS_REMOTE_ENABLED: "1",
                       settings.SMS_GPS_ENABLED: "1",
                       settings.RING_ENABLED: "1"})


def test_checklist_fresh_and_after_assistant(database):
    migrations.prepare()
    assert states(installed=False) == {
        "service": "warn", "sms": "warn", "code": "warn", "commands": "warn",
        "channel-mqtt": "info"}
    simple_setup()
    items = readiness.checklist(True)
    assert "warn" not in [i["state"] for i in items]
    assert "via SMS" in readiness.summary(items)
    assert states(service_update=True)["service"] == "warn"


def test_checklist_locked_and_short_pin(database):
    migrations.prepare()
    simple_setup()
    for _ in range(10):
        auth.authorize("sms", "GPS", "wrong")
    devices.update_device(devices.own_device_id(), pin="12")
    s = states()
    assert s["sms-pin-lock"] == "warn" and s["remote-pin"] == "warn"


def test_mqtt_only_user_is_not_nagged_about_sms(database):
    migrations.prepare()
    devices.update_device(devices.own_device_id(), pin="abcdef")
    settings.set_many({settings.MQTT_ENABLED: "1", settings.MQTT_SERVER: "b",
                       settings.RING_ENABLED: "1"})
    items = readiness.checklist(True)
    assert "warn" not in [i["state"] for i in items]
    assert "internet" in readiness.summary(items)


def test_emergency_card(database):
    migrations.prepare()
    assert readiness.emergency_card() == {"phone": "", "ways": []}
    simple_setup()
    settings.set(settings.EMERGENCY_PHONE_NUMBER, "+49 1")
    card = readiness.emergency_card()
    assert card["phone"] == "+49 1"
    assert [w["channel"] for w in card["ways"]] == ["sms"]
    assert [l["text"] for l in card["ways"][0]["lines"]] == ["GPS <PIN>", "RING <PIN>"]
    assert "4839" not in str(card)


def test_backend_texts_are_listed_for_translation(database):
    from build_notification_translations import listed_strings
    listed = listed_strings(os.path.join(ROOT, "qml/components/BackendStrings.js"),
                            "Backend")
    with open(os.path.join(ROOT, "qml/utilities/fmd/readiness.py"),
              encoding="utf-8") as fh:
        source = re.sub(r'"\s*\n\s*"', "", fh.read())
    missing = [t for t in listed if '"%s"' % t not in source]
    assert not missing
    used = set(l["label"] for l in readiness.checklist(False))
    simple_setup()
    settings.set_many({settings.LOCK_ENABLED: "1", settings.CAMERA_ENABLED: "1",
                       settings.DELETE_ENABLED: "1"})
    used |= set(l["label"] for l in readiness.checklist(True))
    way = readiness.emergency_card()["ways"][0]
    used |= {way["title"]} | set(l["label"] for l in way["lines"])
    assert used <= listed
