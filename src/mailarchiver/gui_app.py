# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Host archive documents, ingest workflows, search, and reading in pywebview.

Purpose: Host archive documents, importing, search and viewing in pywebview.

How it works:
Bind native windows and menus to shared archive services, typed bridges and cooperative job
shutdown.

Fundamental dependents:

- ``desktop_entry``: packaged Windows startup uses this desktop lifecycle.
- ``self_test``: native application acceptance exercises its real windows and bridges.
"""

from __future__ import annotations


import argparse
from html import escape
import json
import logging
import os
import shutil
import signal
import sqlite3
import sys
import tempfile
import time
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Lock, RLock, Thread
from typing import Any, Literal
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

import webview
from pydantic import BaseModel, Field
from webview.menu import Menu, MenuAction, MenuSeparator

from .file_drag import FILE_DRAGS, install_file_drag
from .desktop_platform import copy_windows_text, drag_windows_file, open_export, open_external_url, refresh_windows_menu, set_macos_document_path, set_macos_titlebar_version, startup_error, windows_webview
from .identity import APPLICATION_NAME, APPLICATION_VERSION
from .build_info import BUILD_INFO, BuildInfo
from .worker_preferences import WorkerPreferences, WorkerSettings, worker_argument
from .imap_protocol import ImapAuthenticationError, ImapPaused, ImapSession
from .imap_credentials import save_password
from .imap_models import ImapAccount
from .desktop_lifecycle import DesktopLifecycle
from .search_completion import SearchSuggestions
from .processor_graph import ProcessorGraphStatus, processor_graph
from .updates import UpdateChannel, UpdateService, UpdateStatus, default_channel
from .release_versions import release_metadata
from .sparkle import SparkleBackend, start_installed_updater
from .macos_preferences import MacOSPreferences
from .winsparkle import WinSparkleBackend
from .__main__ import IngestInterrupted, IngestOutcome, IngestRequest, run_ingest
from .rebuild import RebuildInterrupted, RebuildProgress, rebuild_archive
from .archive_validation import ValidationStopped, validate_archive
from .archive_validation import write_report as write_validation_report
from .application import (
    ApplicationController,
    ArchiveDocument,
    IngestJob,
    MultiMessageFormat,
    SearchWindow,
    SetupSelection,
    configured_workers,
    validate_ingest_paths,
)
from .scanner import CLAMAV_DOWNLOAD_URL, UNSCANNED_WARNING, ScannerAvailability, scanner_availability
from .configuration import GuiConfiguration, application_configuration
from .gui_default_lists import DefaultListsApi
from .gui_metadata import message_metadata
from .gui_sources import archive_sources, rescan_roots, set_source_enabled, update_imap_account
from .document_options import DocumentOptions, OwnerRulesState
from .owner_rules import OwnerRules
from .configuration_diagnostics import ConfigurationError
from .archive_config import (
    load_archive_config,
    import_directory as configured_import_directory,
    remember_import_directory,
)
from .plugin_api import PluginManifest
from .gui_processing import abort_processing, picker_page, picker_search, PickerSearchRequest, plugin_inventory, remember_interrupted_request, resume_request, save_identity, source_label, unfinished_work
from .processing.api import ProcessorManifest
from .processing.identities import IdentityFilter, IdentityMessages, ManualDecision
from .gui_service import (
    MessagePreview,
    MessageView,
    PreviewBatch,
    attachment_content,
    attachment_descriptor,
    describe_message,
    export_filename,
    is_risky,
    message_locations,
    message_previews,
    render_part,
    safe_filename,
    search_count,
    search_page,
    search_suggestions,
    searchable_message_count,
    write_attachment,
    write_message,
    write_messages_mbox,
    write_messages_zip,
)
from .ingest_status import (
    IngestStatus,
    IngestStatusReadError,
    latest_ingest_status,
    read_ingest_history,
)
from .loopback import LoopbackAssetServer
from .file_events import PathObserver
from .change_signal import ChangeSignal
from .desktop_platform import post_window_event
from .mailbox_tree import FilterSet, FilterSetStore, MailboxSelection, mailbox_tree
from .writer_lock import ArchiveBusyError, WriterLease
from .whats_new import WhatsNewEntry, WhatsNewScope, archive_seen, entries_for, mark_archive_seen, pending_entries, whats_new_html

GUI_DIRECTORY = (Path(getattr(sys, "_MEIPASS")) if getattr(sys, "frozen", False) else Path(__file__).parents[2]) / "gui"
E2E_DRIVER = Path(__file__).parents[2] / "e2e_tests" / "gui_driver.js"
DEFAULT_PAGE_SIZE = 100
APPLICATION_ICON = GUI_DIRECTORY / "icons" / "rainbow-post-192.png"
EXTERNAL_LINK_SCHEMES = frozenset({"http", "https", "mailto"})
INTERNET_CHECK_URL = "https://www.example.com/"
QUIT_TIMEOUT_SECONDS = 5.0
WORK_RESULT_TIMEOUT_SECONDS = 30.0
HELP_LINKS = (
    ("Join the Announcements List", "https://groups.google.com/g/ect-announce"),
    ("Community Forum", "https://github.com/simsong/email-collection-toolkit/discussions"),
    ("Contact Support", "https://github.com/simsong/email-collection-toolkit/issues"),
    ("User Manual", "https://simsong.github.io/email-collection-toolkit/manual/"),
    ("Source Code", "https://github.com/simsong/email-collection-toolkit"),
)


def license_html() -> str:
    """Display the packaged project license, falling back to the source checkout."""
    path = GUI_DIRECTORY / "LICENSE"
    if not path.is_file():
        path = GUI_DIRECTORY.parent / "LICENSE"
    text = escape(path.read_text(encoding="utf-8"))
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>License</title><body style="margin:24px">'
            '<h1>License</h1><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'
            f'{text}</pre></body></html>')


def owner_rules_text(include: str, exclude: str) -> OwnerRules:
    rules = OwnerRules.from_text(include, exclude)
    if not rules.include:
        raise ValueError("Enter at least one owner mailbox name or email pattern.")
    return rules


def external_link_destination(value: str) -> str:
    """Validate a message link before it reaches the system link handler."""
    if not value or value != value.strip() or any(ord(character) < 32 for character in value):
        raise ValueError("invalid external link")
    parsed = urlsplit(value)
    scheme = parsed.scheme.casefold()
    if scheme not in EXTERNAL_LINK_SCHEMES:
        raise ValueError("unsupported external link scheme")
    if scheme in {"http", "https"} and not parsed.netloc:
        raise ValueError("web link has no host")
    if scheme == "mailto" and not parsed.path:
        raise ValueError("mail link has no recipient")
    return value


class ApplicationMetadata(BaseModel):
    name: str
    version: str
    copyright: str
    build: BuildInfo = BUILD_INFO


class ApplicationNotice(BaseModel):
    """One startup, warning, import, or failure message retained for About."""

    notice_id: str = Field(default_factory=lambda: uuid4().hex)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    severity: Literal["information", "warning", "error"]
    message: str
    window_id: str | None = None
    imap_source_id: str | None = None


class ApplicationTask(BaseModel):
    name: str
    window_id: str | None = None


class WhatsNewBanner(BaseModel):
    """One unseen significant What's New entry for the search-window banner."""

    id: str
    title: str
    paragraphs: list[str]
    scope: WhatsNewScope

    @classmethod
    def from_entry(cls, entry: WhatsNewEntry) -> WhatsNewBanner:
        return cls(id=entry.id, title=entry.title, paragraphs=entry.paragraphs(), scope=entry.scope)


class GuiStatus(BaseModel):
    archive: str | None
    ready: bool
    message_count: int = 0
    document_id: str | None = None
    untitled: bool = False
    generation: int = 0
    opened_in_new_window: bool = False
    file_drag_supported: bool = sys.platform in {"darwin", "win32"}
    native_file_drag: bool = sys.platform == "win32"
    write_available: bool = True
    multi_message_drag_format: MultiMessageFormat = "mbox"
    configuration: GuiConfiguration
    notices: list[ApplicationNotice] = Field(default_factory=list)
    archive_status_messages: list[str] = Field(default_factory=list)
    whats_new: list[WhatsNewBanner] = Field(default_factory=list)


class PreviewRequest(BaseModel):
    archive: Path
    generation: int
    message_pks: list[int]


class RebuildStatus(BaseModel):
    """Byte progress of a running File > Rebuild Databases…, for the status line."""

    phase: str
    percent: float
    completed_bytes: int
    total_bytes: int
    eta: str


class GuiIngestOverview(BaseModel):
    status: IngestStatus | None = None
    active: bool = False
    rebuild: RebuildStatus | None = None


class GuiIngestStatus(IngestStatus):
    source_labels: list[str]


class GuiIngestHistory(BaseModel):
    statuses: list[GuiIngestStatus]
    errors: list[IngestStatusReadError]
    warnings: list[str] = Field(default_factory=list)
    starting: bool = False
    active: bool = False
    suspending: bool = False
    can_resume: bool = False
    # A rebuild cannot resume part-way, so the Activity stop button cancels it.
    stop_label: Literal["Suspend", "Cancel"] = "Suspend"
    imap_accounts: list[ImapAccount] = Field(default_factory=list)


class DragExport(BaseModel):
    filename: str
    token: str


class OpenResult(BaseModel):
    opened: bool = False
    requires_confirmation: bool = False
    filename: str


class GuiE2EClientResult(BaseModel):
    passed: bool
    checks: list[str]
    error: str | None = None


class InternetStatus(BaseModel):
    online: bool | None = None
    checked_at: datetime | None = None
    detail: str = "Checking…"


class AboutIngestStatus(BaseModel):
    archive: str
    owner_window_id: str | None = None
    operation_id: str | None = None
    status: IngestStatus | None = None


class AboutStatus(BaseModel):
    acquisition_plugins: list[PluginManifest] = Field(default_factory=list)
    processors: list[ProcessorManifest] = Field(default_factory=list)
    plugin_inventory_error: str | None = None
    metadata: ApplicationMetadata
    disk_path: str
    disk_free_bytes: int
    disk_error: str | None = None
    internet: InternetStatus
    notices: list[ApplicationNotice]
    ingests: list[AboutIngestStatus]
    antivirus: ScannerAvailability


class ConnectivityMonitor:
    """Refresh a bounded live Internet reachability probe away from GUI threads."""

    def __init__(self, url: str = INTERNET_CHECK_URL, changed: Callable[[], None] = lambda: None) -> None:
        self.url = url
        self._changed = changed
        self._requested = Event()
        self._requested.set()
        self._status = InternetStatus()
        self._lock = RLock()
        self._stop = Event()
        self._thread = Thread(target=self._run, name="mailarchiver-connectivity", daemon=True)
        self._thread.start()

    def status(self) -> InternetStatus:
        with self._lock:
            return self._status.model_copy(deep=True)

    def close(self) -> None:
        self._stop.set()
        self._requested.set()
        self._thread.join(timeout=5)
        if self._thread.is_alive():
            raise TimeoutError("Internet connectivity monitor did not stop")

    def _run(self) -> None:
        while self._requested.wait():
            self._requested.clear()
            if self._stop.is_set():
                return
            try:
                request = Request(self.url, method="HEAD")
                with urlopen(request, timeout=3) as response:  # nosec B310 - fixed HTTPS health URL
                    online = 200 <= response.status < 500
                    detail = "Connected" if online else f"HTTP {response.status}"
            except OSError as error:
                online = False
                detail = f"Offline: {error}"
            with self._lock:
                self._status = InternetStatus(
                    online=online,
                    checked_at=datetime.now(UTC),
                    detail=detail,
                )
            self._changed()

    def request(self) -> None:
        self._requested.set()


class NativeSmokePhase(BaseModel):
    name: str
    elapsed_seconds: float


class NativeSmokeReport(BaseModel):
    completed: bool = False
    passed: bool = False
    error: str | None = None
    phases: list[NativeSmokePhase]


