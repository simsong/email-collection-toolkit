# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
"""Headless shipped GUI with real Python bridges and processor databases, no mocked services."""
from __future__ import annotations

import json
from threading import Barrier, Event
from datetime import UTC, datetime
from urllib.parse import urlencode
from pathlib import Path

import pytest

from playwright.sync_api import Dialog, Page, expect

from e2e_tests.browser_notifications import notify_status
from mailarchiver.__main__ import IngestRequest, load_processing_request, run_ingest
from mailarchiver.application import IngestJob
from mailarchiver.file_events import wait_for_path_state
from mailarchiver.gui_app import AboutApi, ApplicationNotice, DocumentOptionsApi, GUI_DIRECTORY, SEARCH_BRIDGE_METHODS, GuiApi, IdentityPickerApi, IngestWindowApi
from mailarchiver.gui_processing import PickerPage, connection, resume_request, unfinished_work
from mailarchiver.ingest_status import ImapDownloadCoverage, IngestStatusFile, latest_ingest_status, read_ingest_history, status_directory
from mailarchiver.owner_rules import OwnerRules
from mailarchiver.writer_lock import WriterLease
from tests.test_gui_processing import build_entity_archive, build_phone_archive, build_deferred_archive, build_interrupted_archive, open_headless, wait_for_import
from tests.test_gui_service import MULTIPART_MESSAGE, add_tree_source, make_gui_archive, malformed_attachment_message
from tests.test_processing import plugin
from tests.test_cli_processing import HEADER
from tests.deadlines import fail_after


def test_name_picker_reveals_filtered_company_without_losing_unknown_person(tmp_path: Path,page: Page) -> None:
    """Reversible entity filter uses shipped UI and real SBook-backed archive query."""
    picker=IdentityPickerApi(build_entity_archive(tmp_path),'name')
    expose(page,picker,('query','update'))
    page.goto((GUI_DIRECTORY/'identity.html').as_uri())
    expect(page.locator('tr.group').filter(has_text='王小明')).to_have_count(1)
    expect(page.locator('tr.group').filter(has_text='The SANS Institute')).to_have_count(0)
    expect(page.locator('#summary')).to_contain_text('1 non-person addresses hidden')
    page.locator('#show-non-people').check()
    expect(page.locator('tr.group').filter(has_text='The SANS Institute')).to_have_count(1)
    page.locator('#show-non-people').uncheck()
    expect(page.locator('tr.group').filter(has_text='The SANS Institute')).to_have_count(0)


def expose(page: Page, api: object, names: tuple[str, ...]) -> None:
    for name in names:
        page.expose_function(f"bridge_{name}", getattr(api, name))
    page.add_init_script(f"""window.pywebview = {{api: {{}}}};
        for (const name of {json.dumps(names)}) window.pywebview.api[name] = (...args) => window[`bridge_${{name}}`](...args);
        window.addEventListener('DOMContentLoaded', () => window.dispatchEvent(new Event('pywebviewready')));""")


def test_searching_does_not_claim_there_are_no_messages(tmp_path: Path, page: Page) -> None:
    """SEARCH: an empty table during a pending real query is not a completed zero-result search."""
    api = GuiApi(build_deferred_archive(tmp_path))
    try:
        expose(page, api, SEARCH_BRIDGE_METHODS)
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?query=subject:Parent")
        expect(page.locator("#result-list .result")).to_have_count(1)
        # Delay delivery of real search results without replacing the service or its data.
        page.evaluate("""() => {
            const search = window.pywebview.api.search;
            window.searchReplies = [];
            window.pywebview.api.search = async (...args) => {
                const result = await search(...args);
                await new Promise(resolve => window.searchReplies.push(resolve));
                return result;
            };
        }""")
        for query, count in (("subject:absent-search-token", 0), ("subject:Parent", 1)):
            page.locator("#search").fill(query)
            page.locator("#search").press("Enter")
            page.wait_for_function("window.searchReplies.length === 1")
            expect(page.locator("#result-status")).to_have_text("Searching…")
            expect(page.locator("#result-list")).to_be_visible()
            expect(page.locator("#result-list")).not_to_contain_text("No messages.")
            expect(page.locator("#result-list .result")).to_have_count(0)
            previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
            previews.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(previews / "searching.png"))
            page.evaluate("window.searchReplies.shift()()")
            expect(page.locator("#result-status")).to_have_text(f"{count} message{'s' if count != 1 else ''}")
            expect(page.locator("#result-list .result")).to_have_count(count)
    finally:
        api.close()


def test_result_append_exceeds_javascript_argument_limit_without_losing_rows(tmp_path: Path, page: Page) -> None:
    """SEARCH: append a constructed volume batch to the real widget without replacing the backend."""
    api = GuiApi(build_deferred_archive(tmp_path))
    try:
        expose(page, api, SEARCH_BRIDGE_METHODS)
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?query=subject:Parent")
        expect(page.locator(".result-subject")).to_have_count(1)
        # One real typed search row supplies the shape. The volume batch tests
        # widget append logic only; it does not claim a 150,001-message archive.
        page.evaluate("""() => {
            const template = state.results[0];
            appendResults(Array.from({length:150000}, (_, index) => ({...template,
                message_pk:index + 1000, subject:`Volume row ${index}`})), state.searchRequest);
        }""")
        page.wait_for_function("state.results.length === 150001 && state.resultTable.getDataCount() === 150001")
        assert page.evaluate("state.results.at(-1).subject") == "Volume row 149999"
        page.evaluate("state.resultTable.scrollToRow(150999, 'top', false)")
        expect(page.locator(".result-subject").filter(has_text="Volume row 149999")).to_be_visible()
        page.evaluate("appendResults([state.results[0]], state.searchRequest - 1)")
        assert page.evaluate("state.results.length") == 150001
    finally:
        api.close()


@pytest.mark.parametrize("extra_file", [False, True])
def test_import_error_banner_is_private_to_its_search_window(tmp_path: Path, page: Page, extra_file: bool) -> None:
    """DESKTOP: real errors and dismissible extra-file warnings belong only to the importing window."""
    roots = [tmp_path / name for name in ("importing", "other")]
    for root in roots:
        root.mkdir()
    archive, other_archive = [build_deferred_archive(root) for root in roots]
    app, owner = open_headless(archive, tmp_path / "preferences.json")
    assert owner.document is not None and owner.search_window is not None
    sibling = GuiApi(archive, application=app, document=owner.document,
                     search_window=app.controller.new_search_window(owner.document))
    other_document = app.controller.open_document(other_archive)
    other = GuiApi(other_archive, application=app, document=other_document,
                   search_window=app.controller.new_search_window(other_document))
    if extra_file:
        (archive / "data/mbox/#INFECTED1.mbox#").write_bytes(b"synthetic auto-save\n")
    else:
        (archive / "bagit.txt").write_bytes(b"synthetic damaged declaration\n")
    pages = [page, page.context.new_page(), page.context.new_page()]
    try:
        assert app.start_import(owner, [roots[0] / "input.eml"], scan_policy="not-scanned",
                                owner_rules=OwnerRules(include=["owner@example.test"]))
        futures = tuple(app._import_futures)
        assert futures
        for future in futures:
            future.result(timeout=fail_after(10))
        for window, api in zip(pages, (owner, sibling, other), strict=True):
            expose(window, api, SEARCH_BRIDGE_METHODS)
            window.goto((GUI_DIRECTORY / "index.html").as_uri() + "?query=subject:Parent")
            expect(window.locator("#result-list .tabulator-row")).to_have_count(1)
        expected = "Extra file detected: data/mbox/#INFECTED1.mbox#" if extra_file else "unsupported BagIt declaration"
        expect(page.locator("#error")).to_contain_text(expected)
        if extra_file:
            expect(page.locator("#error")).to_have_class("warning")
            assert not any(notice.severity == "error" for notice in app.notices())
            assert any(notice.message.startswith("Import completed") for notice in app.notices())
        for unrelated in pages[1:]:
            expect(unrelated.locator("#error")).to_be_hidden()
            expect(unrelated.locator("#notice-pill")).to_be_hidden()
        for number, window in enumerate(pages):
            window.screenshot(path=str(tmp_path / f"import-notice-window-{number}.png"))
        if extra_file:
            page.get_by_role("button", name="Dismiss messages", exact=True).click()
            expect(page.locator("#error")).to_be_hidden()
            expect(page.locator("#notice-pill")).to_be_hidden()
            # A real subsequent status refresh must not resurrect dismissed warnings.
            page.evaluate("window.archiveDidChange()")
            expect(page.locator("#error")).to_be_hidden()
            expect(page.locator("#notice-pill")).to_be_hidden()
            app.add_notice("warning", "A new warning", window_id=owner.search_window.window_id)
            page.evaluate("window.archiveDidChange()")
            expect(page.locator("#error")).to_contain_text("A new warning")
    finally:
        for window in pages[1:]:
            window.close()
        for api in (owner, sibling, other):
            api.close()
        app.shutdown()


