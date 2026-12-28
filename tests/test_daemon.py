"""Daemon side without D-Bus: whitelist, notifications, translations."""
import base64
import json
import struct

import pytest

import build_notification_translations
import notification_translations
import notify


class Listener(object):
    def __new__(cls, allowed):
        import sys
        import types
        if "dbus" not in sys.modules:   # only start() needs the real module
            dbus = types.ModuleType("dbus")
            dbus.mainloop = types.ModuleType("dbus.mainloop")
            dbus.mainloop.glib = types.ModuleType("dbus.mainloop.glib")
            sys.modules.update({"dbus": dbus, "dbus.mainloop": dbus.mainloop,
                                "dbus.mainloop.glib": dbus.mainloop.glib})
        from sms_command_listener import SmsCommandListener
        done = []
        listener = SmsCommandListener(allowed, lambda *a: True,
                                      lambda *a: done.append(a))
        listener.done = done
        return listener


@pytest.mark.parametrize("allowed,executed", [
    (None, True), ([], False), (["+4915112345678"], True), (["+4915100000000"], False)])
def test_whitelist(allowed, executed):
    listener = Listener(allowed)
    listener._handle("IncomingMessage", "RING 4839", {"Sender": "015112345678"})
    assert bool(listener.done) is executed


def test_reply_uses_the_modem_of_the_command():
    listener = Listener(None)
    listener._make_handler("IncomingMessage")("GPS 4839", {"Sender": "1"}, path="/ril_1")
    assert listener.done == [("GPS", None, "1", "/ril_1")]


MM = "org.ofono.MessageManager"
EMPTY_SLOT = ("/ril_0", {"Interfaces": ["org.ofono.SimManager"]})


@pytest.mark.parametrize("modems,preferred,chosen", [
    ([EMPTY_SLOT, ("/ril_1", {"Interfaces": [MM]})], None, "/ril_1"),
    ([EMPTY_SLOT, ("/ril_1", {"Interfaces": [MM]})], "/ril_0", "/ril_1"),
    ([("/ril_0", {"Interfaces": [MM]}), ("/ril_1", {"Interfaces": [MM]})], "/ril_1", "/ril_1"),
    ([("/ril_0", {"Interfaces": [MM]}), ("/ril_1", {"Interfaces": [MM]})], "/evil", "/ril_0"),
    # Jolla Phone: ofono lists the empty second slot first
    ([("/ril_1", {"Interfaces": []}), ("/ril_0", {"Interfaces": [MM]})], "/ril_0", "/ril_0"),
    ([("/ril_1", {"Interfaces": []}), ("/ril_0", {"Interfaces": [MM]})], None, "/ril_0"),
    ([EMPTY_SLOT], "/ril_0", None),
    ([], None, None)])
def test_modem_choice(modems, preferred, chosen):
    Listener(None)   # provides a stand-in for the dbus module
    from sms_sender import choose_modem
    assert choose_modem(modems, preferred) == chosen


def test_send_sms_in_the_second_slot(monkeypatch):
    Listener(None)
    import sms_sender
    sent = []

    class Bus(object):
        def get_object(self, _name, path):
            return path

    class Interface(object):
        def __init__(self, path, _iface):
            self.path = path

        def GetModems(self):
            return [EMPTY_SLOT, ("/ril_1", {"Interfaces": [MM]})]

        def SendMessage(self, to, text):
            sent.append((self.path, to, text))
            return self.path + "/message_1"
    monkeypatch.setattr(sms_sender.dbus, "Interface", Interface, raising=False)
    monkeypatch.setattr(sms_sender.os, "geteuid", lambda: 0, raising=False)
    result = sms_sender.send_sms("+491", "hi", bus=Bus())
    assert result.success and sent == [("/ril_1", "+491", "hi")]


@pytest.mark.parametrize("content,expected", [
    ('{"ok": true, "state": "sent"}', True),
    ('{"ok": true, "state": "pending"}', None),
    ('{"ok": false, "state": null}', False),
    ("broken", None),
    (None, None)])
def test_sms_result(tmp_path, monkeypatch, content, expected):
    import priv_client
    monkeypatch.setattr(priv_client, "RESULT_FILE", str(tmp_path / "result-%s.json"))
    monkeypatch.setattr(priv_client, "RESULT_TIMEOUT_S", 0.05)
    monkeypatch.setattr(priv_client, "RESULT_POLL_S", 0.01)
    if content is not None:
        (tmp_path / "result-req-1.json").write_text(content)
    assert priv_client._wait_result("req-1") is expected


def test_result_file_has_no_private_data(tmp_path, monkeypatch):
    import priv_service
    Listener(None)
    import sms_sender
    monkeypatch.setattr(priv_service, "RESULT_DIR", str(tmp_path))
    monkeypatch.setattr(sms_sender, "send_sms", lambda *a, **k:
                        sms_sender.SendResult(True, "/ril_0/m", None, "sent"))
    priv_service._do_sendsms({"to": "+491", "body": "secret"}, "req-1")
    assert json.loads((tmp_path / "result-req-1.json").read_text()) == {
        "ok": True, "state": "sent"}
    assert [p.name for p in tmp_path.iterdir()] == ["result-req-1.json"]


