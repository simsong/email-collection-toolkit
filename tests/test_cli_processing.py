# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
"""Production CLI requirements: durable phases, exact child bytes, evidence and rank routing."""
from __future__ import annotations

import hashlib
from collections.abc import Generator
from contextlib import closing
import ctypes
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from mailarchiver.file_events import wait_for_path_state
from mailarchiver.layout import mbox_directory
from mailarchiver.standalone_verify import verify_archive
from mailarchiver.pst_source import ImportActivity, ImportReceipt, PstSettings
from mailarchiver.plugin_api import MailContainer, ProgressEvent, SourceSpec
from mailarchiver.plugin_loader import load_plugins
from mailarchiver.processing.builtin import QUARANTINE_UNKNOWN_DATE
from mailarchiver.__main__ import processor_statistics_table
from mailarchiver.processing.api import PluginStatistics
from e2e_tests.eicar_fixture import EICAR_PIECES
from mailarchiver.archive_config import ArchiveConfig, load_archive_config, save_archive_config
from mailarchiver.plugin_configuration import ConfigValues
from mailarchiver.document_options import DocumentOptions
from mailarchiver.owner_rules import OwnerRules
from mailarchiver.writer_lock import WriterLease
from tests.test_end_to_end import mailbox_message_bytes
from tests.deadlines import fail_after


# Real services, subprocesses or whole imports: run in the full CI tier only (make check-tests).
pytestmark = pytest.mark.slow

def test_pst_activity_counter_renews_without_growing_output() -> None:
    """ACQUISITION: fixed-size progress changes renew liveness; repeated counters do not."""
    activity = ImportActivity(deadline=60)
    assert not activity.observe(20, (0, 0), 60, work_counter=1)
    assert activity.deadline == 80
    assert not activity.observe(75, (0, 0), 60, work_counter=2)
    assert activity.deadline == 135
    assert activity.observe(135, (0, 0), 60, work_counter=2)


def cli(archive: Path, *arguments: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive), *arguments],
                            capture_output=True, text=True, check=False, timeout=timeout)
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def configure(archive: Path, name: str, values: ConfigValues) -> None:
    config = load_archive_config(archive)
    config.plugins[name] = values
    save_archive_config(archive, config)


def ingest(tmp_path: Path, raw: bytes, *arguments: str) -> tuple[Path, Path]:
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    archive = tmp_path / "archive"
    cli(archive, "ingest", "--no-scan", "--owner-names-file", str(owners), *arguments, str(source))
    return archive, source


HEADER = (b"From: Sender <sender@lab.example.ac.uk>\r\nTo: owner@example.test\r\n"
          b"Date: Tue, 02 Jan 2024 10:00:00 +0000\r\nMessage-ID: <parent@example.test>\r\n"
          b"Subject: Parent\r\nMIME-Version: 1.0\r\n")


