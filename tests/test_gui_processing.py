# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
"""Desktop processor requirements: real resume, durable edits, leases, and child provenance."""
from __future__ import annotations

import sqlite3
from email.header import Header
import os
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from threading import Thread, Barrier, Event
from time import monotonic
from datetime import UTC, datetime, timedelta

from types import SimpleNamespace
from typing import Any, Literal

import pytest
from pydantic import BaseModel, Field
from webview import Window

from mailarchiver.file_events import wait_for_path_state
from mailarchiver.__main__ import IngestRequest, run_ingest
from mailarchiver.application import ApplicationController, ApplicationPreferencesStore, IngestCompletion
from mailarchiver.document_options import DocumentOptions
from mailarchiver.gui_app import GuiApi, GuiIngestHistory, GuiIngestOverview, IdentityPickerApi, IngestWindowApi, PyWebViewApplication
from mailarchiver.gui_processing import PickerPage, PickerSearch, abort_processing, plugin_inventory, registered_processors, resume_request, unfinished_work
from mailarchiver.ingest_status import IngestCounts, IngestStatusFile, read_ingest_history
from mailarchiver.archive_config import load_archive_config, save_archive_config
from mailarchiver.imap_models import ImapAccount
from mailarchiver.gui_service import describe_message, search_page
from mailarchiver.owner_rules import OwnerRules
from mailarchiver.owned_command import run_owned_command
from mailarchiver.rebuild import RebuildProgress, RebuildResult, rebuild_archive
from mailarchiver.standalone_verify import verify_archive
from mailarchiver.writer_lock import ArchiveBusyError, WriterLease
from tests.test_cli_processing import HEADER, cli
from tests.test_processing import plugin
from tests.deadlines import fail_after

CHILD = (b"From: Child <child@sub.example.ac.uk>\r\nTo: owner@example.test\r\n"
         b"Message-ID: <gui-child@example.test>\r\nDate: Wed, 03 Jan 2024 12:00:00 +0000\r\n"
         b"Subject: GUI child\r\n\r\nchildtoken\r\n")
RAW = HEADER + (b'Content-Type: multipart/mixed; boundary="mix"\r\n\r\n'
    b'--mix\r\nContent-Type: text/plain\r\n\r\nparenttoken\r\n-- \r\nsignature@dept.example.ac.uk\r\nsender@lab.example.ac.uk\r\nsignature@dept.example.ac.uk\r\n'
    b'--mix\r\nContent-Type: message/rfc822\r\nContent-Disposition: attachment; filename="child.eml"\r\n\r\n'
    + CHILD + b'\r\n--mix--\r\n')
# Covers fixture import, the whole rebuild and teardown in a child process; scaled for slow hosts.
REBUILD_TEST_TIMEOUT = fail_after(30)


def build_deferred_archive(root: Path) -> Path:
    source = root / "input.eml"
    source.write_bytes(RAW)
    archive = root / "archive"
    run_ingest(IngestRequest(archive=archive, roots=[str(source)], scan_policy="not-scanned",
                            owner_rules=OwnerRules(include=["owner@example.test"]), continue_content=False), terminal=False)
    return archive


def open_headless(archive: Path, preferences: Path, *, exit_process: Callable[[int], object] = os._exit,
                  workers_override: int | None = None) -> tuple[PyWebViewApplication, GuiApi]:
    controller = ApplicationController(ApplicationPreferencesStore(preferences))
    app = PyWebViewApplication(controller, exit_process=exit_process, workers_override=workers_override)
    document = controller.open_document(archive)
    session = controller.new_search_window(document)
    return app, GuiApi(archive, application=app, document=document, search_window=session)


def wait_for_import(api: GuiApi) -> None:
    assert api.document is not None
    job = api.document.ingest_job
    if job is not None:
        assert job.finished.wait(fail_after(30)), "GUI background processing did not finish"
    # A quick successful job may already have released its document reservation.
    # Callers still assert durable completion, output and application notices.


class RebuildCheckpoint:
    """Observe real progress; optionally hold the first checkpoint until the test releases it."""

    def __init__(self, *, hold: bool = False) -> None:
        self.entered, self.release = Event(), Event()
        self.progress: list[RebuildProgress] = []
        if not hold:
            self.release.set()

    def __call__(self, archive: Path, *, workers: int, observer: Callable[[RebuildProgress], None],
                 should_stop: Callable[[], bool], application_version: str) -> RebuildResult:
        def observe(progress: RebuildProgress) -> None:
            self.progress.append(progress.model_copy())
            observer(progress)
            self.entered.set()
            assert self.release.wait(fail_after(30)), "test did not release the rebuild checkpoint"

        return rebuild_archive(archive, workers=workers, observer=observe, should_stop=should_stop,
                               application_version=application_version)


def run_rebuild_probe(case: Literal["progress", "cancel"], root: Path) -> None:
    """Contain the entire real rebuild, including a potentially wedged thread's cleanup."""
    try:
        result = run_owned_command([sys.executable, "-m", "tests.rebuild_probe", case, str(root)],
                                   timeout=REBUILD_TEST_TIMEOUT)
    except RuntimeError as error:
        trace = root / "rebuild-timeout.txt"
        details = trace.read_text(encoding="utf-8") if trace.exists() else "Probe did not initialize."
        raise AssertionError(f"Rebuild probe failed: {error}\n{details}") from error
    assert result.returncode == 0, result.stdout + result.stderr


def test_revalidate_menu_writes_report_and_opens_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """DESKTOP: File > Revalidate Archive validates in the background and opens its HTML report."""
    import mailarchiver.gui_app as gui_app
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    opened: list[Path] = []
    done = Event()

    def fake_open(path: Path) -> None:
        # Platform "open" boundary only; validation and the report are real.
        opened.append(path)
        done.set()

    monkeypatch.setattr(gui_app, "open_export", fake_open)
    try:
        assert app.revalidate_active_archive()
        assert done.wait(fail_after(30)), "the validation report was not opened"
        assert opened[0].suffix == ".html" and opened[0].is_file()
        assert "Archive validation report" in opened[0].read_text(encoding="utf-8")
        assert any("Validation of" in notice.message for notice in app.window_notices(None))
    finally:
        api.close()
        app.shutdown()


def test_rebuild_databases_swaps_databases_with_byte_progress(tmp_path: Path) -> None:
    """SEARCH: File > Rebuild Databases rebuilds catalog and index into new files, keeps .old, shows bytes."""
    run_rebuild_probe("progress", tmp_path)


def rebuild_progress_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the actual progress/publication assertions under the outer process deadline."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    assert api.document is not None
    before = {name: (archive / name).stat().st_ino for name in ("archive.sqlite3", "search.sqlite3")}
    checkpoint = RebuildCheckpoint(hold=True)
    monkeypatch.setattr("mailarchiver.gui_app.rebuild_archive", checkpoint)
    # The confirmation dialog is native UI; the background work after it is real.
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        worker = pool.submit(app._rebuild_archive, api, api.document, archive)
        assert checkpoint.entered.wait(fail_after(30)), "rebuild did not publish byte progress"
        status = GuiIngestOverview.model_validate(api.ingest_overview()).rebuild
        assert status is not None and isinstance(status.total_bytes, int)
        checkpoint.release.set()
        worker.result(timeout=fail_after(30))
        wait_for_import(api)
        assert any("Rebuilt the databases" in notice.message for notice in app.window_notices(None)), \
            [notice.message for notice in app.window_notices(None)]
        assert api.ingest_overview()["rebuild"] is None
        for name, inode in before.items():
            assert (archive / f"{name}.old").stat().st_ino == inode
            assert (archive / name).stat().st_ino != inode
        assert not list(archive.glob("*.sqlite3.new.*"))
        assert checkpoint.progress and all(isinstance(item.total_bytes, int) for item in checkpoint.progress)
    finally:
        checkpoint.release.set()
        pool.shutdown(wait=True, cancel_futures=True)
        api.close()
        app.shutdown()


def test_activity_suspend_and_continue_control_a_rebuild(tmp_path: Path) -> None:
    """DESKTOP: Activity's Suspend stops a running rebuild (databases unchanged); Continue starts it again."""
    run_rebuild_probe("cancel", tmp_path)


