# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Requirement: every lockfile that pins the editable mailarchiver package matches pyproject.toml.

The research name-matcher environment depends on this checkout as an editable package,
so its uv.lock records mailarchiver's version. Each prerelease bump changes that
version; a lock left behind makes `uv run --locked` in that environment fail. This
test reads the real files and fails until `make lock` refreshes them.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDITABLE_LOCKS = ("uv.lock", "research/name-matcher/uv.lock")


@pytest.mark.parametrize("lockfile", EDITABLE_LOCKS)
def test_locked_mailarchiver_version_matches_pyproject(lockfile: str) -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    packages = tomllib.loads((ROOT / lockfile).read_text(encoding="utf-8"))["package"]
    locked = [package["version"] for package in packages if package["name"] == "mailarchiver"]
    assert locked == [version], f"{lockfile} pins mailarchiver {locked}; run `make lock` after a version bump"
