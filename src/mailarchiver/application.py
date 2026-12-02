# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Document and window ownership for the cross-platform desktop application.

Purpose: Own archive documents, logical windows and desktop lifecycle state.

How it works:
Validate/create archives and coordinate documents, preferences and import ownership
independently of native widgets.

Fundamental dependents:

- ``gui_app``: native windows and menus follow this document controller.
- ``imap_cli``: archive creation and validation share these document rules.
"""

from __future__ import annotations

import os
import sqlite3
import stat
import sys
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

from threading import Event, RLock
from typing import Literal
from uuid import uuid4

from .standalone_verify import read_shared_text
from .change_signal import ChangeEvent
from pydantic import BaseModel, ConfigDict, Field

from .sqlite_paths import sqlite_uri

from .owner_rules import OwnerRules
from .identity import application_data_directory

from .bagit import initialize_bag
from .catalog import PROCESSING_DATABASE, create_catalog, create_search, validate_catalog, validate_search, validate_processing
from .writer_lock import ArchiveBusyError, WriterLease
from .updates import UpdateChannel, default_channel
from .worker_preferences import WorkerPreferences, validate_workers
from .imap_preferences import DEFAULT_IMAP_CONNECTIONS, ImapConnectionLimit, validate_imap_connections

APPLICATION_PREFERENCES_VERSION = 4
RECENT_ARCHIVE_LIMIT = 10


class InvalidArchiveError(ValueError):
    """An archive path failed document validation or required crash recovery."""


MultiMessageFormat = Literal["mbox", "zip"]
MULTI_MESSAGE_FORMATS: tuple[MultiMessageFormat, ...] = ("mbox", "zip")


class ApplicationPreferences(BaseModel):
    """Discardable, versioned state stored outside every archive."""

    version: Literal[1, 2, 3, 4] = APPLICATION_PREFERENCES_VERSION
    last_archive: Path | None = None
    recent_archives: list[Path] = Field(default_factory=list, max_length=RECENT_ARCHIVE_LIMIT)
    update_channel: UpdateChannel | None = None
    automatic_update_checks: bool = True
    workers: WorkerPreferences = Field(default_factory=WorkerPreferences)
    imap_connections: ImapConnectionLimit = DEFAULT_IMAP_CONNECTIONS
    # How dragging two or more messages out of a search window packages them.
    multi_message_drag_format: MultiMessageFormat = "mbox"
    # Application-scope What's New ids the user chose Don't show again for.
    whats_new_dismissed: list[str] = Field(default_factory=list)


class ApplicationPreferencesStore:
    """Atomically maintain application document preferences."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or application_preferences_path()

    def read(self) -> ApplicationPreferences:
        if not self.path.exists():
            # A new user has nothing to catch up on: every shipped entry starts seen.
            # The baseline is saved with the first preference write (such as opening an archive).
            from .whats_new import entry_ids  # pylint: disable=import-outside-toplevel
            return ApplicationPreferences(whats_new_dismissed=entry_ids("application"))
        return ApplicationPreferences.model_validate_json(read_shared_text(self.path))

    def write(self, preferences: ApplicationPreferences) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=".application-preferences-",
                delete=False,
            ) as output:
                temporary = output.name
                output.write(preferences.model_dump_json(indent=2) + "\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)


def configured_workers(command_line: int | None = None, store: ApplicationPreferencesStore | None = None) -> int:
    """An explicit launch value wins; missing/invalid discardable settings use half CPUs."""
    if command_line is not None:
        return validate_workers(command_line)
    try:
        preferences = (store or ApplicationPreferencesStore()).read().workers
    except (OSError, ValueError):
        preferences = WorkerPreferences()
    return preferences.resolve()


def configured_imap_connections(store: ApplicationPreferencesStore | None = None) -> int:
    """Resolve the per-account acquisition budget without changing processing workers."""
    try:
        return (store or ApplicationPreferencesStore()).read().imap_connections
    except (OSError, ValueError):
        return DEFAULT_IMAP_CONNECTIONS


def validate_source_destination(source: Path, destination: Path) -> None:
    """Reject filesystem aliases/containment before any destination state is created."""
    source = source.expanduser().resolve(strict=True)
    destination = destination.expanduser().resolve()
    destination_contains_source = destination.exists() and any(
        destination.samefile(parent) for parent in (source, *source.parents)
    )
    source_contains_destination = any(
        parent.exists() and source.samefile(parent) for parent in (destination, *destination.parents)
    )
    if destination_contains_source or source_contains_destination:
        raise ValueError("Choose separate source and archive folders; neither may contain the other.")


def validate_ingest_paths(roots: list[str], destination: Path) -> None:
    """Validate existing local sources before either host creates writer/settings state."""
    for root in roots:
        if "://" not in root and Path(root).exists():
            validate_source_destination(Path(root), destination)


class SetupSelection(BaseModel):
    """The two explicitly selected setup folders; validation never writes to them."""

    source: Path
    destination: Path

    def validate_paths(self) -> None:
        source = self.source.expanduser().resolve(strict=True)
        destination = self.destination.expanduser().resolve()
        if not source.is_dir():
            raise ValueError("Select a root folder containing mail to import.")
        validate_source_destination(source, destination)


class ArchiveDescriptor(BaseModel):
    """Stable identity plus the user-visible spelling of one archive path."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    identity: str
    display_path: Path | None = None
    canonical_path: Path | None = None
    untitled: bool = False


class IngestJob(BaseModel):
    """One operation shared by every window on an archive document."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    operation_id: str
    owner_window_id: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    kind: Literal["ingest", "content"] = "ingest"
    stop: Event = Field(default_factory=ChangeEvent, exclude=True)
    finished: Event = Field(default_factory=Event, exclude=True)


class IngestCompletion(BaseModel):
    """The owner and refresh targets captured when an operation releases its reservation."""

    model_config = ConfigDict(frozen=True)
    owner_window_id: str
    refresh_window_ids: tuple[str, ...]


class WindowGeometry(BaseModel):
    x: int | None = None
    y: int | None = None
    width: int = Field(default=1400, ge=320)
    height: int = Field(default=900, ge=240)


class SearchWindow(BaseModel):
    """Independent search-window state with a lifetime-stable document binding."""

    model_config = ConfigDict(validate_assignment=True)

    window_id: str = Field(default_factory=lambda: uuid4().hex)
    document_id: str
    query: str = ""
    sort_by: Literal["date", "subject", "sender"] = "date"
    sort_direction: Literal["ascending", "descending"] = "descending"
    selected_message: int | None = None
    mailbox_selections: list[str] = Field(default_factory=list)
    geometry: WindowGeometry = Field(default_factory=WindowGeometry)


class StartupResult(BaseModel):
    """Logical windows and nonfatal launch diagnostics for the GUI host."""

    windows: list[SearchWindow]
    errors: list[str] = Field(default_factory=list)
    # Existing search windows to raise because their archive was already open.
    focused: list[SearchWindow] = Field(default_factory=list)


def application_preferences_path() -> Path:
    """Return a packaged-app-safe per-user preference path on each platform."""
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
        return application_data_directory(root) / "preferences.json"
    elif os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return application_data_directory(root) / "preferences.json"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        application = "mailarchiver"
    return root / application / "preferences.json"


def archive_from_selection(path: Path) -> Path:
    """Resolve a selected archive member to its nearest enclosing archive root."""
    selected = Path(os.path.abspath(path.expanduser()))
    if not selected.exists():
        return selected
    directory = selected if selected.is_dir() else selected.parent
    for candidate in (directory, *directory.parents):
        # Stop at a damaged archive too: validation must report that archive's
        # problem instead of accidentally opening a different enclosing one.
        if candidate.suffix.casefold() == ".mailarchive" or any(
            (candidate / name).is_file() for name in ("archive.sqlite3", "search.sqlite3")
        ):
            return candidate
    if selected.is_file():
        raise InvalidArchiveError(f"selected file is not inside a mail archive: {selected}")
    return selected


def validate_archive(path: Path, *, recover: bool = False) -> tuple[Path, Path, str]:
    """Validate read-only; GUI Open may request lease-protected hot-journal recovery."""
    display = Path(os.path.abspath(path.expanduser()))
    if not display.is_dir():
        raise InvalidArchiveError(f"archive does not exist or is not a directory: {display}")
    missing = [name for name in ("archive.sqlite3", "search.sqlite3") if not (display / name).is_file()]
    if missing:
        raise InvalidArchiveError(f"archive is missing {', '.join(missing)}: {display}")
    canonical = display.resolve(strict=True)
    validators = [("archive.sqlite3", validate_catalog), ("search.sqlite3", validate_search)]
    if (canonical / PROCESSING_DATABASE).exists() or (canonical / PROCESSING_DATABASE).is_symlink():
        validators.append((PROCESSING_DATABASE, validate_processing))
    for name, _validate in validators:
        metadata = (canonical / name).lstat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise InvalidArchiveError(f"archive database must be a regular file with one link: {name}")
    metadata = canonical.stat()
    identity = f"{metadata.st_dev}:{metadata.st_ino}"
    try:
        for name, validate in validators:
            try:
                validate(canonical / name)
            except sqlite3.OperationalError as error:
                if not recover or error.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                    raise
                with WriterLease.acquire(canonical, identity, "recover SQLite journal", uuid4().hex, version("mailarchiver")):
                    # Recovery may write database sidecars. Reject aliases before
                    # allowing SQLite to touch any of these archive-owned paths.
                    for suffix in ("", "-journal", "-wal", "-shm"):
                        candidate = canonical / (name + suffix)
                        if candidate.exists() or candidate.is_symlink():
                            info = candidate.lstat()
                            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                                raise InvalidArchiveError(f"unsafe SQLite recovery path: {candidate.name}")
                    database = sqlite3.connect(sqlite_uri(canonical / name, mode="rw"), uri=True)
                    try:
                        database.execute("SELECT count(*) FROM sqlite_schema").fetchone()
                    finally:
                        database.close()
                    validate(canonical / name)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        raise InvalidArchiveError(f"archive databases are invalid: {display}: {error}") from error
    return display, canonical, identity


def create_empty_archive(path: Path, *, owner_rules: OwnerRules | None = None) -> ArchiveDocument:
    """Initialize a selected new or empty destination while holding its writer lease."""
    display = Path(os.path.abspath(path.expanduser()))
    if display.is_symlink() or (display.exists() and not display.is_dir()):
        raise InvalidArchiveError(f"new archive destination is not a directory: {display}")
    if display.exists() and any(display.iterdir()):
        if (display / "archive.sqlite3").is_file() and (display / "search.sqlite3").is_file():
            raise InvalidArchiveError(f"archive already exists; use Open instead: {display}")
        raise InvalidArchiveError(f"new archive destination is not empty: {display}")
    canonical = display.resolve()
    identity = os.path.normcase(str(canonical))
    lease = WriterLease.acquire(
        canonical,
        identity,
        "create archive",
        uuid4().hex,
        version("mailarchiver"),
        create=True,
    )
    try:
        if any(entry.name != "status" for entry in canonical.iterdir()):
            raise InvalidArchiveError(f"new archive destination is not empty: {display}")
        initialize_bag(canonical)
        create_catalog(canonical / "archive.sqlite3").close()
        create_search(canonical / "search.sqlite3").close()
        from .archive_config import ArchiveConfig, save_archive_config  # pylint: disable=import-outside-toplevel
        from .whats_new import entry_ids  # pylint: disable=import-outside-toplevel
        # Archive-scope What's New notices describe changes to existing archives,
        # so a new archive starts with all of them seen.
        seen = entry_ids("archive")
        if owner_rules is not None or seen:
            save_archive_config(canonical, ArchiveConfig(owner=owner_rules, seen_notices=seen))
    finally:
        lease.release()
    return ArchiveDocument.open(display)


class ArchiveDocument:
    """Shared lifecycle and write state for every window on one archive."""

    def __init__(self, descriptor: ArchiveDescriptor) -> None:
        self.descriptor = descriptor
        self._window_ids: set[str] = set()
        self._child_window_ids: set[str] = set()
        self._ingest_job: IngestJob | None = None
        self._writer_lease: WriterLease | None = None
        self._generation = 0
        self._lock = RLock()

    @classmethod
    def open(cls, path: Path) -> ArchiveDocument:
        display, canonical, identity = validate_archive(path, recover=True)
        digest = sha256(identity.encode("utf-8")).hexdigest()[:20]
        return cls(
            ArchiveDescriptor(
                document_id=f"archive-{digest}",
                identity=identity,
                display_path=display,
                canonical_path=canonical,
            )
        )

    @classmethod
    def untitled(cls) -> ArchiveDocument:
        identifier = uuid4().hex
        return cls(
            ArchiveDescriptor(
                document_id=f"untitled-{identifier}", identity=f"untitled:{identifier}", untitled=True
            )
        )

    @property
    def path(self) -> Path | None:
        return self.descriptor.canonical_path

    @property
    def display_path(self) -> Path | None:
        return self.descriptor.display_path

    @property
    def window_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._window_ids)

    @property
    def child_window_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._child_window_ids)

    @property
    def ingest_job(self) -> IngestJob | None:
        with self._lock:
            return self._ingest_job

    def has_job(self, kind: str | None = None, *, blocking: bool = True) -> bool | None:
        """Return unknown when a nonblocking shutdown probe cannot inspect this job."""
        if not self._lock.acquire(blocking=blocking):
            return None
        try:
            return self._ingest_job is not None and (kind is None or self._ingest_job.kind == kind)
        finally:
            self._lock.release()

    @property
    def generation(self) -> int:
        with self._lock:
            return self._generation

    def attach_window(self, window_id: str) -> None:
        with self._lock:
            self._window_ids.add(window_id)

    def detach_window(self, window_id: str) -> None:
        with self._lock:
            job = self._ingest_job
            if job is not None and job.owner_window_id == window_id:
                replacement = next((item for item in self._window_ids if item != window_id), None)
                if replacement is None:
                    raise ArchiveBusyError("the last window running Import cannot close until Import finishes")
                self._ingest_job = job.model_copy(update={"owner_window_id": replacement})
            self._window_ids.discard(window_id)

    def attach_child_window(self, window_id: str) -> None:
        with self._lock:
            self._child_window_ids.add(window_id)

    def detach_child_window(self, window_id: str) -> None:
        with self._lock:
            self._child_window_ids.discard(window_id)

    def begin_ingest(self, job: IngestJob, lease: WriterLease) -> None:
        """Publish an ingest only after issue 70's cross-process lease is held."""
        with self._lock:
            if self.descriptor.untitled:
                raise ValueError("save an untitled archive before importing")
            if not lease.acquired or lease.archive_identity != self.descriptor.identity:
                raise ValueError("an acquired writer lease for this archive is required")
            if self._ingest_job is not None:
                raise ArchiveBusyError(f"archive already has ingest {self._ingest_job.operation_id}")
            self._ingest_job = job
            self._writer_lease = lease

    def finish_ingest(self, operation_id: str, *, published: bool) -> IngestCompletion:
        """Capture ownership and refresh targets atomically with clearing the matching job."""
        with self._lock:
            if self._ingest_job is None or self._ingest_job.operation_id != operation_id:
                raise ValueError(f"archive has no ingest {operation_id}")
            owner_window_id = self._ingest_job.owner_window_id
            self._ingest_job = None
            lease, self._writer_lease = self._writer_lease, None
            if lease is not None:
                lease.release()
            if published:
                self._generation += 1
            return IngestCompletion(owner_window_id=owner_window_id,
                                    refresh_window_ids=tuple(self._window_ids) if published else ())

    def releasable(self) -> bool:
        with self._lock:
            return not self._window_ids and not self._child_window_ids and self._ingest_job is None