def rebuild_cancellation_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the real cancellation/restart assertions with owned process containment."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    assert api.document is not None
    activity = IngestWindowApi(archive, application=app, document=api.document)
    before = (archive / "archive.sqlite3").read_bytes()
    checkpoint = RebuildCheckpoint(hold=True)
    monkeypatch.setattr("mailarchiver.gui_app.rebuild_archive", checkpoint)
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        worker = pool.submit(app._rebuild_archive, api, api.document, archive)
        assert checkpoint.entered.wait(fail_after(30)), "rebuild did not reach its first progress checkpoint"
        running = GuiIngestHistory.model_validate(activity.history())
        assert running.active and running.stop_label == "Cancel"  # A rebuild cannot resume part-way.
        assert activity.suspend_import()
        checkpoint.release.set()
        worker.result(timeout=fail_after(30))
        assert not app.rebuild_running(api.document)
        assert (archive / "archive.sqlite3").read_bytes() == before
        stopped = GuiIngestHistory.model_validate(activity.history())
        assert stopped.statuses[0].activity_kind == "rebuild" and stopped.statuses[0].state == "interrupted"
        assert stopped.can_resume and not stopped.active
        assert stopped.stop_label == "Suspend"

        assert activity.resume_import()
        with app._lock:
            rebuild, = (future for future, task in app._tasks.items() if task.name == "Rebuild databases")
        rebuild.result(timeout=fail_after(30))  # The command queues processor replay after publishing database completion.
        wait_for_import(api)
        history = GuiIngestHistory.model_validate(activity.history())
        assert not history.active and history.statuses[0].state == "completed"
        assert (archive / "archive.sqlite3.old").read_bytes() == before
        assert not history.can_resume
    finally:
        checkpoint.release.set()
        pool.shutdown(wait=True, cancel_futures=True)
        api.close()
        app.shutdown()


@pytest.mark.parametrize("confirm", [False, True])
def test_quit_during_rebuild_warns_that_it_aborts_the_rebuild(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              confirm: bool) -> None:
    """DESKTOP: Quit during a rebuild asks first, saying the rebuild will be aborted; declining keeps it running."""
    import mailarchiver.gui_app as gui_app
    archive = build_deferred_archive(tmp_path)
    exited = Event()
    app, api = open_headless(archive, tmp_path / "preferences.json", exit_process=lambda _code: exited.set())
    assert api.document is not None
    before = (archive / "archive.sqlite3").read_bytes()
    asked: list[tuple[str, str, tuple[str, ...]]] = []

    def alert(title: str, message: str, buttons: tuple[str, ...], **_options: object) -> int:
        asked.append((title, message, buttons))
        return 1 if confirm else 0

    monkeypatch.setattr(gui_app, "macos_alert", alert)
    anchor = SimpleNamespace(create_confirmation_dialog=lambda title, message: asked.append((title, message, ())) or confirm)
    app._about_window = anchor  # pylint: disable=protected-access
    monkeypatch.setattr(gui_app.webview, "active_window", lambda: None)
    hold, release = Event(), Event()
    real_rebuild = gui_app.rebuild_archive

    def held_rebuild(archive: Path, **options: Any) -> Any:
        hold.set()
        assert release.wait(fail_after(30)), "test did not release the rebuild"
        return real_rebuild(archive, **options)

    monkeypatch.setattr(gui_app, "rebuild_archive", held_rebuild)
    worker = Thread(target=app._rebuild_archive, args=(api, api.document, archive))  # pylint: disable=protected-access
    try:
        worker.start()
        assert hold.wait(fail_after(30)) and app.has_active_rebuild()
        app.request_quit()
        (title, message, buttons), = asked
        assert title == "Abort rebuild and quit?" and "aborts the database rebuild" in message
        assert buttons in ((), ("Keep Rebuilding", "Abort Rebuild and Quit"))
        assert app._quitting is confirm  # pylint: disable=protected-access
    finally:
        if not confirm:
            app.suspend_import(api.document)
        release.set()
        worker.join(fail_after(60))
        api.close()
        app.shutdown()
    assert not worker.is_alive()
    assert (archive / "archive.sqlite3").read_bytes() == before  # Aborted or cancelled: databases unchanged.
    assert not list(archive.glob("*.sqlite3.new.*"))


def test_sources_tab_checkbox_and_imap_config_use_the_writer_lease(tmp_path: Path) -> None:
    """DESKTOP: Sources edits persist through the bridge; a changed IMAP endpoint needs a password."""
    from mailarchiver.imap_models import ImapAccount  # pylint: disable=import-outside-toplevel
    archive = build_deferred_archive(tmp_path)
    account = ImapAccount(server="imap.example.test", username="owner@example.test")
    config = load_archive_config(archive)
    config.imap_sources = [account]
    save_archive_config(archive, config)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    try:
        rows = {row["id"]: row for row in api.sources()}
        assert rows[account.id]["kind"] == "imap" and rows[account.id]["enabled"]
        assert api.set_source_enabled(account.id, False)
        assert not {row["id"]: row for row in api.sources()}[account.id]["enabled"]
        with pytest.raises(ValueError, match="Enter the password"):
            api.save_imap_source(account.id, "mail.example.test", 993, "owner@example.test", "implicit", "")
        assert api.save_imap_source(account.id, "imap.example.test", 993, "renamed@example.test", "implicit", "")
        saved = load_archive_config(archive).imap_sources[0]
        assert (saved.id, saved.username, saved.server, saved.enabled) == (
            account.id, "renamed@example.test", "imap.example.test", False)
        with pytest.raises(ValueError, match="TLS"):
            api.save_imap_source(account.id, "imap.example.test", 993, "x", "plaintext", "")
    finally:
        api.close()
        app.shutdown()


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_opening_an_open_archive_raises_its_native_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str,
) -> None:
    """DESKTOP: File Open, Open Recent and Finder opens raise the archive's window rather than adding a copy."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")

    class NativeWindow(Window):
        # Keep SDK state/events real; observe only the OS-backed restore/show boundary.
        def __init__(self) -> None:
            super().__init__("open-archive-fixture", "Archive fixture", url=None)
            self.raised = 0

        def restore(self) -> None:
            pass

        def show(self) -> None:
            self.raised += 1

    native = NativeWindow()
    assert api.search_window is not None
    api.window = native
    app._apis[api.search_window.window_id] = api
    monkeypatch.setattr(app, "create_search_window",
                        lambda *_args, **_kwargs: pytest.fail("an open archive must not get a second window"))
    try:
        with monkeypatch.context() as platform_boundary:
            platform_boundary.setattr(sys, "platform", platform)
            assert app.open_document(archive) is api
            assert app.open_recent_document(archive)
            assert app.handle_open_documents((archive,)) == []
            assert native.raised == 3
            assert api.document is not None and api.document.window_ids == (api.search_window.window_id,)
            assert len(native.events.shown) == len(native.events.closed) == int(platform == "win32")
    finally:
        app._apis.clear()
        api.window = None
        api.close()
        app.shutdown()


def test_status_line_click_raises_activity_window_even_when_its_page_is_slow(tmp_path: Path) -> None:
    """DESKTOP: clicking the activity bar raises an open Activity window before selecting its run."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    blocked, release = Event(), Event()

    class ActivityWindow:
        # Native-window protocol boundary only: run_js blocks like WebKit awaiting a busy page.
        uid = "activity-fixture"
        raised = 0
        raised_before_script = -1

        def restore(self) -> None:
            pass

        def show(self) -> None:
            self.raised += 1

        def run_js(self, script: str) -> None:
            assert "selectIngest" in script
            self.raised_before_script = self.raised
            blocked.set()
            release.wait(fail_after(10))

    native = ActivityWindow()
    assert api.document is not None
    activity = IngestWindowApi(archive, application=app, document=api.document)
    activity.set_window(native)
    app._ingest_apis[api.document.descriptor.document_id] = activity
    try:
        assert app.open_ingest_window(api.document, "some-status")
        assert blocked.wait(fail_after(5)), "the selection was not delivered"
        assert native.raised == native.raised_before_script == 1
    finally:
        release.set()
        app._ingest_apis.clear()
        activity.close()
        api.close()
        app.shutdown()


