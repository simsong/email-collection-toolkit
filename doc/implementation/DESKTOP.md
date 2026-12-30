<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Desktop implementation

Suggestion consumers handle error fields before completion. Native Close queues a
scoped notice and starts an off-main drain independent of the command executor.
Menu/ownership refresh retires unused document watches under the registry lock and
joins them after releasing it. Setup reuse performs native actions and menu
refresh outside its outer application lock. Watch ownership is removed only after
cleanup succeeds; shutdown uses the same boundary from a stable snapshot, and
quitting rejects new watches. About reports disk measurement errors in the typed
`disk_error` field and renders unavailable space without creating refresh notices.
The native Preferences probe checks actual visibility and uses Cocoa's display
capture for its image; no fixed-duration run-loop pump establishes readiness.
The standalone Windows Preferences probe joins that page's own `refresh()`
completion rather than assuming shared-page JavaScript helpers are loaded.

Current implementation and validation boundaries. Deferred feature designs
live in [plans](../plans/README.md); historical evidence does not validate this revision.

## Timeout status and screenshot identification

`IngestStatus.for_display` converts top-level legacy IMAP `TimeoutError` failures
and current timed-out pauses into short timeout snapshots without failure detail.
Legacy normalization requires an `imap_protocol.py` or `imaplib.py` frame in the
outer traceback, before any exception-chain section. Merely having an IMAP source
does not hide a PST, finalization or ambiguous-origin timeout.
History, search overview and About apply this read-only projection. Other failures,
including finalization failures with a nested timeout, retain their diagnostics.
Activity renders the timeout label, a yellow circle with a horizontal dash and saved
progress without a finalizing ETA. Persistent status files remain unchanged.
`make test-timeout-presentation` covers old snapshots, true failures and real TLS
pause/resume through the browser.

Cocoa menu refresh installs one identified `NSTitlebarAccessoryViewController`
with `NSLayoutAttributeRight` on each titled application window. Its label uses
the immutable launch `APPLICATION_VERSION` in parentheses and leaves the native
title and represented URL intact. Native lifecycle acceptance checks Search,
Activity, About and Untitled labels, right alignment and absence of duplicates,
and captures the synthetic Activity frame including its title bar. Windows menu
refresh adds one right-aligned version label and caption suffix, including utility
and Preferences windows. **Show Archive in Explorer** opens the active saved
archive folder through the Windows shell. Each window's document-menu availability
comes from its own document mapping, so utility activation cannot disable commands
in an underlying archive window. Native acceptance checks Preferences and standalone
message open/close against that invariant. Standalone viewers register their
archive as child-window context until Close, so their own New Search, Explorer
and customizable-list commands resolve the displayed message's archive.

## macOS document paths

`set_macos_document_path` is a macOS-only adapter that schedules
`NSWindow.setRepresentedURL_` through Cocoa's main loop. Search and Ingest
windows supply the archive's display path after creation and on native Show;
the immediate call also covers windows shown before event handlers are attached.
The legacy archive chooser refreshes the association when its selection changes.
Untitled windows supply no URL, and closed native windows are skipped. Cocoa
provides the proxy icon and ancestor menu while the existing custom title remains.
`make test-native-application` checks saved Search/Ingest URLs, no URL on About
or Untitled and retained titles on synthetic mail. The native path popup is also
checked through a real right-click during visual acceptance.

## Saved import recovery and notices

`processing_progress.saved_messages_remaining` joins unfinished jobs to
`message_state` and counts distinct non-null catalog message IDs. The existing
status/job index limits work to pending/running/failed queues; blocked jobs
remain included. `ProgressReporter` samples this read-only query on its owner
connection on processing progress changes, resets between stages and forces
the final sample. Optional `saved_messages_remaining` is
persisted with each snapshot and renders as **Messages requiring processing**
(Unavailable for old history). The explanation distinguishes finished tasks from
emails whose final task has finished, including periods when the count stays level.
Reporting
is a read-only helper independent of processing execution. `make test-ingest-progress` covers duplicate part/identity counts,
failures/blocked jobs, unpublished inputs, countdown snapshots, CLI completion
and browser rendering.

Optional processing fields in ingest snapshots default safely for old history.
`activity_kind` persists the source/processing stage independently of momentary
worker activity. Processing cards and history show finished tasks and average
tasks/second; source cards label IMAP containers as download partitions.
`ProgressReporter` initializes each worker's `processing_jobs_completed` to zero
and increments it only on that worker's job-finished event. It persists across
idle/task changes; the global count remains separate. Missing legacy totals
remain null and render Unavailable. Typed worker operations distinguish provider
fetches from imported-message processing. Source-style publication callbacks
cannot overwrite active processing lanes. The worker table separates operation,
readable task/source, source progress and finished processing tasks, omitting
inapplicable zero source counters during saved-mail work. Legacy recovery phase
labels render as Processing saved mail. Real gated jobs exercise unequal worker
counts and idle transitions; browser cases cover stage gaps, old snapshots and
mixed downloading/processing rows. Run these checks with `make test-ingest-progress`.
Completed source runs retain their source totals alongside processing totals.
The shared statistics renderer omits aggregate Workers and Peak workers cards;
individual worker rows retain their activity and finished-task totals.
`ingests.css` uses fixed table layout with 60/152/160/160-pixel widths for Thread,
Operation, source progress and finished tasks. The task/source column receives
the remaining width without a maximum; text wraps and a 680-pixel table minimum
keeps narrow windows readable through the detail pane's horizontal scrolling.
`make test-worker-columns` measures column positions across idle, downloading and
processing history updates and verifies that only task/source grows on resize.
`ingests.js` renders running processing activity with a striped indeterminate bar,
finished-job count, processor name and the worker's job activity. Source-file and
imported-message counters keep their original meaning; terminal/stale snapshots
never use the active-processing bar.
History uses 22-pixel circles with white check/X/pause symbols and visible state
labels, so color is supplementary. `IngestJob.started_at` lets the history bridge
expose accepted startup until a new run snapshot exists. The startup banner follows application and native filesystem notifications.
A newly appearing run is selected even if startup finishes between notifications; further refreshes preserve manual history selection.
Historical timeout display is normalized without rewriting saved failures. The finished-job card explains its unit.
The main search status line and About activity cards likewise show finished
processing jobs and the current processor instead of a source percentage/ETA.

`IngestWindowApi.history` adds typed `source_labels` for the Sources list using
`gui_processing.source_label`, shared with recovery summaries. Labels resolve
IMAP accounts from local configuration without keyring or network access; missing
or invalid configuration falls back to an unavailable-account label. Raw
`source_roots` and saved history files retain their resumable locators.
Expected configuration problems also populate typed history warnings and the
Activity warning banner. A per-window warning cache logs each changed condition
once, without validator frames or configuration values; history remains read-only.

`gui_processing.unfinished_work` groups typed unfinished run snapshots by source,
stopping at a completion or explicit abort. Rootless processing does not hide
source recovery. The bridge returns nonsecret source labels, first start, latest
final/heartbeat timestamp, interruption uncertainty and saved archived/duplicate
counts. IMAP labels read configuration without keyring access or a connection.
`processing.js` shows these details before the existing explicit resume call,
triggered by the **Continue Import** button in `index.html`. That button always
calls `resume_processing(true, true)`; the dialog has no phase checkboxes.
**Leave import suspended** and Escape close the dialog without a write.
The suspended action receives initial keyboard focus instead of Stop import.
**Stop import** uses the existing `abort_processing` bridge, retaining archived
messages and history. The bridge reserves
application writer activity so Quit waits for it and rejects later writes.
Processing controls initialize once per loaded window; the automatic recovery
check skips windows with startup query, identity-message or message parameters.
Focus/duplicate bridge-ready events do not prompt again; the explicit button still
opens saved work, and reopening the archive without navigation parameters asks again.
`abort_processing` holds the
writer lease, rejects changed source status IDs, atomically stores typed aborted
IDs in `processing_settings` and changes outstanding jobs to the existing
`aborted` state. Status snapshots and canonical data remain intact. Explicit
message admission retries user-cancelled unpublished ingest roots; cancelled
derived jobs remain aborted until explicit rebuilding regenerates their inputs.

`app.js` retains notice text in window memory, rendered with
`textContent`. The banner stays expanded until the user selects Collapse or Dismiss;
Collapse leaves a keyboard-operable message pill. Reopening shows scrollable history and a
Collapse button without a timeout. Warning-only history uses yellow. Dismiss
clears the visible history and pill while retaining seen backend notice IDs,
so status refreshes cannot replay them; a newly issued UUID remains visible even
if its timestamp matches an earlier notice.
Native pushes carry the same serialized notice as status-event refresh. New warnings retain previous text. Native
notices also remain in About for the application session. Bridge-start and
processing errors use the same banner. `make test-gui-processing` exercises real
archive/bridge continuation, deferral, lease conflicts, stale abort rejection,
recorded crash snapshots and browser interactions. `make test-imap` checks the
summary against a real interrupted disposable TLS IMAP download.

`ApplicationNotice.window_id` optionally scopes a notice to a logical search
window. Import preflight, command failures and results retain that scope;
`IngestCompletion` captures the final owner and refresh targets under the same
document lock that clears the job, serializing concurrent Close transfer.
The import worker shares its mutable `ApplicationTask` notice scope with the future
registry and updates it from completion before refreshing native windows, so an
escaping refresh error is reaped for the transferred owner as well.
`add_notice` filters native pushes, and `GuiApi.status` uses `window_notices` so later polls cannot leak
another window's history. Every issuance is retained and pushed even when severity,
text and scope match the previous notice. The frontend deduplicates repeated
delivery by the notice UUID, so retrying an identical blocked import remains
visible after dismissal. Unscoped warnings and
About's aggregate history remain application-wide. Synthetic import failures and
three real browser pages exercise owner, sibling and unrelated archive isolation.

