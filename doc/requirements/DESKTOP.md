<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Desktop requirements

Suggestion wait errors end the current request even when work is still pending;
only a new explicit request retries. Native Close veto warnings publish without
unrelated progress or status reads. Document watches live only while their document
retains a window, child or job. Unavailable disk health is observational About
status, not a newly issued notice on each read.

Current subsystem contract and acceptance boundaries. This is not a claim of
platform/release acceptance. Deferred features live in [plans](../plans/README.md).

## Timeout status and screenshot identification

For IMAP timeouts, show a short **Timeout** status and a yellow traffic-light
circle containing a horizontal dash. Keep **Resume** available for unfinished
work. Do not show a traceback, red failure box or finalizing ETA for this status.
Apply the same presentation to earlier saved IMAP runs whose top-level failure
is `TimeoutError` and whose outer traceback identifies IMAP transport; retain the
original status/diagnostics on disk. An IMAP root alone does not establish the
origin of a timeout in a mixed-source run. A real failure
that merely contains a timeout in its exception chain must remain a failure.

Show the launch application version in parentheses at the top right of native
application windows, including Search, Activity, About and Preferences. macOS uses
the title bar; Windows uses its native menu bar and includes it in the caption. Preserve
custom titles and the native document-path menu. Repeated activation must not
add duplicate version labels; later editable installs must not relabel a running
process. Read the version from installed metadata, never a hard-coded candidate.

## macOS document paths

Saved archive Search and Ingest windows associate their native title bar with
the user-selected archive folder. Control-click, right-click or Command-click
the document title/icon to show macOS's ancestor-folder path menu. Preserve the
application's title and message count. Untitled, About and settings windows
have no represented path. This integration is macOS-only and never changes
archive or source content. Windows provides **File > Show Archive in Explorer**
for the active saved archive, disabled when no document is active.

## Saved import recovery and notices

During saved-mail processing, show **Messages requiring processing**. Count each
canonical archived email once across its pending, running or failed jobs,
including body/attachment work and blocked dependencies. Exclude unpublished
inputs and future downloads. Refresh on committed work/status changes and at completion;
CLI progress may coalesce unlabelled refreshes (at most four per second) and the
saved-work count (at most every two seconds, or less often when the count is
slow), but phase changes and final states always render;
zero means no known unfinished saved-message work, not that future downloads
are complete. Explain that an email leaves the count only when all its tasks finish;
the count may stay level while earlier processing stages complete tasks.
Old snapshots without the counter show Unavailable. This reporting
must not change the processor configuration or trigger rebuilding.

During archived-content and pending-ingest recovery, show the active processor,
job activity and finished-job count. Use an indeterminate progress bar while the
job total is unknown; do not display an idle-worker dashboard or finalizing ETA
for active recovery. Failed/stale saved runs shall not appear actively processing.
History status circles are at least 22 pixels, with a check for running/completed,
an X for failed/disk-full/stale, and a pause symbol for interrupted runs, alongside
text labels. Accepted GUI imports show startup immediately while archive
preparation precedes the first saved run snapshot; old failures retain their state.
Each saved run must retain the application version captured at producer launch,
including a later failure. Show it in parentheses after the timestamp in the
history entry and selected run details.
An editable reinstall or a newer history viewer must not relabel a saved run.
Older snapshots without a version display **(version unavailable)** without rewriting them.
Explain that finished processing jobs are work for messages or MIME parts,
potentially several per email, rather than newly imported message counts.
Label saved work **Processing saved mail**. During processing stages, including
intervals between jobs, show finished tasks and average tasks/second instead of
zero source-message/file/rate cards. History summaries use processing counts too.
The worker table separates operation, current task/source, download/import
progress and that worker's finished processing tasks. Keep Thread, Operation,
download/import progress and finished-task columns at constant widths across
activity updates and window resizing. Current task/source takes the remaining
width and wraps long paths. Narrow windows may scroll the table horizontally.
Preserve each worker's
count across tasks and idle periods; never copy the global total into its row.
Old snapshots without worker totals display unavailable rather than invented
counts. Describe IMAP source containers as download partitions, not files.
Use the worker table for worker activity; omit the Workers and Peak workers
summary cards from both source-import and saved-mail processing views.

Ingest history Sources shows IMAP username, hostname and port instead of internal
account IDs and locator query options. Local paths remain readable. Missing or
invalid account configuration shows an unavailable-account label; viewing history
never connects to IMAP or changes saved source locators.
Invalid or unreadable settings also show an actionable warning without a validator
dump or traceback. Log the warning once per changed condition, rather than on every refresh.

Opening an archive with unfinished work asks before reconnecting or processing.
Show source identity (IMAP username, server and port), first start and latest
interruption, messages imported and duplicates ignored. Sum saved attempt counts
since the preceding completion or explicit abort; these are saved progress totals,
not a fresh count from the server. If a process died without a final status, show
its last saved progress time and state that the interruption time is unknown.
Offer **Stop import**, **Leave import suspended**, and **Continue Import**, without
phase checkboxes. Leaving suspended and closing the dialog preserve work and ask
again on reopening; Continue Import resumes both ingest and content processing
using saved policy. Initially focus Leave import suspended so Enter preserves
the checkpoint. Focus changes and count/name/message navigation must not
repeat the automatic prompt; Continue Importing… remains an explicit way to open it.
Stop import cancels all displayed saved traversal and pending,
running or failed jobs under the archive writer lease, retaining archived mail,
source checkpoints and run history. A changed source history blocks a stale stop request.
A later explicit import can begin a new continuation; cancelled derived work may
be regenerated with explicit rebuilding.

Search-window warnings and errors stay expanded until the user selects Collapse
messages or Dismiss messages. Collapse leaves a bottom message pill. The pill reopens all messages received in that
window; reopening leaves the text visible until manually collapsed. Messages are
plain text in a scrollable region, including earlier warnings after another
arrives. Native application notices also remain in About during the session.
Warnings use a yellow banner. **Dismiss messages** hides both the banner and pill;
later status refreshes must not replay dismissed notices. Newly issued notices
remain eligible for display, even when their text matches an earlier notice.
Import warnings, errors and completion notices must reach only the search window
owning the operation, not another archive or sibling search window. When Close
transfers an active import, subsequent notices follow its new owner. The same
scope applies to retained startup status and unexpected background-command errors.
Application-wide warnings remain shared, and About may retain the aggregate history.

## Shutdown feedback

During active import, Quit offers **Suspend import and quit** and explains that
saved work resumes later without duplicate imports. During a rebuild, Quit asks
**Abort rebuild and quit?**, explains that quitting aborts the rebuild, discards the
partly rebuilt databases and keeps the current ones, and offers **Keep Rebuilding**. After confirmation, loaded
application windows show a full-window translucent gray overlay (20% gray fill)
with centered black **Shutting down…** text at 50% opacity. It covers existing
dialogs, blocks content interaction and cannot be dismissed with Escape. Canceling
Quit leaves the UI usable. Display must never delay the existing five-second
shutdown deadline or interfere with deferred/canceled update installation.

