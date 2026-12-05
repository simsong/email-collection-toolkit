# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Verify that dragging diagnostics run only after an explicit bug-report opt-in.
# Real isolated pytest children load the project's collection policy unchanged.
# Tiny marked fixtures record execution without moving the desktop pointer.
# Normal tests must still run when dragging is disabled or given a non-1 value.
# The native Windows probe must skip before touching any platform UI objects.
# These checks validate test selection, not application drag-and-drop behavior.
"""Requirements: dragging diagnostics require exactly TEST_DRAGGING=1."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.test_python_reader_native import DesktopResult, check_windows_file_drag

ROOT = Path(__file__).parents[1]
DRAGGING_ENV = "TEST_DRAGGING"
PROBE = """# Exercise actual collection gating in a disposable test module.
# The ordinary case always records its execution beside this source.
# The marked case records execution only when the real policy permits it.
# No desktop gestures or application services are simulated here.
# The parent verifies both skip reporting and the resulting files.
from pathlib import Path
import pytest

def test_regular():
    Path(__file__).with_name('regular').touch()

@pytest.mark.dragging
def test_dragging():
    Path(__file__).with_name('dragging').touch()
"""


@pytest.mark.parametrize("value", [None, "0", "true", "1"])
def test_dragging_marker_requires_explicit_opt_in(tmp_path: Path, value: str | None) -> None:
    """The real pytest hook skips marked cases by default while preserving normal coverage."""
    probe = tmp_path / "test_probe.py"
    probe.write_text(PROBE, encoding="utf-8")
    environment = os.environ.copy()
    environment.pop(DRAGGING_ENV, None)
    if value is not None:
        environment[DRAGGING_ENV] = value
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-c", str(ROOT / "pyproject.toml"),
                             "--confcutdir", str(tmp_path), "-p", "conftest", str(probe)],
                            cwd=ROOT, env=environment, capture_output=True, text=True, check=False, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "regular").exists()
    assert (tmp_path / "dragging").exists() == (value == "1")
    assert ("2 passed" if value == "1" else "1 passed, 1 skipped") in result.stdout


@pytest.mark.parametrize("value", [None, "0", "true"])
def test_native_drag_probe_skips_before_platform_access(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                       capsys: pytest.CaptureFixture[str], value: str | None) -> None:
    """Default native acceptance reports the gesture as skipped without touching UI state."""
    monkeypatch.delenv(DRAGGING_ENV, raising=False)
    if value is not None:
        monkeypatch.setenv(DRAGGING_ENV, value)
    assert not check_windows_file_drag(None, None, lambda _phase: None, tmp_path)
    assert "SKIPPED dragging" in capsys.readouterr().out
    assert DesktopResult(passed=True).dragging == "skipped"