@pytest.mark.parametrize("child", [False, True])
def test_status_observers_follow_document_and_child_ownership(tmp_path: Path, child: bool) -> None:
    """DESKTOP: real watches survive a child owner and are joined before repeated reopen accumulates resources."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    try:
        for _ in range(2):
            document = app.controller.open_document(archive)
            session = app.controller.new_search_window(document)
            app._watch_status(document)
            observer = app._status_observers[document.descriptor.document_id]
            if api.search_window is not None:
                app.controller.close_window(api.search_window.window_id)
                api.search_window = None
            if child:
                app.controller.attach_child_window(document.descriptor.document_id, "fixture-child")
            app.controller.close_window(session.window_id)
            app._refresh_menus()
            if child:
                assert observer.thread.is_alive()
                app.controller.close_child_window(document.descriptor.document_id, "fixture-child")
                app._refresh_menus()
            assert not observer.thread.is_alive() and not app._status_observers
    finally:
        api.close()
        app.shutdown()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows uses the reader welcome window instead of Setup")
def test_reused_setup_retires_observer_without_holding_its_callback_lock(tmp_path: Path) -> None:
    """DESKTOP: real observer callbacks can finish while reused Setup retires their released document."""
    from mailarchiver.gui_app import SetupApi
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    entered, release, completed = Event(), Event(), Event()

    class SetupWindow:
        # Native-window protocol boundary only; real controller, locks and kernel watches remain in use.
        uid = "setup-observer-fixture"

        def restore(self) -> None:
            release.set()

        def show(self) -> None:
            pass

        def run_js(self, _script: str) -> None:
            pass

    pane = SetupApi(app)
    pane.window = SetupWindow()
    app._setup_api = pane
    assert api.document is not None and api.search_window is not None

    def changed() -> None:
        entered.set()
        assert release.wait(fail_after(5)), "Observer fixture was not released"
        app._status_changed()  # Acquires the actual application registry lock.
        completed.set()

    app._watch_status(api.document)
    observer = app._status_observers[api.document.descriptor.document_id]
    observer.changed = changed
    try:
        (archive / "status" / "observer-ready").write_bytes(b"ready")
        assert entered.wait(fail_after(5)), "Actual filesystem notification did not enter the callback"
        app.controller.close_window(api.search_window.window_id)
        app.show_setup()
        assert completed.is_set() and not observer.thread.is_alive()
        assert not app._status_observers
    finally:
        release.set()
        app._setup_api = None
        api.close()
        app.shutdown()


def test_failed_observer_retirement_keeps_ownership_for_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """DESKTOP: an actual join deadline cannot discard the only owner of still-open native watches."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    assert api.document is not None and api.search_window is not None
    entered, release = Event(), Event()

    def changed() -> None:
        entered.set()
        assert release.wait(fail_after(5)), "Blocked observer fixture was not released"

    app._watch_status(api.document)
    key = api.document.descriptor.document_id
    observer = app._status_observers[key]
    observer.changed = changed
    join = observer.thread.join
    try:
        (archive / "status" / "observer-ready").write_bytes(b"ready")
        assert entered.wait(fail_after(5))
        app.controller.close_window(api.search_window.window_id)
        # Force only the failing join budget to zero; the native thread stays genuinely blocked.
        with monkeypatch.context() as deadline:
            deadline.setattr(observer.thread, "join", lambda timeout=None: join(timeout=0))
            with pytest.raises(TimeoutError, match="observer did not stop"):
                app._retire_status_observers()
        assert app._status_observers[key] is observer and not observer.changes._closed
        release.set()
        app._retire_status_observers()
        assert not observer.thread.is_alive() and observer.changes._closed
        assert not app._status_observers
    finally:
        release.set()
        api.close()
        app.shutdown()


def test_busy_close_publishes_warning_without_status_read_or_command_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DESKTOP: native Close remains nonblocking and its queued explanation has an independent wakeup."""
    from mailarchiver.application import IngestJob
    app, api = open_headless(build_deferred_archive(tmp_path), tmp_path / "preferences.json")
    assert api.document is not None and api.document.path is not None and api.search_window is not None
    for future in tuple(app._tasks):
        future.result(timeout=fail_after(5))
    occupied, release, published = Barrier(9), Event(), Event()

    def hold() -> None:
        occupied.wait(timeout=fail_after(10))
        assert release.wait(fail_after(10)), "Busy command fixture was not released"

    commands = [app._submit_task("quiet command", hold) for _ in range(8)]
    occupied.wait(timeout=fail_after(10))
    original = app._status_changed

    def delivered() -> None:
        original()
        published.set()

    monkeypatch.setattr(app, "_status_changed", delivered)  # Acknowledge the real delivery boundary, without replacing state.
    job = IngestJob(operation_id="quiet-import", owner_window_id=api.search_window.window_id)
    lease = WriterLease.acquire(api.document.path, api.document.descriptor.identity, "test", job.operation_id, "fixture")
    app.controller.begin_ingest(api.document.descriptor.document_id, job, lease)
    try:
        with app._lock:
            assert not app._can_close_search_window(api.search_window.window_id)
            assert not published.is_set(), "Native Close waited for the application lock"
        assert published.wait(fail_after(5)), "Close warning required unrelated progress or a status read"
        with app._lock:
            assert len(app._notices) == 1 and app._notices[0].window_id == api.search_window.window_id
            assert "Cannot close window" in app._notices[0].message
    finally:
        release.set()
        for command in commands:
            assert command is not None
            command.result(timeout=fail_after(5))
        app.controller.finish_ingest(api.document.descriptor.document_id, job.operation_id, published=False)
        api.close()
        app.shutdown()


@pytest.mark.parametrize("transfer_owner", ["none", "queued", "finishing"])
@pytest.mark.parametrize("refresh_failure", [False, True])
def test_import_failure_stays_in_owning_window(tmp_path: Path, transfer_owner: str,
                                            refresh_failure: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """DESKTOP: real import failures stay with their owner, including same-archive ownership transfer."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    archive = build_deferred_archive(first)
    other_archive = build_deferred_archive(second)
    app, owner = open_headless(archive, tmp_path / "preferences.json")
    assert owner.document is not None and owner.search_window is not None
    sibling = GuiApi(archive, application=app, document=owner.document,
                     search_window=app.controller.new_search_window(owner.document))
    other_document = app.controller.open_document(other_archive)
    other = GuiApi(other_archive, application=app, document=other_document,
                   search_window=app.controller.new_search_window(other_document))
    # Genuine corruption remains an error; editor backups have a separate nonfatal regression.
    damaged = archive / "bagit.txt"
    damaged.write_bytes(b"synthetic damaged declaration\n")
    occupied, release = Barrier(9), Event()
    finishing, finish_release = Event(), Event()
    original_finish = app.controller.finish_ingest

    def gated_finish(document_id: str, operation_id: str, *, published: bool) -> IngestCompletion:
        # Pause only this concurrency boundary; the real finalizer still owns the lock, lease and result.
        finishing.set()
        assert finish_release.wait(fail_after(10))
        return original_finish(document_id, operation_id, published=published)

    def fail_native_refresh(_window_ids: tuple[str, ...]) -> None:
        # Simulate only a native refresh failure after the real finalizer released the import lease.
        raise RuntimeError("native refresh fixture")

    def block() -> None:
        occupied.wait(timeout=fail_after(5))
        assert release.wait(fail_after(30))

    # Only the native injection boundary is recorded; import, files, futures and controller remain real.
    class NoticeWindow(BaseModel):
        scripts: list[str] = Field(default_factory=list)

        def run_js(self, script: str) -> None:
            self.scripts.append(script)

    try:
        if transfer_owner == "finishing":
            monkeypatch.setattr(app.controller, "finish_ingest", gated_finish)
        if refresh_failure:
            monkeypatch.setattr(app, "_refresh_search_windows", fail_native_refresh)
        for _ in range(8):
            assert app._submit_task("notice fixture", block) is not None
        occupied.wait(timeout=fail_after(5))
        assert app.start_import(owner, [first / "input.eml"], scan_policy="not-scanned",
                                owner_rules=OwnerRules(include=["owner@example.test"]))
        job = owner.document.ingest_job
        assert job is not None
        futures = tuple(app._import_futures)
        assert len(futures) == 1
        if transfer_owner == "queued":
            app.controller.close_window(owner.search_window.window_id)
        release.set()
        if transfer_owner == "finishing":
            assert finishing.wait(fail_after(10))
            app.controller.close_window(owner.search_window.window_id)
            finish_release.set()
        assert job.finished.wait(fail_after(30))
        for future in futures:
            if refresh_failure:
                with pytest.raises(RuntimeError, match="native refresh fixture"):
                    future.result(timeout=fail_after(10))
            else:
                future.result(timeout=fail_after(10))
        target = owner if transfer_owner == "none" else sibling
        assert target.search_window is not None
        failures = [notice for notice in app.notices() if notice.severity == "error"]
        assert len(failures) == 1
        failure = failures[0]
        expected = "native refresh fixture" if refresh_failure else "unsupported BagIt declaration"
        assert expected in failure.message
        assert failure.window_id == target.search_window.window_id
        for api in (owner, sibling, other):
            errors = [notice for notice in api.status()["notices"] if notice["severity"] == "error"]
            assert bool(errors) == (api is target)
        assert damaged.read_bytes() == b"synthetic damaged declaration\n"

        # Exercise immediate delivery independently of later status polling, including dedup scope.
        windows = []
        for api in (owner, sibling, other):
            assert api.search_window is not None
            window = NoticeWindow()
            windows.append(window)
            api.set_window(window)
            app._apis[api.search_window.window_id] = api
        for api in (owner, sibling):
            assert api.search_window is not None
            app.add_notice("error", "Identical import error", window_id=api.search_window.window_id)
        assert [sum(script.startswith("window.mailArchiverNotice?.(") for script in window.scripts) for window in windows] == [1, 1, 0]
        assert all("Identical import error" not in script for script in windows[2].scripts)
        assert sibling.search_window is not None
        app.add_notice("error", "Identical import error", window_id=sibling.search_window.window_id)
        assert [sum(script.startswith("window.mailArchiverNotice?.(") for script in window.scripts) for window in windows] == [1, 2, 0]
        assert len([notice for notice in app.notices() if notice.message == "Identical import error"]) == 3
        app.add_notice("warning", "Application-wide warning")
        assert [sum(script.startswith("window.mailArchiverNotice?.(") for script in window.scripts) for window in windows] == [2, 3, 1]
        assert all(any(notice["message"] == "Application-wide warning" for notice in api.status()["notices"])
                   for api in (owner, sibling, other))
        # An untitled/non-owning viewer must not inherit either scoped error on startup.
        untitled = GuiApi(None, application=app)
        try:
            assert [notice["message"] for notice in untitled.status()["notices"]] == ["Application-wide warning"]
        finally:
            untitled.close()
    finally:
        release.set()
        finish_release.set()
        app._apis.clear()
        for api in (owner, sibling, other):
            api.close()
        app.shutdown()