def test_identical_busy_import_warning_reappears_after_dismissal(tmp_path: Path, page: Page) -> None:
    """DESKTOP: retrying the same blocked import issues a new visible notice after dismissal."""
    archive = build_deferred_archive(tmp_path)
    app, owner = open_headless(archive, tmp_path / "preferences.json")
    assert owner.document is not None
    sibling = GuiApi(archive, application=app, document=owner.document,
                     search_window=app.controller.new_search_window(owner.document))
    other_page = page.context.new_page()
    try:
        for window, api in ((page, owner), (other_page, sibling)):
            expose(window, api, SEARCH_BRIDGE_METHODS)
            window.goto((GUI_DIRECTORY / "index.html").as_uri() + "?query=subject:Parent")
            expect(window.locator("#result-list .tabulator-row")).to_have_count(1)
        with WriterLease.acquire(archive, str(archive), "busy import fixture", "busy-notice", "test"):
            assert not app.start_import(owner, [tmp_path / "input.eml"], scan_policy="not-scanned")
            page.evaluate("window.archiveDidChange()")
            expect(page.locator("#error")).to_contain_text("Import did not start:")
            first = owner.status()["notices"][-1]
            page.get_by_role("button", name="Dismiss messages", exact=True).click()
            expect(page.locator("#error")).to_be_hidden()
            page.evaluate("window.archiveDidChange()")
            expect(page.locator("#error")).to_be_hidden()
            assert not app.start_import(owner, [tmp_path / "input.eml"], scan_policy="not-scanned")
            page.evaluate("window.archiveDidChange()")
            expect(page.locator("#error")).to_be_visible()
            expect(page.locator("#error")).to_contain_text(first["message"])
            notices = owner.status()["notices"]
            assert len(notices) == 2 and notices[0]["message"] == notices[1]["message"]
            assert notices[0]["notice_id"] != notices[1]["notice_id"]
            page.evaluate("window.archiveDidChange()")
            expect(page.locator(".notice-history p")).to_have_count(1)
            other_page.evaluate("window.archiveDidChange()")
            expect(other_page.locator("#error")).to_be_hidden()
            expect(other_page.locator("#notice-pill")).to_be_hidden()
            # Distinct events may share a wall-clock timestamp; duplicate delivery is still one event.
            page.get_by_role("button", name="Dismiss messages", exact=True).click()
            issued = ApplicationNotice.model_validate(notices[-1])
            repeated = ApplicationNotice(created_at=issued.created_at, severity=issued.severity,
                                         message=issued.message, window_id=issued.window_id)
            assert repeated.created_at == issued.created_at and repeated.notice_id != issued.notice_id
            for _ in range(2):
                page.evaluate("notice => window.mailArchiverNotice(notice)", repeated.model_dump(mode="json"))
            expect(page.locator("#error")).to_be_visible()
            expect(page.locator(".notice-history p")).to_have_count(1)
    finally:
        other_page.close()
        sibling.close()
        owner.close()
        app.shutdown()


def test_refreshes_join_actual_completion_and_read_fresh_state_after_commands(page: Page) -> None:
    """DESKTOP: polling joins in-flight reads, while post-command refresh waits and reads again."""
    page.add_script_tag(path=str(GUI_DIRECTORY / "coordination.js"))
    result = page.evaluate("""async () => {
      const exercise = async () => {
      const gate = () => { let resolve; const promise = new Promise(done => { resolve = done; }); return {promise, resolve}; };
      const entered = [gate(), gate()], releases = [gate(), gate()];
      let calls = 0;
      const task = new RefreshTask(() => { const index = calls++; entered[index].resolve(); return releases[index].promise; });
      const first = task.run(), duplicate = task.run();
      if (first !== duplicate) throw new Error('concurrent callers did not share completion');
      await entered[0].promise;
      const fresh = task.fresh();
      if (calls !== 1) throw new Error('fresh read started before its predecessor finished');
      releases[0].resolve('old');
      await entered[1].promise;
      if (await first !== 'old' || await duplicate !== 'old') throw new Error('joined callers lost their result');
      releases[1].resolve('new');
      if (await fresh !== 'new' || calls !== 2) throw new Error('post-command read reused old state');
      let failures = 0;
      const retry = new RefreshTask(() => { if (!failures++) throw new Error('original failure'); return 'recovered'; });
      try { await retry.run(); throw new Error('expected rejection'); }
      catch (error) { if (error.message !== 'original failure') throw error; }
      return [calls, await retry.fresh()];
      };
      let timer;
      try {
        return await Promise.race([exercise(), new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error('refresh coordination did not finish')), 5000);
        })]);
      } finally { clearTimeout(timer); }
    }""")
    assert result == [2, "recovered"]


def test_picker_loading_keeps_rows_and_ignores_obsolete_responses(tmp_path: Path, page: Page) -> None:
    """Desktop: pending bridge requests show progress, preserve rows, and never look empty."""
    api = IdentityPickerApi(build_deferred_archive(tmp_path), "name")
    page.expose_function("real_identity_query", api.query)
    page.add_init_script("""window.identityQueries = [];
        window.pywebview = {api: {query: async filters => {
          await new Promise(resolve => window.identityQueries.push(resolve));
          return window.real_identity_query(filters);
        }}};
        window.addEventListener('DOMContentLoaded', () => window.dispatchEvent(new Event('pywebviewready')));""")
    page.goto((GUI_DIRECTORY / "identity.html").as_uri())
    expect(page.locator("#identity-loading")).to_contain_text("Loading archive identities")
    expect(page.locator("#empty")).to_be_hidden()
    expect(page.locator("#refresh")).to_be_disabled()
    previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
    previews.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(previews / "identity-loading.png"), full_page=True)
    page.evaluate("window.identityQueries.shift()()")
    expect(page.locator("tr.group")).to_have_count(2)
    expect(page.locator("#identity-loading")).to_be_hidden()
    page.locator("#refresh").click()
    expect(page.locator("#identity-loading")).to_be_visible()
    expect(page.locator("tr.group")).to_have_count(2)
    page.locator("#name-filter").fill("no such identity")
    page.wait_for_function("window.identityQueries.length === 2")
    page.evaluate("window.identityQueries.shift()()")
    expect(page.locator(".matrix")).to_have_attribute("aria-busy", "true")
    page.evaluate("window.identityQueries.shift()()")
    expect(page.locator("#identity-loading")).to_be_hidden()
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator("#refresh")).to_be_enabled()


def test_ingest_suspend_and_continue_controls_keep_application_open(tmp_path: Path, page: Page) -> None:
    """Desktop: suspend checkpoints a queued run, then Continue resumes the saved work."""
    archive = build_deferred_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    occupied, release = Barrier(9), Event()
    assert IngestWindowApi(archive, application=app, document=api.document).history()["can_resume"]

    def block() -> None:
        occupied.wait(timeout=fail_after(5))
        assert release.wait(fail_after(10)), "fixture release deadline expired"

    try:
        for _ in range(8):
            assert app._submit_task("suspend control fixture", block) is not None
        occupied.wait(timeout=fail_after(5))
        assert api.resume_processing(False, True)
        assert api.document is not None
        suspended_job = api.document.ingest_job
        assert suspended_job is not None
        controls = IngestWindowApi(archive, application=app, document=api.document)
        expose(page, controls, ("history", "suspend_import", "resume_import"))
        page.goto((GUI_DIRECTORY / "ingests.html").as_uri())
        page.get_by_role("button", name="Suspend", exact=True).click()
        expect(page.locator("#import-control-status")).to_contain_text("Suspending import")
        expect(page.locator("#suspend-import")).to_be_disabled()
        expect(page.locator("#resume-import")).to_be_disabled()
        previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
        previews.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(previews / "import-suspending.png"), full_page=True)
        release.set()
        assert suspended_job.finished.wait(fail_after(10)), "Suspended work did not finish"
        notify_status(page)
        expect(page.locator("#resume-import")).to_be_enabled()
        page.locator("#resume-import").click()
        wait_for_import(api)
        notify_status(page)
        expect(page.locator(".state-badge")).to_have_text("completed", timeout=15000)
        assert not unfinished_work(archive).incomplete
        expect(page.locator("#suspend-import")).to_be_disabled()
    finally:
        release.set()
        app.shutdown()
        api.close()