## Original mailbox labels

Show IMAP folder names with percent escapes decoded exactly once, including spaces,
Unicode and brackets. Preserve literal plus signs and encoded percent signs. Decode
only display labels, after splitting the stored hierarchy: an escaped slash is part
of a name, not another folder. Local filesystem names remain literal. Stored paths,
counts, saved selections and search filtering remain unchanged in both volume modes.

## Desktop Help and user manual

macOS and Windows provide a Help menu with What's New, Community Forum, Contact Support,
User Manual, Source Code, and License. Web actions open the project's Discussions,
Issues, `/manual/` website page, and repository in the system browser. License
displays the complete embedded project GPL text offline in a selectable window.
Existing About and update actions remain available in their platform menus.
The macOS application menu and Windows Help menu place **Check for Anti-Virus Updates**
immediately below **Check for Program Updates**. The anti-virus command opens About
and starts the same verified definition update as its identically named button,
with progress and success/failure feedback; repeated requests during that check
must not start another download. Program-update preferences use the same program label.
The website navigation labels its documentation entry User Manual and links to
`/manual/`; Advanced remains available through the manual, rather than the header.
The manual indexes Importing, Searching, Features (`/features/`), and Advanced.
The former `/use-cases/` route redirects to Features for existing links.
Website headings use Email Collection Toolkit consistently, and internal links
use current routes with valid section anchors. The homepage exposes the User
Manual; Curation remains an archival overview. Community Forum and Contact
Support use the same destinations as Help. Website and reference documentation
describe the supported Python desktop and preserve manual identity/tag data.
Hosted CI runs built manual/link acceptance after installing Zola; a test skipped
before that prerequisite is available does not satisfy website validation.

## What's New

`src/mailarchiver/whats_new.yaml`, shipped with the application, holds curated
entries: a unique id, the first version it applies to (`since`), a title, a
plain-text body, a `significant` flag and a `scope` of `application` (default)
or `archive`. Help > What's New lists every entry at or below the running
version, newest first, offline and escaped. Search windows show a non-modal
banner of significant entries not yet dismissed. **Don't Show Again** records
application ids in `preferences.json` (`whats_new_dismissed`) and archive ids in
that archive's `config.yaml` (`seen_notices`, written under the writer lease);
**Close** hides them for the session. Archive entries show only in windows of an
archive that has not dismissed them. A first launch and a newly created archive
record every existing entry of their scope as seen. Routine fixes stay out of the
file or are not significant.

## Shared Python Windows desktop

macOS and Windows share the Python document controller,
search, completion, verified message reader, and HTML interface. The Windows
deliverable is an x64 MSIX, including private Python and locked runtime
dependencies; no Rust GUI or private Rust-to-Python worker is required.
MSIX assembly must retain complete dependency licenses and reject unknown license
evidence. Missing metadata labels require exact reviewed license-text evidence.
WebView2 is external and missing/incompatible runtime startup must fail visibly,
without falling back to Internet Explorer. Windows status publication must tolerate short-lived
reader sharing conflicts with bounded retries, preserve the complete temporary
file on failure, and retain a completed import status despite concurrent GUI polling.
Windows Ctrl shortcuts complement
macOS Command shortcuts. The complete GUI requires Windows archive creation,
importing, processing and identity editing, plus bundled ClamAV and working
definition updates. Reader packaging does not exclude these requirements.
Windows archive selection must use the standard system Open dialog. Selecting
any file or subdirectory inside a collection must open its enclosing archive,
including legacy archive folders without the `.mailarchive` suffix. Invalid
selections must report an error without modifying the selected file or archive.
Windows mapped drives and UNC shares must open through standard Python SQLite.
Validation, search and message reads must retain read-only database access and
SQLite locking; URI-reserved characters in archive paths must remain literal.

Reader operations must preserve every collection file, including databases.
Explicit message/attachment exports and per-user saved searches are supported.
The Python preview uses a separate package identity so it cannot upgrade or
replace the Rust preview. Signing reuses the pinned test certificate; missing
private-key access must fail, never generate an unrelated key. Versions derive
from `pyproject.toml` using the shared release mapper. Native macOS, installed
Windows activation, signing, and performance require their own evidence; a
source test or unsigned payload is insufficient to claim those gates passed.

## Desktop application documents and windows

Python/pywebview remains the selected desktop architecture. The Dioxus/Tauri
trial plan and Wry/egui migration are historical; the Rust GUI is retired.
Independent Rust importer and verification tools remain in use. End users receive
the Python GUI and dependencies together without installing a runtime.

The current pywebview application uses HTML/CSS/JavaScript and its native Python
bridge. The following asset-server rules describe that implementation and its
security baseline; they do not prescribe the unimplemented worker transport.
An application-owned HTTP server binds only to
`127.0.0.1` on an ephemeral port and serves only packaged GUI assets. Each
window starts with an unlogged, one-use cryptographic nonce that establishes a
session-only `HttpOnly`, `SameSite=Strict` cookie and redirects to a clean URL;
every asset request requires that cookie and the exact loopback host, and any
request carrying an `Origin` header must name that exact origin.
Bootstrap redirects explicitly declare an empty body. Asset HEAD responses
report the GET content length without reading or returning the asset body.
The server sends no permissive CORS response and stops with the application.
Any future state-changing HTTP API must additionally require an explicit CSRF
header. The applications must be packaged
with Python and all application dependencies. Users must not need Python,
`pip`, `pipx`, `uv`, or a source checkout.

An `ApplicationController` owns application preferences, archive-document
sessions, active-window routing, recent archives, and operating-system open
and reopen events. Native menu callbacks resolve the active window when they
are invoked. Discardable, versioned preferences are outside every archive in
the platform-appropriate per-user application directory. They contain the
last archive and at most ten recent archive paths, but no archive content or
credentials.

Preferences include **Maximum number of workers**: Half the CPUs (default,
rounded down to at least one), All CPUs, or a custom positive whole number.
Detect logical CPUs and cap the effective limit at twice that count; when CPU
detection is unavailable, use one CPU. Reject invalid user input. Resolve saved
CPU ratios on the current machine and bound a migrated custom value to its cap.
Apply choices to newly started or continued importing and saved-mail processing;
do not resize an active pool. CLI `--workers N` takes precedence, leaves the saved
choice unchanged and disables all worker preference controls, with the note
`# workers set to {number} on command line`. Generic ingest, process, rebuild
and standalone IMAP use the preference when their flag is omitted.

Preferences also expose **Maximum IMAP connections per account**, default 8,
accepting whole numbers 1–15. Persist it independently of processing workers.
A `--workers` override must leave this control editable. Connection changes apply
when starting or continuing an import; active imports keep their existing budget.

The Preferences JavaScript API must expose only settings state, saving, update
checking and completed-close methods. Native window state and close-event handlers
must not enter pywebview discovery; opening and reopening must remain responsive.