def test_background_failure_retains_window_scope(tmp_path: Path) -> None:
    """DESKTOP: reaping a scoped command failure must not turn it into a global warning."""
    app, api = open_headless(build_deferred_archive(tmp_path), tmp_path / "preferences.json")
    assert api.search_window is not None

    def fail() -> None:
        raise ValueError("scoped command fixture")

    try:
        future = app._submit_task("Scoped command", fail, window_id=api.search_window.window_id)
        assert future is not None
        with pytest.raises(ValueError, match="scoped command fixture"):
            future.result(timeout=fail_after(5))
        assert any(notice["severity"] == "error" for notice in api.status()["notices"])
        assert not app.window_notices(None)
    finally:
        api.close()
        app.shutdown()


def test_gui_resumes_cli_content_and_displays_attached_provenance(tmp_path: Path) -> None:
    """GUI and CLI share durable queues and policy; content-only resume needs no input source."""
    archive = build_deferred_archive(tmp_path)
    work = unfinished_work(archive)
    assert work.content and not work.ingest and not work.source_roots
    (tmp_path / "input.eml").unlink()
    request = resume_request(archive, False, True)
    assert request.roots == [] and request.owner_rules and request.scan_policy == "not-scanned"
    app, api = open_headless(archive, tmp_path / "preferences.json")
    try:
        assert api.resume_processing(False, True)
        wait_for_import(api)
        assert not unfinished_work(archive).incomplete
        assert not any(notice.severity == "error" for notice in app.notices()), app.notices()
        child = search_page(archive, "subject:GUI").results[0]
        assert child.attached_message
        view = describe_message(archive, child.message_pk)
        assert len(view.attached_origins) == 1
        parent = view.attached_origins[0]
        assert parent.part_path == (2,) and parent.parent_message_pk is not None
        assert describe_message(archive, parent.parent_message_pk).subject == "Parent"
        with sqlite3.connect(archive / "processing.sqlite3") as database:
            assert database.execute("SELECT count(*) FROM invocations WHERE kind='clamav'").fetchone() == (1,)
        assert not verify_archive(archive)
    finally:
        api.close()


@pytest.mark.parametrize("ingest", [False, True])
def test_rootless_replay_resume_retains_processing_overrides_and_source_settings(tmp_path: Path, ingest: bool) -> None:
    """Curator replay keeps source acquisition settings and resumes its selected plugins/config."""
    archive = build_deferred_archive(tmp_path)
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        source_request = database.execute("SELECT value FROM processing_settings WHERE name='request'").fetchone()[0]
    custom = tmp_path / "custom"
    plugin(custom, "sentinel", '(item.archive.path / "custom-ran").write_text(str(item.get_my_config()["marker"]))\nreturn ProcessingResult()',
           subscribes="text/plain")
    manifest = custom / "processors/sentinel/plugin.toml"
    manifest.write_text(manifest.read_text().replace('pipeline="ingest"', 'pipeline="content"'))
    installation = tmp_path / "installation.yaml"
    installation.write_text("plugins:\n  sentinel:\n    marker: retained-override\n")
    cli(archive, "process", "--reprocess", "--phase", "content", "--max-jobs", "1",
        "--plugin-dir", str(custom), "--installation-config", str(installation))
    assert not (archive / "custom-ran").exists()
    request = resume_request(archive, ingest, True)
    assert request.plugin_dir == [custom] and request.installation_config == installation
    assert not request.reprocess and not request.roots
    assert "sentinel" in {item.kind for item in registered_processors(archive)}
    run_ingest(request, terminal=False)
    assert (archive / "custom-ran").read_text() == "retained-override"
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        assert database.execute("SELECT value FROM processing_settings WHERE name='request'").fetchone()[0] == source_request
    assert not unfinished_work(archive).incomplete
    assert not verify_archive(archive)


