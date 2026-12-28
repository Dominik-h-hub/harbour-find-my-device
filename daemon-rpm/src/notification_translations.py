#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notification_translations.py -- Translated notification texts for the daemons.

The English source text is the lookup key. All texts are listed in
qml/components/NotificationStrings.js, so they are translated together with
the app (Weblate, context "Daemon"). tools/build_notification_translations.py
turns the .ts files into translations/notifications-<lang>.json at build time
and fails the build if a text used here is missing from that list.

Texts use named placeholders ({cmd}, {sender}), so translators can reorder them.
"""

import json
import logging
import os
import re

log = logging.getLogger("fmd.notification_translations")

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations")
# The system language of the device user. A systemd service does not
# necessarily get it in its environment.
_LOCALE_CONF = "/var/lib/environment/nemo/locale.conf"

_catalog = {}


def N_(source):
    """Mark a text that is translated later, by whoever displays it."""
    return source


def system_language():
    """Locale name without encoding, e.g. 'de_DE'; '' if unknown."""
    value = ""
    try:
        with open(_LOCALE_CONF, "r") as fh:
            for line in fh:
                m = re.match(r"\s*(?:export\s+)?LANG=[\"']?([^\"'\s]+)", line)
                if m:
                    value = m.group(1)
    except OSError:
        pass
    value = value or os.environ.get("LANG", "")
    return value.split(".")[0].split("@")[0]


def load(language=None):
    """(Re)load the catalog; falls back to English."""
    global _catalog
    language = system_language() if language is None else language
    _catalog = {}
    for name in (language, language.split("_")[0]):
        path = os.path.join(_DIR, "notifications-%s.json" % name)
        if not name or not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                _catalog = json.load(fh)
            break
        except (OSError, ValueError) as exc:
            log.warning("could not load %s: %s", path, exc)
    log.info("notification language: %s (%d texts)", language or "unknown",
             len(_catalog))


def _t(source, **params):
    """Translate `source` and fill in its named placeholders."""
    try:
        return _catalog.get(source, source).format(**params)
    except (KeyError, IndexError, ValueError):
        log.warning("broken placeholder in the translation of %r", source)
        return source.format(**params)