def test_cli_extra_archive_file_warns_and_completes_import(tmp_path: Path) -> None:
    """ARCHIVE: a real CLI import exits successfully with a warning and never changes an editor backup."""
    archive, source = ingest(tmp_path, HEADER + b"\r\noriginal\r\n")
    extra = archive / "data/mbox/#INFECTED1.mbox#"
    extra.write_bytes(b"synthetic editor backup\n")
    result = cli(archive, "ingest", "--no-scan", str(source))
    assert "Warning: Extra file detected: data/mbox/#INFECTED1.mbox#" in result.stderr
    assert "Traceback" not in result.stderr
    assert extra.read_bytes() == b"synthetic editor backup\n"
    assert "#INFECTED1.mbox#" not in (archive / "manifest-sha256.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("relationship", ["source-is-destination", "source-parent", "source-child", "symlink"])
def test_shared_ingest_rejects_source_destination_overlap_before_writes(tmp_path: Path, relationship: str) -> None:
    """SOURCES: CLI and desktop admission share the same source-preservation boundary."""
    from mailarchiver.__main__ import IngestRequest, run_ingest
    archive = tmp_path / "archive"
    archive.mkdir()
    raw = HEADER + b"\r\noriginal\r\n"
    message = archive / "source.eml"
    message.write_bytes(raw)
    source = archive if relationship == "source-is-destination" else tmp_path if relationship == "source-parent" else message
    if relationship == "symlink":
        source = tmp_path / "alias"
        try:
            source.symlink_to(archive, target_is_directory=True)
        except OSError:
            pytest.skip("creating a directory symlink requires unavailable host privileges")
    before = {path.relative_to(archive): path.read_bytes() for path in archive.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match="separate source and archive"):
        run_ingest(IngestRequest(archive=archive, roots=[str(source)], scan_policy="not-scanned"), terminal=False)
    assert {path.relative_to(archive): path.read_bytes() for path in archive.rglob("*") if path.is_file()} == before


def test_pst_timeout_tracks_inactivity_in_either_stream() -> None:
    """ACQUISITION: progress extends extraction beyond its original deadline; silence expires."""
    activity = ImportActivity(deadline=60)
    assert not activity.observe(59, (1, 0), 60)
    assert not activity.observe(118, (1, 100), 60)
    assert not activity.observe(177, (2, 100), 60)
    assert not activity.observe(236, (2, 100), 60)
    assert activity.observe(237, (2, 100), 60)


def test_pst_supervisor_kills_silent_producer_and_retains_receipt(tmp_path: Path) -> None:
    """ACQUISITION: the real PST supervisor kills and reaps a stalled configured producer."""
    producer = tmp_path / "silent.pst"
    producer.write_text(
        "# This synthetic producer runs under the configured Python executable.\n"
        "# Its PST suffix enters the ordinary external-importer supervision path.\n"
        "# A PID marker proves the child started before the inactivity check.\n"
        "# It then remains silent beyond the host's extraction deadline.\n"
        "# The completion marker distinguishes natural exit from termination.\n"
        "# It uses only pytest-owned files and never changes a mail store.\n"
        "import os\nfrom pathlib import Path\nimport time\n"
        "Path(__file__).with_suffix('.pid').write_text(str(os.getpid()), encoding='ascii')\n"
        "__import__('threading').Event().wait()\n"
        "Path(__file__).with_suffix('.completed').write_text('natural exit', encoding='ascii')\n",
        encoding="utf-8")
    original = producer.read_bytes()
    archive = tmp_path / "archive"
    archive.mkdir()
    settings = PstSettings(executable=sys.executable, timeout_seconds=1)
    configure(archive, "pst", settings.model_dump(mode="json"))
    registry = load_plugins(archive=archive, scan_policy="not-scanned")
    source = next(item.implementation for item in registry.sources if item.manifest.kind == "file-folder")
    container, = (item for item in source.discover(SourceSpec(locator=str(producer))) if isinstance(item, MailContainer))
    events = source.messages(container, None)
    assert isinstance(events, Generator)
    with closing(events):
        assert isinstance(next(events), ProgressEvent)
        marker = producer.with_suffix(".pid")
        wait_for_path_state([marker], lambda: marker.exists() and bool(marker.stat().st_size), timeout=fail_after(10))
        assert marker.exists() and marker.stat().st_size, "Configured producer did not start"
        pid = int(marker.read_text(encoding="ascii"))
        if sys.platform == "win32":
            native = ctypes.WinDLL("kernel32", use_last_error=True)
            native.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            native.OpenProcess.restype = ctypes.c_void_p
            native.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            native.WaitForSingleObject.restype = ctypes.c_uint32
            native.CloseHandle.argtypes = [ctypes.c_void_p]
            handle = native.OpenProcess(0x100000, False, pid)
            assert handle
            try:
                with pytest.raises(TimeoutError, match="PST importer timeout"):
                    list(events)
                assert native.WaitForSingleObject(handle, 5000) == 0
            finally:
                native.CloseHandle(handle)
        else:
            with pytest.raises(TimeoutError, match="PST importer timeout"):
                list(events)
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
    path, = (archive / "processing-pst").glob("*/receipt.json")
    receipt = ImportReceipt.model_validate_json(path.read_text(encoding="utf-8"))
    assert receipt.exit_code is not None and receipt.exit_code != 0 and receipt.emitted == 0
    assert receipt.source_sha256 == hashlib.sha256(original).hexdigest()
    assert path.with_name("output.mboxrd").read_bytes() == b""
    assert not producer.with_suffix(".completed").exists() and producer.read_bytes() == original


def test_single_mbox_parallel_admission_preserves_bytes_and_date_order(tmp_path: Path) -> None:
    """ACQUISITION: read-ahead retains source-order date fallback and idempotence."""
    source = tmp_path / "recovered.mboxrd"
    first = HEADER + b"\r\nFirst\r\n"
    second = HEADER.replace(b"Date: Tue, 02 Jan 2024 10:00:00 +0000\r\n", b"") + b"\r\nSecond\r\n"
    source.write_bytes(b"From pst-importer Tue Jan  2 10:00:00 2024\n" + first + b"\n"
                       b"From pst-importer Tue Jan  2 10:00:00 2024\n" + second + b"\n")
    original = source.read_bytes()
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    archive = tmp_path / "archive"
    for _attempt in range(2):
        cli(archive, "ingest", "--no-scan", "--workers", "3", "--defer-content",
            "--owner-names-file", str(owners), str(source))
    with sqlite3.connect(archive / "archive.sqlite3") as database:
        assert database.execute("SELECT date_utc FROM messages ORDER BY message_pk").fetchall() == [
            ("2024-01-02T10:00:00+00:00",), ("2024-01-02T10:00:00+00:00",)]
    assert mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox") == [first, second]
    assert source.read_bytes() == original
    assert not verify_archive(archive)


@pytest.mark.parametrize("signature", [
    b"(" * 1200 + b"person@example.test" + b")" * 1200,
    b"group:" * 1200 + b"person@example.test" + b";" * 1200,
])
def test_signature_address_parser_recursion_preserves_mail_and_finishes_content(tmp_path: Path, signature: bytes) -> None:
    """PROCESSING: recursive signature groups/comments cannot abort derived processing."""
    raw = HEADER + b"Content-Type: text/plain\r\n\r\n-- \n" + signature + b"\n"
    archive, source = ingest(tmp_path, raw, "--defer-content")
    cli(archive, "process", "--workers", "3")
    status = json.loads(cli(archive, "processing-status").stdout)
    assert status["failed"] == 0 and status["pending"] == 0
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        row = database.execute("SELECT result_json FROM invocations WHERE kind='identity-evidence' AND status='completed' "
                               "AND result_json LIKE '%signature address%'").fetchone()
        assert row is not None
        result = json.loads(row[0])
        assert any(entry['address'] == "person@example.test" and entry['kind'] == "signature" for entry in result['evidence'])
    assert source.read_bytes() == raw and not verify_archive(archive)


def test_content_failure_reports_after_unrelated_messages_finish(tmp_path: Path) -> None:
    """PROCESSING: an unsuccessful derived job cannot starve subsequent saved mail."""
    from tests.test_processing import plugin

    root = tmp_path / "plugins"
    plugin(root, "content-failure", 'if b"bad-body" in item.message_ref.path.read_bytes():\n'
           '    raise ValueError("fixture derived failure")\nreturn ProcessingResult()')
    manifest = root / "processors/content-failure/plugin.toml"
    manifest.write_text(manifest.read_text().replace('pipeline="ingest"', 'pipeline="content"'))
    source = tmp_path / "source"
    source.mkdir()
    for number, body in enumerate((b"bad-body", b"searchablegoodbody", b"latergoodbody")):
        (source / f"{number}.eml").write_bytes(HEADER + b"\r\n" + body)
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    archive = tmp_path / "archive"
    cli(archive, "ingest", "--no-scan", "--workers", "1", "--defer-content",
        "--owner-names-file", str(owners), "--plugin-dir", str(root), str(source))
    failed = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive),
                             "process", "--workers", "1"], capture_output=True, text=True, check=False, timeout=fail_after(60))
    assert failed.returncode != 0 and "fixture derived failure" in failed.stderr
    status = json.loads(cli(archive, "processing-status").stdout)
    assert status["failed"] == 1 and status["pending"] == 0
    from mailarchiver.gui_service import search_page
    assert len(search_page(archive, "searchablegoodbody").results) == 1
    assert len(search_page(archive, "latergoodbody").results) == 1
    assert not verify_archive(archive)


