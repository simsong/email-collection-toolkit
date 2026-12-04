# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Verify ingest progress and bounded mailfile-level worker concurrency."""

from __future__ import annotations

import queue
import os
import re
import signal
import subprocess
import sys
import textwrap
import threading
import time
import traceback
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mailarchiver.rebuild import RebuildProgress, progress_line
from mailarchiver.__main__ import (
    ANSI_RESET,
    CLAMAV_START_PHASE,
    IngestInterrupted,
    TOP_LINE_STYLE,
    ProgressReporter,
    ProgressUpdate,
    ProgressState,
    WorkerProgress,
    overall_line,
    overall_progress,
    run_file_workers,
    start_ingest_scanner,
)
from mailarchiver.ingest_status import (
    IngestStatusFile,
    new_status_id,
    read_ingest_history,
)
from mailarchiver.plugin_api import ProgressEvent
from mailarchiver.sources import SourceInventory
from mailarchiver.processing.api import ProcessingObject
from mailarchiver.processing.registry import fingerprint, load_processors
from mailarchiver.processing.runtime import run
from mailarchiver.processing.store import connect, enqueue, submit
from mailarchiver.processing_progress import saved_messages_remaining
from tests.test_processing import MESSAGE, plugin
from tests.process_output import CapturedCommand, INTERRUPT_SETUP
from mailarchiver.scanner import ClamScanner
from mailarchiver.windows_scanner import ScannerProcess
from multiprocessing.process import BaseProcess
from tests.deadlines import fail_after


def test_overall_progress_uses_concurrent_source_bytes_for_percentage_and_eta() -> None:
    """Requirement: aggregate percentage and ETA include every active source worker."""
    state = ProgressState(
        started_at=datetime.now(UTC),
        started_monotonic=0,
        files_processed=2,
        source_files_total=4,
        source_bytes_completed=200,
        source_bytes_total=1000,
        inventory_complete=True,
        byte_progress_started_monotonic=10,
        workers=[
            WorkerProgress(worker=1, phase="ingesting", path="one.mbox", bytes_done=200, bytes_total=300),
            WorkerProgress(worker=2, phase="checking", path="two.mbox", bytes_done=100, bytes_total=200),
        ],
    )

    progress = overall_progress(state, now=20)

    assert progress.bytes_done == 500
    assert progress.percent == 50
    assert progress.eta == "10s"
    assert overall_line(state, now=20) == "Overall:  50.0%  500 B / 1000 B  Files 2 / 4  ETA 10s"


def test_scan_lane_completion_restores_active_source_and_never_counts_scan_offsets() -> None:
    """ACQUISITION: overlapping source/scan activity cannot clear or multiply source progress."""
    progress = ProgressReporter(worker_count=2, terminal=False)
    progress.finish_inventory(SourceInventory(file_count=2, byte_count=1000))
    progress.updates.put(ProgressUpdate(worker=1, phase="ingesting", path="A.mbox", bytes_done=200, bytes_total=500))
    progress.updates.put(ProgressUpdate(worker=2, phase="ingesting", path="B.mbox", bytes_done=100, bytes_total=500))
    progress.updates.put(ProgressUpdate(worker=1, scan_active=True, path="B.mbox", activity_total=50))
    progress.display("ingesting")
    assert progress.visible_workers()[0].phase == "scanning"
    assert progress.visible_workers()[0].path == "B.mbox"
    assert overall_progress(progress.state, time.monotonic()).bytes_done == 300
    progress.updates.put(ProgressUpdate(worker=1, phase="ingesting", path="A.mbox", bytes_done=250, bytes_total=500))
    progress.updates.put(ProgressUpdate(worker=1, scan_active=False))
    progress.display("ingesting")
    assert progress.visible_workers()[0].phase == "ingesting"
    assert progress.visible_workers()[0].path == "A.mbox"
    assert overall_progress(progress.state, time.monotonic()).bytes_done == 350


def test_rebuild_progress_has_a_bar_and_eta() -> None:
    """Requirement: index rebuild reports bounded remaining work in bytes, with rate and ETA."""
    progress = RebuildProgress(
        phase="Rebuilding search index",
        total_bytes=4 * 1024 * 1024,
        started_monotonic=10,
        completed_bytes=1024 * 1024,
    )

    assert progress_line(progress, now=20, width=8) == (
        "Rebuilding search index: [##------]  25.0% 1.0 MiB of 4.0 MiB  102.4 KiB/s  ETA 30s"
    )


def test_empty_rebuild_progress_is_complete() -> None:
    """Requirement: an empty index rebuild reports completion without a contradictory ETA."""
    progress = RebuildProgress(phase="Rebuilding search index", total_bytes=0, started_monotonic=10)

    assert progress_line(progress, now=20, width=8) == (
        "Rebuilding search index: [########] 100.0% 0 B of 0 B  0 B/s  ETA 0s"
    )


