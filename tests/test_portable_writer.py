# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Exercise creation and ingestion through the same services used by the desktop.
# All input is purpose-made mail outside a newly created destination archive.
# Verify original byte hashes, duplicate IDs, malformed MIME, and invalid text.
# Verify autosave exclusion, repeated-source idempotence, and complete fixity.
# Native Windows cases cover shared-reader replacement and explicit denial.
# These unscanned fixtures test storage; real ClamAV acceptance is separate.
"""Cross-platform writer preservation and source-safety regressions."""
from contextlib import closing
from collections.abc import Callable
import ctypes
import hashlib
import os
from pathlib import Path
import sqlite3

import pytest

from mailarchiver import standalone_verify
from mailarchiver.__main__ import IngestRequest, run_ingest
from mailarchiver.application import create_empty_archive
from mailarchiver.gui_service import describe_message
from mailarchiver.mbox import MboxLocation, read_verified_location
from mailarchiver.owner_rules import OwnerRules
from mailarchiver.reader_fixture import inventory
from mailarchiver.standalone_verify import verify_archive
from mailarchiver.storage_sync import replace_file
from mailarchiver.standalone_verify import open_shared_read, replace_shared_file


@pytest.mark.skipif(os.name != "nt", reason="Windows DELETE-sharing publication semantics")
@pytest.mark.parametrize("share_delete", [True, False])
@pytest.mark.parametrize("publish", [replace_file, replace_shared_file], ids=["archive", "standalone"])
@pytest.mark.parametrize("label", ["plain", "café #100% & 😀"])
def test_atomic_publication_uses_explicit_reader_sharing_without_timed_retries(
    tmp_path: Path, share_delete: bool, publish: Callable[[Path, Path], None], label: str,
) -> None:
    """ARCHIVE: compatible readers retain old bytes; explicit denial preserves both files."""
    directory = tmp_path / label
    directory.mkdir()
    source, destination = directory / "complete.tmp", directory / "status.json"
    source.write_bytes(b"complete replacement")
    destination.write_bytes(b"previous status")
    with open_shared_read(destination) if share_delete else destination.open("rb") as reader:
        if share_delete:
            publish(source, destination)
            assert destination.read_bytes() == b"complete replacement" and not source.exists()
            source.write_bytes(b"next complete replacement")
            publish(source, destination)
            assert destination.read_bytes() == b"next complete replacement" and not source.exists()
        else:
            with pytest.raises(PermissionError):
                publish(source, destination)
            assert source.read_bytes() == b"complete replacement"
            assert destination.read_bytes() == b"previous status"
        assert reader.read() == b"previous status"


@pytest.mark.parametrize("publish", [replace_file, replace_shared_file], ids=["archive", "standalone"])
def test_failed_publication_preserves_destination_and_releases_handles(
    tmp_path: Path, publish: Callable[[Path, Path], None],
) -> None:
    """ARCHIVE: failed source acquisition retains metadata and releases its native guard."""
    destination = tmp_path / "status.json"
    destination.write_bytes(b"previous status")
    with pytest.raises(FileNotFoundError):
        publish(tmp_path / "missing.tmp", destination)
    # An ordinary Windows reader denies delete sharing and exposes a leaked DELETE handle.
    with destination.open("rb") as reader:
        assert reader.read() == b"previous status"


@pytest.mark.parametrize("error", [1, 50, 87, 5])
@pytest.mark.parametrize("existing", [False, True])
def test_windows_unsupported_rename_uses_closed_handle_native_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: int, existing: bool,
) -> None:
    """ARCHIVE: emulate an unavailable rename class, retain real legacy I/O and error handling.

    Fault injection is needed on NTFS runners; it does not establish FAT acceptance.
    """
    if os.name != "nt":
        pytest.skip("Windows native fallback semantics")
    original = ctypes.WinDLL

    def refused_rename(*_arguments: object) -> int:
        if os.name != "nt":
            raise RuntimeError("Windows error injection requires Windows")
        ctypes.set_last_error(error)
        return 0

    def kernel(name: str, *, use_last_error: bool = False) -> ctypes.CDLL:
        native = original(name, use_last_error=use_last_error)
        monkeypatch.setattr(native, "SetFileInformationByHandle", refused_rename)
        return native

    monkeypatch.setattr(standalone_verify.ctypes, "WinDLL", kernel)
    source, destination = tmp_path / "complete.tmp", tmp_path / "status.json"
    source.write_bytes(b"complete replacement")
    if existing:
        destination.write_bytes(b"previous status")
    if error == 5:
        with pytest.raises(PermissionError):
            replace_shared_file(source, destination)
        assert source.read_bytes() == b"complete replacement"
        assert destination.read_bytes() == b"previous status" if existing else not destination.exists()
    else:
        replace_shared_file(source, destination)
        assert destination.read_bytes() == b"complete replacement" and not source.exists()


def test_create_import_preserves_original_bytes_and_source_idempotence(tmp_path: Path) -> None:
    source = tmp_path / "2024"  # Existing year-directory fallback for missing dates.
    source.mkdir()
    # Requirements: exact raw bytes, duplicate IDs, best-effort MIME and path dates.
    fixture_directory = Path(__file__).parent / "data/writer-preservation/2024"
    messages = tuple((fixture_directory / name).read_bytes() for name in (
        "duplicate-crlf.eml", "duplicate-lf.eml", "invalid-utf8.eml", "broken-mime.eml",
    ))
    for index, raw in enumerate(messages):
        (source / f"{index}.eml").write_bytes(raw)
    # Reuse the existing autosave sample instead of adding a fifth inline email.
    (source / "autosave.emlx").write_bytes(
        (fixture_directory.parent.parent / "emlx_maildir/2024/002-autosave.emlx").read_bytes()
    )
    before = inventory(source)
    archive = tmp_path / "café collection.mailarchive"
    create_empty_archive(archive)
    request = IngestRequest(archive=archive, roots=[str(source)], scan_policy="not-scanned",
                            owner_rules=OwnerRules(include=["sender@example.test"]))
    run_ingest(request)
    run_ingest(request)
    expected = {hashlib.sha256(raw).hexdigest(): raw for raw in messages}
    with closing(sqlite3.connect(archive / "archive.sqlite3")) as database:
        rows = database.execute(
            "SELECT m.message_pk,m.sha256,g.filename,l.byte_offset,l.byte_length "
            "FROM messages m JOIN locations l USING(message_pk) JOIN mbox_generations g USING(generation_pk)"
        ).fetchall()
        metadata = database.execute(
            "SELECT message_id_normalized,subject,date_source,date_utc,sha256 FROM messages"
        ).fetchall()
    assert sorted(row[1] for row in metadata) == ["Broken MIME", "CRLF", "Different content", "Invalid UTF8"]
    assert sum(row[0] == "duplicate@example.test" for row in metadata) == 2
    assert sum(row[0] == row[4] for row in metadata) == 2  # Absent IDs use the raw hash.
    assert all(row[2] == "path-year" and row[3].startswith("2024-01-01") for row in metadata)
    assert len(rows) == len(messages)
    assert {row[1] for row in rows} == set(expected)
    for message_pk, digest, filename, offset, length in rows:
        assert read_verified_location(archive / "data/mbox" / filename,
                                      MboxLocation(byte_offset=offset, byte_length=length), digest) == expected[digest]
        assert describe_message(archive, message_pk).subject
    assert not verify_archive(archive)
    assert inventory(source) == before
