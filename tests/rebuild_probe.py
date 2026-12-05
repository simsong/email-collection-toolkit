# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Run real GUI rebuild assertions inside the test's owned command boundary.
# Parent pytest waits on the command result rather than joining unbounded threads.
# Existing progress callbacks carry test-owned readiness and release events.
# Real databases, cancellation, processor replay and publication are exercised.
# A diagnostic alarm records all thread stacks before the parent's hard deadline.
# The existing supervisor reaps this process and descendants if cleanup wedges.
# This entry point is test-only and adds no application environment variable.
"""Isolated rebuild regression probes with bounded failure containment."""
from pathlib import Path
import faulthandler
import sys

import pytest

from tests.test_gui_processing import REBUILD_TEST_TIMEOUT, rebuild_cancellation_probe, rebuild_progress_probe


def main() -> None:
    case, directory = sys.argv[1:]
    with (Path(directory) / "rebuild-timeout.txt").open("w", encoding="utf-8") as trace:
        faulthandler.dump_traceback_later(REBUILD_TEST_TIMEOUT - 5, file=trace)
        try:
            with pytest.MonkeyPatch.context() as patch:
                if case == "progress":
                    rebuild_progress_probe(Path(directory), patch)
                elif case == "cancel":
                    rebuild_cancellation_probe(Path(directory), patch)
                else:
                    raise ValueError(f"Unknown rebuild probe: {case}")
        finally:
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    main()