def test_overall_progress_reports_finalizing_before_last_checkpoint() -> None:
    """Requirement: complete byte input does not claim completion before its stable checkpoint."""
    state = ProgressState(
        started_at=datetime.now(UTC),
        started_monotonic=0,
        source_files_total=1,
        source_bytes_total=100,
        inventory_complete=True,
        byte_progress_started_monotonic=10,
        workers=[
            WorkerProgress(worker=1, phase="checkpointing", path="mailbox.mbox", bytes_done=100, bytes_total=100)
        ],
    )

    assert overall_progress(state, now=20).eta == "finalizing"


def test_unknown_byte_inventory_uses_completed_containers_for_percentage() -> None:
    """Requirement: provider work with no byte estimate cannot display 100% before completion."""
    state = ProgressState(
        started_at=datetime.now(UTC),
        started_monotonic=0,
        files_processed=1,
        source_files_total=4,
        source_bytes_total=0,
        inventory_complete=True,
    )

    result = overall_progress(state, now=20)
    assert result.percent == 25
    assert result.eta == "unavailable"


def test_worker_file_progress_does_not_regress_during_post_ingest_hashing() -> None:
    """Requirement: a second read of one source file cannot move aggregate progress backward."""
    progress = ProgressReporter()
    progress.finish_inventory(SourceInventory(file_count=1, byte_count=100))

    def produce() -> None:
        progress.record_file(Path("mailbox.mbox"), 100, 100)
        progress.record_file(Path("mailbox.mbox"), 20, 100)

    producer = threading.Thread(name="mailfile_0", target=produce)
    producer.start()
    producer.join()
    progress.refresh()

    assert progress.state.workers[0].bytes_done == 100
    assert overall_progress(progress.state, time.monotonic()).bytes_done == 100