@pytest.fixture
def posted(monkeypatch):
    calls = []

    def fake(summary, body="", icon=None, replaces_id=0, open_target=None,
             quiet=False):
        calls.append({"body": body, "replaces": replaces_id, "quiet": quiet,
                      "target": open_target})
        return replaces_id or 100 + len(calls)
    monkeypatch.setattr(notify, "notify", fake)
    monkeypatch.setattr(notify, "_ids", {})
    monkeypatch.setattr(notify, "_rejected", {})
    monkeypatch.setattr(notification_translations, "_catalog", {})
    return calls


def reject(now, sender="+49", channel="SMS"):
    notify.notify_rejected(channel, "Rejected {cmd} from {sender} (wrong code)",
                           {"cmd": "GPS", "sender": sender}, now=now)


def test_twenty_rejections_are_one_notification(posted):
    for i in range(20):
        reject(1000 + 6 * i, sender="+49%d" % i)
    assert posted[0] == {"body": "Rejected GPS from +490 (wrong code)",
                         "replaces": 0, "quiet": False, "target": None}
    assert {c["replaces"] for c in posted[1:]} == {101}
    assert all(c["quiet"] for c in posted[1:])
    assert posted[-1]["body"] == \
        "20 rejected Radar commands via SMS, last from +4919"


def test_new_window_and_other_channel_get_their_own_notification(posted):
    reject(1000)
    reject(1010, channel="MQTT")
    reject(1000 + notify.REJECTED_WINDOW_S)
    assert [c["replaces"] for c in posted] == [0, 0, 0]


def test_remote_action_argument_format():
    raw = base64.b64decode(notify._encode_string_arg("sms-pin"))
    # QVariant(QString): type 10, not null, byte length, UTF-16BE
    assert struct.unpack(">IBI", raw[:9]) == (10, 0, 14)
    assert raw[9:].decode("utf-16-be") == "sms-pin"


# --- translations -----------------------------------------------------------
def test_daemon_texts_are_listed():
    assert build_notification_translations.check() == []


def test_check_finds_an_unlisted_text(tmp_path):
    (tmp_path / "x.py").write_text('notify.notify_event("k", "brand new")')
    assert build_notification_translations.used_strings(str(tmp_path)) == {"brand new"}


def test_translation_and_fallback(tmp_path, monkeypatch):
    (tmp_path / "notifications-de.json").write_text(json.dumps({
        "Rejected {cmd} (wrong PIN)": "{cmd} abgelehnt (falsche PIN)",
        "Uploaded": "{kaputt}"}), encoding="utf-8")
    monkeypatch.setattr(notification_translations, "_DIR", str(tmp_path))
    notification_translations.load("de_DE")
    assert notification_translations._t("Rejected {cmd} (wrong PIN)", cmd="GPS") == \
        "GPS abgelehnt (falsche PIN)"
    assert notification_translations._t("Uploaded") == "Uploaded"
    assert notification_translations._t("Sent via MQTT") == "Sent via MQTT"
    notification_translations.load("xx_XX")
    assert notification_translations._t("Rejected {cmd} (wrong PIN)", cmd="GPS") == \
        "Rejected GPS (wrong PIN)"


def test_language_from_locale_conf(tmp_path, monkeypatch):
    conf = tmp_path / "locale.conf"
    conf.write_text("LANG=de_DE.utf8\n")
    monkeypatch.setattr(notification_translations, "_LOCALE_CONF", str(conf))
    assert notification_translations.system_language() == "de_DE"


def test_catalog_skips_unfinished(tmp_path):
    ts = tmp_path / "a.ts"
    ts.write_text("""<TS><context><name>Daemon</name>
      <message><source>A</source><translation>a</translation></message>
      <message><source>B</source><translation type="unfinished">b</translation></message>
      <message><source>C</source><translation></translation></message>
    </context><context><name>X</name>
      <message><source>D</source><translation>d</translation></message></context></TS>""")
    assert build_notification_translations.catalog(str(ts)) == {"A": "a"}


def test_translations_keep_the_placeholders():
    import glob
    import re
    names = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    for path in glob.glob(build_notification_translations.TRANSLATIONS + "/*-*.ts"):
        for source, text in build_notification_translations.catalog(path).items():
            assert names(source) == names(text), (path, source)


@pytest.mark.parametrize("queued,outcome,text,quiet", [
    (True, True, "Reply sent by SMS to +491", True),
    (True, False, "SMS reply to +491 failed", False),
    (True, None, "SMS reply to +491: sending not confirmed", False),
    (False, None, "SMS reply to +491 failed", False)])
def test_gps_notification_shows_the_outcome(posted, monkeypatch, queued, outcome,
                                            text, quiet):
    Listener(None)
    daemon_cmd = pytest.importorskip("daemon_cmd")
    import sms_sender

    def send(*_args, on_result=None, **_kwargs):
        assert posted[-1]["body"].endswith("SMS reply to +491 is being sent")
        if queued:
            on_result(outcome)
        return sms_sender.SendResult(queued, None, None)
    monkeypatch.setattr(sms_sender, "send_gps_sms", send)
    executor = [c for c in vars(daemon_cmd).values()
                if isinstance(c, type) and hasattr(c, "_reply_gps_sms")][0]
    executor._reply_gps_sms(executor.__new__(executor), "+491", 1, 2, "now", None,
                            "/ril_0", ["line"])
    assert len(posted) == 2
    assert posted[1]["replaces"] == 101
    assert posted[1]["quiet"] is quiet
    assert posted[1]["body"].split("\n")[1:] == ["line", text]
