# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
"""PLUGINS.md API v2: in-process dispatch, persistence and abort requirements."""
from __future__ import annotations

import json
from concurrent.futures import FIRST_COMPLETED, wait
from contextlib import closing
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from mailarchiver.file_events import wait_for_path_state
from mailarchiver.processing.api import RAW_MESSAGE, ProcessingObject
from mailarchiver.processing.registry import fingerprint, load_processors
from mailarchiver.processing.runtime import dispatch_steps, run
from mailarchiver.processing.store import connect, report, submit
from tests.deadlines import fail_after

FIXTURES = Path(__file__).parent / "processing_plugins"
MESSAGE = Path(__file__).parent / "data/credible_date_with_quoted_body.eml"


def test_cooperative_stop_retains_returned_invocation_before_resume(tmp_path: Path) -> None:
    """PROCESSING: checkpoint a returned result without starting another subscriber on stop."""
    archive = tmp_path / "archive"
    plugin(tmp_path, "first-effect", 'with (item.archive.path / "calls").open("a") as log:\n'
        '    log.write("once\\n")\nreturn ProcessingResult()')
    plugin(tmp_path, "later-effect", '(item.archive.path / "later").touch()\nreturn ProcessingResult()', rank=2)
    plugins = load_processors((tmp_path,))
    stop = threading.Event()
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        with closing(dispatch_steps(database, plugins, cooperative=True, stop_claiming=stop.is_set)) as steps:
            ready, _pending = wait(next(steps), timeout=fail_after(5), return_when=FIRST_COMPLETED)
            assert ready
            stop.set()
            with pytest.raises(StopIteration):
                next(steps)
        assert (archive / "calls").read_text() == "once\n"
        assert not (archive / "later").exists()
        assert database.execute("SELECT status FROM invocations WHERE kind='first-effect'").fetchall() == [("completed",)]
        run(database, plugins, retry=True)
        assert (archive / "calls").read_text() == "once\n" and (archive / "later").exists()


def plugin(root: Path, kind: str, code: str, *, rank: int = 1, emits: str = "",
           subscribes: str = RAW_MESSAGE, timeout: float = 60, scope: str = "both") -> None:
    directory = root / "processors" / kind
    directory.mkdir(parents=True)
    directory.joinpath("plugin.toml").write_text(
        f'api_version=2\nplugin_type="processor"\nkind="{kind}"\nname="{kind}"\n'
        f'implementation_version="1"\nentrypoint="plugin:create_plugin"\npipeline="ingest"\n'
        f'subscribes=["{subscribes}"]\nemits=[{emits}]\nrank={rank}\n'
        f'timeout_seconds={timeout}\nscope="{scope}"\n')
    directory.joinpath("plugin.py").write_text(
        "from mailarchiver.processing.api import ProcessingResult, Emission\n"
        "import time\n"
        "class Plugin:\n"
        "    def process(self, item):\n"
        + "".join(f"        {line}\n" for line in code.splitlines())
        + "\ndef create_plugin():\n    return Plugin()\n")


def test_cli_three_pipelines_and_resume(tmp_path: Path) -> None:
    """Real CLI across three invocations; source copies and checkpointed plugins persist."""
    archive = tmp_path / "archive"
    base = [sys.executable, "-m", "mailarchiver.processing", "--archive", str(archive),
            "--plugin-dir", str(FIXTURES)]
    def cli(*args: str) -> str:
        return subprocess.run([*base, *args], capture_output=True, text=True, check=True).stdout
    cli("init")
    cli("submit", str(MESSAGE))
    first = json.loads(cli("run", "--max-jobs", "1"))
    assert first["completed"] == 1 and first["pending"] == 1
    last = json.loads(cli("run"))
    assert last["completed"] == 5 and last["pending"] == 0
    assert all(s["invocations"] == 1 for s in last["statistics"])
    cli("submit", str(MESSAGE))
    assert json.loads(cli("run"))["statistics"] == last["statistics"]
    with connect(archive) as database:
        stored = Path(database.execute("SELECT content_path FROM messages").fetchone()[0])
        assert stored.read_bytes() == MESSAGE.read_bytes()
        assert database.execute("SELECT count(*) FROM occurrences").fetchone()[0] == 1


def test_rank_barrier_and_part_abort(tmp_path: Path) -> None:
    """Equal-rank work finishes, abort blocks later ranks and emitted descendants."""
    plugin(tmp_path, "a-emitter", 'return ProcessingResult(emissions=(Emission(content_ref=item.content_ref, content_type="text/plain"),))',
           emits='"text/plain"')
    plugin(tmp_path, "b-abort", 'return ProcessingResult(outcome="abort-part")')
    plugin(tmp_path, "c-later", 'raise AssertionError("must not run")', rank=2)
    plugin(tmp_path, "d-child", 'raise AssertionError("must not run")', subscribes="text/plain")
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        result = run(database, plugins)
        assert result.aborted == 1 and result.pending == 0
        assert [(s.kind, s.invocations) for s in result.statistics] == [
            ("a-emitter", 1), ("b-abort", 1), ("d-child", 0), ("c-later", 0)]