def test_statistics_table_aligns_counts_and_preserves_unavailable_timings() -> None:
    """PROCESSING: cumulative counts stay paired with timings, including errors and no samples."""
    statistics = (
        PluginStatistics(kind="clamav", invocations=2262, errors=7, timeouts=2,
                         shortest=0.001, longest=123.456, average=0.002, total=300.5),
        PluginStatistics(kind="attached-message", invocations=0, errors=0, timeouts=0,
                         shortest=None, longest=None, average=None, total=0),
    )
    title, header, separator, scanned, unused = processor_statistics_table(statistics).splitlines()
    assert title == "Processor statistics (cumulative archive history)"
    assert header.split() == ["Processor", "Calls", "Errors", "Timeouts", "Min", "Max", "Mean", "Total"]
    assert scanned.split() == ["clamav", "2262", "7", "2", "0.001s", "123.456s", "0.002s", "300.500s"]
    assert unused.split() == ["attached-message", "0", "0", "0", "n/a", "n/a", "n/a", "n/a"]
    ends = [match.end() for match in re.finditer(r"\S+", header)][1:]
    assert [match.end() for match in re.finditer(r"\S+", scanned)][1:] == ends
    assert [match.end() for match in re.finditer(r"\S+", unused)][1:] == ends
    assert len(separator) == len(header)


