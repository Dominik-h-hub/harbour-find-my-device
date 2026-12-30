#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_notification_translations.py -- Build step for the daemon notifications.

  check               every text used in the daemon sources is listed in
                      NotificationStrings.js, and vice versa
  build <output dir>  check, then write notifications-<lang>.json from the
                      "Daemon" context of the .ts files

Called by rpm/harbour-find-my-device-daemon.spec. Standard library only.
"""

import ast
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(ROOT, "daemon-rpm", "src")
STRINGS = os.path.join(ROOT, "qml", "components", "NotificationStrings.js")
TRANSLATIONS = os.path.join(ROOT, "translations")
TS_PREFIX = "harbour-find-my-device-"
CONTEXT = "Daemon"

# function name -> index of the argument holding the source text
_CALLS = {"_t": 0, "N_": 0, "notify_event": 1, "notify_rejected": 1}


def used_strings(directory=SOURCES):
    """Every literal text the daemon sources hand to the translation."""
    found = set()
    for path in sorted(glob.glob(os.path.join(directory, "*.py"))):
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            index = _CALLS.get(name)
            if index is None or len(node.args) <= index:
                continue
            arg = node.args[index]
            # Variables are fine: their value is marked with N_() elsewhere.
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                found.add(arg.value)
    return found


def listed_strings(path=STRINGS, context=CONTEXT):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    pattern = r'QT_TRANSLATE_NOOP\("%s",\s*("(?:[^"\\]|\\.)*")\)' % context
    return set(json.loads(m) for m in re.findall(pattern, text))


def check():
    used, listed = used_strings(), listed_strings()
    problems = ["missing in NotificationStrings.js: %r" % s for s in sorted(used - listed)]
    problems += ["no longer used by the daemon: %r" % s for s in sorted(listed - used)]
    return problems


def catalog(ts_path, context=CONTEXT):
    """{source: translation}; unfinished and empty ones are left out."""
    result = {}
    for ctx in ET.parse(ts_path).getroot().findall("context"):
        if ctx.findtext("name") != context:
            continue
        for msg in ctx.findall("message"):
            translation = msg.find("translation")
            if translation is None or translation.get("type") or not translation.text:
                continue
            result[msg.findtext("source")] = translation.text
    return result


def build(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for ts_path in sorted(glob.glob(os.path.join(TRANSLATIONS, TS_PREFIX + "*.ts"))):
        lang = os.path.basename(ts_path)[len(TS_PREFIX):-len(".ts")]
        texts = catalog(ts_path)
        with open(os.path.join(out_dir, "notifications-%s.json" % lang), "w",
                  encoding="utf-8") as fh:
            json.dump(texts, fh, ensure_ascii=False, indent=0, sort_keys=True)
        print("notifications-%s.json: %d texts" % (lang, len(texts)))


def main(argv):
    if argv[:1] not in (["check"], ["build"]) or (argv[0] == "build") != (len(argv) == 2):
        print(__doc__)
        return 2
    problems = check()
    for line in problems:
        print("ERROR: " + line, file=sys.stderr)
    if problems:
        return 1
    if argv[0] == "build":
        build(argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
