"""The home automation example has to match the token check of the app."""
import importlib.util
import json
import os

import pytest

from fmd import tokens

_PATH = os.path.join(os.path.dirname(__file__), "..", "docs", "examples",
                     "home-automation", "radar_command.py")
_spec = importlib.util.spec_from_file_location("radar_command", _PATH)
radar_command = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(radar_command)


@pytest.mark.parametrize("cmd,arg", [("RING", ""), ("CAMERA", "front")])
def test_payload_is_accepted_by_the_app(cmd, arg):
    payload = json.loads(radar_command.make_payload("secret1", cmd, arg))
    assert tokens.verify_command_token("secret1", payload["cmd"],
                                       payload.get("arg"), payload["token"])


def test_delete_is_refused():
    with pytest.raises(SystemExit):
        radar_command.main(["DELETE"])
