import itertools
import logging

import pytest

from fmd import auth, devices, secretstore, settings, tokens

PIN = "Ab12"


@pytest.fixture
def device(database):
    from fmd import migrations
    migrations.prepare()
    devices.ensure_own_device()
    settings.set(settings.SMS_REMOTE_ENABLED, "1")
    settings.set(settings.SMS_GPS_ENABLED, "1")


def totp():
    secret = tokens.generate_totp_secret()
    tokens.set_own_totp_secret(secret)
    return tokens.totp_now(secret)


def try_code(code, cmd="GPS"):
    return auth.authorize("sms", cmd, code, "+491234")


def fail(times):
    return [try_code("wrong") for _ in range(times)]


@pytest.mark.parametrize("pin,use_totp,backup",
                         list(itertools.product([False, True], repeat=3)))
def test_only_methods_that_are_set_up_are_accepted(device, pin, use_totp, backup):
    totp_code = totp()   # a secret alone must not be enough
    settings.set(settings.SMS_TOTP_ENABLED, "1" if use_totp else "0")
    if pin:
        assert auth.set_sms_pin(PIN) is None
    codes = tokens.generate_backup_codes() if backup else ["ABCD-EFGH"]

    assert try_code(PIN).ok is pin
    assert try_code(totp_code).ok is use_totp
    assert try_code(codes[0]).ok is backup
    assert not try_code(codes[0]).ok   # used up, or never valid
    result = try_code("nonsense")
    assert not result.ok
    # An all-consumed or empty setup reports no_method, everything else wrong_code.
    expected = auth.REASON_WRONG_CODE if (pin or use_totp or backup) \
        else auth.REASON_NO_METHOD
    assert result.reason == expected


@pytest.mark.parametrize("code", ["", None, " ", "None", "0", "\u00e4\u00f6"])
def test_nothing_passes_as_pin_when_none_is_set(device, code):
    assert not try_code(code).ok


def test_method_is_reported_and_pin_ignores_case(device):
    auth.set_sms_pin(PIN)
    result = try_code("aB12")
    assert result.ok and result.method == auth.METHOD_SMS_PIN


def test_non_ascii_code_is_rejected_not_an_error(device):
    auth.set_sms_pin(PIN)
    totp()
    settings.set(settings.SMS_TOTP_ENABLED, "1")
    assert try_code("\u00e4\u00f6\u00fc").reason == auth.REASON_WRONG_CODE


def test_disabled_command_or_channel_consumes_nothing(device):
    auth.set_sms_pin(PIN)
    code = tokens.generate_backup_codes()[0]
    assert try_code(code, "DELETE").reason == auth.REASON_DISABLED
    settings.set(settings.SMS_REMOTE_ENABLED, "0")
    assert try_code(code).reason == auth.REASON_DISABLED
    assert tokens.count_unused_backup_codes() == tokens.BACKUP_CODE_COUNT
    assert auth.status()["pin_failed_attempts"] == 0


def test_pin_locks_after_ten_failures_others_keep_working(device):
    auth.set_sms_pin(PIN)
    settings.set(settings.SMS_TOTP_ENABLED, "1")
    totp_code = totp()
    codes = tokens.generate_backup_codes()
    results = fail(10)
    assert [r.just_locked for r in results] == [False] * 9 + [True]
    assert try_code(PIN).reason == auth.REASON_LOCKED
    assert not try_code("wrong").just_locked
    assert try_code(totp_code).method == auth.METHOD_TOTP
    assert try_code(codes[0]).method == auth.METHOD_BACKUP
    # Success with another method does not unlock the PIN.
    status = auth.status()
    assert status["pin_locked"] and status["pin_failed_attempts"] == 10


def test_same_pin_again_unlocks(device):
    auth.set_sms_pin(PIN)
    fail(10)
    assert auth.set_sms_pin(PIN) is None
    assert auth.status()["pin_failed_attempts"] == 0
    assert try_code(PIN).ok


def test_success_resets_the_counter(device):
    auth.set_sms_pin(PIN)
    fail(9)
    assert auth.status()["pin_failed_attempts"] == 9
    assert try_code(PIN).ok
    assert auth.status()["pin_failed_attempts"] == 0
    assert not any(r.just_locked for r in fail(9))


def test_failures_do_not_count_without_a_pin(device):
    tokens.generate_backup_codes()
    fail(12)
    assert auth.status()["pin_failed_attempts"] == 0


def test_pin_rules(device):
    own = devices.ensure_own_device()
    devices.update_device(own["device_id"], pin="Remote1")
    assert auth.set_sms_pin("123") == "too_short"
    assert auth.set_sms_pin("12 34") == "bad_chars"
    assert auth.set_sms_pin("remote1") == "same_as_remote"
    assert auth.set_sms_pin("other", remote_pin="OTHER") == "same_as_remote"
    assert not auth.status()["pin_set"]
    assert auth.set_sms_pin("1234") is None
    assert auth.check_remote_pin("1234") == "same_as_sms"
    assert auth.check_remote_pin("abc") == "too_short"
    assert auth.check_remote_pin("abcd") is None
    devices.update_device(own["device_id"], pin="12")
    assert auth.check_remote_pin("12") is None   # old short PIN stays usable


def test_pin_is_neither_stored_in_clear_nor_logged(device, caplog):
    caplog.set_level(logging.DEBUG)
    auth.set_sms_pin("SECRET99")
    try_code("SECRET99")
    try_code("SECRET98")
    assert "SECRET9" not in caplog.text
    from fmd import db
    with db.connection() as conn:
        dump = "\n".join(conn.iterdump())
    assert "SECRET99" not in dump


def test_pin_can_be_shown_again_as_typed(device):
    assert auth.get_sms_pin() == ""
    auth.set_sms_pin(" aB12 ")
    assert auth.get_sms_pin() == "aB12"
    auth.clear_sms_pin()
    assert auth.get_sms_pin() == ""


def test_secret_store(device, caplog):
    caplog.set_level(logging.DEBUG)
    secretstore.set_obfuscated("web_words", "acid acorn")
    assert secretstore.get_obfuscated("web_words") == "acid acorn"
    secretstore.delete("web_words")
    assert secretstore.get_obfuscated("web_words") is None
    assert "acorn" not in caplog.text