def test_cli_emits_statistics_table_on_stderr(tmp_path: Path) -> None:
    """PROCESSING: a real CLI import prints a table while status stays machine-readable JSON."""
    source = tmp_path / "source.eml"
    source.write_bytes(HEADER + b"\r\nBody\r\n")
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n", encoding="utf-8")
    archive = tmp_path / "archive"
    result = cli(archive, "ingest", "--no-scan", "--owner-names-file", str(owners), str(source))
    title = "Processor statistics (cumulative archive history)"
    table = result.stderr.split(title + "\n", 1)[1].splitlines()
    assert table[0].split() == ["Processor", "Calls", "Errors", "Timeouts", "Min", "Max", "Mean", "Total"]
    rows = {row.split()[0]: row.split()[1:] for row in table[2:] if len(row.split()) == 8}
    assert rows["file-message"][:3] == ["1", "0", "0"]
    status = json.loads(cli(archive, "processing-status").stdout)
    assert status["failed"] == 0 and status["pending"] == 0


def test_cli_reprocess_preserves_new_owner_defaults_and_old_processing_policy(tmp_path: Path) -> None:
    """Replays use recorded ingest rules without replacing later document settings."""
    raw = HEADER + b"Content-Type: text/plain\r\n\r\nOriginal body\r\n"
    archive, source = ingest(tmp_path, raw, "--defer-content")
    edited = OwnerRules(include=["sender@lab.example.ac.uk"], exclude=["other@example.test"])
    with WriterLease.acquire(archive, str(archive), "fixture settings edit", "owner-defaults", "test") as lease:
        DocumentOptions(archive).save(edited, lease)
    config = (archive / "config.yaml").read_bytes()
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        policy = database.execute("SELECT value FROM processing_settings WHERE name='policy'").fetchone()[0]
    for arguments in [("process",), ("process", "--reprocess")]:
        cli(archive, *arguments)
        assert (archive / "config.yaml").read_bytes() == config
        assert DocumentOptions(archive).defaults() == edited
        with sqlite3.connect(archive / "processing.sqlite3") as database:
            assert database.execute("SELECT value FROM processing_settings WHERE name='policy'").fetchone()[0] == policy
        with sqlite3.connect(archive / "archive.sqlite3") as database:
            assert database.execute("SELECT category FROM messages").fetchall() == [("Archive",)]
    assert source.read_bytes() == raw
    assert mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox") == [raw]
    assert not verify_archive(archive)


def test_normal_processing_ignores_old_file_hashes_and_changed_settings(tmp_path: Path) -> None:
    """Only explicit replay may invalidate completed jobs, identity edits or searchable content."""
    archive, source = ingest(tmp_path, HEADER + b"\r\nsavedsearchtoken\r\n")
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        database.execute("INSERT OR REPLACE INTO processing_settings VALUES('configuration','old-source-fingerprint')")
        database.execute("UPDATE jobs SET registry_hash='old-file-hash'")
        database.execute("UPDATE persons SET canonical_name='Curator name',manual=1 WHERE person_id=(SELECT min(person_id) FROM persons)")
        jobs = database.execute("SELECT * FROM jobs ORDER BY job_id").fetchall()
        invocations = database.execute("SELECT * FROM invocations ORDER BY invocation_id").fetchall()
        people = database.execute("SELECT * FROM persons ORDER BY person_id").fetchall()
        request = database.execute("SELECT value FROM processing_settings WHERE name='request'").fetchone()[0]
    with sqlite3.connect(archive / "search.sqlite3") as database:
        searchable = database.execute("SELECT * FROM message_fts").fetchall()
    configure(archive, "text-index", {"max_text_bytes": 1024})
    source.unlink()
    cli(archive, "process")
    with sqlite3.connect(archive / "processing.sqlite3") as database:
        assert database.execute("SELECT * FROM jobs ORDER BY job_id").fetchall() == jobs
        assert database.execute("SELECT * FROM invocations ORDER BY invocation_id").fetchall() == invocations
        assert database.execute("SELECT * FROM persons ORDER BY person_id").fetchall() == people
        assert database.execute("SELECT value FROM processing_settings WHERE name='request'").fetchone()[0] == request
    with sqlite3.connect(archive / "search.sqlite3") as database:
        assert database.execute("SELECT * FROM message_fts").fetchall() == searchable
    assert not verify_archive(archive)