def test_source_resume_after_replay_uses_saved_acquisition_plugins(tmp_path: Path) -> None:
    """Curator processing overrides must not break continuation of an earlier source import."""
    acquisition = tmp_path / "acquisition"
    provider = acquisition / "sources/custom-local"
    provider.mkdir(parents=True)
    (provider / "plugin.toml").write_text('''api_version=1
plugin_type="source"
kind="custom-local"
name="Synthetic URI source"
implementation_version="1"
priority=1
entrypoint="source:Source"
''')
    (provider / "source.py").write_text('''# Synthetic source proving acquisition configuration survives replay.
# Recognizes a local fixture through a custom URI prefix.
# Delegates byte reading and integrity checks to the local source.
# Rewrites only the derived source reference to select this provider.
# No fixture bytes or external mailboxes are modified.
from mailarchiver.sources import LocalSourcePlugin
from mailarchiver.plugin_api import MailContainer

class Source(LocalSourcePlugin):
    kind = "custom-local"

    def recognizes(self, source):
        return source.locator.startswith("custom://")

    def discover(self, source):
        local = source.model_copy(update={"locator": source.locator.removeprefix("custom://")})
        for event in super().discover(local):
            if isinstance(event, MailContainer):
                event = event.model_copy(update={"source": event.source.model_copy(update={"plugin_kind": "custom-local"})})
            yield event
''')
    source = tmp_path / "source.eml"
    raw = HEADER + b"\r\nacquisitionsettingstoken\r\n"
    source.write_bytes(raw)
    archive = tmp_path / "archive"
    installation = tmp_path / "source-settings.yaml"
    installation.write_text("plugins: {}\n")
    run_ingest(IngestRequest(archive=archive, roots=[f"custom://{source}"], plugin_dir=[acquisition],
                            installation_config=installation, scan_policy="not-scanned",
                            owner_rules=OwnerRules(include=["owner@example.test"])), terminal=False)
    status = read_ingest_history(archive).statuses[0]
    suspended = status.model_copy(update={"status_id": "ingest-source-suspended", "state": "interrupted", "started_at": datetime.now(UTC)})
    IngestStatusFile(archive, suspended.status_id).write(suspended)
    processing = tmp_path / "processing"
    plugin(processing, "sentinel", '(item.archive.path / "processing-proof").write_text(str(item.get_my_config()["marker"]))\nreturn ProcessingResult()',
           subscribes="text/plain")
    manifest = processing / "processors/sentinel/plugin.toml"
    manifest.write_text(manifest.read_text().replace('pipeline="ingest"', 'pipeline="content"'))
    processing_installation = tmp_path / "processing-settings.yaml"
    processing_installation.write_text("plugins:\n  sentinel:\n    marker: processing-configuration\n")
    cli(archive, "process", "--reprocess", "--phase", "content", "--max-jobs", "1", "--plugin-dir", str(processing),
        "--installation-config", str(processing_installation))
    assert not (archive / "processing-proof").exists()
    request = resume_request(archive, True, True)
    assert request.roots == [f"custom://{source}"]
    assert request.plugin_dir == [acquisition] and request.installation_config == installation
    assert request.effective_processors.plugin_dir == [processing]
    assert request.effective_processors.installation_config == processing_installation
    run_ingest(request, terminal=False)
    assert (archive / "processing-proof").read_text() == "processing-configuration"
    assert source.read_bytes() == raw
    assert not unfinished_work(archive).incomplete
    assert not verify_archive(archive)


def test_picker_edits_filters_unique_counts_and_replay(tmp_path: Path) -> None:
    """Real saved decisions survive processing, filters count observations, and writers exclude edits."""
    archive = build_deferred_archive(tmp_path)
    with WriterLease.acquire(archive, str(archive), "fixture owner edit", "resume-owners", "test") as lease:
        DocumentOptions(archive).save(OwnerRules(include=["later@example.test"]), lease)
    config = (archive / "config.yaml").read_bytes()
    run_ingest(resume_request(archive, False, True), terminal=False)
    assert (archive / "config.yaml").read_bytes() == config
    picker = IdentityPickerApi(archive, "name")
    page = PickerPage.model_validate(picker.query({"domain": "example.ac.uk"}))
    sender = next(group for group in page.groups if group.label == "Sender")
    signature = next(group for group in page.groups if group.addresses[0].address.startswith("signature@"))
    assert signature.messages == 0 and signature.signature_messages == 1
    assert sender.messages == 1 and sender.signature_messages == 1
    with WriterLease.acquire(archive, str(archive), "test", "locked", "test"):
        with pytest.raises(ArchiveBusyError):
            picker.update({"operation": "rename-person", "subject": sender.id, "name": "Should not save"})
    picker.update({"operation": "rename-person", "subject": sender.id, "name": "Canonical Sender"})
    picker.update({"operation": "merge-person", "subject": signature.id, "target": sender.id})
    filtered = PickerPage.model_validate(picker.query({"name": "Canonical", "start": "2024-01-02", "end": "2024-01-02"}))
    assert len(filtered.groups) == 1 and len(filtered.groups[0].addresses) == 2
    assert filtered.groups[0].messages == 1
    assert filtered.groups[0].signature_messages == 1  # Channels count independently after merging.
    assert not PickerPage.model_validate(picker.query({"start": "2025-01-01"})).groups
    with pytest.raises(ValueError, match="start date"):
        picker.query({"start": "2025-01-01", "end": "2024-01-01"})
    institutions = PickerPage.model_validate(IdentityPickerApi(archive, "institution").query({}))
    organization = next(group for group in institutions.groups if group.label == "example.ac.uk")
    assert len(organization.addresses) == 3 and organization.messages == 2
    run_ingest(resume_request(archive, False, True).model_copy(update={"reprocess": True}), terminal=False)
    assert (archive / "config.yaml").read_bytes() == config
    reopened = PickerPage.model_validate(IdentityPickerApi(archive, "name").query({"name": "Canonical"}))
    assert len(reopened.groups[0].addresses) == 2
    address = signature.addresses[0].address_id
    picker.update({"operation": "separate-address", "subject": address})
    assert len(PickerPage.model_validate(picker.query({"domain": "example.ac.uk"})).groups) == 3
    picker.update({"operation": "move-address", "subject": address, "target": sender.id})
    assert len(PickerPage.model_validate(picker.query({"name": "Canonical"})).groups[0].addresses) == 2
    specs = registered_processors(archive)
    assert next(spec for spec in specs if spec.kind == "clamav").rank == 1
    assert any("message/rfc822" in spec.subscribes for spec in specs)


def test_gui_resume_retains_custom_processors_and_installation_configuration(tmp_path: Path) -> None:
    """Desktop: About survives writer locks; continuation retains the saved plugin registry."""
    from mailarchiver.archive_config import load_archive_config

    plugins = tmp_path / "plugins"
    plugin = plugins / "processors" / "gui-proof"
    plugin.mkdir(parents=True)
    (plugin / "plugin.toml").write_text('''api_version=2
plugin_type="processor"
kind="gui-proof"
name="GUI configuration proof"
implementation_version="1"
entrypoint="processor:Processor"
pipeline="content"
subscribes=["text/plain"]
rank=60
''')
    (plugin / "processor.py").write_text('''from mailarchiver.processing.api import ProcessingResult

class Processor:
    def process(self, item):
        value = item.get_my_config()["marker"]
        item.write_my_config({"marker": value, "observed": value})
        return ProcessingResult()
''')
    installation = tmp_path / "installation.yaml"
    installation.write_text("plugins:\n  gui-proof:\n    marker: installation setting\n")
    source = tmp_path / "message.eml"
    source.write_bytes(HEADER + b"\r\nContent\r\n")
    archive = tmp_path / "archive"
    run_ingest(IngestRequest(archive=archive, roots=[str(source)], owner_rules=OwnerRules(include=["owner@example.test"]),
                            scan_policy="not-scanned", continue_content=False, plugin_dir=[plugins],
                            installation_config=installation), terminal=False)
    source.unlink()
    app, api = open_headless(archive, tmp_path / "preferences.json")
    try:
        with sqlite3.connect(archive / "processing.sqlite3") as writer:
            writer.execute("BEGIN EXCLUSIVE")
            started = monotonic()
            busy = app.about_status()
            assert monotonic() - started < 1, "About must not wait for the import writer"
            assert "busy" in str(busy.plugin_inventory_error)
            assert busy.disk_path == str(archive)
            assert not busy.processors and not busy.acquisition_plugins
            writer.rollback()
        ready = app.about_status()
        assert ready.plugin_inventory_error is None
        assert any(plugin.kind == "gui-proof" for plugin in ready.processors)
        assert {plugin.plugin_type for plugin in ready.acquisition_plugins} == {"source", "file"}
        assert api.resume_processing(False, True)
        wait_for_import(api)
        assert not any(notice.severity == "error" for notice in app.notices()), app.notices()
        assert not unfinished_work(archive).incomplete
        assert load_archive_config(archive).plugins["gui-proof"]["observed"] == "installation setting"
        assert any(plugin.kind == "gui-proof" for plugin in app.about_status().processors)
    finally:
        api.close()


def test_plugin_inventory_does_not_hide_database_errors(tmp_path: Path) -> None:
    """Desktop: only transient writer contention may defer the About plugin inventory."""
    with sqlite3.connect(tmp_path / "processing.sqlite3") as database:
        database.execute("CREATE TABLE unrelated(value TEXT)")
    with pytest.raises(sqlite3.OperationalError, match="no such table: processing_settings"):
        plugin_inventory(tmp_path)


