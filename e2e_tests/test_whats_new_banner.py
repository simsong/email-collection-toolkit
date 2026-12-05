# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Exercise the What's New banner through the shipped search page and real Python bridge.
# Typed entries replace only the shipped YAML list, so the test does not depend on
# which release highlights exist. The banner shows unseen significant entries as
# plain text; Close hides it, and Don't Show Again records application ids in
# preferences.json and archive ids in the archive's config.yaml.
"""Requirements: the What's New banner is safe text and its dismissal persists."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from e2e_tests.test_gui_processing import expose
from mailarchiver import whats_new
from mailarchiver.application import ApplicationController, ApplicationPreferencesStore
from mailarchiver.archive_config import load_archive_config
from mailarchiver.gui_app import GUI_DIRECTORY, SEARCH_BRIDGE_METHODS, GuiApi, PyWebViewApplication
from mailarchiver.whats_new import WhatsNewEntry
from tests.test_gui_service import make_gui_archive

ENTRIES = (
    WhatsNewEntry(id="app-change", since="1.0.0a1", title="New <b>tabs</b>", body="One.\n\nTwo.", significant=True),
    WhatsNewEntry(id="index-change", since="1.0.0a1", title="Rebuild needed", body="Rebuild Databases.",
                  significant=True, scope="archive"),
)


def test_dont_show_again_hides_and_records_the_banner(
    tmp_path: Path, page: Page, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Requirement: unseen entries show as text; Don't Show Again saves both scopes' dismissals."""
    monkeypatch.setattr(whats_new, "shipped_entries", lambda: ENTRIES)
    preferences = tmp_path / "preferences.json"
    preferences.write_text("{}", encoding="utf-8")
    archive = make_gui_archive(tmp_path)
    application = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(preferences)))
    api = GuiApi(archive, application=application)
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        banner = page.locator("#whats-new-banner")
        expect(banner).to_be_visible()
        expect(banner.locator("h3")).to_have_text(["New <b>tabs</b>", "Rebuild needed"])
        expect(banner.locator("b")).to_have_count(0)
        expect(banner.locator(".whats-new-entry").first.locator("p")).to_have_text(["One.", "Two."])
        # Acknowledge the real bridge's durable save while Playwright services its callbacks.
        page.evaluate("""() => {
            const dismiss = window.pywebview.api.dismiss_whats_new;
            window.pywebview.api.dismiss_whats_new = async (...args) => {
                const result = await dismiss(...args);
                console.debug('test:whats-new-saved');
                return result;
            };
        }""")
        with page.expect_console_message(lambda message: message.text == "test:whats-new-saved", timeout=30_000):
            page.locator("#whats-new-dismiss").click()
        expect(banner).to_be_hidden()
        assert load_archive_config(archive).seen_notices == ["index-change"]
        assert json.loads(preferences.read_text(encoding="utf-8"))["whats_new_dismissed"] == ["app-change"]
        page.reload()
        expect(page.locator("#search")).to_be_enabled()
        expect(banner).to_be_hidden()
    finally:
        api.close()