def test_cli_deferred_content_resume_and_manual_evidence(tmp_path: Path) -> None:
    """Headers are available after ingest; resumable signatures merge subdomains and preserve edits."""
    raw = HEADER + b"Content-Type: text/plain; charset=utf-8\r\n\r\nHello\r\n-- \r\nother@dept.example.ac.uk\r\n"
    archive, source = ingest(tmp_path, raw, "--defer-content")
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT address FROM addresses ORDER BY address").fetchall() == [
            ("owner@example.test",), ("sender@lab.example.ac.uk",)]
        assert db.execute("SELECT count(*) FROM invocations WHERE kind='mime'").fetchone() == (0,)
        db.execute("UPDATE persons SET canonical_name='Manual Sender',manual=1 WHERE canonical_name='Sender'")
    pending = json.loads(cli(archive, "processing-status").stdout)
    assert pending["pending"] == 1 and pending["failed"] == 0
    source.unlink()
    cli(archive, "process", "--max-jobs", "1")
    assert json.loads(cli(archive, "processing-status").stdout)["pending"] > 0
    cli(archive, "process")
    assert json.loads(cli(archive, "processing-status").stdout)["pending"] == 0
    entries = json.loads(cli(archive, "identities", "addresses", "--domain", "example.ac.uk", "--start", "2024-01-02", "--end", "2024-01-02").stdout)
    assert len(entries) == 2
    assert sorted((entry["messages"], entry["signature_messages"]) for entry in entries) == [(0, 1), (1, 0)]
    assert json.loads(cli(archive, "identities", "addresses", "--start", "2025-01-01").stdout) == []
    sender = next(entry for entry in entries if entry["canonical_name"] == "Manual Sender")
    other = next(entry for entry in entries if entry["address"].startswith("other@"))
    cli(archive, "identities", "merge-person", "--subject", str(other["person_id"]), "--target", str(sender["person_id"]))
    orgs = json.loads(cli(archive, "identities", "organizations").stdout)
    for org in orgs:
        cli(archive, "identities", "affiliate", "--subject", str(sender["person_id"]), "--target", str(org["organization_id"]), "--start", "2020-01-01")
    cli(archive, "process", "--reprocess", "--max-jobs", "1")
    with sqlite3.connect(archive / "search.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM message_fts").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM attachment_fts").fetchone() == (0,)
    cli(archive, "process")
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT name FROM organizations ORDER BY name").fetchall() == [("example.ac.uk",), ("example.test",)]
        assert db.execute("SELECT count(*) FROM addresses WHERE address='other@dept.example.ac.uk'").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM persons WHERE canonical_name='Manual Sender' AND manual=1").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM invocations WHERE kind='clamav'").fetchone() == (1,)
        assert db.execute("SELECT DISTINCT start_date,end_date FROM affiliations WHERE manual=0").fetchall() == [
            ("2024-01-02T10:00:00+00:00", "2024-01-02T10:00:00+00:00")]
        assert db.execute("SELECT count(*) FROM affiliations WHERE manual=1 AND start_date='2020-01-01' AND end_date IS NULL").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM person_addresses WHERE person_id=?", (sender["person_id"],)).fetchone() == (2,)
    assert mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox") == [raw]
    assert not verify_archive(archive)


def test_cli_html_preferred_to_rtf_and_attachment_scope(tmp_path: Path) -> None:
    """HTML fallback is synthetic; a plain attachment must not suppress body conversion."""
    raw = HEADER + (b'Content-Type: multipart/mixed; boundary="mix"\r\n\r\n'
        b'--mix\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>htmltoken</p>\r\n'
        b'--mix\r\nContent-Type: text/rtf\r\n\r\n{\\rtf1 rtftoken}\r\n'
        b'--mix\r\nContent-Type: text/plain\r\nContent-Disposition: attachment; filename="note.txt"\r\n\r\nattachmenttoken\r\n'
        b'--mix--\r\n')
    archive, source = ingest(tmp_path, raw, "--index-attachments")
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        parts = db.execute("SELECT scope,synthetic,text FROM content_parts ORDER BY scope").fetchall()
        assert parts == [("attachment", 0, "attachmenttoken"), ("body", 1, "htmltoken")]
    with sqlite3.connect(archive / "search.sqlite3") as db:
        content = db.execute("SELECT content FROM message_fts").fetchone()[0]
        attachment_content = db.execute("SELECT content FROM attachment_fts").fetchone()[0]
        assert "htmltoken" in content and "rtftoken" not in content and "attachmenttoken" not in content
        assert "attachmenttoken" in attachment_content
    assert source.read_bytes() == raw
    assert mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox") == [raw]
    assert not verify_archive(archive)