def test_incomplete_dialog_resumes_content_without_sources(tmp_path: Path, page: Page) -> None:
    """Recovery: leave work suspended unchanged; Continue enables both phases even with no remaining source."""
    archive = build_deferred_archive(tmp_path)
    (tmp_path / "input.eml").unlink()
    app, api = open_headless(archive, tmp_path / "preferences.json")
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        dialog = page.locator("#processing-dialog")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("checkbox")).to_have_count(0)
        suspended = unfinished_work(archive)
        expect(page.get_by_role("button", name="Leave import suspended", exact=True)).to_be_focused()
        page.keyboard.press("Enter")
        expect(dialog).not_to_be_visible()
        assert unfinished_work(archive) == suspended and suspended.content > 0
        # A repeated bridge-ready/focus notification must not reinstall the automatic prompt.
        page.evaluate("""async () => {
            window.dispatchEvent(new Event('pywebviewready'));
            window.dispatchEvent(new Event('focus'));
            await window.pywebview.api.status();
        }""")
        expect(dialog).not_to_be_visible()
        page.locator("#processing-open").click()
        expect(dialog).to_be_visible()
        page.get_by_role("button", name="Leave import suspended", exact=True).click()
        # A count/name navigation window opens results without interrupting for suspended work.
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?query=")
        expect(page.locator("#processing-open")).to_be_enabled()
        expect(dialog).not_to_be_visible()
        page.reload()
        expect(dialog).not_to_be_visible()
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        expect(dialog).to_be_visible()
        page.get_by_role("button", name="Continue Import", exact=True).click()
        expect(dialog).not_to_be_visible()
        if api.document and api.document.ingest_job:
            wait_for_import(api)
        assert not unfinished_work(archive).incomplete
        with connection(archive) as database:
            saved = load_processing_request(database)
            original = load_processing_request(database, source=True)
        assert saved is not None and saved.continue_ingest and saved.continue_content
        assert original is not None and not original.continue_content
        recovered = read_ingest_history(archive).statuses[0]
        assert recovered.processing_jobs_completed > 0 and not recovered.processing_active
        assert not any(notice.severity == "error" for notice in app.notices())
        page.reload()
        expect(dialog).not_to_be_visible()
        page.locator("#search").fill("subject:GUI")
        page.locator("#search").press("Enter")
        tag = page.locator(".attachment-tag")
        expect(tag).to_have_text("attachment")
        expect(tag).to_have_css("background-color", "rgb(242, 242, 242)")
        page.locator(".result-subject").click()
        expect(page.locator("#message-locations")).to_contain_text("MIME path 2")
        page.get_by_role("button", name="Open parent message").click()
        expect(page.locator("#message-subject")).to_have_text("Parent")
        assert not errors
    finally:
        api.close()


def test_continue_processing_disabled_until_background_work_finishes(tmp_path: Path, page: Page) -> None:
    """Desktop processing: resume disables immediately and every window tracks real active work."""
    plugin(tmp_path, "pause-content", '(item.archive.path / "processor-entered").touch()\nitem.wait_for_files((item.archive.path,), lambda: not (not (item.archive.path / "release-processor").exists()))\nreturn ProcessingResult()')
    manifest = tmp_path / "processors/pause-content/plugin.toml"
    manifest.write_text(manifest.read_text().replace('pipeline="ingest"', 'pipeline="content"'))
    source, archive = tmp_path / "input.eml", tmp_path / "archive"
    source.write_bytes(HEADER + b"\r\nresume button fixture\r\n")
    run_ingest(IngestRequest(archive=archive, roots=[str(source)], scan_policy="not-scanned",
        owner_rules=OwnerRules(include=["owner@example.test"]), continue_content=False, plugin_dir=[tmp_path]), terminal=False)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    assert api.document is not None
    observer_api = GuiApi(archive, application=app, document=api.document,
        search_window=app.controller.new_search_window(api.document))
    observer = page.context.new_page()
    try:
        expose(page, api, SEARCH_BRIDGE_METHODS)
        expose(observer, observer_api, SEARCH_BRIDGE_METHODS)
        for window in (page, observer):
            window.goto((GUI_DIRECTORY / "index.html").as_uri())
            window.get_by_role("button", name="Leave import suspended", exact=True).click()
            expect(window.locator("#processing-open")).to_be_enabled()
        page.locator("#processing-open").click()
        with WriterLease.acquire(archive, api.document.descriptor.identity, "button fixture busy", "button-busy", "test"):
            page.locator("#processing-continue").click()
            expect(page.locator("#processing-error")).to_contain_text("Processing could not start")
            expect(page.locator("#processing-open")).to_be_enabled()
        page.locator("#processing-continue").evaluate("""button => button.addEventListener('click', () => {
            window.resumeDisabledAtClick = document.getElementById('processing-open').disabled;
        })""")
        page.locator("#processing-continue").click()
        assert page.evaluate("window.resumeDisabledAtClick") is True
        notify_status(page, observer)
        expect(page.locator("#processing-dialog")).not_to_be_visible()
        expect(page.locator("#processing-open")).to_be_disabled()
        expect(observer.locator("#processing-open")).to_be_disabled()

        def processing_started() -> bool:
            status = latest_ingest_status(archive)
            return ((archive / "processor-entered").exists() and status is not None and status.state == "running"
                    and (status.processing_active or status.activity_kind == "processing"))

        wait_for_path_state((archive, status_directory(archive)), processing_started, timeout=fail_after(60))
        notify_status(page, observer)
        page.reload()
        expect(page.locator("#processing-open")).to_be_disabled()
        expect(page.locator("#ingest-status-line")).to_contain_text("processing tasks finished")
        assert (archive / "processor-entered").exists()
        previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
        previews.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(previews / "continue-processing-disabled.png"))
        job = api.document.ingest_job
        assert job is not None
        observer.evaluate("""() => {
            const overview = window.pywebview.api.ingest_overview;
            window.overviewDeliveries = [];
            window.pywebview.api.ingest_overview = async () => {
                const result = await overview();
                return new Promise(resolve => window.overviewDeliveries.push({result, resolve}));
            };
            window.olderOverview = refreshIngestOverview();
        }""")
        observer.wait_for_function("window.overviewDeliveries.some(item => item.result.active)")
        (archive / "release-processor").touch()
        assert job.finished.wait(fail_after(30)), "GUI processing did not finish"
        notify_status(page)
        expect(page.locator("#processing-open")).to_be_enabled()
        observer.evaluate("() => { window.newerOverview = refreshIngestOverview(); }")
        observer.wait_for_function("window.overviewDeliveries.some(item => !item.result.active)")
        observer.evaluate("""async () => {
            const delivery = window.overviewDeliveries.find(item => !item.result.active);
            delivery.resolve(delivery.result);
            await window.newerOverview;
        }""")
        expect(observer.locator("#processing-open")).to_be_enabled()
        observer.evaluate("""async () => {
            const delivery = window.overviewDeliveries.find(item => item.result.active);
            delivery.resolve(delivery.result);
            await window.olderOverview;
        }""")
        expect(observer.locator("#processing-open")).to_be_enabled()
        assert not unfinished_work(archive).incomplete
    finally:
        (archive / "release-processor").touch()
        observer.close()
        observer_api.close()
        api.close()
        app.shutdown()


def test_ingest_sources_show_account_and_server(tmp_path: Path, page: Page) -> None:
    """Desktop source labels resolve saved IMAP IDs while keeping locator options out of view."""
    archive = build_interrupted_archive(tmp_path)
    expose(page, IngestWindowApi(archive), ("history", "antivirus"))
    page.goto((GUI_DIRECTORY / "ingests.html").as_uri() + "?status=ingest-fixture-2")
    sources = page.locator(".source-list")
    expect(sources).to_have_text("IMAP: sam@example.test on imap.example.test:993")
    assert "saved-account" not in sources.inner_text()
    assert "archive=" not in sources.inner_text()
    assert "workers=" not in sources.inner_text()
    sources.scroll_into_view_if_needed()
    previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
    previews.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(previews / "imap-source-label.png"))