## Controller, search UI and message viewing

`mailarchiver.application` is the platform-neutral desktop lifecycle layer.
`ApplicationController` owns the canonical archive-document registry, logical
search windows, preferences, recent documents, startup selection, active-window
routing, and host entry points for operating-system open/reopen events.
`ArchiveDocument` owns shared per-archive ingest and child-window state and
retains the typed `WriterLease` for an active import. `WriterLease` uses
nonblocking `flock` on supported POSIX systems against
`status/archive-write.lock`. Its UTF-8 JSON is diagnostic only; the open OS lock
is authoritative and is released automatically if a process dies. CLI ingest,
GUI import, Rebuild Databases and configuration edits enter through the same lock
contract; see [Writer lock](ARCHIVE.md#writer-lock) for both layers and their limits.
`SearchWindow` is a typed record for the independent query, sort, selection,
mailbox-filter, and geometry state that the JavaScript UI maintains. Preferences
are written explicitly as UTF-8 and atomically replaced in the platform
application-data directory; their randomly generated temporary filename has no
user-derived component. They are treated as optional, discardable state.

Version-four application preferences store a separate `imap_connections` budget
(default 8, range 1–15) alongside `WorkerPreferences` (half/all/custom
mode and remembered custom count). `worker_preferences.py` shares CPU detection,
positive-integer validation, the twice-CPU cap and typed UI snapshots. The Cocoa
Preferences window uses a radio matrix and numeric text field; Windows' Preferences
HTML uses equivalent controls. The document controller atomically persists worker
and update choices together, including the independent IMAP numeric control.
CLI overrides disable only worker controls and omit
worker changes when saving. New/continued GUI requests and CLI adapters resolve the
current setting; IMAP root partition counts follow the resolved worker limit.
Active pools keep their current size. `make test-worker-preferences` exercises
real saved-queue dispatch, CLI precedence and HTML controls; the opt-in
`make test-native-worker-preferences` operates Cocoa controls on the leftmost screen.
`macos_preferences.py` owns a reusable native window and its retained Objective-C
delegate. Actions save valid preferences, and the close delegate finishes the field
editor before saving. Invalid values veto that close with feedback; Quit retains
previously saved choices. File Close recognizes the focused native preferences
window. Backend change notifications refresh visible update status; no refresh timer runs.
The update button follows actual backend availability and explains source launches.
Windows Preferences uses the same method-only `WindowBridge` as the other desktop
APIs. Only state/save/check/close_saved are visible to pywebview discovery, so its
public API cannot recursively inspect the native WinForms/COM window. The real
window-factory regression verifies this boundary and actual settings persistence.
Windows Preferences serializes bridge saves and reuses its existing WebView2
window. Close temporarily disables editing while the current settings are saved;
save responses and errors update feedback only for the newest request. Updater
notifications have a separate status field. Its closing handler vetoes the first Close,
schedules JavaScript through
WinForms BeginInvoke, and destroys the window only after saving the active edit.
It never synchronously waits for JavaScript on the native UI thread. Quit bypasses
this edit-validation veto. Browser acceptance checks auto-save and close flushing;
`make test-python-reader-native` exercises the actual Windows title-bar Close and
reopen path during package CI.

Native menus place **Check for Anti-Virus Updates** directly below **Check for
Program Updates**. `check_antivirus_updates` coalesces pending tracked commands,
serializes About creation and invokes the captured window's existing JavaScript
update action after its bridge is ready. A closed window clears only its own
registration. The button disables duplicate requests and retains shared progress
and failure feedback. Windows native acceptance starts without About, dispatches
bursts of real menu clicks, closes About and repeats the cold-window check.
`make test-native-application` dispatches the real Cocoa command against an unavailable
fixture updater; `make test-clamav-gui` checks the About button and retained definitions.

`application_menu` adds the shared Help destinations using the system browser
adapter, with Windows' existing About/update actions retained. `show_license`
reuses a selectable local window containing escaped, complete GPL text, without
a JavaScript bridge. Both desktop packagers copy the root `LICENSE` into their
GUI resources; source runs use the root file. `make test-gui` verifies callback
dispatch and offline license content. The Zola `/manual/` index links to the four
guides; Features uses `/features/` with a `/use-cases/` redirect. The shared header
links User Manual and omits Advanced. `make test-website` exercises actual Zola
output and `make test-website-navigation` checks responsive header layout.
The homepage uses the shared product name and current Features routes, including
its audience anchors. Its resource card links to the manual index; curation
resources are labeled reports and organizations. Built-site tests validate all
same-site links and their HTML fragment targets. The detailed repository
reference remains linked separately from the website manual index.
`make website-download-check` runs the built manual/link acceptance alongside
installer rendering after CI provisions Zola, so the earlier missing-tool skip
cannot leave those navigation checks unexecuted.

`PyWebViewApplication` adapts that model to native pywebview windows without
putting platform imports in the controller. Its File menu asks for a new or
empty destination and initializes it before creating a blank window, opens an
archive in a new search window, runs Import, and closes the active window unless
it is the last search window for an active import. Closing an import owner
atomically transfers its job to a surviving same-document search, preserving the
operation ID, shared Events and writer lease. Native closing callbacks reserve
logical closure immediately, so consecutive Close actions cannot transfer a job
back to a disappearing window; the later closed event removes the native API.
A last-window veto enqueues a typed notice without acquiring the application
lock; normal search ingest-overview notifications delivers it independently of import
worker capacity or the presence of About.
The notice directs the user to Quit to suspend import and exit, with ⌘ Q on macOS.
It returns without a synchronous dialog or waiting for import futures on Cocoa's
main thread. Controller tests cover lease/signal preservation. Native lifecycle
tests close the original search, query its sibling and verify a responsive
last-window veto while the app lock is held and all command workers are busy. The Window menu
routes to the active archive's shared Activity child window and enumerates every
About, search, and Activity window. **Window → New Search Window** creates another
view of the active archive; the macOS adapter disables it without an active
saved archive search window and refreshes on native focus changes.
A narrow macOS adapter refreshes pywebview's
process menu when window or ingest state changes and disables the Close item
when the controller would refuse it. `open_document_window` resolves Open,
Open Recent and OS open events: it reuses the document's active (else newest)
search window and reports it in `StartupResult.focused`, which the host raises
with `restore()`/`show()`; only a document without a window gets a new one.
`handle_open_documents` and
`reopen` are stable host entry points for the extension/activation work in
issue 76. Windows shell work and frozen application/installers remain owned by
issues 73, 72, 74, and 75 respectively.

**File → Rebuild Databases…** captures the active search/document and runs
its confirmation as a tracked command. Accepting runs `rebuild.rebuild_archive`
under `writer_activity` with an observer that stores byte progress per document
(`GuiIngestOverview.rebuild`, rendered in the status line) and a Quit-polling
stop; afterwards the archive's search windows are refreshed. When
`processing.sqlite3` exists it then launches the existing writer-leased service
with rebuild enabled, content processing enabled and no source roots or ingest
traversal; the Activity window shows that progress. The rebuild itself is also an
Activity run: `rebuild.RebuildActivity` writes an `IngestStatus` file with
`activity_kind="rebuild"` and `run_pk` 0 (no catalog ingest run is created), at
most once a second, on each phase change and on completion, interruption or
failure. `ingests.js` titles it "Rebuild databases" and shows step bytes,
messages and rate instead of source tables; the search window's status line reports
the last rebuild by name. Every `DETAIL_REFRESH_SECONDS` (10 s) and at the end,
`RebuildDetail` adds the last applied canonical MBOX (`current_mailbox`; MBOX names
sort by year, so this is the year position), messages per mailbox year (`years`,
`current_year`), per-worker-process totals in `workers` (results carry their worker's
process ID; workers are numbered by first result and show their last mailbox, messages
and bytes), and `names_learned`/`addresses_known` counted from the new search
index's `address_suggestions`. Cancellation does
not write. Rootless runs and interruption saves retain the preceding source
request and separately store current processing overrides. Processing-only CLI/GUI
continuation and inventory discovery prefer those overrides. Continue Import selects
acquisition settings only when source roots remain. If both traversal and processing
are suspended, the typed request retains separate processor configuration so acquisition
uses its original plugins/installation settings and saved work uses its processing
overrides. A new source request
replaces them; the one-shot replay flag is never persisted. Native menu tests exercise
Cancel and Rebuild, verify the warning and unchanged canonical bytes, and check
that replay does not scan/file/download saved messages again.

The CLI and GUI construct the same Pydantic `IngestRequest` and call
`run_ingest()`. The GUI acquires and publishes the per-document writer lease,
runs the service on a non-daemon worker thread, leaves readers usable, observes
changes to typed status files for every attached search window and the persistent
About window, and invalidates view caches after the run. Startup and import
errors are retained as typed notices instead of being available only on stderr.
Before creating NSApplication, `configure_macos_application` registers the
process-local `NSTreatUnknownArgumentsAsOpen` default with string value `NO`.
This prevents Cocoa from reopening the source launcher and option values as
documents; argparse and the Finder delegate retain their existing roles.
`make self-test-gui` launches the actual `ect gui` entry point using the
same isolated diagnostics as the packaged app and rejects unexpected startup
errors. The native application probe also checks startup notices and opens its
fixture through the document-open delegate.
The Activity bridge exposes only `suspend_import` and `resume_import` controls for
its bound document. `history()` reports `active` for a running import or rebuild
and `can_resume` for resumable import work or a latest rebuild that was
interrupted or failed; `suspend_import` sets the import's stop event or adds the
document to `_rebuild_stops` (polled by the rebuild's `should_stop`), and
`resume_import` restarts an interrupted rebuild or resumes the saved import request.
`history()` also returns `stop_label`, "Cancel" while a rebuild runs and otherwise
"Suspend", which `ingests.js` puts on the stop button. Quit checks
`has_active_rebuild()` (a lock-free read of `_rebuilding`) before `prepare_quit`,
which would otherwise mark Quit as started and stop the rebuild, and confirms with
`QUIT_REBUILD_TITLE`/`QUIT_REBUILD_MESSAGE`; declining leaves the rebuild running.
Import's final confirmation uses an application-owned macOS NSAlert with the
bundled icon, destination heading/path, and explicit Import/Cancel actions.
The shared alert helper marshals presentation onto the Cocoa main thread and
supplies the import confirmation icon.
An application-owned NSOpenPanel labels source selection **Import**, displays
the destination, and enables both file and directory selection, including
multiple selections. Both import entry points open this panel directly without
a source-type question; directories use recursive discovery.
`owner_rules.OwnerRules` validates and normalizes typed include/exclude lists.
Each glob matches the entire mailbox component; `@` explicitly introduces a
separate domain glob. Includes are evaluated first, then exclusions override.
Case is ignored; no display-name, substring, or automatic plus-address expansion
occurs. A bare exact rule also matches the same legacy sender without `@`.
`_run_ingest` resolves rules before creating the catalog and uses this matcher
for Sent routing after the infected-message check. CLI `--owner-names-file`
optionally supplies include rules while retaining configured exclusions;
without it the archive YAML supplies both lists.

`DocumentOptions` loads `config.yaml` defaults, falling back to legacy archive
and selected-source-root owner files only when no YAML owner settings exist.
Every import presents native include/exclude text areas on macOS and an
`options.html` prompt on the portable host. Both accept newline/comma-separated
rules, validate before continuing, and save nothing on Cancel. Final confirmation
passes typed rules to `start_import`, which obtains WriterLease, checks the
revision captured before the dialog, and saves changed lists atomically.
Sources and legacy owner files are never rewritten.

The document-bound `DocumentOptionsApi` uses the same lists in an options child
window. Save checks the lease and revision; status-event refresh disables edits during
ingest without clobbering unsaved text. The import snapshot is
`status/owner-rules-used.yaml`, allowing change warnings across restarts.
After workers stop and canonical checkpoint publication completes, a streaming catalog
query regenerates `owner-names-detected.txt` from all matching archived senders,
including previous imports, with excludes applied. Addresses are sorted and
unique; unsafe line delimiters are omitted. The file is derived evidence, not
configuration. Neither this file nor owner configuration is in preservation
manifests. Tests in `test_owner_rules.py` exercise real fixture import, stored
categories, raw hashes, saved defaults, exclusion precedence, idempotence and
standalone archive verification; GUI service and native application tests cover
both fields, cancellation, revision conflicts and persistence.

`archive_config.py` writes version 2 YAML containing `owner.include`,
`owner.exclude`, and `last_import_directory`, while reading version 1 as well.
Unchanged lists are not rewritten. Successful import updates navigation only
when needed and preserves the rules. Malformed configuration raises an error
instead of discarding potentially important owner settings. The source picker
uses the saved directory if it exists, otherwise the archive parent.
Existing message categories remain unchanged by settings edits or FTS rebuilds.

When startup produces a placeholder, the shell discards it without creating a
native search window and opens `setup.html` with all three numbered steps.
`SetupApi` exposes only the two folder pickers, Start import, and Cancel through
`WindowBridge`; picker cancellation retains its server-side selection. The
source and destination NSOpenPanels accept only existing directories and disable
New Folder, even before a source is selected. This prevents browsing from
creating a directory inside an input tree before overlap validation. Folder-only panels treat `.mailarchive` packages as
directories so existing archives remain selectable. `SetupSelection` compares folder and ancestor filesystem identities for overlap
(including Cocoa Unicode and case aliases) before
any archive initialization. Start import opens a valid existing destination or
creates an empty one, reuses its search owner on retry, and passes the chosen
root into the existing confirmed import workflow. A started job opens Activity
and hides setup after clearing its selections. The webview stays alive to
receive the bridge reply; destroying it inside that call would strand a reply
thread at exit. Cancel (also Escape) requests Quit on a background thread without
waiting for that bridge reply. `request_quit` first calls
`prepare_quit` under the same application lock used to publish import jobs: a
job-free decision sets `_quitting` before new jobs can register; otherwise it
confirms active ingest, stops jobs, and applies the bounded exit policy below. An opt-in native regression
publishes a real leased job immediately before that decision and verifies the
confirmation, stop signal, lease retention, completion, and application exit.
Picker selection and the Cancel action do not persist setup paths or write
preferences. Normal startup may already have removed an invalid or missing
remembered archive through `_forget_recent()` before showing setup; Cancel does
not undo that cleanup. Start import calls `open_document()` or `create_document()`,
which records the destination in application preferences before import settings
are confirmed. After ingestion, the worker may save the selected source directory
in the archive configuration through `remember_import_directory()`.
Pending setup operations
disable Cancel and native File → Close and prevent window closure. Menu state
refreshes on every setup lock acquisition and release, including Cancel and error
recovery. The native Close gate checks the setup lock independently of the active
or fallback window, and the Close handler rejects queued actions while locked.
Native regressions inspect both Cancel transitions and a real modal picker over
an existing search window with no webview key window. Shared
NSOpenPanel instances clear their accessory view before setting a new warning. Errors stay
visible and controls recover for retry.
`make test-startup` covers launch precedence, preference preservation, folder
identity checks, and the three-box layout at default/minimum window sizes.
`make test-native-setup` selects disposable folders through the actual Cocoa
panels and bridge, checks cancellation and inline validation, imports one real
message, verifies its SHA-256 and untouched source, and requires clean exit.
`ApplicationController.startup(new=True)` bypasses explicit and remembered paths
without changing preferences. The GUI maps `--new` and macOS's current
`NSEvent.modifierFlags()` Option flag to that path before normal startup.
The Dock reopen delegate samples the same flag and restores or creates setup.
The native setup target also tests the sampler before application configuration,
explicit/remembered archive bypass, normal Dock reopen, and Option reopening one
existing setup window. Only the global hardware-modifier source is substituted
with real NSEvent flags to avoid sending keystrokes to the user's desktop; this
does not establish a physical Option-click/Finder launch test. Physical
Option-launch and Dock Option-click remain unverified.
The user holds Option through launch because the flag reports current key state.
About is created hidden to retain the event loop and File New/Open after setup
closes; the application menu explicitly shows it. Native dialog
paths normalize SAVE strings and OPEN/FOLDER sequences before indexing; New
validates the destination inside its error handler. Cocoa File menu items carry
explicit Command-N/O/W shortcuts. Archive opening uses the File menu rather than
a toolbar button.
The search toolbar omits the archive path; the native title bar identifies it.
The Cocoa adapter reorders File, Edit, View, Window after the application menu.
It resolves Cocoa focus on the main thread and still builds menus from the
logical active document or About when a background app has no native key window.
Closing About hides its retained native window instead of recreating it, keeping
the event loop alive even when no document is open. The hidden window is omitted
from the Window menu. The application menu's About command restores it; Dock
activation does not. Quit permits its actual destruction. The native lifecycle
probe exercises dismissal, background updates, and explicit menu reopening.
`WindowBridge` restricts pywebview introspection to explicit callable names,
excluding public controller and window object graphs. About allows the same
dynamic bridge generation as the other pages, awaits bridge readiness, reads
status on native status/focus events, and clears stale errors after successful refresh.
About reads saved plugin roots once for both inventories, using a 50 ms SQLite
busy timeout. Only `SQLITE_BUSY`/`SQLITE_LOCKED` defer the inventory with an
explicit retry message; disk, scanner, notices and ingest status still return.
The next status event or explicit reopen reloads the full saved registry, including custom plugins, rather
than substituting bundled defaults. Other database errors remain visible.
Archive Open validates schema metadata without `PRAGMA quick_check`, which
previously scanned multi-gigabyte databases before opening any window. Existing
extensionless directories remain accepted. `make check-archive-open ARCHIVE=...`
performs this read-only compatibility check without launching windows or saving
preferences. This check does not certify every database page against corruption.

`make test-native-application` runs the production About and search bridges with
a disposable extensionless archive, checks rendered notices and native menu order
and Open shortcut, and closes the application. It runs only on a logged-in Mac.

`LoopbackAssetServer` owns GUI delivery. Bootstrap redirects send
`Content-Length: 0`; HEAD obtains the asset length from filesystem metadata
without reading its contents, while GET sends the asset bytes. It binds `127.0.0.1:0`, issues a
different one-use bootstrap ticket for every new window, sets a random
session-cookie name and value, redirects away from the ticket, and serves only
resolved files below `gui/`. Direct unauthenticated requests, ticket replay,
foreign `Origin`, an incorrect `Host`, and traversal fail closed. It emits no
request log and no CORS allowance. WKWebView/WebView2 service calls continue to
use pywebview's native JavaScript bridge; there is currently no HTTP API.

The `gui/` interface uses pywebview's Cocoa/WKWebView backend on macOS.  Its
Python API delegates query parsing, SQLite reads, and direct MBOX retrieval to
the same typed functions used by `ect-search`. A nonempty query directly asks
the shared catalog/FTS predicate for up to 2,000 ordered headers. This avoids
placing an exact or threshold count on the interactive path; SQLite FTS5 has no
reliable approximate cardinality for arbitrary combined full-text/filter
predicates. A larger result set immediately shows that prefix and
then requests the unlimited remainder from offset 2,000 through a second
bridge promise using the same SQL predicate and stable sort, so the two phases
are complementary and cannot change membership or ordering. The result status
is red and says **Searching in background** until
the remainder arrives, at which point the materialized length supplies the
exact count. Search-generation checks discard a stale response when a newer
query starts. Preview requests are split into
100-message batches on one promise queue, and queued work from an older search
generation is skipped. An empty query clears the result list without invoking
SQLite and clones a static help template containing full-text, phrase, and all
selector forms into the result pane. The interface contains no manual
result-pagination controls. The UI is conventional: a search toolbar above a
result list and message pane. Independent
message windows load the same static application with a message-number parameter;
their message pane fills the window and scrolls independently so source-location
evidence remains reachable.
The headless regression explicitly makes the message taller than its viewport,
then scrolls to and checks the visibility of source locations; it does not rely
on font-dependent fixture height or iframe load timing to create overflow.
Native archive/status change notifications trigger the main window to read
the latest shared `IngestStatus` into its bottom status line. The separate
`ingests.html` application reads all typed status files on those same events and presents run history beside aggregate and
per-worker detail. Timestamp suffixes use the snapshot's optional `application_version`, recorded
from `identity.APPLICATION_VERSION` by the producer. The launch version is read
once from installed metadata and shared with About/title bars, so editable
reinstalls cannot relabel a later failure. Missing legacy versions display
**(version unavailable)**; history reading preserves the original JSON.
Both the status-line action and the native
**Window → Activity…** menu route through a per-document singleton window owner: an existing
window is restored and ordered to the front, while a closed one is recreated
with its own normal close box. A running snapshot remains live while its producer PID is alive. After that
process disappears and the five-second abandonment deadline has expired it is
displayed as stale without rewriting retained JSON. PID reuse is not fenced by
a stored process-start identity.

The native shell loads the checked-in 192-pixel PNG derived from
`gui/icons/rainbow-post.svg` before falling back to a system symbol, so the
Python application and its About/Dock identity use a stable project asset. The
`website/` directory is a Zola site using the local
`envelope-rainbow` theme. GitHub Pages builds it from `main`; the workflow
SHA-256 verifies the pinned Zola archive before extraction, resolves the newest
published stable, alpha and beta assets into Zola data, then deploys a Pages artifact. The
homepage renders separate Windows and macOS download buttons as static links.
Published release metadata supplies exact URLs; stable installers are preferred,
with preview installers offered before a stable release exists. Both buttons
remain visible on every platform, without JavaScript or browser detection.
Absent assets use the generic releases URL with a static availability notice.
“Show all installers” stays alongside both buttons. A preview-only primary
release has a visible testing warning; Windows certificate instructions appear
beside the buttons as well as in the additional-links disclosure.
The website has no update-stream control or browser-local update preference.
Both app Preferences panels use shared stream labels from `updates.py` and
persist the existing `release`/`preview` channel through the document controller.
Sparkle's `allowedChannelsForUpdater_` reads that channel when checking;
WinSparkle's gateway supplies it to the authenticated feed filter. Preview adds
published alpha/beta/development builds while retaining stable updates.
`make website-download-check` runs rendered Zola and real HTTP/browser checks
for both static platform buttons, missing assets, scripting enabled/disabled and responsive layout.
The home-page template uses a light rainbow design with capability and story cards
and equal individual and archivist columns. The cover displays the text-free
`images/cover-artwork.png` derived from the approved banner. CSS fits the
central artwork into the original wide banner proportions, excluding the
image generator's blank top and bottom margins. The image's HTML dimensions
match the displayed 1312:287 ratio rather than the source file's dimensions.
Its title, subtitle,
description, and "Email has a history. Keep it" tagline are semantic HTML
positioned over the artwork on desktop and in normal flow below it at widths
of 1000 pixels or less. The decorative image has empty alternative text;
the visible heading and paragraphs provide the accessible content. Banner text
uses capped viewport-relative sizes without container-query units. Literal
spaces between tagline spans are retained for selection and mobile flow;
Chromium checks verify exactly three desktop lines without whitespace gaps.
The story card stacks its text above the user-supplied `images/hands-typing.jpg`
(799 × 372). The photograph scales proportionally without cropping and has a
caption linking to Image Catalog on Flickr and its stated CC0 dedication.
`make website-preview` reuses its disposable checkout-root output directory
with Zola `--force` and runs a temporary preview on loopback port 1111
(overridable with `WEBSITE_PREVIEW_PORT`) without publishing. The Zola configuration retains the
existing project URLs under the Email Collection Toolkit title. The checker
parses its TOML before the generic required-file check and reports file-read, UTF-8 decoding,
and TOML syntax failures without a traceback; `make website-icons` regenerates PNGs
from the shared SVG using Chromium, closing the browser even on rendering or
write failure. Navigation wraps at every width; long
documentation code blocks scroll within the page. The `use-cases.md` content
page supplies the detailed personal-archive and donor
digital-estate narratives. It describes BagIt/Mailbag as native archive storage and standard
MBOX as the ePADD handoff, with planned direct-provider, first-class package
import, and automated interoperability work labeled explicitly.
The base template links every page to `privacy.md` and `rights.md`. The privacy
page describes planned Gmail and Microsoft 365 OAuth data access, local
storage, read-only use, revocation, and provider-policy commitments without
presenting the reserved adapters as implemented. The rights page records the
current GPL distribution, copyright, and possible non-GPL availability.
The reusable `section.html` template renders section content and child-page
cards through the site theme. The curation section adds a responsive five-part
summary of local file discovery, read-only ingest, archive creation, search and
reporting, verification, and sharing. Public copy describes implemented and
planned functions in language intended for archivists.
The primary navigation links to `about.md`, which describes Simson Garfinkel
and links to his personal website, GitHub profile, and project repository.
About links to `changelog.md`, a dated record of website changes distinct from
application release notes. The 2026-09-07 entry records the storage-format
wording correction and the new About/changelog pages.
The release workflow requires a version-matching annotated tag, builds a source
distribution, writes `SHA256SUMS`, and publishes a GitHub Release.

Result ordering is a server-side SQL whitelist over date, case-folded subject,
or case-folded sender with a stable message-number tie break. The Tabulator
result table owns focus, rendering, and row components, while the application
maps Up/Down to selection and message display.
The sole Tabulator column has `resizable: false`. A focusable vertical separator
uses pointer capture and keyboard controls to adjust a CSS grid track. Its
per-window fraction is clamped to 300-pixel list and 320-pixel preview minima
(half the available width when smaller). Resize observers account for the
folder tree and window dimensions and remeasure HTML previews; Tabulator's own
container observer refits its column without replacing data or selection.
The separator is hidden in standalone and print layouts. Headless browser tests
drag the real divider and check widths, overflow, selection, and keyboard limits.
The older bounded-recent optimization remains internal to the command-line
client, whose automatic exact fallback preserves its one-call behavior. The
GUI always invokes the complete SHA-256/FTS query because an archivist may be
looking for any period in the collection. It materializes the first ordered
page without a count probe; first and background queries use the same stable
sort and complementary offsets, so the combined set has no skips or duplicates.
Subject and Sender modes sort the
complete matching set rather than using recency to choose page membership.
Result paperclips use attachment counts joined from the disposable search
metadata without rereading MBOX content. Each row reserves a third line;
Tabulator 6.5.2 is vendored under `gui/vendor/tabulator/` (MIT) so the desktop
application remains offline-capable. Tabulator's virtual DOM paints only its
viewport and buffer while retaining the complete result data. Its formatter
queues preview IDs only when it paints a row through the Python bridge. A
single-worker executor reads the indexed 18-word previews. A blocking bridge
reply wakes on future completion and returns the current-generation batch. The result-table boundary
cancels native `selectstart`, and rows use `user-select: none` so file drags do
not select card text. Tabulator handles modifier-click selection and virtual
scrolling without custom pointer-range code. A single selected row displays its
message. Multiple selected rows replace the message with a count and the same
file well. An explicit drag from either source prepares the selected export;
clicking a row remains a normal message click. Global macOS Command-key handlers
select numeric MIME part IDs or raw source. Command-F opens an in-message
finder from the first current search-highlight term and selects its input;
Command-G opens the finder at its first match when it is closed, while
Shift-Command-G and subsequent Command-G presses cycle its matches. The finder adds a distinct
current-match outline without changing canonical bytes or the archive-search
predicate. Each accepted HTML render carries a viewer-generated per-render
marker; cross-frame navigation keeps direct references only to marks bearing
that marker, so email-provided IDs and CSS classes cannot redirect it. The
current mark receives an inline, important orange style and scrolls immediately,
and after two actual animation frames, bounded by a failure deadline. Image/font load,
error, and window-resize events remeasure the iframe and retain its active
target in the outer message pane. Finder updates coalesce in the same event turn and re-render the
selected part with any existing part-local remote-content authorization. Finder,
selection, part, and frame-identity generations discard stale responses and
stale key continuations. The viewer waits for the parsed local iframe document,
not every remote resource, so authorized slow images cannot blank local message
text. The sandbox grants same-origin access only to this inert, scriptless
sanitized document; scripts remain prohibited and the document keeps its
restrictive CSP. It does not grant popups: a frame-level link handler writes an
allowed destination to the bottom status bar on hover, prevents its default
click, and presents **Open Link**, **Copy Link**, and **Ignore**. The native
bridge independently validates only `http`, `https`, and `mailto` destinations;
it writes copied links as both text and a URL, and opens them through NSWorkspace
only after **Open Link**. Plain-text rendering tokenizes only those same allowed
URL schemes into links and installs the identical capture-phase handler; Raw
Source remains literal text. Selecting another message resets the finder index to its first
match without replacing the finder text.
Command-A uses the most recently clicked pane: it marks all result rows as
selected in the list, or creates a DOM range over the displayed body for plain
and raw text, excluding viewer headers, attachments, and provenance. Text
inputs retain their normal native select-all behavior. The toolbar copy control
passes visible plain/raw body text to the native pasteboard; for HTML it adds
the viewer subject and headers to the rendered document's visible text.
The toolbar's **Search attachments** checkbox passes an explicit boolean to the
typed search service. Ordinary terms search `message_fts` by default; when the
box is selected they search the union of `message_fts` and `attachment_fts`.
Metadata selectors are unchanged.

Each typed GUI search page also returns its deduplicated ordinary free-text and
textual-selector values; date selectors remain filters only. JavaScript marks
literal case-insensitive matches when it renders header, plain-text, or
raw-source text nodes. For sanitized HTML it parses the already
inert document, marks body text nodes, injects only the configured mark style,
and then supplies the result to the existing sandboxed iframe. The versioned
packaged `configuration.yaml` is loaded into strict Pydantic models and exposes
the initial `#fff59d` highlight background through the GUI status response;
the color accepts only six-digit hexadecimal syntax before it reaches CSS.

Search completion starts immediately after three characters, caps each address and subject group at 20 entries, and
discards responses superseded by newer input. Address results rank by
deduplicated message count and then last-seen date.

The optional original-mailbox explorer is built from
`source_files.hierarchy_path`; volume-relative `source_path` remains the exact
physical provenance. Pydantic node identifiers encode a normalized logical
path and, only in explicit-volume mode, the stable source-volume identity;
browser input never supplies SQL. MBOX files, structurally recognized Maildir
roots, Apple Mail `.mbox` package chains, and directories containing only
direct EML/EMLX files become logical-mailbox leaves. Exact node counts use
`COUNT(DISTINCT observations.message_pk)` with the path/volume and
`observations_source_file_offset` indexes. Hidden-volume trees merge identical
volume-relative paths. IMAP-only branches use `urllib.parse.unquote` once for
labels after hierarchy splitting; stored path/token keys and SQL counts stay
escaped. Local and mixed-source branch labels remain literal. `make test-gui`
checks both volume modes, exact selection filters and literal/Unicode names;
`make test-gui-processing` checks the rendered Gmail tree and checkbox filtering.
The two tree modes are cached for the active archive.

Selected branches become one correlated `EXISTS` predicate inside the
materialized candidate query, before its `LIMIT` and `OFFSET`. The predicate
uses `observations_message_pk`, so multiple source observations provide union
semantics without duplicating a canonical result. Hiding the explorer sends no
selection while retaining its browser state. Versioned Pydantic filter sets
are fsynced to a temporary file and atomically replaced in the platform's
per-user preferences directory; the archive is never written. Python
`FilterSetStore` acquires the persistent `.lock`
companion before loading for save/rename/delete and hold it through replacement.
Unix uses `flock`; Windows locks byte zero with `msvcrt.locking`. Closing releases ownership; the lock file is never removed.
Read-only listing reads a complete published JSON snapshot. Real Python subprocess tests hold the shared lock, publish an intervening baseline,
then verify that save, rename and delete retain all expected changes and leave
archive bytes unchanged.

MIME descriptions and API responses are Pydantic models.  Body content is
loaded only for the selected part.  HTML parsing removes active elements,
event handlers, file URLs, and unsafe URL schemes, replaces image CID references
with message-local data, and injects a restrictive CSP.  The HTML is displayed
inside a sandboxed iframe. Remote image URLs are omitted unless the user
explicitly enables them for that view. Reserved part IDs identify raw RFC 5322
source (`-1`) and a synthesized legacy x-html view (`-2`). Before enumerating
parts, the viewer tests a non-multipart message's raw body against an anchored,
case-insensitive `<x-html>...</x-html>` wrapper. This includes a malformed
multipart declaration that produced no parsed children, but excludes valid
multipart messages and bodies that merely mention the tag. The enclosed bytes
are decoded through the archive's best-effort text decoder, sanitized by the
same HTML path, and derived again from verified raw bytes when selected; the
canonical message is never rewritten. Individual image and PDF attachments
are base64-transferred only on an explicit preview action; other attachment
payloads are written to a private temporary directory before macOS opens them.
The viewer also reads the archive mailbox location and linked source
observations from the catalog, then displays archive path, source-volume label,
and source or forensic path at the bottom without treating an archive mailbox
as a source. It renders nonzero byte offsets as `?offset=N` and omits zero or
absent offsets. A local file source stored as `Users/...` on the root volume is
displayed as `/Users/...`. A local source-path control copies only the mounted pathname to
the macOS pasteboard, as both text and a file URL; provider and forensic paths
without a local pathname have no copy control. Direct provider observations sort before local evidence; retained
Apple Gmail observations are labeled as local cache copies rather than as the
authoritative cloud source.
The message-content and message-well containers are vertical flex layouts; the
source-location section uses an automatic top margin so it occupies the bottom
of any spare viewer height without affecting normal scrolling for long messages.

For a catalog row whose `date_source` is `received-median`, the typed message
response includes the decoded original `Date:` header, the stored UTC
`date_utc` as the Received-header median, and that same UTC value as the archive
routing date. The UI renders all three values in its warning banner. Keeping the
median and routing fields distinct makes the current routing decision explicit
without requiring the viewer to recompute archival date policy from headers.

`search.sqlite3` contains separate `message_fts` and `attachment_fts` virtual
tables so message text remains searchable without attachment matches.
`message_metadata`, keyed by message SHA-256, contains an
indexed mapping to the message and optional attachment FTS row IDs, an
attachment count, and deterministic 18-word body preview. FTS updates and
publication recovery resolve SHA-256 in this ordinary table and delete virtual
table rows by row ID, avoiding a full FTS scan. The `message_attachments` table
is keyed by SHA-256 and attachment ordinal, with the MIME-walk part ID, decoded
filename, and normalized MIME type.
Indexing parses each message once for FTS body text and attachment metadata;
`--index-attachments` additionally writes decoded text attachments to
`attachment_fts`.
The tables are derived and are replaced together with FTS by `rebuild`.

`.eml` export writes the bytes returned by hash-verified direct retrieval.
Finder dragging uses an `NSPasteboardItem` with exactly one explicitly supplied
type, `public.file-url`, containing the exported path as a file URI. Cocoa may
add compatibility aliases, including `NSFilenamesPboardType`; the application
does not add URL-link or text types to the native writer. JavaScript carries only
an opaque registered export token with a copy-only operation mask; the Cocoa
adapter replaces that token before the native drag starts. Cocoa process setup
installs it before either normal document or native smoke windows are created.
The legacy
`dragImage:...` path clears WebKit link flavors and writes the file object; the
modern `beginDraggingSessionWithItems:...` path replaces the item writer before
AppKit builds its pasteboard. Unregistered text and link drags are unchanged.
Every preparation writes into a fresh `drags/<uuid>/` subdirectory, isolating it
from attachment basenames and later exports. Preparation and close share a lock;
close revokes its tokens and rejects later preparation before cleaning exports.
Windows uses the same prepared export tokens, validating viewer ownership before
marshalling copy-only `DataObject.SetFileDropList`/`DoDragDrop` onto the WinForms
STA thread. Closing revokes tokens immediately and defers temporary-file cleanup
until active OLE transfers finish. Standalone message viewers own independent
temporary storage and cancellation state; parent cleanup cannot delete an active
child transfer. The transfer context is exercised by unit and native lifecycle
acceptance. Unsupported backends hide the drag control.
With `TEST_DRAGGING=1` for a bug report, the native Windows probe transfers a real EML to an OLE drop target
and checks exact bytes; browser tests exercise preparation and selection. The
probe converts CSS coordinates with the WebView pixel ratio, checks visible
physical input points, and retains display geometry/DPI in `drag-geometry.json`.
Startup awaits Tabulator `tableBuilt` before clearing the initial result viewport. Queued
row-click callbacks verify the search generation and current row before selecting.
The browser acceptance test rejects unhandled page errors and verifies export bytes.
`make test-file-drag` checks exact
export bytes and token revocation by default. Native pasteboard representations
and injected selector/superclass dispatch on a controlled AppKit host have the
`dragging` marker and additionally require `TEST_DRAGGING=1`. The root collection
hook skips marked browser/macOS diagnostics otherwise. The Windows native report
records the gesture as `skipped`, `passed` or `failed`, independently of its other checks.
Result cards and the message-file icon well both call `installDrag`; selected
rows use the complete selection and an unselected row uses only its own message.
Modifier clicks select multiple rows; pointer drags export files. Message headers
remain normal selectable text. The browser never preloads an
`.eml` file on hover or selection: a drag-start event begins asynchronous
preparation, and a subsequent drag transfers the ready file. Each write uses a
unique same-directory temporary pathname before atomic replacement.
`window.print()` is handled by pywebview's WKWebView
print operation. Temporary exports live only for the application process.

The shell page permits `unsafe-eval` only for local scripts because pywebview
constructs its typed Python API wrappers with JavaScript `Function`. Message
HTML remains isolated in a sandboxed frame with its own restrictive CSP. The
`test-native-gui` Makefile target opens a hidden smoke-only page over Cocoa. The
page calls `status()` and one real `search()` through the injected bridge, then
reports exactly one result to Python instead of making Python synchronously
poll WKWebView JavaScript. A dedicated bridge exposes only those three methods,
and smoke mode supplies no custom application menu. The child atomically
records timestamped phases and requests shutdown from a watchdog; the pytest
parent has a separate timeout, captures a macOS process sample, and terminates
the process group if needed. Later shutdown failures add phases without
replacing the original bridge error.

`aisummarize.py` implements the `summarize` console entry point. It reads stdin
before doing any native work and invokes a content-addressed Swift helper built
into `~/Library/Caches/mailarchiver` from the packaged `apple_summary.swift`
source. The helper uses `SystemLanguageModel.default`, checks model
availability, and asks for one faithful abstractive sentence of at most 30 words while
treating input text as untrusted content rather than instructions. Neither the
input nor output is canonical archive data.

Use `uv` for dependencies and every test/run target through the repository
Makefile.  Typed Pydantic structures carry all message metadata and external
API responses; dictionaries are confined to API-boundary decoding.

## Theory of operation: Python desktop and ingest

The default application is Python/pywebview. Its application controller manages
windows/documents, and its GUI services handle search, completion and reading.
Import calls the existing Python ingest engine to preserve original message
bytes, write MBOX and manifests, update databases/indexes and handle recovery.
The installed package supplies Python and dependencies; no user-started service
or external interpreter is required. Independent Rust executables provide import
and verification tools where configured.

### Desktop history

The supported desktop and ingest engine are Python. Retired Rust GUI architecture,
search experiments and acceptance evidence are in [RUST_GUI_EXPERIMENTS.md](../RUST_GUI_EXPERIMENTS.md).

## What's New

`whats_new.py` validates `whats_new.yaml` into frozen `WhatsNewEntry` models
(PEP 440 `since`, unique ids; YAML numbers are rejected, so quote versions that
would parse as numbers). `GuiStatus.whats_new` carries pending banners:
application entries filtered by `ApplicationPreferences.whats_new_dismissed`,
plus archive entries filtered by `ArchiveConfig.seen_notices` when the window has
an archive. `PyWebViewApplication` keeps session-only Close state keyed by
(archive identity or none, id). `GuiApi.dismiss_whats_new` records permanent
archive dismissals through `_config_write`, so it refuses while an import runs.
`ApplicationPreferencesStore.read` seeds a missing file with every application id,
saved by the first preference write; `create_empty_archive` seeds archive ids.
Help > What's New is an offline HTML window built by `whats_new_html`, reused
until closed. `tests/test_whats_new.py` covers validation, filtering, seeding,
Close and Don't Show Again.

## Shared Python Windows desktop

The Windows implementation was developed separately from main and selectively
reuses `work-rust-gui`'s deferred POSIX import, indexed attachment lookup,
organization-name matching, saved-filter locking, and Windows MSIX tooling.
`gui_app.py` remains the common host. `desktop_platform.py` adapts Windows
clipboard, explicit file/URL opening, and WebView2 preflight. Windows starts with
an archive-opening welcome window and reader menus; macOS retains its existing
setup and menus. Ctrl and Command both invoke the reader's selection/find actions.
Windows uses pywebview standard system Open file dialog. The common document
controller resolves selected files/subdirectories to the nearest enclosing
`.mailarchive` folder or folder containing an archive database, then performs
normal database validation. A damaged nearer archive cannot fall through to an
outer archive. Recent documents record the archive root, not the selected member.
`sqlite_paths.sqlite_uri` preserves escaped filenames and places UNC servers in
the URI path with an empty authority. This avoids the bundled SQLite rejection
of network URI authorities after mapped-drive canonicalization. The GUI uses
this helper for validation, search, completion, provenance and processing;
readers use `mode=ro` and recovery/editing explicitly request `mode=rw`.
`make check-archive-open ARCHIVE=...` validates member selections and reads one
message through both display and canonical paths, without ingestion or recovery.
New/Import, processing and identity controls now use the shared Python services.
Windows leases use pinned non-reparse directory handles and LockFileEx; Windows
publication flushes files and uses write-through renames. Toolkit metadata
readers request read/write/delete sharing so a held reader does not block
replacement. An external reader denying that sharing causes explicit failure
while preserving the old destination and replacement source; no retry delay
is used. SQLite and canonical-mail readers retain their separate ownership rules.
The stdlib MBOX subclass
recognizes LF/CRLF separators independently of the host and writes framed bytes
without stdlib newline translation. Temporary input files close before reopening.
The initial Windows payload omitted ClamAV. Resource discovery now checks the
private runtime, branch-local portable runtime and conventional Windows install.
The updater supervisor uses a kill-on-close Windows job instead of POSIX groups.
The MSIX builder requires the native runtime, then uses staged Windows ECT to
download and verify baseline definitions before MakeAppx assembly.
Its runtime-license gate recognizes clr_loader's omitted metadata label only
when the shipped full MIT text matches the reviewed SHA-256; unknown texts fail.
Windows scanner startup uses an isolated interpreter that loads libclamav before
application imports, avoiding Python's older same-named OpenSSL DLL. An inherited
owner handle terminates the worker on parent exit; anonymous pipes retain typed
requests and concurrent native scans. Version probing also runs in isolation.
Small health-check samples use ClamAV's memory mapping API; normal archive input
continues through file scans. Actual Windows clean/EICAR, concurrent verdicts,
input preservation and startup-deadline checks pass through `make test-windows-scanner`.
`make clamav-seed SEED_DIRECTORY=...` copies and validates a local baseline into
`%LOCALAPPDATA%/Email Collection Toolkit/clamav/generations`. First-run refresh
can bootstrap without bundled definitions. FreshClam diagnostics and CDN cooldown
state survive failures; failed validation leaves the active generation unchanged.

The MSIX contains x64 CPython and runtime-only locked dependencies, with an
isolated `python312._pth`. Manifest activation runs `mailarchiver.desktop_entry`
through private `pythonw.exe`; there is no Rust GUI executable. Shared GUI assets
are inside the private runtime. `ECT.PythonReader` is distinct from `ECT.LocalTest`.
The existing pinned certificate signer and bundle/install checks are adapted to
x64. The Windows WinSparkle adapter shares update state/preferences and writer
reservation with macOS Sparkle. A private tokenized loopback gateway validates
complete feed signatures and selects only the Python x64 package identity.
The SDK handles installer verification and confirmation; the app requests a check
once when an installed application opens in installed builds. Source launches permit manual checks only and refuse
installer execution. Help contains Check for Program Updates, Check for Anti-Virus
Updates and Preferences.
Actual SDK initialization and signed-feed filtering pass focused tests; an
end-to-end signed Python package upgrade remains unvalidated, although published
releases have included the x64 Windows MSIX since 1.0.0a19. Current branch CI must independently
validate source and relocated native UI, clean/EICAR scans, bundled importers,
and test-signed installation/upgrade/uninstall; an earlier revision is not proof.
Windows bundles both Rust helpers and the isolated libpff converter under private
Python `importers/`. Shared executable discovery checks that layout before
development and PATH. Rust ClamAV loading includes the DLL directory and default
Windows search directories, allowing colocated dependencies without PATH changes.
macOS packaging retains its frozen Python builder.

`reader_fixture.py` constructs only a newly reserved synthetic fixture, without
enabling the POSIX archive publisher on Windows. Make targets exercise shared
search/render/export, byte preservation, native promise bridging, and relocated
MSIX execution. [Developing](../DEVELOPING.md#windows) tracks actual validation
and outstanding native/signing gates; earlier Rust packaging evidence is not
evidence for this Python payload.

## Windows development setup

[Developing](../DEVELOPING.md#windows) describes building and running the x64 Python/WebView2
desktop and MSIX. The retired Rust/MSVC and Dioxus notes are preserved in the retrospective. Windows now uses native writer locks and the embedded scanner; see
[Shared Python Windows desktop](#shared-python-windows-desktop).

## Matcher appearance, completion and Quit

Matcher rows use 2pt vertical cell padding and compact disclosure controls, with
black matrix text and darker supporting labels. `scheduleSuggestions` dismisses
stale choices immediately. `search_selectors.py` defines typed selector entries
with recognizer/normalizer, tag, label, family, model field, and parameterized
SQL builder. The parser and search predicates dispatch through that registry.
`search_completion.py` recognizes the active selector, preserves preceding terms,
and begins work only after three value characters. A materialized Any query
resolves names/addresses once and groups observed header roles, distinct message
counts, and recency. It returns bounded address choices plus aggregate roles;
Subject and recognized Date values use the shared predicates. Read-only attached
identity data supplies current canonical names and recorded aliases; a temporary
name view avoids persistent schema changes or rebuilding content indexes.
Generic GUI tiles consume typed tags and choices, including dates. Headless tests
exercise tag menus, explicit selectors, compound terms, and date normalization.

GUI jobs distinguish ingest from content-only processing. Quit confirms only
active ingest, then signals every job and gives active workers at most five
seconds before forced process exit. Idle Quit exits immediately. The Cocoa
delegate returns Cancel during the grace period so callbacks can still run.
Final import refreshes are suppressed during shutdown. GUI SIGINT requests the
same bounded stop without a dialog.
Headless regressions cancel a real cooperative processor and verify retained
pending work; deferred-but-unstarted jobs never become active merely on quit.

## Cooperative shutdown and writer fencing

The Cocoa termination delegate confirms active ingest with **Suspend import and
quit** and requests bounded Quit. After confirmation and watchdog arming, a
best-effort background dispatcher injects `gui/shutdown.js` into loaded webviews
through a bounded thread pool. The shared script closes existing and late-arriving dialogs and
shows an idempotent full-window modal with 20% gray fill and centered 50%-opaque
black Shutting down text; Escape cannot dismiss it. A shared external
`shutdown.css` clears inherited modal backdrops before opening the overlay. Overlay replies are outside
the shutdown completion budget. Deferred/installing Sparkle-owned termination
skips the overlay, retaining usable windows if installation is canceled.
`make test-gui-processing` verifies rendered styling and blocked interaction;
`make test-native-quit` checks delivery to real Cocoa About and Ingest windows.

`IngestJob.stop` signals all document jobs. The common local/native and API source
loop checks cancellation before requesting another message. A fetch already in
flight can finish; `ProductionPipeline.ingest` temporarily defers cooperative
cancellation through that message's ingest/message pipeline while keeping processor
deadlines. Discovery, scanner startup and content-only processing remain cancellable.
Workers attempt the existing interrupted-run checkpoint and lease-release path.
`resume_ingest` replays one durable message at a time with the same cancellation
deferral; the runtime filters by message identity so another pending message
cannot start before the next stop check.

With no jobs, live import workers, tracked writes or export cleanup,
`request_quit` calls `os._exit(0)` immediately.
Otherwise a daemon waiter gives all jobs, worker tails, tracked writes
and non-UI private-export cleanup one monotonic
`QUIT_TIMEOUT_SECONDS` budget of five seconds. It calls `os._exit(1)` if work remains blocked, or `os._exit(0)` when all tracked
work finishes sooner. It does not destroy
windows, wait for UI callbacks, run atexit handlers or enter Python finalization.
The native event loop remains available during the grace period. Sparkle's
deferred/installing phases retain ownership of termination and relaunch.
Setup Cancel and GUI SIGINT use the same path; CLI Ctrl-C remains graceful.
Document-option and identity bridges reserve `writer_activity` under the same Quit lock;
both setup and File New also reserve it around archive initialization and registration.
Explicit message/attachment saves reserve it after the destination dialog through
atomic replacement; standalone message bridges retain the same application owner.
Filter-set save/rename/delete operations also reserve it through preferences replacement.
New writes are rejected after Quit reservation. Export directories carry their owner
PID. A later launch removes only private directories owned by this user whose
PID no longer exists; live or inaccessible owners are preserved. The scanner
helper watches its multiprocessing parent sentinel on a daemon thread and uses
immediate exit on parent death, even during engine startup or a blocked scan.
Import startup reserves writer activity through lease/settings I/O and job
registration, releasing a failed startup's lease before its completion event.
Definition refreshes reserve the same activity. FreshClam runs in a spawned
supervisor's private POSIX process group; the supervisor watches the GUI parent
sentinel and kills the entire group on parent death or command completion.
The independent Quit watchdog starts before stop/snapshot lock acquisition.
`prepare_quit` and `has_active_ingest` use nonblocking application/controller/document
job probes. Unknown state requires confirmation and cannot reserve an idle Quit.
Canceled confirmation never arms the watchdog, and canceled Sparkle installation
invalidates that Quit's event. Regression gates pause real archive initialization
between databases and real exports before replacement; subprocess probes hold each
of the three locks while requesting Quit.
Setup Cancel dispatches its Quit thread before either locked/unlocked menu refresh,
so a stuck refresh cannot prevent the watchdog from starting.

Forced exit may leave an unfinished transaction, append or BagIt checkpoint.
GUI Open first validates read-only. If SQLite reports a hot rollback journal,
it acquires the writer lease, rejects database/sidecar symlinks and hardlinks,
opens the existing database read-write for rollback, and repeats validation.
This also checks and recovers the optional `processing.sqlite3`, without creating
or migrating it, before the GUI reads pending work or the saved resume request.
Processing validation requires the complete V2 table set. New processing databases
are initialized transactionally in a private sibling file and renamed into place
only after closing the complete schema; interruption before publication can leave
an unused `.processing-init-*` file, while the optional database remains absent.
The production writer lease covers this initialization. Existing partial schemas
are rejected without silently creating missing tables.
The next ingest uses SQLite rollback and `recover_publication` to truncate an
uncatalogued append or retain a committed message, then refreshes manifests.
The incomplete-work prompt or File → Import resumes saved work; this is recovery,
not a guarantee that every interrupted archive immediately passes verification.
Production processing prepares interrupted jobs once when opening its pipeline;
per-message replay uses the dispatch loop without recomputing aggregate reports.
Explicit status/report requests still calculate complete archive statistics.
`make test-quit` exercises actual process termination, multi-job stop, rollback,
partial-append recovery, native-source and loopback-HTTP message boundaries, and
duplicate-free restart. `make test-native-quit` tests the real Cocoa About window
during event-driven status refresh. Its existing `MAILARCHIVER_NATIVE_GUI_E2E` opt-in
flag requires a macOS GUI session. These tests use only disposable archives.

## Archive status banner

Search windows reserve footer space for ordered plain-text archive notices,
rendered with `textContent`, beside the existing ingest-history and link status.
The banner is hidden without an archive, in standalone readers, and in print.
The initial notice states that only text attachments are indexed. PDF/Office
extraction and its indexing action/progress remain planned; no fabricated progress is shown.

## Identity picker search navigation

`identity.js` marks its matrix busy before awaiting the native query, disables
duplicate Refresh clicks and editing, and preserves existing rows. A request
generation guards success, errors and cleanup so obsolete queries cannot clear
newer loading state. A failed initial query reports its error instead of claiming
there are no addresses. Group dates and distinct header/signature counts use one
JSON membership join, replacing one count query per canonical entry.

Ingest-window Suspend/Continue controls bind to the window's archive, independently
of native focus. Suspend signals the existing job's cooperative stop event and
shows a checkpointing message until the job releases its lease. Interrupted GUI
runs save the ingest outcome's normalized accepted request under that same lease,
retaining resolved owners and absolute plugin/configuration paths rather than
depending on an owner file or changed defaults. This initializes the normal
processing database if preflight had not yet done so. Continue reconstructs the
saved request and acquires a new writer lease; it does not quit or abort jobs.
Availability follows actual unfinished source/content work, including deferred
work after a completed latest run, and remains disabled for an active writer.
IMAP connection interruption uses the same saved-request path with a distinct
`paused` status and informational notice. Activity labels its existing continuation
button **Resume** for the latest paused run and displays its network reason in
the phase caption. Paused status circles use the amber pause symbol.

Native Close callbacks from pywebview's worker threads dispatch Cocoa focus lookup
and closure to the main thread, with a bounded result wait. This includes personal
default-list editors that are not attached to an archive document.

`IdentityPickerApi.search` validates a typed selection against `picker_page`,
opens a search session for the picker archive and passes startup query parameters.
The picker displays pending navigation before awaiting this bridge, suppresses
duplicate clicks until completion, and retains errors visibly for retry. The native
lifecycle probe verifies ten exact results from group and address counts while
another person is selected, without a recovery dialog obscuring the results.
Name labels produce shell-quoted Any selectors; unnamed groups labeled with an
email address use a full-group header scope to distinguish them from individual
address searches. Counts produce `IdentityMessages`
with the visible address IDs, channel, inclusive dates and display label.
Email-label fallbacks copy the request with only the action changed, preserving
visibility and date constraints. Institution membership and name aliases filter
`organization_domains.provider=0`; durable organization records remain intact.
`gui/app.js` runs the startup search and displays a removable scope chip; search
page and count bridges apply the same scope. The read-only SQL joins processing
evidence to catalog messages by SHA-256, preserving distinct messages and excluding
the plain-text fast path for scoped searches. `make test-native-application` exercises real Cocoa picker navigation while another
archive is open; Chromium exercises filtered counts, the removable scope chip
and the shipped widgets through real bridges.

`PhoneNumber` observations are projected onto address rows and unioned for each
visible person group. The Name table renders one observed number directly or a
native HTML `details` disclosure for multiple numbers. Chromium and native Cocoa
fixtures exercise expansion alongside name/count navigation and manual grouping.

Preview requests retain each future with typed archive/generation/message metadata.
`request_previews` and `take_previews` alone merge completed results under the
preview lock; invalidation cancels queued obsolete work. Running obsolete results
are consumed without publishing or clearing newer pending IDs. `make test-gui`
uses real SQLite locking, archive replacement and missing-index failures to verify
these boundaries without replacing the preview reader.

An eight-worker application executor retains named import futures. Completion
notifications trigger collection of results and errors. Import futures remain tracked through
worker tails; cancellation of a queued import closes its controller job and lease.
Quit stops admission, cancels queued work and waits on futures under the existing
deadline. The independent watchdog, export cleanup and quit waiter remain outside
this pool. `make test-quit` covers pool saturation, queued import cancellation,
visible command failure, and unchanged recovery and process-exit bounds.

Cocoa Open, About and Setup commands and startup export cleanup share named
futures, command admission, error collection and bounded shutdown. Native UI
marshaling and source-preservation rules remain. Dedicated-thread exceptions
are documented in the [threading audit](../THREADING.md).

## Function audit repairs

`original_part_payload` navigates boundaries in the original RFC bytes and decodes
only the selected entity's transfer encoding; it never serializes parsed headers.
The viewer retains raw bytes and a part path alongside an attachment descriptor.
`safe_filename` removes forbidden characters, handles reserved Windows devices and
bounds encoded length, then repeats trailing-character/device checks after
truncation. Attachment opens use separate UUID directories.
Standalone viewers request a fresh `asset_url` bootstrap ticket. Reusing the
parent's final URL fails when a new private webview clears or isolates cookies.
JavaScript request generations reject stale preview/confirmation and options
responses. Ingest/graph reuse releases the application lock before synchronous
native calls; menu/focus code snapshots registered windows under that lock.

Attachment description catches transfer/locator failures per attachment and
returns unknown size plus a diagnostic. The UI keeps that row visible without
preview/open/save controls; whole-message export stays available. Explicit
attachment APIs keep strict decoding. Boundary location recognizes CR, LF and
CRLF without reserializing the selected entity.

Standalone message windows receive the application menu at creation and remain
in the shared native window snapshot and Window menu. Native Close remains
available when a standalone viewer is focused, including on macOS. Native
acceptance checks actual File/Window/Help headings and Close enabled state.

Raw payload location scans physical header lines using the standard parser's
header/continuation boundary, rather than assuming every body starts after a
blank line. This retains malformed first body lines and nested headers. All
explicit attachment extraction uses original bytes and strict transfer decoding,
including ordinary binary attachments; CID-only display retains best-effort parsing.
Misplaced Unix envelopes inside headers are rejected as ambiguous. The public `uu`
codec retains legacy uuencode aliases; only its ASCII transport line endings are
normalized, preserving decoded bytes and reporting malformed/truncated input.
`OriginalMimeParts` lazily caches each container's header and child-boundary
traversal. One instance serves the complete description; HTML preference selection
also reuses its existing parsed-node list. Explicit single-part exports use the
same locator. Encoded RFC child trees retain production's depth-first IDs.
`parsed_message` falls back to header-only parsing on MIME recursion/value failure;
Raw Source requests select header-only parsing immediately. Hash-verified retrieval
occurs before this fallback, so integrity errors still propagate.
`display_entity` strips one leading `>*From ` envelope line before every reader
parse, so MIME part paths are relative to that entity; Raw Source and exports read
`read_message_bytes` directly and keep the line.
`gui_metadata.message_metadata` builds View Message Metadata as typed
`MetadataSection`/`MetadataRow` groups from read-only (`mode=ro`) catalog, search
and optional processing connections plus the reader's own MIME description; the
bridge method `message_metadata` returns it, and `app.js` renders it in
`#metadata-dialog` from the (i) button, Tabulator `rowContext` and pane/frame
`contextmenu` handlers.
The reader footer describes extracted-text availability rather than a stale
`.txt`-only restriction; attachment MIME type and selected extraction policy govern
actual text availability.
Reader limits use the shared `MimeLimits` model, re-exported from `processing.mime`
for compatibility. `MimeReaderBudget` bounds retained decodes and checks transport
size before copying/decoding; uuencode declared lengths are checked before the
stdlib codec can pad malformed short lines. Raw containers share backing-byte
spans, and decoded children reuse their parent's cached bytes. `walk_mime` checks
depth/counts before scheduling children and propagates resource exhaustion rather
than silently skipping IDs. The GUI discards the incomplete traversal/caches and
offers Raw Source; raw reads and the initial stdlib parse still occur in memory.

## Timing and status ownership

`UpdateService.check_finished` publishes after the complete timestamp/phase/detail
result, including failures. The native Windows feed probe captures that future
before starting discovery. Suggestion/preview failure deadlines return their
typed error fields while retaining running work for an explicit retry. Result
arrays append through `concat` rather than a function-argument spread.

The search state proxy publishes assignments to its state-change event. Completed
and invalidated drag exports replace their Map so observers are awakened even
when an unselected row's export changes no visible DOM. The real reader/export
driver exercises that path through actual temporary EML files and copy-only tokens.

`coordination.js` shares one pending status Promise per About/Activity/options
page. Concurrent refresh callers join actual settlement; `fresh()` joins older
work before reading post-command state. Windows Preferences similarly coalesces
state reads and waits for a fresh post-Check snapshot. Existing generation/edit guards remain responsible for preserving
user input. Suggestion focus handling uses the actual blur/mousedown events;
message layout uses animation frames and existing resource-load callbacks.

Connectivity, scanner, command supervisor, asset server, feed gateway and
WinSparkle scheduler cleanup check actual liveness after their bounded joins.
Scanner plaintext resources and native updater objects remain owned when their
workers cannot stop. Application resource teardown attempts remaining independent
cleanup and reports accumulated errors. These checks do not impose a hard deadline
on arbitrary blocking filesystem calls or synchronous native SDK cleanup.

Scanner close uses a dedicated teardown lock, separately from its short IPC/state
locks. A concurrent failure cannot interpret detached ownership as completed
termination or release runtime files while another closer is joining the process.

`native_javascript.py` adapts the pinned Cocoa and initialized WebView2 evaluation
methods. Per-window futures settle once, are released on Close and reject late
publication after abandonment. Evaluations queue onto the native UI thread;
callers wait off that thread with a final 15-second failure limit. WebView2
continuation faults propagate rather than stranding the SDK semaphore. Cocoa
retains the SDK's separately delivered Promise results and distinguishes WebKit's
unsupported immediate result from execution errors. Actual Windows execution
remains a separate VM acceptance requirement.

The application's pinned `Window.evaluate_js` boundary recognizes only the SDK's
API-reply callback prefix and posts that script through `post_window_script`.
It preserves ordinary evaluations and Promise callbacks, including their native
errors and 15-second failure deadline. One-way replies do not create a waiting
Python future; the page's Promise resolution establishes actual delivery. Closed
windows discard queued replies, including a Close that races native dispatch.
Activity removes expired reply callbacks, and late delivery skips a removed callback.
`DesktopLifecycle` owns the common sleep, wake, network and status handlers and
one `ImapTransport` for each application on macOS and Windows. Native adapters
pass OS path-query lambdas to these handlers; interface availability remains a
hint and real IMAP attempts determine connectivity, including captive portals.
The macOS adapter subscribes to workspace sleep/wake and a SystemConfiguration
run-loop source for IPv4, IPv6 and DNS. Windows uses the native
[`PowerRegisterSuspendResumeNotification`](https://learn.microsoft.com/en-us/windows/win32/api/powerbase/nf-powerbase-powerregistersuspendresumenotification)
callback API, including automatic unattended resume, and reuses pywebview's
pythonnet runtime for .NET `NetworkChange` address/availability subscriptions.
Neither adapter polls or changes the machine's power/network state.
Wake and network events post status changes through the native window list,
without taking the application lock on Cocoa's main thread. Callback exceptions
are contained; close serializes with callbacks, rejects queued OS queries and
removes observers, run-loop sources, native power registration and static .NET
delegates. An unavailable native subscription logs a warning while the common timed retry policy remains.
Activity coalesces reads with any in-flight refresh and clears its history error
after a successful reply. Explicit Suspend and Quit stay authoritative.
`make test-desktop-lifecycle` checks host and Windows type definitions and
exercises common cancellation/disposal and native Cocoa notifications. A focused
`clr` stub describes pythonnet's dynamic assembly-loading API without replacing
its runtime. `make test-frozen-lifecycle` builds a real executable with
the production freezer import flags and exercises native installation, synthetic
sleep/wake and cleanup outside the source checkout. The macOS `python-browser`
CI job runs this frozen component check after installing dependencies.
Adapter imports stay local
to their platform branches and statically visible to PyInstaller.
`make test-windows-lifecycle` requires Windows and exercises
actual native power registration, registered callback dispatch for suspend and
both resume types, .NET network delegates against real interface queries, and
cleanup. It runs in branch CI on Windows; synthetic callbacks do not establish reception of physical sleep,
wake or interface changes, or installed MSIX acceptance.
Activity bounds status/control reply waits at 15 seconds and reports an unconfirmed
outcome before reading fresh status. Commands are never automatically repeated;
password validation retains its existing lifetime and cancellation safeguards.
`make test-native-replies` checks real Cocoa API exchanges while rejecting the
redundant synchronous acknowledgement, plus a browser-level lost control reply.

## IMAP run coverage

Additive `saved_workers` and `concurrent_processing` snapshot fields keep saved-content
lane updates apart from source/scanner updates. Activity renders both groups and source
statistics during overlap. The overlap flag requires active work in both groups;
saved-only and source-only phases have their own labels. Both terminal formats
also show saved lanes. Historical files retain their previous presentation.
The active overlap explanation is restricted to running snapshots. During combined
work, real progress changes sample the saved-backlog query at most once per second;
the last source checkpoint refreshes immediately. Idle refreshes reuse the sample
and shutdown takes an exact count. No polling timer
is introduced.

Unknown-byte source inventory reports ETA unavailable while partitions remain;
finishing known byte input may still report finalizing before its checkpoint.
Activity shows run-specific message count, earliest/latest IMAP INTERNALDATE values
in UTC and year counts before the workers table. The coverage table uses intrinsic
widths for both columns. The range uses source IMAP INTERNALDATE, not header dates or download times.
Separate acquisition counters exclude attached-message extraction and saved processing.
Acquisition records complete bodies before sending them to the scan pool.
Historical IMAP runs without recorded download coverage show unavailable in both
the history row and details; no dated messages shows an explicit
empty state. `make test-imap-progress` validates the estimator and actual browser.