class NativeSmokeController:
    """Persist smoke-test progress and bound the Cocoa process lifetime."""

    RESULT_TIMEOUT_SECONDS = 15.0
    SHUTDOWN_TIMEOUT_SECONDS = 10.0
    HARD_TIMEOUT_SECONDS = 60.0

    def __init__(self, report_path: Path) -> None:
        self.report_path = report_path
        self.started = time.monotonic()
        self.completed = False
        self.passed = False
        self.error: str | None = None
        self.phases: list[NativeSmokePhase] = []
        self._lock = Lock()
        self._result = Event()
        self._window_ready = Event()
        self._page_loaded = Event()
        self._event_loop_stopped = Event()
        self._window: Any = None
        self.mark("process-started")

    def mark(self, name: str) -> None:
        with self._lock:
            self.phases.append(NativeSmokePhase(name=name, elapsed_seconds=time.monotonic() - self.started))
            self._write_locked()
        print(f"native-smoke: {name}", file=sys.stderr, flush=True)

    def bind_window(self, window: Any) -> None:
        self._window = window
        self._window_ready.set()
        self.mark("window-created")

    def page_loaded(self) -> None:
        """Record that Cocoa reported the hidden page as loaded."""
        self.mark("window-loaded")
        self._page_loaded.set()

    def complete(self, passed: bool, error: str | None = None) -> None:
        with self._lock:
            if self.completed:
                return
            self.completed = True
            self.passed = passed
            self.error = error
            self.phases.append(
                NativeSmokePhase(name="bridge-passed" if passed else "bridge-failed", elapsed_seconds=time.monotonic() - self.started)
            )
            self._write_locked()
            self._result.set()

    def start_watchdog(self) -> None:
        Thread(target=self._watch, name="native-smoke-watchdog", daemon=True).start()
        Thread(target=self._hard_stop, name="native-smoke-hard-stop", daemon=True).start()

    def event_loop_returned(self) -> NativeSmokeReport:
        self.mark("event-loop-returned")
        self._event_loop_stopped.set()
        if not self.completed:
            self.complete(False, "native window closed before the bridge reported a result")
        return self.report()

    def report(self) -> NativeSmokeReport:
        with self._lock:
            return self._report_locked()

    def wait_for_result(self, timeout: float) -> bool:
        """Wait until JavaScript or the watchdog records a bridge result."""
        return self._result.wait(timeout)

    def _watch(self) -> None:
        if not self._result.wait(self.RESULT_TIMEOUT_SECONDS):
            self.complete(False, f"native bridge did not finish within {self.RESULT_TIMEOUT_SECONDS:g} seconds")
        if not self._window_ready.wait(2):
            self._abort("native smoke window did not become ready before its shutdown deadline")
        elif not self._page_loaded.wait(2):
            self._abort("native smoke page did not load before its shutdown deadline")
        self.mark("destroy-requested")
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception as error:  # pylint: disable=broad-exception-caught
                logging.getLogger(__name__).debug("Best-effort operation failed", exc_info=True)
                self._abort(f"native window destroy failed: {error}")
        if not self._event_loop_stopped.wait(self.SHUTDOWN_TIMEOUT_SECONDS):
            self._abort(f"Cocoa event loop did not stop within {self.SHUTDOWN_TIMEOUT_SECONDS:g} seconds")

    def _hard_stop(self) -> None:
        if not self._event_loop_stopped.wait(self.HARD_TIMEOUT_SECONDS):
            self._abort(f"native smoke process exceeded its {self.HARD_TIMEOUT_SECONDS:g}-second hard limit")
            os._exit(1)  # Smoke-only process; the report is already atomically durable.

    def _abort(self, error: str) -> None:
        with self._lock:
            self.completed = True
            self.passed = False
            if self.error is None:
                self.error = error
            self.phases.append(NativeSmokePhase(name="watchdog-abort", elapsed_seconds=time.monotonic() - self.started))
            self._write_locked()
            self._result.set()

    def _report_locked(self) -> NativeSmokeReport:
        return NativeSmokeReport(
            completed=self.completed,
            passed=self.passed,
            error=self.error,
            phases=list(self.phases),
        )

    def _write_locked(self) -> None:
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.report_path.with_suffix(self.report_path.suffix + ".tmp")
        temporary.write_text(self._report_locked().model_dump_json(indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.report_path)


def application_icon_path() -> Path:
    """Return the source-controlled icon used by the native application."""
    return APPLICATION_ICON


IMPORT_CONFIRMATION_WIDTH = 560
QUIT_IMPORT_MESSAGE = (
    "Quitting will suspend active ingest and content processing. Reopen the archive and use "
    "Continue Importing… to resume. Messages already archived will not be imported twice.\n\n"
    "Each import will pause after its current message. The application will quit within five seconds; "
    "unfinished work will be recovered when you resume."
)

QUIT_REBUILD_TITLE = "Abort rebuild and quit?"
QUIT_REBUILD_BUTTONS = ("Keep Rebuilding", "Abort Rebuild and Quit")
QUIT_REBUILD_MESSAGE = (
    "Quitting aborts the database rebuild. The rebuild cannot resume part-way: the partly rebuilt "
    "databases are discarded and the current databases stay in use, unchanged.\n\n"
    "To rebuild later, reopen the archive and choose Continue in the Activity window; "
    "the rebuild then starts again from the beginning."
)


def create_macos_alert(title: str, message: str, buttons: tuple[str, ...], *, body_width: int | None = None) -> Any:
    """Construct a native alert on the main thread without showing it."""
    if sys.platform != "darwin":
        raise RuntimeError("native dialogs require macOS")
    from AppKit import NSAlert, NSImage, NSTextField  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error

    alert = NSAlert.alloc().init()
    icon = NSImage.alloc().initWithContentsOfFile_(str(application_icon_path()))
    if icon is not None:
        alert.setIcon_(icon)
    alert.setMessageText_(title)
    if body_width is None:
        alert.setInformativeText_(message)
    else:
        body = NSTextField.wrappingLabelWithString_(message)
        body.setSelectable_(True)
        size = body.cell().cellSizeForBounds_(((0, 0), (body_width, 10000)))
        body.setFrame_(((0, 0), (body_width, size.height)))
        alert.setAccessoryView_(body)
    alert.window().setTitle_(title)
    for index, label in enumerate(buttons):
        button = alert.addButtonWithTitle_(label)
        if label == "Cancel":
            button.setKeyEquivalent_("\x1b")
        elif index == 0:
            button.setKeyEquivalent_("\r")
    return alert


def macos_alert(title: str, message: str, buttons: tuple[str, ...], *, body_width: int | None = None) -> int:
    """Present an explicitly branded Cocoa alert; return the selected button index."""
    if sys.platform != "darwin":
        raise RuntimeError("native dialogs require macOS")
    from Foundation import NSThread  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
    from PyObjCTools import AppHelper  # pylint: disable=import-outside-toplevel,import-error

    result: Future[int] = Future()

    def present() -> None:
        try:
            alert = create_macos_alert(title, message, buttons, body_width=body_width)
            result.set_result(int(alert.runModal()) - 1000)
        except Exception as error:  # pylint: disable=broad-exception-caught
            result.set_exception(error)

    if NSThread.isMainThread():
        present()
    else:
        AppHelper.callAfter(present)
    return result.result()


def macos_import_picker(
    directory: Path, title: str, message: str, prompt: str, *, folders: bool = False,
    multiple: bool = False, warning: str | None = None,
    files: bool = True, create_directories: bool = False,
) -> tuple[Path, ...]:
    """Choose files, optionally allowing whole directories in the same panel."""
    if sys.platform != "darwin":
        raise RuntimeError("native dialogs require macOS")
    from AppKit import NSOpenPanel  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
    from Foundation import NSThread, NSURL  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
    from PyObjCTools import AppHelper  # pylint: disable=import-outside-toplevel,import-error

    result: Future[tuple[Path, ...]] = Future()

    def present() -> None:
        try:
            panel = NSOpenPanel.openPanel()
            panel.setTitle_(title)
            panel.setMessage_(message)
            panel.setAccessoryView_(None)
            if warning:
                appkit = import_module("AppKit")
                banner = appkit.NSTextField.wrappingLabelWithString_(warning)
                banner.setFrame_(((0, 0), (520, 64)))
                banner.setTextColor_(appkit.NSColor.systemRedColor())
                panel.setAccessoryView_(banner)
            panel.setPrompt_(prompt)
            panel.setCanChooseDirectories_(folders)
            panel.setCanChooseFiles_(files)
            panel.setTreatsFilePackagesAsDirectories_(folders and not files)
            panel.setAllowsMultipleSelection_(multiple)
            panel.setCanCreateDirectories_(create_directories)
            panel.setDirectoryURL_(NSURL.fileURLWithPath_(str(directory)))
            selected = tuple(Path(url.path()) for url in panel.URLs()) if panel.runModal() == 1 else ()
            result.set_result(selected)
        except Exception as error:  # pylint: disable=broad-exception-caught
            result.set_exception(error)

    if NSThread.isMainThread():
        present()
    else:
        AppHelper.callAfter(present)
    return result.result()


def macos_owner_rules(destination: Path, defaults: OwnerRules) -> OwnerRules | None:
    """Always review include/exclude rules on the Cocoa main thread before import."""
    if sys.platform != "darwin":
        raise RuntimeError("native dialogs require macOS")
    from AppKit import NSAlert, NSImage, NSScrollView, NSTextView, NSTextField, NSView  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
    from Foundation import NSThread  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
    from PyObjCTools import AppHelper  # pylint: disable=import-outside-toplevel,import-error

    result: Future[OwnerRules | None] = Future()

    def present() -> None:
        try:
            alert = NSAlert.alloc().init()
            alert.setIcon_(NSImage.alloc().initWithContentsOfFile_(str(application_icon_path())))
            title = f"Owner emails for {destination.name}"
            alert.setMessageText_(title)
            alert.window().setTitle_(title)
            instructions = (
                "One rule per line, or separate rules with commas. Exclude rules win.\n"
                "slg matches slg@any-domain, not 3slg. Use * or ? for wildcards.\n"
                "A domain is matched only when the rule contains @.\n\n"
                f"Defaults are saved after confirmation to: {destination / 'config.yaml'}"
            )
            alert.setInformativeText_(instructions)
            accessory = NSView.alloc().initWithFrame_(((0, 0), (560, 290)))
            editors = []
            for label, identifier, values, y in (
                ("Owner emails (include)", "owner-include", defaults.include, 155),
                ("Exclude (applied after include)", "owner-exclude", defaults.exclude, 10),
            ):
                heading = NSTextField.labelWithString_(label)
                heading.setFrame_(((0, y + 105), (560, 24)))
                accessory.addSubview_(heading)
                editor = NSTextView.alloc().initWithFrame_(((0, 0), (550, 100)))
                editor.setIdentifier_(identifier)
                editor.setRichText_(False)
                editor.setAutomaticQuoteSubstitutionEnabled_(False)
                editor.setAutomaticDashSubstitutionEnabled_(False)
                editor.setString_("\n".join(values))
                scroll = NSScrollView.alloc().initWithFrame_(((0, y), (560, 100)))
                scroll.setHasVerticalScroller_(True)
                scroll.setDocumentView_(editor)
                accessory.addSubview_(scroll)
                editors.append(editor)
            alert.setAccessoryView_(accessory)
            alert.addButtonWithTitle_("Continue").setKeyEquivalent_("")
            alert.addButtonWithTitle_("Cancel").setKeyEquivalent_("\x1b")
            alert.window().setInitialFirstResponder_(editors[0])
            while alert.runModal() == 1000:
                try:
                    result.set_result(owner_rules_text(str(editors[0].string()), str(editors[1].string())))
                    return
                except ValueError as error:
                    alert.setInformativeText_(f"{error}\n\n{instructions}")
            result.set_result(None)
        except Exception as error:  # pylint: disable=broad-exception-caught
            result.set_exception(error)

    if NSThread.isMainThread():
        present()
    else:
        AppHelper.callAfter(present)
    return result.result()


def _raise_activity_window(window: Any, status_id: str | None, imap_source_id: str | None) -> None:
    """Raise an existing Activity window, then deliver its selection off this thread.

    On macOS run_js waits for WebKit's completion handler, which a background or
    busy page may never deliver; running it before show() left the window hidden.
    """
    window.restore()
    window.show()
    scripts = [script for value, script in (
        (status_id, f"window.selectIngest?.({json.dumps(status_id)});"),
        (imap_source_id, f"window.requestImapPassword?.({json.dumps(imap_source_id)});"),
    ) if value is not None]
    if not scripts:
        return

    def deliver() -> None:
        for script in scripts:
            try:
                window.run_js(script)
            except Exception:  # pylint: disable=broad-exception-caught
                logging.getLogger(__name__).debug("Activity window script failed", exc_info=True)

    Thread(target=deliver, name="activity-select", daemon=True).start()


def _ingest_window_parameters(status_id: str | None, imap_source_id: str | None) -> list[tuple[str, str]]:
    return [(key, value) for key, value in (("status", status_id), ("imap_password", imap_source_id))
            if value is not None]


class IngestWindowApi:
    """History and explicit import actions bound to one archive."""

    def __init__(
        self, archive: Path | None, *, application: "PyWebViewApplication | None" = None,
        document: ArchiveDocument | None = None,
    ) -> None:
        self.archive = archive
        self.window: Any = None
        self._application = application
        self._document = document
        self._configuration_warning: str | None = None
        self._warning_lock = Lock()

    def set_window(self, window: Any) -> None:
        self.window = window

    def history(self) -> dict[str, Any]:
        if self.archive is None:
            return GuiIngestHistory(statuses=[], errors=[]).model_dump(mode="json")
        history = read_ingest_history(self.archive)
        statuses = [GuiIngestStatus(**status.for_display().model_dump(), source_labels=[source_label(self.archive, root)
                    for root in status.source_roots]) for status in history.statuses]
        job = self._document.ingest_job if self._document is not None else None
        starting = bool(job is not None and not job.finished.is_set()
                        and not any(status.started_at >= job.started_at for status in statuses))
        resumable = bool(job is None and self._application is not None
                         and not (statuses and statuses[0].state == "running")
                         and unfinished_work(self.archive).incomplete)
        warning = None
        try:
            accounts = [account for account in load_archive_config(self.archive).imap_sources if account.enabled]
        except ConfigurationError as error:
            accounts = []  # Saved history remains readable when account configuration is unavailable.
            warning = f"Account settings are unavailable. {error} Saved import history remains available."
        with self._warning_lock:
            changed = warning != self._configuration_warning
            self._configuration_warning = warning
        if warning and changed:
            logging.getLogger(__name__).warning("%s", warning)
        application, document = self._application, self._document
        rebuilding = application is not None and document is not None and application.rebuild_running(document)
        rebuild_stopping = application is not None and document is not None and application.rebuild_stopping(document)
        # Continue restarts an interrupted rebuild (a rebuild is all-or-nothing) or resumes an import.
        rebuild_stopped = bool(statuses and statuses[0].activity_kind in ("rebuild", "reprocess")
                               and statuses[0].state in ("interrupted", "failed", "stale"))
        return GuiIngestHistory(statuses=statuses, errors=history.errors, starting=starting,
                                warnings=[warning] if warning else [],
                                active=job is not None or rebuilding,
                                suspending=bool(job and job.stop.is_set()) or (rebuilding and rebuild_stopping),
                                imap_accounts=accounts,
                                can_resume=self._application is not None and job is None and not rebuilding
                                and (rebuild_stopped or resumable),
                                stop_label="Cancel" if rebuilding else "Suspend").model_dump(mode="json")

    def update_imap_password(self, source_id: str, password: str) -> bool:
        """Validate a user-entered replacement before updating only its native-vault item."""
        if self.archive is None or (self._document is not None and self._document.ingest_job is not None):
            raise ValueError("Suspend the import before updating its password")
        accounts = [account for account in load_archive_config(self.archive).imap_sources
                    if account.enabled and account.id == source_id]
        if len(accounts) != 1:
            raise ValueError("The selected IMAP account is unavailable")
        try:
            with ImapSession(accounts[0], password, authentication_only=True):
                pass
            save_password(accounts[0], password)
        finally:
            password = ""
        return True

    def suspend_import(self) -> bool:
        if self._application is None or self._document is None:
            return False
        return self._application.suspend_import(self._document)

    def resume_import(self) -> bool:
        if self._application is None or self._document is None:
            return False
        return self._application.resume_import(self._document)

    def antivirus(self) -> dict[str, object]:
        return scanner_availability().model_dump(mode="json")

    def install_antivirus(self) -> bool:
        """User action opens the official download page; never silently installs software."""
        import webbrowser  # pylint: disable=import-outside-toplevel
        return webbrowser.open(CLAMAV_DOWNLOAD_URL)

    def close(self, *_args: object) -> None:
        self.window = None


class IdentityPickerApi:
    """A picker is permanently bound to its archive; writes share the import lease."""

    def __init__(self, archive: Path, kind: Literal["name", "institution"], application: PyWebViewApplication | None = None) -> None:
        self.archive = archive
        self.kind: Literal["name", "institution"] = kind
        self.application = application

    def query(self, filters: dict[str, Any]) -> dict[str, Any]:
        return picker_page(self.archive, self.kind, IdentityFilter.model_validate(filters)).model_dump(mode="json")

    def update(self, decision: dict[str, Any]) -> bool:
        with self.application.writer_activity() if self.application else nullcontext():
            save_identity(self.archive, ManualDecision.model_validate(decision))
        return True

    def search(self, selection: dict[str, Any]) -> dict[str, Any]:
        result = picker_search(self.archive, self.kind, PickerSearchRequest.model_validate(selection))
        parameters = [("query", result.query)]
        if result.identity_messages is not None:
            parameters.append(("identity-messages", result.identity_messages.model_dump_json()))
        if self.application is not None:
            document = next(document for document in self.application.controller.documents() if document.path == self.archive)
            self.application.create_search_window(self.application.controller.new_search_window(document), parameters=parameters)
        return result.model_dump(mode="json")


class AboutApi:
    """Application health and explicitly requested definition refresh."""

    def __init__(self, application: "PyWebViewApplication") -> None:
        self._application = application

    def status(self) -> dict[str, Any]:
        return self._application.about_status().model_dump(mode="json")

    def show_processor_graph(self) -> bool:
        return self._application.show_processor_graph()

    def update_definitions(self) -> dict[str, Any]:
        from .clamav_update import refresh_definitions
        with self._application.definitions_activity():
            result = refresh_definitions()
        self._application.add_notice("information", f"Virus definitions updated: {result.versions}")
        return result.model_dump(mode="json")


class ProcessorGraphApi:
    """Read the same active-archive registry as About, without executing plugins."""

    def __init__(self, application: "PyWebViewApplication") -> None:
        self._application = application

    def status(self) -> dict[str, Any]:
        active = self._application.controller.active_document
        archive = active.path if active else None
        inventory = plugin_inventory(archive)
        return ProcessorGraphStatus(context=str(archive) if archive else "Built-in processors",
            pipelines=processor_graph(tuple(inventory.processors)), error=inventory.error).model_dump(mode="json")



class DocumentOptionsApi:
    """Explicit options bridge permanently bound to one document."""

    def __init__(self, document: ArchiveDocument, application: PyWebViewApplication | None = None) -> None:
        if document.path is None:
            raise ValueError("Document options require a saved archive")
        self._document = document
        self._application = application
        self._archive = document.path
        self.window: Any = None

    def status(self) -> dict[str, Any]:
        state = DocumentOptions(self._archive).state()
        state.editable = self._document.ingest_job is None
        return state.model_dump(mode="json")

    def update(self, include: str, exclude: str, revision: str) -> dict[str, Any]:
        document = self._document
        store = DocumentOptions(self._archive)
        with self._application.writer_activity() if self._application else nullcontext():
            with WriterLease.acquire(self._archive, document.descriptor.identity, "Document options", uuid4().hex,
                                    application_metadata().version) as lease:
                return store.save(OwnerRules.from_text(include, exclude), lease, revision).model_dump(mode="json")


class OwnerRulesPrompt:
    """Portable two-field import prompt; confirmation alone does not save configuration."""

    def __init__(self, defaults: OwnerRules) -> None:
        self.defaults = defaults
        self.result: Future[OwnerRules | None] = Future()
        self.window: Any = None

    def status(self) -> dict[str, Any]:
        return OwnerRulesState(
            include=self.defaults.include, exclude=self.defaults.exclude,
            revision="", changed_since_import=False, import_rules_known=False,
        ).model_dump(mode="json")

    def update(self, include: str, exclude: str, _revision: str) -> dict[str, Any]:
        rules = owner_rules_text(include, exclude)
        if not self.result.done():
            self.result.set_result(rules)
        self.cancel()
        return self.status()

    def cancel(self, *_args: object) -> None:
        if not self.result.done():
            self.result.set_result(None)
        window, self.window = self.window, None
        if window is not None:
            window.destroy()


class WindowBridge:
    """Expose only the selected methods, never traverse application/native object state."""

    def __init__(self, api: Any, methods: tuple[str, ...]) -> None:
        self._api = api
        self._methods = methods

    def __dir__(self) -> list[str]:
        return list(self._methods)

    def __getattr__(self, name: str) -> Any:
        if name not in self._methods:
            raise AttributeError(name)
        return getattr(self._api, name)


class SuggestionStatus(BaseModel):
    generation: int
    complete: bool = False
    stale: bool = False
    result: SearchSuggestions | None = None
    error: str | None = None


SEARCH_BRIDGE_METHODS = (
    "processing_work", "resume_processing", "abort_processing", "open_picker",
    "status", "activate", "search", "suggestions", "suggestions_start", "suggestions_status", "suggestions_cancel", "ingest_overview", "open_ingest_window",
    "mailbox_tree", "saved_filter_sets", "save_filter_set", "rename_filter_set", "delete_filter_set",
    "open_message_window", "request_previews", "take_previews", "message", "message_metadata", "part", "attachment",
    "copy_source_path", "copy_visible_text", "copy_link", "open_link", "open_attachment",
    "save_message", "save_attachment", "prepare_drag", "start_drag",
    "sources", "set_source_enabled", "save_imap_source", "rescan_imports",
    "dismiss_whats_new", "show_whats_new",
)

INGEST_BRIDGE_METHODS = (
    "history", "antivirus", "install_antivirus",
    "suspend_import", "resume_import", "update_imap_password",
)


class GuiApi:
    """Narrow API exposed to one webview window."""

    def __init__(
        self,
        archive: Path | None,
        temporary_directory: Path | None = None,
        e2e_directory: Path | None = None,
        preferences_file: Path | None = None,
        *,
        application: PyWebViewApplication | None = None,
        document: ArchiveDocument | None = None,
        search_window: SearchWindow | None = None,
    ) -> None:
        self.application = application
        self.document = document
        self.search_window = search_window
        self.archive = document.path if document is not None else archive
        self.window: Any = None
        self._drag_tokens: set[str] = set()
        self._active_drags = 0
        self._drag_lock = Lock()
        self._drag_closed = False
        self._export_stop = Event()
        self._temporary = tempfile.TemporaryDirectory(prefix=f"mailarchive-gui-{os.getpid()}-") if temporary_directory is None else None
        if self._temporary is not None:
            self.temporary_directory: Path = Path(self._temporary.name)
        else:
            assert temporary_directory is not None
            self.temporary_directory = temporary_directory
        self.e2e_directory = e2e_directory
        self.filter_sets = FilterSetStore(preferences_file)
        if self.temporary_directory is not None:
            self.temporary_directory.mkdir(parents=True, exist_ok=True)
        self.children: list[GuiApi] = []
        self._preview_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mail-preview")
        self._work_changed = ChangeSignal()
        self._preview_lock = Lock()
        self._preview_cache: dict[int, MessagePreview] = {}
        self._preview_pending: set[int] = set()
        self._preview_error: str | None = None
        self._preview_generation = 0
        self._preview_futures: dict[Future[list[MessagePreview]], PreviewRequest] = {}
        self._preview_closed = False
        self._suggestion_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mail-suggestions")
        self._suggestion_lock = Lock()
        self._suggestion_generation = 0
        self._suggestion_stop = Event()
        self._suggestion_future: Future[SearchSuggestions] | None = None
        self._suggestion_closed = False
        self._tree_cache: dict[bool, list[dict[str, Any]]] = {}
        self._message_count: int | None = None
        self._ingest_window_lock = Lock()
        self._ingest_window_api: IngestWindowApi | None = None

    def set_window(self, window: Any) -> None:
        self.window = window

    def invalidate_archive(self) -> None:
        """Discard derived view caches after a writer may have published."""
        self.suggestions_cancel()
        with self._preview_lock:
            self._preview_generation += 1
            self._work_changed.notify()
            for future in self._preview_futures:
                future.cancel()
            self._preview_cache.clear()
            self._preview_pending.clear()
            self._preview_error = None
        self._tree_cache.clear()
        self._message_count = None

    # JSON bridge results come from validated Pydantic models; values can be
    # nested objects, arrays, or scalars at this external JavaScript boundary.
    def status(self, *, opened_in_new_window: bool = False) -> dict[str, Any]:
        ready = self.archive is not None and _is_archive(self.archive)
        if ready and self._message_count is None:
            self._message_count = searchable_message_count(self._archive())
        return GuiStatus(
            archive=(
                str(self.document.display_path)
                if self.document and self.document.display_path
                else str(self.archive)
                if self.archive
                else None
            ),
            ready=ready,
            message_count=self._message_count or 0,
            document_id=self.document.descriptor.document_id if self.document else None,
            untitled=self.document.descriptor.untitled if self.document else self.archive is None,
            generation=self.document.generation if self.document else 0,
            opened_in_new_window=opened_in_new_window,
            multi_message_drag_format=self._multi_message_format(),
            configuration=application_configuration().gui,
            notices=self.application.window_notices(self.search_window.window_id if self.search_window else None)
                if self.application else [],
            archive_status_messages=["Attachment searches use extracted text when available."] if ready else [],
            whats_new=self._whats_new(ready),
        ).model_dump(mode="json")

    def _whats_new(self, ready: bool) -> list[WhatsNewBanner]:
        if self.application is None:
            return []
        return self.application.pending_whats_new(self._archive() if ready else None)

    def dismiss_whats_new(self, ids: list[str], permanent: bool) -> bool:
        """Close the banner; Don't show again records application ids in preferences and archive ids in config.yaml."""
        if self.application is None:
            return False
        archive = self._archive() if self.archive is not None and _is_archive(self.archive) else None
        self.application.hide_whats_new([str(entry_id) for entry_id in ids], archive)
        if permanent:
            self.application.dismiss_application_whats_new([str(entry_id) for entry_id in ids])
            archive_ids = self.application.archive_whats_new_ids([str(entry_id) for entry_id in ids])
            if archive is not None and archive_ids:
                with self._config_write("recording What's New"):
                    mark_archive_seen(archive, archive_ids)
        return True

    def show_whats_new(self) -> bool:
        if self.application is None:
            return False
        self.application.show_whats_new()
        return True

    def activate(self) -> bool:
        """Route subsequent native actions through this window's current document."""
        if self.application is not None and self.search_window is not None:
            self.application.activate_window(self.search_window.window_id)
        return True

    def sources(self) -> list[dict[str, Any]]:
        """The Sources tab: every imported directory or file and every IMAP account."""
        if self.archive is None:
            return []
        return [entry.model_dump(mode="json") for entry in archive_sources(self._archive())]

    def _config_write(self, action: str = "changing sources") -> Any:
        """Hold the archive writer lease (and the application's writer guard) for a config.yaml edit."""
        document = self.document
        if document is not None and document.ingest_job is not None:
            raise ValueError(f"Suspend the import before {action}.")
        identity = (document.descriptor.identity if document is not None
                    else os.path.normcase(str(self._archive().resolve())))

        @contextmanager
        def held() -> Iterator[None]:
            with self.application.writer_activity() if self.application else nullcontext():
                with WriterLease.acquire(self._archive(), identity, "Sources", uuid4().hex,
                                         application_metadata().version):
                    yield
        return held()

    def set_source_enabled(self, source_id: str, enabled: bool) -> bool:
        with self._config_write():
            set_source_enabled(self._archive(), source_id, bool(enabled))
        return True

    def save_imap_source(self, source_id: str, server: str, port: int, username: str, tls: str,
                         password: str = "") -> bool:
        """Config…: change an IMAP account; a new password (or a new endpoint) is verified by logging in."""
        if tls not in ("implicit", "starttls"):
            raise ValueError("Choose implicit TLS or STARTTLS.")
        try:
            with self._config_write():
                previous = next((account for account in load_archive_config(self._archive()).imap_sources
                                 if account.id == source_id), None)
                if previous is None:
                    raise ValueError("The selected IMAP account is unavailable")
                candidate = ImapAccount(id=previous.id, server=server.strip(), port=int(port), username=username.strip(),
                                        tls=tls, enabled=previous.enabled)
                if candidate.credential_ref != previous.credential_ref and not password:
                    raise ValueError("Enter the password for the changed server, port or TLS setting.")
                if password:
                    with ImapSession(candidate, password, authentication_only=True):
                        pass
                    save_password(candidate, password)
                update_imap_account(self._archive(), source_id, candidate.server, candidate.port,
                                    candidate.username, candidate.tls)
        finally:
            password = ""
        return True

    def rescan_imports(self) -> bool:
        """Rescan Imports…: confirm, then import every checked source again."""
        if self.application is None:
            raise ValueError("Rescanning requires an open archive document.")
        return self.application.rescan_imports(self)

    def processing_work(self) -> dict[str, Any]:
        if self.archive is None:
            return {"available": False, "ingest": 0, "content": 0, "source_roots": [], "active": False}
        work = unfinished_work(self._archive()).model_dump(mode="json")
        work["active"] = bool(self.document and self.document.ingest_job)
        return work

    def resume_processing(self, ingest: bool, content: bool) -> bool:
        if self.application is None:
            raise ValueError("Processing requires an open archive document.")
        request = resume_request(self._archive(), ingest, content)
        return self.application.start_import(self, [], processing_request=request)

    def abort_processing(self, status_ids: list[str]) -> bool:
        with self.application.writer_activity() if self.application else nullcontext():
            abort_processing(self._archive(), status_ids)
        return True

    def open_picker(self, kind: str) -> bool:
        if kind not in ("name", "institution"):
            raise ValueError("Unknown picker")
        if self.application is None or self.document is None:
            return False
        return self.application.open_picker(self.document, kind)

    def ingest_overview(self) -> dict[str, Any]:
        if self.application is not None:
            self.application._reap_tasks()
        status = latest_ingest_status(self._archive()) if self.archive and _is_archive(self.archive) else None
        status = status.for_display() if status is not None else None
        active = bool(self.document and self.document.ingest_job) or bool(status and status.state == "running")
        rebuild = (self.application.rebuild_status(self.document)
                     if self.application is not None and self.document is not None else None)
        return GuiIngestOverview(status=status, active=active, rebuild=rebuild).model_dump(mode="json")

    def open_ingest_window(self, status_id: str | None = None, imap_source_id: str | None = None) -> bool:
        """Open or focus the ingest browser shared by this archive document."""
        if self.e2e_directory is not None:
            return True
        if self.application is not None and self.document is not None:
            return self.application.open_ingest_window(self.document, status_id, imap_source_id)
        with self._ingest_window_lock:
            api = self._ingest_window_api
            if api is not None and api.window is not None:
                api.archive = self.archive
                _raise_activity_window(api.window, status_id, imap_source_id)
                return True
            api = IngestWindowApi(self.archive)
            parameters = _ingest_window_parameters(status_id, imap_source_id)
            selected = f"?{urlencode(parameters)}" if parameters else ""
            window = webview.create_window(
                "Email Collection Toolkit — Activity",
                str(GUI_DIRECTORY / f"ingests.html{selected}"),
                js_api=WindowBridge(api, INGEST_BRIDGE_METHODS),
                width=1050,
                height=700,
                min_size=(720, 440),
                text_select=True,
            )
            if window is None:
                raise RuntimeError("pywebview failed to create a window")
            api.set_window(window)
            self._ingest_window_api = api

            def closed(*_args: object) -> None:
                api.close()
                with self._ingest_window_lock:
                    if self._ingest_window_api is api:
                        self._ingest_window_api = None

            window.events.closed += closed
        return True

    def choose_archive(self) -> dict[str, Any]:
        if self.e2e_directory is not None:
            return self.status()
        if self.application is not None:
            opened = self.application.open_archive_dialog()
            return self.status(opened_in_new_window=opened)
        selected = self.window.create_file_dialog(webview.FileDialog.FOLDER, directory=str(Path.home()))
        if selected:
            archive = Path(selected[0])
            if not _is_archive(archive):
                raise ValueError(f"{archive} must contain archive.sqlite3 and search.sqlite3")
            self.archive = archive
            with self._preview_lock:
                self._preview_generation += 1
                self._work_changed.notify()
                self._preview_cache.clear()
                self._preview_pending.clear()
                self._preview_error = None
            self._tree_cache.clear()
            self._message_count = None
            if self._ingest_window_api is not None:
                self._ingest_window_api.archive = archive
                if self._ingest_window_api.window is not None:
                    self._ingest_window_api.window.run_js("window.refreshHistory();")
        status = self.status()
        self.window.set_title(_window_title(self.archive, int(status["message_count"])))
        set_macos_document_path(self.window, self.archive)
        return status

    def search(
        self,
        query: str,
        offset: int = 0,
        sort_by: str = "date",
        direction: str = "descending",
        search_attachments: bool = False,
        mailbox_selections: list[str] | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
        identity_messages: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        page = search_page(
            self._archive(), query, offset, limit, sort_by, direction,
            search_attachments, mailbox_selections,
            IdentityMessages.model_validate(identity_messages) if identity_messages is not None else None,
        )
        if page.rebuild_required and self.application is not None:
            self.application.offer_rebuild(
                self, "This archive's search index was built by an older version, so search cannot use it. "
                "Search works again once the databases are rebuilt.")
        if page.error is not None:
            return page.model_dump(mode="json")
        if self.search_window is not None:
            self.search_window.query = query
            if sort_by not in ("date", "subject", "sender") or direction not in ("ascending", "descending"):
                raise ValueError("invalid search ordering")
            self.search_window.sort_by = sort_by
            self.search_window.sort_direction = direction
            self.search_window.mailbox_selections = list(mailbox_selections or ())
        return page.model_dump(mode="json")

    def search_count(
        self,
        query: str,
        search_attachments: bool = False,
        mailbox_selections: list[str] | None = None,
        identity_messages: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return search_count(
            self._archive(), query, search_attachments, mailbox_selections,
            identity_messages=IdentityMessages.model_validate(identity_messages) if identity_messages is not None else None,
        ).model_dump(mode="json")

    def suggestions(self, query: str, limit: int = 20) -> dict[str, Any]:
        return search_suggestions(self._archive(), query, limit).model_dump(mode="json")

    def suggestions_start(self, query: str, limit: int = 20) -> dict[str, Any]:
        archive = self._archive()
        with self._suggestion_lock:
            if self._suggestion_closed:
                raise RuntimeError("Search window is closed")
            self._suggestion_stop.set()
            if self._suggestion_future is not None:
                self._suggestion_future.cancel()
            self._suggestion_generation += 1
            self._work_changed.notify()
            self._suggestion_stop = Event()
            self._suggestion_future = self._suggestion_executor.submit(
                search_suggestions, archive, query, limit, cancelled=self._suggestion_stop.is_set)
            self._suggestion_future.add_done_callback(lambda _future: self._work_changed.notify())
            return SuggestionStatus(generation=self._suggestion_generation).model_dump(mode="json")

    def suggestions_status(self, generation: int, wait_for_result: bool = False) -> dict[str, Any]:
        deadline = time.monotonic() + WORK_RESULT_TIMEOUT_SECONDS
        wait_error: str | None = None
        while wait_for_result:
            changed = self._work_changed.ready
            with self._suggestion_lock:
                future = self._suggestion_future
                if generation != self._suggestion_generation or future is None or future.done():
                    break
            try:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Result wait deadline expired")
                changed.result(timeout=remaining)
            except TimeoutError:
                wait_error = "Timed out waiting for search suggestions; retry the search."
                break
        with self._suggestion_lock:
            status = SuggestionStatus(generation=generation, stale=generation != self._suggestion_generation)
            future = self._suggestion_future
            if not status.stale:
                status.error = wait_error
            if not status.stale and future is not None and future.done():
                status.complete = True
                status.error = None
                try:
                    status.result = future.result()
                except Exception as error:
                    status.error = f"{type(error).__name__}: {error}"
            return status.model_dump(mode="json")

    def suggestions_cancel(self) -> None:
        with self._suggestion_lock:
            self._suggestion_stop.set()
            self._suggestion_generation += 1
            self._work_changed.notify()
            if self._suggestion_future is not None:
                self._suggestion_future.cancel()
            self._suggestion_future = None

    def mailbox_tree(self, show_volumes: bool = False) -> list[dict[str, Any]]:
        if show_volumes not in self._tree_cache:
            self._tree_cache[show_volumes] = [
                node.model_dump(mode="json") for node in mailbox_tree(self._archive(), show_volumes)
            ]
        return self._tree_cache[show_volumes]

    def saved_filter_sets(self) -> dict[str, Any]:
        return self.filter_sets.read().model_dump(mode="json")

    def save_filter_set(self, name: str, show_volumes: bool, selections: list[str]) -> dict[str, Any]:
        for token in selections:
            MailboxSelection.from_token(token)
        with self.application.writer_activity() if self.application else nullcontext():
            return self.filter_sets.save(
                FilterSet(name=name, show_volumes=show_volumes, selections=selections)
            ).model_dump(mode="json")

    def rename_filter_set(self, old_name: str, new_name: str) -> dict[str, Any]:
        with self.application.writer_activity() if self.application else nullcontext():
            return self.filter_sets.rename(old_name, new_name).model_dump(mode="json")

    def delete_filter_set(self, name: str) -> dict[str, Any]:
        with self.application.writer_activity() if self.application else nullcontext():
            return self.filter_sets.delete(name).model_dump(mode="json")

    def request_previews(self, message_pks: list[int]) -> bool:
        if not message_pks or len(message_pks) > DEFAULT_PAGE_SIZE:
            raise ValueError(f"request between 1 and {DEFAULT_PAGE_SIZE} message previews")
        with self._preview_lock:
            if self._preview_closed:
                raise ValueError("The preview window is closed.")
            self._collect_previews()
            missing = set(message_pks) - self._preview_cache.keys() - self._preview_pending
            self._preview_error = None
            if missing:
                request = PreviewRequest(archive=self._archive(), generation=self._preview_generation,
                                         message_pks=sorted(missing))
                future = self._preview_executor.submit(message_previews, request.archive, request.message_pks)
                self._preview_futures[future] = request
                self._preview_pending.update(missing)
                future.add_done_callback(lambda _future: self._work_changed.notify())
        return True

    def take_previews(self, message_pks: list[int], wait_for_result: bool = False) -> dict[str, Any]:
        requested = set(message_pks)
        deadline = time.monotonic() + WORK_RESULT_TIMEOUT_SECONDS
        wait_error: str | None = None
        while wait_for_result:
            changed = self._work_changed.ready
            with self._preview_lock:
                self._collect_previews()
                if not requested & self._preview_pending:
                    break
            try:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Result wait deadline expired")
                changed.result(timeout=remaining)
            except TimeoutError:
                wait_error = "Timed out waiting for message previews; retry the search."
                break
        with self._preview_lock:
            self._collect_previews()
            previews = [self._preview_cache[message_pk] for message_pk in message_pks if message_pk in self._preview_cache]
            pending = bool(requested & self._preview_pending)
            batch = PreviewBatch(previews=previews, pending=pending,
                                 error=self._preview_error or (wait_error if pending else None))
        return batch.model_dump(mode="json")

    def _collect_previews(self) -> None:
        """Called with the preview lock; workers never mutate window state."""
        for future, request in tuple(self._preview_futures.items()):
            if not future.done():
                continue
            del self._preview_futures[future]
            current = request.generation == self._preview_generation and request.archive == self.archive
            try:
                previews = future.result()
                if current:
                    self._preview_cache.update((preview.message_pk, preview) for preview in previews)
            except Exception as error:  # pylint: disable=broad-exception-caught
                if current:
                    self._preview_error = f"{type(error).__name__}: {error}"
            finally:
                if current:
                    self._preview_pending.difference_update(request.message_pks)

    def message(self, message_pk: int) -> dict[str, Any]:
        message = describe_message(self._archive(), message_pk)
        if self.search_window is not None:
            self.search_window.selected_message = message_pk
        return message.model_dump(mode="json")

    def message_metadata(self, message_pk: int) -> dict[str, Any]:
        """Return the read-only grouped metadata report for View Message Metadata."""
        return message_metadata(self._archive(), message_pk).model_dump(mode="json")

    def copy_source_path(self, message_pk: int, source_location_index: int) -> str:
        """Copy one local source pathname as text and a macOS file URL."""
        _archive_path, locations = message_locations(self._archive(), message_pk)
        try:
            path = locations[source_location_index].copy_path
        except IndexError as error:
            raise ValueError("unknown source location") from error
        if path is None:
            raise ValueError("source location has no local filesystem path")
        if sys.platform == "win32":
            copy_windows_text(self.window, path)
            return path
        if sys.platform != "darwin":
            raise ValueError("copying source paths requires macOS with PyObjC installed")
        try:
            import AppKit  # pylint: disable=import-error,import-outside-toplevel
            from Foundation import (
                NSURL,  # pylint: disable=import-error,import-outside-toplevel,no-name-in-module
            )
        except ImportError as error:
            raise ValueError("copying source paths requires macOS with PyObjC installed") from error

        pasteboard = AppKit.NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        pasteboard.setString_forType_(path, AppKit.NSPasteboardTypeString)
        pasteboard.setString_forType_(
            NSURL.fileURLWithPath_(path).absoluteString(), AppKit.NSPasteboardTypeFileURL
        )
        pasteboard.setPropertyList_forType_([path], AppKit.NSFilenamesPboardType)
        return path

    def copy_visible_text(self, text: str) -> str:
        """Copy the user-visible message text to the macOS pasteboard."""
        if sys.platform == "win32":
            copy_windows_text(self.window, text)
            return text
        if sys.platform != "darwin":
            raise ValueError("copying visible text requires macOS with PyObjC installed")
        try:
            import AppKit  # pylint: disable=import-error,import-outside-toplevel
        except ImportError as error:
            raise ValueError("copying visible text requires macOS with PyObjC installed") from error

        pasteboard = AppKit.NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        pasteboard.setString_forType_(text, AppKit.NSPasteboardTypeString)
        return text

    def copy_link(self, destination: str) -> str:
        """Copy an approved message link as both text and a macOS URL."""
        destination = external_link_destination(destination)
        if sys.platform == "win32":
            copy_windows_text(self.window, destination)
            return destination
        if sys.platform != "darwin":
            raise ValueError("copying links requires macOS with PyObjC installed")
        try:
            import AppKit  # pylint: disable=import-error,import-outside-toplevel
        except ImportError as error:
            raise ValueError("copying links requires macOS with PyObjC installed") from error

        pasteboard = AppKit.NSPasteboard.generalPasteboard()
        pasteboard.clearContents()
        pasteboard.setString_forType_(destination, AppKit.NSPasteboardTypeString)
        pasteboard.setString_forType_(destination, AppKit.NSPasteboardTypeURL)
        return destination

    def open_link(self, destination: str) -> str:
        """Open an approved message link only after an explicit viewer action."""
        destination = external_link_destination(destination)
        if self.e2e_directory is not None:
            return destination
        if sys.platform == "win32":
            open_external_url(destination)
            return destination
        if sys.platform != "darwin":
            raise ValueError("opening links requires macOS with PyObjC installed")
        try:
            import AppKit  # pylint: disable=import-error,import-outside-toplevel
            from Foundation import (
                NSURL,  # pylint: disable=import-error,import-outside-toplevel,no-name-in-module
            )
        except ImportError as error:
            raise ValueError("opening links requires macOS with PyObjC installed") from error

        url = NSURL.URLWithString_(destination)
        if url is None or not AppKit.NSWorkspace.sharedWorkspace().openURL_(url):
            raise ValueError("could not open external link")
        return destination

    def part(self, message_pk: int, part_id: int, allow_remote: bool = False) -> dict[str, Any]:
        return render_part(self._archive(), message_pk, part_id, allow_remote).model_dump(mode="json")

    def attachment(self, message_pk: int, part_id: int) -> dict[str, Any]:
        return attachment_content(self._archive(), message_pk, part_id).model_dump(mode="json")

    def save_message(self, message_pk: int) -> str | None:
        view = describe_message(self._archive(), message_pk)
        if self.e2e_directory is not None:
            destination = self.e2e_directory / f"saved-{export_filename(view)}"
            with self.application.writer_activity() if self.application else nullcontext():
                write_message(self._archive(), message_pk, destination)
            return str(destination)
        selected = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home() / "Desktop"),
            save_filename=export_filename(view),
            file_types=("Email message (*.eml)",),
        )
        if not selected:
            return None
        destination = dialog_paths(selected)[0]
        if destination.suffix.casefold() != ".eml":
            destination = destination.with_suffix(".eml")
        with self.application.writer_activity() if self.application else nullcontext():
            write_message(self._archive(), message_pk, destination)
        return str(destination)

    def save_attachment(self, message_pk: int, part_id: int) -> str | None:
        attachment = attachment_descriptor(self._archive(), message_pk, part_id)
        if self.e2e_directory is not None:
            destination = self.e2e_directory / f"saved-{safe_filename(attachment.filename, part_id, attachment.content_type)}"
            with self.application.writer_activity() if self.application else nullcontext():
                write_attachment(self._archive(), message_pk, part_id, destination)
            return str(destination)
        selected = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home() / "Desktop"),
            save_filename=attachment.filename,
            file_types=("All files (*.*)",),
        )
        if not selected:
            return None
        destination = dialog_paths(selected)[0]
        with self.application.writer_activity() if self.application else nullcontext():
            write_attachment(self._archive(), message_pk, part_id, destination)
        return str(destination)

    def _multi_message_format(self) -> MultiMessageFormat:
        if self.application is None:
            return "mbox"
        return self.application.controller.preferences.multi_message_drag_format

    def export_messages(self, message_pks: list[int]) -> str | None:
        """File > Export Selected Messages: save as MBOX (default), a ZIP of .eml files, or one .eml."""
        unique = list(dict.fromkeys(message_pks))
        if not unique:
            raise ValueError("Select one or more messages to export.")
        archive = self._archive()
        if len(unique) == 1:
            stem = export_filename(describe_message(archive, unique[0])).removesuffix(".eml")
        else:
            stem = f"Email Collection Toolkit Messages ({len(unique)})"
        types = ["MBOX mailbox (*.mbox)", "ZIP of messages (*.zip)"]
        if len(unique) == 1:
            types.append("Email message (*.eml)")
        if self.e2e_directory is not None:
            destination = self.e2e_directory / f"exported-{stem}.mbox"
        else:
            selected = self.window.create_file_dialog(
                webview.FileDialog.SAVE, directory=str(Path.home() / "Desktop"),
                save_filename=f"{stem}.mbox", file_types=tuple(types))
            if not selected:
                return None
            destination = dialog_paths(selected)[0]
        suffix = destination.suffix.casefold()
        if suffix not in {".mbox", ".zip", ".eml"} or (suffix == ".eml" and len(unique) > 1):
            destination = destination.with_name(destination.name + ".mbox")
            suffix = ".mbox"
        with self.application.writer_activity() if self.application else nullcontext():
            if suffix == ".eml":
                write_message(archive, unique[0], destination)
            elif suffix == ".zip":
                write_messages_zip(archive, unique, destination, minimum=1)
            else:
                write_messages_mbox(archive, unique, destination)
        return str(destination)

    def prepare_drag(self, message_pks: list[int]) -> dict[str, str]:
        """Prepare one explicit native file drag without proactively exporting mail."""
        with self._drag_lock:
            if self._drag_closed or self._export_stop.is_set():
                raise ValueError("message viewer is closed")
            unique = list(dict.fromkeys(message_pks))
            if not unique:
                raise ValueError("select at least one message to drag")
            archive = self._archive()
            directory = self.temporary_directory / "drags" / uuid4().hex
            if len(unique) == 1:
                view = describe_message(archive, unique[0])
                destination = directory / export_filename(view)
                write_message(archive, unique[0], destination)
            elif self._multi_message_format() == "zip":
                destination = directory / f"Email Collection Toolkit Messages ({len(unique)}).zip"
                write_messages_zip(archive, unique, destination)
            else:
                destination = directory / f"Email Collection Toolkit Messages ({len(unique)}).mbox"
                write_messages_mbox(archive, unique, destination)
            token = FILE_DRAGS.register(destination)
            self._drag_tokens.add(token)
            return DragExport(filename=destination.name, token=token).model_dump()

    def start_drag(self, token: str) -> bool:
        """Allow the Windows native bridge to drag only this window's registered exports."""
        with self._drag_export(token) as path:
            if sys.platform != "win32":
                raise ValueError("This native drag bridge is Windows-only")
            drag_windows_file(self.window, path)
        return True

    @contextmanager
    def _drag_export(self, token: str) -> Iterator[Path]:
        """Keep this viewer's prepared file alive until its native consumer finishes."""
        with self._drag_lock:
            if self._drag_closed or token not in self._drag_tokens:
                raise ValueError("The prepared export is no longer available")
            path = FILE_DRAGS.resolve(token)
            if path is None:
                raise ValueError("The prepared export is no longer available")
            self._active_drags += 1
        try:
            yield path
        finally:
            with self._drag_lock:
                self._active_drags -= 1
                if self._drag_closed and not self._active_drags and self._temporary:
                    self._temporary.cleanup()

    def open_attachment(self, message_pk: int, part_id: int, confirmed: bool = False) -> dict[str, Any]:
        descriptor = attachment_descriptor(self._archive(), message_pk, part_id)
        risky = is_risky(descriptor.filename, descriptor.content_type)
        if risky and not confirmed:
            return OpenResult(filename=descriptor.filename, requires_confirmation=True).model_dump()
        destination = self.temporary_directory / "attachments" / uuid4().hex / safe_filename(
            descriptor.filename, part_id, descriptor.content_type
        )
        with self._drag_lock:
            if self._drag_closed or self._export_stop.is_set():
                raise ValueError("message viewer is closed")
            write_attachment(self._archive(), message_pk, part_id, destination)
            open_export(destination)
        return OpenResult(filename=descriptor.filename, opened=True).model_dump()

    def open_message_window(self, message_pk: int, highlight_terms: list[str] | None = None) -> bool:
        view: MessageView = describe_message(self._archive(), message_pk)
        if self.e2e_directory is not None:
            return True
        parameters = [("message", str(message_pk)), ("standalone", "1")]
        parameters.extend(("highlight", term) for term in highlight_terms or [])
        if self.application is not None:
            child_url = self.application.asset_url("index.html", parameters)
        else:
            base_url = str(self.window.get_current_url()).split("?", 1)[0]
            child_url = f"{base_url}?{urlencode(parameters)}"
        child_api = GuiApi(
            self._archive(), preferences_file=self.filter_sets.path,
            application=self.application, document=self.document,
        )
        child = webview.create_window(
            view.subject,
            child_url,
            js_api=WindowBridge(child_api, SEARCH_BRIDGE_METHODS),
            width=900,
            height=760,
            min_size=(560, 420),
            text_select=True,
            draggable=True,
            menu=self.application.menu() if self.application is not None else [],
        )
        if child is None:
            raise RuntimeError("pywebview failed to create a window")
        child_api.set_window(child)
        self.children.append(child_api)
        document_id = self.document.descriptor.document_id if self.application and self.document else None
        if self.application is not None and document_id is not None:
            with self.application._lock:
                self.application._native_child_ids[child.uid] = document_id
            self.application.controller.attach_child_window(document_id, child.uid)

        def close_child(*_args: object) -> None:
            child_api.close()
            if child_api in self.children:
                self.children.remove(child_api)
            if self.application is not None and document_id is not None:
                with self.application._lock:
                    self.application._native_child_ids.pop(child.uid, None)
                self.application.controller.close_child_window(document_id, child.uid)
                self.application._refresh_menus()

        child.events.closed += close_child
        if self.application is not None:
            self.application._refresh_menus()
        return True

    def close(self, *_args: object) -> None:
        with self._suggestion_lock:
            self._suggestion_closed = True
        self.suggestions_cancel()
        self._suggestion_executor.shutdown(wait=False, cancel_futures=True)
        with self._preview_lock:
            self._preview_closed = True
            for future in self._preview_futures:
                future.cancel()
            self._preview_futures.clear()
            self._preview_pending.clear()
        self._work_changed.notify()
        self._preview_executor.shutdown(wait=False, cancel_futures=True)
        if self.application is None or self.document is None:
            with self._ingest_window_lock:
                ingest_api, self._ingest_window_api = self._ingest_window_api, None
            if ingest_api is not None and ingest_api.window is not None:
                ingest_api.window.destroy()
                ingest_api.close()
        for child in tuple(self.children):
            if child.window is not None:
                child.window.destroy()
            child.close()
        self.children.clear()
        self.cleanup_exports()

    def cleanup_exports(self, *, quitting: bool = False) -> None:
        """Remove private copies without any window or JavaScript callbacks."""
        if self._temporary is not None or quitting:
            self._export_stop.set()
        for child in tuple(self.children):
            child.cleanup_exports(quitting=quitting)
        with self._drag_lock:
            self._drag_closed = True
            FILE_DRAGS.discard(self._drag_tokens)
            self._drag_tokens.clear()
            if self._temporary and not self._active_drags:
                self._temporary.cleanup()

    def _archive(self) -> Path:
        if self.archive is None or not _is_archive(self.archive):
            raise ValueError("choose an archive containing archive.sqlite3 and search.sqlite3")
        return self.archive