def test_plugin_local_models_and_relative_imports_run_in_host(tmp_path: Path) -> None:
    """Plugin packages may define typed helper data without losing normal module semantics."""
    import os
    plugin(tmp_path, "models", 'from .helper import Detail\n'
           'return ProcessingResult(diagnostics=(Detail(pid=__import__("os").getpid()).model_dump_json(),))')
    (tmp_path / "processors/models/helper.py").write_text(
        "from __future__ import annotations\nfrom pydantic import BaseModel\nclass Detail(BaseModel):\n    pid: int\n")
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        assert run(database, plugins).completed == 1
        result = json.loads(database.execute("SELECT result_json FROM invocations").fetchone()[0])
        assert json.loads(result["diagnostics"][0])["pid"] == os.getpid()
        original = fingerprint(plugins)
        helper = tmp_path / "processors/models/helper.py"
        helper.write_text(helper.read_text().replace("pid: int", "pid: str"))
        assert fingerprint(plugins) == original
        assert run(database, plugins).statistics[0].invocations == 1
        from mailarchiver.processing.store import reprocess
        reprocess(database, tmp_path / "archive", fingerprint(plugins))
        assert run(database, plugins).failed == 1  # The edited helper, not an old module, ran.


@pytest.mark.parametrize("outcome", ["abort-message", "fail-import"])
def test_message_and_import_aborts(tmp_path: Path, outcome: str) -> None:
    plugin(tmp_path, "abort", f'return ProcessingResult(outcome="{outcome}")')
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        other = tmp_path / "other.eml"
        other.write_bytes(b"Subject: second\n\nsecond")
        submit(database, tmp_path / "archive", other, fingerprint(plugins))
        result = run(database, plugins)
        if outcome == "fail-import":
            assert result.failed == 1 and result.pending == 1
            assert result.statistics[0].errors == 1 and result.statistics[0].timeouts == 0
        else:
            assert result.aborted == 2 and result.pending == 0


def test_error_raised_by_the_deadline_alarm_is_recorded_as_timeout(tmp_path: Path) -> None:
    """The alarm can surface inside library code as another error (e.g. "release unlocked lock")."""
    plugin(tmp_path, "slow", 'try:\n    __import__("threading").Event().wait(1)\nexcept TimeoutError:\n'
           '    raise RuntimeError("release unlocked lock")\nreturn ProcessingResult()', timeout=0.2)
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        assert run(database, plugins).failed == 1
        assert "timeout" in database.execute("SELECT error FROM invocations WHERE kind='slow'").fetchone()[0]


def test_timeout_rejects_result_and_retry_reuses_checkpoint(tmp_path: Path) -> None:
    """Deadline blocks publication and previous successful rank is reused."""
    plugin(tmp_path, "first", 'return ProcessingResult()')
    plugin(tmp_path, "slow", '__import__("threading").Event().wait(item.remaining_seconds)\nreturn ProcessingResult()', rank=2, timeout=0.2)
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        result = run(database, plugins)
        assert result.failed == 1
        assert "timeout" in database.execute("SELECT error FROM invocations WHERE kind='slow'").fetchone()[0]
        again = run(database, plugins, retry=True)
        assert again.statistics[0].invocations == 1
        assert again.statistics[1].invocations == 2
        assert again.statistics[1].errors == 2
        assert again.statistics[1].timeouts == 2
        assert again.statistics[1].shortest is not None
        assert again.statistics[1].average == pytest.approx(again.statistics[1].total / 2)


def test_discovery_rejects_cycles_before_import(tmp_path: Path) -> None:
    plugin(tmp_path, "cycle", 'raise AssertionError("not imported")', emits=f'"{RAW_MESSAGE}"')
    with pytest.raises(ValueError, match="cyclic"):
        load_processors((tmp_path,))


def test_undeclared_output_fails_without_publishing(tmp_path: Path) -> None:
    plugin(tmp_path, "invalid", 'return ProcessingResult(emissions=(Emission(content_ref=item.content_ref, content_type="text/plain"),))')
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        assert run(database, plugins).failed == 1
        assert database.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1