@pytest.mark.parametrize("dated", [True, False])
def test_cli_attached_message_is_deduplicated_first_class_message(tmp_path: Path, dated: bool) -> None:
    """Attached RFC 5322 bytes become a searchable tagged message with parent path and inherited scan."""
    child = (b"From: child@sub.example.test\r\nTo: owner@example.test\r\n"
             b"Message-ID: <child@example.test>\r\nDate: Wed, 03 Jan 2024 12:00:00 +0000\r\n"
             b"Subject: Child\r\n\r\nchildtoken\r\n")
    if not dated:
        child = child.replace(b"Date: Wed, 03 Jan 2024 12:00:00 +0000\r\n", b"")
    raw = HEADER + (b'Content-Type: multipart/mixed; boundary="mix"\r\n\r\n'
        b'--mix\r\nContent-Type: text/plain\r\n\r\nparenttoken\r\n'
        b'--mix\r\nContent-Type: message/rfc822\r\nContent-Disposition: attachment; filename="child.eml"\r\n\r\n'
        + child + b'\r\n--mix--\r\n')
    archive, source = ingest(tmp_path, raw)
    child_hash = hashlib.sha256(child).hexdigest()
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT parent_message_id,part_path FROM occurrences WHERE message_id=?", (child_hash,)).fetchall() == [
            (hashlib.sha256(raw).hexdigest(), "[2]")]
        assert db.execute("SELECT name,background_color FROM tags JOIN message_tags USING(tagid) WHERE message_id=?", (child_hash,)).fetchone() == ("attachment", "#f2f2f2")
        assert db.execute("SELECT scan_status FROM message_state WHERE message_id=?", (child_hash,)).fetchone() == ("not-scanned",)
        assert db.execute("SELECT count(*) FROM invocations WHERE kind='clamav'").fetchone() == (1,)
    source.write_bytes(child)
    cli(archive, "ingest", "--no-scan", "--owner-names-file", str(tmp_path / "owners.txt"), str(source))
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM occurrences WHERE message_id=?", (child_hash,)).fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM invocations WHERE kind='clamav'").fetchone() == (1,)
    assert set(mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox")) == {raw, child}
    assert not verify_archive(archive)


@pytest.mark.parametrize("scan_flag", ["--no-scan", "--clamav"])
def test_cli_pst_partial_import_preserves_evidence_and_valid_records(tmp_path: Path, scan_flag: str) -> None:
    """Real Rust importer partial failure retains its tail and files prior complete records once."""
    fixture = Path(__file__).resolve().parents[1] / "rust/mct-importer/tests/fixtures/mail.pst"
    source = tmp_path / "mail.pst"
    source.write_bytes(fixture.read_bytes())
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    archive = tmp_path / "archive"
    command = [sys.executable, "-m", "mailarchiver", "--archive", str(archive), "ingest",
               scan_flag, "--owner-names-file", str(owners), str(source)]
    for _attempt in range(2):
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=fail_after(60))
        assert result.returncode != 0 and "PST extraction incomplete" in result.stderr
        with sqlite3.connect(archive / "archive.sqlite3") as db:
            assert db.execute("SELECT count(*) FROM messages").fetchone() == (11,)
    if scan_flag == "--clamav":
        with sqlite3.connect(archive / "processing.sqlite3") as db:
            assert db.execute("SELECT count(*) FROM message_state WHERE scan_status='clean'").fetchone() == (11,)
            for (payload,) in db.execute("SELECT result_json FROM invocations WHERE kind='clamav'"):
                scan = json.loads(payload)["scan"]
                assert scan["engine_version"] is None and scan["signature_version"] is None
    receipts = list((archive / "processing-pst").glob("*/receipt.json"))
    assert len(receipts) == 2
    for path in receipts:
        receipt = ImportReceipt.model_validate_json(path.read_text())
        assert receipt.emitted == 11 and receipt.exit_code == 1
        assert receipt.source_sha256 == hashlib.sha256(fixture.read_bytes()).hexdigest()
        assert path.with_name("output.mboxrd").exists()
        assert "errors=2" in path.with_name("stderr.txt").read_text()
        counter = path.with_name("activity.bin").read_bytes()
        assert len(counter) == 8 and int.from_bytes(counter, "little") > 0
    cli(archive, "process", "--phase", "content")
    assert source.read_bytes() == fixture.read_bytes()
    assert not verify_archive(archive)