def test_content_only_quit_is_nonblocking_and_leaves_resumable_work(tmp_path: Path) -> None:
    """Skipping ingest must not produce an ingest warning or block the GUI while stopping content."""
    from time import monotonic

    plugins = tmp_path / "plugins"
    plugin = plugins / "processors" / "wait-for-cancel"
    plugin.mkdir(parents=True)
    (plugin / "plugin.toml").write_text('''api_version=2
plugin_type="processor"
kind="wait-for-cancel"
name="Cooperative content cancellation"
implementation_version="1"
entrypoint="processor:Processor"
pipeline="content"
subscribes=["text/plain"]
rank=60
''')
    (plugin / "processor.py").write_text('from pathlib import Path\n\nclass Processor:\n    def process(self, item):\n        Path(__file__).with_name("entered").touch()\n        item.wait_for_cancellation()\n')
    source = tmp_path / "message.eml"
    source.write_bytes(HEADER + b"\r\nContent\r\n")
    archive = tmp_path / "archive"
    run_ingest(IngestRequest(archive=archive, roots=[str(source)], owner_rules=OwnerRules(include=["owner@example.test"]),
                            scan_policy="not-scanned", continue_content=False, plugin_dir=[plugins]), terminal=False)
    exited = Event()
    app, api = open_headless(archive, tmp_path / "preferences.json", exit_process=lambda _code: exited.set())
    assert api.document is not None
    try:
        assert api.document.ingest_job is None and not app.has_active_ingest()
        assert api.resume_processing(False, True)
        job = api.document.ingest_job
        assert job is not None and job.kind == "content"
        wait_for_path_state([plugin / "entered"], (plugin / "entered").exists, timeout=fail_after(10))
        assert (plugin / "entered").exists()
        assert not app.has_active_ingest()
        started = monotonic()
        app.request_quit()  # No native confirmation is invoked for content-only work.
        assert monotonic() - started < 1
        assert job.finished.wait(fail_after(10))
        assert exited.wait(fail_after(5))
        assert api.document.ingest_job is None and unfinished_work(archive).incomplete
        assert not any(notice.severity == "error" for notice in app.notices()), app.notices()
    finally:
        app.shutdown()
        api.close()


def test_quit_with_deferred_but_not_started_work_does_not_start_processing(tmp_path: Path) -> None:
    """Merely opening an archive and skipping its pending work does not create a live ingest job."""
    archive = build_deferred_archive(tmp_path)
    exited = Event()
    app, api = open_headless(archive, tmp_path / "preferences.json", exit_process=lambda _code: exited.set())
    before = unfinished_work(archive)
    try:
        assert api.document is not None and api.document.ingest_job is None
        assert not app.has_active_ingest()
        app.request_quit()
        assert exited.wait(2)
        assert unfinished_work(archive) == before
        assert api.document.ingest_job is None
    finally:
        app.shutdown()
        api.close()


def build_interrupted_archive(root: Path) -> Path:
    """Real archive/queues plus recorded run snapshots, including an abandoned heartbeat."""
    archive = build_deferred_archive(root)
    config = load_archive_config(archive)
    config.imap_sources = [ImapAccount(id="saved-account", server="imap.example.test", username="sam@example.test")]
    save_archive_config(archive, config)
    template = read_ingest_history(archive).statuses[0]
    start = datetime(2026, 10, 1, 10, tzinfo=UTC)
    source = "imap://saved-account?archive=fixture&workers=8"
    for attempt, state, archived, duplicates in ((0, "completed", 100, 50), (1, "interrupted", 7, 2), (2, "running", 3, 4)):
        timestamp = start + timedelta(days=attempt)
        status = template.model_copy(update={"status_id": f"ingest-fixture-{attempt}",
            "source_roots": [source.replace("workers=8", f"workers={attempt + 1}")],
            "started_at": timestamp, "updated_at": timestamp + timedelta(hours=1),
            "completed_at": None if state == "running" else timestamp + timedelta(hours=1),
            "state": state, "counts": IngestCounts(archived=archived, duplicates=duplicates)})
        IngestStatusFile(archive, status.status_id).write(status)
    return archive


@pytest.mark.parametrize("detail,roots,timeout", [
    ('TimeoutError: timed out\n  File "/fixture/imap_protocol.py", line 1, in body', ["imap://account"], True),
    ('TimeoutError: timed out\n  File "C:\\fixture\\imaplib.py", line 1, in read', ["imap://account", "mail.pst"], True),
    ('TimeoutError: PST importer timeout\n  File "/fixture/pst_source.py", line 1, in messages',
     ["imap://account", "mail.pst"], False),
    ("TimeoutError: ambiguous origin", ["imap://account"], False),
    ('OSError: finalization failed\n\nCaused by:\n  File "/fixture/imap_protocol.py", line 1, in body',
     ["imap://account"], False),
    ('TimeoutError: finalization timed out\n  File "/fixture/storage_sync.py", line 1, in replace_file'
     '\n\nDuring handling of:\n  File "/fixture/imap_protocol.py", line 1, in body', ["imap://account"], False),
])
def test_timeout_presentation_preserves_history_and_real_failures(tmp_path: Path,
        detail: str, roots: list[str], timeout: bool) -> None:
    """Desktop: only a top-level IMAP timeout becomes a quiet pause in both history and search."""
    archive = build_deferred_archive(tmp_path)
    template = read_ingest_history(archive).statuses[0]
    status = template.model_copy(update={"status_id": "ingest-timeout-display", "state": "failed",
        "source_roots": roots,
        "started_at": datetime.now(UTC), "failure_detail": detail})
    saved = IngestStatusFile(archive, status.status_id)
    saved.write(status)
    original = saved.path.read_bytes()
    history = GuiIngestHistory.model_validate(IngestWindowApi(archive).history())
    api = GuiApi(archive)
    try:
        overview = GuiIngestOverview.model_validate(api.ingest_overview())
        assert overview.status is not None
        for displayed in (history.statuses[0], overview.status):
            assert displayed.timed_out == timeout
            assert displayed.state == ("paused" if timeout else "failed")
            assert displayed.failure_detail == (None if timeout else detail)
        assert saved.path.read_bytes() == original
        assert read_ingest_history(archive).statuses[0].state == "failed"
    finally:
        api.close()


@pytest.mark.parametrize("configuration", ["present", "missing", "invalid"])
def test_history_labels_preserve_saved_imap_locators(tmp_path: Path, configuration: str) -> None:
    """Desktop Sources shows account/server labels without changing resumable history."""
    archive = build_interrupted_archive(tmp_path)
    if configuration == "missing":
        (archive / "config.yaml").unlink()
    elif configuration == "invalid":
        (archive / "config.yaml").write_text("imap_sources: invalid\n", encoding="utf-8")
    snapshots = {path: path.read_bytes() for path in (archive / "status").glob("ingest-*.json")}
    before = read_ingest_history(archive)
    history = GuiIngestHistory.model_validate(IngestWindowApi(archive).history())
    assert len(history.imap_accounts) == (1 if configuration == "present" else 0)
    for status in history.statuses:
        original = next(item for item in before.statuses if item.status_id == status.status_id)
        assert status.source_roots == original.source_roots
        if status.status_id.startswith("ingest-fixture-"):
            expected = "IMAP: sam@example.test on imap.example.test:993" if configuration == "present" else "IMAP: account unavailable"
            assert status.source_labels == [expected]
        else:
            assert status.source_labels == original.source_roots
    assert all(path.read_bytes() == saved for path, saved in snapshots.items())


def test_invalid_configuration_warns_without_error_trace(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """DESKTOP: readable saved history explains bad settings once per change, at warning severity."""
    archive = build_interrupted_archive(tmp_path)
    config = archive / "config.yaml"
    valid = config.read_bytes()
    config.write_text("imap_sources: PRIVATE_CONFIGURATION_VALUE\n")
    api = IngestWindowApi(archive)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="mailarchiver.gui_app"):
        first = GuiIngestHistory.model_validate(api.history())
        second = GuiIngestHistory.model_validate(api.history())
    assert first.statuses and first.warnings == second.warnings
    assert len(caplog.records) == 1 and caplog.records[0].levelno == logging.WARNING
    assert "imap_sources: expected a list" in caplog.text and "Repair config.yaml" in caplog.text
    assert "Saved import history remains available" in first.warnings[0]
    assert "Traceback" not in caplog.text and "PRIVATE_CONFIGURATION_VALUE" not in caplog.text
    config.write_bytes(valid)
    assert not GuiIngestHistory.model_validate(api.history()).warnings