class NativeSmokeApi:
    """Expose only the three bridge calls required by the hidden smoke page."""

    def __init__(self, api: GuiApi, controller: NativeSmokeController) -> None:
        self._api = api
        self._controller = controller

    def status(self) -> dict[str, Any]:
        return self._api.status()

    def search(
        self,
        query: str,
        offset: int = 0,
        sort_by: str = "date",
        direction: str = "descending",
        search_attachments: bool = False,
        mailbox_selections: list[str] | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
    ) -> dict[str, Any]:
        return self._api.search(
            query, offset, sort_by, direction, search_attachments, mailbox_selections, limit
        )

    def native_smoke_complete(self, passed: bool, error: str | None = None) -> bool:
        self._controller.complete(passed, error)
        return True


class SetupApi:
    """Expose folder selection and the existing confirmed import workflow."""

    def __init__(self, application: PyWebViewApplication) -> None:
        self.application = application
        self.window: Any = None
        self._source: Path | None = None
        self._destination: Path | None = None
        self._lock = Lock()

    def choose_source(self) -> str | None:
        selected = self._choose_folder(self._source, destination=False)
        if selected is not None:
            self._source = selected
        return str(self._source) if self._source is not None else None

    def choose_destination(self) -> str | None:
        selected = self._choose_folder(self._destination, destination=True)
        if selected is not None:
            self._destination = selected
        return str(self._destination) if self._destination is not None else None

    def _choose_folder(self, previous: Path | None, *, destination: bool) -> Path | None:
        self._lock.acquire()
        try:
            self.application._refresh_menus()
            return self._pick_folder(previous, destination=destination)
        finally:
            self._lock.release()
            self.application._refresh_menus()

    def _pick_folder(self, previous: Path | None, *, destination: bool) -> Path | None:
        directory = previous or Path.home()
        if sys.platform == "darwin":
            selected = macos_import_picker(
                directory,
                "Select archive folder" if destination else "Select root folder to ingest",
                "Choose an existing archive or a pre-created empty folder outside the source tree."
                if destination else "Mail files and subfolders will be read without changing them.",
                "Select", folders=True, files=False, create_directories=False,
            )
        else:
            selected = self.window.create_file_dialog(
                webview.FileDialog.FOLDER, directory=str(directory), allow_multiple=False,
            )
        return dialog_paths(selected)[0] if selected else None

    def start_import(self) -> bool:
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self.application._refresh_menus()
            if self._source is None or self._destination is None:
                raise ValueError("Select both folders before starting import.")
            selection = SetupSelection(source=self._source, destination=self._destination)
            selection.validate_paths()
            controller = self.application.controller
            with self.application.writer_activity():
                document = (
                    controller.open_document(selection.destination)
                    if _is_archive(selection.destination)
                    else controller.create_document(selection.destination)
                )
            api = next((item for item in self.application._search_apis() if item.document is document), None)
            if api is None:
                api = self.application.create_search_window(controller.new_search_window(document))
            started = self.application._import_document(
                api, dialog_window=self.window, selected_roots=[selection.source],
            )
            if started:
                self.application.open_ingest_window(document)
                self._dismiss()
            return started
        finally:
            self._lock.release()
            self.application._refresh_menus()

    def cancel(self) -> bool:
        """Request Quit without depending on a JavaScript reply that may never finish."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            Thread(target=self.application.request_quit, name="mailarchiver-setup-quit", daemon=True).start()
            self.application._refresh_menus()
        finally:
            self._lock.release()
            self.application._refresh_menus()
        return True

    def _dismiss(self) -> None:
        # Keep the webview alive until pywebview delivers this bridge reply.
        self._source = self._destination = None
        self.application._setup_visible = False
        self.window.hide()
        self.application._refresh_menus()


def cleanup_stale_exports() -> None:
    """Remove only this user's private export directories whose owner PID is gone."""
    if sys.platform == "win32":
        # POSIX ownership and kill(pid, 0) are not a safe Windows liveness test.
        # Current-session exports still use TemporaryDirectory cleanup on close.
        return
    for directory in Path(tempfile.gettempdir()).glob("mailarchive-gui-*"):
        fields = directory.name.split("-", 3)
        if len(fields) != 4 or not fields[2].isdecimal() or int(fields[2]) <= 0:
            continue
        try:
            info = directory.lstat()
            if directory.is_symlink() or not directory.is_dir() or info.st_uid != os.getuid() or info.st_mode & 0o077:
                continue
            try:
                os.kill(int(fields[2]), 0)
            except ProcessLookupError:
                shutil.rmtree(directory)
        except (OSError, OverflowError):
            # Live, inaccessible, or concurrently removed directories are left alone.
            continue


