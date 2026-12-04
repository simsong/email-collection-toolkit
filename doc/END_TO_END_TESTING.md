<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# End-to-end testing

The end-to-end suite answers a preservation question, not a coverage question:
can mailarchiver ingest a representative source tree, quarantine an infected
message, publish a valid archive, search the derived index, and retrieve the
verified messages through the user interface?

Run it only through the Makefile:

```console
make test-e2e
```

## Desktop boundary

The suite and pywebview bridge descriptions below cover the current Python
desktop on macOS and Windows. The compiled Rust UI was retired (see
[the retrospective](RUST_GUI_EXPERIMENTS.md)); its tests are historical. A Chromium
pass or skipped Cocoa test is not validation of the Windows WebView2 host;
Windows evidence comes from `make test-python-reader-native` and the installed
MSIX checks described in [MSIX packaging](RELEASING.md#msix-packaging).

## Import performance benchmark

`make benchmark-import` generates a deterministic ~50 MB synthetic corpus
(`scripts/perf_corpus.py`, `.test` addresses only, cached under `.tmp/`),
imports it with `--no-scan` into a scratch archive, and appends one JSON line
with commit, machine, per-phase seconds and messages/s to
`benchmarks/import/results.jsonl`. See `benchmarks/import/README.md`. Results
from different machines are not comparable; compare rows from the same machine.

## Synthetic name-resolution benchmark

The privacy-safe benchmark under `benchmarks/name_resolution/` captures the
five alias shapes needed to evaluate automatic name assembly: short initials,
concatenated names, numeric suffixes, and dotted names across organization,
public-mail, academic, university, and museum-style domains. All addresses
use reserved `.test` domains and the expected identity is synthetic.

Run it with:

```console
make benchmark-name-resolution
```

The current score measures only the header-only baseline; it is a benchmark
fixture for a future resolver, not a claim that address-only names are already
inferred.

Install the pinned Chromium build once with `make install-test-browser`.
`make test-e2e` is headless and does not create or flash a desktop window.

`make check` runs the ordinary tests first and then this suite. The end-to-end
test uses the committed, non-sensitive corpus under `e2e_tests/data/source`.
`make fixture-e2e` regenerates that corpus deterministically after an intentional
fixture change.

## Synchronizing background work

Tests wait on actual events, task futures, pipe output or native filesystem and
process-exit notifications. Register the notification before checking state or
starting work. Use a test-owned progress callback to hold a precise checkpoint
when testing cancellation; release it in `finally`. The real operation and its
durable-state assertions must still run. A completed database phase does not
establish completion of a command that also queues processor replay.
The rebuild probes run inside the existing owned-command supervisor: its
30-second operation budget also covers blocked teardown, and a diagnostic alarm
records thread stacks before the supervisor terminates and reaps descendants.

Readiness waits normally fail after 30 seconds; shorter responsiveness limits
and explicitly longer end-to-end operation budgets remain separate. Keep one
monotonic deadline across unrelated notifications. A notification means that
state may have changed, so inspect the actual result and propagate failures.
Browser tests await the real bridge reply while Playwright services callbacks;
blocking its Python thread on an event would prevent that reply from arriving.
Use `make test PYTEST_ARGS='...selected test paths...'` for focused validation.
Retain deliberate delays that exercise timeout or slow-worker behavior; do not
use sleeps to guess when another task has reached a checkpoint.
The interrupt regression also disables the console wakeup in a disposable child
to prove that ordinary signal handling cannot satisfy its notification assertion.

## Archive lifecycle

### Complete local test directory

`make test-corpus-import` runs a single complete import of `tests/data/`, with
the configured on-demand ClamAV scanner, a ten-minute subprocess deadline,
byte verification, installed archive verification, and a second idempotent
import. The orchestration and database assertions run in Rust through
`make test-import-e2e`, required by `make test-e2e` / `make check`.
Python remains the application under test and the installed portable verifier,
not the lifecycle test runner.
The reviewed `tests/expected-corpus.json` lists source fingerprints and retained
subjects/raw SHA-256 hashes. Failures list both found-but-unexpected and
expected-but-missing emails, including their subjects and hashes.

After an intentional fixture change, run `make update-corpus-expectations`
(the explicitly selected Rust golden-maintenance test), then review the JSON
diff. The updater requires a successful import, verification, and reimport;
never accept its output merely to make a failing test green. Git-ignored local
mailboxes have a separate expectation file in ignored checkout-root output
to keep private subjects out of Git. CI tests its complete tracked directory;
local runs also test the additional files present locally.

### Synthetic lifecycle and browser acceptance

The Rust lifecycle test performs a real CLI ingest with the
configured embedded ClamAV engine. It checks all of these boundaries together:

* discovery of MBOX, EML, and EMLX sources;
* exact and semantic deduplication, autosave exclusion, and source provenance;
* attachment extraction and message and attachment search indexes;
* canonical MBOX publication and the documented final-newline policy;
* BagIt manifests, catalogued byte locations, and hash verification;
* final typed per-run status history outside tag-manifest fixity;
* quarantine of one EICAR test message; and
* the installed, standard-library-only standalone verifier.

The complete EICAR signature is never stored in Git. The test constructs it
from separate fragments inside its private temporary source tree, ingests it,
and deletes that generated source immediately. The quarantine copy exists only
inside the disposable test archive.

The independent Rust `archive-verifier` also checks catalog/MBOX byte locations,
SHA-256, coverage, observations and search mappings. Deliberately altered SQL rows
and MBOX bytes must fail, including changes that preserve row counts. WAL headers
and database journals are refused before opening SQLite, preserving file
inventories. Run it with
`make verify-database ARCHIVE=...` after all writers stop. It supplements the
portable verifier; it does not recompute semantic hashes, parsed metadata or
search text, and does not validate processing/manual state or source completeness.
The Rust test process has a ten-minute child deadline. Failure artifacts remain
under `.tmp/rust-import-tests/`; success removes the disposable archive.
`make test-import-e2e` runs both migrated lifecycle tests. `make test-corpus-import`
runs only the golden corpus. Ordinary `make test-rust` leaves real-import and
explicit golden-update tests ignored; the required E2E gate selects imports and
always excludes golden updates. Browser tests still use their existing Python
fixture and pytest runner; their JavaScript migration is a separate step.

## Search-interface test layers

The interface has two distinct boundaries and should not make either one stand
in for the other.

### Browser acceptance test

The comprehensive interface test uses
[`pytest-playwright`](https://playwright.dev/python/docs/intro), Playwright's
official pytest integration. A pytest fixture constructs the real
`GuiApi` against the archive created by the lifecycle test. Playwright's
[`expose_function`](https://playwright.dev/python/docs/api/class-browsercontext#browser-context-expose-function)
binds those Python methods into the browser, and an initialization script
presents them under the same promise-returning `window.pywebview.api`
interface used by the application.

This is a test adapter, not a mock: searches, mailbox counts, message reads,
exports, filter-set persistence, and errors still execute the production Python
and SQLite code. Chromium is the required CI browser. Playwright WebKit is a
useful additional rendering-engine run, but it is not Apple's Cocoa WKWebView
host.

Playwright exercises the complete HTML interface:

* empty-query suppression, complete-archive query results, sorting, and attachment search;
* grouped substring completions, suggestion counts, address-role menus,
  subject filters, and the archive/message-count title;
* message selection, keyboard navigation, and search error display;
* MIME alternatives, raw source, safe HTML, and remote-content opt-in;
* attachment previews, risky-file confirmation, exports, and print dispatch;
* archive source and canonical-mailbox provenance;
* original-mailbox counts, selection unions, folder selection, and complete
  scoped results;
* hiding and restoring the tree, merged and explicit source volumes; and
* saving, cloning, selecting, renaming, and deleting filter sets;
* the main ingest-status line and its window action; and
* the separate ingest-history page, final statistics, and worker rows.

The test retains a Playwright trace on failure. Hosted Linux CI uploads the
result directory for seven days when the test job fails.

### Native macOS smoke test

The explicit local macOS target launches the real pywebview application in an
isolated subprocess using its Cocoa/WKWebView backend. It verifies that the
hidden window loads, pywebview injects the JavaScript-to-Python bridge, one real
search returns its highlight terms, and the application closes cleanly. This is
the boundary Chromium cannot test, and it is not run in CI/CD.

Run it explicitly with `make test-native-gui`. The native test window is created
hidden against a purpose-built one-message derived archive. It does not run
ingest or ClamAV. The smoke-only page calls the real `status()` and `search()`
bridge methods and sends one completion callback to Python. Its dedicated
bridge exposes only those three calls, and smoke mode omits the custom
application menu. Python never polls WKWebView with a synchronous JavaScript
evaluation. Secondary windows, dialogs, attachment openers, and exports are
therefore inaccessible in smoke mode. The comprehensive interaction flow
remains in headless Chromium; normal application behavior is unchanged.

`make test-native-html-find` is a separate opt-in macOS check and intentionally
briefly shows its window. It uses a static, scriptless HTML iframe to verify
WKWebView's computed active-match style and outer-pane scrolling when finder
navigation crosses from a header to an offscreen body match. It complements the
hidden bridge smoke and the Chromium interaction test; it does not exercise a
live archive part or native physical keyboard input.

The Chromium interaction test also delays a real `part()` bridge response while
the user starts Command-F/Command-G and selects another result. It proves that
the new result remains at its first finder match rather than accepting stale
keyboard work. It separately checks Command-A boundaries for result rows, plain
text, raw source, and nonselectable provenance.

The child process atomically writes a JSON report after each phase and has a
watchdog for bridge completion and Cocoa shutdown. Pytest independently bounds
the process, captures a five-second macOS process sample on an outer timeout,
and then terminates the whole process group. The Makefile retains these local
diagnostics in the checkout-root output directory selected by
`NATIVE_GUI_ARTIFACT_DIR`. Hosted CI does not launch
AppKit or WKWebView; its required GUI coverage is the complete headless Chromium
acceptance test.

Testing window contents through Cocoa accessibility, system dialogs, Finder
drag-out, and native-menu selection requires XCUITest/XCUIAutomation in a
logged-in macOS session.
That can be a local acceptance run or a self-hosted Mac runner if it becomes a
required release gate. Appium's Mac2 driver can expose XCUITest through
WebDriver, but adds infrastructure without increasing coverage for this
application. Swift Testing is for Swift logic and does not automate the UI.

## Native application menus

Mailarchiver passes custom **File** and **Window** menus to `webview.start`.
File supplies **New**, **Open…**, launch-time **Open Recent**,
**Import…**, and **Close** actions. Window supplies **New Search Window**, **Activity** and
the current About, search, and Activity window inventory. Every callback
resolves the active logical search window when invoked; opening an archive
creates a new document window rather than retargeting an existing one.
pywebview's Cocoa backend also creates these native defaults:

* the application menu: About, Services, Hide, Hide Others, Show All, and Quit;
* Edit: Cut, Copy, Paste, and Select All; and
* View: Enter Full Screen.

Before Cocoa creates those menus, the application sets its process and bundle
identity to **Email Collection Toolkit**, including version and copyright metadata and a
mail-archive system icon. Consequently the application menu and standard About
panel no longer identify the host Python interpreter.

There is currently no native Search or Help menu. Save Message, Print, mailbox
filtering, and filter-set management remain HTML toolbar controls. Command-1
through Command-9 select a displayable MIME part; Command-0 and Command-Shift-U
select raw RFC 5322 source. Those shortcuts are global JavaScript `keydown`
handlers and do not appear as native menu items.

The cross-platform `MenuAction` interface invokes Python but does not expose
keyboard equivalents or dynamic enabled state. A small AppKit adapter rebuilds
the active macOS menu when window or ingest state changes and disables **Close**
for About and for the search window that owns Import. The controller also
refuses that menu action and native close event. It sets Command-N/O/W and orders
the native menus as Application, File, Edit, View, Window. The opt-in
`make test-native-application` runs production About and search bridges, checks
About's version, disk space, warning rendering and recovery, opens an extensionless
fixture archive, and inspects native menu order and the Open shortcut. This catches
CSP and JSON serialization failures that the browser's injected bridge cannot.
The HTML controls remain available so browser acceptance tests exercise the
same underlying operations.

Playwright can test the HTML controls and dispatch the Command-key events, but
it cannot inspect or select Cocoa menu items. The native smoke test establishes
that pywebview created a working application shell; it does not assert the
contents of the inherited menu. Lifecycle pytest covers document identity,
read-only rejection of invalid saved databases, destination-safe New,
active-window routing, independent search state, real subprocess writer
contention and release, nonce-authenticated loopback assets, and shared ingest
state. XCUITest and a corresponding Windows native harness still need
to verify menu titles, enabled states, keyboard equivalents, activation,
file-open events, and dispatch in packaged applications under issues 72 and 76.

## Coverage boundaries

| Behavior | Lifecycle Rust / existing Python logic tests | Playwright | Native WKWebView | XCUITest |
|---|---:|---:|---:|---:|
| Ingest, ClamAV, BagIt, standalone verification | Yes | No | No | No |
| Real Python search and message services | Yes | Yes | Smoke | Optional |
| Complete HTML interaction | No | Yes | Smoke | Optional |
| Chromium rendering | No | Yes | No | No |
| Cocoa bridge injection and shutdown | No | No | Yes | Yes |
| Document identity, startup, and active-window routing | Yes | No | No | Yes |
| Independent Activity-window content and action routing | No | Yes | No | Yes |
| Native menu inspection, dialogs, Finder drag | No | No | No | Yes |

The required end-to-end gate is successful only when the archive lifecycle and
headless browser interface pass. A browser-only pass is not proof that the
macOS application shell works; `make test-native-gui` supplies separate local
smoke evidence. Required native evidence must come from
XCUITest/XCUIAutomation in a logged-in macOS session.

Owner-rule regression checks use `make test-owner-rules` for exact/glob matching,
exclusion precedence, YAML defaults, real fixture routing, raw-byte hashes, and
repeat-import verification. `make test-native-application` also exercises both
native owner fields with defaults, Continue/Cancel, and the persistent options
editor in a real Cocoa/WebKit process. These tests use disposable fixture archives.

The browser driver waits for the selected HTML part and its highlights before
checking body controls, and resolves result cards by message ID after asynchronous
preview updates replace their DOM nodes. This preserves the remote-content and
pending-find assertions while avoiding checks against unfinished or detached UI.

### Finder file export regression

Dragging diagnostics have the `dragging` pytest marker and are skipped unless
`TEST_DRAGGING=1`. Leave this variable unset in ordinary CI, candidate and release
builds on both macOS and Windows. Enable it only to reproduce a dragging bug
report, for example `make test-file-drag TEST_DRAGGING=1` on macOS or
`make test-python-reader-native TEST_DRAGGING=1` on Windows. The native probe
prints an explicit skip and records `dragging: "skipped"` when disabled; this
does not claim native gesture acceptance. Browser tests that combine gestures
with other checks retain a non-dragging variant in normal CI.

`make test-file-drag` verifies exact message export bytes, export-token lifetime
including concurrent close/preparation, isolation from same-name attachments and
later exports, and rejection of arbitrary pathname/URL text. With `TEST_DRAGGING=1`, macOS also exercises both
WebKit adapter paths with real Cocoa pasteboards and dragging-item writers,
requiring exactly one explicitly written item type, `public.file-url`, and
rejecting link and plain-text flavors. Cocoa-generated compatibility aliases
on the aggregate pasteboard are permitted. A
controlled `NSView` superclass records both injected entry points through real
Objective-C dispatch, including struct/BOOL arguments and repeated installation.
Only the final interactive AppKit drag session is replaced in that test. These
checks do not simulate a Finder drop. The browser acceptance driver separately
checks that result rows and the icon well share the same prepared export token
for single messages and modifier-selected multiple messages, with copy-only
transfers and stale transfer data cleared. To reproduce a dragging bug, a desktop check must drag
from both sources onto Finder or the Desktop and compare the resulting `.eml`
bytes with the verified export; repeat for a multi-selection ZIP and confirm no
`.fileloc` is created.

Browser selection checks locate the current result card by message primary key
after preview delivery reformats it; they do not retain detached card elements.