def test_identity_schema_allows_simultaneous_affiliations_and_preserves_manual_data(tmp_path: Path) -> None:
    """Fresh schema supports picker identity and dated affiliations, independent of jobs."""
    with connect(tmp_path / "archive", create=True) as database:
        database.execute("INSERT INTO persons VALUES(1,'Canonical Person',1)")
        database.execute("INSERT INTO addresses VALUES(1,'alias@example.org','alias','example.org')")
        database.execute("INSERT INTO person_addresses VALUES(1,1,1)")
        database.execute("INSERT INTO organizations VALUES(1,'First',1)")
        database.execute("INSERT INTO organizations VALUES(2,'Second',0)")
        database.execute("INSERT INTO affiliations VALUES(1,1,1,'2000-01-01','2010-12-31',1)")
        database.execute("INSERT INTO affiliations VALUES(2,1,2,'2005-01-01',NULL,0)")
        database.commit()
        with pytest.raises(sqlite3.IntegrityError):
            database.execute("INSERT INTO affiliations VALUES(3,1,1,'2020-01-01','2010-01-01',0)")
        assert database.execute("SELECT background_color,text_color FROM tags").fetchone() == ("#f2f2f2", None)
        assert report(database, ()).completed == 0
        assert database.execute("SELECT canonical_name,manual FROM persons").fetchone() == ("Canonical Person", 1)
        assert database.execute("PRAGMA foreign_key_check").fetchall() == []


def test_part_abort_keeps_sibling_work(tmp_path: Path) -> None:
    plugin(tmp_path, "split", 'return ProcessingResult(emissions=(Emission(content_ref=item.content_ref, content_type="text/plain", part_path=(1,)), Emission(content_ref=item.content_ref, content_type="text/plain", part_path=(2,), scope="attachment")))',
           emits='"text/plain"')
    plugin(tmp_path, "body-abort", 'return ProcessingResult(outcome="abort-part")', subscribes="text/plain", scope="body")
    plugin(tmp_path, "attachment", 'return ProcessingResult()', subscribes="text/plain", scope="attachment")
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        result = run(database, plugins)
        assert result.completed == 2 and result.aborted == 1
        assert next(s for s in result.statistics if s.kind == "attachment").invocations == 1


def test_explicit_reprocess_retains_manual_edits(tmp_path: Path) -> None:
    from mailarchiver.processing.store import reprocess
    plugin(tmp_path, "first", 'return ProcessingResult()')
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        run(database, plugins)
        database.execute("INSERT INTO persons VALUES(1,'Manual Name',1)")
        database.commit()
        manifest = tmp_path / "processors/first/plugin.toml"
        manifest.write_text(manifest.read_text().replace('implementation_version="1"', 'implementation_version="2"'))
        changed = load_processors((tmp_path,))
        reprocess(database, archive, fingerprint(changed))
        result = run(database, changed)
        assert result.completed == 2
        assert database.execute("SELECT canonical_name FROM persons").fetchone()[0] == "Manual Name"
        assert database.execute("SELECT version FROM invocations ORDER BY invocation_id").fetchall() == [("1",), ("2",)]


def test_interrupted_rank_replays_without_reinvoking_completed_plugin(tmp_path: Path) -> None:
    """Code/manifest changes and legacy file hashes must retain successful checkpoints."""
    plugin(tmp_path, "first", 'return ProcessingResult()')
    plugin(tmp_path, "second", 'return ProcessingResult()', rank=2)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        database.execute("UPDATE jobs SET status='running'")
        database.execute("UPDATE jobs SET registry_hash='legacy-source-file-hash'")
        database.execute("INSERT INTO invocations(job_id,kind,version,rank,status,result_json) VALUES(1,'first','1',1,'completed','{}')")
        database.execute("INSERT INTO invocations(job_id,kind,version,rank,status) VALUES(1,'second','1',2,'running')")
        database.commit()
    entrypoint = tmp_path / "processors/first/plugin.py"
    entrypoint.write_text(entrypoint.read_text().replace('return ProcessingResult()', 'raise AssertionError("completed work repeated")'))
    manifest = tmp_path / "processors/first/plugin.toml"
    manifest.write_text(manifest.read_text().replace('implementation_version="1"', 'implementation_version="2"'))
    plugins = load_processors((tmp_path,))
    with connect(archive) as reopened:
        result = run(reopened, plugins)
        assert result.completed == 1
        assert result.statistics[0].invocations == 1
        assert result.statistics[1].invocations == 2
        assert result.statistics[1].errors == 1


