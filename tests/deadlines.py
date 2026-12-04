# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Scale test failure deadlines for slow hosts without changing what tests prove.
# Every wait in this suite is event-driven: a deadline only bounds how long a
# broken run takes to report, never how long a passing run takes. Hosted Windows
# runners start processes, browsers and WebView2 several times slower than a
# developer Mac, so fixed deadlines tuned locally expire there intermittently.
# Tests wrap failure deadlines in fail_after(); MAILARCHIVER_TEST_DEADLINE_SCALE
# overrides the platform default (3 on Windows, 1 elsewhere).
"""Shared failure-deadline scaling for event-driven test waits."""
import os
import sys

DEADLINE_SCALE_ENV = "MAILARCHIVER_TEST_DEADLINE_SCALE"


def deadline_scale() -> float:
    configured = os.environ.get(DEADLINE_SCALE_ENV)
    if not configured:
        return 3.0 if sys.platform == "win32" else 1.0
    scale = float(configured)
    if not scale >= 1:
        raise ValueError(f"{DEADLINE_SCALE_ENV} must be at least 1")
    return scale


DEADLINE_SCALE = deadline_scale()


def fail_after(seconds: float) -> float:
    """Return a failure deadline scaled for the current host; never shortens one."""
    return seconds * DEADLINE_SCALE