def test_saved_import_summary_abort_and_new_attempt(tmp_path: Path) -> None:
    """Desktop recovery: source identity, cumulative attempts, crash uncertainty and durable abort."""
    archive = build_interrupted_archive(tmp_path)
    work = unfinished_work(archive)
    assert len(work.imports) == 1
    saved = work.imports[0]
    assert saved.sources == ["IMAP: sam@example.test on imap.example.test:993"]
    assert saved.started_at == datetime(2026, 10, 2, 10, tzinfo=UTC)
    assert saved.interrupted_at == datetime(2026, 10, 3, 11, tzinfo=UTC)
    assert saved.interruption_estimated and saved.archived == 10 and saved.duplicates == 6
    assert saved.status_ids == ["ingest-fixture-2", "ingest-fixture-1"]
    history = {path: path.read_bytes() for path in (archive / "status").glob("ingest-*.json")}
    canonical = {path: path.read_bytes() for path in (archive / "data").rglob("*") if path.is_file()}
    with WriterLease.acquire(archive, str(archive), "fixture active import", "active", "test"):
        with pytest.raises(ArchiveBusyError):
            abort_processing(archive, saved.status_ids)
    with pytest.raises(ValueError, match="Saved imports changed"):
        abort_processing(archive, ["ingest-fixture-1"])
    assert unfinished_work(archive) == work
    abort_processing(archive, saved.status_ids)
    assert not unfinished_work(archive).incomplete
    assert all(path.read_bytes() == content for path, content in (history | canonical).items())
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        assert database.execute("SELECT count(*) FROM jobs WHERE status='aborted'").fetchone()[0] > 0
    # A later, explicit import is a new continuation, not suppressed by the old abort.
    later = next(status for status in read_ingest_history(archive).statuses
                 if status.status_id == "ingest-fixture-1").model_copy(update={
        "status_id": "ingest-fixture-new", "started_at": datetime(2026, 10, 4, tzinfo=UTC),
        "state": "interrupted", "completed_at": datetime(2026, 10, 4, 1, tzinfo=UTC),
        "counts": IngestCounts(archived=1)})
    IngestStatusFile(archive, later.status_id).write(later)
    new_work = unfinished_work(archive)
    assert len(new_work.imports) == 1
    assert new_work.imports[0].archived == 1
    assert not new_work.imports[0].interruption_estimated


def test_abort_cleanup_duplicate_admission_and_explicit_reprocessing(tmp_path: Path) -> None:
    """Aborted derived jobs cannot be revived with collected inputs; reprocessing regenerates them."""
    archive = build_deferred_archive(tmp_path)
    run_ingest(resume_request(archive, False, True).model_copy(update={"max_content_jobs": 1}), terminal=False)
    assert unfinished_work(archive).content
    abort_processing(archive, [])
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        cancelled = [row[0] for row in database.execute("SELECT job_id FROM jobs WHERE status='aborted'")]
    assert cancelled
    # A no-op writer performs real object collection after the abort.
    run_ingest(resume_request(archive, False, True), terminal=False)
    copied = tmp_path / "duplicate.eml"
    copied.write_bytes(RAW)
    run_ingest(IngestRequest(archive=archive, roots=[str(copied)], scan_policy="not-scanned",
                            owner_rules=OwnerRules(include=["owner@example.test"])), terminal=False)
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        assert all(database.execute("SELECT status FROM jobs WHERE job_id=?", (job,)).fetchone() == ("aborted",)
                   for job in cancelled)
        assert database.execute("SELECT count(*) FROM jobs WHERE status='failed'").fetchone() == (0,)
    assert not unfinished_work(archive).incomplete
    assert not search_page(archive, "subject:GUI").results
    run_ingest(resume_request(archive, False, True).model_copy(update={"reprocess": True}), terminal=False)
    assert search_page(archive, "subject:GUI").results[0].attached_message
    assert not unfinished_work(archive).incomplete
    assert not verify_archive(archive)


def test_abort_rejects_a_write_after_quit_is_reserved(tmp_path: Path) -> None:
    """All desktop writes, including cancelling saved work, obey the application shutdown boundary."""
    archive = build_deferred_archive(tmp_path)
    exited = Event()
    app, api = open_headless(archive, tmp_path / "preferences.json", exit_process=lambda _status: exited.set())
    before = unfinished_work(archive)
    try:
        app.request_quit(confirm_ingest=False)
        assert exited.wait(2)
        with pytest.raises(ValueError, match="quitting"):
            api.abort_processing([])
        assert unfinished_work(archive) == before
    finally:
        app.shutdown()
        api.close()


def test_picker_count_search_uses_exact_filtered_header_and_signature_evidence(tmp_path: Path) -> None:
    """Desktop requirement: clicked counts select distinct evidence messages, including signatures."""
    archive = build_deferred_archive(tmp_path)
    run_ingest(resume_request(archive, False, True), terminal=False)
    picker = IdentityPickerApi(archive, "name")
    groups = PickerPage.model_validate(picker.query({})).groups
    sender = next(group for group in groups if group.label == "Sender")
    child = next(group for group in groups if group.label == "Child")
    signature = next(group for group in groups if group.label.startswith("signature@"))
    for member in (signature, child):
        picker.update({"operation": "merge-person", "subject": member.id, "target": sender.id})
    api = GuiApi(archive)
    try:
        for action, expected in (("header", 2), ("signature", 1)):
            result = PickerSearch.model_validate(picker.search({"group_id": sender.id, "action": action}))
            assert result.identity_messages is not None
            scope = result.identity_messages.model_dump(mode="json")
            rows = api.search("", identity_messages=scope)["results"]
            assert len(rows) == expected
            assert api.search_count("", identity_messages=scope)["total"] == expected
            assert len(api.search("", limit=1, offset=1, identity_messages=scope)["results"]) == expected - 1
            if action == "header":
                assert len(api.search("parenttoken", identity_messages=scope)["results"]) == 1
        selected = PickerSearch.model_validate(picker.search({"group_id": sender.id, "action": "header",
            "filters": {"domain": "lab.", "start": "2024-01-02", "end": "2024-01-02"}}))
        assert selected.identity_messages is not None
        assert selected.identity_messages.address_ids == [sender.addresses[0].address_id]
        scope = selected.identity_messages.model_dump(mode="json")
        assert [row["subject"] for row in api.search("", identity_messages=scope)["results"]] == ["Parent"]
        signature_search = PickerSearch.model_validate(picker.search({"group_id": sender.id,
            "address_id": signature.addresses[0].address_id, "action": "signature"}))
        assert signature_search.identity_messages is not None
        assert len(search_page(archive, "", identity_messages=signature_search.identity_messages).results) == 1
        with pytest.raises(ValueError, match="no longer visible"):
            picker.search({"group_id": sender.id, "address_id": 999999, "action": "header"})
        with pytest.raises(ValueError, match="no longer visible"):
            picker.search({"group_id": sender.id, "action": "header", "filters": {"start": "2025-01-01"}})
    finally:
        api.close()


def build_phone_archive(tmp_path: Path, first_address: str = "first@example.test") -> Path:
    """Purpose-made three-message phone evidence collection."""
    source=tmp_path/'phones'
    source.mkdir()
    for index,(sender,day,phones) in enumerate(((first_address,2,'+1 (617) 555-0102\n+1 617 555 0102'),
        (first_address,3,'+44 20 7946 0958'),('second@example.test',3,'+1 (617) 555-0102'))):
        (source/f'{index}.eml').write_text(f'From: Avery Morgan <{sender}>\nTo: owner@example.test\n'
            f'Message-ID: <phones-{index}@example.test>\nDate: Wed, {day:02d} Jan 2024 10:00:00 +0000\n'
            f'Subject: Phone fixture\n\nMessage body.\n-- \nAvery Morgan\n{phones}\n')
    archive=tmp_path/'archive'
    run_ingest(IngestRequest(archive=archive,roots=[str(source)],scan_policy='not-scanned',
        owner_rules=OwnerRules(include=['owner@example.test'])),terminal=False)
    return archive