def test_processing_history_shows_jobs_instead_of_zero_source_progress(tmp_path: Path, page: Page) -> None:
    """Recovery UI: real history bridge renders recorded processor activity and avoids a false ETA."""
    archive = build_interrupted_archive(tmp_path)
    template = read_ingest_history(archive).statuses[0]
    now = datetime.now(UTC)
    worker = template.workers[0].model_copy(update={"phase": "processing mime", "path": "content job 42",
        "activity_done": 1665, "activity_total": None, "activity_unit": "jobs", "processing_jobs_completed": 1200})
    second = worker.model_copy(update={"worker": 2, "phase": "processing headers", "path": "message job 43",
                                       "processing_jobs_completed": 465})
    status = template.model_copy(update={"status_id": "ingest-processing-fixture", "state": "running",
        "started_at": now, "updated_at": now, "completed_at": None, "phase": "recovering archived content",
        "processing_active": True, "processing_job_id": 42, "processing_processor": "mime",
        "processing_jobs_completed": 1665, "active_workers": 2, "peak_workers": 2, "configured_workers": 2,
        "elapsed_seconds": 120, "workers": [worker, second], "percent": 0, "eta": "finalizing", "saved_messages_remaining": 37})
    status_file = IngestStatusFile(archive, status.status_id)
    status_file.write(status)
    expose(page, IngestWindowApi(archive), ("history", "antivirus"))
    page.goto((GUI_DIRECTORY / "ingests.html").as_uri() + f"?status={status.status_id}")
    expect(page.locator(".progress-caption")).to_contain_text("Processing saved mail")
    expect(page.locator(".progress-caption")).to_contain_text("1,665 tasks finished · Extracting message bodies and attachments")
    expect(page.locator(".progress-caption")).not_to_contain_text("finalizing")
    expect(page.locator(".statistics")).not_to_contain_text("Source messages")
    expect(page.locator(".statistics")).not_to_contain_text("Files")
    expect(page.locator(".statistics")).not_to_contain_text("Workers")
    expect(page.locator(".statistics")).not_to_contain_text("Peak workers")
    remaining = page.locator(".stat").filter(has_text="Messages requiring processing").locator("strong")
    expect(remaining).to_have_text("37")
    expect(page.locator(".processing-explanation")).to_contain_text("Each email stays in the count until all its tasks finish")
    status = status.model_copy(update={"updated_at": datetime.now(UTC), "processing_jobs_completed": 1700,
                                      "workers": [worker.model_copy(update={"processing_jobs_completed": 1235}), second]})
    status_file.write(status)
    page.evaluate("window.refreshHistory()")
    expect(page.locator(".progress-caption")).to_contain_text("1,700 tasks finished")
    expect(remaining).to_have_text("37")  # Completed tasks need not complete an entire email.
    status = status.model_copy(update={"updated_at": datetime.now(UTC), "saved_messages_remaining": 36,
                                      "processing_jobs_completed": 1701,
                                      "workers": [worker.model_copy(update={"processing_jobs_completed": 1236}), second]})
    status_file.write(status)
    page.evaluate("window.refreshHistory()")
    expect(remaining).to_have_text("36")
    rows = page.locator(".worker-table tbody tr")
    expect(rows.nth(0)).to_contain_text("Processing saved mail")
    expect(rows.nth(0)).to_contain_text("Extracting message bodies and attachments")
    expect(rows.nth(0).locator("td").last).to_have_text("1,236")
    expect(rows.nth(1).locator("td").last).to_have_text("465")
    expect(page.locator(".worker-table")).not_to_contain_text("1,665")
    expect(page.locator(".history-row.selected .history-summary")).to_contain_text("1,701 processing tasks finished")
    bar = page.get_by_role("progressbar", name="Processing jobs")
    assert bar.get_attribute("aria-valuenow") is None
    expect(page.locator(".progress-fill.indeterminate")).to_be_visible()
    previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
    previews.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(previews / "processing-progress.png"))
    # A processing stage stays meaningful between jobs; older rows have no reliable worker total.
    status_file.write(status.model_copy(update={"updated_at": datetime.now(UTC), "processing_active": False,
        "activity_kind": "processing", "saved_messages_remaining": None,
        "workers": [worker.model_copy(update={"phase": "idle", "processing_jobs_completed": None})]}))
    page.evaluate("window.refreshHistory()")
    expect(page.locator(".statistics")).to_contain_text("Processing tasks finished")
    expect(page.locator(".statistics")).not_to_contain_text("Source messages")
    expect(remaining).to_have_text("Unavailable")
    expect(page.locator(".worker-table tbody tr td").last).to_have_text("Unavailable")
    downloading = worker.model_copy(update={"phase": "fetching messages", "operation": "downloading",
        "path": "Inbox", "activity_done": 25, "activity_total": 100, "activity_unit": "messages"})
    scanning = second.model_copy(update={"phase": "scanning", "operation": "processing", "activity_unit": None})
    status_file.write(status.model_copy(update={"updated_at": datetime.now(UTC), "phase": "ingesting",
        "activity_kind": "source", "processing_active": False, "source_roots": ["imap://unavailable-account"],
        "workers": [downloading, scanning], "processed_messages": 25, "saved_messages_remaining": None}))
    page.evaluate("window.refreshHistory()")
    expect(rows.nth(0).locator("td").nth(1)).to_have_text("Downloading")
    expect(rows.nth(0)).to_contain_text("25 / 100 messages")
    expect(rows.nth(1).locator("td").nth(1)).to_have_text("Processing imported mail")
    expect(page.locator(".statistics")).to_contain_text("Source messages downloaded")
    expect(page.locator(".statistics")).to_contain_text("Download partitions finished")
    expect(page.locator(".statistics")).not_to_contain_text("Workers")
    expect(page.locator(".statistics")).not_to_contain_text("Peak workers")
    status_file.write(status.model_copy(update={"state": "completed", "updated_at": datetime.now(UTC),
        "activity_kind": "processing", "source_roots": ["imap://unavailable-account"],
        "processed_messages": 28, "files_processed": 8, "files_total": 8, "saved_messages_remaining": 0,
        "download_coverage": ImapDownloadCoverage(messages=25)}))
    page.evaluate("window.refreshHistory()")
    expect(page.locator(".statistics")).to_contain_text("Source messages downloaded")
    expect(page.locator(".statistics")).to_contain_text("Processing tasks finished")
    expect(remaining).to_have_text("0")
    expect(page.locator(".history-row.selected .history-summary")).to_contain_text("25 source messages")
    app, api = open_headless(archive, tmp_path / "preferences.json")
    search_page, about_page = page.context.new_page(), page.context.new_page()
    try:
        # Reinstall the intended running snapshot explicitly; no background
        # heartbeat may overwrite the completed snapshot checked above.
        status_file.write(status)
        expose(search_page, api, SEARCH_BRIDGE_METHODS)
        search_page.goto((GUI_DIRECTORY / "index.html").as_uri())
        expect(search_page.locator("#ingest-status-line")).to_contain_text("1,701 processing tasks finished · mime")
        expect(search_page.locator("#ingest-status-line")).not_to_contain_text("0.0%")
        expose(about_page, AboutApi(app), ("status",))
        about_page.goto((GUI_DIRECTORY / "about.html").as_uri())
        expect(about_page.locator(".activity")).to_contain_text("1,701 processing tasks finished · mime")
        expect(about_page.locator(".activity")).not_to_contain_text("0.0%")
    finally:
        search_page.close()
        about_page.close()
        api.close()
        app.shutdown()
    (archive / "status" / f"{status.status_id}.json").write_text(
        status.model_copy(update={"state": "failed"}).model_dump_json(), encoding="utf-8")
    page.reload()
    expect(page.locator(".state-badge")).to_have_text("failed")
    expect(page.locator(".progress-fill.indeterminate")).to_have_count(0)


def test_worker_columns_stay_fixed_during_status_changes(tmp_path: Path, page: Page) -> None:
    """DESKTOP: activity updates keep four columns stable; only task/source grows with the window."""
    archive = build_interrupted_archive(tmp_path)
    status = read_ingest_history(archive).statuses[0]
    worker = status.workers[0].model_copy(update={"phase": "idle", "processing_jobs_completed": 0})
    status = status.model_copy(update={"status_id": "ingest-column-fixture", "workers": [worker]})
    status_file = IngestStatusFile(archive, status.status_id)
    status_file.write(status)
    expose(page, IngestWindowApi(archive), ("history", "antivirus"))
    page.goto((GUI_DIRECTORY / "ingests.html").as_uri() + f"?status={status.status_id}")
    headings = page.locator(".worker-table th")
    operation = page.locator(".worker-table tbody td").nth(1)
    geometry = "cells => cells.map(cell => { const r = cell.getBoundingClientRect(); return [r.x, r.width]; })"
    fixed_widths: list[float] = []
    task_width = 0.0
    for width in (1000, 1440, 1800):
        page.set_viewport_size({"width": width, "height": 1000})
        status_file.write(status.model_copy(update={"workers": [worker], "updated_at": datetime.now(UTC)}))
        page.evaluate("window.refreshHistory()")
        expect(operation).to_have_text("Idle")
        baseline: list[list[float]] = headings.evaluate_all(geometry)
        current_widths = [baseline[index][1] for index in (0, 1, 3, 4)]
        if fixed_widths:
            assert current_widths == pytest.approx(fixed_widths)
            assert baseline[2][1] > task_width
        fixed_widths, task_width = current_widths, baseline[2][1]
        for phase, kind, label, unit in (
            ("fetching messages", "downloading", "Downloading", "messages"),
            ("scanning", "processing", "Processing imported mail", "messages"),
            ("processing mime", "processing", "Processing saved mail", "jobs"),
        ):
            active = worker.model_copy(update={"worker": 128, "phase": phase, "operation": kind,
                "path": "Inbox/" + "long-source-name" * 30, "activity_done": 123456789,
                "activity_total": 999999999, "activity_unit": unit, "processing_jobs_completed": 123456789})
            status_file.write(status.model_copy(update={"workers": [active], "updated_at": datetime.now(UTC)}))
            page.evaluate("window.refreshHistory()")
            expect(operation).to_have_text(label)
            for actual, expected in zip(headings.evaluate_all(geometry), baseline, strict=True):
                assert actual == pytest.approx(expected)
            # Long task/source text wraps within its expanding cell instead of overlapping progress.
            assert page.locator(".worker-path").evaluate("cell => cell.scrollWidth <= cell.clientWidth")