class PyWebViewApplication:
    """Bind the platform-neutral application controller to pywebview windows."""

    def __init__(
        self,
        controller: ApplicationController,
        asset_server: LoopbackAssetServer | None = None,
        *,
        exit_process: Callable[[int], object] = os._exit,
        workers_override: int | None = None,
    ) -> None:
        self.controller = controller
        self._workers_override = workers_override
        self.worker_settings()  # Reject an invalid launch override before opening windows or starting tasks.
        self.asset_server = asset_server
        self._exit_process = exit_process
        self._apis: dict[str, GuiApi] = {}
        self._ingest_apis: dict[str, IngestWindowApi] = {}
        self._options_apis: dict[str, DocumentOptionsApi] = {}
        self._default_lists_apis: dict[str, DefaultListsApi] = {}
        self._native_search_ids: dict[str, str] = {}
        self._native_child_ids: dict[str, str] = {}
        self._windows_menu_hooks: set[str] = set()
        self._about_api = AboutApi(self)
        self._about_window: Any = None
        self._about_lock = RLock()
        self._antivirus_task: Future[None] | None = None
        self._license_window: Any = None
        self._whats_new_window: Any = None
        # Banners closed without Don't show again stay hidden for this session only.
        self._whats_new_hidden: set[tuple[str | None, str]] = set()
        self._processor_graph_window: Any = None
        self._reader_window: Any = None
        self._setup_api: SetupApi | None = None
        self._setup_visible = False
        self._about_visible = False
        self._notices: list[ApplicationNotice] = []
        self._pending_notices: SimpleQueue[ApplicationNotice] = SimpleQueue()
        self._connectivity: ConnectivityMonitor | None = None
        self._lifecycle: DesktopLifecycle | None = None
        self._status_observers: dict[str, PathObserver] = {}
        self._menu_observer: Any = None
        self._lock = RLock()
        self._quitting = False
        self.state_changed = ChangeSignal()
        self._quit_done = Event()
        self.quit_requested = Event()
        self._task_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="mailarchiver-command")
        self._tasks: dict[Future[None], ApplicationTask] = {}
        self._import_futures: set[Future[None]] = set()
        self._writers: set[Event] = set()
        self._rebuilding: dict[str, RebuildProgress] = {}
        self._rebuild_stops: set[str] = set()
        self._updates_started = False
        self._updating = False
        self._definition_updates = 0
        self._sparkle: SparkleBackend | WinSparkleBackend | None = None
        self._preferences_window: MacOSPreferences | None = None
        self._windows_preferences_window: Any = None
        installed_version = application_metadata().version
        self.updates = UpdateService(
            UpdateStatus(version=installed_version, channel=controller.preferences.update_channel or default_channel(installed_version),
                         automatic_checks=controller.preferences.automatic_update_checks),
            self.reserve_update_install, self.cancel_update_install, self.notify_update_deferred,
            changed=self._status_changed,
        )

        self._submit_task("stale export cleanup", cleanup_stale_exports)

    def _submit_task(self, name: str | ApplicationTask, operation: Callable[[], None], *, window_id: str | None = None) -> Future[None] | None:
        """Retain finite command futures; deadline/owner monitors remain independent."""
        task = ApplicationTask(name=name, window_id=window_id) if isinstance(name, str) else name
        with self._lock:
            if self._quitting:
                return None
            future = self._task_executor.submit(operation)
            self._tasks[future] = task
            future.add_done_callback(lambda _future: self._status_changed())
            return future

    def _reap_tasks(self) -> None:
        with self._lock:
            completed = [(future, self._tasks.pop(future)) for future in tuple(self._tasks) if future.done()]
            self._import_futures.difference_update(future for future, _name in completed)
        for future, task in completed:
            try:
                future.result()
            except CancelledError:
                pass
            except BaseException as error:  # pylint: disable=broad-exception-caught
                self.add_notice("error", f"{task.name} failed: {type(error).__name__}: {error}", window_id=task.window_id)
        self._drain_pending_notices()

    def _drain_pending_notices(self) -> None:
        """Publish queued native-callback notices away from Cocoa's event thread."""
        while True:
            try:
                notice = self._pending_notices.get_nowait()
            except Empty:
                break
            self.add_notice(notice.severity, notice.message, window_id=notice.window_id)

    @contextmanager
    def writer_activity(self) -> Iterator[None]:
        """Reserve a non-import write before Quit and expose its completion to the deadline."""
        finished = Event()
        with self._lock:
            if self._quitting or self._updating:
                raise ValueError("The application is quitting or installing an update.")
            self._writers.add(finished)
        try:
            yield
        finally:
            finished.set()
            with self._lock:
                self._writers.discard(finished)
            self._status_changed()

    def reserve_update_install(self) -> bool:
        """Prevent new writes only when all jobs, worker tails, and writer leases end."""
        with self._lock:
            if self._definition_updates or self._writers:
                return False
            if any(document.ingest_job for document in self.controller.documents()):
                return False
            if any(not future.done() for future in self._import_futures):
                return False
            if not WriterLease.reserve_update():
                return False
            self._updating = True
            return True

    @contextmanager
    def definitions_activity(self) -> Iterator[None]:
        """Definition replacement also finishes before an application update can proceed."""
        with self.writer_activity():
            with self._lock:
                self._definition_updates += 1
            try:
                yield
            finally:
                with self._lock:
                    self._definition_updates -= 1
                self._status_changed()

    def cancel_update_install(self) -> None:
        with self._lock:
            if self.updates.status.phase in {"deferred", "installing"}:
                self._quitting = False
                self.quit_requested.clear()
                self._quit_done.set()
            self._updating = False
            WriterLease.cancel_update()

    def notify_update_deferred(self, detail: str) -> None:
        if self._sparkle is not None:
            self.add_notice("information", detail)
            if (self._definition_updates or any(document.ingest_job for document in self.controller.documents())
                    or any(not future.done() for future in self._import_futures) or WriterLease.writers_active()):
                macos_alert("Update ready — archive work is active", detail, ("Wait for work to finish",))

    def start_updates(self) -> None:
        if self._updates_started:
            return
        self._updates_started = True
        try:
            if sys.platform == "darwin" and getattr(sys, "frozen", False):
                self.updates.status.channel = self.controller.initialize_updates(application_metadata().version)
            if sys.platform == "win32":
                from .winsparkle import start_windows_updater
                self._sparkle = start_windows_updater(self.updates, self.request_update_quit)
            else:
                self._sparkle = start_installed_updater(self.updates)
        except (OSError, RuntimeError, ValueError) as error:
            self.updates.fail(str(error))
            self.add_notice("warning", f"Updates unavailable: {error}")

    def show_update_preferences(self) -> None:
        try:
            if sys.platform == "win32":
                from .windows_update_preferences import show_windows_update_preferences
                previous = self._windows_preferences_window
                if previous is not None and not previous.events.closed.is_set():
                    previous.restore()
                    previous.show()
                    return
                window = show_windows_update_preferences(self.updates,
                    lambda channel, automatic: self.controller.configure_updates(channel, automatic, strict=True),
                    self.worker_settings, self.save_preferences, lambda: self._quitting,
                    lambda: self.controller.preferences.imap_connections,
                    lambda: self.controller.preferences.multi_message_drag_format, self.save_drag_format)
                self._windows_preferences_window = window

                def closed(*_args: object) -> None:
                    if self._windows_preferences_window is window:
                        self._windows_preferences_window = None

                window.events.closed += closed
                self._refresh_menus()
            else:
                if self._preferences_window is None:
                    self._preferences_window = MacOSPreferences(self.updates, self.save_preferences, self.save_drag_format)
                preferences = self.controller.preferences
                self._preferences_window.show(self.worker_settings(), preferences.imap_connections,
                                              preferences.multi_message_drag_format)
        except (OSError, ValueError) as error:
            self.add_notice("warning", f"Could not save preferences: {error}")
            return
        if self.controller.preference_error:
            self.add_notice("warning", self.controller.preference_error)

    def worker_settings(self) -> WorkerSettings:
        return WorkerSettings(preferences=self.controller.preferences.workers, command_line=self._workers_override)

    def save_drag_format(self, value: MultiMessageFormat) -> None:
        """Persist the multi-message drag format and tell open search windows."""
        self.controller.configure_drag_format(value, strict=True)
        windows = [api.window for api in self._search_apis() if api.window is not None]
        script = f"window.setMultiMessageDragFormat?.({json.dumps(value)});"

        def deliver() -> None:
            # Off the caller's thread: the macOS preferences pane calls this on the main
            # thread, where waiting for WebKit's script completion would deadlock.
            for window in windows:
                try:
                    window.run_js(script)
                except Exception:  # pylint: disable=broad-exception-caught
                    logging.getLogger(__name__).debug("Drag format delivery failed", exc_info=True)

        Thread(target=deliver, name="drag-format", daemon=True).start()

    def save_preferences(self, channel: UpdateChannel, automatic: bool, workers: WorkerPreferences | None,
                         imap_connections: int | None = None) -> None:
        if workers is not None and self._workers_override is not None:
            raise ValueError(self.worker_settings().override_note)
        self.controller.configure_preferences(channel, automatic, workers, imap_connections, strict=True)

    def asset_url(
        self, asset: str, parameters: list[tuple[str, str]] | None = None
    ) -> str:
        if self.asset_server is not None:
            return self.asset_server.url(asset, parameters)
        suffix = f"?{urlencode(parameters)}" if parameters else ""
        return f"{GUI_DIRECTORY / asset}{suffix}"

    def show_license(self) -> None:
        """Open a selectable offline license; reuse it until its window closes."""
        with self._lock:
            if self._license_window is not None:
                self._license_window.restore()
                self._license_window.show()
                return
            window = webview.create_window(
                f"License — {APPLICATION_NAME}", html=license_html(),
                width=760, height=640, min_size=(400, 300),
                text_select=True, menu=self.menu(),
            )
            if window is None:
                raise RuntimeError("pywebview failed to create a license window")
            self._license_window = window

            def closed(*_args: object) -> None:
                with self._lock:
                    self._license_window = None
                self._refresh_menus()

            window.events.closed += closed
        self._refresh_menus()

    def pending_whats_new(self, archive: Path | None) -> list[WhatsNewBanner]:
        """Unseen significant entries: application ones everywhere, archive ones for this archive."""
        version = application_metadata().version
        entries = pending_entries(version, set(self.controller.preferences.whats_new_dismissed), "application")
        archive_key: str | None = None
        if archive is not None:
            archive_key = os.path.normcase(str(archive.resolve()))
            try:
                seen = archive_seen(archive)
            except ConfigurationError:
                seen = set()  # The Sources tab and imports report an unreadable config.yaml.
            entries += pending_entries(version, seen, "archive")
        with self._lock:
            hidden = set(self._whats_new_hidden)
        return [WhatsNewBanner.from_entry(entry) for entry in entries
                if (None if entry.scope == "application" else archive_key, entry.id) not in hidden]

    def hide_whats_new(self, ids: list[str], archive: Path | None) -> None:
        archive_key = os.path.normcase(str(archive.resolve())) if archive is not None else None
        with self._lock:
            for entry_id in ids:
                self._whats_new_hidden.add((None, entry_id))
                if archive_key is not None:
                    self._whats_new_hidden.add((archive_key, entry_id))

    @staticmethod
    def archive_whats_new_ids(ids: list[str]) -> list[str]:
        archive_ids = {entry.id for entry in entries_for(application_metadata().version) if entry.scope == "archive"}
        return [entry_id for entry_id in ids if entry_id in archive_ids]

    def dismiss_application_whats_new(self, ids: list[str]) -> None:
        application_ids = {entry.id for entry in entries_for(application_metadata().version)
                           if entry.scope == "application"}
        self.controller.dismiss_whats_new([entry_id for entry_id in ids if entry_id in application_ids])

    def show_whats_new(self) -> None:
        """Help > What's New: every entry for this version, offline; reuse the window until it closes."""
        with self._lock:
            if self._whats_new_window is not None:
                self._whats_new_window.restore()
                self._whats_new_window.show()
                return
            metadata = application_metadata()
            window = webview.create_window(
                f"What's New — {APPLICATION_NAME}",
                html=whats_new_html(metadata.name, metadata.version, entries_for(metadata.version)),
                width=640, height=600, min_size=(400, 300), text_select=True, menu=self.menu(),
            )
            if window is None:
                raise RuntimeError("pywebview failed to create a What's New window")
            self._whats_new_window = window

            def closed(*_args: object) -> None:
                with self._lock:
                    self._whats_new_window = None
                self._refresh_menus()

            window.events.closed += closed
        self._refresh_menus()

    def create_about_window(self, *, hidden: bool = False) -> None:
        """Retain the application anchor; show health on an explicit About request."""
        self._ensure_about_window(hidden=hidden)

    def _ensure_about_window(self, *, hidden: bool = False) -> webview.Window:
        """Serialize About creation without holding the general application lock across native UI calls."""
        with self._about_lock:
            if self._connectivity is None:
                self._connectivity = ConnectivityMonitor(changed=self._status_changed)
            if self._about_window is not None and not self._about_window.events.closed.is_set():
                self._about_visible = True
                self._about_window.restore()
                self._about_window.show()
                self._connectivity.request()
                self._refresh_menus()
                return self._about_window
            window = webview.create_window(
                f"About {APPLICATION_NAME}",
                self.asset_url("about.html"),
                js_api=WindowBridge(self._about_api, ("status", "update_definitions", "show_processor_graph")),
                width=620,
                height=620,
                hidden=hidden,
                min_size=(480, 420),
                text_select=True,
                menu=self.menu(),
            )
            if window is None:
                raise RuntimeError("pywebview failed to create a window")
            self._about_window = window
            self.state_changed.notify()
            self._about_visible = not hidden
            window.events.shown += lambda *_args: self._refresh_menus()

            def closing(*_args: object) -> bool:
                if self._quitting or sys.platform == "win32":
                    return True
                # Keep a hidden native window so closing the last visible window does
                # not end pywebview's event loop or remove File/New/Open and About.
                self._about_visible = False
                window.hide()
                self._refresh_menus()
                return False

            def closed(*_args: object) -> None:
                with self._about_lock:
                    if self._about_window is not window:
                        return
                    self._about_window = None
                    self._about_visible = False
                self._refresh_menus()

            window.events.closing += closing
            window.events.closed += closed
            self._refresh_menus()
            return window

    def check_antivirus_updates(self) -> None:
        """Coalesce pending commands and dispatch through the captured, shared About window."""
        def check() -> None:
            window = self._ensure_about_window()
            window.evaluate_js("void updateDefinitions();")

        with self._lock:
            if self._antivirus_task is None or self._antivirus_task.done():
                self._antivirus_task = self._submit_task("Anti-virus update check", check)

    def show_processor_graph(self) -> bool:
        """Open or focus one read-only graph window using the current About registry."""
        reused = False
        with self._lock:
            if self._quitting:
                return False
            window = self._processor_graph_window
            if window is None:
                window = webview.create_window(
                    f"{APPLICATION_NAME} — Processor graph", self.asset_url("processor-graph.html"),
                    js_api=WindowBridge(ProcessorGraphApi(self), ("status",)),
                    width=1150, height=820, min_size=(640, 480), text_select=True, menu=self.menu(),
                )
                if window is None:
                    raise RuntimeError("Could not open processor graph")
                self._processor_graph_window = window

                def closed(*_args: object) -> None:
                    with self._lock:
                        if self._processor_graph_window is window:
                            self._processor_graph_window = None
                    self._refresh_menus()

                window.events.closed += closed
            else:
                reused = True
        if reused:
            window.restore()
            window.show()
            window.run_js("window.refreshProcessorGraph?.();")
        self._refresh_menus()
        return True

    def add_notice(self, severity: Literal["information", "warning", "error"], message: str, *,
                   window_id: str | None = None, imap_source_id: str | None = None) -> None:
        notice = ApplicationNotice(severity=severity, message=message, window_id=window_id, imap_source_id=imap_source_id)
        with self._lock:
            self._notices.append(notice)
            self._notices = self._notices[-100:]
        self._status_changed()
        if severity != "information" and not self._quitting:
            for api in self._search_apis():
                if api.window is not None and (window_id is None or (api.search_window and api.search_window.window_id == window_id)):
                    api.window.run_js(f"window.mailArchiverNotice?.({notice.model_dump_json()});")

    def window_notices(self, window_id: str | None) -> list[ApplicationNotice]:
        return [notice for notice in self.notices() if notice.window_id is None or notice.window_id == window_id]

    def notices(self) -> list[ApplicationNotice]:
        self._reap_tasks()
        with self._lock:
            return [notice.model_copy(deep=True) for notice in self._notices]

    def about_status(self) -> AboutStatus:
        documents = self.controller.documents()
        active = self.controller.active_document
        disk_path = (active.path if active else None) or next(
            (document.path for document in documents if document.path), Path.home()
        )
        assert disk_path is not None
        disk_error = None
        try:
            free = shutil.disk_usage(disk_path).free
        except OSError as error:
            free = 0
            disk_error = str(error)
        ingests = []
        for document in documents:
            if document.path is None:
                continue
            job = document.ingest_job
            status = latest_ingest_status(document.path)
            ingests.append(
                AboutIngestStatus(
                    archive=str(document.display_path or document.path),
                    owner_window_id=job.owner_window_id if job else None,
                    operation_id=job.operation_id if job else None,
                    status=status.for_display() if status is not None else None,
                )
            )
        inventory = plugin_inventory(active.path if active else None)
        return AboutStatus(
            metadata=application_metadata(),
            disk_path=str(disk_path),
            disk_free_bytes=free,
            disk_error=disk_error,
            internet=self._connectivity.status() if self._connectivity else InternetStatus(),
            notices=self.notices(),
            ingests=ingests,
            antivirus=scanner_availability(),
            processors=inventory.processors,
            acquisition_plugins=inventory.acquisition_plugins,
            plugin_inventory_error=inventory.error,
        )

    def create_search_window(self, session: SearchWindow, *, parameters: list[tuple[str, str]] | None = None) -> GuiApi:
        document = self.controller.document(session.document_id)
        api = GuiApi(
            document.path,
            application=self,
            document=document,
            search_window=session,
        )
        status = api.status()
        window = webview.create_window(
            _window_title(document, int(status["message_count"])),
            self.asset_url("index.html", parameters),
            js_api=WindowBridge(api, SEARCH_BRIDGE_METHODS),
            width=session.geometry.width,
            height=session.geometry.height,
            x=session.geometry.x,
            y=session.geometry.y,
            min_size=(900, 560),
            text_select=True,
            draggable=True,
            menu=self.menu(),
        )
        if window is None:
            raise RuntimeError("pywebview failed to create a window")
        api.set_window(window)
        self._watch_status(document)
        with self._lock:
            self._apis[session.window_id] = api
            self.state_changed.notify()
            self._native_search_ids[window.uid] = session.window_id
        window.events.shown += lambda *_args: self.activate_window(session.window_id)
        window.events.shown += lambda *_args: set_macos_document_path(window, document.display_path)
        set_macos_document_path(window, document.display_path)
        window.events.restored += lambda *_args: self.activate_window(session.window_id)
        window.events.closing += lambda *_args: self._can_close_search_window(session.window_id)
        window.events.closed += lambda *_args: self._close_window(session.window_id)
        self._refresh_menus()
        return api

    def _watch_status(self, document: ArchiveDocument) -> None:
        if document.path is None:
            return
        key = document.descriptor.document_id
        with self._lock:
            if not self._quitting and key not in self._status_observers:
                self._status_observers[key] = PathObserver(
                    [document.path / "status", document.path / "config.yaml"], self._status_changed)

    def _retire_status_observers(self) -> None:
        """Release unused document watches outside locks needed by their callbacks."""
        with self._lock:
            live = {document.descriptor.document_id for document in self.controller.documents()}
            retired = [(key, observer) for key, observer in self._status_observers.items() if key not in live]
        for key, observer in retired:
            self._close_status_observer(key, observer)

    def _close_status_observer(self, key: str, observer: PathObserver) -> None:
        observer.close()
        with self._lock:
            if self._status_observers.get(key) is observer:
                self._status_observers.pop(key)

    def _status_changed(self) -> None:
        if self._quitting:
            return
        if self._preferences_window is not None and sys.platform == "darwin":
            import_module("PyObjCTools.AppHelper").callAfter(self._preferences_window.refresh_status)
        activity = getattr(self._sparkle, "activity_changed", None)
        if activity is not None:
            activity()
        self._post_status_change(self._registered_windows())

    def _lifecycle_status_changed(self) -> None:
        # Cocoa may need to finish opening a window while a worker holds the
        # application lock. The native window list suffices for this refresh.
        if not self._quitting:
            self._post_status_change(tuple(webview.windows))

    @staticmethod
    def _post_status_change(windows: tuple[webview.Window, ...]) -> None:
        for window in windows:
            try:
                post_window_event(window, "mailarchiver-status-changed")
            except Exception:  # pylint: disable=broad-exception-caught
                logging.getLogger(__name__).debug("Status change delivery failed", exc_info=True)

    def activate_window(self, window_id: str) -> None:
        self.controller.activate_window(window_id)
        self._refresh_menus()
        self._status_changed()

    def document_for_native_window(self, uid: str) -> ArchiveDocument | None:
        """Resolve child windows even after the last search window has closed."""
        with self._lock:
            document_id = self._native_child_ids.get(uid)
            if document_id is not None:
                return self.controller.document(document_id)
            window_id = self._native_search_ids.get(uid)
            api = self._apis.get(window_id) if window_id is not None else None
            return api.document if api is not None else None

    def active_document(self) -> ArchiveDocument | None:
        native = webview.active_window()
        return self.document_for_native_window(native.uid) if native is not None else self.controller.active_document

    def menu_context(self, active: Any, *, open_window: bool = True) -> MenuContext:
        """Which archive commands the focused native window supports (none when it is closed)."""
        if active is None or not open_window:
            return MenuContext()
        with self._lock:
            search_id = self._native_search_ids.get(active.uid)
            search_api = self._apis.get(search_id) if search_id is not None else None
            child_id = self._native_child_ids.get(active.uid)
        search = bool(search_api and search_api.document and search_api.document.path)
        child = self.controller.document(child_id) if child_id else None
        return MenuContext(search=search, archive=search or bool(child and child.path))

    def active_api(self) -> GuiApi | None:
        native = webview.active_window()
        if native is not None:
            with self._lock:
                window_id = self._native_search_ids.get(native.uid)
                document_id = self._native_child_ids.get(native.uid)
                if window_id is None and document_id is not None:
                    window_id = next((key for key, value in self._apis.items() if value.document is self.controller.document(document_id)), None)
                api = self._apis.get(window_id) if window_id else None
            if window_id is not None:
                self.controller.activate_window(window_id)
            return api
        session = self.controller.active_window
        with self._lock:
            return self._apis.get(session.window_id) if session else None

    def new_document(self) -> bool:
        anchor = self._dialog_window()
        if anchor is None:
            return False
        created = self._create_new_document(anchor)
        if created is None:
            return False
        self._import_document(created)
        return True

    def _create_new_document(self, anchor: Any) -> GuiApi | None:
        selected = anchor.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home()),
            save_filename="Untitled.mailarchive",
            file_types=("Email Collection Toolkit archive (*.mailarchive)",),
        )
        if not selected:
            return None
        try:
            destination = archive_destination(selected)
            with self.writer_activity():
                document = self.controller.create_document(destination)
        except (OSError, ValueError) as error:
            self.add_notice("error", f"Could not create archive: {error}")
            return None
        api = self.create_search_window(self.controller.new_search_window(document))
        if self._reader_window is not None:
            self._reader_window.hide()
        return api

    def show_setup(self) -> None:
        """Show all three setup steps together, retaining a single setup window."""
        if sys.platform == "win32":
            self.show_reader_start()
            return
        with self._lock:
            api = self._setup_api
            reused = api is not None
            if api is None:
                api = SetupApi(self)
                window = webview.create_window(
                    f"{APPLICATION_NAME} — Get started", self.asset_url("setup.html"),
                    js_api=WindowBridge(api, ("choose_source", "choose_destination", "start_import", "cancel")),
                    width=760, height=650, min_size=(560, 580), text_select=True, menu=self.menu(),
                )
                if window is None:
                    raise RuntimeError("pywebview failed to create a setup window")
                api.window = window
                self._setup_api = api

                def closed(*_args: object) -> None:
                    with self._lock:
                        self._setup_api = None
                        self._setup_visible = False
                    self._refresh_menus()

                window.events.closing += lambda *_args: not api._lock.locked()
                window.events.closed += closed
            self._setup_visible = True
        if reused:
            api.window.restore()
            api.window.show()
        self._refresh_menus()

    def show_reader_start(self) -> None:
        """Offer archive opening without advertising unsupported Windows writes."""
        if self._reader_window is not None:
            self._reader_window.show()
            return
        window = webview.create_window(
            APPLICATION_NAME, self.asset_url("reader.html"),
            js_api=WindowBridge(self, ("open_archive_dialog", "new_document", "request_quit")),
            width=700, height=430, min_size=(500, 330), menu=self.menu(),
        )
        if window is None:
            raise RuntimeError("Could not open reader welcome window")
        self._reader_window = window

        def closing(*_args: object) -> bool:
            if self._quitting:
                return True
            if self._search_apis():
                window.hide()
            else:
                self.request_quit()
            return False

        window.events.closing += closing
        window.events.shown += lambda *_args: self._refresh_menus()

    def new_search_window(self) -> bool:
        document = self.active_document()
        if document is None:
            return False
        self.create_search_window(self.controller.new_search_window(document))
        return True

    def import_active_document(self) -> bool:
        """Collect a supported local source and start typed ingest off the webview thread."""
        api = self.active_api()
        if api is None and (document := self.active_document()) is not None:
            api = self.create_search_window(self.controller.new_search_window(document))
        return self._import_document(api) if api is not None else False

    def _import_document(
        self, api: GuiApi, *, directory_only: bool = False, dialog_window: Any = None,
        selected_roots: list[Path] | None = None,
    ) -> bool:
        if api.window is None or api.document is None or api.document.path is None or api.search_window is None:
            return False
        window_id = api.search_window.window_id
        self.controller.activate_window(window_id)
        try:
            document = self.controller.import_document()
        except (ArchiveBusyError, ValueError) as error:
            self.add_notice("warning", str(error), window_id=window_id)
            return False
        anchor = dialog_window or api.window
        if document.path is None:
            raise ValueError("Import requires a saved archive")
        destination = document.display_path or document.path
        title = f"Import into {destination.name}"
        antivirus = scanner_availability()
        if selected_roots is None:
            try:
                picker_directory = configured_import_directory(document.path)
            except ValueError as error:
                self.add_notice("warning", str(error), window_id=window_id)
                picker_directory = destination.parent
            if sys.platform == "darwin":
                selected_sources = macos_import_picker(
                    picker_directory, title,
                    f"Destination archive: {destination}\n"
                    "Choose mail files or directories. Directories include supported mail files and subdirectories.",
                    "Import", folders=True, multiple=True,
                    warning=None if antivirus.configured else UNSCANNED_WARNING,
                )
            else:
                choose_folders = directory_only or anchor.create_confirmation_dialog(
                    title, f"Destination archive: {destination}\n\nChoose OK for folders or Cancel for files.",
                )
                selected_sources = anchor.create_file_dialog(
                    webview.FileDialog.FOLDER if choose_folders else webview.FileDialog.OPEN,
                    directory=str(picker_directory), allow_multiple=True,
                    file_types=() if choose_folders else ("Mail source files (*.*)",),
                )
            if not selected_sources:
                return False
            roots = list(dialog_paths(selected_sources))
        else:
            roots = selected_roots
        try:
            store = DocumentOptions(document.path)
            owner_revision = store.state().revision
            defaults = store.defaults(roots)
            if sys.platform == "darwin":
                owner_rules = macos_owner_rules(destination, defaults)
            else:
                prompt = OwnerRulesPrompt(defaults)
                window = webview.create_window(
                    f"Owner emails for {destination.name}", self.asset_url("options.html", [("import", "1")]),
                    js_api=WindowBridge(prompt, ("status", "update", "cancel")), width=660, height=620,
                )
                if window is None:
                    raise RuntimeError("Could not open owner email editor")
                prompt.window = window
                window.events.closed += prompt.cancel
                owner_rules = prompt.result.result()
            if owner_rules is None:
                return False
        except (OSError, ValueError) as error:
            self.add_notice("error", f"Could not load owner email rules: {error}", window_id=window_id)
            if sys.platform == "darwin":
                macos_alert(title, str(error), ("OK",))
            return False
        summary = "\n".join(str(root) for root in roots)
        confirmation = (
            f"Destination archive: {destination}\n\nRead-only sources:\n{summary}\n\n"
            f"Owner emails: {', '.join(owner_rules.include)}\n"
            f"Exclude: {', '.join(owner_rules.exclude) or '(none)'}\n\n{antivirus.detail}"
        )
        if not antivirus.configured:
            self.add_notice("warning", f"{destination}: antivirus unavailable; scanner errors will be recorded while importing continues.", window_id=window_id)
        confirmed = (
            macos_alert(title, confirmation, ("Import", "Cancel"), body_width=IMPORT_CONFIRMATION_WIDTH) == 0
            if sys.platform == "darwin" else anchor.create_confirmation_dialog(title, confirmation)
        )
        if not confirmed:
            return False
        return self.start_import(api, roots, owner_rules=owner_rules, owner_revision=owner_revision)

    def start_import(
        self, api: GuiApi, roots: list[Path], owner_names: Path | None = None, *, owner_rules: OwnerRules | None = None,
        owner_revision: str | None = None,
        scan_policy: Literal["clamav", "not-scanned"] = "clamav",
        processing_request: IngestRequest | None = None,
    ) -> bool:
        """Acquire both ingest layers before launching the shared service."""
        if self._quitting or self._updating:
            return False
        document = api.document
        session = api.search_window
        if document is None or document.path is None or session is None:
            return False
        request = processing_request or IngestRequest(
            archive=document.path, owner_names_file=owner_names, owner_rules=owner_rules,
            roots=[str(root) for root in roots], scan_policy=scan_policy,
        )
        request = request.model_copy(update={"workers": self.worker_settings().effective_count,
                                            "imap_connections": self.controller.preferences.imap_connections})
        ingesting = bool(request.roots or (request.continue_ingest and unfinished_work(document.path).ingest))
        operation_id = uuid4().hex
        lease: WriterLease | None = None
        try:
            validate_ingest_paths(request.roots, request.archive)
            with self.writer_activity():
                try:
                    lease = WriterLease.acquire(
                        document.path, document.descriptor.identity, "GUI import", operation_id,
                        application_metadata().version,
                    )
                    if owner_rules is not None:
                        DocumentOptions(document.path).save(owner_rules, lease, owner_revision)
                    job = IngestJob(operation_id=operation_id, owner_window_id=session.window_id,
                                    kind="ingest" if ingesting else "content")
                    with self._lock:
                        if self._quitting or self._updating:
                            raise ValueError("The application is stopping imports or installing an update.")
                        self.controller.begin_ingest(document.descriptor.document_id, job, lease)
                except BaseException:
                    if lease is not None:
                        lease.release()
                    raise
        except (OSError, ArchiveBusyError, ValueError) as error:
            self.add_notice("warning", f"Import did not start: {error}", window_id=session.window_id)
            return False
        self.add_notice("information", f"Import started for {document.display_path}", window_id=session.window_id)
        if (processing_request.scan_policy if processing_request else scan_policy) == "not-scanned":
            self.add_notice("warning", f"{document.display_path}: importing WITHOUT antivirus scanning.", window_id=session.window_id)
        self._refresh_menus()
        task = ApplicationTask(name=f"Import for {document.display_path}", window_id=session.window_id)
        def import_worker() -> None:
            try:
                self._run_import(document, operation_id, lease, request, job.stop, task=task)
            finally:
                job.finished.set()

        def cancelled(future: Future[None]) -> None:
            if future.cancelled():
                try:
                    self.controller.finish_ingest(document.descriptor.document_id, operation_id, published=False)
                except ValueError:
                    pass
                finally:
                    lease.release()
                    job.finished.set()

        with self._lock:
            try:
                future = self._submit_task(task, import_worker)
                if future is None:
                    self.controller.finish_ingest(document.descriptor.document_id, operation_id, published=False)
                    job.finished.set()
                    return False
                self._import_futures.add(future)
                future.add_done_callback(cancelled)
            except BaseException:
                self.controller.finish_ingest(document.descriptor.document_id, operation_id, published=False)
                job.finished.set()
                raise
        return True

    def suspend_import(self, document: ArchiveDocument) -> bool:
        """Activity > Suspend: checkpoint an import, or stop a rebuild (keeping the current databases)."""
        with self._lock:
            if self._quitting or self._updating:
                return False
            document_id = document.descriptor.document_id
            if document_id in self._rebuilding:
                self._rebuild_stops.add(document_id)
                return True
            job = document.ingest_job
            if job is None:
                return False
            job.stop.set()
        return True

    def rebuild_running(self, document: ArchiveDocument) -> bool:
        with self._lock:
            return document.descriptor.document_id in self._rebuilding

    def rebuild_stopping(self, document: ArchiveDocument) -> bool:
        with self._lock:
            return document.descriptor.document_id in self._rebuild_stops

    def resume_import(self, document: ArchiveDocument) -> bool:
        """Resume with the original request, including suspension during preflight."""
        if document.path is None or document.ingest_job is not None or self.rebuild_running(document):
            return False
        latest = latest_ingest_status(document.path)
        if latest is not None and latest.activity_kind in ("rebuild", "reprocess") and latest.state != "completed":
            # A rebuild cannot resume part-way; Continue starts it again (no confirmation needed).
            session = next((window for window in self.controller.windows()
                            if window.document_id == document.descriptor.document_id), None)
            api = (GuiApi(document.path, application=self, document=document, search_window=session) if session else
                   self.create_search_window(self.controller.new_search_window(document)))
            archive = document.path
            return self._submit_task("Rebuild databases", lambda: self._rebuild_archive(api, document, archive)) is not None
        request = resume_request(document.path, True, True)
        session = next((window for window in self.controller.windows()
                        if window.document_id == document.descriptor.document_id), None)
        api = (GuiApi(document.path, application=self, document=document, search_window=session) if session else
               self.create_search_window(self.controller.new_search_window(document)))
        return self.start_import(api, [], processing_request=request)

    def offer_rebuild(self, api: GuiApi, reason: str) -> bool:
        """Pop up the rebuild confirmation when a search finds an index it cannot use."""
        return self._rebuild_document(api, "Rebuild needed before searching", reason)

    def rescan_imports(self, api: GuiApi) -> bool:
        """Confirm, then import every checked source again (unchanged files are skipped)."""
        document = api.document
        if document is None or document.path is None or api.search_window is None or api.window is None:
            return False
        if document.ingest_job is not None or self.rebuild_running(document):
            self.add_notice("warning", "Wait for the current import or rebuild to finish before rescanning.",
                            window_id=api.search_window.window_id)
            return False
        archive = document.path
        window_id = api.search_window.window_id

        def rescan() -> None:
            sources = [entry for entry in archive_sources(archive) if entry.enabled]
            roots = rescan_roots(archive, self.worker_settings().effective_count)
            if not roots:
                self.add_notice("warning", "No checked source is available to rescan. Check one on the Sources tab.",
                                window_id=window_id)
                return
            owner_rules = DocumentOptions(archive).defaults()
            title = "Rescan imports?"
            message = ("Import every checked source again:\n" + "\n".join(
                f"• {entry.detail}" + ("" if entry.available else " (unavailable, skipped)") for entry in sources)
                + "\n\nFiles unchanged since they were last imported are skipped, mail servers are checked for "
                "new messages, and messages already in the archive are recognized as duplicates.")
            confirmed = (macos_alert(title, message, ("Rescan", "Cancel"), body_width=IMPORT_CONFIRMATION_WIDTH) == 0
                         if sys.platform == "darwin" else api.window.create_confirmation_dialog(title, message))
            if not confirmed:
                return
            request = IngestRequest(archive=archive, roots=roots, owner_rules=owner_rules, save_owner_defaults=False)
            if self.start_import(api, [], processing_request=request):
                self.open_ingest_window(document)

        return self._submit_task("Rescan imports", rescan, window_id=window_id) is not None

    def rebuild_active_document(self) -> bool:
        """File > Rebuild Databases…: confirm, then rebuild derived data for the active archive.

        Catalog metadata and the search index are rebuilt from the canonical MBOX files
        into new databases that replace the live ones (kept as `.old`) only when complete;
        then, if the archive has a processing database, its processors are re-run in place
        so manual identity decisions are kept. Byte progress appears in the status line.
        """
        api = self.active_api()
        if api is None:
            return False
        return self._rebuild_document(api, "Rebuild databases?", "")

    def _rebuild_document(self, api: GuiApi, title: str, reason: str) -> bool:
        if api.document is None or api.document.path is None or api.window is None or api.search_window is None:
            return False
        document = api.document
        archive = document.path
        assert archive is not None
        window_id = api.search_window.window_id
        if document.ingest_job is not None:
            self.add_notice("warning", "Suspend the active import or processing before rebuilding the databases.",
                            window_id=window_id)
            return False
        if document.descriptor.document_id in self._rebuilding:
            self.add_notice("information", f"{document.display_path or archive} is already being rebuilt.",
                            window_id=window_id)
            return False

        def rebuild() -> None:
            message = (
                (f"{reason}\n\n" if reason else "")
                + f"Archive: {document.display_path}\n\n"
                "Re-read every stored message and rebuild its catalog details (Message-ID, sender, recipients, "
                "subject, date) and the search index, then re-run processors. This may take a long time; "
                + ("search works again when the new databases are finished.\n\n" if reason else
                   "search keeps working on the current databases until the new ones are finished.\n\n")
                + "Stored mail, sources and your own decisions are kept. No mail is downloaded. The previous "
                "databases are kept as archive.sqlite3.old and search.sqlite3.old."
            )
            confirmed = (macos_alert(title, message, ("Rebuild", "Cancel")) == 0 if sys.platform == "darwin"
                         else api.window.create_confirmation_dialog(title, message))
            if confirmed:
                self._rebuild_archive(api, document, archive)

        return self._submit_task("Rebuild databases", rebuild, window_id=window_id) is not None

    def rebuild_status(self, document: ArchiveDocument) -> RebuildStatus | None:
        with self._lock:
            progress = self._rebuilding.get(document.descriptor.document_id)
        if progress is None:
            return None
        return RebuildStatus(phase=progress.phase, percent=round(progress.percent, 1),
                               completed_bytes=progress.completed_bytes, total_bytes=progress.total_bytes,
                               eta=progress.eta(time.monotonic()))

    def _rebuild_archive(self, api: GuiApi, document: ArchiveDocument, archive: Path) -> None:
        """Run the rebuild under the writer lease, then queue processors when they exist."""
        label = document.display_path or archive
        document_id = document.descriptor.document_id
        with self._lock:
            if document_id in self._rebuilding:
                return
            self._rebuilding[document_id] = RebuildProgress(phase="Preparing to rebuild", total_bytes=0)
            self._rebuild_stops.discard(document_id)
        self._status_changed()

        def observe(progress: RebuildProgress) -> None:
            with self._lock:
                self._rebuilding[document_id] = progress
            self._status_changed()

        result = None
        try:
            with self.writer_activity():
                result = rebuild_archive(archive, workers=configured_workers(), observer=observe,
                                           should_stop=lambda: self._quitting or document_id in self._rebuild_stops,
                                           application_version=application_metadata().version)
        except RebuildInterrupted:
            return
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            self.add_notice("error", f"Could not rebuild the databases of {label}: {error}")
            return
        finally:
            with self._lock:
                self._rebuilding.pop(document_id, None)
                self._rebuild_stops.discard(document_id)
                window_ids = tuple(window_id for window_id, item in self._apis.items() if item.document is document)
            if not self._quitting:
                self._refresh_search_windows(window_ids)
            self._status_changed()
        self.add_notice("information", (
            f"Rebuilt the databases of {label} from {result.messages:,} messages; {result.changed:,} catalog entries changed"
            + (f", {result.failures:,} kept their previous values" if result.failures else "")
            + ". The previous databases are kept as .old files."))
        if result.processing_database and not self._quitting:
            request = resume_request(archive, False, True).model_copy(update={"reprocess": True})
            if self.start_import(api, [], processing_request=request):
                self.open_ingest_window(document)

    def stop_imports_for_quit(self) -> tuple[IngestJob, ...]:
        """Called only after confirmation; prevent new imports and stop all existing jobs."""
        with self._lock:
            self._quitting = True
            self.quit_requested.set()
            jobs = tuple(job for document in self.controller.documents() if (job := document.ingest_job) is not None)
            for job in jobs:
                job.stop.set()
            for future in tuple(self._import_futures):
                future.cancel()
            return jobs

    def _run_import(
        self,
        document: ArchiveDocument,
        operation_id: str,
        lease: WriterLease,
        request: IngestRequest,
        stop: Event,
        *, task: ApplicationTask | None = None,
    ) -> None:
        error: BaseException | None = None
        outcome = IngestOutcome()
        job = document.ingest_job
        notice_task = task or ApplicationTask(name=f"Import for {document.display_path}")
        notice_task.window_id = job.owner_window_id if job is not None else ""

        def notice(severity: Literal["information", "warning", "error"], message: str, *,
                   imap_source_id: str | None = None) -> None:
            current = document.ingest_job
            if current is not None and current.operation_id == operation_id:
                notice_task.window_id = current.owner_window_id
            self.add_notice(severity, message, window_id=notice_task.window_id, imap_source_id=imap_source_id)

        try:
            run_ingest(request, lease, stop_event=stop, outcome=outcome, terminal=False,
                       imap_transport=self._lifecycle.transport if self._lifecycle is not None else None)
            try:
                if request.roots:
                    remember_import_directory(request.archive, [Path(root) for root in request.roots])
            except (OSError, ValueError) as config_error:
                notice("warning", f"Import completed but the source directory could not be saved: {config_error}")
        except BaseException as caught:  # pylint: disable=broad-exception-caught
            if isinstance(caught, ConfigurationError):
                logging.getLogger(__name__).warning("%s", caught)
            else:
                logging.getLogger(__name__).debug("Best-effort operation failed", exc_info=True)
            error = caught
            if isinstance(caught, (IngestInterrupted, ImapPaused, ImapAuthenticationError)):
                try:
                    if outcome.accepted_request is None:
                        raise ValueError("Import stopped before its settings were accepted.")
                    remember_interrupted_request(outcome.accepted_request)
                except (OSError, sqlite3.Error, ValueError) as save_error:
                    notice("error", f"Could not save suspended import settings: {save_error}")
        finally:
            try:
                completion = self.controller.finish_ingest(
                    document.descriptor.document_id,
                    operation_id,
                    published=outcome.published,
                )
                notice_task.window_id = completion.owner_window_id
                refresh = completion.refresh_window_ids
            except ValueError:
                refresh = ()
            if not self._quitting:
                self._refresh_search_windows(refresh)
                self._refresh_menus()
        for warning in outcome.warnings:
            notice("warning", warning)
        if isinstance(error, ImapPaused):
            notice("information", f"Import paused for {document.display_path}: {error}")
        elif isinstance(error, IngestInterrupted):
            notice("information", f"Import suspended for {document.display_path}; use Continue in Activity to resume.")
        elif error is None:
            notice("information", f"Import completed for {document.display_path}")
        elif isinstance(error, ImapAuthenticationError):
            notice("error", str(error), imap_source_id=error.source_id)
        elif isinstance(error, ConfigurationError):
            notice("warning", str(error))
        else:
            notice(
                "error",
                f"Import failed for {document.display_path}: {type(error).__name__}: {error}",
            )

    def open_archive_dialog(self) -> bool:
        anchor = self._dialog_window()
        if anchor is None:
            return False
        api = self.active_api()
        directory = api.document.display_path.parent if api and api.document and api.document.display_path else Path.home()
        selected = (
            macos_import_picker(directory, "Open Mail Archive", "Select a .mailarchive package or an existing archive directory.", "Open", folders=True)
            if sys.platform == "darwin" else anchor.create_file_dialog(
                webview.FileDialog.OPEN if sys.platform == "win32" else webview.FileDialog.FOLDER,
                directory=str(directory), allow_multiple=False,
            )
        )
        if not selected:
            return False
        try:
            self.add_notice("information", f"Opening archive: {dialog_paths(selected)[0]}")
            self.open_document(dialog_paths(selected)[0])
            return True
        except (OSError, ValueError) as error:
            message = f"Could not open archive: {error}"
            print(f"mailsearch-gui: {message}", file=sys.stderr)
            self.add_notice("error", message)
            return False

    def open_document(self, path: Path, *, recent: bool = False) -> GuiApi:
        """Open an archive, raising its existing search window if it has one."""
        session, created = self.controller.open_document_window(path, recent=recent)
        api = self.create_search_window(session) if created else self._raise_search_window(session)
        if self._reader_window is not None:
            self._reader_window.hide()
        return api

    def _raise_search_window(self, session: SearchWindow) -> GuiApi:
        """Bring an already-open archive's search window to the front."""
        with self._lock:
            api = self._apis.get(session.window_id)
        if api is None or api.window is None:
            # The logical window has no native window yet; give it one.
            return self.create_search_window(session)
        api.window.restore()
        api.window.show()
        self.activate_window(session.window_id)
        return api

    def open_recent_document(self, path: Path) -> bool:
        try:
            self.open_document(path, recent=True)
            return True
        except (OSError, ValueError) as error:
            self.add_notice("error", f"Could not open recent archive: {error}")
            return False

    def handle_open_documents(self, paths: tuple[Path, ...]) -> list[str]:
        result = self.controller.handle_open_documents(paths)
        for session in result.windows:
            self.create_search_window(session)
        for session in result.focused:
            self._raise_search_window(session)
        for error in result.errors:
            self.add_notice("error", error)
        return result.errors

    def reopen(self) -> list[str]:
        if self._setup_api is not None and self._setup_visible:
            self.show_setup()
            return []
        api = self.active_api()
        if api is not None and api.window is not None:
            api.window.restore()
            api.window.show()
            return []
        result = self.controller.startup()
        for session in result.windows:
            if self.controller.document(session.document_id).descriptor.untitled:
                self.controller.close_window(session.window_id)
                self.show_setup()
            else:
                self.create_search_window(session)
        return result.errors

    def close_active_window(self) -> bool:
        if sys.platform == "darwin" and not import_module("Foundation").NSThread.isMainThread():
            finished, closed = Event(), Event()

            def close() -> None:
                try:
                    if self.close_active_window():
                        closed.set()
                finally:
                    finished.set()

            import_module("PyObjCTools.AppHelper").callAfter(close)
            return finished.wait(5) and closed.is_set()
        if self._setup_api is not None and self._setup_api._lock.locked():
            return False
        if self._preferences_window is not None:
            focused = import_module("AppKit").NSApplication.sharedApplication().keyWindow()
            if focused == self._preferences_window.window:
                focused.performClose_(None)
                return not focused.isVisible()
        native = webview.active_window()
        if native is None or native is self._about_window:
            return False
        with self._lock:
            search_id = self._native_search_ids.get(native.uid)
        if search_id is not None and not self._can_close_search_window(search_id):
            return False
        native.destroy()
        return True

    def open_active_ingest_window(self) -> bool:
        document = self.active_document()
        return self.open_ingest_window(document) if document is not None else False

    def export_selected_messages(self) -> bool:
        """File > Export Selected Messages…: save the active window's selection as MBOX or ZIP."""
        api = self.active_api()
        if api is None or api.window is None or api.document is None or api.document.path is None:
            return False
        window_id = api.search_window.window_id if api.search_window else None
        try:
            selected = api.window.evaluate_js("selectedDragMessagePks()") or []
            destination = api.export_messages([int(value) for value in selected])
        except (OSError, ValueError, TypeError) as error:
            self.add_notice("warning", f"Could not export messages: {error}", window_id=window_id)
            return False
        if destination is None:
            return False
        self.add_notice("information", f"Exported {len(selected):,} message{'s' if len(selected) != 1 else ''} to {destination}",
                        window_id=window_id)
        return True

    def revalidate_active_archive(self) -> bool:
        """File > Revalidate Archive: reread every message, then open an HTML report in the browser."""
        document = self.active_document()
        if document is None or document.path is None:
            return False
        archive = document.path
        label = document.display_path or archive
        note = " Manifests may differ while an import is running." if document.ingest_job is not None else ""
        self.add_notice("information", f"Revalidating {label}. The report opens in your browser when it finishes.{note}")

        def run() -> None:
            try:
                report = validate_archive(archive, should_stop=lambda: self._quitting)
                path = write_validation_report(report)
                open_export(path)
            except ValidationStopped:
                return
            except (OSError, ValueError, sqlite3.Error) as error:
                self.add_notice("error", f"Could not revalidate {label}: {error}")
                return
            severity: Literal["information", "warning"] = "warning" if report.problems else "information"
            summary = (f"{report.validated:,} of {report.messages:,} messages validated"
                       + (f"; {report.problems:,} files with problems" if report.problems else ""))
            self.add_notice(severity, f"Validation of {label} finished: {summary}. Report: {path}")

        return self._submit_task("Revalidate archive", run) is not None

    def reveal_active_archive(self) -> bool:
        """Open the saved archive folder through the platform shell."""
        document = self.active_document()
        if document is None or document.display_path is None:
            return False
        open_export(document.display_path)
        return True

    def open_default_lists(self, document: ArchiveDocument | None = None, *, personal: bool = False) -> bool:
        api = None if personal or document else self.active_api()
        document = None if personal else (document or (api.document if api else None))
        native = webview.active_window() if not personal and document is None else None
        child_id = self._native_child_ids.get(native.uid) if native else None
        if child_id:
            document = self.controller.document(child_id)
        archive = document.path if document else None
        document_id = document.descriptor.document_id if document and archive else 'personal'
        with self._lock:
            editor = self._default_lists_apis.get(document_id)
            if editor is not None:
                editor.window.restore()
                editor.window.show()
                return True
            editor = DefaultListsApi(archive, identity=document.descriptor.identity if document and archive else '',
                version=application_metadata().version, writer_activity=self.writer_activity)
            window = webview.create_window(
                f"{APPLICATION_NAME} — Default Lists" + (f" — {archive}" if archive else ""),
                self.asset_url("default-lists.html"), js_api=WindowBridge(editor, ("catalog", "load", "update")),
                width=800, height=820, min_size=(600, 560), menu=self.menu())
            if window is None:
                raise RuntimeError("pywebview failed to create a window")
            editor.window = window
            self._default_lists_apis[document_id] = editor
            self.state_changed.notify()
            if archive:
                self._native_child_ids[window.uid] = document_id
                self.controller.attach_child_window(document_id, window.uid)

            def closed(*_args: object) -> None:
                with self._lock:
                    self._default_lists_apis.pop(document_id, None)
                    self._native_child_ids.pop(window.uid, None)
                if archive:
                    self.controller.close_child_window(document_id, window.uid)
                self._refresh_menus()

            window.events.closed += closed
        self._refresh_menus()
        return True

    def open_document_options(self, document: ArchiveDocument | None = None) -> bool:
        if document is None:
            native = webview.active_window()
            child_id = self._native_child_ids.get(native.uid) if native else None
            api = self.active_api()
            document = self.controller.document(child_id) if child_id else (api.document if api else None)
        if document is None or document.path is None:
            return False
        document_id = document.descriptor.document_id
        with self._lock:
            options = self._options_apis.get(document_id)
            if options is not None:
                options.window.restore()
                options.window.show()
                return True
            options = DocumentOptionsApi(document, self)
            window = webview.create_window(
                f"{APPLICATION_NAME} — Document Options — {document.display_path}",
                self.asset_url("options.html"),
                js_api=WindowBridge(options, ("status", "update")),
                width=640, height=600, min_size=(480, 420), menu=self.menu(),
            )
            if window is None:
                raise RuntimeError("pywebview failed to create a window")
            options.window = window
            self._options_apis[document_id] = options
            self._native_child_ids[window.uid] = document_id
            self.controller.attach_child_window(document_id, window.uid)

            def closed(*_args: object) -> None:
                with self._lock:
                    self._options_apis.pop(document_id, None)
                    self._native_child_ids.pop(window.uid, None)
                self.controller.close_child_window(document_id, window.uid)
                self._refresh_menus()

            window.events.closed += closed
        self._refresh_menus()
        return True

    def open_picker(self, document: ArchiveDocument, kind: Literal["name", "institution"]) -> bool:
        if document.path is None:
            return False
        api = IdentityPickerApi(document.path, kind, self)
        window = webview.create_window(
            f"{APPLICATION_NAME} — {kind.title()} matcher — {document.display_path}",
            self.asset_url("identity.html", [("kind", kind)]),
            js_api=WindowBridge(api, ("query", "update", "search")),
            width=1100, height=750, min_size=(900, 560), menu=self.menu(),
        )
        if window is None:
            raise RuntimeError("pywebview failed to create a window")
        document_id = document.descriptor.document_id
        self._native_child_ids[window.uid] = document_id
        self.controller.attach_child_window(document_id, window.uid)

        def closed(*_args: object) -> None:
            self._native_child_ids.pop(window.uid, None)
            self.controller.close_child_window(document_id, window.uid)
            self._refresh_menus()

        window.events.closed += closed
        self._refresh_menus()
        return True

    def open_ingest_window(self, document: ArchiveDocument, status_id: str | None = None,
                           imap_source_id: str | None = None) -> bool:
        if document.path is None:
            return False
        document_id = document.descriptor.document_id
        with self._lock:
            api = self._ingest_apis.get(document_id)
            reused = api.window if api is not None else None
            if reused is None:
                api = IngestWindowApi(document.path, application=self, document=document)
                window = webview.create_window(
                    f"{APPLICATION_NAME} — Activity — {document.display_path}",
                    self.asset_url(
                        "ingests.html",
                        _ingest_window_parameters(status_id, imap_source_id),
                    ),
                    js_api=WindowBridge(api, INGEST_BRIDGE_METHODS),
                    width=1050,
                    height=700,
                    min_size=(720, 440),
                    text_select=True,
                    menu=self.menu(),
                )
                if window is None:
                    raise RuntimeError("pywebview failed to create a window")
                api.set_window(window)
                self._ingest_apis[document_id] = api
                self._native_child_ids[window.uid] = document_id
                self.controller.attach_child_window(document_id, window.uid)

                def closed(*_args: object) -> None:
                    api.close()
                    with self._lock:
                        if self._ingest_apis.get(document_id) is api:
                            self._ingest_apis.pop(document_id)
                        self._native_child_ids.pop(window.uid, None)
                    self.controller.close_child_window(document_id, window.uid)
                    self._refresh_menus()

                window.events.closed += closed
                window.events.shown += lambda *_args: set_macos_document_path(window, document.display_path)
                set_macos_document_path(window, document.display_path)
        if reused is not None:
            _raise_activity_window(reused, status_id, imap_source_id)
            return True
        self._refresh_menus()
        return True

    def _close_window(self, window_id: str) -> None:
        with self._lock:
            api = self._apis.pop(window_id, None)
            if api is not None and api.window is not None:
                self._native_search_ids.pop(api.window.uid, None)
        if api is not None:
            api.close()
        try:
            self.controller.close_window(window_id)
        except ValueError:
            pass
        self._refresh_menus()
        if sys.platform == "win32" and not self._quitting and not self._search_apis():
            self.request_quit()

    def _registered_windows(self) -> tuple[webview.Window, ...]:
        """Snapshot registries without retaining the application lock during native calls."""
        with self._lock:
            windows = [api.window for registry in (self._apis, self._ingest_apis, self._options_apis, self._default_lists_apis)
                       for api in registry.values()]
            windows.extend((self._about_window, self._reader_window, self._license_window, self._processor_graph_window))
            if self._setup_api is not None:
                windows.append(self._setup_api.window)
            # Standalone viewers and picker children are owned by webview too.
            windows.extend(window for window in tuple(webview.windows) if window not in windows)
            return tuple(window for window in windows if window is not None)

    def focus_window(self, uid: str) -> bool:
        windows = self._registered_windows()
        window = next((candidate for candidate in windows if candidate is not None and candidate.uid == uid), None)
        if window is None:
            return False
        window.restore()
        window.show()
        return True

    def menu(self) -> list[Menu]:
        return application_menu(self)

    def window_menu_items(self) -> list[MenuAction]:
        items = []
        with self._lock:
            setup_visible = self._setup_api is not None and self._setup_visible
            auxiliary = ((self._about_window if self._about_visible else None, f"About {APPLICATION_NAME}"),
                         (self._license_window, "License"), (self._processor_graph_window, "Processor graph"))
            ingests = tuple(self._ingest_apis.items())
            options = tuple(self._options_apis.values())
            editors = tuple(self._default_lists_apis.values())
            child_ids = set(self._native_child_ids)
        if setup_visible:
            items.append(MenuAction("Get started", self.show_setup))
        for window, title in auxiliary:
            if window is not None:
                items.append(MenuAction(title, lambda uid=window.uid: self.focus_window(uid)))
        for index, api in enumerate(self._search_apis(), 1):
            if api.window is None:
                continue
            document = api.document
            name = document.display_path.name if document and document.display_path else "Untitled"
            items.append(
                MenuAction(
                    f"{name} — Search {index}",
                    lambda uid=api.window.uid: self.focus_window(uid),
                )
            )
        for document_id, api in ingests:
            if api.window is None:
                continue
            document = self.controller.document(document_id)
            name = document.display_path.name if document.display_path else "Untitled"
            items.append(
                MenuAction(
                    f"{name} — Activity",
                    lambda uid=api.window.uid: self.focus_window(uid),
                )
            )
        for api in options:
            items.append(MenuAction(api.window.title, lambda uid=api.window.uid: self.focus_window(uid)))
        for editor in editors:
            items.append(MenuAction(editor.window.title, lambda uid=editor.window.uid: self.focus_window(uid)))
        listed = {window.uid for window, _title in auxiliary if window is not None}
        listed.update(api.window.uid for api in self._search_apis() if api.window is not None)
        listed.update(api.window.uid for _document_id, api in ingests if api.window is not None)
        listed.update(api.window.uid for api in options)
        listed.update(editor.window.uid for editor in editors)
        for window in self._registered_windows():
            if window.uid in child_ids and window.uid not in listed:
                items.append(MenuAction(window.title, lambda uid=window.uid: self.focus_window(uid)))
        return items

    def _can_close_search_window(self, window_id: str) -> bool:
        # Reserve closure now: native closed callbacks run later on worker threads.
        # A second Close must not transfer ownership back to a disappearing window.
        try:
            self.controller.close_window(window_id)
        except ArchiveBusyError:
            # A native Close must not wait for an application lock or busy import pool.
            shortcut = " (⌘ Q)" if sys.platform == "darwin" else ""
            self._pending_notices.put(ApplicationNotice(severity="warning", message=
                f"Cannot close window when import is running. Use Quit{shortcut} to suspend import and exit program.", window_id=window_id))
            Thread(target=self._drain_pending_notices, name="mailarchiver-notice", daemon=True).start()
            return False
        except ValueError:
            pass  # A repeated native callback may refer to an already reserved close.
        return True

    def has_active_rebuild(self) -> bool:
        # Read without the application lock: Quit runs on Cocoa's event thread and
        # must never wait. A dict's truth value is read atomically.
        return bool(self._rebuilding)

    def has_active_ingest(self) -> bool:
        # Unknown state still requires confirmation, but never a pre-watchdog wait.
        return self.controller.has_jobs("ingest", blocking=False) is not False

    def request_quit(self, *, confirm_ingest: bool = True) -> None:
        """Stop imports at message boundaries, allowing at most five seconds to exit."""
        self._request_quit(confirm_ingest=confirm_ingest, update_install=False)

    def request_update_quit(self) -> None:
        """WinSparkle requires process exit while retaining the installation guard."""
        if self.updates.status.phase == "installing" and self._updating:
            self._request_quit(confirm_ingest=False, update_install=True)

    def _request_quit(self, *, confirm_ingest: bool, update_install: bool) -> None:
        # Never wait for workers on Cocoa's event thread: they may still be
        # returning from a bridge callback that needs that same event loop.
        if self._quitting and not update_install:
            return
        # Ask before prepare_quit: it marks Quit as started, which already stops a rebuild.
        if confirm_ingest and self.has_active_rebuild():
            if sys.platform == "darwin":
                confirmed = macos_alert(QUIT_REBUILD_TITLE, QUIT_REBUILD_MESSAGE, QUIT_REBUILD_BUTTONS,
                                        body_width=IMPORT_CONFIRMATION_WIDTH) == 1
            else:
                anchor = webview.active_window() or self._about_window
                confirmed = bool(anchor and anchor.create_confirmation_dialog(QUIT_REBUILD_TITLE, QUIT_REBUILD_MESSAGE))
            if not confirmed:
                return
        elif not self.prepare_quit() and confirm_ingest and self.has_active_ingest():
            if sys.platform == "darwin":
                confirmed = macos_alert("Suspend import and quit?", QUIT_IMPORT_MESSAGE,
                    ("Cancel", "Suspend import and quit"), body_width=IMPORT_CONFIRMATION_WIDTH) == 1
            else:
                # Do not route through _dialog_window's application-lock fallback.
                anchor = webview.active_window() or self._about_window
                confirmed = bool(anchor and anchor.create_confirmation_dialog("Suspend import and quit?", QUIT_IMPORT_MESSAGE))
            if not confirmed:
                return
        deadline = time.monotonic() + QUIT_TIMEOUT_SECONDS
        done = self._quit_done = Event()
        self._quitting = True

        def exit_if_allowed(code: int = 0) -> None:
            allowed = (self.updates.status.phase == "installing" and self._updating) if update_install else self.updates.status.phase not in {"deferred", "installing"}
            if not done.is_set() and self._quitting and allowed:
                done.set()
                self._exit_process(code)

        def enforce_deadline() -> None:
            if not done.wait(max(0.0, deadline - time.monotonic())):
                exit_if_allowed(1)

        # Arm independently before any snapshot/stop lock can wait on Cocoa.
        Thread(target=enforce_deadline, name="mailarchiver-quit-deadline", daemon=True).start()
        if update_install or self.updates.status.phase not in {"deferred", "installing"}:
            Thread(target=self._show_shutdown, name="mailarchiver-shutdown-display", daemon=True).start()
        jobs = self.stop_imports_for_quit()
        with self._lock:
            workers = tuple(self._tasks)
            writers = tuple(self._writers)
            apis = tuple(self._apis.values())
        if not update_install and self.updates.status.phase in {"deferred", "installing"}:
            # Sparkle owns termination/relaunch and may still cancel installation.
            return
        self._task_executor.shutdown(wait=False, cancel_futures=True)
        if not jobs and not writers and not apis and all(worker.done() for worker in workers):
            exit_if_allowed()
            return

        cleaned, cleanup_failed = Event(), Event()

        def cleanup() -> None:
            try:
                for api in apis:
                    try:
                        api.cleanup_exports(quitting=True)
                    except BaseException:  # pylint: disable=broad-exception-caught
                        cleanup_failed.set()
            finally:
                cleaned.set()

        Thread(target=cleanup, name="mailarchiver-export-cleanup", daemon=True).start()

        def finish_quit() -> None:
            complete = True
            for finished in writers:
                complete = finished.wait(max(0.0, deadline - time.monotonic())) and complete
            for job in jobs:
                complete = job.finished.wait(max(0.0, deadline - time.monotonic())) and complete
            for worker in workers:
                try:
                    worker.result(timeout=max(0.0, deadline - time.monotonic()))
                except TimeoutError:
                    complete = False
                except BaseException:  # pylint: disable=broad-exception-caught
                    logging.getLogger(__name__).debug("Background command ended during Quit", exc_info=True)
            complete = cleaned.wait(max(0.0, deadline - time.monotonic())) and complete
            complete = complete and not cleanup_failed.is_set()
            # Do not acquire application/UI locks or enter interpreter finalization:
            # a stuck callback must not defeat the single shared quit deadline.
            exit_if_allowed(0 if complete else 1)

        Thread(target=finish_quit, name="mailarchiver-quit", daemon=True).start()

    def _show_shutdown(self) -> None:
        """Paint every loaded window without making Quit wait for a webview reply."""
        windows = tuple(window for window in webview.windows if window.events.loaded.is_set())
        if not windows:
            return
        try:
            script = (GUI_DIRECTORY / "shutdown.js").read_text(encoding="utf-8")

            def paint(window: Any) -> None:
                try:
                    # Each webview needs its own one-use loopback bootstrap URL.
                    window.run_js(f"window.mailArchiverShutdownStylesheet = {json.dumps(self.asset_url('shutdown.css'))};\n" + script)
                except Exception:  # pylint: disable=broad-exception-caught
                    logging.getLogger(__name__).debug("Shutdown overlay unavailable", exc_info=True)

            with ThreadPoolExecutor(max_workers=min(8, len(windows)), thread_name_prefix="shutdown-display") as executor:
                for _result in executor.map(paint, windows):
                    pass
        except OSError:
            logging.getLogger(__name__).debug("Shutdown overlay asset unavailable", exc_info=True)

    def prepare_quit(self) -> bool:
        """Reserve a known job-free Quit without waiting on application state."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if self.controller.has_jobs(blocking=False) is not False:
                return False
            self._quitting = True
            self.quit_requested.set()
            return True
        finally:
            self._lock.release()

    def shutdown(self) -> None:
        """Release non-document resources after the native event loop exits."""
        self.stop_imports_for_quit()
        with self._lock:
            workers = tuple(self._import_futures)
        self._task_executor.shutdown(wait=False, cancel_futures=True)
        for worker in workers:
            try:
                worker.result()
            except BaseException:  # pylint: disable=broad-exception-caught
                logging.getLogger(__name__).debug("Background import ended during shutdown", exc_info=True)
        self._reap_tasks()
        cleanup_errors: list[Exception] = []

        def release(operation: Callable[[], object]) -> None:
            try:
                operation()
            except Exception as error:  # pylint: disable=broad-exception-caught
                cleanup_errors.append(error)

        if sys.platform == "darwin" and self._menu_observer is not None:
            from Foundation import NSNotificationCenter  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
            for observer in self._menu_observer:
                release(lambda observer=observer: NSNotificationCenter.defaultCenter().removeObserver_(observer))
            self._menu_observer = None
        if self._sparkle is not None:
            release(self._sparkle.close)
        if self._preferences_window is not None:
            release(self._preferences_window.window.close)
        # Keep the OS guard until process exit once Sparkle has begun relaunch.
        if self.updates.status.phase != "installing":
            release(self.cancel_update_install)
        with self._lock:
            observers = tuple(self._status_observers.items())
        for key, observer in observers:
            release(lambda key=key, observer=observer: self._close_status_observer(key, observer))
        if self._connectivity is not None:
            release(self._connectivity.close)
        if self._lifecycle is not None:
            release(self._lifecycle.close)
            self._lifecycle = None
        if self.asset_server is not None:
            release(self.asset_server.close)
        if cleanup_errors:
            raise ExceptionGroup("Application resource shutdown failed", cleanup_errors)

    def _dialog_window(self) -> Any:
        return webview.active_window() or self._about_window or next(
            (api.window for api in self._search_apis() if api.window is not None), None
        )

    def _search_apis(self) -> tuple[GuiApi, ...]:
        with self._lock:
            return tuple(self._apis.values())

    def _refresh_search_windows(self, window_ids: tuple[str, ...]) -> None:
        with self._lock:
            apis = [self._apis[item] for item in window_ids if item in self._apis]
        for api in apis:
            api.invalidate_archive()
            if api.window is not None:
                api.window.run_js("window.archiveDidChange?.();")

    def _refresh_menus(self) -> None:
        self._retire_status_observers()
        menu = self.menu()
        windows = list(self._registered_windows())
        if sys.platform == "win32":
            for window in windows:
                if window is not None and window.uid not in self._windows_menu_hooks:
                    self._windows_menu_hooks.add(window.uid)
                    window.events.shown += lambda *_args: self._refresh_menus()
                    window.events.closed += lambda *_args, uid=window.uid: self._windows_menu_hooks.discard(uid)
        for window in windows:
            if window is not None:
                window.menu = menu
        self._refresh_macos_menu()
        if sys.platform == "win32":
            for window in windows:
                if window is not None and window.native is not None:
                    document = self.document_for_native_window(window.uid)
                    refresh_windows_menu(window, menu, document is not None, APPLICATION_VERSION)

    def _refresh_macos_menu(self) -> None:
        """Refresh pywebview's process menu and its dynamic Close enabled state."""
        if sys.platform != "darwin" or not webview.windows:
            return
        try:
            from PyObjCTools import AppHelper  # pylint: disable=import-error,import-outside-toplevel
            from webview.platforms.cocoa import BrowserView  # pylint: disable=import-error,import-outside-toplevel
            from Foundation import NSNotificationCenter  # pylint: disable=import-error,import-outside-toplevel,no-name-in-module
        except ImportError:
            return

        def refresh() -> None:
            appkit = import_module("AppKit")
            for native_window in appkit.NSApplication.sharedApplication().windows():
                set_macos_titlebar_version(native_window, APPLICATION_VERSION)
            # A launched/background app or native modal panel may have no webview key window.
            # Build the menu anyway, resolving Cocoa focus only on its main thread.
            active = webview.active_window()
            if active is None:
                session = self.controller.active_window
                api = self._apis.get(session.window_id) if session else None
                active = api.window if api is not None else self._about_window
            if active is None:
                return
            if self._menu_observer is None:
                center = NSNotificationCenter.defaultCenter()
                # Closing the last archive window must disable archive commands at once.
                self._menu_observer = tuple(center.addObserverForName_object_queue_usingBlock_(
                    name, None, None, lambda _notification: self._refresh_macos_menu())
                    for name in ("NSWindowDidBecomeKeyNotification", "NSWindowWillCloseNotification"))
            for native in BrowserView.instances.values():
                native.menu = active.menu
            instance = BrowserView.instances.get(active.uid)
            if instance is None:
                return
            menu = instance._recreate_menus(active.menu)  # pylint: disable=protected-access
            BrowserView.app.setMainMenu_(menu)
            about_item = menu.itemAtIndex_(0).submenu().itemAtIndex_(0)
            about_item.setTarget_(BrowserView.app.delegate())
            about_item.setAction_("showMailArchiverAbout:")
            self.start_updates()
            app_menu = menu.itemAtIndex_(0).submenu()
            for offset, (title, action, key) in enumerate((
                ("Preferences…", "showUpdatePreferences:", ","),
                ("Default Lists…", "showDefaultLists:", ""),
                ("Check for Program Updates", "checkForUpdates:", ""),
                ("Check for Anti-Virus Updates", "checkForAntivirusUpdates:", ""),
            ), 1):
                item = appkit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
                item.setTarget_(BrowserView.app.delegate())
                app_menu.insertItem_atIndex_(item, offset)
            setattr(BrowserView, "current_menu", active.menu)
            for index, title in enumerate(("File", "Edit", "View", "Window"), 1):
                item = next(
                    (entry for entry in menu.itemArray()
                     if entry.title() == title or (entry.submenu() and entry.submenu().title() == title)),
                    None,
                )
                if item is not None:
                    item.setTitle_(title)
                    menu.removeItem_(item)
                    menu.insertItem_atIndex_(item, index)
            file_item = menu.itemWithTitle_("File")
            if file_item is not None:
                for title, key in (("New", "n"), ("Open…", "o"), ("Close", "w")):
                    item = file_item.submenu().itemWithTitle_(title)
                    if item is not None:
                        item.setKeyEquivalent_(key)
                        item.setKeyEquivalentModifierMask_(1 << 20)
            close_item = file_item.submenu().itemWithTitle_("Close") if file_item else None
            context = self.menu_context(active, open_window=bool(instance.window.isVisible() or instance.window.isMiniaturized()))
            for heading in ("File", "Window"):
                heading_item = menu.itemWithTitle_(heading)
                if heading_item is None:
                    continue
                submenu = heading_item.submenu()
                # Explicit enabled states; Cocoa's autoenabling would re-enable every targeted item.
                submenu.setAutoenablesItems_(False)
                for entry in submenu.itemArray():
                    enabled = menu_item_enabled(str(entry.title()), context)
                    if enabled is not None:
                        entry.setEnabled_(enabled)
            if close_item is not None:
                with self._lock:
                    search_id = self._native_search_ids.get(active.uid)
                    child = active.uid in self._native_child_ids
                    setup = self._setup_api
                    editors = tuple(self._default_lists_apis.values())
                    auxiliary = (self._license_window, self._processor_graph_window)
                busy = setup is not None and setup._lock.locked()
                list_editor = any(editor.window is active for editor in editors)
                enabled = child or list_editor or active in auxiliary or (setup is not None and active is setup.window) or (
                    search_id is not None and self.controller.can_close_window(search_id)
                )
                preferences_focused = self._preferences_window is not None and (
                    appkit.NSApplication.sharedApplication().keyWindow() == self._preferences_window.window)
                close_item.setEnabled_((enabled or preferences_focused) and not busy)

        AppHelper.callAfter(refresh)


