# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Curated What's New entries shipped with the application.

Purpose: Decide which release highlights a user or an archive has not yet seen.

How it works:
``whats_new.yaml`` is packaged beside this module and validated into typed entries.
Application-scope entries are dismissed once per user (``preferences.json``);
archive-scope entries are dismissed per archive in its ``config.yaml``
``seen_notices`` list. Only significant entries raise the search-window banner;
Help > What's New lists every entry for the running version, newest first.

Fundamental dependents:

- ``gui_app``: the search-window banner and Help > What's New window.
- ``application``: new archives and new preferences start with every entry seen.
"""

from __future__ import annotations

from functools import cache
from html import escape
from pathlib import Path
from typing import Literal

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from yaml import safe_load

from .archive_config import load_archive_config, save_archive_config

WHATS_NEW_PATH = Path(__file__).with_name("whats_new.yaml")
WhatsNewScope = Literal["application", "archive"]


class WhatsNewEntry(BaseModel):
    """One curated release highlight."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    since: str
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    significant: bool = False
    scope: WhatsNewScope = "application"

    @field_validator("since")
    @classmethod
    def valid_version(cls, value: str) -> str:
        try:
            Version(value)
        except InvalidVersion as error:
            raise ValueError(f"since is not a PEP 440 version: {value!r}") from error
        return value

    def applies_to(self, version: str) -> bool:
        return Version(self.since) <= Version(version)

    def paragraphs(self) -> list[str]:
        """Plain-text paragraphs; single newlines inside a paragraph are wrapping only."""
        return [" ".join(block.split()) for block in self.body.strip().split("\n\n") if block.strip()]


ENTRIES_ADAPTER = TypeAdapter(list[WhatsNewEntry])


def parse_entries(text: str) -> tuple[WhatsNewEntry, ...]:
    """Validate the YAML list; ids must be unique because dismissal is recorded by id."""
    value = safe_load(text)
    entries = tuple(ENTRIES_ADAPTER.validate_python([] if value is None else value))
    ids = [entry.id for entry in entries]
    duplicates = sorted({entry_id for entry_id in ids if ids.count(entry_id) > 1})
    if duplicates:
        raise ValueError(f"duplicate What's New ids: {', '.join(duplicates)}")
    return entries


@cache
def shipped_entries() -> tuple[WhatsNewEntry, ...]:
    return parse_entries(WHATS_NEW_PATH.read_text(encoding="utf-8"))


def entries_for(version: str, entries: tuple[WhatsNewEntry, ...] | None = None) -> list[WhatsNewEntry]:
    """Every entry the running version includes, newest version first."""
    selected = [entry for entry in (shipped_entries() if entries is None else entries) if entry.applies_to(version)]
    return sorted(selected, key=lambda entry: Version(entry.since), reverse=True)


def entry_ids(scope: WhatsNewScope, entries: tuple[WhatsNewEntry, ...] | None = None) -> list[str]:
    """Ids to mark seen for a new user (application) or a new archive (archive)."""
    return [entry.id for entry in (shipped_entries() if entries is None else entries) if entry.scope == scope]


def pending_entries(version: str, dismissed: set[str], scope: WhatsNewScope,
                    entries: tuple[WhatsNewEntry, ...] | None = None) -> list[WhatsNewEntry]:
    """Significant entries of one scope that the user or archive has not dismissed."""
    return [entry for entry in entries_for(version, entries)
            if entry.significant and entry.scope == scope and entry.id not in dismissed]


def archive_seen(archive: Path) -> set[str]:
    return set(load_archive_config(archive).seen_notices)


def mark_archive_seen(archive: Path, ids: list[str]) -> None:
    """Record archive-scope dismissals in config.yaml; the caller holds the writer lease."""
    config = load_archive_config(archive)
    seen = list(config.seen_notices)
    added = [entry_id for entry_id in ids if entry_id not in seen]
    if added:
        config.seen_notices = seen + added
        save_archive_config(archive, config)


def whats_new_html(application_name: str, version: str, entries: list[WhatsNewEntry]) -> str:
    """Offline Help > What's New page; every entry is escaped plain text."""
    sections = []
    for entry in entries:
        note = '<p class="scope">Applies to each archive.</p>' if entry.scope == "archive" else ""
        body = "".join(f"<p>{escape(paragraph)}</p>" for paragraph in entry.paragraphs())
        sections.append(f'<section><h2>{escape(entry.title)}</h2>'
                        f'<p class="since">Version {escape(entry.since)}</p>{note}{body}</section>')
    content = "".join(sections) or "<p>No release highlights for this version.</p>"
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            "<title>What's New</title>"
            '<style>body{margin:24px;font:14px/1.45 -apple-system,"Segoe UI",sans-serif;color:CanvasText;'
            'background:Canvas}h1{font-size:22px}h2{font-size:16px;margin:22px 0 2px}'
            '.since,.scope{margin:0;color:GrayText;font-size:12px}section{max-width:44em}</style>'
            f"<body><h1>What's New in {escape(application_name)} {escape(version)}</h1>{content}</body></html>")