def test_cli_infected_undated_message_quarantines_before_metadata(tmp_path: Path) -> None:
    """A real positive ClamAV scan files exact bytes without a usable date and aborts later plugins."""
    source = tmp_path / "undated.eml"
    raw = b"From: fixture@example.test\nMessage-ID: <infected-undated@example.test>\n\n" + b"".join(EICAR_PIECES) + b"\n"
    source.write_bytes(raw)
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    archive = tmp_path / "archive"
    cli(archive, "ingest", "--clamav", "--owner-names-file", str(owners), str(source))
    assert mailbox_message_bytes(mbox_directory(archive) / "INFECTED1.mbox") == [raw]
    with sqlite3.connect(archive / "archive.sqlite3") as db:
        assert db.execute("SELECT category,date_source FROM messages").fetchone() == ("INFECTED", QUARANTINE_UNKNOWN_DATE)
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT kind,status FROM invocations").fetchall() == [("clamav", "completed")]
        assert db.execute("SELECT scan_status FROM message_state").fetchone() == ("infected",)
        evidence = json.loads(db.execute("SELECT result_json FROM invocations").fetchone()[0])["scan"]
        assert evidence["engine_version"] and evidence["signature_version"] and "Eicar" in evidence["detail"]
    with sqlite3.connect(archive / "search.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM message_fts").fetchone() == (0,)
    assert source.read_bytes() == raw
    assert not verify_archive(archive)


@pytest.mark.parametrize("content_type,processor", [("text/html", "html-text"), ("text/rtf", "rtf-text"), ("text/plain", "text-index")])
def test_cli_attachment_text_bound_preserves_bytes(tmp_path: Path, content_type: str, processor: str) -> None:
    """Over-limit extraction remains failed and can resume after raising the limit."""
    raw = HEADER + (f'Content-Type: {content_type}\r\nContent-Disposition: attachment; filename="large.txt"\r\n\r\n' + "x" * 128 + "\r\n").encode()
    archive, _source = ingest(tmp_path, raw, "--defer-content")
    configure(archive, processor, {"max_text_bytes": 32})
    failed = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive), "process"],
                            capture_output=True, text=True, check=False, timeout=fail_after(30))
    assert failed.returncode != 0 and "original content retained" in failed.stderr
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM content_parts").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM jobs WHERE status='failed'").fetchone()[0] > 0
    configure(archive, processor, {"max_text_bytes": 1024})
    cli(archive, "process")
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM content_parts").fetchone() == (1,)
    assert mailbox_message_bytes(mbox_directory(archive) / "2024-Archive1.mbox") == [raw]
    assert not verify_archive(archive)


def test_cli_failed_reprocessing_removes_stale_search_content(tmp_path: Path) -> None:
    """Explicit replay must clear stale FTS data even if a new extraction setting fails."""
    raw = HEADER + (b'Content-Type: multipart/mixed; boundary="mix"\r\n\r\n'
        b'--mix\r\nContent-Type: text/plain\r\n\r\nstalebodytoken\r\n'
        b'--mix\r\nContent-Type: text/plain\r\nContent-Disposition: attachment\r\n\r\nstaleattachmenttoken\r\n--mix--\r\n')
    archive, _source = ingest(tmp_path, raw, "--index-attachments")
    with sqlite3.connect(archive / "search.sqlite3") as db:
        assert "stalebodytoken" in db.execute("SELECT content FROM message_fts").fetchone()[0]
        assert "staleattachmenttoken" in db.execute("SELECT content FROM attachment_fts").fetchone()[0]
    configure(archive, "text-index", {"max_text_bytes": 0})
    result = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive), "process", "--reprocess"],
                            capture_output=True, text=True, check=False, timeout=fail_after(60))
    assert result.returncode != 0 and "plugins.text-index.max_text_bytes" in result.stderr
    assert "Repair config.yaml" in result.stderr and "Traceback" not in result.stderr
    with sqlite3.connect(archive / "search.sqlite3") as db:
        assert all("stalebodytoken" not in row[0] for row in db.execute("SELECT content FROM message_fts"))
        assert db.execute("SELECT count(*) FROM attachment_fts").fetchone() == (0,)