def dialog_paths(selected: str | tuple[str | Path, ...] | list[str]) -> tuple[Path, ...]:
    """Normalize native SAVE strings and OPEN/FOLDER sequences without splitting strings."""
    return tuple(Path(item) for item in ((selected,) if isinstance(selected, str) else selected))


def archive_destination(selected: str | tuple[str, ...] | list[str]) -> Path:
    """Validate a save choice before adding the archive extension."""
    destination = dialog_paths(selected)[0]
    if not destination.name:
        raise ValueError("Choose an archive name, not a filesystem root")
    if destination.suffix.casefold() != ".mailarchive":
        destination = destination.with_name(destination.name + ".mailarchive")
    return destination


def _is_archive(path: Path) -> bool:
    return path.is_dir() and (path / "archive.sqlite3").is_file() and (path / "search.sqlite3").is_file()


def _window_title(document: ArchiveDocument | Path | None, message_count: int = 0) -> str:
    if isinstance(document, ArchiveDocument):
        if document.descriptor.untitled:
            return f"Untitled — {APPLICATION_NAME}"
        path = document.display_path
    else:
        path = document
    if path is None:
        return APPLICATION_NAME
    return f"{APPLICATION_NAME} — {path} ({message_count:,} messages)"


def application_metadata() -> ApplicationMetadata:
    """Return the identity shown by the native application menu and About panel."""
    return ApplicationMetadata(
        name=APPLICATION_NAME,
        version=APPLICATION_VERSION,
        copyright="Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.",
    )