Both platform Preferences windows save valid edits automatically without Done or
Save buttons. Windows reuses its modeless window, flushes the active text edit
before title-bar Close, and keeps invalid input open with feedback. Close must
not block the native event loop; application Quit retains previously saved choices.
Update checking follows actual backend availability, with an explanation when unavailable.

On macOS, Preferences is a reusable, nonmodal native window with traffic-light
controls and no Done button. Valid control changes save immediately; closing with
the red control or File Close commits an active text edit. Invalid worker input
leaves the prior saved preference intact and displays an explanation. Reopening
shows the current saved choices. Source checkouts explain that in-app updates
require the installed application; do not enable a check without a real backend.

An `ArchiveDocument` represents one archive. Opening validates the directory
and the versioned layout and SQLite readable state of both databases read-only,
except for lease-protected recovery of hot rollback journals left by a crashed
writer. It does not create missing databases or migrate schemas. A missing or invalid saved archive is removed
from recent preferences and reported in About status and stderr; About remains hidden until requested. The document
retains the user's absolute display path and also uses a canonical,
filesystem device/inode pair as its process-local identity. Windows opened through
aliases of the same archive share the document's ingest state, child windows,
and publication generation. The document remains alive while any search
window, child window, or ingest operation uses it.

Every search window has a lifetime-stable document binding and independent
query, sort, selection, mailbox-filter, and geometry state. **New Search
Window** in the **Window** menu attaches another window to the active document;
it is disabled when no saved archive search window is active. **Open**, **Open
Recent**, and an operating-system open event create a window for the requested
document only when it has none; when the archive (or any alias of it) already
has a search window, they bring that window to the front instead of opening a
second copy, preferring the active window. They must not silently retarget a
search window of a different archive.

Startup opens explicit document paths first, otherwise the last valid archive.
When neither is available, show a single setup window with all three numbered
boxes visible: **1. Select the root folder to ingest**, **2. Select where your
archive is stored**, and **3. Start import**. Each folder button opens a native
folder browser and displays its accepted path in a selectable, read-only text
field. Reopening a picker starts at the previous choice; cancel preserves that
choice. The archive may be an existing valid archive or a pre-created empty
directory outside the source. macOS setup pickers must disable New Folder,
including before source selection, so browsing cannot create input directories.
No archive is initialized by
selection alone. Disable Start import until both folders are selected and while
any setup dialog is pending. Reject equal or nested source/destination folders,
including symlink, Unicode, and case aliases, before creating or opening a
destination. Start
import reuses the selected root without asking for it again, retains owner email rule
setup and antivirus confirmation, and opens the Activity progress window after
starting the worker. Cancellation of import settings keeps the setup choices available for retry.
A **Cancel** button beside Start import (also Escape) quits the application.
The Cancel action itself must not create an archive, start import, or write
preferences. It does not undo earlier writes: normal startup may already have
removed a missing or invalid remembered archive from saved preferences before
showing setup.
If another window is importing, use the normal Stop Import and Quit confirmation
and retain its writer lease until checkpoint completion or the five-second exit
deadline. It and native File → Close are disabled while a setup operation or dialog is pending.
The Close lock applies globally, including Cancel and native modal focus falling
back to an existing search window; a queued Close action must also refuse closure.
Folder pickers must clear any warning accessory left by a previous import dialog.
Cancel must atomically reserve a job-free quit against import publication; if a
job wins that race, present the normal stop confirmation and apply the shared
five-second deadline. Setup Cancel must not wait for its JavaScript reply before
requesting Quit.

When launched through `ect gui`, macOS must not reinterpret the Python
launcher or command-line option values as documents. Explicit `--archive`
handling and genuine Finder document-open events remain supported. Configure
this behavior for the running process without writing system or user defaults.

`ect gui --new` forces this setup for one launch, bypassing both remembered
and environment-selected archives without clearing preferences or altering old
archives. `--new` and `--archive` are mutually exclusive. On macOS, holding
Option (Alt) while launching the app invokes the same setup; keep it held until
the window appears. Option-clicking its running Dock icon also opens setup.
Only one setup window is shown per process. A missing or invalid last archive
is removed from recent state and reported, never recreated. Closing setup
leaves About and File New/Open available. New asks for a permanent destination
before opening a search window, then offers Import. Accepting the default
Untitled name must work. Native save results may be strings or path sequences;
neither form may truncate the path. File New/Open/Close have Command-N/O/W
shortcuts on macOS. Search windows have no Open Archive toolbar button.
The archive path appears in the native title bar, without a duplicate toolbar label.
The native menu order is Application, File, Edit, View, Window. Existing archive
directories do not require an extension. Opening checks SQLite schema and layout
read-only after any required hot-journal recovery, without scanning every database page; this is not a full corruption
audit. Open failures appear in About and stderr even if a document cannot open.