def test_cli_invalidation_failure_rolls_back_both_databases(tmp_path: Path) -> None:
    """A real index error cannot commit half of the attached-database generation invalidation."""
    archive, _source = ingest(tmp_path, HEADER + b"\r\nbody\r\n")
    with sqlite3.connect(archive / "search.sqlite3") as db:
        before = db.execute("SELECT * FROM message_address_suggestions").fetchall()
        assert before
        db.execute("CREATE TRIGGER reject_invalidation BEFORE DELETE ON message_metadata "
                   "BEGIN SELECT RAISE(ABORT, 'fixture invalidation failure'); END")
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        jobs = db.execute("SELECT job_id,status FROM jobs").fetchall()
        evidence = db.execute("SELECT * FROM evidence").fetchall()
    result = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive), "process", "--reprocess"],
                            capture_output=True, text=True, check=False, timeout=fail_after(60))
    assert result.returncode != 0 and "fixture invalidation failure" in result.stderr
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT job_id,status FROM jobs").fetchall() == jobs
        assert db.execute("SELECT * FROM evidence").fetchall() == evidence
    with sqlite3.connect(archive / "search.sqlite3") as db:
        assert db.execute("SELECT * FROM message_address_suggestions").fetchall() == before


def test_cli_public_providers_are_not_institutional_affiliations(tmp_path: Path) -> None:
    """Provider addresses remain searchable evidence without implying employment by the provider."""
    archive = tmp_path / "archive"
    archive.mkdir()
    save_archive_config(archive, ArchiveConfig(plugins={"identity-evidence": {"provider_domains": ["hosting.example"]}}))
    raw = HEADER + b"Cc: person@gmail.com, other@hosting.example\r\n\r\n-- \r\nalternate@yahoo.com\r\n"
    ingest(tmp_path, raw)
    with sqlite3.connect(archive / "processing.sqlite3") as db:
        assert db.execute("SELECT domain,provider FROM organization_domains WHERE provider=1 ORDER BY domain").fetchall() == [
            ("gmail.com", 1), ("hosting.example", 1), ("yahoo.com", 1)]
        assert db.execute("SELECT count(*) FROM affiliations JOIN person_addresses USING(person_id) JOIN addresses USING(address_id) WHERE domain IN ('gmail.com','hosting.example','yahoo.com')").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM evidence JOIN addresses USING(address_id) WHERE domain IN ('gmail.com','hosting.example','yahoo.com')").fetchone() == (3,)
        assert db.execute("SELECT name FROM organizations ORDER BY name").fetchall() == [("example.ac.uk",), ("example.test",)]


@pytest.mark.parametrize("setting,value", [("timeout_seconds", 0.000001), ("max_output_bytes", 1), ("max_diagnostics_bytes", 1)])
def test_cli_pst_failed_limits_record_exit_and_bound_evidence(tmp_path: Path, setting: str, value: int | float) -> None:
    """Finite Rust work may beat an inactivity timeout; every failure retains accurate evidence."""
    fixture = Path(__file__).resolve().parents[1] / "rust/mct-importer/tests/fixtures/mail.pst"
    archive = tmp_path / "archive"
    archive.mkdir()
    save_archive_config(archive, ArchiveConfig(plugins={"pst": {setting: value}}))
    owners = tmp_path / "owners.txt"
    owners.write_text("owner@example.test\n")
    result = subprocess.run([sys.executable, "-m", "mailarchiver", "--archive", str(archive), "ingest", "--no-scan", "--owner-names-file", str(owners), str(fixture)],
                            capture_output=True, text=True, check=False, timeout=fail_after(60))
    assert result.returncode != 0
    path, = (archive / "processing-pst").glob("*/receipt.json")
    receipt = ImportReceipt.model_validate_json(path.read_text())
    assert receipt.exit_code is not None
    if setting == "timeout_seconds":
        if "PST importer timeout" in result.stderr:
            assert receipt.exit_code != 0
        else:
            # Output progress resets inactivity; the small fixture may finish
            # before the supervisor observes any silent interval on this host.
            assert "PST extraction incomplete" in result.stderr
            assert receipt.exit_code == 1 and receipt.emitted == 11
            assert "errors=2" in path.with_name("stderr.txt").read_text()
    elif setting == "max_output_bytes":
        assert receipt.output_truncated and receipt.output_bytes > 1
        assert path.with_name("output.mboxrd").stat().st_size == 1
    else:
        assert receipt.diagnostics_truncated and receipt.diagnostics_bytes > 1
        assert path.with_name("stderr.txt").stat().st_size == 1