def test_terminal_overall_line_is_white_on_blue(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: the terminal scoreboard top line is white text on a blue background."""
    progress = ProgressReporter()
    progress.tty = True
    progress.state.inventory_complete = True
    progress.state.source_files_total = 1
    progress.state.source_bytes_total = 100

    progress.display("ingesting")

    output = capsys.readouterr().err
    assert f"{TOP_LINE_STYLE}Overall:" in output
    assert ANSI_RESET in output


def test_redirected_overall_progress_has_no_terminal_controls(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: redirected progress is line-oriented and contains aggregate totals."""
    progress = ProgressReporter()
    progress.tty = False
    progress.state.inventory_complete = True
    progress.state.source_files_total = 2
    progress.state.source_bytes_total = 100
    progress.state.source_bytes_completed = 25
    progress.state.files_processed = 1
    progress.state.byte_progress_started_monotonic = time.monotonic() - 1

    progress.display("checking sources")

    output = capsys.readouterr().err
    assert "overall_bytes=25 overall_total_bytes=100 overall_percent=25.0%" in output
    assert "files_processed=1 files_total=2" in output
    assert "\x1b" not in output


def test_framework_prints_each_skipped_file_and_reason_once(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: importer diagnostics identify every unrecognized input without duplicate-pass output."""
    progress = ProgressReporter()
    progress.tty = False
    skipped = Path("/source/ignored.plist")

    progress.record_skipped_file(skipped, "no file parser recognized it")
    progress.finish_inventory(SourceInventory(file_count=0, byte_count=0, skipped_file_count=1))
    progress.finish("completed")

    output = capsys.readouterr().err
    assert output.count(f"skipped input: {skipped} (no file parser recognized it)") == 1
    assert "skipped_files=1" in output


def test_unchanged_integrity_skip_is_rendered_by_framework(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: worker plug-ins queue skip evidence; only the status framework prints it."""
    progress = ProgressReporter()
    progress.tty = False
    source = Path("/source/archive.mbox")
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="mailfile") as pool:
        pool.submit(progress.record_unchanged_source, source, "complete SHA-256 matched").result(timeout=fail_after(5))

    progress.finish("completed")

    output = capsys.readouterr().err
    assert output.count(f"skipped unchanged: {source} (complete SHA-256 matched)") == 1
    assert "unchanged_sources=1" in output


def test_framework_renders_provider_phase_and_message_progress() -> None:
    """Requirement: plug-in status is typed data rendered only by the framework."""
    progress = ProgressReporter()
    event = ProgressEvent(
        work_id="account:inbox",
        phase="fetching\nprovider messages",
        completed=25,
        total=100,
        unit="messages",
    )

    producer = threading.Thread(
        name="mailfile_0",
        target=progress.record_plugin_event,
        args=(event, Path("Provider Inbox")),
        kwargs={"source_kind": "imap"},
    )
    producer.start()
    producer.join()
    progress.refresh()

    worker = progress.state.workers[0]
    assert worker.phase == "fetching provider messages"
    assert worker.operation == "downloading"
    assert (worker.activity_done, worker.activity_total, worker.activity_unit) == (25, 100, "messages")
    assert "25/100 messages" in progress._worker_line(worker, 120)


def test_clamav_preflight_is_repeated_before_workers_start(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement: the main status driver reports ClamAV readiness before worker activity."""
    progress = ProgressReporter(worker_count=2)
    progress.tty = False
    progress.refresh_interval = 0.0  # the real driver refreshes over seconds of waiting
    progress.start()

    try:
        progress.set_phase(CLAMAV_START_PHASE)
        progress.refresh()
    finally:
        progress.finish("completed")

    lines = [line for line in capsys.readouterr().err.splitlines() if line.startswith(CLAMAV_START_PHASE)]
    assert len(lines) >= 2
    assert all("processed=0 active_workers=0 peak_workers=0" in line for line in lines)
    assert all("workers=1:idle:- 2:idle:-" in line for line in lines)


def test_blocking_clamav_preflight_keeps_live_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SCANNING: an acknowledged blocked preflight stays live without periodic heartbeats."""
    from mailarchiver import clamav_update
    from mailarchiver.clamav_definitions import DefinitionSet
    from mailarchiver.ingest_status import STALE_AFTER_SECONDS
    from mailarchiver.change_signal import ChangeSignal

    original = clamav_update.definitions_for_scan
    preparing, release_preflight = threading.Event(), threading.Event()
    changed = ChangeSignal()
    def delayed_definitions(definitions: DefinitionSet, *, now: datetime | None = None,
                            status_callback: Callable[[], None] | None = None) -> DefinitionSet:
        # The owner is explicitly notified when the real preflight boundary is held.
        preparing.set()
        changed.notify()
        try:
            assert release_preflight.wait(STALE_AFTER_SECONDS + 10), "owner did not acknowledge live preflight status"
            return original(definitions, now=now, status_callback=status_callback)
        finally:
            preparing.clear()
    monkeypatch.setattr(clamav_update, "definitions_for_scan", delayed_definitions)
    archive = tmp_path / "archive"
    reporter = ProgressReporter(status_file=IngestStatusFile(archive, "ingest-blocking-startup"),
                                archive=archive, run_pk=1, terminal=False)
    reporter.set_phase(CLAMAV_START_PHASE)
    owner = threading.get_ident()
    observed: list[datetime] = []
    def refresh() -> None:
        assert threading.get_ident() == owner
        assert read_ingest_history(archive).statuses[0].state == "running"
        reporter.refresh()
        snapshot = read_ingest_history(archive).statuses[0]
        assert snapshot.state == "running"
        assert snapshot.phase.startswith(CLAMAV_START_PHASE)
        if preparing.is_set():
            assert snapshot.effective(snapshot.updated_at + timedelta(seconds=STALE_AFTER_SECONDS + 1)).state == "running"
            observed.append(snapshot.updated_at)
            release_preflight.set()
    try:
        scanner = start_ingest_scanner(refresh, 2, signals=(changed,))
    finally:
        release_preflight.set()
    try:
        assert observed
        assert scanner.scan_sample(b"From: fixture@example.test\n\nClean fixture.\n").status == "clean"
        assert scanner.scan_sample(clamav_update.EICAR).status == "infected"
    finally:
        scanner.__exit__()
    assert scanner.process is None and scanner.runtime is None
    reporter.finish("completed")


def test_cancelled_ingest_scanner_startup_reaps_native_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """SCANNING: cancelling the startup future releases its real owned scanner process."""
    scanners: list[ClamScanner] = []
    cancelled: list[BaseProcess | ScannerProcess] = []
    # Observe the real constructor only; startup, IPC and native engines remain real.
    def observe(status_callback: Callable[[], None], *, workers: int) -> ClamScanner:
        scanner = ClamScanner(status_callback, workers=workers)
        scanners.append(scanner)
        return scanner
    monkeypatch.setattr("mailarchiver.__main__.ClamScanner", observe)
    def cancel() -> None:
        worker = scanners[0].process
        if not cancelled and worker is not None and worker.pid is not None and worker.is_alive():
            cancelled.append(worker)
            raise IngestInterrupted("suspend during scanner startup")
    try:
        with pytest.raises(IngestInterrupted, match="suspend during scanner startup"):
            start_ingest_scanner(cancel, 2)
        assert cancelled and all(not worker.is_alive() for worker in cancelled)
        assert all(scanner.process is None and scanner.runtime is None for scanner in scanners)
        assert all(scanner.startup_reader is None for scanner in scanners)
    finally:
        for scanner in scanners:
            scanner.__exit__()


def test_file_worker_pool_runs_no_more_than_requested_mailfiles() -> None:
    """Requirement: worker count bounds simultaneous source-file tasks, not message scans."""
    started: queue.Queue[int] = queue.Queue()
    release = threading.Event()
    stop = threading.Event()
    active = 0
    maximum_active = 0
    lock = threading.Lock()

    def process(item: int) -> None:
        nonlocal active, maximum_active
        with lock:
            active += 1
            maximum_active = max(maximum_active, active)
        started.put(item)
        assert release.wait(timeout=fail_after(5))
        with lock:
            active -= 1

    with ThreadPoolExecutor(max_workers=1) as scheduler:
        result = scheduler.submit(run_file_workers, range(6), 3, process, stop, lambda: None)
        first_wave = {started.get(timeout=fail_after(5)) for _ in range(3)}
        assert started.empty(), "A worker exceeded the held pool capacity"
        assert first_wave == {0, 1, 2}
        assert maximum_active == 3
        release.set()
        result.result(timeout=fail_after(5))

    assert stop.is_set() is False
    assert sorted([*first_wave, *(started.get_nowait() for _ in range(3))]) == list(range(6))


def test_framework_enforces_source_plugin_concurrency_by_key() -> None:
    """Requirement: source plug-ins declare limits while the framework owns thread scheduling."""
    stop = threading.Event()
    active: Counter[str] = Counter()
    maximum: Counter[str] = Counter()
    maximum_total = 0
    lock = threading.Lock()
    first_wave = threading.Barrier(3)

    def process(item: tuple[str, int]) -> None:
        nonlocal maximum_total
        key, number = item
        with lock:
            active[key] += 1
            maximum[key] = max(maximum[key], active[key])
            maximum_total = max(maximum_total, sum(active.values()))
        if (key, number) in {("account-a", 0), ("account-b", 0), ("account-b", 1)}:
            first_wave.wait(timeout=fail_after(5))
        with lock:
            active[key] -= 1

    items = [("account-a", number) for number in range(4)] + [("account-b", number) for number in range(4)]
    run_file_workers(
        items,
        4,
        process,
        stop,
        lambda: None,
        concurrency=lambda item: (item[0], 1 if item[0] == "account-a" else 2),
    )

    assert maximum == Counter({"account-b": 2, "account-a": 1})
    assert maximum_total == 3


def test_file_worker_pool_preserves_deferred_discovery_traceback() -> None:
    """Regression: a second-pass discovery error identifies its original failure site."""
    stop = threading.Event()

    def failing_discovery() -> Iterable[int]:
        yield 1
        raise PermissionError("source became unreadable")

    with pytest.raises(PermissionError, match="source became unreadable") as raised:
        run_file_workers(failing_discovery(), 1, lambda _item: None, stop, lambda: None)

    frames = traceback.extract_tb(raised.value.__traceback__)
    assert any(frame.name == "failing_discovery" for frame in frames)
    assert stop.is_set()


@pytest.mark.skipif(not hasattr(signal, "pthread_kill"), reason="POSIX thread-directed signals")
@pytest.mark.parametrize("wakeups", [True, False])
def test_interrupt_delivered_to_a_worker_thread_still_wakes_the_owner(tmp_path: Path, wakeups: bool) -> None:
    """macOS may deliver Ctrl-C to any thread; the owner must still acknowledge it at once."""
    release, interrupt = tmp_path / "release-worker", tmp_path / "interrupt-worker"
    script = textwrap.dedent("""
        import signal, sys, threading
        from concurrent.futures import _base
        from pathlib import Path
        from mailarchiver import __main__ as application
        from mailarchiver.__main__ import ProgressReporter, run_file_workers
        from mailarchiver.file_events import wait_for_path_state

        release, interrupt = map(Path, sys.argv[1:3])
        if sys.argv[3] == 'disabled':
            application.console_signal = lambda: None
        progress = ProgressReporter()
        interrupted = threading.Event()
        # Latch the real signal: handling it before the native wait must not bypass the wakeup check.
        signal.signal(signal.SIGINT, lambda *_args: interrupted.set())
        waiting = threading.Event()
        condition = None
        class ObservedCondition(threading.Condition):
            def wait(self, timeout=None):
                waiting.set()
                return super().wait(timeout)
        install = _base._create_and_install_waiters
        def install_observed_waiter(futures, return_when):
            global condition
            waiter = install(futures, return_when)
            condition = ObservedCondition(threading.Lock())
            waiter.event._cond = condition
            return waiter
        # Observe the actual condition wait; preserve its real locking and wakeup behavior.
        _base._create_and_install_waiters = install_observed_waiter
        def worker(_item):
            print('worker-ready', flush=True)
            assert waiting.wait(30), 'owner did not enter its condition wait'
            # Acquiring this lock proves Condition.wait installed its waiter and released it.
            with condition:
                print('owner-ready', flush=True)
                wait_for_path_state([interrupt], interrupt.exists, timeout=30)
                signal.pthread_kill(threading.get_ident(), signal.SIGINT)
            wait_for_path_state([release], release.exists, timeout=15)
        def acknowledged():
            progress.announce_interrupt()
            print('acknowledged', flush=True)
        def status():
            progress.refresh()
            if interrupted.is_set():
                raise KeyboardInterrupt
        try:
            run_file_workers([0], 1, worker, threading.Event(), status, on_interrupt=acknowledged)
        except KeyboardInterrupt:
            print('cleanup complete', flush=True)
            raise SystemExit(130)
    """)
    with CapturedCommand([sys.executable, "-c", script, str(release), str(interrupt),
                          "enabled" if wakeups else "disabled"]) as child:
        try:
            assert child.stdout.get(timeout=fail_after(30)).rstrip() == b"worker-ready"
            assert child.stdout.get(timeout=fail_after(30)).rstrip() == b"owner-ready"
            interrupt.touch()
            # A blocked queue wait fails in five seconds; the worker is still held for fifteen.
            if wakeups:
                assert child.stdout.get(timeout=fail_after(5)).rstrip() == b"acknowledged"
            else:
                # Negative control: without a wakeup, signal handling alone cannot pass the test.
                with pytest.raises(queue.Empty):
                    child.stdout.get(timeout=1)
            assert child.process.poll() is None, "worker exited before its cleanup was released"
            release.touch()
            if not wakeups:
                assert child.stdout.get(timeout=fail_after(5)).rstrip() == b"acknowledged"
            assert child.stdout.get(timeout=fail_after(10)).rstrip() == b"cleanup complete"
            result = child.finish(timeout=fail_after(10))
            assert result.returncode == 130
            assert result.stderr.count(b"**Interrupted. Shutting down") == 1
        finally:
            release.touch()


def test_interrupt_notice_precedes_worker_shutdown(tmp_path: Path) -> None:
    """Real SIGINT acknowledges immediately, even while a worker cannot yet finish."""
    release = tmp_path / "release-worker"
    script = INTERRUPT_SETUP + textwrap.dedent("""
        import sys, threading, time
        from pathlib import Path
        from mailarchiver.__main__ import ProgressReporter, run_file_workers

        release = Path(sys.argv[1])
        progress = ProgressReporter()
        def worker(_item):
            print('worker-ready', flush=True)
            from mailarchiver.file_events import wait_for_path_state
            wait_for_path_state([release], release.exists, timeout=15)
        try:
            run_file_workers([0], 1, worker, threading.Event(), progress.refresh,
                             on_interrupt=progress.announce_interrupt)
        except KeyboardInterrupt:
            progress.announce_interrupt()
            print('cleanup complete', flush=True)
            raise SystemExit(130)
    """)
    with CapturedCommand([sys.executable, "-c", script, str(release)]) as child:
        try:
            assert child.stdout.get(timeout=fail_after(10)).rstrip(b"\r\n") == b"worker-ready"
            child.interrupt()
            deadline = time.monotonic() + 2
            received = b""
            while b"**Interrupted. Shutting down" not in received:
                received += child.stderr.get(timeout=max(0.01, deadline - time.monotonic()))
                assert time.monotonic() <= deadline, "no immediate interrupt acknowledgement"
            assert child.process.poll() is None, "worker must still be blocked when the notice arrives"
            release.touch()
            result = child.finish(timeout=fail_after(10))
            assert result.returncode == 130
            assert b"cleanup complete" in result.stdout
            assert result.stderr.count(b"**Interrupted. Shutting down") == 1
        finally:
            release.touch()


def test_interrupt_notice_survives_dashboard_redraw(capsys: pytest.CaptureFixture[str]) -> None:
    """The first shutdown refresh must start below the notice instead of rewinding over it."""
    progress = ProgressReporter()
    progress.tty = True
    progress.start()
    capsys.readouterr()
    progress.announce_interrupt()
    progress.announce_interrupt()
    progress.refresh()
    output = capsys.readouterr().err
    assert output.count("**Interrupted. Shutting down…**") == 1
    assert "[shutting down]" in output
    assert not re.search(r"\x1b\[\d+A", output)


def test_numbered_worker_rows_are_main_rendered_without_wrapping(capsys: pytest.CaptureFixture[str]) -> None:
    """Regression: long worker paths do not scroll repeated dashboard headings."""
    progress = ProgressReporter(worker_count=2)
    progress.tty = True
    progress.terminal_columns = 64
    progress.start()

    producer = threading.Thread(
        name="mailfile_0",
        target=progress.record_worker,
        args=("ingesting", Path("/a/very/long/source/path/that/must/not/wrap/archive05.mbox"), 50, 100),
    )
    producer.start()
    producer.join()
    progress.refresh()

    output = capsys.readouterr().err
    assert "Thread  1: [ingesting]" in output
    assert "Thread  2: [idle]" in output
    assert "\x1b[8A" in output
    rendered = [part.split("\n", 1)[0] for part in output.split("\r\x1b[2K")[1:]]
    plain = [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in rendered]
    assert plain and all(len(line) <= progress.terminal_columns for line in plain)


def test_processor_recovery_publishes_live_activity_and_finished_jobs(tmp_path: Path) -> None:
    """Recovery progress: real processor work appears before completion, without inventing imported mail."""
    plugin(tmp_path, "gate", 'item.wait_for_files((item.archive.path,), lambda: not (not (item.archive.path / f"release-{item.job_id}").exists()))\nreturn ProcessingResult()', timeout=5)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        second = tmp_path / "second.eml"
        second.write_bytes(b"Subject: second\n\nother body")
        submit(database, archive, second, fingerprint(plugins))
        third = tmp_path / "third.eml"
        third.write_bytes(b"Subject: third\n\nthird body")
        submit(database, archive, third, fingerprint(plugins))
    (archive / "release-3").touch()
    started = datetime.now(UTC)
    status_file = IngestStatusFile(archive, new_status_id(started, 1, os.getpid()))
    progress = ProgressReporter(worker_count=2, status_file=status_file, archive=archive, run_pk=1, terminal=False)
    progress.refresh_interval = 0.0  # observe every refresh; throttling has its own test
    progress.set_phase("Processing saved mail", activity_kind="processing")
    snapshots = []
    partial_snapshots = []

    def record(item: ProcessingObject, processor: str, finished: bool, worker: int) -> None:
        progress.record_processing(item, processor, finished, worker)
        if (processor == "gate" and not finished) or (finished and worker == 1):
            progress.record_worker("ingesting", Path("derived-message"), 0, 0)

    def recover(_unused: int) -> None:
        try:
            with connect(archive) as database:
                run(database, plugins, workers=2, progress=record)
        finally:
            progress.finish_processing()

    def display() -> None:
        progress.display(None)
        status = read_ingest_history(archive).statuses[0]
        if status.processing_active and status.active_workers == 2 and all(worker.phase == "processing gate" for worker in status.workers):
            snapshots.append(status)
            (archive / "release-1").touch()
        elif status.processing_jobs_completed == 2 and status.active_workers == 1:
            partial_snapshots.append(status)
            (archive / "release-2").touch()

    run_file_workers([0], 1, recover, threading.Event(), display, signals=(progress.changed,))
    progress.finish("completed")
    assert snapshots
    active = snapshots[0]
    assert active.phase == "Processing saved mail"
    assert active.processing_job_id in (1, 2) and active.processing_jobs_completed == 0
    assert active.active_workers == 2 and active.workers[0].phase == "processing gate"
    assert active.workers[0].activity_unit == "jobs" and active.eta == "calculating"
    assert active.activity_kind == "processing"
    assert [worker.processing_jobs_completed for worker in active.workers] == [0, 0]
    assert all(worker.operation == "processing" for worker in active.workers)
    assert partial_snapshots and partial_snapshots[0].processing_active
    assert partial_snapshots[0].processing_job_id == 2 and partial_snapshots[0].processing_processor == "gate"
    assert [worker.processing_jobs_completed for worker in partial_snapshots[0].workers] == [2, 0]
    final = read_ingest_history(archive).statuses[0]
    assert final.processing_jobs_completed == 3 and not final.processing_active
    assert final.processing_job_id is final.processing_processor is None
    assert final.active_workers == 0 and final.workers[0].phase == "idle"
    assert [worker.processing_jobs_completed for worker in final.workers] == [2, 1]
    assert final.processed_messages == final.files_processed == final.counts.archived == 0


def test_saved_message_backlog_deduplicates_parts_and_tracks_unfinished_work(tmp_path: Path) -> None:
    """Desktop progress: count archived emails, including failed/blocked work, without counting future imports."""
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        items: list[ProcessingObject] = []
        for number, catalog_pk in enumerate((1, 2, None, 2)):
            source = tmp_path / f"message-{number}.eml"
            source.write_bytes(f"Subject: fixture {number}\n\nbody {number}\n".encode())
            message_id = submit(database, archive, source, "fixture")
            payload, = database.execute("SELECT item_json FROM jobs WHERE json_extract(item_json,'$.message_id')=?",
                                        (message_id,)).fetchone()
            item = ProcessingObject.model_validate_json(payload)
            items.append(item)
            with database:
                database.execute("INSERT INTO message_state(message_id,root_item_json,catalog_message_pk) VALUES(?,?,?)",
                                 (message_id, payload, catalog_pk))
        with database:
            database.execute("UPDATE jobs SET status='completed' WHERE json_extract(item_json,'$.message_id')<>?", (items[2].message_id,))
            enqueue(database, items[0].model_copy(update={"pipeline": "message"}), "fixture")
            parent, = database.execute("SELECT max(job_id) FROM jobs").fetchone()
            for part in (1, 2):
                enqueue(database, items[0].model_copy(update={"pipeline": "content", "part_path": (part,)}), "fixture", parent)
            database.execute("UPDATE jobs SET status='failed' WHERE job_id=?", (parent,))
            for item in (items[1], items[3]):
                enqueue(database, item.model_copy(update={"pipeline": "content"}), "fixture")
        assert saved_messages_remaining(database) == 2
        reporter = ProgressReporter(status_file=IngestStatusFile(archive, "ingest-remaining"),
                                    archive=archive, run_pk=1, terminal=False)
        reporter.refresh_interval = reporter.saved_count_min_interval = 0.0  # throttling has its own test
        reporter.track_saved_messages(lambda: saved_messages_remaining(database))
        reporter.set_phase("Processing saved mail", activity_kind="processing")
        assert read_ingest_history(archive).statuses[0].saved_messages_remaining == 2
        with database:
            database.execute("UPDATE jobs SET status='completed' WHERE json_extract(item_json,'$.message_id')=?",
                             (items[1].message_id,))
        assert saved_messages_remaining(database) == 2  # A second processing identity names the same archived email.
        with database:
            database.execute("UPDATE jobs SET status='completed' WHERE json_extract(item_json,'$.message_id')=?",
                             (items[3].message_id,))
        assert saved_messages_remaining(database) == 1
        reporter.refresh()
        assert read_ingest_history(archive).statuses[0].saved_messages_remaining == 1
        with database:
            database.execute("UPDATE jobs SET status='aborted' WHERE json_extract(item_json,'$.message_id')=?",
                             (items[0].message_id,))
        assert saved_messages_remaining(database) == 0
        reporter.finish("completed")  # Completion forces a final sample, without waiting another second.
        assert read_ingest_history(archive).statuses[0].saved_messages_remaining == 0
        assert database.execute("SELECT count(*) FROM jobs WHERE status='pending'").fetchone()[0] == 1


def test_concurrent_source_heartbeats_coalesce_real_backlog_queries(tmp_path: Path) -> None:
    """DESKTOP: a burst of source updates must not repeatedly scan the saved queue."""
    archive = tmp_path / "archive"
    source = tmp_path / "message.eml"
    source.write_bytes(b"Subject: fixture\n\nbody\n")
    with connect(archive, create=True) as database:
        message_id = submit(database, archive, source, "fixture")
        payload, = database.execute("SELECT item_json FROM jobs").fetchone()
        with database:
            database.execute("INSERT INTO message_state(message_id,root_item_json,catalog_message_pk) VALUES(?,?,1)",
                             (message_id, payload))
            database.executemany("INSERT INTO jobs(identity,item_json,registry_hash,status) VALUES(?,?,'fixture','pending')",
                                 ((f"queued-part-{number}", payload) for number in range(2048)))
        queries: list[str] = []
        def trace(statement: str) -> None:
            if "count(DISTINCT state.catalog_message_pk)" in statement:
                queries.append(statement)
        database.set_trace_callback(trace)
        progress = ProgressReporter(worker_count=1, terminal=False)
        progress.track_saved_messages(lambda: saved_messages_remaining(database))
        progress.begin_concurrent_processing()
        progress._sample_saved_count(100)
        for number in range(1, 101):
            progress.state.processed = number
            progress._sample_saved_count(100 + number / 1000)
        assert len(queries) == 1 and progress.state.saved_messages_remaining == 1
        progress._sample_saved_count(101.1)
        progress._sample_saved_count(102.2)  # No queue-relevant change since the sample.
        assert len(queries) == 2
        with database:
            database.execute("UPDATE jobs SET status='completed'")
        progress.state.source_files_total = 1
        progress.state.files_processed = 1
        progress._sample_saved_count(101.2)  # Last source finishes inside the throttle interval.
        assert len(queries) == 3 and progress.state.saved_messages_remaining == 0
        progress._sample_saved_count(102.3)
        assert len(queries) == 3
        progress._sample_saved_count(102.3, force=True)
        assert len(queries) == 4 and progress.state.saved_messages_remaining == 0


def test_progress_status_file_preserves_final_run_statistics(tmp_path: Path) -> None:
    """Requirement: one atomic JSON file retains each ingest's final typed statistics."""
    archive = tmp_path / "archive"
    started_at = datetime.now(UTC)
    status_file = IngestStatusFile(archive, new_status_id(started_at, 7, 1234))
    progress = ProgressReporter(
        worker_count=2,
        status_file=status_file,
        archive=archive,
        run_pk=7,
        source_roots=["/source/one", "/source/two"],
        started_at=started_at,
    )
    progress.tty = False
    progress.start()
    progress.finish_inventory(SourceInventory(file_count=1, byte_count=100))

    def produce() -> None:
        progress.record_worker("ingesting", "/source/one/mailbox.mbox", 80, 100)
        progress.record_disposition("archived")
        progress.record_file_complete("/source/one/mailbox.mbox", 100)

    producer = threading.Thread(name="mailfile_0", target=produce)
    producer.start()
    producer.join()
    progress.finish("completed")

    history = read_ingest_history(archive)
    assert history.errors == []
    assert len(history.statuses) == 1
    status = history.statuses[0]
    assert status.state == "completed"
    assert status.run_pk == 7
    assert status.source_roots == ["/source/one", "/source/two"]
    assert status.files_processed == 1
    assert status.bytes_processed == 100
    assert status.counts.archived == 1
    assert status.completed_at is not None
    assert status.workers[0].phase == "idle"


def test_status_history_retains_prior_runs_and_reports_corruption(tmp_path: Path) -> None:
    """Requirement: starting a later ingest neither replaces nor hides prior run evidence."""
    archive = tmp_path / "archive"
    for run_pk in (1, 2):
        started_at = datetime.now(UTC)
        status_file = IngestStatusFile(archive, new_status_id(started_at, run_pk, 1234))
        progress = ProgressReporter(
            status_file=status_file,
            archive=archive,
            run_pk=run_pk,
            started_at=started_at,
        )
        progress.tty = False
        progress.start()
        progress.finish("completed")
    (archive / "status" / "ingest-corrupt.json").write_text("not JSON", encoding="utf-8")

    history = read_ingest_history(archive)

    assert [status.run_pk for status in history.statuses] == [2, 1]
    assert [error.filename for error in history.errors] == ["ingest-corrupt.json"]


def test_status_history_marks_an_abandoned_running_snapshot_stale(tmp_path: Path) -> None:
    """Requirement: the UI cannot present an expired heartbeat as a live ingest."""
    archive = tmp_path / "archive"
    started_at = datetime(2026, 8, 29, 12, tzinfo=UTC)
    status_file = IngestStatusFile(archive, new_status_id(started_at, 1, 1234))
    progress = ProgressReporter(
        status_file=status_file,
        archive=archive,
        run_pk=1,
        started_at=started_at,
    )
    progress.tty = False
    progress.start()
    status = read_ingest_history(
        archive, now=datetime(2026, 8, 29, 12, 0, 1, tzinfo=UTC)
    ).statuses[0]
    assert status.state == "running"
    # An old timestamp alone cannot mark this still-running producer stale.
    assert status.effective(started_at + timedelta(days=1)).state == "running"
    with subprocess.Popen([sys.executable, "-c", "pass"]) as producer:
        producer.wait(timeout=fail_after(5))
    status_file.write(status.model_copy(update={"state": "running", "updated_at": started_at,
                                               "process_id": producer.pid}))

    expired = read_ingest_history(
        archive, now=datetime(2026, 8, 29, 12, 0, 6, tzinfo=UTC)
    ).statuses[0]

    assert expired.state == "stale"
    assert expired.phase == "status heartbeat lost"


def test_status_progress_without_terminal(tmp_path: Path) -> None:
    """Requirement: windowed GUI progress writes status without any terminal output."""
    from mailarchiver.ingest_status import IngestStatusFile, read_ingest_history

    archive = tmp_path / "archive"
    archive.mkdir()
    status = IngestStatusFile(archive, "ingest-windowed-test")
    reporter = ProgressReporter(status_file=status, archive=archive, run_pk=1, terminal=False)
    reporter.start()
    reporter.finish("completed")
    assert reporter.output is None
    assert read_ingest_history(archive).statuses[0].state == "completed"


def test_rapid_refreshes_are_throttled_but_phase_changes_render(capsys: pytest.CaptureFixture[str]) -> None:
    """Requirement (#202): per-message refreshes must not each re-render, rewrite the
    status file, or recount saved work; phase changes and the final state still render."""
    progress = ProgressReporter(worker_count=1)
    progress.tty = False
    counts: list[int] = []
    progress.start()
    progress.set_phase("Processing message bodies and attachments", activity_kind="processing")
    progress.track_saved_messages(lambda: counts.append(1) or 7)
    try:
        for _ in range(500):
            progress.refresh()
        progress.set_phase("verifying archived messages")
    finally:
        progress.finish("completed")
    lines = capsys.readouterr().err.splitlines()
    assert len([line for line in lines if line.startswith("Processing message bodies")]) < 10
    assert any(line.startswith("verifying archived messages") for line in lines)
    assert any(line.startswith("completed") for line in lines)
    assert len(counts) < 10