def test_legacy_checkpoint_republication_does_not_duplicate_child_jobs(tmp_path: Path) -> None:
    """Resuming old registry metadata preserves the identity of already queued emissions."""
    plugin(tmp_path, "emit", 'return ProcessingResult(emissions=(Emission(content_ref=item.content_ref, content_type="text/plain"),))',
           emits='"text/plain"')
    plugin(tmp_path, "gate", 'if not (item.archive.path / "ready").exists():\n    raise ValueError("not ready")\nreturn ProcessingResult()', rank=2)
    plugin(tmp_path, "child", 'return ProcessingResult()', subscribes="text/plain")
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, "legacy-file-hash")
        assert run(database, load_processors((tmp_path,))).failed == 1
        assert database.execute("SELECT count(*) FROM jobs").fetchone() == (2,)
        for kind in ("emit", "gate"):
            manifest = tmp_path / "processors" / kind / "plugin.toml"
            manifest.write_text(manifest.read_text().replace('implementation_version="1"', 'implementation_version="2"'))
        (archive / "ready").touch()
        assert run(database, load_processors((tmp_path,)), retry=True).completed == 2
        assert database.execute("SELECT count(*) FROM jobs").fetchone() == (2,)
        assert database.execute("SELECT count(*) FROM invocations WHERE kind='emit'").fetchone() == (1,)
        assert database.execute("SELECT json_extract(item_json,'$.producer') FROM jobs WHERE parent_job_id IS NOT NULL").fetchall() == [("emit:1",)]


def test_dependency_and_entrypoint_validation_before_execution(tmp_path: Path) -> None:
    plugin(tmp_path, "invalid", 'return ProcessingResult()')
    manifest = tmp_path / "processors/invalid/plugin.toml"
    manifest.write_text(manifest.read_text() + 'requires=["missing"]\n')
    with pytest.raises(ValueError, match="dependency"):
        load_processors((tmp_path,))
    manifest.write_text(manifest.read_text().replace('requires=["missing"]', '').replace('plugin:create_plugin', '../outside:create_plugin'))
    with pytest.raises(ValueError, match="entrypoint"):
        load_processors((tmp_path,))


