# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Keep ordinary scanner tests independent of definition age and public networks.
# Select the existing definition generation once for this pytest session.
# Pin its directory through the same explicit override used by development tools.
# Subprocess-based ingestion and Quit probes inherit that immutable selection.
# Automatic-refresh tests explicitly remove the pin and supply controlled resources.
# Restore the caller's environment after the session; never download test definitions.
# Standalone converter environments have no application scanner and need no pin.
# Dragging checks are bug-report diagnostics, enabled only by TEST_DRAGGING=1.
# Browser assertion deadlines follow the same host scale as other test waits.

from collections.abc import Iterator
from importlib.util import find_spec
import os

import pytest

from tests.deadlines import fail_after

PLAYWRIGHT_EXPECT_SECONDS = 5


def pytest_configure(config: pytest.Config) -> None:
    """Scale Playwright's 5 s assertion deadline on slow hosts; it only bounds failures."""
    del config
    if find_spec("playwright") is not None:
        from playwright.sync_api import expect  # pylint: disable=import-outside-toplevel
        expect.set_options(timeout=fail_after(PLAYWRIGHT_EXPECT_SECONDS) * 1000)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Keep platform and browser dragging checks explicitly opt-in."""
    if os.environ.get("TEST_DRAGGING") == "1":
        return
    skip = pytest.mark.skip(reason="set TEST_DRAGGING=1 only to reproduce a dragging bug report")
    for item in items:
        if item.get_closest_marker("dragging") is not None:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def pinned_scanner_definitions() -> Iterator[None]:
    if find_spec("mailarchiver") is None:
        yield
        return
    from mailarchiver.clamav_definitions import DATABASE_ENV, selected_definitions
    with pytest.MonkeyPatch.context() as patch:
        if not os.environ.get(DATABASE_ENV):
            try:
                definitions = selected_definitions()
            except (OSError, ValueError, OverflowError):
                # Missing-resource tests must remain runnable without installing definitions.
                pass
            else:
                patch.setenv(DATABASE_ENV, str(definitions.directory))
        yield
