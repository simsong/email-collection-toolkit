# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Human-editable, per-archive operational configuration.

Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.


Purpose: Persist validated per-archive operational settings without credentials.

How it works:
Read supported YAML versions and atomically save owner, plugin and nonsecret IMAP
configuration.

Fundamental dependents:

- ``document_options``: import defaults depend on the saved owner rules.
- ``imap_source``: saved account definitions identify remote acquisition settings.
"""

from __future__ import annotations

import copy
import os
from functools import lru_cache
from pathlib import Path
import tempfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator
from yaml import YAMLError, safe_dump, safe_load

from .standalone_verify import open_shared_text
from .owner_rules import OwnerRules
from .imap_models import ImapAccount
from .mbox import DEFAULT_MBOX_MAX_BYTES
from .configuration_diagnostics import ConfigurationError

ARCHIVE_CONFIG_FILENAME = "config.yaml"


class LocalSource(BaseModel):
    """A local directory or file this archive imports from (Sources tab, Rescan Imports…)."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^local-[0-9a-f]{16}$")
    path: str = Field(min_length=1)
    enabled: bool = True


class ArchiveConfig(BaseModel):
    """Settings that describe how the application should open an archive."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)
    version: Literal[1, 2, 3, 4] = 2
    last_import_directory: Path | None = None
    owner: OwnerRules | None = None
    mbox_max_bytes: int = Field(default=DEFAULT_MBOX_MAX_BYTES, gt=0, strict=True)
    plugins: dict[str, dict[str, JsonValue]] = Field(default_factory=dict)
    imap_sources: list[ImapAccount] = Field(default_factory=list, exclude_if=lambda value: not value)
    local_sources: list[LocalSource] = Field(default_factory=list, exclude_if=lambda value: not value)
    # Archive-scope What's New ids this archive has dismissed (see whats_new.yaml).
    seen_notices: list[str] = Field(default_factory=list, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def unique_imap_ids(self) -> ArchiveConfig:
        if len({source.id for source in self.imap_sources}) != len(self.imap_sources):
            raise ValueError("IMAP source IDs must be unique within an archive")
        return self


def config_path(archive: Path) -> Path:
    return archive / ARCHIVE_CONFIG_FILENAME


@lru_cache(maxsize=8)
def _parse_yaml_text(text: str) -> object:
    return safe_load(text)


def parse_yaml_cached(text: str) -> object:
    """Parse YAML, reusing the result for identical text.

    Processors read their configuration once per invocation, and YAML parsing
    was about 8% of import time. Keying on the full text (not file metadata)
    means any change to the file is always seen. Callers get a private copy.
    """
    return copy.deepcopy(_parse_yaml_text(text))


def load_archive_config(archive: Path) -> ArchiveConfig:
    path = config_path(archive)
    try:
        with open_shared_text(path) as source:
            value = parse_yaml_cached(source.read())
        return ArchiveConfig.model_validate({} if value is None else value)
    except FileNotFoundError:
        return ArchiveConfig()
    except (OSError, ValueError, TypeError, YAMLError) as error:
        raise ConfigurationError.from_error(path, error, "archive") from None


def save_archive_config(archive: Path, config: ArchiveConfig) -> None:
    """Atomically write readable YAML beside the archive's operational state."""
    archive.mkdir(parents=True, exist_ok=True)
    config.version = 4 if config.local_sources else 3 if config.imap_sources else 2
    path = config_path(archive)
    descriptor, temporary = tempfile.mkstemp(prefix=".config-", dir=archive)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            safe_dump(config.model_dump(mode="json"), output, sort_keys=False, allow_unicode=True)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def remember_import_directory(archive: Path, selected: list[Path]) -> Path | None:
    """Persist the directory represented by the last source selection."""
    if not selected:
        return None
    first = selected[0]
    candidate = first if first.is_dir() else first.parent
    config = load_archive_config(archive)
    if config.last_import_directory != candidate.absolute():
        config.last_import_directory = candidate.absolute()
        save_archive_config(archive, config)
    return config.last_import_directory


def import_directory(archive: Path) -> Path:
    """Return a usable picker start directory, falling back beside the archive."""
    config = load_archive_config(archive)
    candidate = config.last_import_directory
    if candidate is not None and candidate.is_dir():
        return candidate
    return archive.parent