def test_email_label_search_retains_visible_service_and_date_filters(tmp_path: Path) -> None:
    """DESKTOP: email-labelled group navigation retains visibility and the displayed date scope."""
    archive = build_phone_archive(tmp_path, "support@example.test")
    picker = IdentityPickerApi(archive, "name")
    filters = {"include_non_people": True, "end": "2024-01-02"}
    group = next(row for row in PickerPage.model_validate(picker.query(filters)).groups
                 if row.addresses[0].address == "support@example.test")
    picker.update({"operation": "rename-person", "subject": group.id, "name": "support@example.test"})
    selected = PickerSearch.model_validate(picker.search({"group_id": group.id, "filters": filters}))
    assert selected.identity_messages is not None
    results = search_page(archive, selected.query, identity_messages=selected.identity_messages).results
    assert len(results) == group.messages == 1
    assert len(search_page(archive, "any:support@example.test").results) == 2


def build_entity_archive(tmp_path: Path) -> Path:
    """A company and an uncertain international name, both real ingested observations."""
    source=tmp_path/'entities'
    source.mkdir()
    for index,(name,sender) in enumerate([('The SANS Institute','training@example.test'),('王小明','wang@example.test')]):
        (source/f'{index}.eml').write_text(f'From: {Header(name,"utf-8").encode()} <{sender}>\nTo: owner@example.test\n'
            f'Message-ID: <entity-{index}@example.test>\nDate: Tue, 02 Jan 2024 10:00:00 +0000\nSubject: Entity fixture\n\nBody\n')
    archive=tmp_path/'archive'
    run_ingest(IngestRequest(archive=archive,roots=[str(source)],scan_policy='not-scanned',
        owner_rules=OwnerRules(include=['owner@example.test'])),terminal=False)
    return archive


def test_name_picker_filters_companies_reversibly_without_removing_evidence(tmp_path: Path) -> None:
    """Person-only views hide recognized organizations, retain unknown names and preserve search/counts."""
    archive=build_entity_archive(tmp_path)
    picker=IdentityPickerApi(archive,'name')
    default=PickerPage.model_validate(picker.query({}))
    assert default.excluded_addresses==1
    assert any(row.label=='王小明' for row in default.groups)
    assert not any(row.label=='The SANS Institute' for row in default.groups)
    all_rows=PickerPage.model_validate(picker.query({'include_non_people':True}))
    company=next(row for row in all_rows.groups if row.label=='The SANS Institute')
    assert company.messages==1 and all_rows.total_addresses==default.total_addresses
    assert any(row.label=='example.test' for row in PickerPage.model_validate(IdentityPickerApi(archive,'institution').query({})).groups)


def test_signature_phone_numbers_follow_grouping_and_date_filters(tmp_path: Path) -> None:
    """Name picker requirement: observed phones deduplicate, follow manual groups and stay dated."""
    archive=build_phone_archive(tmp_path)
    picker=IdentityPickerApi(archive,'name')
    groups=PickerPage.model_validate(picker.query({})).groups
    first=next(group for group in groups if group.addresses[0].address=='first@example.test')
    second=next(group for group in groups if group.addresses[0].address=='second@example.test')
    assert {phone.normalized for phone in first.phone_numbers}=={'+16175550102','+442079460958'}
    assert first.signature_messages==0  # A phone is not an email-address signature appearance.
    picker.update({'operation':'merge-person','subject':second.id,'target':first.id})
    merged=PickerPage.model_validate(picker.query({'name':'Avery Morgan'})).groups[0]
    assert len(merged.phone_numbers)==2
    dated=PickerPage.model_validate(picker.query({'name':'Avery Morgan','end':'2024-01-02'})).groups[0]
    assert [phone.normalized for phone in dated.phone_numbers]==['+16175550102']
    run_ingest(resume_request(archive,False,True).model_copy(update={'reprocess':True}),terminal=False)
    assert len(PickerPage.model_validate(picker.query({'name':'Avery Morgan'})).groups[0].phone_numbers)==2


@pytest.mark.parametrize('quoted',[
    '-----Original Message-----\nFrom: Other <other@example.test>\nMessage\n-- \nOther\n+1 212 555 0199\n',
    'On Tuesday, Other wrote:\n'+'Old message line\n'*20+'+1 212 555 0199\n',
    '---------- Forwarded message ---------\nOld message\n-- \nOther\n+1 212 555 0199\n',
])
def test_phone_processor_trims_replies_before_selecting_sender_signature(tmp_path: Path, quoted: str) -> None:
    """Phone ownership boundary: quoted signatures and long replies never become sender evidence."""
    source=tmp_path/'reply.eml'
    source.write_text('From: Current Sender <sender@example.test>\nTo: owner@example.test\n'
        'Date: Tue, 02 Jan 2024 10:00:00 +0000\nMessage-ID: <reply@example.test>\n'
        'Subject: Reply\n\nCurrent body\nPhone: +1 (617) 555-0102\n'+quoted)
    archive=tmp_path/'archive'
    run_ingest(IngestRequest(archive=archive,roots=[str(source)],scan_policy='not-scanned',
        owner_rules=OwnerRules(include=['owner@example.test'])),terminal=False)
    group=PickerPage.model_validate(IdentityPickerApi(archive,'name').query({'mailbox':'sender'})).groups[0]
    assert [phone.normalized for phone in group.phone_numbers]==['+16175550102']


def test_quit_cancels_queued_import_and_releases_its_lease(tmp_path: Path) -> None:
    """Desktop futures: accepted but queued work must never begin after Quit."""
    archive = build_deferred_archive(tmp_path)
    exited, release = Event(), Event()
    app, api = open_headless(archive, tmp_path / "preferences.json", exit_process=lambda _code: exited.set())
    occupied = Barrier(9)

    def block() -> None:
        occupied.wait(timeout=fail_after(5))
        assert release.wait(fail_after(10)), "fixture release deadline expired"

    try:
        for _ in range(8):
            assert app._submit_task("occupied command", block) is not None
        occupied.wait(timeout=fail_after(5))
        before = unfinished_work(archive)
        assert api.resume_processing(False, True)
        assert api.document is not None and api.document.ingest_job is not None
        job = api.document.ingest_job
        app.request_quit(confirm_ingest=False)
        assert job.finished.wait(2)
        assert api.document.ingest_job is None
        assert unfinished_work(archive) == before
        with WriterLease.acquire(archive, str(archive), "verify canceled future", "fixture", "test"):
            pass
        release.set()
        assert exited.wait(3)
    finally:
        release.set()
        app.shutdown()
        api.close()


def test_background_command_failure_is_observed_in_application_notices(tmp_path: Path) -> None:
    """Desktop futures: finite command exceptions are consumed and visible to the application."""
    app = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(tmp_path / "preferences.json")))

    def fail() -> None:
        raise ValueError("command fixture")

    try:
        future = app._submit_task("Fixture command", fail)
        assert future is not None
        with pytest.raises(ValueError, match="command fixture"):
            future.result(timeout=2)
        assert any(notice.severity == "error" and "Fixture command failed" in notice.message for notice in app.notices())
        assert future not in app._tasks
    finally:
        app.shutdown()


@pytest.mark.parametrize("source_kind", ["parent", "archive", "mailbox"])
def test_gui_rejects_overlapping_source_before_settings_or_lease_writes(tmp_path: Path, source_kind: str) -> None:
    """SOURCES: rejecting GUI input must not persist owner changes or touch the selected source archive."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    source = archive.parent if source_kind == "parent" else archive if source_kind == "archive" else next((archive / "data/mbox").glob("*.mbox"))
    before = {path.relative_to(archive): path.read_bytes() for path in archive.rglob("*") if path.is_file()}
    try:
        assert not app.start_import(api, [source], owner_rules=OwnerRules(include=["changed@example.test"]), scan_policy="not-scanned")
        assert api.document is not None and api.document.ingest_job is None
        assert {path.relative_to(archive): path.read_bytes() for path in archive.rglob("*") if path.is_file()} == before
        assert any("separate source and archive" in notice.message for notice in app.notices())
    finally:
        api.close()
        app.shutdown()