class MenuContext(BaseModel):
    """What the focused window offers to archive menu commands."""

    archive: bool = False  # Any window of an open archive (search, Activity, Document Options…).
    search: bool = False  # A search window of an open archive (selection, new sibling window).


# Commands that act on an open archive, or specifically on its search window. Everything
# else (New, Open…, Open Recent, Help, window list) works with no archive window open.
ARCHIVE_MENU_ITEMS = frozenset({"Import Mail…", "Document Options…", "Rebuild Databases…", "Revalidate Archive",
                                "Show Archive in Explorer", "Activity…"})
SEARCH_MENU_ITEMS = frozenset({"Export Selected Messages…", "New Search Window"})


def menu_item_enabled(title: str, context: MenuContext) -> bool | None:
    """Return whether an archive command is available, or None for commands that always are."""
    if title in SEARCH_MENU_ITEMS:
        return context.search
    if title in ARCHIVE_MENU_ITEMS:
        return context.archive
    return None


def application_menu(application: PyWebViewApplication) -> list[Menu]:
    """Build native actions that resolve the active window at invocation time."""
    file_items: list[Menu | MenuAction | MenuSeparator] = [
        MenuAction("New", application.new_document),
        MenuAction("Open…", application.open_archive_dialog),
    ]
    recent: list[Menu | MenuAction | MenuSeparator] = [
        MenuAction(str(path), lambda selected=path: application.open_recent_document(selected))
        for path in application.controller.preferences.recent_archives
    ]
    if recent:
        file_items.append(Menu("Open Recent", recent))
    help_items: list[Menu | MenuAction | MenuSeparator] = [
        MenuAction("What's New", application.show_whats_new),
        MenuSeparator(),
        *(MenuAction(title, lambda destination=url: open_external_url(destination))
          for title, url in HELP_LINKS),
    ]
    help_items.append(MenuAction("License", application.show_license))
    # File groups: the archive file itself; what goes in and out of it; whole-archive
    # maintenance; then Close. Application settings live with Preferences….
    file_items.append(MenuSeparator())
    file_items.extend((
        MenuAction("Import Mail…", application.import_active_document),
        MenuAction("Export Selected Messages…", application.export_selected_messages),
        MenuAction("Document Options…", application.open_document_options),
        MenuSeparator(),
        MenuAction("Rebuild Databases…", application.rebuild_active_document),
        MenuAction("Revalidate Archive", application.revalidate_active_archive),
    ))
    if sys.platform == "win32":
        file_items.append(MenuAction("Show Archive in Explorer", application.reveal_active_archive))
    file_items.extend((MenuSeparator(), MenuAction("Close", application.close_active_window)))
    if sys.platform == "win32":
        return [
            Menu("File", [*file_items, MenuSeparator(), MenuAction("Quit", application.request_quit)]),
            Menu("Window", [MenuAction("New Search Window", application.new_search_window),
                            MenuAction("Activity…", application.open_active_ingest_window),
                            *application.window_menu_items()]),
            Menu("Help", [*help_items, MenuSeparator(), MenuAction("About", application.create_about_window),
                          MenuAction("Check for Program Updates", application.updates.check),
                          MenuAction("Check for Anti-Virus Updates", application.check_antivirus_updates),
                          MenuAction("Preferences…", application.show_update_preferences),
                          MenuAction("Default Lists…", application.open_default_lists)]),
        ]
    return [
        Menu("File", file_items),
        Menu(
            "Window",
            [MenuAction("New Search Window", application.new_search_window),
             MenuAction("Activity…", application.open_active_ingest_window), *application.window_menu_items()],
        ),
        Menu("Help", help_items),
    ]


