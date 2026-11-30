# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Requirements: curated What's New entries reach each user and archive exactly once.

The shipped ``whats_new.yaml`` must validate. Significant application entries show
in the search-window banner until the user chooses Don't Show Again, which is
recorded in preferences.json; Close hides them for the session only. Archive
entries are tracked in each archive's config.yaml ``seen_notices``. A new user and
a new archive start with every existing entry seen, so only later releases'
entries appear. Help > What's New lists every entry for the running version.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mailarchiver import whats_new
from mailarchiver.application import ApplicationController, ApplicationPreferencesStore, create_empty_archive
from mailarchiver.archive_config import load_archive_config
from mailarchiver.gui_app import GuiApi, PyWebViewApplication, application_metadata
from mailarchiver.whats_new import WhatsNewEntry, entries_for, parse_entries, pending_entries, whats_new_html

ENTRIES = (
    WhatsNewEntry(id="old-app", since="1.0.0a1", title="Old", body="Old body.", significant=True),
    WhatsNewEntry(id="minor", since="1.0.0a2", title="Minor", body="Minor body."),
    WhatsNewEntry(id="future", since="99.0", title="Future", body="Not yet.", significant=True),
    WhatsNewEntry(id="index-format", since="1.0.0a3", title="Rebuild <now>", body="First line\nwraps.\n\nSecond.",
                  significant=True, scope="archive"),
)


def test_shipped_entries_validate_with_unique_ids() -> None:
    """Requirement: the packaged whats_new.yaml parses into typed entries with unique ids."""
    entries = whats_new.shipped_entries()
    assert entries
    assert len({entry.id for entry in entries}) == len(entries)
    assert entries_for(application_metadata().version)  # At least one entry applies to this release.


def test_duplicate_ids_and_bad_versions_are_rejected() -> None:
    """Requirement: dismissal is by id, so a reused id or an invalid version fails validation."""
    entry = "- {id: same, since: 1.0.0, title: T, body: B}\n"
    with pytest.raises(ValueError, match="duplicate"):
        parse_entries(entry * 2)
    with pytest.raises(ValueError, match="PEP 440"):
        parse_entries("- {id: bad, since: not-a-version, title: T, body: B}\n")


def test_pending_entries_follow_version_significance_scope_and_dismissal() -> None:
    """Requirement: only significant, undismissed entries of the scope at or below the running version show."""
    assert [entry.id for entry in pending_entries("1.0.0a5", set(), "application", ENTRIES)] == ["old-app"]
    assert pending_entries("1.0.0a5", {"old-app"}, "application", ENTRIES) == []
    assert [entry.id for entry in pending_entries("1.0.0a5", set(), "archive", ENTRIES)] == ["index-format"]
    assert [entry.id for entry in entries_for("1.0.0a5", ENTRIES)] == ["index-format", "minor", "old-app"]
    assert ENTRIES[3].paragraphs() == ["First line wraps.", "Second."]


def test_help_page_escapes_entry_text() -> None:
    """Requirement: Help > What's New is offline plain text; entry text cannot inject markup."""
    page = whats_new_html("Toolkit", "1.0.0a5", entries_for("1.0.0a5", ENTRIES))
    assert "Rebuild &lt;now&gt;" in page and "<now>" not in page
    assert "Applies to each archive." in page and "Future" not in page


def test_new_user_starts_with_every_entry_seen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Requirement: a first launch records existing entries as seen, so later entries are the new ones."""
    monkeypatch.setattr(whats_new, "shipped_entries", lambda: ENTRIES)
    path = tmp_path / "preferences.json"
    controller = ApplicationController(ApplicationPreferencesStore(path))
    assert controller.preferences.whats_new_dismissed == ["old-app", "minor", "future"]
    controller.dismiss_whats_new(["minor"])  # Already seen: nothing to save.
    assert not path.exists()
    controller.configure_drag_format("zip")
    assert json.loads(path.read_text(encoding="utf-8"))["whats_new_dismissed"] == ["old-app", "minor", "future"]


def test_dont_show_again_persists_and_close_lasts_one_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Requirement: Don't Show Again is saved in preferences; Close hides the banner until relaunch."""
    monkeypatch.setattr(whats_new, "shipped_entries", lambda: ENTRIES)
    monkeypatch.setattr("mailarchiver.gui_app.application_metadata",
                        lambda: application_metadata().model_copy(update={"version": "1.0.0a5"}))
    path = tmp_path / "preferences.json"
    path.write_text("{}", encoding="utf-8")  # An existing user from before these entries.
    archive = tmp_path / "archive"
    create_empty_archive(archive)
    assert load_archive_config(archive).seen_notices == ["index-format"]  # New archives start seen.
    (archive / "config.yaml").unlink()  # Model an archive created before the index-format entry.

    application = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(path)))
    api = GuiApi(archive, tmp_path / "temporary", application=application)
    assert [entry["id"] for entry in api.status()["whats_new"]] == ["old-app", "index-format"]
    assert [entry["id"] for entry in GuiApi(None, tmp_path / "empty", application=application).status()["whats_new"]] == [
        "old-app"]

    assert api.dismiss_whats_new(["old-app", "index-format"], False)
    assert api.status()["whats_new"] == []
    relaunched = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(path)))
    api = GuiApi(archive, tmp_path / "temporary", application=relaunched)
    assert [entry["id"] for entry in api.status()["whats_new"]] == ["old-app", "index-format"]

    assert api.dismiss_whats_new(["old-app", "index-format"], True)
    assert json.loads(path.read_text(encoding="utf-8"))["whats_new_dismissed"] == ["old-app"]
    assert load_archive_config(archive).seen_notices == ["index-format"]
    relaunched = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(path)))
    assert GuiApi(archive, tmp_path / "temporary", application=relaunched).status()["whats_new"] == []