@pytest.mark.parametrize("damage", ["modified", "missing", "directory"])
def test_modified_input_is_not_processed(tmp_path: Path, damage: str) -> None:
    plugins = load_processors((FIXTURES,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        path = database.execute("SELECT content_path FROM messages").fetchone()[0]
        if damage == "modified":
            Path(path).write_bytes(b"altered")
        else:
            Path(path).unlink()
            if damage == "directory":
                Path(path).mkdir()
        result = run(database, plugins)
        assert result.failed == 1
        assert all(stat.invocations == 0 for stat in result.statistics)
        assert database.execute("SELECT detail FROM jobs").fetchone()[0].startswith("input ")
        if damage != "modified":
            if damage == "directory":
                Path(path).rmdir()
            Path(path).write_bytes(MESSAGE.read_bytes())
            assert run(database, plugins, retry=True).failed == 0


@pytest.mark.parametrize("content_type", ["/", "text/", "/plain", "téxt/plain", "text/(plain)", "text/*", "Text/plain"])
def test_mime_tokens_are_validated_before_plugin_execution(tmp_path: Path, content_type: str) -> None:
    """Manifest input/output types must each contain two nonempty ASCII MIME tokens."""
    plugin(tmp_path, "invalid", 'raise AssertionError("must never execute")', subscribes=content_type)
    with pytest.raises(ValueError, match="MIME types"):
        load_processors((tmp_path,))


def test_timeout_cannot_write_late_result(tmp_path: Path) -> None:
    # PROCESSING: portable workers must check cancellation before side effects.
    plugin(tmp_path, "late", '__import__("threading").Event().wait(item.remaining_seconds)\nitem.check_cancelled()\n(item.archive.path / "late-write").write_text("bad")\nreturn ProcessingResult()', timeout=0.3)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        assert run(database, plugins).failed == 1
        assert not (archive / "late-write").exists()


def test_failed_parent_blocks_previously_emitted_work(tmp_path: Path) -> None:
    """A queued emission cannot run past a later failed rank, even on another run."""
    plugin(tmp_path, "emit", 'return ProcessingResult(emissions=(Emission(content_ref=item.content_ref, content_type="text/plain"),))',
           emits='"text/plain"')
    plugin(tmp_path, "fail", 'return ProcessingResult(outcome="fail-import")', rank=2)
    plugin(tmp_path, "child", 'raise AssertionError("must stay blocked")', subscribes="text/plain")
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        first = run(database, plugins)
        assert first.failed == 1 and first.pending == 1
        again = run(database, plugins)
        assert again == first
        assert next(s for s in again.statistics if s.kind == "child").invocations == 0


def test_framework_schema_is_separate_from_production_catalog(tmp_path: Path) -> None:
    """PR 1 isolation: packaging and initialization cannot change production schemas."""
    from importlib.resources import files
    from mailarchiver.catalog import ARCHIVE_SCHEMA, SEARCH_SCHEMA, create_catalog
    from mailarchiver.processing.store import DATABASE, SCHEMA_RESOURCE

    production = files("mailarchiver").joinpath("sql")
    assert sorted(path.name for path in production.iterdir() if path.name.endswith(".sql")) == [
        ARCHIVE_SCHEMA, SEARCH_SCHEMA,
    ]
    schema = files("mailarchiver.processing").joinpath("sql", SCHEMA_RESOURCE)
    assert schema.is_file()
    source_archive = tmp_path / "production"
    source_archive.mkdir()
    production_path = source_archive / "archive.sqlite3"
    create_catalog(production_path).close()
    original = production_path.read_bytes()
    with pytest.raises(ValueError, match="fresh framework archive"):
        connect(source_archive, create=True)
    assert production_path.read_bytes() == original
    assert not (source_archive / DATABASE).exists()
    with connect(tmp_path / "framework", create=True) as database:
        assert database.execute("SELECT version FROM schema_info").fetchall() == [(2,)]
        assert database.execute("SELECT name FROM tags").fetchall() == [("attachment",)]
    assert production_path.read_bytes() == original


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX worker cancellation and writer lease")
def test_cli_interrupt_exits_host_and_resumes_completed_rank(tmp_path: Path) -> None:
    """Real SIGINT must release the lease and retry only interrupted invocations."""
    import os
    import signal
    from mailarchiver.processing.api import RunReport

    plugin(tmp_path, "first", 'return ProcessingResult()')
    plugin(tmp_path, "interrupt", 'marker = item.archive.path / "worker-pid"\nif not marker.exists():\n    marker.write_text(str(__import__("os").getpid()))\n    __import__("threading").Event().wait()\n    (item.archive.path / "late-write").write_text("bad")\nreturn ProcessingResult()', rank=2)
    archive = tmp_path / "archive"
    plugins = load_processors((tmp_path,))
    database = connect(archive, create=True)
    submit(database, archive, MESSAGE, fingerprint(plugins))
    database.close()
    command = [sys.executable, "-m", "mailarchiver.processing", "--archive", str(archive),
               "--plugin-dir", str(tmp_path), "run"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
        try:
            marker = archive / "worker-pid"
            wait_for_path_state([marker], lambda: marker.exists() and bool(marker.read_text()), timeout=fail_after(15))
            worker_pid = int(marker.read_text())
            assert worker_pid == process.pid  # Plugin runs in its CLI host, not a child Python process.
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=fail_after(10))
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=fail_after(10))
    assert process.returncode == 130
    assert "Traceback" not in stderr
    interrupted = RunReport.model_validate_json(stdout)
    assert interrupted.statistics[0].invocations == 1
    assert interrupted.statistics[1].errors == 1
    with pytest.raises(ProcessLookupError):
        os.kill(worker_pid, 0)
    resumed = subprocess.run(command, capture_output=True, text=True, check=True, timeout=fail_after(15))
    result = RunReport.model_validate_json(resumed.stdout)
    assert result.completed == 1 and result.pending == 0 and result.failed == 0
    assert result.statistics[0].invocations == 1
    assert result.statistics[1].invocations == 2
    assert not (archive / "late-write").exists()


def test_all_manifests_validate_before_any_plugin_executes(tmp_path: Path) -> None:
    """Malformed registry input must not execute even an otherwise valid plugin."""
    plugin(tmp_path, "a-valid", '(item.archive.path / "executed").touch()\nreturn ProcessingResult()')
    directory = tmp_path / "processors/a-valid"
    entrypoint = directory / "plugin.py"
    marker = tmp_path / "imported"
    entrypoint.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n" + entrypoint.read_text())
    plugin(tmp_path, "z-invalid", "return ProcessingResult()")
    manifest = tmp_path / "processors/z-invalid/plugin.toml"
    manifest.write_text(manifest.read_text().replace("rank=1", "rank=0"))
    with pytest.raises(ValueError):
        load_processors((tmp_path,))
    assert not marker.exists()


def test_replayed_handoff_does_not_duplicate_queued_jobs(tmp_path: Path) -> None:
    """Replaying a durable result after interruption must preserve queue identity."""
    plugins = load_processors((FIXTURES,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        first = run(database, plugins, max_jobs=1)
        assert first.pending == 1
        # Simulate an interruption before the source job's final status persisted.
        database.execute("UPDATE jobs SET status='running' WHERE job_id=1")
        database.commit()
        replayed = run(database, plugins)
        assert replayed.completed == 5 and replayed.pending == 0
        assert all(stat.invocations == 1 for stat in replayed.statistics)
        assert database.execute("SELECT count(*) FROM jobs").fetchone()[0] == 5


def test_error_text_is_not_a_timeout_and_empty_samples_are_unavailable(tmp_path: Path) -> None:
    """Statistics count real failures, exclude running samples and distinguish error text."""
    plugin(tmp_path, "failure", 'raise ValueError("TimeoutError: timeout mentioned by user")')
    plugin(tmp_path, "unreached", 'return ProcessingResult()', rank=2)
    plugins = load_processors((tmp_path,))
    with connect(tmp_path / "archive", create=True) as database:
        submit(database, tmp_path / "archive", MESSAGE, fingerprint(plugins))
        result = run(database, plugins)
        failed, empty = result.statistics
        assert failed.errors == 1 and failed.timeouts == 0 and failed.invocations == 1
        assert "errors=1 timeouts=0" in failed.summary()
        assert empty.invocations == 0 and empty.shortest is empty.longest is empty.average is None
        assert "shortest=n/a longest=n/a average=n/a total=n/a" in empty.summary()
        database.execute("INSERT INTO invocations(job_id,kind,version,rank,status) VALUES(1,'unreached','1',2,'running')")
        assert report(database, ("unreached",)).statistics[0].invocations == 0


def test_dispatch_uses_indexed_pending_queue_with_large_completed_history(tmp_path: Path) -> None:
    """PROCESSING: next-job selection must not scan completed history or rebuild all parent IDs."""
    plugin(tmp_path, "simple", 'return ProcessingResult()')
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        payload = database.execute("SELECT item_json FROM jobs").fetchone()[0]
        template = ProcessingObject.model_validate_json(payload)
        database.execute("UPDATE jobs SET status='completed'")
        database.executemany("INSERT INTO jobs(identity,item_json,registry_hash,status) VALUES(?,?,?,'completed')",
            ((f"history-{number}", template.model_copy(update={"message_id": f"{number:064x}"}).model_dump_json(), fingerprint(plugins))
             for number in range(5000)))
        database.execute("INSERT INTO jobs(identity,parent_job_id,item_json,registry_hash,status) VALUES('live',1,?,?,'pending')",
                         (payload, fingerprint(plugins)))
        database.commit()
        statements: list[str] = []
        database.set_trace_callback(statements.append)
        assert run(database, plugins).pending == 0
        database.set_trace_callback(None)
        selection = next(sql for sql in statements if sql.startswith("SELECT ") and "FROM jobs WHERE status='pending'" in sql)
        plan = "\n".join(row[3] for row in database.execute("EXPLAIN QUERY PLAN " + selection))
        assert "SEARCH jobs USING INDEX jobs_status_order" in plan
        assert "SEARCH parent USING INTEGER PRIMARY KEY" in plan
        assert "SCAN jobs" not in plan
        database.execute("DROP INDEX jobs_status_order")
        database.commit()
    with connect(archive) as database:
        assert database.execute("SELECT count(*) FROM jobs WHERE status='completed'").fetchone()[0] == 5002
        assert database.execute("SELECT 1 FROM sqlite_master WHERE name='jobs_status_order'").fetchone()


def test_job_identity_survives_retry_and_new_submission_gets_its_own(tmp_path: Path) -> None:
    """Public job IDs identify durable jobs, not attempts or parent invocations."""
    plugin(tmp_path, "identity", 'if not (item.archive.path / "allow").exists():\n'
           '    raise RuntimeError(f"blocked job {item.job_id}")\n'
           'return ProcessingResult(diagnostics=(str(item.job_id),))')
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    with connect(archive, create=True) as database:
        submit(database, archive, MESSAGE, fingerprint(plugins))
        job_id = database.execute("SELECT job_id FROM jobs").fetchone()[0]
        assert run(database, plugins).failed == 1
        assert database.execute("SELECT error FROM invocations").fetchone()[0] == f"RuntimeError: blocked job {job_id}"
        (archive / "allow").touch()
        assert run(database, plugins, retry=True).completed == 1
        assert json.loads(database.execute("SELECT result_json FROM invocations WHERE status='completed'").fetchone()[0])["diagnostics"] == [str(job_id)]
        other = tmp_path / "other.eml"
        other.write_bytes(b"Subject: another\n\nbody")
        submit(database, archive, other, fingerprint(plugins))
        assert run(database, plugins).completed == 2
        for stored_id, result in database.execute("SELECT job_id,result_json FROM invocations WHERE status='completed'"):
            assert json.loads(result)["diagnostics"] == [str(stored_id)]
        assert database.execute("SELECT count(DISTINCT job_id) FROM invocations").fetchone() == (2,)


def test_signature_phones_preserve_spelling_and_exclude_dates_and_quoted_replies() -> None:
    """Phone observations are candidates, deduplicated without country inference or quoted mail."""
    from mailarchiver.processing.phones import signature_phone_numbers

    phones=signature_phone_numbers('Phone: +1 (617) 555-0102\nOffice: +1 617 555 0102\n'
        'Mobile: +44 20 7946 0958\nDate: 2024-01-02\nOn Tuesday, Person wrote:\n'
        '> Telephone: +1 212 555 0199\n')
    assert [(phone.normalized,phone.display) for phone in phones]==[
        ('+16175550102','+1 (617) 555-0102'),('+442079460958','+44 20 7946 0958')]


@pytest.mark.parametrize("separator", [" / ", "/", " /", "/ "])
def test_signature_phone_lists_keep_both_numbers_and_internal_slashes(separator: str) -> None:
    """Separate complete phone observations without breaking area-code slashes or dates."""
    from mailarchiver.processing.phones import signature_phone_numbers

    phones = signature_phone_numbers(f"Phone: 212-555-0100{separator}212-555-0101\n"
        "Local: 5550102 / 5550103\nOffice: 030 / 1234567\nDate: 2024/01/02\n"
        "On Tuesday, Person wrote:\n> 212-555-0199 / 212-555-0198")
    assert [(phone.normalized, phone.display) for phone in phones] == [
        ("2125550100", "212-555-0100"), ("2125550101", "212-555-0101"),
        ("5550102", "5550102"), ("5550103", "5550103"), ("0301234567", "030 / 1234567")]


def test_parallel_dispatch_drains_independent_messages_with_one_global_budget(tmp_path: Path) -> None:
    """PROCESSING: concurrent consumers preserve message barriers, exactly-once claims and global limits."""
    plugin(tmp_path, "gate", 'marker = item.archive.path / ("entered-" + item.message_id)\nmarker.touch()\nitem.wait_for_files((item.archive.path,), lambda: not (len(list(item.archive.path.glob("entered-*"))) < 2))\nreturn ProcessingResult(emissions=tuple(Emission(content_ref=item.content_ref, content_type="text/plain", part_path=(part,)) for part in (1, 2)))', emits='"text/plain"', timeout=5)
    plugin(tmp_path, "child", 'return ProcessingResult()', subscribes="text/plain")
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    active: set[int] = set()
    active_messages: set[str] = set()
    finished: list[int] = []
    peak = 0
    owner_thread = threading.get_ident()
    with connect(archive, create=True) as database:
        for number in range(3):
            source = tmp_path / f"{number}.eml"
            source.write_bytes(f"Subject: message {number}\n\nbody {number}".encode())
            submit(database, archive, source, fingerprint(plugins))

        def progress(item: ProcessingObject, _processor: str, done: bool, _worker: int) -> None:
            nonlocal peak
            assert threading.get_ident() == owner_thread
            assert item.job_id is not None
            if done:
                assert item.job_id not in finished
                finished.append(item.job_id)
                active.remove(item.job_id)
                active_messages.remove(item.message_id)
            else:
                if item.job_id not in active:
                    assert item.message_id not in active_messages
                    active_messages.add(item.message_id)
                active.add(item.job_id)
                peak = max(peak, len(active))
                assert database.execute("SELECT count(*) FROM jobs child JOIN jobs parent "
                    "ON parent.job_id=child.parent_job_id WHERE child.job_id=? AND parent.status<>'completed'",
                    (item.job_id,)).fetchone() == (0,)

        limited = run(database, plugins, workers=2, max_jobs=2, progress=progress)
        assert (limited.completed, limited.pending, limited.failed) == (2, 5, 0)
        assert len(finished) == 2 and peak == 2 and not active
        result = run(database, plugins, workers=2, progress=progress)
        assert (result.completed, result.pending, result.failed) == (9, 0, 0)
        assert len(finished) == 9 and not active
        assert [(stat.kind, stat.invocations) for stat in result.statistics] == [("child", 6), ("gate", 3)]
        assert database.execute("SELECT count(*) FROM invocations WHERE status<>'completed'").fetchone() == (0,)
        assert database.execute("PRAGMA foreign_key_check").fetchall() == []



def test_parallel_cancellation_retains_checkpoints_and_clears_each_worker(tmp_path: Path) -> None:
    """PROCESSING: cancelling concurrent invocations leaves retries without repeating completed ranks."""
    plugin(tmp_path, "first", 'return ProcessingResult()')
    plugin(tmp_path, "gate", 'item.wait_for_files((item.archive.path,), lambda: not (not (item.archive.path / "resume").exists()))\nreturn ProcessingResult()', rank=2, timeout=5)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    stop = threading.Event()
    entered: set[str] = set()
    active: set[int] = set()
    def cancelled() -> None:
        if stop.is_set():
            raise KeyboardInterrupt
    def progress(item: ProcessingObject, processor: str, finished: bool, _worker: int) -> None:
        assert item.job_id is not None
        if finished:
            active.remove(item.job_id)
        else:
            active.add(item.job_id)
        if processor == "gate" and not finished:
            entered.add(item.message_id)
            if len(entered) == 2:
                stop.set()
    with connect(archive, create=True) as database:
        for number in range(2):
            source = tmp_path / f"{number}.eml"
            source.write_bytes(f"Subject: message {number}\n\nbody".encode())
            submit(database, archive, source, fingerprint(plugins))
        with pytest.raises(KeyboardInterrupt):
            run(database, plugins, workers=2, cancelled=cancelled, progress=progress)
        assert len(entered) == 2 and not active
        assert database.execute("SELECT count(*) FROM invocations WHERE status='running'").fetchone() == (0,)
        (archive / "resume").touch()
        result = run(database, plugins, workers=2, retry=True)
        assert result.completed == 2 and result.pending == result.failed == 0
        assert next(stat for stat in result.statistics if stat.kind == "first").invocations == 2


@pytest.mark.parametrize("continue_after_failure", [False, True])
@pytest.mark.parametrize("later_rank", [1, 2])
def test_parallel_import_stop_preserves_inflight_checkpoints_and_blocks_remaining_subscribers(
    tmp_path: Path, continue_after_failure: bool, later_rank: int,
) -> None:
    """PROCESSING: fail-import stops new invocations while preserving another worker's completed checkpoint."""
    plugin(tmp_path, "gate", 'if item.content_ref.path.read_bytes().startswith(b"blocked"):\n    item.wait_for_files((item.archive.path,), lambda: not (not (item.archive.path / "healthy-entered").exists()))\n    return ProcessingResult(outcome="fail-import")\n(item.archive.path / "healthy-entered").touch()\nitem.wait_for_files((item.archive.path,), lambda: not (not (item.archive.path / "release-healthy").exists()))\nreturn ProcessingResult()', timeout=5)
    plugin(tmp_path, "later", 'with (item.archive.path / ("later-" + item.message_id)).open("x"):\n'
           '    pass\nreturn ProcessingResult()', rank=later_rank)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    def progress(_item: ProcessingObject, processor: str, finished: bool, _worker: int) -> None:
        if finished and processor == "failed":
            (archive / "release-healthy").touch()
    with connect(archive, create=True) as database:
        for name in ("blocked", "healthy"):
            source = tmp_path / name
            source.write_bytes(name.encode())
            message_id = submit(database, archive, source, fingerprint(plugins))
        if continue_after_failure:
            with pytest.raises(RuntimeError, match="processor requested fail-import"):
                run(database, plugins, workers=2, continue_after_failure=True, progress=progress)
        else:
            assert run(database, plugins, workers=2, progress=progress).failed == 1
        assert not list(archive.glob("later-*"))
        assert database.execute("SELECT count(*) FROM invocations WHERE kind='gate' AND status='completed'").fetchone() == (2,)
        result = run(database, plugins, workers=2, message_id=message_id)
        assert result.completed == 1 and result.failed == 1 and result.pending == 0
        assert len(list(archive.glob("later-*"))) == 1
        assert next(stat for stat in result.statistics if stat.kind == "gate").invocations == 2


def test_idle_hook_bounds_the_dispatcher_wait_during_a_slow_processor(tmp_path: Path) -> None:
    """PROCESSING (#202): a due release batch is committed while a slow processor runs, not after it."""
    plugin(tmp_path, "slow", 'import time\ntime.sleep(0.6)\nreturn ProcessingResult()', timeout=5)
    plugins = load_processors((tmp_path,))
    archive = tmp_path / "archive"
    calls: list[float] = []
    def idle() -> float:
        calls.append(time.monotonic())
        return 0.05
    with connect(archive, create=True) as database:
        source = tmp_path / "message.eml"
        source.write_bytes(b"Subject: slow\n\nbody")
        submit(database, archive, source, fingerprint(plugins))
        result = run(database, plugins, workers=2, idle=idle)  # A worker pool; one worker runs inline.
    assert result.completed == 1
    assert len(calls) >= 4, calls


@pytest.mark.parametrize("command", ["rebuild", "reprocess"])
def test_processor_harness_rebuild_command_and_its_earlier_name(tmp_path: Path, command: str) -> None:
    """PROCESSING: the harness queues a fresh generation with `rebuild`; `reprocess` remains accepted."""
    from mailarchiver.processing.__main__ import main as harness  # pylint: disable=import-outside-toplevel
    archive = tmp_path / "archive"
    harness(["--archive", str(archive), "init"])
    harness(["--archive", str(archive), command])
    assert (archive / "processing.sqlite3").is_file()
