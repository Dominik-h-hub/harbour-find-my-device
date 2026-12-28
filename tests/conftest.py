import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for part in ("qml/utilities", "daemon-rpm/src", "tools"):
    sys.path.insert(0, os.path.join(ROOT, part))


@pytest.fixture
def database(tmp_path, monkeypatch):
    """A fresh, empty data dir; the schema is created on first use."""
    from fmd import paths
    monkeypatch.setattr(paths, "data_dir", lambda: str(tmp_path))
    return tmp_path