class ApplicationController:
    """Own archive sessions, logical windows, preferences, and active routing."""

    def __init__(self, preferences: ApplicationPreferencesStore | None = None) -> None:
        self.preferences_store = preferences or ApplicationPreferencesStore()
        self._documents: dict[str, ArchiveDocument] = {}
        self._documents_by_identity: dict[str, ArchiveDocument] = {}
        self._windows: dict[str, SearchWindow] = {}
        self._active_window_id: str | None = None
        self._lock = RLock()
        self.preference_error: str | None = None
        try:
            self._preferences = self.preferences_store.read()
        except (OSError, ValueError) as error:
            self._preferences = ApplicationPreferences()
            self.preference_error = f"Could not read application preferences: {error}"

    @property
    def preferences(self) -> ApplicationPreferences:
        with self._lock:
            return self._preferences.model_copy(deep=True)

    def configure_updates(self, channel: UpdateChannel, automatic_checks: bool, *, strict: bool = False) -> None:
        """Persist update choices outside archives without resetting document preferences."""
        self.configure_preferences(channel, automatic_checks, strict=strict)

    def configure_preferences(self, channel: UpdateChannel | None, automatic_checks: bool,
                              workers: WorkerPreferences | None = None, imap_connections: int | None = None,
                              *, strict: bool = False) -> None:
        """Commit panel choices together; a CLI override supplies no replacement worker choice."""
        if workers is not None:
            workers.validate_limit()
        if imap_connections is not None:
            validate_imap_connections(imap_connections)
        with self._lock:
            previous = self._preferences.model_copy(deep=True)
            self._preferences.update_channel = channel
            self._preferences.automatic_update_checks = automatic_checks
            if workers is not None:
                self._preferences.workers = workers.model_copy(deep=True)
            if imap_connections is not None:
                self._preferences.imap_connections = imap_connections
            self._preferences.version = APPLICATION_PREFERENCES_VERSION
            self._write_preferences()
            if strict and self.preference_error:
                self._preferences = previous
                raise OSError(self.preference_error)

    def dismiss_whats_new(self, ids: list[str]) -> None:
        """Record Don't show again for application-scope What's New entries."""
        with self._lock:
            added = [entry_id for entry_id in ids if entry_id not in self._preferences.whats_new_dismissed]
            if added:
                self._preferences.whats_new_dismissed = [*self._preferences.whats_new_dismissed, *added]
                self._write_preferences()

    def configure_drag_format(self, value: MultiMessageFormat, *, strict: bool = False) -> None:
        """Save how dragging several messages packages them (MBOX or ZIP of .eml)."""
        if value not in MULTI_MESSAGE_FORMATS:
            raise ValueError(f"unknown multi-message drag format {value!r}")
        with self._lock:
            previous = self._preferences.model_copy(deep=True)
            self._preferences.multi_message_drag_format = value
            self._write_preferences()
            if strict and self.preference_error:
                self._preferences = previous
                raise OSError(self.preference_error)

    def initialize_updates(self, installed_version: str) -> UpdateChannel:
        """Migrate an unset choice once, using the installed release's track."""
        channel = self._preferences.update_channel or default_channel(installed_version)
        if self._preferences.update_channel is None or self._preferences.version != APPLICATION_PREFERENCES_VERSION:
            self.configure_updates(channel, self._preferences.automatic_update_checks)
        return channel

    @property
    def active_window(self) -> SearchWindow | None:
        with self._lock:
            return self._windows.get(self._active_window_id or "")

    @property
    def active_document(self) -> ArchiveDocument | None:
        window = self.active_window
        return self._documents.get(window.document_id) if window else None

    def document(self, document_id: str) -> ArchiveDocument:
        try:
            return self._documents[document_id]
        except KeyError as error:
            raise ValueError(f"unknown archive document {document_id}") from error

    def new_document(self) -> ArchiveDocument:
        document = ArchiveDocument.untitled()
        with self._lock:
            self._documents[document.descriptor.document_id] = document
        return document

    def create_document(self, path: Path) -> ArchiveDocument:
        """Create a selected empty archive and register it as the current document."""
        candidate = create_empty_archive(path)
        with self._lock:
            self._documents[candidate.descriptor.document_id] = candidate
            self._documents_by_identity[candidate.descriptor.identity] = candidate
            self._record_recent(candidate)
        return candidate

    def open_document(self, path: Path) -> ArchiveDocument:
        candidate = ArchiveDocument.open(archive_from_selection(path))
        with self._lock:
            document = self._documents_by_identity.get(candidate.descriptor.identity)
            if document is None:
                document = candidate
                self._documents[document.descriptor.document_id] = document
                self._documents_by_identity[document.descriptor.identity] = document
            self._record_recent(document)
            return document

    def open_recent_document(self, path: Path) -> ArchiveDocument:
        try:
            return self.open_document(path)
        except InvalidArchiveError:
            self._forget_recent(path)
            raise

    def existing_search_window(self, document: ArchiveDocument) -> SearchWindow | None:
        """Return the window Open should raise for an already-open archive.

        Prefer the active window when it shows this document, otherwise the
        most recently created one, so reopening never spawns a duplicate.
        """
        with self._lock:
            active = self._windows.get(self._active_window_id or "")
            if active is not None and active.document_id == document.descriptor.document_id:
                return active
            return next(
                (window for window in reversed(self._windows.values())
                 if window.document_id == document.descriptor.document_id),
                None,
            )

    def open_document_window(self, path: Path, *, recent: bool = False) -> tuple[SearchWindow, bool]:
        """Open an archive for File Open or an OS open event.

        Returns the window to show and whether it is new. An archive that
        already has a search window reuses (and activates) that window.
        """
        document = self.open_recent_document(path) if recent else self.open_document(path)
        existing = self.existing_search_window(document)
        if existing is not None:
            return self.activate_window(existing.window_id), False
        return self.new_search_window(document), True

    def new_search_window(self, document: ArchiveDocument | None = None) -> SearchWindow:
        target = document or self.active_document
        if target is None:
            raise ValueError("no active archive document")
        window = SearchWindow(document_id=target.descriptor.document_id)
        with self._lock:
            self._windows[window.window_id] = window
            target.attach_window(window.window_id)
            self._active_window_id = window.window_id
        return window

    def activate_window(self, window_id: str) -> SearchWindow:
        with self._lock:
            try:
                window = self._windows[window_id]
            except KeyError as error:
                raise ValueError(f"unknown search window {window_id}") from error
            self._active_window_id = window_id
            return window

    def close_window(self, window_id: str) -> ArchiveDocument:
        with self._lock:
            try:
                window = self._windows[window_id]
            except KeyError as error:
                raise ValueError(f"unknown search window {window_id}") from error
            document = self._documents[window.document_id]
            document.detach_window(window_id)
            self._windows.pop(window_id)
            if self._active_window_id == window_id:
                self._active_window_id = next(reversed(self._windows), None)
            self._release_if_unused(document)
            return document

    def can_close_window(self, window_id: str) -> bool:
        """Keep an active ingest's last search window open; siblings may close."""
        with self._lock:
            window = self._windows.get(window_id)
            if window is None:
                return False
            document = self._documents[window.document_id]
            job = document.ingest_job
            return job is None or job.owner_window_id != window_id or len(document.window_ids) > 1

    def windows(self) -> tuple[SearchWindow, ...]:
        """Return logical search windows in stable creation order."""
        with self._lock:
            return tuple(self._windows.values())

    def documents(self) -> tuple[ArchiveDocument, ...]:
        """Return live archive documents in stable creation order."""
        with self._lock:
            return tuple(self._documents.values())

    def has_jobs(self, kind: str | None = None, *, blocking: bool = True) -> bool | None:
        """Probe document jobs without treating contended state as an idle application."""
        if not self._lock.acquire(blocking=blocking):
            return None
        try:
            for document in self._documents.values():
                active = document.has_job(kind, blocking=blocking)
                if active is not False:
                    return active
            return False
        finally:
            self._lock.release()

    def import_document(self) -> ArchiveDocument:
        document = self.active_document
        if document is None or document.descriptor.untitled:
            raise ValueError("save and activate an archive before importing")
        if document.ingest_job is not None:
            raise ArchiveBusyError(f"archive already has ingest {document.ingest_job.operation_id}")
        return document

    def begin_ingest(self, document_id: str, job: IngestJob, lease: WriterLease) -> None:
        self.document(document_id).begin_ingest(job, lease)

    def finish_ingest(self, document_id: str, operation_id: str, *, published: bool) -> IngestCompletion:
        document = self.document(document_id)
        completion = document.finish_ingest(operation_id, published=published)
        with self._lock:
            self._release_if_unused(document)
        return completion

    def attach_child_window(self, document_id: str, window_id: str) -> None:
        self.document(document_id).attach_child_window(window_id)

    def close_child_window(self, document_id: str, window_id: str) -> None:
        document = self.document(document_id)
        document.detach_child_window(window_id)
        with self._lock:
            self._release_if_unused(document)

    def handle_open_documents(self, paths: tuple[Path, ...]) -> StartupResult:
        windows: list[SearchWindow] = []
        focused: list[SearchWindow] = []
        errors: list[str] = []
        for path in paths:
            try:
                window, created = self.open_document_window(path)
            except InvalidArchiveError as error:
                errors.append(str(error))
                continue
            target = windows if created else focused
            if window not in windows and window not in focused:
                target.append(window)
        return StartupResult(windows=windows, errors=errors, focused=focused)

    def startup(self, explicit_paths: tuple[Path, ...] = (), *, new: bool = False) -> StartupResult:
        errors = [self.preference_error] if self.preference_error else []
        if explicit_paths and not new:
            result = self.handle_open_documents(explicit_paths)
            errors.extend(result.errors)
            if result.windows:
                return StartupResult(windows=result.windows, errors=errors)
        elif not new and self._preferences.last_archive is not None:
            try:
                document = self.open_recent_document(self._preferences.last_archive)
                return StartupResult(windows=[self.new_search_window(document)], errors=errors)
            except InvalidArchiveError as error:
                errors.append(str(error))
        document = self.new_document()
        return StartupResult(windows=[self.new_search_window(document)], errors=errors)

    def _record_recent(self, document: ArchiveDocument) -> None:
        assert document.display_path is not None
        path = document.display_path
        recent = [item for item in self._preferences.recent_archives if item != path]
        recent.insert(0, path)
        self._preferences.last_archive = path
        self._preferences.recent_archives = recent[:RECENT_ARCHIVE_LIMIT]
        self._write_preferences()

    def _forget_recent(self, path: Path) -> None:
        display = Path(os.path.abspath(path.expanduser()))
        recent = [item for item in self._preferences.recent_archives if item != display]
        last = None if self._preferences.last_archive == display else self._preferences.last_archive
        self._preferences.last_archive = last
        self._preferences.recent_archives = recent
        self._write_preferences()

    def _write_preferences(self) -> None:
        try:
            self.preferences_store.write(self._preferences)
            self.preference_error = None
        except OSError as error:
            self.preference_error = f"Could not write application preferences: {error}"

    def _release_if_unused(self, document: ArchiveDocument) -> None:
        if not document.releasable():
            return
        self._documents.pop(document.descriptor.document_id, None)
        if not document.descriptor.untitled:
            self._documents_by_identity.pop(document.descriptor.identity, None)