def test_history_startup_and_status_symbols(tmp_path: Path, page: Page) -> None:
    """Desktop accessibility: accepted startup is visible before a run snapshot; status uses symbols."""
    archive = build_interrupted_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    assert api.document is not None and api.search_window is not None
    document = api.document
    template = read_ingest_history(archive).statuses[0]
    job = IngestJob(operation_id="visible-startup", owner_window_id=api.search_window.window_id)
    lease = WriterLease.acquire(archive, document.descriptor.identity, "test", job.operation_id, "test")
    app.controller.begin_ingest(document.descriptor.document_id, job, lease)
    history_api = IngestWindowApi(archive, application=app, document=document)
    expose(page, history_api, ("history", "antivirus"))
    try:
        assert api.ingest_overview()["active"]
        page.goto((GUI_DIRECTORY / "ingests.html").as_uri())
        expect(page.locator("#starting-import")).to_contain_text("Starting — preparing archive…")
        expect(page.locator("#starting-import .state-dot")).to_have_text("✓")
        for state, symbol in (("failed", "X"), ("disk-full", "X"), ("stale", "X"),
                              ("interrupted", "Ⅱ"), ("completed", "✓"), ("running", "✓")):
            now = datetime.now(UTC)
            status = template.model_copy(update={"status_id": f"ingest-symbol-{state}", "state": state,
                "started_at": now, "updated_at": now, "completed_at": None, "failure_detail": None})
            IngestStatusFile(archive, status.status_id).write(status)
            page.evaluate("window.refreshHistory()")
            dot = page.locator(f".state-dot.{state}").last
            expect(dot).to_have_text(symbol)
            expect(dot).to_have_css("width", "22px")
            expect(dot).to_have_css("height", "22px")
            expect(dot).to_have_attribute("aria-hidden", "true")
            expect(page.locator("#starting-import")).to_be_hidden()
            if state == "failed":
                expect(page.locator(".history-row.selected .state-dot")).to_have_class("state-dot failed")
            page.locator(".history-row").filter(has=page.locator(f".state-dot.{state}")).last.click()
            expect(page.locator(".state-badge")).to_have_text(state)
        app.controller.finish_ingest(document.descriptor.document_id, job.operation_id, published=False)
        assert not history_api.history()["starting"]
        next_job = IngestJob(operation_id="startup-stopped", owner_window_id=api.search_window.window_id)
        next_lease = WriterLease.acquire(archive, document.descriptor.identity, "test", next_job.operation_id, "test")
        app.controller.begin_ingest(document.descriptor.document_id, next_job, next_lease)
        page.evaluate("window.refreshHistory()")
        expect(page.get_by_role("status")).to_be_visible()
        next_job.finished.set()
        page.evaluate("window.refreshHistory()")
        expect(page.get_by_role("status")).to_be_hidden()
        app.controller.finish_ingest(document.descriptor.document_id, next_job.operation_id, published=False)
        old_failure = page.locator(".history-row").filter(has=page.locator(".state-dot.failed"))
        old_failure.click()
        page.evaluate("window.refreshHistory()")
        expect(page.locator(".state-badge")).to_have_text("failed")
        fast_job = IngestJob(operation_id="fast-startup", owner_window_id=api.search_window.window_id)
        fast_lease = WriterLease.acquire(archive, document.descriptor.identity, "test", fast_job.operation_id, "test")
        app.controller.begin_ingest(document.descriptor.document_id, fast_job, fast_lease)
        now = datetime.now(UTC)
        fast_status = template.model_copy(update={"status_id": "ingest-fast-startup", "state": "completed",
            "started_at": now, "updated_at": now, "completed_at": now, "run_pk": template.run_pk + 1})
        IngestStatusFile(archive, fast_status.status_id).write(fast_status)
        app.controller.finish_ingest(document.descriptor.document_id, fast_job.operation_id, published=False)
        # No poll observed this operation's transient starting state or active job.
        page.evaluate("window.refreshHistory()")
        expect(page.locator(".state-badge")).to_have_text("completed")
        expect(page.locator(".detail-heading h1")).to_have_text(f"Ingest {fast_status.run_pk}")
        old_failure.click()
        page.evaluate("window.refreshHistory()")
        expect(page.locator(".state-badge")).to_have_text("failed")
        previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
        previews.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(previews / "ingest-status-symbols.png"))
    finally:
        if document.ingest_job is not None:
            app.controller.finish_ingest(document.descriptor.document_id, document.ingest_job.operation_id, published=False)
        api.close()


def test_resume_summary_suspended_stop_and_retained_notices(tmp_path: Path, page: Page) -> None:
    """Recovery requirement: informed decisions never auto-start; collapsed errors stay readable."""
    archive = build_interrupted_archive(tmp_path)
    app, api = open_headless(archive, tmp_path / "preferences.json")
    app.add_notice("error", "Synthetic startup warning: a long explanation that must remain available.")
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        dialog = page.locator("#processing-dialog")
        expect(dialog).to_be_visible()
        expect(page.locator("#processing-imports")).to_contain_text("sam@example.test on imap.example.test:993")
        expect(page.locator("#processing-imports")).to_contain_text("Import started:")
        expect(page.locator("#processing-imports")).to_contain_text("interruption time unknown")
        expect(page.locator("#processing-imports")).to_contain_text("Messages imported: 10 · Duplicates ignored: 6")
        assert api.document is not None and api.document.ingest_job is None
        previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
        previews.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(previews / "import-resume.png"))
        expect(dialog.get_by_role("checkbox")).to_have_count(0)
        expect(dialog).to_contain_text("keeps messages already archived")
        page.get_by_role("button", name="Leave import suspended", exact=True).click()
        expect(dialog).not_to_be_visible()
        expect(page.locator("#error")).to_contain_text("Synthetic startup warning")
        page.get_by_role("button", name="Collapse messages", exact=True).click()
        expect(page.locator("#notice-pill")).to_be_visible()
        page.screenshot(path=str(previews / "notice-pill.png"))
        page.get_by_role("button", name="Messages (1)", exact=True).click()
        expect(page.locator("#error")).to_contain_text("Synthetic startup warning")
        page.evaluate("window.mailArchiverNotice('Second warning with <script>literal text</script>')")
        expect(page.locator("#error")).to_contain_text("Synthetic startup warning")
        expect(page.locator("#error")).to_contain_text("Second warning with <script>literal text</script>")
        assert page.locator("#error script").count() == 0
        page.get_by_role("button", name="Collapse messages", exact=True).click()
        page.get_by_role("button", name="Messages (2)", exact=True).press("Enter")
        expect(page.locator("#error")).to_contain_text("Second warning")
        page.screenshot(path=str(previews / "notice-expanded.png"))
        page.reload()
        expect(dialog).to_be_visible()
        page.get_by_role("button", name="Stop import", exact=True).click()
        expect(dialog).not_to_be_visible()
        assert not unfinished_work(archive).incomplete
        assert not IngestWindowApi(archive, application=app, document=api.document).history()["can_resume"]
        page.reload()
        expect(dialog).not_to_be_visible()
        assert api.document.ingest_job is None
        page.screenshot(path=str(tmp_path / "retained-notice.png"))
    finally:
        api.close()


def test_selector_tiles_roles_dates_and_preserved_terms(tmp_path: Path, page: Page) -> None:
    """Real completion bridge supports every tile, name lookup and date normalization."""
    from mailarchiver.gui_app import GuiApi
    from tests.test_search_completion import completion_archive

    api = GuiApi(completion_archive(tmp_path))
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        page.locator("#processing-later").click()
        search = page.locator("#search")
        search.fill("si")
        expect(page.locator("#search-suggestions")).to_be_hidden()
        search.fill("simson")
        expect(page.locator(".suggestion-option").first).to_contain_text("any:")
        page.locator(".suggestion-option").first.click()
        tile = page.locator(".search-chip")
        expect(tile.locator("select option")).to_have_text(["Any: (2)", "From: (1)", "To: (1)", "Cc: (1)"])
        expect(page.locator(".result-subject")).to_have_count(2)
        for role in ("from", "to", "cc"):
            tile.locator("select").select_option(role)
            expect(page.locator(".result-subject")).to_have_count(1)
        tile.locator("button").click()
        search.fill("bcc:hidden")
        expect(page.locator(".suggestion-option").first).to_contain_text("bcc:")
        search.press("ArrowDown")
        search.press("Enter")
        expect(tile.locator("select")).to_have_value("bcc")
        expect(page.locator(".result-subject")).to_have_count(1)
        tile.locator("button").click()
        search.fill("January 5, 2020")
        dates = page.locator(".suggestion-option").filter(has=page.locator(".suggestion-icon", has_text="date:"))
        dates.click()
        expect(tile.locator("select")).to_have_value("date")
        expect(tile.locator(".search-chip-label")).to_have_text("2020-01-05")
        expect(page.locator(".result-subject")).to_have_count(3)
        for role in ("before", "after"):
            tile.locator("select").select_option(role)
            expect(page.locator(".result-subject")).to_have_count(0)
        tile.locator("button").click()
        search.fill("subject:Simson from:simson")
        expect(page.locator(".suggestion-option").first).to_contain_text("from:")
        page.locator(".suggestion-option").first.click()
        expect(search).to_have_value("subject:Simson")
        expect(page.locator(".result-subject")).to_have_count(1)
    finally:
        api.close()