COCOA_OPEN_ARGUMENTS_DEFAULT = "NSTreatUnknownArgumentsAsOpen"


def configure_macos_application() -> None:
    """Replace the bare Python process identity before pywebview builds Cocoa menus."""
    if sys.platform != "darwin":
        return
    from AppKit import (  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
        NSApplication,
        NSImage,
    )
    from Foundation import (  # pylint: disable=import-outside-toplevel,no-name-in-module,import-error
        NSBundle,
        NSProcessInfo,
        NSUserDefaults,
    )

    # Cocoa otherwise opens the Python launcher and option values as documents.
    # This registration is process-local; Cocoa requires the string "NO" here.
    NSUserDefaults.standardUserDefaults().registerDefaults_({COCOA_OPEN_ARGUMENTS_DEFAULT: "NO"})
    metadata = application_metadata()
    bundle = NSBundle.mainBundle()
    info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
    info["CFBundleName"] = metadata.name
    info["CFBundleDisplayName"] = metadata.name
    info["CFBundleShortVersionString"] = metadata.version
    info["CFBundleVersion"] = str(release_metadata(metadata.version)[2])
    info["NSHumanReadableCopyright"] = metadata.copyright
    NSProcessInfo.processInfo().setProcessName_(metadata.name)
    icon = NSImage.alloc().initWithContentsOfFile_(str(application_icon_path()))
    if icon is None:
        icon = NSImage.imageWithSystemSymbolName_accessibilityDescription_("archivebox", metadata.name)
    if icon is not None:
        NSApplication.sharedApplication().setApplicationIconImage_(icon)
    install_file_drag()
    from .native_javascript import install_cocoa_reply_boundary  # pylint: disable=import-outside-toplevel
    install_cocoa_reply_boundary()