The About window is retained hidden at startup and opens through the application
menu. Closing it dismisses it
until the user chooses the application menu's About command; status updates and
Dock activation must not reopen it. Closing the last visible window keeps the
application running with About and File New/Open available. It displays the installed version, current
free space on the active archive's filesystem (or the user's home filesystem),
Internet reachability checked when About opens, startup errors, warnings, and each open archive's
latest ingest status.
About populates through the real native status bridge on application, filesystem and focus events.
An import writer's SQLite lock must not fail the whole status response. About
bounds its plugin-settings lock wait to 50 ms, marks both inventories temporarily
unavailable, and retries on the next status event or explicit reopen without hiding other database errors.
Its script policy must permit pywebview's dynamic bridge functions, as the search
and ingest pages do. A delayed bridge retries and clears its warning on recovery.
Only explicitly selected window methods are exposed to JavaScript; application
controllers, documents, and native window objects must not be recursively exposed.
About's **Show processor graph…** opens the read-only registry DAG in a separate
window; see [processing](PROCESSING.md#registered-processor-graph).

**File → New** asks for a new or empty permanent `.mailarchive` destination
before creating its blank search window. It initializes BagIt, both databases,
and operational status state, and refuses to overwrite an existing archive or
nonempty invalid directory. **File → Import Mail…** collects one or more supported
local files or directories, owner names, explicit final
confirmation, and starts the same typed ingest service used by the CLI on a
worker thread. ClamAV has an explicit opt-out; the DMG bundles the engine and
project definitions, while development uses a local library and `etc/clamdb/`. Missing library
or configuration files produce a warning banner in the Activity window and
macOS source picker. Scanner unavailability introduces no extra approval or
manual-review gate: import proceeds with scanner-error evidence and metadata
defects. An optional installation link opens the application release page without
installing software or starting a service. Startup errors likewise record evidence
and continue. About displays scanner and definition availability, date, age and
refresh status; explicit unscanned imports retain their warning in history.
The Activity window offers exactly two controls for its own archive: **Suspend**
(labelled **Cancel** while a rebuild is running), enabled while an import or rebuild
is running, and **Continue**, enabled when the latest activity was suspended,
interrupted or failed. Imports start only from **File → Import Mail…**. Cancelling a
rebuild stops it and keeps the current databases; Continue starts a cancelled rebuild
again from the beginning, since a rebuild is all-or-nothing.
Archive checkpoint progress reads **Verifying archived messages and saving
checksums**, describing local preservation work without implying online publication.
For imports, **Suspend** and **Continue** checkpoint and resume work. Suspension is cooperative
but prompt: show that current work is finishing until the current message and
source checkpoints are saved and the writer lease is released. Suspend and Quit
do not wait for the whole-archive checksum refresh, which rereads every
archived message; a refresh already under way stops at the next message.
Continue or the next completed import writes current manifests. Do not quit or cancel saved jobs. Retain accepted
settings even if suspension precedes processing initialization, so reopening
the archive can continue. Resume must preserve bytes and source idempotence.
Network-interrupted IMAP runs display **paused** with a pause symbol and a
**Continue** button. Explain that the network must be available before continuing;
do not display a failure traceback or error notice for this expected interruption.
On macOS, one source picker accepts files and directories together with an
**Import** action, without a preliminary source-type question. Its title names
the destination archive and its message shows the full destination path.
Selecting an entire directory, including the currently displayed directory,
uses recursive discovery. Cancel dismisses the picker without starting ingest.
Final confirmation shows the Email Collection Toolkit icon and destination heading/path.
Both scanned and explicitly unscanned import confirmations use a 560-point-wide,
selectable message area so archive and source paths need less wrapping, while
retaining their existing buttons and keyboard defaults.
Every import shows two multiline fields: **Owner emails (include)** and
**Exclude (applied after include)**. Newlines or commas separate rules; blank
and comment lines are ignored. At least one include rule is required to import.
The fields default to the archive's saved `config.yaml` owner lists. Until YAML
owner settings exist, legacy `owner-names.txt` in the archive and the top level
of selected source directories may seed the fields using the new exact/glob
semantics. No checkout or launch-directory defaults are used. A saved empty
list is intentional and must not resurrect legacy defaults. Invalid settings
are reported without overwriting them.
After final confirmation and acquisition of the writer lease, changed lists
are atomically saved in archive `config.yaml` as `owner.include` and
`owner.exclude`. Canceling either dialog saves no rules and starts no ingest.
A stale dialog must not overwrite settings changed since it opened. Source
files remain untouched. The packaged source rules continue to ignore a source
root's legacy `owner-names.txt`.

The version-2 archive `config.yaml` stores owner rules and the last source-picker
directory; version-1 navigation-only files remain readable. Successful imports
remember the source directory while preserving owner lists. Unchanged settings
are not rewritten. Missing configuration starts with defaults; malformed YAML
blocks editing/import with an error, since it may contain owner policy.
This file is operational and excluded from preservation tag manifests, but
should be retained when preparing a rebuild.

**File → Document Options…** opens one window per saved archive with the same
two rule fields and a **Save** button. Saving obtains the writer lease and
checks the content revision. Import blocks edits; background status refreshes
must preserve unsaved input. Ingest records its rules in
`status/owner-rules-used.yaml`. Options compares this snapshot with current
rules and identifies older imports whose rules were not recorded.
After a completed or orderly interrupted import, atomically regenerate
`owner-names-detected.txt` as sorted, unique matching archived sender addresses,
including senders from prior imports and applying exclusions. Detected addresses
are derived evidence, never expanded into YAML or reused as implicit owner rules.
Existing Sent/Archive classifications remain unchanged by rule edits or
reindexing; correcting historical misclassification requires a fresh rebuild.
The search window has **Search** and **Sources** tabs (real ARIA tabs; arrow keys
move between them). Sources replaces the search view with every imported top-level
directory or file and every IMAP account, each with a checkbox saying whether
Rescan Imports… includes it; unavailable local sources are marked. IMAP rows have
**Config…** for server, port, security, username and password; changing the
endpoint requires the password, which is verified by logging in and stored only in
the system keychain. Edits to config.yaml hold the archive writer lease. Buttons
that open a window or dialog end in "…" (Names and addresses…, Institutions…,
Continue Importing… / Rescan Imports…).
CLI processing, Continue Importing… and explicit rebuilding replay their saved
ingest policy without overwriting later owner defaults in `config.yaml`.
Only an explicitly requested import saves its owner rules as document defaults.

**File → Rebuild Databases…** targets the selected archive. Before changing
anything, confirm that rebuilding catalog details, search, derived content and
automatic identity evidence may take a long time. Cancel preserves all work.
It first runs the same rebuild as `ect rebuild` in the background (byte
progress in the search window's status line; search uses the current databases
until the new ones are published; Quit discards the replacement), then, when a
processing database exists, replays processors through the normal background
processing/status/suspension path. Each rebuild appears in the Activity window
as its own "Rebuild databases" run with its step, percent, bytes, ETA, message
count and final state, whether started from the menu or `ect rebuild`. It also
shows, refreshed about every 10 seconds, the mailbox being rebuilt (mailboxes go in
year order), messages rebuilt per year, names learned (addresses with a display name
in the new index), and each worker's last mailbox, messages and data read. Replay retains canonical messages, source
provenance and curator edits, does not download source mail, and preserves saved
source-import settings. Active work must finish or suspend before it starts.

Only a saved document holding the matching cross-process writer lease may
start ingest. The process-local document registry prevents duplicate UI jobs
but is not the operating-system lock. Different documents may ingest
independently. Successful publication increments the document generation and
identifies all attached search windows for refresh.
The OS lease is a nonblocking exclusive lock on
`status/archive-write.lock`; diagnostic JSON in that file records the operation,
PID, host, start time, version, and archive identity, but file presence never
determines ownership and a process crash releases the lock. CLI ingest, Rebuild
Databases, Sources and Document Options edits and the other writers listed in
[Writer lock](../implementation/ARCHIVE.md#writer-lock) use the same lease. During Import, closing its owning search window transfers the same operation
to another search window on that archive, preserving stop/completion signals and
the writer lease. Only its last search window refuses Close until import finishes
or suspends; the close callback returns promptly and explains that Quit suspends
import and exits the program, including the ⌘ Q shortcut on macOS.
Other archives and child windows remain independently closeable. The Window menu
lists the About, search, and Activity windows and brings a selected window forward.

`ect-search` is a read-only command-line consumer of both databases.  It
accepts ordinary full-text terms plus `any:ADDRESS`, `from:ADDRESS`,
role-specific `to:ADDRESS`, `cc:ADDRESS`, and `bcc:ADDRESS`, `subject:TEXT`,
`date:YYYY-MM-DD`, `before:YYYY-MM-DD`, and
`after:YYYY-MM-DD` filters, intersecting every supplied term. Date selectors use the worldwide calendar-date interval described below. Results default to ten
one-line headers, prefixed by the stable `messages.message_pk`; `--limit 0`
prints all matches.  Supplying one such number prints the original RFC 5322
message bytes from canonical MBOX storage.  The current implementation finds
that message through a catalogued generation-specific MBOX location and
verifies the recovered bytes against its SHA-256 before printing. Every ingest
records the location as part of the same publication as the message catalog row.
Within one result set, message numbers are right-aligned to that set's widest
number. Interactive terminals render subjects in ANSI bold; redirected output
contains no terminal control codes.

For a numbered message, the default display shows `To`, `From`, `Cc`,
`Subject`, and `Date` headers plus all non-attachment `text/plain` parts. If
no plain-text part exists, it renders non-attachment `text/html` parts to
plain text with Beautiful Soup. `--headers` includes every header; `--html`
prints decoded HTML parts; `--mime` prints the original RFC 5322/MIME source,
including all MIME parts and attachment encodings.

`ect gui` is the macOS/Windows pywebview desktop consumer of the same
search and verified-message retrieval functions.  A single search field uses
the CLI selectors and ordinary ANDed terms; shell-style quotes group spaces,
so `subject:"annual report"` is one selector while `subject:annual report`
retains the CLI meaning of a subject selector plus a free-text term. A nonempty
query follows the complete-archive count and automatic result-loading contract
above. A newer request must supersede an in-progress background search, and the
status must show its accumulated result count while it runs.

GUI query syntax errors (empty selector values, invalid dates, and unclosed
quotes) must appear as inline search feedback without a Python bridge exception.
Search pages and counts must choose filtering indexes before ordering indexes:
address selectors resolve matching distinct addresses before looking up messages;
date selectors use indexed UTC ranges under every sort order; body/attachment
terms use FTS MATCH and catalog hash lookups; mailbox selections start with
indexed source paths/volumes and observations. Preserve role, AND semantics,
complete results, and stable ordering. Literal subject substrings may scan the
subject expression index, but must fetch full message rows only for matches.
Regression tests must compile typed queries through the production parser and
SQL builders, bind their unchanged parameters to `EXPLAIN QUERY PLAN`, and
check filtering searches rather than accepting any mention of an index. Execute
the same statements to verify results and bound work on sparse large fixtures.

After three characters of the completion value (excluding its selector prefix)
the GUI immediately searches Any, Subject, and recognized
Date values. One Any lookup matches email substrings, original header names,
and current authoritative names, then derives From/To/Cc/Bcc choices and distinct
message counts from the matching header occurrences. It must work before content
processing finishes. Only one matching role defaults to that role; several
matching roles default to Any. Explicit selectors constrain completion to that
tag. A tile's tag menu shows the matching roles, including Any, with counts;
date tiles offer Date/Before/After. Retain existing query terms when accepting
a completion. Discard stale responses and immediately retire previous choices.
Limit individual address and subject suggestions to 20 each, alongside aggregate
substring and date choices. Address choices rank by distinct message count then
recency; roles retain original RFC header semantics. No zero-match address role
is offered. Invalid dates do not produce date choices. Removing a tile reruns
search with the remaining filters. The native window title
contains the active archive path and total deduplicated searchable-message
count.

### Worldwide date search

CLI and GUI date selectors shall cover a date anywhere across UTC+14 through
UTC−12, independent of the computer's timezone. For calendar date D, let
`start = midnight(D, UTC) − 14 hours` and
`end = midnight(D + 1 day, UTC) + 12 hours`. The interval is 50 hours:

| Selector | Required predicate on the resolved message timestamp |
| --- | --- |
| `date:D` | `start <= date_utc < end` |
| `before:D` | `date_utc < start` |
| `after:D` | `date_utc >= end` |

For `date:2020-01-05`, the interval begins at `2020-01-04T10:00:00Z`
and ends, exclusively, at `2020-01-06T12:00:00Z`. A message sent in Boston
at 10 p.m. on January 5, 2020 (`2020-01-06T03:00:00Z`) is included.
This deliberately broad interval can also include messages whose sender-local
date is January 4 or January 6. Adjacent date searches overlap by 26 hours;
their counts must not be added as if they were disjoint daily totals.
This is not a single calendar day in UTC−12: UTC−12 supplies the closing
boundary, while UTC+14 supplies the opening boundary.

Recognize ISO 8601 calendar dates (`2020-01-05`), month/day/four-digit-year
dates (`1/5/2020`), and English month-name dates (`January 5, 2020`), normalizing
them to the same calendar date. Quoted selector values support spaces, such as
`date:"January 5, 2020"`. Invalid dates must not produce date suggestions.
Compute UTC bounds once and bind indexed range predicates; do not change stored
timestamps, original message headers, date-source selection, or archive routing.
Tests must exercise both exact boundaries, all three input formats, leap days,
year rollover, the Boston example, and overlap between adjacent dates.

### Message viewing

Selecting a result shows it beside the list; double-clicking opens an
independent message window whose message pane scrolls through the complete
message, attachments, and source-location evidence. The result list can sort by date, subject, or
sender in either direction. When it has keyboard focus, Up Arrow and Down
Arrow move the selection and display the newly selected message. Result rows
show the indexed attachment count with a paperclip.
The single result column is not user-resizable. A draggable divider reallocates
width between the result list and preview without introducing a horizontal
result-list scrollbar or changing the current selection. It also supports
Left/Right Arrow (Shift for larger steps) and Home/End while focused, respects
minimum pane widths, and adapts to window resizing and the optional folder tree.
Each search window keeps its own split for its lifetime; standalone message
windows and printing have no divider. Browser acceptance tests exercise these
layout and selection invariants.
An unchecked **Search attachments** control searches only headers and message
bodies. When checked, the same ordinary full-text expression also matches the
separate indexed text-attachment table; metadata selectors retain their normal
meaning. The control does not extract attachment content on demand.
The GUI paints each result page from header metadata first, then requests its
indexed body previews on a background worker and fills a reserved third line
without blocking the initial result display. The Tabulator result table retains
complete result metadata client-side but uses its virtual DOM to paint only
visible rows; preview work is requested when a row is painted. Result rows
disable native text selection. A single selected row opens its message; modifier
clicks select multiple rows and replace the message with a selected-message count.
Dragging a selected row or the message-file icon uses the same export path: one
message becomes an `.eml`, and multiple messages become one mboxrd MBOX file
(the default) or, per the **Preferences** drag setting, a ZIP of `.eml` files;
both preserve each message's RFC 5322 bytes. **File → Export Selected
Messages…** saves the selection through a save dialog as MBOX (the default),
a ZIP of `.eml` files, or, for one message, an `.eml`, chosen by the file type.
The File menu is grouped by separators: the archive file (New, Open…, Open
Recent); mail in and out of it and its settings (Import Mail…, Export Selected
Messages…, Document Options…); whole-archive maintenance (Rebuild Databases…,
Revalidate Archive, and on Windows Show Archive in Explorer); then Close. Application settings are not in File: With no archive window in front, commands that need one (Import Mail…, Export
Selected Messages…, Document Options…, Rebuild Databases…, Revalidate Archive, Close,
Activity…, New Search Window) are disabled on macOS; selection commands also need a
search window. **Default Lists…**
follows **Preferences…** in the macOS application menu and the Windows Help menu.
Validate with `tests/test_gui_service.py::test_native_menus_route_through_the_application_controller`.
**File → Revalidate Archive** rereads every catalogued message and every file
listed in the BagIt manifests without writing to the archive, then writes an
HTML report to the system temporary directory and opens it in the default
browser. The report lists every file in the archive with its size, manifest
result, and, for each MBOX, its message count, how many validate against their
recorded SHA-256, and how many are redacted (always zero until redaction exists). Dragging an unselected row exports that row alone.
Message HTML links and recognized `http`, `https`, or `mailto` links in rendered
plain-text parts are never opened directly. Hovering an allowed destination
shows its complete destination in the bottom status bar. Clicking it presents
that destination with **Open Link**, **Copy Link**, and **Ignore** choices;
only **Open Link** invokes the system handler, and **Copy Link** writes the
destination as text and a URL to the pasteboard. Raw Source remains literal.
For a local file source whose stored volume-relative path begins `Users/`, the
viewer displays `/Users/...` so it remains an absolute filesystem path.
Literal, case-insensitive occurrences of every ordinary free-text query term
and every textual selector value (`any:`, `from:`, `to:`, `cc:`, `bcc:`, and
`subject:`) must be highlighted in the selected message's displayed headers and
body. Date-selector values do not create highlights.
Highlighting applies to plain text, sanitized HTML, and raw-source views without
changing canonical bytes or weakening the HTML sandbox. Its background color
comes from the strictly validated, versioned packaged `configuration.yaml`;
the initial value is yellow (`#fff59d`).
With a message selected, Command-F opens an in-message finder seeded with the
first textual archive-search term (for example, `from:beth` seeds `beth`) and
selects that term for replacement. The finder highlights its replacement text
in the displayed message; Command-G advances to the next match, and
Shift-Command-G moves to the previous match. Changing the selected message
retains the finder text but restarts at that message's first match, including
within a sanitized HTML part. The active HTML target must be visibly distinct
from ordinary archive-search highlights and scroll into view. If the finder is
closed, Command-G opens it and selects the first match.
Command-A respects the active pane: in the result list it selects every result
row, while in a plain-text or raw-source message it selects that displayed
message's text, excluding viewer headers, attachments, and provenance. HTML
keeps its native document selection behavior. A copy control copies the visible
body text; for HTML it also copies the displayed message subject and headers.

The bottom of the main GUI contains a clickable ingest-status line. During a
run it shows live completion, message count, active/configured workers, and ETA;
otherwise it summarizes the latest run. Clicking it opens a separate native
Activity window with its own close box. The **Window → Activity…** menu opens the
same window. That window browses every retained status file and shows the
selected run's aggregate statistics, sources, failure detail, and all worker
threads. Runs in progress (running or paused) lead the list; a thin rule and a
**Past Activity** label separate them from finished runs, and the label heads
the list when nothing is in progress. If the window is already open, either
action brings it to the front first and then selects the requested run, so a
slow page reply cannot leave it hidden, instead of creating a duplicate window.

The GUI lists every non-attachment `text/plain` and `text/html` MIME part and
allows the user to select among them. When multiple HTML parts exist, it opens
the most substantive decoded part by default. HTML is isolated and sanitized. Scripts,
forms, plugins, file URLs, and remote resources are blocked by default; remote
HTTP(S) images may load only after an explicit action for that HTML MIME part. Embedded
CID images may render from the verified message. Once the sanitized local HTML
document is available, its text remains displayable while permitted remote
resources resolve; a slow remote resource must not blank or delay the part.
Attachments appear in a list,
safe images and PDFs can be previewed inline, and opening any attachment is an
explicit action with confirmation for active, unknown, or mismatched MIME/suffix
pairs. Only allowlisted matching PDF, static image, and plain-text pairs bypass
that extra confirmation.
For a non-multipart message whose complete raw body, apart from surrounding
ASCII whitespace, is enclosed by case-insensitive `<x-html>` and `</x-html>`
tags, the GUI exposes the enclosed content as a preferred **HTML — legacy
x-html** view. This recovery also applies when a malformed multipart declaration
has no usable boundaries and therefore parses as non-multipart. An inline
mention of `<x-html>` does not trigger it, valid MIME parts take precedence, and
the recovered view passes through the same sanitizer and remote-content policy
as MIME HTML. **Raw Source** remains selectable and unchanged.
At the bottom of every message view, the GUI displays the archive mailbox path
separately from every source volume and source/forensic path where the message
was found. A nonzero MBOX byte offset is displayed as `?offset=N`, rather than
as part of the pathname; an absent or zero offset is omitted. Each local source
path has a copy control that writes that path, without any offset, to the macOS
pasteboard both as plain text and as a file URL.
When a message pane is taller than its displayed content, the source-location
section remains at the bottom of that pane; it never floats immediately after a
short message body.
When `date_source` is `received-median`, the GUI shows a warning banner across
the message and gives the message well a slight red tint. The original `Date:`
header remains visible and unchanged. The banner identifies the original
`Date:` header value, the computed UTC median of the usable `Received:` header
dates, and the computed UTC date used for archive routing. The latter two values
are currently equal but are reported separately so the archival decision is
explicit.
Command-1 through Command-9 select the MIME part having that numeric part ID;
Command-0 and Command-Shift-U select the raw RFC 5322 source.

Saving a message creates a disposable `.eml` copy containing the exact
SHA-256-verified RFC 5322 bytes; it never creates or changes canonical archive
content. Message-list rows and the separate message-file icon well share the
same drag implementation, which creates that copy only when a drag starts, never
while browsing, selecting, or hovering
over a result. Because the pywebview bridge is asynchronous, the first drag
prepares the disposable file and the next drag copies the actual `.eml` file to
Finder, Explorer or the Desktop. Multiple messages transfer as an actual MBOX or ZIP file. Neither
operation may create a `.fileloc`/`.webloc` shortcut or expose link/text URL drag
representations supplied by the application. The application explicitly writes
only `public.file-url` on macOS or native `FileDrop` on Windows, the modern file-path transfer type; macOS may add its own
compatibility aliases. Each drag export is isolated from attachment exports and later
drags; closing the viewer serializes with preparation and revokes every token.
Windows accepts only a registered export token owned by that viewer, never an
arbitrary path, and uses copy-only native OLE transfer. An active Windows drag
retains its export until completion even if the viewer or its parent closes. Other backends
without a native adapter hide and reject this drag control.
Dragging tests on both platforms are bug-report diagnostics: require
`TEST_DRAGGING=1`, leave it unset in CI and releases, and report skipped coverage.
Ordinary validation retains exact export bytes, ownership and lifetime checks.
The result table must finish initializing before startup clears or populates it.
Queued clicks must not select rows discarded by a subsequent search.
Message headers remain selectable text. Printing prints the displayed headers
and selected MIME part through the system print panel. Temporary message and attachment exports are removed when the GUI exits.

`summarize` is an optional macOS command that reads nonempty UTF-8 text from
standard input and prints only a one-sentence Apple Intelligence summary of at
most 30 words to standard
output. It uses Apple's on-device Foundation Models framework, never writes the
input to the archive, and reports a clear error when the device is ineligible,
Apple Intelligence is disabled, or the model is not ready.

All archive commands use `MAIL_ARCHIVE_DIR` as their default archive directory.
`--archive DIRECTORY` overrides that environment variable. If neither is set,
the command fails before reading or writing an archive.

The Python GUI identifies itself as **Email Collection Toolkit** and uses the
source-controlled rainbow-envelope icon in its native application identity.
Continuous integration runs on non-`main` repository branch pushes that change
files outside `README.md` and `doc/RELEASE_NOTES.md`, not again on its PR or
merged `main` push. Other documentation must still trigger validation. Pages
also skips `main` pushes limited to those two files. An explicit `[release-ci]`
head on any non-main branch must run DMG/MSIX/signature validation regardless
of that filter, without publishing. Signing must remove temporary private-key
material even if writing the PFX fails partway through. Forked PRs currently
need a separate CI policy. Ordinary checks and website jobs use macOS with
checksum-verified Zola; a focused Windows lifecycle job verifies native callback
registration and dispatch. Candidate validation additionally runs Windows x64.
Release publication requires a version-matching `v*` tag on main.
The required continuous-integration gate exercises the archive lifecycle and
complete HTML interface in headless Chromium with disposable fixtures. Native
Cocoa/WKWebView smoke testing is an explicit local macOS development check and
must not run in CI/CD. It uses a purpose-built one-message derived archive,
reports JavaScript-to-Python bridge completion once, exposes only `status`,
`search`, and `native_smoke_complete`, and omits the normal application menu.
It persists timestamped phases atomically and has independent child and parent
watchdogs. The first failure remains the primary report error even when
shutdown records additional failure phases. A required native-application gate
would instead need a logged-in Mac and XCUITest/XCUIAutomation.
The project also publishes a Zola-generated GitHub Pages site at
`https://simsong.github.io/email-collection-toolkit/`. The site links to the README,
release notes, GitHub releases, the current stable `v1.2.3`-shaped tag and
current beta `v1.2.3-beta1`-shaped tag when present, and project discussions.
The site uses the Email Collection Toolkit identity and shared stacked-envelope
SVG and derived PNG icons. Site validation rejects malformed Zola TOML, unreadable configuration, and
invalid UTF-8 with a path-qualified diagnostic instead of a traceback, before
checking for other missing website files.
Decorative homepage icons are hidden from assistive technology.
The home-page cover uses joined, diverging rainbow streaks, not repeating
rainbow arcs. Its title, subtitle, description, and tagline are selectable
HTML text over text-free artwork. The tagline reads "Email has a history. Keep it".
At narrow widths and browser zoom, the text reflows below the artwork and
remains available to assistive technology and when images are unavailable.
The banner's HTML dimensions match its displayed aspect ratio.
Banner sizing does not require container-query-unit support. The three desktop
tagline lines have no extra blank lines, and the mobile sentence retains
copyable spaces between words.
Provide text alternatives and readable introductory text and actions on mobile.
The horizontal keyboard photograph flows below the home-page story text at
all widths, preserves the complete image, and includes a linked Flickr credit.
Its home page gives equal prominence to individuals consolidating personal
exports and archivists curating donor collections. A separate use-cases page
describes both workflows, including an institutional digital-estate scenario,
native BagIt/Mailbag archive storage, MBOX handoff to ePADD, and explicit boundaries between
implemented and planned sources. It also provides a clearly labeled index of
digital-email-curation reports and related organizations; it does not imply
that planned application features are implemented. Every site page links to a
public privacy policy covering planned Gmail and Microsoft 365 OAuth access and
to a rights page stating the software's current GPL distribution, copyright,
and availability of non-GPL versions. The curation section renders a
responsive summary of the program's local file discovery, read-only ingest,
archive creation, search and reporting, verification, and sharing functions,
followed by its reports and organizations. Public website copy uses language
for archivists, avoids software-development jargon, and labels unavailable
functions as planned work.
The site's About page identifies Simson Garfinkel, summarizes his work with a
link to his personal website, and links to his GitHub profile and the project
repository. About links to a dated website changelog that records website
changes separately from software release notes. Website and documentation
must describe BagIt/Mailbag as native archive storage, not a separate export.
The Pages build pins its Zola release and verifies the downloaded archive
against a source-controlled SHA-256 digest before execution.

All primary navigation links remain visible at narrow widths and after
reordering; the header wraps instead of hiding positional links. Long code
examples scroll within their block without widening the mobile page. At widths
of 650 pixels or less, the page shell keeps 15-pixel side margins. Icon
regeneration closes its browser on success and failure.
Release assembly verifies the annotated tag's type, package version, and
ancestry on `main` before installing project dependencies, building artifacts,
or executing their entry points. Tag/version validation must not install the
project itself. A shared identity preflight must succeed before either the
macOS or Windows packaging job starts.
Preflight must check out the triggering commit, rejecting a tag that has moved
instead of validating a different revision from the package build.
Pages deploys on every `main` push and after a tagged release
publishes, using the release run's signed appcast rather than a release-list
query for that new asset; the two deployment paths are serialized.

## Archive status banner

Search windows reserve footer space for ordered plain-text archive notices,
rendered with `textContent`, beside the existing ingest-history and link status.
The banner is hidden without an archive, in standalone readers, and in print.
The initial notice states that only text attachments are indexed. PDF/Office
extraction and its indexing action/progress remain planned; no fabricated progress is shown.

## Identity picker navigation

Initial loads, refreshes and filter queries visibly report loading and hide the
empty-result message until a query succeeds. Retain displayed rows while
refreshing; stale responses must not replace newer results or clear their busy
indicator. Errors offer Refresh to retry. Identity queries remain read-only
during import; manual writes require suspending the import's writer first.

Double-click a canonical name or address (or press Enter on its label) to open
an Any-address search in a new window bound to the picker archive. Name searches
expand original header names, canonical names and merged aliases across every
address in the current manual person group. Literal email searches remain
address-specific. Explicit group aliases survive separating a member address.
Manual merges, address moves, separation and names save immediately and survive
processor replay; automatic authoritative matching remains disabled.

Name rows show available sender-signature phone candidates, deduplicated by their
normalized number within the displayed addresses and dates. Show a single number
directly; multiple numbers use a keyboard-accessible disclosure triangle that
expands the row to list all numbers. Preserve observed spelling and do not imply
verified ownership. Institution rows do not show this column.

Click a nonzero Messages or Signatures count to open its distinct message set,
using the displayed member addresses, inclusive date bounds and evidence channel.
The clicked row determines the target independently of the selected row. Report
opening progress immediately; show navigation errors with a retry action.
Email-labelled groups retain those filters and the non-person visibility choice
when their name action falls back to header evidence. Provider-domain settings
exclude those domains from institution members and institution-name search aliases;
manual institution records survive toggling the provider setting.
A filtered parent includes only its visible addresses. The resulting search has
a removable identity filter; additional terms and sorting refine that set.
No canonical message or source mailbox is changed. `make test-gui-processing`
checks grouping, search expansion, count projections, pagination and browser
navigation with purpose-made archives.

Preview workers return results without mutating window state. GUI preview requests
and completion notifications consume futures, reject obsolete archive generations, surface
reader failures and allow retry. Closing prevents new preview submissions.

Application imports use retained futures. Application completion handling
turns unexpected command failures into visible notices. Quit cancels queued
imports without starting processing and releases their writer leases; running
imports retain cooperative cancellation and the shared five-second deadline.
Watchdogs and shutdown cleanup never depend on available command-pool capacity.

Cocoa Open, About and Setup commands and startup export cleanup share named
futures, command admission, error collection and bounded shutdown. Native UI
marshaling and source-preservation rules remain. Dedicated-thread exceptions
are documented in the [threading audit](../THREADING.md).

## Function audit repairs

An exported attached message must preserve its decoded RFC bytes, including folds,
malformed headers and LF/CRLF endings. Multipart attachments also export their
original decoded payload. Export basenames must obey Windows restrictions and a
bounded UTF-8 length, including trailing-character and device-name checks after
truncation. Each external attachment open owns a different temporary path.
Late attachment results and owner-settings polls must not replace newer selections
or saved values. Native window calls must occur after releasing registry locks.
Standalone message windows must obtain fresh loopback authentication rather than
depending on another window's cookies.
Validate with `make test`, `make test-e2e` and native source/package acceptance.

A malformed attachment transfer encoding must not block its parent's headers,
body, Raw Source, Save Message or drag. Its size is unknown and its own diagnostic
is visible; explicit attachment extraction fails without writing a substitute.
Legacy CR-only MIME boundaries are supported for byte-exact selected exports.
Valid legacy uuencode attachments retain decoded-byte export. An ambiguous Unix
envelope inside unterminated MIME headers is reported as unavailable, never
silently omitted from the exported payload.
Attachment descriptions must reuse raw boundary traversal within a message,
avoiding repeated scans of preceding siblings. A synthetic 2 MiB/2,000-attachment
selection regression exercises responsive metadata and exact first/last exports.
When full MIME parsing fails, verified headers and Raw Source remain available,
along with original-message save and drag. Raw Source rendering must not recurse
through MIME merely to display the original bytes.
Attachment-search status describes available extracted text without claiming that
only `.txt` filenames are supported or that every binary format is searchable.
Decoded reader traversal applies the shared default MIME limits independently of
processing overrides: depth, node/child counts and cumulative decoded bytes are
bounded. Locator headers are limited to 1 MiB. Exhaustion falls back to verified
headers and Raw Source without exposing partial part IDs; Save Message retains
the complete original. Raw boundary caches must share byte spans, not retain one
whole subtree copy per depth.

Canonical bytes that begin with a source envelope line (`From ` or mboxo-quoted
`>From `, kept by older ingests) must still display their headers, body parts
and attachments; the reader skips only that first line for parsing. Raw Source,
Save Message, drag and hashes keep the exact stored bytes, and no archive
database is rewritten to achieve this.

**View Message Metadata** is reachable from the message toolbar's (i) button
and from a control-click (context) menu on a result row or on the message pane.
It opens a read-only report grouped as Message, Recipients, Hashes and storage,
each Source observation, Duplicates (exact duplicate copies and catalog messages
sharing semantic content or Message-ID), Metadata defects, MIME structure and
attachments (count and decoded sizes), and Extraction (ingest runs and their
times, search-index state, and per-message processor invocations when a
processing database exists). Producing the report never writes to any archive
database. Validate with `tests/test_message_metadata.py` and
`e2e_tests/test_message_metadata_ui.py`.

Standalone message windows receive the application menu at creation and remain
in the shared native window snapshot and Window menu. Native Close remains
available when a standalone viewer is focused, including on macOS. Native
acceptance checks actual File/Window/Help headings and Close enabled state.

## Status ordering and cleanup deadlines

Slow status replies must not overlap and regress About, Activity, document options
or Windows Preferences. A refresh after an import/update command must read state
after any older request finishes.
HTML message layout follows actual animation frames, document/font/load events
and current-message identity; elapsed layout time alone does not establish readiness.
Expired shutdown joins are failures. Ordinary Quit still exits successfully when
its tracked work finishes; forced deadline expiry exits nonzero and retains the
existing recovery/checkpoint contract, rather than claiming completed cleanup.
Native JavaScript replies must settle on completion, execution error, window Close
or a failure deadline. A closed webview must not leave its caller blocked forever;
synchronous native evaluations must not wait on their own UI thread.
Python-to-page API replies must not wait synchronously for a redundant native
acknowledgement. Activity status and Suspend/Resume requests have a 15-second
reply deadline. A missing reply reports an unconfirmed outcome, releases refresh
ownership and permits a fresh status read; it must not replay a command, classify
the import as failed, or enable password editing while login validation is pending.
On macOS and Windows, wake and network configuration changes refresh Activity without a focus
change. A successful status refresh clears its own earlier error and preserves
command errors.
On macOS and Windows, an IMAP connection blocked by network availability or captive portal sign-in
shows a waiting status while it retests every 150 seconds. Suspend remains available.
Collection-only completion, including a drag export for an unselected row, must
notify state observers even when it changes no visible DOM.
Large search batches must append without depending on JavaScript's function
argument limit. Suggestion/preview wait expiry returns a typed error with current
pending state; it is not a successful polling tick, and explicit retries may read
later actual completion.

## IMAP run coverage

Concurrent acquisition and saved-content work shall show separate worker groups,
their actual operations and an explicit overlap explanation. Saved-work events must
not erase source activity or change unknown-size acquisition ETA into finalizing.
Do not show live overlap for a stale run. Coalesce saved-backlog queries during
source activity while sampling the exact remaining count at shutdown.

Unknown-byte source inventory reports ETA unavailable while partitions remain;
finishing known byte input may still report finalizing before its checkpoint.
Activity shows run-specific message count, earliest/latest IMAP INTERNALDATE values
in UTC and year counts before the workers table. The Year and Messages columns
size to their contents. The range uses source IMAP INTERNALDATE, not header dates or download times.
Separate acquisition counters exclude attached-message extraction and saved processing.
Count complete IMAP bodies when received, including bodies awaiting scanning or
publication. Historical missing counts or dates show unavailable; no dated messages shows an explicit
empty state. `make test-imap-progress` validates the estimator and actual browser.