def test_suggestion_timeout_is_visible_and_requires_an_explicit_retry(
    tmp_path: Path, page: Page, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DESKTOP: an actual pending/error reply ends the consumer instead of starting another wait."""
    import mailarchiver.gui_app as gui_module
    from tests.test_search_completion import completion_archive

    api = GuiApi(completion_archive(tmp_path))
    occupied, release = Barrier(api._suggestion_executor._max_workers + 1), Event()

    def hold() -> None:
        occupied.wait(timeout=fail_after(10))
        assert release.wait(fail_after(10)), "Suggestion fixture was not released"

    blockers = [api._suggestion_executor.submit(hold) for _ in range(api._suggestion_executor._max_workers)]
    timeout = gui_module.WORK_RESULT_TIMEOUT_SECONDS
    try:
        occupied.wait(timeout=fail_after(10))
        monkeypatch.setattr(gui_module, "WORK_RESULT_TIMEOUT_SECONDS", 0)
        expose(page, api, SEARCH_BRIDGE_METHODS)
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        page.locator("#processing-later").click()
        page.evaluate("""() => {
            const original = window.pywebview.api.suggestions_status;
            window.suggestionWaitCalls = 0;
            window.pywebview.api.suggestions_status = (...args) => {
                window.suggestionWaitCalls++;
                return original(...args);
            };
        }""")
        page.locator("#search").fill("simson")
        expect(page.locator("#error")).to_contain_text("Timed out")
        assert page.evaluate("window.suggestionWaitCalls") == 1
        future = api._suggestion_future
        assert future is not None and not future.done()
        release.set()
        for blocker in blockers:
            blocker.result(timeout=fail_after(5))
        future.result(timeout=fail_after(5))
        monkeypatch.setattr(gui_module, "WORK_RESULT_TIMEOUT_SECONDS", timeout)
        page.locator("#search").fill("simson ")
        expect(page.locator(".suggestion-option").first).to_contain_text("any:")
        assert page.evaluate("window.suggestionWaitCalls") == 2
    finally:
        release.set()
        api.close()


def test_about_disconnected_archive_is_observational_and_displays_health_failure(tmp_path: Path, page: Page) -> None:
    """DESKTOP: unavailable disk health is displayed without creating a notice/refresh feedback loop."""
    from mailarchiver.application import ApplicationController, ApplicationPreferencesStore
    from mailarchiver.gui_app import PyWebViewApplication

    controller = ApplicationController(ApplicationPreferencesStore(tmp_path / "preferences.json"))
    document = controller.create_document(tmp_path / "archive")
    controller.new_search_window(document)
    app = PyWebViewApplication(controller)
    assert document.path is not None
    document.path.rename(tmp_path / "disconnected")
    try:
        expose(page, AboutApi(app), ("status",))
        page.goto((GUI_DIRECTORY / "about.html").as_uri())
        expect(page.locator("#disk")).to_contain_text("Free disk space unavailable")
        for _ in range(3):
            page.evaluate("refresh()")
        assert app.about_status().disk_error
        assert app.notices() == []
    finally:
        app.shutdown()


@pytest.mark.parametrize("dragging", [False, pytest.param(True, marks=pytest.mark.dragging)])
def test_archive_name_picker_saves_filtered_merge_and_rename(tmp_path: Path, page: Page, dragging: bool) -> None:
    """Filters and real drag edits preserve hidden addresses, distinct counts and database state."""
    archive = build_deferred_archive(tmp_path)
    run_ingest(resume_request(archive, False, True), terminal=False)
    api = IdentityPickerApi(archive, "name")
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    expose(page, api, ("query", "update"))
    page.goto((GUI_DIRECTORY / "identity.html").as_uri())
    expect(page.locator("tr.group")).to_have_count(4)
    expect(page.locator("#run-matcher")).to_be_disabled()
    page.locator("#domain-filter").fill("example.ac.uk")
    expect(page.locator("tr.group")).to_have_count(3)
    groups = PickerPage.model_validate(api.query({"domain": "example.ac.uk"})).groups
    sender = next(group for group in groups if group.label == "Sender")
    signature = next(group for group in groups if group.label.startswith("signature@"))
    if dragging:
        page.locator(f'tr.group[data-group-id="{signature.id}"]').drag_to(page.locator(f'tr.group[data-group-id="{sender.id}"]'))
    expect(page.locator("tr.group")).to_have_count(2 if dragging else 3)
    page.locator(f'tr.group[data-group-id="{sender.id}"] .row-label').click()
    page.locator("#canonical-name").fill("Saved GUI Name")
    page.get_by_role("button", name="Save name").click()
    expect(page.locator("tr.group").filter(has_text="Saved GUI Name")).to_have_count(1)
    page.locator("#name-filter").fill("Saved GUI Name")
    expect(page.locator("tr.group")).to_have_count(1)
    expect(page.locator("tr.address")).to_have_count(len(sender.addresses) + (len(signature.addresses) if dragging else 0))
    expect(page.locator("tr.group .number")).to_have_text(["1", "1"])
    expect(page.get_by_role("button", name="Signatures", exact=True)).to_be_visible()
    page.screenshot(path=str(tmp_path / "identity-counts.png"), full_page=True)
    page.locator("#start-date").fill("2025-01-01")
    expect(page.locator("tr.group")).to_have_count(0)
    page.reload()
    expect(page.locator("tr.group").filter(has_text="Saved GUI Name")).to_have_count(1)
    assert not errors


def test_archive_institution_picker_groups_subdomains(tmp_path: Path, page: Page) -> None:
    """The institution subclass reads the same archived addresses and saves organization names."""
    archive = build_deferred_archive(tmp_path)
    run_ingest(resume_request(archive, False, True), terminal=False)
    api = IdentityPickerApi(archive, "institution")
    expose(page, api, ("query", "update"))
    page.goto((GUI_DIRECTORY / "identity.html").as_uri() + "?kind=institution")
    expect(page.locator("tr.group")).to_have_count(2)
    group = page.locator("tr.group").filter(has_text="example.ac.uk")
    expect(group.locator(".number")).to_have_text(["2", "1"])
    group.locator(".row-label").click()
    expect(page.locator("#move")).to_be_disabled()
    page.locator("#canonical-name").fill("Example University")
    page.get_by_role("button", name="Save name").click()
    expect(page.locator("tr.group").filter(has_text="Example University")).to_have_count(1)
    page.locator("#domain-filter").fill("lab.")
    expect(page.locator("tr.address")).to_have_count(1)


def test_sender_selector_cannot_become_a_subject_filter(tmp_path: Path, page: Page) -> None:
    """Regression: from:simsong searches senders even after selecting an autocomplete suggestion."""
    from mailarchiver.__main__ import IngestRequest
    from mailarchiver.gui_app import GuiApi
    from mailarchiver.owner_rules import OwnerRules

    source = tmp_path / "source"
    source.mkdir()
    for number, (sender, subject) in enumerate((("simsong@example.test", "Sender match"),
                                              ("other@example.test", "from:simsong"))):
        (source / f"{number}.eml").write_bytes((f"From: {sender}\nTo: owner@example.test\n"
            f"Message-ID: <selector-{number}@example.test>\nDate: Tue, 02 Jan 2024 10:00:00 +0000\n"
            f"Subject: {subject}\n\nTest message\n").encode())
    archive = tmp_path / "archive"
    run_ingest(IngestRequest(archive=archive, roots=[str(source)], scan_policy="not-scanned",
                            owner_rules=OwnerRules(include=["owner@example.test"])), terminal=False)
    api = GuiApi(archive)
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        search = page.locator("#search")
        search.fill("simsong")
        expect(page.locator("#search-suggestions")).to_be_visible()
        search.press("ArrowDown")
        search.fill("from:simsong")
        expect(page.locator("#search-suggestions")).to_be_visible()
        expect(page.locator(".suggestion-icon")).to_have_text(["from:", "from:"])
        search.press("Enter")
        expect(page.locator(".result-subject")).to_have_text(["Sender match"])
        expect(search).to_have_value("from:simsong")
        expect(page.locator(".search-chip")).to_have_count(0)
        search.fill('subject:"from:simsong"')
        search.press("Enter")
        expect(page.locator(".result-subject")).to_have_text(["from:simsong"])
    finally:
        api.close()


def test_picker_double_click_and_count_navigation(tmp_path: Path, page: Page) -> None:
    """Desktop requirement: actual click events open searchable names and exact count projections."""
    archive = build_deferred_archive(tmp_path)
    run_ingest(resume_request(archive, False, True), terminal=False)
    picker = IdentityPickerApi(archive, "name")
    opened: list[dict[str, object]] = []

    def search(selection: dict[str, object]) -> dict[str, object]:
        result = picker.search(selection)
        opened.append(result)
        return result

    expose(page, picker, ("query", "update"))
    page.expose_function("bridge_search", search)
    page.add_init_script("window.pywebview.api.search = (...args) => window.bridge_search(...args);")
    page.goto((GUI_DIRECTORY / "identity.html").as_uri())
    group = page.locator("tr.group").filter(has=page.locator(".row-label", has_text="Sender"))
    group.locator(".row-label").dblclick()
    expect(page.locator("#status")).to_have_text("Opened search in a new window.")
    assert opened.pop()["query"] == "any:Sender"
    group.locator(".row-label").press("Enter")
    page.wait_for_function("document.querySelector('#status').textContent === 'Opened search in a new window.'")
    page.locator("#domain-filter").fill("lab.")
    expect(page.locator("tr.group")).to_have_count(1)
    page.locator("#start-date").fill("2024-01-02")
    page.locator("#end-date").fill("2024-01-02")
    expect(page.locator("tr.group .message-count").first).to_have_text("1")
    # Hold the real bridge response to verify pending feedback and duplicate-click handling.
    page.evaluate("""() => { window.realCountSearch = window.pywebview.api.search;
        window.pywebview.api.search = async (...args) => {
          await new Promise(resolve => window.finishCountSearch = resolve);
          return window.realCountSearch(...args);
        }; }""")
    page.locator("tr.group .message-count").first.click()
    expect(page.locator("#identity-loading")).to_contain_text("Opening 1 header message for Sender")
    expect(page.locator(".matrix")).to_have_attribute("aria-busy", "true")
    page.locator("tr.group .message-count").first.click()
    before = len(opened)
    page.evaluate("window.finishCountSearch()")
    expect(page.locator("#status")).to_have_text("Opened search in a new window.")
    expect(page.locator("#identity-loading")).to_be_hidden()
    assert len(opened) == before + 1
    result = opened[-1]
    scope = result["identity_messages"]
    assert isinstance(scope, dict) and scope["kind"] == "header"
    previews = GUI_DIRECTORY.parent / ".tmp/gui-previews"
    previews.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(previews / "identity-navigation.png"), full_page=True)
    reader = page.context.new_page()
    api = GuiApi(archive)
    expose(reader, api, SEARCH_BRIDGE_METHODS)
    try:
        reader.goto((GUI_DIRECTORY / "index.html").as_uri() + "?" + urlencode({
            "query": "", "identity-messages": json.dumps(scope)}))
        expect(reader.locator(".result-subject")).to_have_text(["Parent"])
        expect(reader.locator(".search-chip")).to_contain_text("Sender · Messages · 2024-01-02")
        reader.evaluate("window.archiveDidChange()")
        expect(reader.locator("#result-status")).to_have_text("1 message")
        reader.screenshot(path=str(previews / "identity-scoped-search.png"))
        reader.locator("#search").fill("childtoken")
        reader.locator("#search").press("Enter")
        expect(reader.locator(".result-subject")).to_have_count(0)
        reader.get_by_role("button", name="Remove identity messages filter").click()
        expect(reader.locator(".result-subject")).to_have_text(["GUI child"])
        reader.screenshot(path=str(previews / "identity-search.png"))
    finally:
        reader.close()
        api.close()


@pytest.mark.parametrize("merge", [False, pytest.param(True, marks=pytest.mark.dragging)])
def test_name_picker_phone_disclosure_expands_rows_and_keeps_single_number_plain(tmp_path: Path,page: Page, merge: bool) -> None:
    """Phone requirement: actual saved signature observations display and disclosure expands the row."""
    archive=build_phone_archive(tmp_path)
    api=IdentityPickerApi(archive,'name')
    groups=PickerPage.model_validate(api.query({})).groups
    first=next(group for group in groups if group.addresses[0].address=='first@example.test')
    second=next(group for group in groups if group.addresses[0].address=='second@example.test')
    expose(page,api,('query','update','search'))
    page.goto((GUI_DIRECTORY/'identity.html').as_uri())
    multiple=page.locator(f'tr.group[data-group-id="{first.id}"]')
    single=page.locator(f'tr.group[data-group-id="{second.id}"]')
    expect(multiple.locator('summary')).to_have_text('2 phone numbers')
    collapsed=multiple.evaluate('(row)=>row.offsetHeight')
    multiple.locator('summary').click()
    expect(multiple.locator('.phone-numbers li')).to_have_text(['+1 (617) 555-0102','+44 20 7946 0958'])
    assert multiple.evaluate('(row)=>row.offsetHeight')>collapsed
    multiple.locator('summary').press('Enter')
    expect(multiple.locator('.phone-numbers li').first).to_be_hidden()
    expect(single.locator('.phone-column')).to_have_text('+1 (617) 555-0102')
    expect(single.locator('summary')).to_have_count(0)
    if merge:
        single.drag_to(multiple)
        expect(page.locator('tr.group').filter(has_text='Avery Morgan')).to_have_count(1)
    expect(multiple.locator('summary')).to_have_text('2 phone numbers')
    multiple.locator('summary').click()
    previews=GUI_DIRECTORY.parent/'.tmp/gui-previews'
    previews.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(previews/'name-phones.png'),full_page=True)
    page.locator('#end-date').fill('2024-01-02')
    expect(multiple.locator('.phone-column')).to_have_text('+1 (617) 555-0102')
    expect(multiple.locator('summary')).to_have_count(0)


def test_original_imap_folder_names_are_readable_and_selectable(tmp_path: Path, page: Page) -> None:
    """Desktop requirement: real sidebar displays decoded Gmail names and filters by stored tokens."""
    archive = make_gui_archive(tmp_path)
    add_tree_source(archive, '{"stable_id":"imap-sidebar"}', "IMAP", "%5BGmail%5D/All%20Mail", "imap", [1])
    api = GuiApi(archive, e2e_directory=tmp_path, preferences_file=tmp_path / "filters.json")
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        page.locator("#show-original-folders").check()
        gmail = page.locator('.mailbox-node[data-label="[Gmail]"]')
        all_mail = page.locator('.mailbox-node[data-label="All Mail"]')
        expect(gmail).to_contain_text("[Gmail] (1)")
        expect(all_mail).to_contain_text("All Mail (1)")
        expect(page.locator("#mailbox-tree")).not_to_contain_text("%20")
        all_mail.locator('input[type="checkbox"]').check()
        expect(page.locator("#result-status")).to_have_text("1 message")
        expect(page.locator(".result")).to_have_count(1)
        page.screenshot(path=str(tmp_path / "imap-folder-labels.png"))
    finally:
        api.close()


def test_shutdown_overlay_dims_content_and_blocks_interaction(tmp_path: Path, page: Page) -> None:
    """Desktop Quit requirement: confirmed shutdown stays visible over dialogs and blocks editing."""
    archive = make_gui_archive(tmp_path)
    api = GuiApi(archive, e2e_directory=tmp_path, preferences_file=tmp_path / "filters.json")
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        search = page.locator("#search")
        search.fill("multipart")
        search.press("Enter")
        expect(page.locator(".result")).to_have_count(1)
        page.locator(".result").click()
        page.locator("#message-content").wait_for(state="visible")
        original_part = page.locator("#part-select").input_value()
        # Delay delivery of a real bridge result, leaving its production handler in flight.
        page.evaluate("""() => {
            const original = window.pywebview.api.saved_filter_sets;
            window.pywebview.api.saved_filter_sets = async (...args) => {
                const result = await original(...args);
                await new Promise(resolve => { window.releaseFilterReply = resolve; });
                return result;
            };
            window.filterManagerFinished = false;
            void openFilterManager().finally(() => { window.filterManagerFinished = true; });
        }""")
        page.wait_for_function("typeof window.releaseFilterReply === 'function'")
        page.evaluate("document.querySelector('#processing-dialog').showModal()")
        script = (GUI_DIRECTORY / "shutdown.js").read_text(encoding="utf-8")
        page.evaluate(script)
        overlay = page.get_by_role("dialog", name="Shutting down", exact=True)
        expect(overlay).to_be_visible()
        expect(overlay).to_have_text("Shutting down…")
        expect(overlay).to_have_css("background-color", "rgba(128, 128, 128, 0.2)")
        assert overlay.evaluate("element => getComputedStyle(element, '::backdrop').backgroundColor") == "rgba(0, 0, 0, 0)"
        expect(overlay).to_have_css("color", "rgba(0, 0, 0, 0.5)")
        assert page.locator("#processing-dialog").evaluate("element => !element.open")
        page.evaluate("window.releaseFilterReply()")
        page.wait_for_function("window.filterManagerFinished")
        expect(page.locator("#manage-filter-dialog")).not_to_be_visible()
        expect(overlay).to_be_visible()
        assert overlay.evaluate("element => { const r = element.getBoundingClientRect(); return r.x === 0 && r.y === 0 && r.width === innerWidth && r.height === innerHeight; }")
        page.keyboard.press("Escape")
        expect(overlay).to_be_visible()
        page.keyboard.press("Tab")
        page.keyboard.type("blocked")
        expect(search).to_have_value("multipart")
        for shortcut in ("Control+f", "Meta+f", "Control+2", "Meta+2"):
            page.keyboard.press(shortcut)
            expect(page.locator("#message-find")).to_be_hidden()
            expect(page.locator("#part-select")).to_have_value(original_part)
        page.evaluate(script)
        expect(page.locator("#shutdown-overlay")).to_have_count(1)
        page.screenshot(path=str(tmp_path / "shutdown-overlay.png"))
    finally:
        api.close()


def test_attachment_responses_cannot_cross_selection_or_newer_preview(tmp_path: Path, page: Page) -> None:
    """DESKTOP: delayed real attachment bytes cannot replace a newer message or preview."""
    risky = MULTIPART_MESSAGE.replace(b"filename=../report.pdf", b"filename=run.command").replace(b"application/pdf", b"application/octet-stream")
    archive = make_gui_archive(tmp_path, ((risky, "risky@example.test", "risky fixture", "2024-01-01T00:00:00+00:00"),))
    api = GuiApi(archive, e2e_directory=tmp_path)
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?" + urlencode({"query": "from:sender@example.net"}))
        expect(page.locator(".result")).to_have_count(3)
        page.evaluate("selectMessage(2)")
        page.evaluate("""() => {
            const actual = window.pywebview.api.attachment;
            window.attachmentReplies = [];
            window.pywebview.api.attachment = async (...args) => {
                const result = await actual(...args);
                await new Promise(resolve => window.attachmentReplies.push(resolve));
                return result;
            };
            window.oldPreview = previewAttachment(state.view.attachments.find(item => item.content_type === 'application/pdf'));
        }""")
        page.wait_for_function("window.attachmentReplies.length === 1")
        page.evaluate("selectMessage(1)")
        page.evaluate("selectMessage(2)")
        page.evaluate("async () => { window.attachmentReplies.shift()(); await window.oldPreview; }")
        expect(page.locator("#attachment-preview iframe")).to_have_count(0)
        page.evaluate("() => { window.firstPreview = previewAttachment(state.view.attachments.find(item => item.content_type === 'application/pdf')); }")
        page.wait_for_function("window.attachmentReplies.length === 1")
        page.evaluate("() => { window.newPreview = previewAttachment(state.view.attachments.find(item => item.content_type === 'application/pdf')); }")
        page.wait_for_function("window.attachmentReplies.length === 2")
        page.evaluate("async () => { window.attachmentReplies.pop()(); await window.newPreview; }")
        preview = page.locator("#attachment-preview iframe")
        expect(preview).to_have_count(1)
        current = preview.get_attribute("src")
        page.evaluate("async () => { window.attachmentReplies.shift()(); await window.firstPreview; }")
        assert preview.get_attribute("src") == current
        dialogs: list[str] = []
        def dismiss(dialog: Dialog) -> None:
            dialogs.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", dismiss)
        page.evaluate("selectMessage(3)")
        page.evaluate("""() => {
            const actual = window.pywebview.api.open_attachment;
            window.pywebview.api.open_attachment = async (...args) => {
                const result = await actual(...args);
                await new Promise(resolve => { window.releaseOldOpen = resolve; });
                return result;
            };
            window.oldOpen = openAttachment(state.view.attachments.find(item => item.filename === 'run.command'));
        }""")
        page.wait_for_function("typeof window.releaseOldOpen === 'function'")
        page.evaluate("selectMessage(1)")
        page.evaluate("selectMessage(3)")
        page.evaluate("async () => { window.releaseOldOpen(); await window.oldOpen; }")
        assert dialogs == []
    finally:
        api.close()


def test_filter_manager_tracks_two_consecutive_renames_and_delete(tmp_path: Path, page: Page) -> None:
    """DESKTOP: the active saved filter follows its current name after every rename."""
    archive = make_gui_archive(tmp_path)
    add_tree_source(archive, '{"kind":"filter-audit"}', "Fixture", "Inbox", "mbox", [1, 2])
    api = GuiApi(archive, e2e_directory=tmp_path, preferences_file=tmp_path / "filters.json")
    api.save_filter_set("First", False, [])
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri())
        page.locator("#show-original-folders").check()
        page.locator("#filter-set").select_option("First")
        page.locator("#manage-filter-sets").click()
        row = page.locator(".filter-set-row").filter(has=page.get_by_role("textbox", name="Rename First", exact=True))
        row.locator("input").fill("Second")
        row.get_by_role("button", name="Rename", exact=True).click()
        expect(page.locator("#filter-set")).to_have_value("Second")
        row.locator("input").fill("Third")
        row.get_by_role("button", name="Rename", exact=True).click()
        expect(page.locator("#filter-set")).to_have_value("Third")
        row.get_by_role("button", name="Delete", exact=True).click()
        expect(page.locator("#filter-set")).to_have_value("__current")
        assert api.saved_filter_sets()["filter_sets"] == []
    finally:
        api.close()


def test_owner_options_ignore_status_started_before_a_successful_save(tmp_path: Path, page: Page) -> None:
    """DESKTOP: an old real settings snapshot cannot undo the just-saved owner rules."""
    app, search = open_headless(build_deferred_archive(tmp_path), tmp_path / "preferences.json")
    assert search.document is not None
    api = DocumentOptionsApi(search.document, app)
    expose(page, api, ("status", "update"))
    try:
        page.goto((GUI_DIRECTORY / "options.html").as_uri())
        expect(page.locator("#save")).to_be_enabled()
        page.evaluate("""() => {
            const actual = window.pywebview.api.status;
            let held = false;
            window.pywebview.api.status = async () => {
                const result = await actual();
                if (!held) {
                    held = true;
                    await new Promise(resolve => { window.releaseOldOptions = resolve; });
                }
                return result;
            };
            window.oldOptions = refreshOptions();
        }""")
        page.wait_for_function("typeof window.releaseOldOptions === 'function'")
        page.locator("#owner-include").fill("new-owner@example.test")
        page.locator("#save").click()
        expect(page.locator("#saved")).to_be_visible()
        page.evaluate("async () => { window.releaseOldOptions(); await window.oldOptions; }")
        expect(page.locator("#owner-include")).to_have_value("new-owner@example.test")
        assert api.status()["include"] == ["new-owner@example.test"]
    finally:
        search.close()
        app.shutdown()


@pytest.mark.parametrize(("transfer", "payload"), [("base64", b"%%%invalid%%%"), ("quoted-printable", b"=zz")])
@pytest.mark.parametrize("content_type", ["message/rfc822", "application/pdf"])
def test_invalid_attachment_keeps_parent_and_original_export_available(tmp_path: Path, page: Page, transfer: str, payload: bytes, content_type: str) -> None:
    """DESKTOP: actual UI isolates an attachment diagnostic while preserving parent and original export."""
    raw = malformed_attachment_message(transfer, payload, content_type)
    archive = make_gui_archive(tmp_path, ((raw, "bad-attachment@example", "readable parent", "2024-01-01T00:00:00+00:00"),))
    api = GuiApi(archive, e2e_directory=tmp_path)
    expose(page, api, SEARCH_BRIDGE_METHODS)
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?" + urlencode({"query": "subject:readable"}))
        page.locator(".result").click()
        expect(page.locator("#message-content")).to_contain_text("healthybody")
        row = page.locator(".attachment-unavailable")
        expect(row).to_contain_text("Cannot decode attachment")
        expect(row.locator("button")).to_have_count(0)
        page.screenshot(path=str(tmp_path / "invalid-attachment.png"), full_page=True)
        page.locator("#part-select").select_option(label="Raw Source")
        expect(page.locator("#message-content")).to_contain_text(payload.decode())
        exported = api.save_message(3)
        assert exported is not None and Path(exported).read_bytes() == raw
    finally:
        api.close()


@pytest.mark.parametrize("encoded", [False, True])
def test_deep_mime_still_opens_raw_source_and_saves_original(tmp_path: Path, page: Page, encoded: bool) -> None:
    """ARCHIVE/DESKTOP: the shipped reader exposes a saved unparseable message and its real Save control."""
    from mailarchiver.gui_service import RAW_PART_ID
    from tests.test_cli_processing import ingest
    from tests.test_message import deeply_nested_message, encoded_nested_message
    raw = HEADER + encoded_nested_message(80) if encoded else deeply_nested_message(HEADER, b"\r\n")
    archive, source = ingest(tmp_path, raw, "--defer-content")
    api = GuiApi(archive, e2e_directory=tmp_path)
    expose(page, api, SEARCH_BRIDGE_METHODS)
    page.expose_function("saved_original_exists", lambda: any(path.read_bytes() == raw for path in tmp_path.glob("saved-*.eml")))
    try:
        page.goto((GUI_DIRECTORY / "index.html").as_uri() + "?" + urlencode({"query": "subject:Parent"}))
        page.locator(".result").click()
        expect(page.locator("#part-select")).to_have_value(str(RAW_PART_ID))
        expect(page.locator("#message-content")).to_contain_text("Content-Transfer-Encoding: quoted-printable" if encoded else "boundary=b1099")
        expect(page.locator("#error")).to_be_hidden()
        page.locator("#save-message").click()
        page.wait_for_function("async () => await window.saved_original_exists()")
        page.screenshot(path=str(tmp_path / "deep-mime-raw-source.png"), full_page=True)
        assert source.read_bytes() == raw
    finally:
        api.close()