def install_desktop_events(application: PyWebViewApplication) -> None:
    """Install common lifecycle handling and the platform's document events."""
    if application._lifecycle is None:
        application._lifecycle = DesktopLifecycle(application._lifecycle_status_changed)
        application._lifecycle.start(sys.platform)
    if sys.platform != "darwin":
        return
    from webview.platforms.cocoa import BrowserView  # pylint: disable=import-outside-toplevel

    install_file_drag()
    from .native_javascript import install_cocoa_reply_boundary  # pylint: disable=import-outside-toplevel
    install_cocoa_reply_boundary()

    class MailArchiverDelegate(BrowserView.AppDelegate):
        def applicationShouldTerminate_(self, app):
            import AppKit  # pylint: disable=import-outside-toplevel,import-error

            if application._updating and application.reserve_update_install():
                return AppKit.NSTerminateNow
            application.request_quit()
            # Close through pywebview after workers finish, keeping Cocoa's event
            # loop alive until window destruction releases webview.start().
            return AppKit.NSTerminateCancel

        def application_openFiles_(self, sender, filenames):
            paths = tuple(Path(str(filename)) for filename in filenames)

            def open_documents():
                AppHelper = import_module("PyObjCTools.AppHelper")
                try:
                    errors = application.handle_open_documents(paths)
                    AppHelper.callAfter(sender.replyToOpenOrPrint_, 1 if errors else 0)
                except Exception as error:  # pylint: disable=broad-exception-caught
                    application.add_notice("error", f"Could not open archive: {error}")
                    AppHelper.callAfter(sender.replyToOpenOrPrint_, 1)

            application._submit_task("Open archives", open_documents)

        def showUpdatePreferences_(self, _sender):
            application.show_update_preferences()

        def showDefaultLists_(self, _sender):
            # Off Cocoa's main thread: pywebview window creation waits on it.
            def open_lists() -> None:
                application.open_default_lists()

            application._submit_task("Default lists", open_lists)

        def checkForUpdates_(self, _sender):
            application.updates.check()

        def checkForAntivirusUpdates_(self, _sender):
            application.check_antivirus_updates()

        def showMailArchiverAbout_(self, _sender):
            application._submit_task("About window", application.create_about_window)

        def applicationShouldHandleReopen_hasVisibleWindows_(self, _sender, _visible):
            if macos_option_pressed():
                application._submit_task("Setup window", application.show_setup)
            return True

    setattr(BrowserView, "AppDelegate", MailArchiverDelegate)


def macos_option_pressed() -> bool:
    """Read the launch/reopen modifier without requiring accessibility permission."""
    if sys.platform != "darwin":
        return False
    appkit = import_module("AppKit")
    return bool(appkit.NSEvent.modifierFlags() & appkit.NSEventModifierFlagOption)


def build_parser(prog: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, description="Open the Email Collection Toolkit desktop application.")
    launch = parser.add_mutually_exclusive_group()
    launch.add_argument("--archive", type=Path, help="directory containing archive.sqlite3 and search.sqlite3")
    launch.add_argument("--new", action="store_true", help="show the three-step setup without reopening the last archive")
    parser.add_argument("--workers", type=worker_argument, help="override worker preferences for this launch (maximum: twice CPUs)")
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-html-find", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-report", type=Path, help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None, *, prog: str | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if "--self-test" in arguments or "--self-test-gui" in arguments:
        from .self_test import main as test_main  # pylint: disable=import-outside-toplevel
        return test_main(arguments, prog=prog)
    args = build_parser(prog).parse_args(argv)
    if sys.platform == "win32":
        try:
            windows_webview()
        except (ImportError, OSError, RuntimeError, webview.WebViewException) as error:
            startup_error(f"The reader could not start.\n\n{error}")
            return 1
    if args.smoke_test != (args.smoke_report is not None):
        raise SystemExit("--smoke-test and --smoke-report must be used together")
    if args.smoke_html_find and not args.smoke_test:
        raise SystemExit("--smoke-html-find requires --smoke-test")
    smoke = NativeSmokeController(args.smoke_report) if args.smoke_report else None
    if smoke:
        smoke.start_watchdog()
        smoke.mark("configuring-application")
    new_setup = args.new or (not smoke and macos_option_pressed())
    configure_macos_application()
    if smoke:
        smoke.mark("application-configured")
    archive_value = os.environ.get("MAIL_ARCHIVE_DIR")
    archive = args.archive or (Path(archive_value) if archive_value else None)
    asset_server = LoopbackAssetServer(GUI_DIRECTORY)
    application: PyWebViewApplication | None = None
    if smoke:
        if archive is None or not _is_archive(archive):
            raise SystemExit("mailsearch-gui: a valid --archive is required for a smoke test")
        api = GuiApi(archive)
        bridge = NativeSmokeApi(api, smoke)
        initial_status = api.status()
        parameters = [("native-smoke", "1")]
        if args.smoke_html_find:
            parameters.append(("native-html-find-smoke", "1"))
        window = webview.create_window(
            _window_title(archive, int(initial_status["message_count"])),
            asset_server.url("index.html", parameters),
            js_api=bridge,
            width=1400,
            height=900,
            min_size=(900, 560),
            hidden=not args.smoke_html_find,
            text_select=True,
            draggable=True,
        )
        if window is None:
            raise RuntimeError("pywebview failed to create a window")
        api.set_window(window)
        window.events.closed += api.close
        smoke.bind_window(window)
        window.events.loaded += lambda *_args: smoke.page_loaded()
    else:
        controller = ApplicationController()
        application = PyWebViewApplication(controller, asset_server, workers_override=args.workers)
        install_desktop_events(application)
        startup = controller.startup((archive,) if archive is not None else (), new=new_setup)
        prompt_for_archive = any(
            controller.document(session.document_id).descriptor.untitled
            for session in startup.windows
        )
        for error in startup.errors:
            print(f"mailsearch-gui: {error}", file=sys.stderr)
            application.add_notice("error", error)
        # Windows exits with its last native window; only macOS has Dock reopening.
        if sys.platform != "win32":
            application.create_about_window(hidden=True)
        if prompt_for_archive:
            application.show_setup()
            from .list_catalog import OWNERS
            if not OWNERS.template().include:
                application.open_default_lists(personal=True)
        for session in startup.windows:
            if controller.document(session.document_id).descriptor.untitled:
                controller.close_window(session.window_id)
            else:
                application.create_search_window(session)
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    if smoke:
        smoke.mark("event-loop-starting")
    previous_sigint = signal.getsignal(signal.SIGINT)
    if application is not None:
        def interrupt_gui(_signum: int, _frame: object) -> None:
            assert application is not None
            print("**Interrupted. Shutting down…**", file=sys.stderr, flush=True)
            application.request_quit(confirm_ingest=False)
        signal.signal(signal.SIGINT, interrupt_gui)
    try:
        if application is not None and sys.platform == "win32":
            application.start_updates()
        webview.start(
            gui="edgechromium" if sys.platform == "win32" else None,
            http_server=False,
            private_mode=True,
            menu=application.menu() if application is not None else [],
        )
    finally:
        signal.signal(signal.SIGINT, previous_sigint)
        if application is not None:
            application.shutdown()
        else:
            asset_server.close()
    if smoke:
        report = smoke.event_loop_returned()
        print("GUI bridge smoke test passed" if report.passed else f"GUI bridge smoke test failed: {report.error}")
        return 0 if report.passed else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
