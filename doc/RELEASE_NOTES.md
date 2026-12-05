<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Release notes

Entries describe their recorded revisions. For current behavior use the
[user manual](https://simsong.github.io/email-collection-toolkit/manual/) and [CLI reference](CLI_REFERENCE.md). Retired
Rust delivery plans and historical package checks are not current acceptance.

## 1.0.0a124 — Windows rename filename safety

- Terminate native rename filenames with a complete UTF-16 NUL character while
  keeping the native byte count limited to the filename itself.
- Cover reserved characters and Unicode in the shared-reader regressions, and
  gate Windows payload assembly on native storage checks in the shared workflow.
- Launch cancellation fixtures directly and observe/clean up their owned process
  references, without looking up a reaped process's PID again.
- Synchronize rebuild, crash-recovery, interrupt, process-exit, terminal and browser-save
  tests with real notifications and bounded waits instead of periodic sleeps.
- Allow 30 seconds for the IMAP concurrency checkpoint that includes ClamAV startup.
- Make dragging diagnostics on macOS and Windows opt-in with `TEST_DRAGGING=1`
  for bug reports; normal CI/release builds record skipped gesture coverage.
- Correct the Windows native acceptance check for the Help menu's "Default Lists…"
  command (renamed in 1.0.0a104), and report the available commands when one is missing.
- Scale test failure deadlines by `MAILARCHIVER_TEST_DEADLINE_SCALE` (default 3 on
  Windows), including Playwright assertions; waits stay event-driven.
- Run every Windows test step after a successful payload build so one CI run reports
  all Windows failures, and build/test the Windows payload for `[full-ci]` commits.

## 1.0.0a123 — Windows publication with open readers

- Repair native Windows file replacement while compatible readers still hold
  the previous file open. Archive metadata and the standalone integrity writer
  share the same helper, with native flushes before and after the atomic rename.
- Extend native publication regressions to both writers and Unicode paths,
  retaining the check that a reader denying delete sharing preserves both files.
- Preserve native legacy replacement when a volume lacks POSIX rename support;
  close the acquired handles before fallback and retain other native errors.
- Align the host-down interruption regression with the existing **Continue**
  action; retain its transport classification and paused-outcome assertions.

## 1.0.0a122 — Windows release validation

- Keep the POSIX-only full-flush call behind an explicit Windows platform guard,
  fixing the Windows installer candidate's type-check failure without changing
  archive durability behavior.
- Add `make test-storage-durability` for the existing flush/fallback tests and
  native plus Windows-targeted type checks.

## 1.0.0a121 — mailing lists

- New mailing lists: **ect-announce** (moderated, low-traffic: releases and changes
  that need a rebuild) and **ect-discuss** (user discussion). Signup links are on the
  website home page, the Community page and the README.
- **Help > Join the Announcements List** opens the ect-announce signup page, and a
  one-time What's New banner points users to it.

## 1.0.0a120 — What's New

- **Help > What's New** lists notable changes in each release, newest first.
- Important changes appear once as a banner at the top of the search window.
  **Don't Show Again** dismisses them for good; **Close** hides them until the
  next launch. New installations and new archives start with nothing to catch up on.
- Changes that affect an existing archive, such as one that needs **Rebuild
  Databases…**, can be announced per archive; the archive's `config.yaml` records
  which ones it has dismissed in `seen_notices`. None exist yet.

## 1.0.0a119 — review fixes

- The processor harness command is `ect processor … rebuild`; `reprocess` is still
  accepted.
- The Windows native acceptance probe expects the current **Import Mail…** label.
- The research environment's lockfile follows the package version again; `make lock`
  refreshes both lockfiles and a test fails if they drift.

## 1.0.0a118 — clearer rebuild progress by year

- In the Activity window's **Progress by year** table, the year a rebuild is
  working on is shown in bold with dots that cycle (".", "..", "...") instead of
  the confusing "(now)" label.

## 1.0.0a117 — Search and Sources tabs, Rescan Imports

- The search window has **Search** and **Sources** tabs. **Sources** lists every
  directory or file you have imported and every IMAP account, each with a
  checkbox. IMAP accounts have **Config…** to change the server, port, security,
  username or password.
- The import button reads **Continue Importing…** while an import is unfinished
  and **Rescan Imports…** otherwise. Rescan imports every checked source again:
  files whose size and modification time have not changed since their last import
  are skipped without being reread, changed files are reread, mail servers are
  checked for new messages, and duplicates are recognized as always.
- Imports now remember their directories and files in `config.yaml`
  (`local_sources`, config version 4); directories from earlier imports are found
  in the Activity history.
- Buttons that open a window end in "…": **Names and addresses…**,
  **Institutions…**.

## 1.0.0a115 — menus follow the open window

- With no archive window open, File and Window commands that need one are
  disabled: Import Mail…, Export Selected Messages…, Document Options…, Rebuild
  Databases…, Revalidate Archive, Close, Activity… and New Search Window. New,
  Open…, Open Recent and Help stay available. Export Selected Messages… and New
  Search Window also need a search window in front. Before, macOS menu
  auto-enabling left every command enabled.

## 1.0.0a113 — Cancel a rebuild; warn before quitting one

- While a rebuild is running, the Activity window's stop button reads **Cancel**
  instead of **Suspend**, since a rebuild cannot resume part-way. Imports still
  show **Suspend**.
- Quitting during a rebuild now asks first: **Abort rebuild and quit?** explains
  that the rebuild is aborted and the current databases are kept. **Keep
  Rebuilding** leaves it running.

## 1.0.0a112 — rebuild detail in Activity

- A running **Rebuild databases** shows the mailbox it is on (mailboxes are
  rebuilt in year order), names learned so far, messages rebuilt per year, and
  each worker's last mailbox, messages and data read. These refresh about every
  10 seconds; the progress bar still updates every second.

## 1.0.0a111 — Activity window: Suspend and Continue only

- The Activity window no longer has **Import Directory…**; start imports with
  **File → Import Mail…**. Its only buttons are **Suspend**, enabled while an
  import or a rebuild is running, and **Continue**, enabled when the latest
  activity was suspended, interrupted or failed. "Resume" is now "Continue".
- **Suspend** stops a running rebuild and keeps the current databases.
  **Continue** starts an interrupted rebuild again from the beginning, since a
  rebuild only replaces the databases when it finishes.

## 1.0.0a110 — "Rebuild" everywhere

- **File → Reprocess Saved Mail…** is now **File → Rebuild Databases…**, and
  `ect reprocess` is now `ect rebuild`. The Activity window, the status bar,
  progress lines and messages all say "rebuild". `ect process --rebuild` replaces
  `--reprocess`, which still works. Activity entries from earlier versions still
  display.

## 1.0.0a109 — quiet Ctrl-C during reprocessing

- Pressing Ctrl-C in the terminal while Reprocess Saved Mail runs no longer
  prints a traceback from every worker process. Workers ignore it; the
  application stops the run itself, keeps the current databases, and exits
  cleanly.

## 1.0.0a108 — quicker start for Reprocess Saved Mail

- Reprocessing no longer rereads every mailbox file just to count its messages
  before it starts. A mailbox untouched since the last checkpoint, with the size
  and message count that checkpoint recorded, is taken as unchanged; only other
  mailboxes are counted. **File → Revalidate Archive** remains the full recheck.
  The step is now labelled "Checking mailboxes for changes".

## 1.0.0a107 — reprocessing in the Activity window

- **Reprocess Saved Mail** now appears in the Activity window as its own run,
  "Reprocess saved mail", with its current step, percent, bytes done of the
  total, time remaining, messages reprocessed and elapsed time. Finished,
  stopped and failed runs stay in the history like imports do.
- After a reprocess, the bar at the bottom of the search window reports
  "Last reprocess completed" instead of describing it as an import.
- Reprocessing now uses all its workers. Parsing ran in threads that shared one
  CPU core; it now runs in separate worker processes. On a 20,000-message sample
  of a real archive it went from about one core to roughly 39 MB/s with 16
  workers.
- Working copies of excluded autosave drafts are deleted once they are no longer
  needed. Before, they were never removed and accumulated in the archive's
  `objects/` folder; the next import or processing run clears existing ones.
- The repository pins Python 3.12 (`.python-version`), the version CI and
  releases use.

## 1.0.0a106 — faster CI

- Ordinary pushes now run a quick test tier (`make check-quick-tests`) that
  leaves out tests marked `slow`; the full suite runs for commits containing
  `[full-ci]` or `[release-ci]` and for a manual full workflow run.
- Ordinary CI reuses a cached ClamAV/OpenSSL build; release workflows still
  build it from source.

## 1.0.0a105 — one Reprocess Saved Mail command

- **File → Reprocess Saved Mail…** and the new `ect reprocess` replace both the
  old Reprocess Saved Mail and Rebuild Search Index / `ect rebuild-index`. It
  re-reads every saved message and rebuilds its catalog details (Message-ID,
  sender, recipients, subject, date) and the search index, then re-runs
  processors when the archive has a processing database
  (`ect reprocess --skip-processors` omits that step).
- The new catalog and search index are built as `*.sqlite3.new.*` files while
  search keeps using the current ones. When both are complete the current files
  become `archive.sqlite3.old` and `search.sqlite3.old` and the new ones take
  their place. Stopping early deletes the new files and changes nothing.
- Where each message came from, duplicate sightings, import runs and antivirus
  results are kept; so are dates that came from the import's context because
  the message itself has none.
- Messages stored with a leading `>From ` line get their real Message-ID,
  date, recipients and previews.
- Progress is shown in bytes in the window's status bar and in the terminal.

## 1.0.0a104 — File menu and Preferences tidy-up

- The File menu is grouped with dividers: New, Open…, Open Recent; then
  **Import Mail…** (was Import…), Export Selected Messages…, Document Options…;
  then Reprocess Saved Mail…, Rebuild Search Index, Revalidate Archive; then Close.
- **Customizable Default Lists…** is now **Default Lists…**, an application
  setting next to **Preferences…** (application menu on macOS, Help menu on
  Windows).
- The macOS Preferences window is about half as tall: labels on the left,
  controls on the right, and short notes in small type under each control.

## 1.0.0a103 — Rebuild Search Index

- **File → Rebuild Search Index** rebuilds the search index from the archive's
  mailbox files without reimporting. Progress appears in the search window's
  bottom status line as percent, bytes done of the total, and time remaining.
  Search keeps using the old index until the new one is complete; quitting
  stops the rebuild and keeps the old index.
- The command-line `ect refresh-index` is renamed `ect rebuild-index`. Its
  progress is now measured in bytes rather than messages, so large and small
  messages count for what they cost.
- Rebuilding now indexes messages whose stored copy begins with a `>From `
  envelope line from their real headers and body, which fixes their previews
  and searchable text.

## 1.0.0a102 — readable enveloped messages, View Message Metadata

- Messages whose stored copy begins with a `>From ` envelope line (about
  15,000 older Eudora-era messages in a typical archive) now show their
  headers, plain-text and HTML bodies, and attachments. They used to show the
  whole raw message, MIME boundaries and all, as "Plain Text — part 0". The
  archive is not changed; Raw Source and Save Message still show the exact
  stored bytes.
- New **View Message Metadata** report, from the ⓘ button above a message or
  by control-clicking a message in the results or the message pane. It shows
  the message's catalog identity, hashes, every source it was found in,
  duplicates, metadata defects, MIME structure with attachment count and
  sizes, and which ingest runs and processors extracted it and when.

## 1.0.0a101 — faster checkpoints, Revalidate Archive, MBOX export

- Finishing an import, or recovering one that was interrupted, now rechecks
  only the MBOX files modified since the last checkpoint. It used to reread
  every message in the archive each time, which took a long time on a large
  archive.
- **File → Revalidate Archive** rereads every message and file on request and
  opens an HTML report in the browser. The report lists every file in the
  archive with its message count, how many validate, and how many are
  redacted (none until redaction exists).
- **File → Export Selected Messages…** saves the selection as an MBOX file
  (default) or a ZIP of `.eml` files.
- Dragging several messages out of a search window now produces one MBOX file
  by default. **Preferences** can switch it back to a ZIP of `.eml` files.

## 1.0.0a100 — Activity window

- Clicking the activity bar at the bottom of a search window opens the
  Activity window again. When it was already open, the window waited for its
  page to answer before coming forward, and could stay hidden.
- Window → Ingests is now **Window → Activity…**, and the window is titled
  Activity.
- Suspend Import takes effect right away. Suspending used to wait for a
  checksum refresh of the whole archive, which rereads every message and takes
  a long time on a large archive. Checksums are now refreshed by Continue
  Import or the next import that finishes, and `verify_mail_archive.py` reports
  them as out of date until then.
- In the Activity window, runs in progress are separated from finished runs
  by a thin rule and a **Past Activity** label.

## 1.0.0a99 — reopening an open archive brings it to the front

- File → Open, Open Recent, and opening an archive from Finder now bring the
  archive's existing window to the front when it is already open, instead of
  opening a second copy. Window → New Search Window still opens another view.

## 1.0.0a98 — fast single-word search on legacy indexes

- The scan of the full-text vocabulary for words whose spelling changes under
  folding is stored in the user cache folder, keyed by the index, and warmed
  in the background when a desktop window opens an archive. It used to run in
  every process and took 11–30 s on large archives.
- Words split by combining accents are matched with adjacent fragment pairs
  instead of single-token prefixes, which leaves far fewer candidates to check.
- Frequent words page through the date index instead of sorting every hit.
- Add `make benchmark-search`, an end-to-end, read-only search benchmark.

## 1.0.0a97 — fewer ingest commits, full macOS durability

- Combine the batched ingest commits, macOS durability and end-to-end benchmark
  work (formerly #226) with the IMAP recovery and concurrent processing of
  1.0.0a75–a96. While saved-message processing runs concurrently, each newly
  ingested message still commits its catalog rows before its processing commit.
- Ingest makes about 3 commits per message instead of about 9. Catalog rows
  that processors write share one commit, and per-source checkpoints are
  committed along with message commits (within one second if sources stall).
  After a crash, the affected sources are rescanned, and their messages are
  recognized as already archived.
- On macOS, every point the archive relies on for crash recovery now uses
  `F_FULLFSYNC`. Plain `fsync` there does not make the drive flush its cache,
  so a sleep, unplug or power loss could lose writes that the archive treated
  as saved. SQLite connections use `fullfsync` too. Expect imports on macOS to
  be slower than before, especially on USB drives. Fewer commits offset part
  of the cost.
- `make benchmark-import` now checks the result end to end. It checks every
  generated message's bytes, MBOX pointer, Subject, sender, recipients, date,
  Message-ID and attachments, and that unique tokens and sampled words are
  searchable. The corpus (version 2) adds two real documents each of .txt,
  .pdf, .docx, .doc, .xls, .xlsx, .ppt, .pptx and .jpeg, each with a unique
  search identifier. Identifiers in types without a text extractor yet are
  reported as gaps rather than failures. The crash-recovery tests run the same
  check. The check holds only digests and metadata in memory, never the corpus
  itself.

## 1.0.0a96 — integrate import speedups with IMAP recovery

- Combine the faster import and processing work of 1.0.0a73–a74 with the IMAP
  recovery, desktop lifecycle and concurrent processing work of 1.0.0a75–a95.
  Concurrent saved-message processing keeps batched commits and working-copy
  reuse; each newly ingested message is still committed before acquisition continues.
- Use the 1.0.0a74 ClamAV teardown, which wakes the startup reader when the
  worker exits, in place of a separate cancellation pipe.
- Renumber the IMAP recovery entries below by two to follow 1.0.0a74.

## 1.0.0a95 — share desktop power and network recovery

- Route Windows and macOS sleep, wake and network events through common handlers.
  Native adapters supply only OS subscriptions, path queries and cleanup.
- Keep Windows imports waiting through outages and captive portal sign-in with
  the same 150-second retries and immediate event-triggered retests as macOS.
  Explicit Suspend and Quit remain authoritative.

## 1.0.0a94 — wait for IMAP connectivity and captive portal sign-in

- Keep active macOS imports waiting through DNS failures and blocked connections.
  Retest every 150 seconds and resume the existing UID plan when connectivity returns.
- Show a network sign-in hint. Wake, network changes, Suspend and Quit can interrupt
  the reconnect wait.

## 1.0.0a93 — recover after macOS sleep and network changes

- Refresh Ingests after wake or a network configuration change. Clear recovered
  status errors after a successful read.
- Replace IMAP sessions that span sleep and wake pending reconnects when the
  network configuration changes. Keep explicit Suspend and Resume controls.
- Wake the ClamAV startup reply reader when startup is cancelled.

## 1.0.0a92 — open IMAP credential recovery from the error

- Add **Update IMAP Credentials** alongside **Collapse messages** and
  **Dismiss messages** in the IMAP authentication error popup.
- Open the Ingests password dialog with the rejected account selected.

## 1.0.0a91 — accept complete IMAP literals with inaccurate size metadata

- Continue importing when RFC822.SIZE disagrees with a complete BODY[] literal.
  Log the discrepancy and verify the literal's UID and declared byte count.

## 1.0.0a90 — diagnose IMAP body-size failures

- Report the failing UID, RFC822.SIZE, declared literal length and received byte
  count in ingest failures when RFC822.SIZE is missing or disagrees with the
  received byte count.

## 1.0.0a89 — compact Ingests history and year coverage

- Show the producing version in parentheses after the run timestamp.
- Size the Year and Messages columns to their contents.

## 1.0.0a88 — count completed IMAP transfers before scanning

- Include received IMAP bodies in the run's download coverage even when scanning
  or archiving is still pending. Show the source count as unavailable for older
  IMAP runs without recorded download coverage.

## 1.0.0a87 — separate source counts from saved attachment processing

- Count promoted attached emails as archival work. Source message totals and
  dates describe the messages acquired from the selected sources in this run.

## 1.0.0a86 — preserve damaged working objects and correct mixed-source status

- Retain corrupt working files for diagnosis, including after a failed import.
- Refresh the saved-message count at the last source checkpoint and show ETA
  unavailable while a source of unknown size remains unfinished.

## 1.0.0a85 — reuse active inputs and coalesce saved-work status queries

- Verify and reuse a duplicate's existing input file while another worker reads it.
- Coalesce backlog counts during combined work, retain the exact final count, and
  suppress live overlap messages for stale runs.

## 1.0.0a84 — preserve recovery and stop boundaries during overlap

- Complete previously filed ingest roots, keep duplicate metadata jobs in the
  shared scheduler, and stop new downloads immediately on an explicit processor stop.
- Retain returned processor results through cancellation and show overlap only
  while both groups have active work.

## 1.0.0a83 — overlap downloads and saved-message processing

- Download new mail while processing saved messages through separate worker groups.
  Canonical writes still have one owner, and suspension retains resumable checkpoints.
  Unpublished ingest recovery and explicit deferred/limited processing keep their safeguards.

## 1.0.0a82 — deliver GUI replies without redundant native waits

- Deliver API replies asynchronously to Cocoa/WebView2 instead of waiting for a
  second native acknowledgement. Ingests reports a lost status/control reply
  without repeating Suspend/Resume or marking the import failed.

## 1.0.0a81 — bind scratch evidence to its import

- Require fresh status evidence returned by the current import worker. A missing
  status write cannot reuse a previous successful run in the evaluation summary.

## 1.0.0a80 — require acquisition progress in scratch evaluation

- Report metadata-only completion as an unsuccessful download evaluation.
- Verify recovery after a successful body without fetching that body twice.

## 1.0.0a79 — safe transport recovery

- Reconnect interrupted IMAP sessions with bounded, cancellable backoff and
  epoch validation. Retain delivered UID state and pause safely if recovery fails.
- Count actual downloaded source messages separately from extracted attachments
  and saved processing, using IMAP INTERNALDATE for date/year coverage.
- Contain scratch workers on owner death and bound integrity verification.

## 1.0.0a78 — IMAP run coverage

- Show run-specific message dates and yearly counts. Unknown-size downloads
  report ETA unavailable instead of claiming finalization. Keep narrow worker
  tables scrollable within their section.

## 1.0.0a77 — accurate search progress

- Leave the cleared results pane blank while the status line says **Searching…**.
  Remove the premature **No messages.** placeholder; completed empty searches
  still report **0 messages** in the status line.

## 1.0.0a76 — stable worker columns

- Keep Thread, Operation, Download / import progress and Processing tasks finished
  at fixed widths while worker activity changes. Current task / source uses the
  remaining width and expands with the window; long source names wrap.

## 1.0.0a75 — record the version behind each import result

- Save the producer's launch application version with every ingest snapshot and
  display it in the history entry and run details, including failures.
- Keep saved versions stable after an application update. Older history without
  recorded version evidence displays **Version unavailable** and remains unchanged.

## 1.0.0a74 — faster body and attachment processing

- Body/attachment processing commits once per batch of up to 64 messages (or
  one second) instead of once per job. Search rows always commit before the
  processing commit that marks their job done, so a crash only repeats work.
- Run a message's remaining parts right after its previous part, so its working
  copy is reused instead of being deleted and restored from MBOX between jobs.
- Compile each processor once per source text, reuse empty processor
  workspaces, and avoid a slow pydantic default on two hot models.
- Sync the `objects/` directory once per commit instead of once per stored
  object; every object is still durable before any commit refers to it.
- Fix intermittent "disk I/O error" during `ect-imap` on macOS. Its progress
  watcher opened and closed the catalog database file, which on macOS silently
  drops the importer's own SQLite locks. It now watches the archive directory,
  and file watches refuse SQLite files outright.
- A batch of finished messages is committed within about a second even when
  downloads stall or one processor runs long, instead of waiting for the next
  message or job to finish.
- If the `objects/` directory sync or the search commit fails, the processing
  batch is rolled back, so no job is recorded as done without its stored
  objects and search rows. A failed directory sync is retried before the next
  commit. Concurrent imports in the GUI sync only their own archive, so one
  archive's disk failure cannot block another.
- A processor that runs past its time limit is always recorded as a timeout,
  even when the time-limit signal surfaces inside library code as a different
  error.

## 1.0.0a73 — faster imports

- Progress refreshes no longer recount the whole processing job table and fsync
  the status file once per message. Those costs grew with archive size, which
  made imports quadratic. Phase changes and final states still render at once.
- Processor checkpoints for one message, or one processing job, share a single
  SQLite commit instead of committing several times per processor. A SIGKILL
  during ingest or processing, followed by a restart, gives the same archive as
  an uninterrupted import.
- Write each message's working copy once instead of staging and copying it,
  skip re-copying processor outputs that are already stored, and stop
  re-parsing unchanged YAML configuration for every processor call.
- `make benchmark-import` times a deterministic 50 MB synthetic corpus and
  records the result in `benchmarks/import/results.jsonl`.
- Ctrl-C is acknowledged at once on macOS even when the signal lands on a worker
  thread; previously the main thread could sleep until that worker finished.


## 1.0.0a72 — dependency security updates

- Update the PST downloader's ZIP reader to the patched 9.x line and reject
  contradictory ZIP headers before publishing extracted PSTs.
- Raise security floors for Pylint and setuptools; refresh the application,
  converter and research locks, including both Brotli implementations.
- `make security-lock` refreshes the affected packages across all environments.
  Default-branch Dependabot alerts require the fixes to reach `main` before clearing.

## 1.0.0a71 — actionable configuration warnings

- Catch expected configuration problems and show the affected setting and repair
  action without validator dumps, raw configuration values or tracebacks.
- Keep Ingests history readable with a visible warning, logged once per condition.
- Preserve a clean stop for imports with invalid settings; missing/empty supported
  configuration still uses defaults.
- Validate effective built-in plugin settings before processing and identify the
  installation or archive file supplying an invalid value.

## 1.0.0a70 — IMAP review and recovery fixes

- Prevent Escape from dismissing password validation while a vault update is pending.
- Print changed connection-backoff reasons and delays in public IMAP CLI paths.
- Integrate native console notifications into discovery backoff, retaining worker
  cancellation and checkpointed Ctrl-C handling. Native Windows acceptance remains separate.
- Keep Ingests history readable when source account configuration is invalid.

## 1.0.0a69 — preserve CLI authentication reasons

- Retain full sanitized server authentication reasons and replacement guidance in
  both public import entry points, including accounts with long usernames.
- Recognize temporary refusals before redaction/truncation, including passwords
  that match words or response codes in the server’s explanation.
- Treat malformed NO/BAD greetings as protocol failures even when they mention
  connection limits; valid server refusals continue to back off.

## 1.0.0a68 — separate IMAP connection preference

- Default to 8 IMAP connections per account, with an independent 1–15 setting in
  macOS and Windows Preferences. Processing workers retain their separate setting.
- Apply saved connection changes when starting or continuing an import, including
  CLI imports; temporary connection refusals continue to back off automatically.

## 1.0.0a67 — IMAP authentication diagnostics and connection backoff

- Add credential-only validation and interactive test-before-save password replacement.
- Show sanitized server login reasons and retry temporary capacity/rate refusals
  with cancellable exponential backoff, retaining import progress.
- Cap account IMAP sessions at 15 while preserving the full processing worker pool.
- Offer **Update IMAP Password…** in Ingests without starting an import.
- Redact credentials from BAD and malformed setup replies, retaining protocol
  failures as failures. Retry capacity refusals during CAPABILITY/ENABLE setup.
- Preserve STARTTLS refusal reasons and structured BYE evidence during client
  construction so these capacity refusals also back off without ending imports.


## 1.0.0a63 — unified CLI and organized documentation

- Install `ect`, `ect-create`, `ect-import` and `ect-search`; remove the former
  console-script names. Both command forms reuse the existing application engines.
- Create an empty archive with optional owner rules, then import local files or
  read-only IMAP sources. Antivirus scanning is enabled by default.
- Make developer targets invoke the ECT commands. Keep user examples independent
  of Make, with build, signing and diagnostic recipes in a separate developer guide.
- Reorganize the documentation index and subsystem overviews, correct stale Gmail
  and source-configuration guidance, consolidate duplicate forwarding documents,
  and separate historical machine-specific measurements from current instructions.

## 1.0.0a62 — clarify alpha testing and archive verification

- Label local archive checkpoint work **Verifying archived messages and saving
  checksums** instead of “publishing archive integrity.”
- Clarify in the README and website that alpha testing is welcome, source mail
  remains unchanged, and the archive file format is stable. Usability and
  performance work still prevent production readiness.

## 1.0.0a61 — enforce event-wait failure boundaries

- Enforce filesystem predicate deadlines even while file notifications remain ready.
- Enforce suggestion/preview wait deadlines even during unrelated result activity.
- Explicitly acknowledge test-owned attachment confirmation, clipboard and link
  callback state; quiet pages no longer need unrelated DOM activity to wake acceptance.

## 1.0.0a60 — review follow-up for completion boundaries

- Keep PST progress diagnostics batched by work count, with a bounded private
  activity counter so slow work remains observable without a scheduling timer.
- Reap PST/OST children even if native event subscription cannot initialize;
  use scalable descriptor waits on Linux.
- Avoid JavaScript argument limits when appending large search results.
- Return explicit, retryable result-wait errors through typed GUI responses.
- Acknowledge complete updater results and verify expected probe failures;
  make the retained-find acceptance barrier explicit and bounded.
- Wake silent PST/OST children on import cancellation, surface suggestion wait
  errors immediately, publish Close warnings without unrelated activity, retire
  released-document watches, and keep About disk failures from refreshing themselves.

## 1.0.0a59 — event-driven coordination

- Replace first-party scheduling timers with work, filesystem, future, native-window
  and DOM notifications. Keep only explicit failure deadlines.
- Search typing starts immediately; notices remain expanded until manually collapsed
  or dismissed. Automatic updater checks run when the installed application opens.
- Preserve live import status during blocked work without periodic heartbeats.
  Use explicit cancellation wakeups for scanner startup and cooperative processors.
- Bound native JavaScript replies by completion, Close or a failure deadline;
  acknowledge standalone IMAP interruption before waiting for download cleanup.
- Windows metadata readers permit atomic replacement while open; external sharing
  denial fails explicitly and preserves files instead of waiting and retrying.
- ABBYY's research helper rejects an asynchronous command reply without completion
  evidence; it no longer polls the external application's busy flag.
- See [timing audit](TIMING_AUDIT.md) for measured validation and platform limits.

## 1.0.0a58 — explicit timing and completion

- Keep slow About, Ingests and options status reads ordered, including fresh reads
  after import commands. Use actual focus and paint events for search/viewer updates.
- Report incomplete worker cleanup and forced Quit deadlines as failures while
  retaining existing recovery state. Preserve original errors when diagnostics fail.
- Replace test/acceptance sleep assumptions with barriers, completed operations,
  native events and acknowledged stack samples. Record sampler timing and failures.
- Document the [timing audit](TIMING_AUDIT.md), intentional scheduling and remaining
  platform acceptance limits.

## 1.0.0a57 — repeated import warnings

- Display a newly issued warning even when its text matches a dismissed notice,
  including retrying an import against the same busy archive. Repeated delivery
  of the same notice remains deduplicated by its ID, even when timestamps match.

## 1.0.0a56 — nonfatal extra-file warnings

- Report extra non-mail files, such as editor backups, as warnings and continue
  importing. Leave the files untouched and retain failures for damaged or missing
  archived mail. Standalone email verification reports the same distinction.
- Show warnings in yellow and add **Dismiss messages**; later status refreshes
  do not reopen dismissed messages.

## 1.0.0a55 — import notice ownership

- Keep import warnings and errors in the search window owning the operation.
  Closing that window transfers subsequent notices with the active import;
  unrelated windows no longer receive or replay its error banner.

## 1.0.0a54 — toolkit audit repairs

- Treat direct and imaplib-wrapped host-down socket errors as resumable IMAP pauses
  on platforms that expose `EHOSTDOWN`.
- Retain mail with malformed address metadata, unusual charset labels, overflowed
  dates or deeply nested MIME. Historical metadata failures no longer starve new
  mail, including deferred content runs; explicit processor stops remain effective.
- Preserve attached EML and multipart payload bytes; keep attachment subtrees out of
  parent bodies, recognize digest children, and retain stable decoded-child IDs.
  Describe many attachments with one boundary traversal. Use portable, distinct
  attachment export paths, recheck shortened basenames for Windows restrictions,
  and discard stale UI replies.
- Authenticate each standalone message window with its own loopback bootstrap,
  so private webviews can open messages without inheriting the parent's cookies.
- Bound decoded reader work and share raw byte spans; keep original-message access
  on resource exhaustion and preserve the previous index if a rebuild cannot finish.
- Reject overlapping local input/output paths and evidence-file aliases; initialize
  SQLite schemas atomically with foreign keys enabled; bound legacy MBOX candidate memory.
- Honor pinned public-inbox commits and MBOX dialects; repair small/empty audit reports
  and AWS worker startup; tighten release-version, native dependency and Sparkle cache checks.
- Repair Windows process/cancellation/Quit regressions and retain real cross-platform
  acceptance gates. These changes require new native Windows and signed package validation.

## Windows desktop parity

Native reader acceptance collects scalar JavaScript results through the same
Promise callback as asynchronous checks, fixing a false standalone-window timeout.
Synchronous JavaScript errors and rejected Promises retain explicit failure diagnostics.
Research memory reporting supports Windows and normalizes Linux RSS to bytes.
Research archive fixtures preserve original line endings on Windows.

Close the rebuilt search database before replacing the live index on Windows,
and keep macOS Full Disk Access instructions out of Windows file-error guidance.

Windows CI separates stage durations and retains opt-in phase, thread-profile,
CPU/I/O and stack evidence for the slow synthetic writer and OST tests.

Keep genuine PST and ambiguous-origin timeout failures visible in mixed-source
runs; only confirmed legacy IMAP transport tracebacks receive quiet timeout
presentation. Windows regression fixtures use focused stop/restart workloads and
separate bounded relocated Outlook attempts with phase diagnostics.

Windows now bundles the same read-only PST/OST import helpers, supports native
EML/ZIP drag-out to Explorer, and shows the launch version at the right of the
native menu bar and in the window caption. File > Show Archive in Explorer opens
the active archive folder. The shared timeout/Resume presentation and prior
worker, progress, Preferences and window-lifecycle fixes apply to both desktops.
Windows acceptance now exercises those shared regressions, native OLE transfer,
and relocated Outlook import with source integrity and retry checks. Package
builds alone do not establish installed behavior; see the
[Windows checklist](RELEASING.md#windows-installer-checklist) for remaining acceptance gates.

## Quiet timeout status and visible screenshot version

Show timeouts as a short **Timeout** status with a yellow circle and horizontal
dash, without a traceback or red failure panel. This also applies to earlier
saved IMAP timeout entries; their original diagnostics remain on disk. Real
failures retain their diagnostic display. macOS title bars show the launch
version in parentheses at the top right for screenshot identification.

## Pause interrupted IMAP downloads

IMAP timeouts and dropped connections now pause downloads with saved progress
instead of reporting import failure. Ingests shows **paused** and a **Resume**
button that reconnects without downloading committed messages again, including
after reopening the archive. Authentication and TLS verification errors remain
failures. Terminal downloads report the pause and exit 75; rerun to continue.
Advance the alpha for local validation.

## User-focused README and signed Windows download guidance

Rewrite the README around desktop installation, supported sources, archive care,
versioning, and program/antivirus updates. Move source setup, packaging, and test
details to `FOR_DEVELOPERS.md`, retaining current platform and extraction limits.
Remove the website's obsolete Windows certificate-trust notice and separate
installation-guide links now that public installers are signed.

## Native macOS archive path menu

Saved archive Search and Ingest windows expose macOS's title-bar document icon
and ancestor-folder menu. Control-click, right-click or Command-click the title
to locate the archive in its folder hierarchy. Custom titles and message counts
are retained; Untitled and utility windows have no represented path.
Candidate packaging also retries interrupted Apple ticket-service connections
within a fixed limit while retaining all notarization and trust checks.

## Readable update notes

The update dialog displays **formatted release notes** instead of raw Markdown.

- Headings, lists, links and `code` use readable, wrapping HTML.
- Repository copyright comments and introductory boilerplate are omitted.
- Documentation links open the matching tagged source on GitHub.

## Explicit program and anti-virus update commands

Add Check for Anti-Virus Updates immediately below Check for Program Updates in
the macOS application menu and Windows Help menu. The anti-virus command opens
About and starts its existing verified definition updater. About uses the same
button label and feedback; program-update preferences use the clearer program label.
Advance the alpha for local testing.

## Packaged definition downloads on both installer platforms

Expose a headless explicit-directory definition downloader in both ECT entry
points. DMG and Windows MSIX builders stage ECT once and use that staged runtime
to download, verify signatures and pass clean/EICAR checks before including the
definitions and applying final signatures. Existing output and user updates remain
untouched; failure blocks packaging. Advance the alpha for installer validation.

## Reproducible macOS antivirus build

Build ClamAV 1.5.4 against explicitly selected OpenSSL 3.6.4 for macOS CI,
candidate validation and release packaging. Authenticate both source archives,
verify the linked runtime and preserve definition signature checks and scan tests.
Windows keeps its existing portable runtime. Advance the alpha for this CI-only
dependency fix; application behavior is unchanged.

## PST liveness, mailbox concurrency and search responsiveness

The follow-up alpha preserves network-source suspension boundaries: finish the
current message before fetching another, while local MBOX scans retain bounded
parallel read-ahead.

Keep active PST extractions running beyond the former total-time limit, report
progress and timestamp library errors. Raise the configurable PST spool default
to 16 GiB for multi-gigabyte recovered mail. Parallelize message scans within
a single mailbox while preserving source order and complete records from partial runs.
Keep malformed signature address groups/comments from aborting processing and
drain unrelated content work before reporting other retryable failures. Cancel
stale autocomplete queries and restore legacy subject-index performance
without rebuilding existing archives. Advance the alpha for the combined fixes.

## Consolidated Brotli dependency updates

Include Dependabot's brotli 1.2.1 and brotlicffi 1.2.1.0 lockfile updates in
the same branch as the Unicode-folder, report and phone-list fixes. Advance
the alpha for testing the combined dependency set. Exercise Brotli-compressed
7z extraction alongside the default codec, retaining byte and expansion-limit checks.

## Unicode folders, report destinations and phone lists

Negotiate IMAP UTF-8 folders before discovery and preserve exact folder names
when selecting them read-only; retain legacy modified UTF-7 support. Reject
colliding HTML/JSON owner-evaluation destinations before writing. Retain both
phone candidates in slash-separated signature lists without splitting area-code
slashes. Existing saved mail requires explicit reprocessing to update derived
phone observations. Advance the alpha for the next test run.

## Consolidated certificate-bundle update

Include the certifi trust-store update from the dependency PR in the consolidated
installer candidate, and advance the alpha for fresh platform release checks.

## Responsive Windows Preferences reopening

Restrict the Preferences JavaScript bridge to its four settings methods. Native
window state was being recursively inspected during packaged-app startup and
Preferences reopening, delaying or hanging bridge initialization. Preserve normal
Close/save behavior and advance the alpha for installer validation.

## Relocated Windows acceptance deadline

Use the same bounded native desktop deadline for source and relocated MSIX
acceptance, and retain relocated phase reports, logs and screenshots on failure.
The original 90-second relocated parent remained shorter than its import check.
Advance the alpha for the next installer candidate.

## Installer acceptance diagnostics

Retain Windows native acceptance phases, stack traces and failure reports in CI.
Allow its existing import and Preferences checks time to complete, and increase
the ordinary suite job budget while reporting slow tests. These diagnostics do
not replace a passing native or signed-installer check. Advance the alpha.

## Windows Preferences parity

Windows Preferences now saves valid changes automatically, retains active text
edits when closed, and reuses its existing window. Its update button follows
backend availability. Extend the native Windows acceptance gate to close and
reopen Preferences and verify current menu actions. Advance the development alpha.

## Standard macOS Preferences window

Replace the modal Preferences alert with a reusable native window and traffic-light
controls. Remove Done, save valid edits automatically and commit unfinished text
edits on Close. Retain validation, CLI worker overrides and update preferences;
explain why source launches cannot use in-app updates. Advance the development alpha.

## Closing a window during import

Clarify the last-window warning: use Quit to suspend import and exit the program,
including the ⌘ Q shortcut on macOS. Advance the development alpha.

## Worker preferences

Add half-CPU, all-CPU and custom worker choices to both Preferences panels. Default
to half the logical CPUs and reject values above twice that count. GUI and CLI
worker overrides take precedence without overwriting preferences; GUI overrides
grey out worker controls and display the launch value. Newly started/continued
processing and IMAP download partitions use the current limit. Active pools retain
their size until suspended and continued. Advance the development alpha.

## Import progress cards

Remove the Workers and Peak workers summary cards. The worker table continues
to show each worker's activity and finished processing tasks.

## Saved-mail progress wording

Rename the backlog card **Messages requiring processing**. Explain that an email
leaves the count only after all its body/attachment tasks finish, so finished
tasks can increase while the message count stays level. Retain the existing
distinct-message accounting and source/processing separation.

## Curator-controlled reprocessing

Remove Python source-file hashing and automatic reprocessing after code,
registry, policy or settings changes. Resume accepts old registry metadata and
retains completed checkpoints and existing search results. Add **File → Reprocess
Saved Mail…** with an explicit warning that replay may take a very long time.
Confirmed replay uses saved mail without downloading again, retaining canonical
bytes, curator edits and source-import settings. Advance the development alpha.

## Close search windows during import

Fix a Cocoa main-thread deadlock when closing an importing search window.
Transfer its active operation to a surviving search on the same archive without
restarting work or releasing the writer lease. The last search window refuses
Close promptly with a Suspend Import notice. Advance the development alpha.

## Saved messages remaining

Add a distinct archived-email backlog counter alongside finished processing tasks.
Include pending, running and failed work across message bodies and attachments,
without counting one email several times. Sample on the database owner once per
second and at completion; older history reports Unavailable. Keep the metric
outside processor fingerprinting so adding it does not restart completed work.
Advance the development alpha.

## Distinct source and processing progress

Fix worker task counters so each row reports its own completed work. Processing
saved mail shows task totals and tasks/second, including between jobs, instead of
zero source-message/file counters. Separate downloading/importing and processing
operations in the worker table, explain active processors and label IMAP work as
download partitions. Retain an explicit unavailable total for older snapshots.
Advance the development alpha for this fix.

## Live status during antivirus startup

Keep import heartbeats current throughout definition checks, refresh and native
engine startup by supervising preflight as a tracked future. A normal startup
wait no longer produces a temporary stale-run X. Definition freshness policy and
real scanner-error recording remain unchanged. Advance the development alpha.

## Development launcher credential access

Seal and verify the named macOS development bundle after writing its metadata.
Retain the active venv through CPython's launcher environment and read saved IMAP
passwords through the original interpreter's native Keychain identity. Passwords
cross only a captured pipe; no vault policy or credential is changed. Failures
show the native status without private backend text. Advance the alpha checkpoint.

## Simpler import recovery

Incomplete work now offers **Continue Import**, **Leave import suspended** and
**Stop import**. Continue always resumes ingest and content processing together;
the phase checkboxes are removed. Stop cancels remaining work while keeping
archived messages. Advance the development alpha for this fix checkpoint.

## Registered processor graph

About now offers **Show processor graph…** in a separate native window. Bundled
Dagre draws MIME types, subscribing processors and potential outputs offline,
with pipeline-specific DAGs, fit/zoom and text connection details. MIME extraction
fans out to registered document types and an open-ended Other MIME types node.
Custom saved registries and transient writer-lock retry share About's read path.
Advance the development alpha for this feature checkpoint.

## Version and build identity

Advance the development version for this fix checkpoint and require a bump for
each subsequent user-visible fix handed back for testing. About now retains the
launch/build Git commit, identifies local changes and reports missing provenance.
macOS/Windows builders embed the commit in their artifacts. macOS `make gui` uses
a real development app bundle so Command-Tab identifies Email Collection Toolkit.

## Resume IMAP downloads before metadata refresh

IMAP workers now acquire missing UID checkpoints before refreshing saved message
metadata and Gmail labels. Exact checkpoint membership preserves interrupted gaps
and changed worker partitions; saved bodies are not downloaded again. Status names
the metadata refresh separately, and import counters remain per-run totals.

## Suspend imports and show identity loading

Name/count navigation now shows opening progress and retryable errors. Native
navigation checks cover ten messages for the clicked identity while another
identity is selected.
Suspended work no longer interrupts count/name searches with another recovery
dialog; returning focus also leaves the dismissed dialog closed. Explicit Continue
Processing and reopening the archive retain recovery access.

Ingests now offers Suspend Import and Continue Import without quitting. Saved
settings survive an early preflight suspension and reopening the archive.
Name and institution pickers show loading/retry feedback, retain rows during
refresh, and aggregate group counts together. Authoritative matching remains
unconnected; manual edits require suspending an active import first.

## About status during imports

An import writer's database lock no longer aborts the entire About status poll.
Plugin inventories show a temporary retry message while other status remains
available, then reload the archive's saved plugin configuration after the lock clears.

## Experimental Rust UI removed

Preserve the October 10, 2026 retirement snapshot with signed tag
`experimental-rust-ui` and branch `codex/experimental-rust-ui`. Remove the UI,
private Python helper, obsolete build/packaging paths and dedicated tests from
the active checkout. Independent Rust archive/import/MIME tools remain supported.
Routine analysis excludes the archived UI; see [archive details](RUST_GUI_EXPERIMENTS.md).

## Tracked private-adapter jobs

The retained private archive adapter collects typed import and definition-update outcomes through a
future on its protocol owner, preserving status generations and warnings.

## Tracked desktop commands

Desktop imports now retain executor futures. Quit cancels
queued imports, releases their leases and preserves resumable work; unexpected
command errors become visible application notices.

Cocoa Open, About and Setup commands and startup export cleanup use the same
tracked executor. Watchdogs, readers and service loops retain independent threads;
see the [threading audit](THREADING.md).

## Source publication futures

Source workers retain their input handles and request publication through
tracked futures. One owner now commits catalog/index/MBOX state without a
publication mutex, preserving per-source ordering and cooperative interruption.
Single-worker processor waits keep status updates live instead of falsely
reporting a lost heartbeat.

## Tracked preview results

GUI preview workers return values; request/poll coordination applies current
results and reports failures without stale workers changing window caches.

## Tracked scanner results

Native scan workers return typed future results. Their coordinator alone sends
responses and drains accepted scans during shutdown.

## Suspending import on Quit

Quit now offers **Suspend import and quit**. Confirmed shutdown dims the window
and displays **Shutting down…** while restartable work finishes its checkpoint.

## Original IMAP folder names

The original-folder sidebar shows readable IMAP names such as `[Gmail]` and
`All Mail`, decoding URL escapes once without changing saved folder selections.

## Processing action state

Continue Processing disables during a resume request, startup and active work,
including activity started in another window, and re-enables when work ends.

## Parallel archived-content processing

Deferred recovery and final content processing now use the configured worker
pool across independent messages. Per-message dependencies and retry checkpoints
remain ordered, global job limits remain bounded, and progress reports concurrent
workers. Queue/database publication stays serialized while processors execute.

## Consolidated test coverage

Removed repeated reader acceptance, scanner smoke/startup and daemon-independent
import runs while retaining their assertions in shared tests. Windows scanner
validation reuses the common startup deadline. Legacy MBOX recovery uses three
named parameter cases; platform, fault-injection and independent-verifier coverage
remain separate.

## Automatic handling without manual-review gates

Python ingestion preserves originals for encryption, size limits, scanner
errors and timeouts, records the actual scan outcome/diagnostic/versions,
and continues. Scanner startup failure also records errors and continues;
there is no separate approval prompt for unavailable antivirus. Antivirus
metadata defects identify incomplete scans. Malware routes to quarantine
automatically; no item waits for manual review.
Accepted scan-error and quarantine decisions replay unchanged after an
interruption, while the original failed invocation remains in audit history.

## Observable, indexed recovery

Ordinary IMAP tests now share pytest-owned TLS servers and three-message INBOX
fixtures. CLI and GUI background imports must produce searchable body/attachment
content and preserve source flags across reruns; separate protocol/security and
interruption tests remain.

Ingest history shows accepted startup while the archive is being prepared.
Larger status circles include check, X or pause symbols alongside text labels;
finished-job counts explain that multiple processing jobs can belong to one email.

Recovery now shows the active processor/job and finished-job count, with an
indeterminate bar while the derived-work total is unknown. Imported-message and
source-file counts remain separate. Queue lookups use a status index and direct
parent checks instead of scanning completed history for every job.

## Readable processor statistics

End-of-import console output presents processor counts and timings in an aligned
table labeled as cumulative archive history, including failures from earlier runs.

## Readable IMAP sources

The Ingests Sources list shows the IMAP account, hostname and port instead of
internal account IDs and locator options. Saved resume locators remain intact.

## Recoverable scanner failures and search reconstruction

Retry unsuccessful saved host scans with the current engine instead of replaying
the prior failure. Normal runs with unlimited content processing restore archived
message/content work before retrying pending ingestion, so another ingest failure
cannot starve that search rebuild. Progress distinguishes scanner startup,
processing preparation, archived-content recovery and pending imports. Existing
`refresh-index` can repair the disposable index without resuming ingestion.

## Automatic virus definition refresh

Before ordinary Python scan sessions, automatically refresh daily definitions
over 24 hours old when the Internet update site is reachable. Reuse the verified
one-shot updater and retain existing definitions when offline or an update fails.
Definition age alone never blocks scanning. Explicit test/development definition
overrides stay pinned; Stop/Quit remains effective during updates.

## Customizable Default Lists

Native Close resolves the focused window on Cocoa's main thread, including
standalone personal list editors.

The integrated Name search retains visibility/date filters for email-labelled
groups. Provider-domain edits remove derived institution memberships and search
aliases while preserving manual institution records for later restoration.

One editor now manages bundled YAML templates, per-user overrides and revisioned
archive settings for owners/senders, reply-address patterns, contact filters,
provider domains, entity rules, display, date patterns and source rules. Empty
personal owner defaults prompt during new-archive setup. Provider-scoped rules
extract names from routing addresses or display names and retain attributed evidence
without accepting identity merges. See [Customizable Default Lists](CUSTOMIZABLE_DEFAULT_LISTS.md).

## Name picker search navigation

Person views now use pinned SBook5 codewords and gazetteers to hide recognized
company/organization and service entries, with a control to show them. Uncertain
names remain visible. The private review retains all pair IDs and labels.
The optional research runner also includes a separate Splink full-name-frequency
comparison, giving rare-name agreements more weight than common-name agreements.

Double-click a name to search it, or click a message/signature count to open its
filtered evidence messages. Original header names now expand across manually
grouped addresses without reindexing. Automatic matching remains disabled.
Name rows also show available signature phone candidates: one number directly,
or a disclosure triangle that expands multiple numbers. Existing content needs
explicit reprocessing to acquire the new phone evidence.

The optional local research harness now compares rules, signature/graph ablations,
Fellegi–Sunter, Dedupe and Splink on frozen candidates and produces a private report
with timings, synthetic metrics and 50 proposals for owner labeling. Unlabeled
archive scores are not reported as measured accuracy.
Owner review separates **Same identity** / **Different identities** from an
independent **Not a person** checkbox, allowing a match between addresses for
one organization. Existing decisions and comments are preserved; previous
non-person choices migrate to checked flags without assuming a link decision.

## Informed import recovery and retained warnings

The desktop asks before continuing saved imports, showing source/account,
first start, latest interruption (or last saved progress), imported messages and
duplicates ignored. Choose Stop import, Leave import suspended, or Continue Import. Stop keeps
archived mail and history while cancelling saved traversal and outstanding jobs.
Search-window warnings collapse to a message pill that reopens their full text
and earlier messages for the lifetime of the window.

## Frozen acquisition adapters

Derive macOS hidden imports from all built-in source/file manifests, including
IMAP. Validate synthetic local ingest through a disposable frozen executable.

## Natural search and archive status

Match case/accent variants and sharp s without rebuilding existing indexes.
Preserve quoted symbols before counts, ordering and pagination; CLI `--query`
retains quoted syntax. Search windows display a separate archive-status banner.

## Incremental cache release and IMAP interruption

Release cached raw messages after each durable MBOX publication and SQL commit,
including deferred-content imports. Restore raw inputs from verified canonical
records for later processing; retain live derived inputs and retry checkpoints.
Ctrl-C closes IMAP iterators on their owning workers and leaves scanner shutdown
to the parent, avoiding cross-thread SQLite errors and scanner tracebacks.

## Suspicious-link scanning

Disable ClamAV's URL-phishing module in Python and Rust scanners to avoid
quarantining mail for mismatched marketing links. Malware/phishing signatures,
bytecode and attachment scanning remain enabled. URL-module detections of genuine
phishing links are also disabled. Restart an active import to use the new policy;
existing quarantined messages are not automatically reclassified.

## IMAP integration-test reliability

Pin the disposable IMAP server greeting to `localhost`, avoiding synchronous host
reverse-DNS lookups on CI runners. Bound setup connections without increasing
production socket timeouts or weakening TLS, normalization, or recovery checks.

## IMAP line endings

New IMAP downloads convert CRLF to LF before canonical hashing and ingest, retaining
lone CR and original wire hash/size/count evidence. Metadata-only label refreshes
preserve that evidence. Existing archives and local imports are not rewritten.
Unencoded MIME payload line endings follow the same conversion; base64 attachment
decoding is unchanged.

## Processor working-object cleanup

All production ingestion (including IMAP), resume and reprocess operations now
release completed working files. Unfinished-job inputs and retry outputs remain;
reprocessing regenerates inputs from verified canonical MBOX records. The test
harness retains original snapshots, and unknown/symlinked files are preserved.

## Documentation consolidation

- Split requirements and implementation into paired subsystem guides, retaining
  short entry-point overviews. Separate future designs under `doc/plans/` and
  dated audits/scope records under `doc/history/`; migrate incoming links.

- Centralize command syntax in `CLI_REFERENCE.md` and add the documentation index.
- Consolidate retired Rust GUI architecture, migration, Windows trials and search
  evidence in `RUST_GUI_EXPERIMENTS.md`; remove superseded setup recipes.
- Reduce repeated provider, Windows packaging, date and workflow descriptions.
  Separate implemented behavior, future requirements and dated historical evidence.
- Integrate documentation corrections and Help/manual work locally with IMAP;
  branch publication and acceptance remain separate.

## Standalone IMAP CLI

Add `mailarchiver-imap` for single-run, read-only synchronization on macOS and
Windows, including new archive creation, interactive native-keyring setup, eight
workers by default, five-minute status and graceful Ctrl-C recovery. Generic IMAP
excludes spam-named mailboxes; Gmail downloads only All Mail and retains Gmail IDs
and labels. Per-message checkpoints and separate new/duplicate hourly totals share
the archive transaction. Complete MIME bytes and attachments use the existing
ingest pipeline and its current extraction limits. Graphs, scheduling, desktop
configuration and background agents remain future work. Native Windows/keyring
and live Gmail acceptance are not established by the local fixture tests.

## Desktop Help and user manual

- Add Help links for the community forum, support issues, user manual and source
  code on both desktops, plus an offline viewer for the embedded project license.
- Add a website manual index, replace Documentation with User Manual in navigation,
  and move Advanced access into the manual. Publish Features at `/features/` while
  retaining a redirect from `/use-cases/`.
- Align website product names, manual and support labels, current Features links,
  desktop architecture guidance, and backup instructions across the public pages.
- Run built manual/link acceptance after CI installs Zola, alongside installer
  rendering checks.

## Documentation after 1.0.0a19

- Reconcile documentation with the current source: ClamAV scanning uses the
  embedded libclamav engine (no daemon); the Windows x64 desktop creates and
  imports archives; the macOS DMG bundles ClamAV and the PST/OST helpers; the
  compiled Dioxus/Tauri/Rust desktop plans are retired; no Google OAuth code
  remains; release CI notarizes the DMG. Historical sections are labeled.

## Windows public signing preparation

- Require Microsoft Artifact Signing and GitHub OIDC for future MSIX release and
  candidate builds. Verify public trust, timestamps and the approved publisher;
  omit local test certificates from release ZIPs. Earlier test installations need
  a one-time reinstall because the publisher changes. Azure identity verification,
  restricted federation, GitHub configuration and hosted acceptance remain pending.

## Website follow-up after 1.0.0a19

- Replace browser detection with separate static Windows and macOS installer
  buttons, retaining **Show all installers** and missing-asset notices. Expose
  preview and Windows certificate-trust notices beside the buttons.

- Repair website deployment by filtering paginated release JSON with standalone
  `jq`, avoiding GitHub CLI's incompatible `--slurp`/`--jq` combination.

## 1.0.0a19

- Clarify the application Preferences update-stream choice as release-only or
  alpha/beta/development plus release, shared by Sparkle and WinSparkle. Keep
  stream settings out of the website.

## 1.0.0a18 (superseded candidate)

- Limit ordinary CI/Pages exclusions to README and release notes; validate other
  documentation. Permit explicit release-candidate checks from any non-main
  branch. Remove temporary signing keys even after a partial PFX write failure.
  Correct Windows setup to describe the supported x64 Python package.

- Restore Python/pywebview as the default desktop and DMG/MSIX entry point.
  Retire the Rust GUI from supported Cargo, CI and release builds without
  deleting its source or test history. Document the architecture, experiments,
  performance findings and lessons in `rust/README.md`. Independent Rust
  verifier, importer/PST and MIME improvements remain supported. No new release
  is published by this change.

- Reduce unnecessary Rust MIME, JSON, IPC, folder traversal, search-binding and
  PST metadata copies. Recover selected MBOX records in their existing buffer;
  count attachment sizes and validate transfer encodings with bounded storage.
  Preserve decoding/rejection semantics, hash-selected bytes and Python search
  behavior. Cache comparison-reader row labels and avoid native snapshot copies.
- Batch quoted-printable decoder output and stop unnecessary charset probing
  after a definite legacy-prefix mismatch, retaining full size/error validation.


## 1.0.0a17 (superseded candidate)

- Restore Rust name/address autocomplete on large archives with independent,
  cancellable completion queries instead of a 150 ms foreground cutoff. Show
  Python-equivalent role choices and counts without blocking searches or reads.
  Retry transient initial SQLite failures on replacement searches/completions.


- Require Rust 1.99 and select 1.99.0 for local builds. Use the current atomic
  update API without changing shutdown synchronization. Enable SQLite URI
  handling explicitly in the populated-processing optimizer fixture so the
  read-only attachment query is tested across Python SQLite builds.

- Align Rust search with Python's indexed filter-before-sort strategy. Stream
  matching IDs without mandatory catalog-preview scans; share production SQL
  for pages, counts and suggestions. Match query/date/highlight normalization,
  recipient aggregation, folder-tree collapsing and attached-message badges.
  Include institution-domain name matching in both readers and enforce the
  same optimizer matrix plus real cross-language service comparisons. Finalize
  bounded search statements before paint waits so concurrent writers can commit;
  use selective canonical-hash child-badge lookups in both readers, and retain
  literal spaces in subject completion counts. Share shlex quoting/escaping with
  completion and avoid addresses-by-domains Cartesian scans for institution names.

- Reload reader initialization blocked by canceled update shutdown, restoring
  service controls while preserving already initialized reader pages. Restart
  discarded searches so result pagination and selected messages remain usable.
- Display startup preference warnings after the reader opens, invalidate drag
  exports after canceled updates, and publish static platform download buttons
  only for uploaded installer assets, with preview labels and Windows trust help.
- Keep valid readers open when recent preferences cannot be saved. Stage New
  creation before atomic publication so Abort can discard only its own attempt
  and retry without a partial destination.
- Make Rust the primary macOS app while retaining the private Python ingest
  service, existing application identity, document ownership and update feed.
- Share Rust update preferences and signing metadata across native Sparkle and
  WinSparkle. Preserve existing update choices, authenticate full feeds and
  installer signatures, and defer macOS installation until helper/export cleanup
  and Python writer exclusion finish, including staged installation on Quit. Restore the reader after native install
  failure, including opening completed during Quit. Distinguish Skip cancellation
  from Dismiss installation-on-Quit; retain staged installation guards after
  local cleanup or reservation failures. Retry failed private-export deletions
  on a later Quit without retaining the previous attempt's error. Keep mounted updater checks out of saved
  Sparkle preferences.
- Refresh the private helper's capabilities when a failed update restores startup
  after interrupted opening, so New can become available again.
- Consolidate Windows packaging into a tested x64/ARM64 MSIX bundle. Alpha
  installation requires trusting its persistent test certificate; Windows ingest
  remains disabled. Never distribute synthetic upgrade fixtures or private keys.
- Validate actual signed/notarized DMG, both Windows installs and complete mixed
  appcast in explicit branch CI before the immutable release tag. Physical
  interaction testing remains separately recorded human acceptance.

## Earlier development (released by 1.0.0a19)

These entries accumulated under "Unreleased" before per-version headings were
used; all of them were included by the `v1.0.0a19` tag. Rust GUI items describe
the migration retired on October 10, 2026.

- Run startup Rust archive initialization on its supervised worker so helper
  waits cannot block native Quit/document events. Exempt release tag calls from
  the MSIX branch opt-in condition so macOS release assembly remains runnable.

- Keep optional Rust autocomplete timeouts out of search errors and complete
  sparse full-text searches through indexed hash lookups. Render sandboxed HTML
  in native WebKit and retain explicitly selected Plain Text/HTML/Raw Source
  across message navigation. Add real SQLite, native MIME and browser regressions.

- Wire Rust startup Open/New/Quit buttons into the native IPC adapter and skip
  archive-only toolbar/shell initialization before an archive opens. Add a real
  frontend regression for startup requests and JavaScript errors.

- Make Rust macOS Open select `.mailarchive` packages as documents; handle native
  Dock/Finder document events, retain a responsive startup selection page, and
  explicitly load the preview bundle's application icon/name. Mounted checks
  inspect actual panel configuration and identity without showing windows;
  physical gestures remain human acceptance.

- Add a separately named macOS Rust Preview DMG with a bundled private Python
  archive service. Headless mounted checks exercise frozen ingest, Rust helper
  discovery, search/reading and byte preservation without checkout dependencies.
  Interaction testing remains human acceptance; no installation or release occurs.

- Prepare hash-verified Rust EML/ZIP drag exports and wait for their cleanup on
  shutdown. Exercise identity drop persistence through the real native handlers;
  physical cross-app transfer remains a user acceptance check.

- Remove duplicate ordinary Rust reader checks from the macOS native CI job;
  the static Rust job retains workspace formatting, Clippy and ordinary tests.

- Show an accessible Rust attachment Open confirmation; Cancel leaves the
  attachment unopened instead of silently relying on unsupported WKWebView confirm.

- Latch Rust helper owner-pipe loss across import startup; a prior Stop can be
  reset for a new job, but owner loss cannot be cleared or publish another message.

- Require Windows native smoke to open Preferences through the real Win32
  accelerator hook, then save and reload the preference across application runs.

- Preserve edited owner defaults when CLI or GUI processing replays an earlier
  ingest policy; existing message classifications keep their recorded rules.

- Automate native owner/identity Save, Rename, Move, Separate and Reopen trials;
  verify persisted decisions after real processor reruns and a fresh app launch.

- Preserve recoverable recent archives during Rust startup selection; hot SQLite
  journals enter foreground recovery instead of silently opening an older archive.

- Route Windows native menu accelerators through Tao's Win32 message loop;
  shortcut labels alone do not enable their actions.

- Add the missing macOS native Edit menu and native Open/Preferences/Quit
  shortcuts, including when keyboard focus is inside a sandboxed workflow editor.

- Fix empty Rust workflow editors on WKWebView by allowing only each sandboxed
  page's bundled scripts/styles. Native tests load real owner rules, identities
  and history while verifying that parent API access remains denied.

- Extend macOS native acceptance to real Preferences Save/Reopen with isolated
  settings, both with and without the Python helper, preserving archive bytes.

- Merge only edited Rust preference fields under a stable process lock. Preserve
  other windows' independent changes, reject conflicting font-size edits, and
  refresh preferences from disk when reopening the dialog.

- Make Rust database recovery a responsive foreground opening job with elapsed
  time and Abort, without a 30-second repair cutoff. Revalidate before opening;
  aborted or failed recovery leaves the archive unopened and preserves journals
  for SQLite. Open and Open Recent use the same visible recovery path.

- Share bounded hash-selected MBOX byte recovery between the Rust GUI and
  independent verifier so mixed legacy quoting remains readable and verified.

- Open the first usable recent archive, skipping missing or invalid newer entries.

- Serialize shared saved-filter mutations across Rust and Python processes;
  retain concurrent save, rename and delete updates without writing archives.

- Serialize recent-archive updates across Rust window processes to retain
  concurrent opens while preserving atomic settings replacement.

- Offer startup archive creation only after a real writable-helper handshake;
  synchronize owner-loss/recovery acceptance at a held processing boundary.

- Verify mixed legacy MBOX quoting with shared streamed hash candidates instead
  of thousands of full-record rereads; retain existing ambiguity/framing checks.

- Stream long adopted MBOX envelopes during independent verification and hide
  definition refresh when the archive helper cannot perform writes.

- Preserve both preview stages for small/empty searches, bind recent-menu actions
  to displayed paths, gate native menus on helper capabilities, and create
  missing demo-directory parents without replacing existing archives.

- Validate annotated release tags, version and `main` ancestry in a shared
  preflight pinned to the triggering commit before starting macOS packaging
  or cross-platform Rust builds; reject tags moved after the event.

- Gate unsupported Windows archive writes before entry into import or editing,
  preserving read-only status/history. Report post-import source-directory
  preference failures separately from successful canonical import outcomes.

- Isolate Rust workflow editors behind sandboxed message ports, label their
  dialogs for assistive technology, reject concurrent owner-policy overwrites
  during import setup, and reject malformed comma-bearing numeric dates.

- Add independent Rust catalog/MBOX/search verification with `make verify-database`.
  Move complete-corpus and synthetic import/database end-to-end assertions to
  Rust, including corruption rejection and explicit golden maintenance. The
  existing Python importer, portable BagIt verifier and browser tests remain.

- Extend the Rust desktop migration with date/name/institution search, autocomplete,
  attachment-text and original-folder filters, compatible saved filters, rich MIME
  display, CID images, exports, print, clipboard, native file selection and extra
  reader windows. Source bytes remain hash-verified and preserved.
- Connect owner rules, identity edits, imports, progress/history, cancellation,
  resume and recovery through a supervised Python archive-service helper without
  loading the Python GUI. This is a local migration build: native acceptance,
  drag-out, file associations, Windows writing and packaged delivery remain pending.

- Allow explicit Windows x64/ARM64 branch validation with a `[windows-ci]`
  head commit marker, without adding Windows costs to ordinary Mac iterations.

- Exclude quarantined categories from all ordinary Rust search paths, and
  recover displayable MIME alternatives/siblings when an inline part is damaged.
- Add native About/Preferences menus and dialogs, atomic per-user preferences,
  and optional WinSparkle client support. Shared-feed publication and installers
  remain pending; ordinary branch CI remains macOS-only.

- Add a macos-latest Rust GUI CI matrix job that builds a synthetic archive
  through the CLI, boots the native webview, searches/displays a message, checks
  archive fixity, and uploads a native screenshot with reproducible evidence.
- Document the agreed DevOps policy: macOS-focused development CI, explicit
  parallel Mac/Windows test and release builds, one coordinated signed appcast,
  and static direct-download buttons. Workflow and packaging implementation
  remain pending.

- Rename the Cargo GUI launch command to `cargo run-ect` and update its macOS
  Makefile wrapper. Document batch import from external-drive roots, current
  skipped-file noise, and the Windows archive-writing limitation.

- Add Windows Wry/Tao shell support and a native synthetic smoke with exact
  WebView2 main-document checks and opt-in boundary diagnostics. The shared
  reader accepts Ctrl shortcuts alongside Command. Native reader parity,
  imports and Windows packaging remain incomplete.

- Publish the Rust prototype with a detailed Windows continuation handoff,
  including WebView2 integration boundaries, preservation requirements, test
  commands, and remaining work toward full macOS application parity.

- Show two quick Rust search windows before a comprehensive background query.
  Cancel obsolete SQL on replacement, keep message reads independent, and retain
  the full ordered result IDs in Rust with display pages fetched on scrolling.
  Completion preserves selection and reports total matches separately from
  loaded rows; partial failures remain explicit.
- Add an experimental Rust-only, read-only archive reader with indexed word
  search, message selection, SHA-256 verification, and plain-text MIME display.
  Makefile build/demo targets and headless interaction/interoperability tests
  support local trials; the existing packaged application is unchanged.
- Host the existing search interface in a Rust-owned macOS Wry/Tao shell,
  preserving layout, sorting, previews, split panes and find-in-message. Rust
  handles words, phrases and address/subject filters; unported operations are
  clearly unavailable. Headless browser tests exercise the actual Rust backend.
- Experimental `codex/python-webview` branch: reuse the macOS Python webview
  reader on x64 Windows, with native clipboard/menu adapters and a separately
  identified MSIX. Reuse indexed processing-name/tag reads and locked saved
  filters from the Rust branch. Windows ingestion uses shared Python services; signing,
  installed-package and macOS validation remain separate acceptance gates.

- Use the shared `@simsong-agent` GitHub account for Codex and Claude Code,
  retain their separate commit identities and signing keys, and prohibit
  personal-account fallbacks for agent writes.

- Fix Quit hanging on pywebview callback threads (#150). Idle Quit exits
  immediately. Active native/local and API imports stop after their current
  message, with one five-second deadline before forced exit. Interrupted writes
  use the existing transaction and MBOX-journal recovery on the next ingest;
  manifests may need regeneration. Sparkle retains its update handoff policy.
  Replayed imports also finish their current message. Quit bounds owner-rule
  saves and private-export cleanup, and scanner helpers exit with their owner.
  GUI Open recovers hot SQLite journals under the writer lease before validation.
  Recovery includes the saved processing queue. The deadline watchdog starts
  before application-lock waits; import startup and definition refreshes share
  its budget, and the definition updater is terminated when its GUI owner exits.
  Archive creation and explicit message/attachment saves also receive that budget,
  including saves from standalone windows. Quit's preflight probes cannot block
  on controller or document locks before the watchdog starts.
  Setup Cancel starts Quit before refreshing menus; filter-set changes share the
  write deadline. Processing initialization publishes a complete schema atomically,
  validation rejects partial schemas, and replay avoids per-message archive reports.

- Prepare `v1.0.0a14` and make the homepage's primary Download button open
  the published GitHub releases listing.

- Require the real Sparkle signer in branch CI and tag preflight, validate signed
  release history before packaging, and create release drafts only after DMG and
  whole-feed signing succeeds. Candidate-tag tests now derive the project version;
  a standalone Pages retry keeps the same signed-feed gate. The a10 feed was
  audited, signed, and deployed. The a13 candidate followed the retirement of
  the failed a11 tag by explicit request.
- Dispatch Pages on `main` with the exact release tag after publication so the
  signed feed can be deployed under the environment's existing branch rule.
- Preserve the locked Python virtual environment when the credential-scrubbed
  historical DMG audit launches its mounted self-test.

- CI runs static/Rust checks and Python/browser tests in parallel jobs while
  local `make check` retains its ordered validation sequence.

- Sparkle installation now waits for CLI writers as well as GUI work, restores
  writers and cancels pending Quit after update errors, retains its guard through resource shutdown,
  and explicitly selects publisher and test dependencies. Both Pages deployment
  paths authenticate the feed with the embedded public key; release assembly
  authenticates previous history before appending or re-signing it. CLI virus-definition
  updates now hold the shared application guard as GUI updates do.
  Historical Sparkle feed migration verifies the mounted app's embedded key
  before loading the release key. It authenticates the archive before testing
  that same mount and isolates Apple credentials from the Sparkle signer.
  A private read-only DMG copy binds the mounted and signed image bytes.
  Mounted-image native probes also exclude release credentials.
  The migration pins the mounted app version and invokes its test through a
  fixed interpreter and script.
  Cached Sparkle tools are compared only after each pinned archive member
  extracts successfully; Apple toolchain overrides are excluded from trust checks.

* Integrate Sparkle 2.10.0 into the frozen macOS app with native Updates
  preferences, release/preview tracks, daily checks, and standard update UI.
  Retain update preferences across archive changes. Defer installation until
  writers, worker tails, and definition updates finish; exclude new writes during
  replacement. Sign the complete feed and verify its key matches the application.
  Signed/notarized older-to-newer replacement acceptance remains required before
  declaring issue #91 complete; see `SPARKLE_UPDATES.md`.

* Run an unsigned mounted-DMG smoke test on the macOS CI runner before release
  tagging. Both the mounted updater check and definition updates supply a
  temporary FreshClam configuration instead of requiring the host's config.
  Include and verify the matching ClamAV and OpenSSL license texts in the DMG.
  Report Apple's notarization issue log on a rejected submission without
  exposing API-key credentials. Gatekeeper now assesses the stapled DMG with
  the disk-image primary-signature context. The temporary API-key filename no
  longer embeds its identifier.

* Package ClamAV with its matching OpenSSL libraries so the mounted macOS app
  can load the antivirus engine. Validate that the bundled `freshclam` updater
  launches. Record mounted DMG contents and report native loader errors when
  release validation fails.

* Clarify GPLv2-only versus GPLv2-or-later linking compatibility with LGPLv3.
  The separate converter uses GPLv3 for project-owned code; upstream pypff/libpff
  remains LGPLv3-or-later and does not require relicensing.

* Reject or fold overlong generated libpff headers, retain per-item libpff
  retrieval failures in diagnostics, and preserve unresolved Exchange DNs in
  display-name angle addresses with their explicit `EX` marker.

* Make the Microsoft Rust adapter the sole PST importer. Remove the redundant
  PST-reader setting and document libpff as the separately configured OST reader.

* Use the shared `#item=<node-id>` PST provenance URI in Rust and libpff
  output. The libpff converter now omits incomplete items with diagnostics,
  matching the Rust importer rather than emitting a partial parent record.

* Align Rust and libpff PST reconstruction for primary headers and mboxrd
  separators. Both now support stable `--offset`/`--limit` item ranges,
  validate Message-IDs, preserve unknown-code-page bytes with a Windows-1252
  fallback, and avoid invalid base64-encoded multipart attachment containers.

* Use the PST message timestamp for the synthetic mboxrd `From pst-importer`
  delimiter. It now shares the reconstructed `Date:` timestamp, preferring a
  valid transport date and then MAPI submit/delivery times before the epoch.

* Preload the PST Contacts email directory across the full folder hierarchy,
  including all three named email slots and Exchange address-book EntryID aliases.
  Use explicit, unambiguous mappings for sender and recipient address repair;
  preserve original addresses and mapping evidence. Report incomplete scans.

* Expand Exchange sender identities using unambiguous SMTP mappings stored
  in the same PST. Preserve the original DN and mapping provenance, and retain
  native identities when mappings are missing or conflict.

* Preserve native Exchange sender identities with an explicit `EX` address-type
  marker instead of rejecting them as SMTP addresses. Decode PST subjects and
  emit readable UTF-8 headers; retain header syntax and injection checks.

* Include completed reconstructed header blocks in PST `--only-invalid`
  diagnostic output, retaining invalid header values for inspection.

* Support Windows-1256 PST bodies, retaining their bytes and declaring the
  correct MIME charset instead of rejecting code page 1256.

* Silently exclude PST meeting requests/responses as non-mail. Label reader
  failures as library errors. Add `pst-importer --only-invalid` (Makefile
  `ARGS=--only-invalid`) to inspect failed items' available headers/body evidence
  in diagnostic mboxrd records while retaining nonzero extraction status.

* Validate `PST` before building for `make pst-import` and `make pst-smoke`.
  Missing input now produces usage guidance instead of an empty-filename
  extraction error; invalid paths produce a readable-file diagnostic on stderr.

* Remove the Google authorization prototype and its dependencies. Remove Requests
  from the application runtime and replace tldextract with offline PSL matching.
* Always import PST/OST through external executables. Package the libpff converter
  independently under GPLv3, with source-preserving extraction, hard host timeouts,
  bounded diagnostics, and a separate Rust/libclamav scan stage before API admission.
  The main application remains GPLv2 and does not load libpff.

* Recover interrupted development PST corpus downloads using OS cache locks,
  prompt Ctrl+C cancellation, and verified reuse of completed downloads.
  Preserve older artifacts lacking receipts before retrying their download.

* Adopt GPL-2.0-only terms for all project-owned code, Rust tools, and the website
  theme, with additional licenses available. Preserve third-party license terms.
* Implement a direct-library antivirus prototype with concurrent scans,
  infected-only antivirus headers from Rust PST, explicit definition
  refresh, and About date/age reporting. Display an amber recommendation after
  three calendar months and adopt quarterly application releases. Python owns
  message hashes and deduplication; API producers need no scan receipts or database.
  `make freshclam` updates ignored `etc/clamdb/`, seeded from installed definitions.
  Release CI refreshes this copy and the DMG bundles it with the engine/updater.
  The license version now matches ClamAV. Public distribution still requires
  resolving the remaining Apache-2.0 ftfy compatibility issue recorded in
  THIRD_PARTY_NOTICES.md and completing native dependency notices/source coverage.
  See [status and remaining validation](EMBEDDED_CLAMAV.md).
* Preserve existing Cargo dependency versions when adding workspace dependencies
  through make rust-lock.

* Keep release CI headless and all workflow jobs on macOS; retain explicit local
  native-GUI release validation and verified Darwin website tooling.

* Expose stable processing job IDs and align API documentation with concrete
  provenance fields, cancellation methods and durable states.

* Report typed timeout/error counts and n/a for unobserved plugin timings; exclude
  unfinished invocations from duration statistics.

* Show all registered acquisition plugins and processor versions in About.

* Separate header-message counts from signature occurrences in identity queries
  and both live pickers, including filtered, deduplicated group totals.

* Retain typed scanner errors/unscannable outcomes and engine/signature versions
  with invocation history; block filing while preserving retryable input.

* Prevent malformed attached-message transfer encodings from becoming canonical
  child messages; retain the original parent with failed extraction diagnostics.

* Keep depth/text-limit failures visible as incomplete work; allow configured
  depth limits and resume after raising them without losing original bytes.

* Bound cumulative MIME split/decoded bytes, parts and child messages before
  publishing a nested tree. Make limits configurable under `plugins.mime` and
  preserve failed work for retry; stream quoted-printable decoding in chunks.

* Reconcile stale search, owner-rule, PST/OST, Apple Mail, processor GUI and
  packaging descriptions; distinguish manual identity data from disposable
  indexes, and mark historical planning inventories explicitly.

Earlier bullets record the implementation sequence; a historical “planned”
statement does not supersede a newer implementation entry above it.

* Add configurable MBOX rollover (`mbox_max_bytes` in archive `config.yaml`,
  default 3.75 GiB), counting physical framing bytes and preserving oversized
  messages whole. Validate with 20 KiB parts, restart and publication recovery.

* Implement a shared selector registry for parsing, SQL, and GUI completions.
  Match header and authoritative names before content processing, derive matching
  roles from one Any lookup, and support generic role/date tiles after three value
  characters. Use 50-hour worldwide date windows in CLI and GUI with ISO, slash,
  and month-name dates; document boundaries and overlapping daily results.

* Distinguish active ingest from background content work on quit. Stop content
  without an ingest warning, keep the event loop alive through checkpointing,
  and handle Ctrl-C through the orderly GUI shutdown path.

* Tighten matcher rows and darken text, remove the archive-identities badge,
  and label the resume action Continue Processing. Keep explicit search selectors
  such as `from:simsong` scoped to their requested field in autocomplete.

* Connect the desktop GUI to resumable processor work, saved ingest policy,
  archive-backed name/institution pickers and immediate manual edits. Show
  registered processors in About and attached-message tags and parent paths.
  Exercise the shipped pages against real archives in headless browser tests.

* Immediately acknowledge Ctrl-C during CLI ingestion before waiting for workers
  and archive cleanup, preserving the notice across dashboard redraws.

* Accept unsigned annotated release tags matching the project version. Remove
  the release-signing public-key variable and GitHub tag-signature checks while
  retaining commit consistency checks and optional Apple app/DMG signing.

* Add libpff OST extraction (now an external converter) with genuine cache-fixture coverage,
  source fixity, streamed attachments, and explicit partial-import diagnostics.
  This release also added a now-removed developer configuration option,
  **Redundant PST Import**, to run Rust and libpff through existing deduplication.
  Document CLI directory ingestion and search.

* Restrict pull-request CI to macOS, with on-demand Homebrew ClamAV and pinned
  macOS Zola binaries. Keep native GUI tests opt-in.

* Bound derived HTML/RTF/text processing; invalidate stale search rows atomically
  with processor generations; keep public providers out of automatic affiliations.
  Preserve PST timeout exit evidence and bound retained stdout/stderr prefixes.

* Retain positive antivirus messages in INFECTED even if metadata/date parsing
  fails; label unknown-date placeholders and block downstream processing.

* Run production CLI ingest, message and content processing through registered
  Python plugins in process. Add deferred/resumable content commands, MIME and
  HTML/RTF processing, signature evidence, identity queries/manual edits, and
  first-class attached messages with deduplication and durable parent/tag data.
  Integrate the external Rust PST importer, retaining partial-run evidence.
  No Python plugin worker subprocesses are used; plugin deadlines are cooperative
  with bounded I/O and late-result rejection.

* Preflight and journal configuration writes across a complete processor rank;
  recover interrupted publication before plugin reads. Record missing/unreadable
  inputs as failed jobs and reject invalid MIME tokens before plugin execution.
  Enforce inventory member size and SHA-256 for 7z as for ZIP archives.

* Add processor get_my_config/write_my_config APIs with recursive archive-over-
  installation settings, isolated plugin namespaces and atomic scoped writes.
  Discard staged writes on plugin failures, timeouts and aborted ranks.
* Synchronize verifier interruption tests with actual input consumption and
  release blocked I/O after SIGINT so Python can deliver the pending signal.

* Isolate the test-plugin framework schema from production catalog resources.
  Include catalog regression tests in the framework target and exercise real
  CLI cancellation/recovery without native windows.

* Add the headless API v2 processor framework, executable test plugins, resumable
  CLI jobs, rank/abort handling, plugin deadlines and invocation reports.
  A fresh framework schema includes person/organization, affiliation, evidence
  and tag relations. GUI integration remains subsequent
  stacked PRs; no generated-format compatibility migration is required.

* Document proposed ranked processor DAGs with a shared website graphic and
  track the future tag editor in issue #119. These are design documents, not a
  completed processing-pipeline refactor.

* Add experimental name and institution matcher windows with synthetic data,
  large disclosure triangles, mailbox/domain and date filters, sortable columns,
  drag-to-merge, and undo. `make matcher-prototype` opens both subclasses.
  Matcher buttons demonstrate predefined matches; real matching and database
  integration are not connected.

* The standalone verifier announces each file before processing, displays
  per-pass hashing and message progress bars, and supports `--quiet`/`-q`.
  Clarify the archive-root argument and script-directory default. Ctrl-C now
  reports incomplete verification and exits 130 without a traceback.
* Document proposed ranked processor DAGs with a shared website graphic and
  track the future tag editor in issue #119. These are design documents, not a
  completed processing-pipeline refactor.

* Add experimental name and institution matcher windows with synthetic data,
  large disclosure triangles, mailbox/domain and date filters, sortable columns,
  drag-to-merge, and undo. `make matcher-prototype` opens both subclasses.
  Matcher buttons demonstrate predefined matches; real matching and database
  integration are not connected.

* Keep local `make dmg`, `make dmg-signed`, and `make test-dmg` headless. Add
  `make check-release` for the visible GUI test of a new or existing (`DMG=path`)
  image, and require it in GitHub release assembly. Require the GUI self-test's
  background workers to exit before reporting success; fail with thread
  diagnostics after a bounded shutdown wait and announce the test windows.

* Add `make dmg-signed` to build with the first valid local Developer ID
  Application identity, with a `SIGNING_IDENTITY` override. Add
  `make list-signatures` to list available code-signing identities. Signed
  builds fail if no identity is selected; notarization remains separate.

* Add Rust `pst/pst-downloader.rs` and Makefile targets for inventory-driven PST,
  ZIP and 7z acquisition into ignored `var/pst/`, with source/member reports,
  SHA-256 verification, content deduplication, cache reuse and bounded extraction.

* Require `.mboxrd` for derived PDF output and use it for audit/source fixtures,
  ensuring byte-preserving re-import. Make Rust run targets select `.exe` on Windows.

* Add standalone Rust `pst-importer` using Microsoft's `outlook-pst` 1.2.0,
  with read-only source handles, source SHA-256 checks, deterministic MIME,
  body/attachment evidence, validated mboxrd stdout and nonzero partial-run status.
  Add actual PST/process tests and build/run Makefile targets. Public fixture
  qualification recovers 12 messages and 30 attachments while reporting two
  upstream attachment failures; CLI archive integration is now implemented, while
  native packaging remains planned.

* Implement Rust `mdti-validator` and `mcti-generator` for MCT Importer API 1.0,
  with `make rust-programs`, individual build targets, locked dependencies,
  Clippy/format checks and real-process stream tests. The validator discards
  stdin, reports errors and counts valid complete messages at EOF. The generator
  emits counted RFC/MIME text messages with mboxrd quoting and provenance.
  H2/h3 suffice; no h4 is introduced. Rust is required to build these tools and
  the PST helper.

* Correct canonical and derived MBOX writers to use reversible mboxrd quoting;
  Python's default writer uses mboxo. Decode declared `.mboxrd` sources once,
  preserve unknown-source quoting and retain hash-verified legacy recovery.
  Document the Library of Congress reference, the code audit, all hash purposes
  and added message headers. Existing archives are not rewritten.
* Specify filename-to-stdout-mboxrd ingest executables with separate URI, importer
  name and version headers, starting with a Rust PST adapter candidate and
  optional additional passes. All headers remain in h2; h3 already includes the
  body. PST import and full Windows ingest are beta requirements. The runner,
  cross-importer dedup policy, Windows installer and Snap remain
  planned. Document Microsoft sources for possible MIME reconstruction.

* Report missing project copyright notices as warnings so they do not fail CI
  or release builds; retain the copyright notice in the Makefile.

* Reconcile the copyright/license draft with current validation and release
  workflows. Preserve external artwork and generated workflow bytes, cover
  current project source files, and retain the ordered lint/type/test gates.
* Disable New Folder in macOS setup browsers to prevent source-tree writes before
  validation. Reserve a job-free Cancel/quit atomically against new imports;
  a competing import receives the normal stop confirmation and checkpoint wait.

* Keep native Close disabled globally throughout setup operations, including
  Cancel and modal dialogs that fall back to an existing search window; reject
  queued Close actions while setup is locked.

* Disable native Close while setup dialogs or import startup are pending, restore
  it on completion or error, and clear stale warnings from reused folder pickers.
  Add native Option sampling/reopen regression coverage.

* Reconcile startup setup with the current owner email editor and preserve
  Finder file dragging, launch-argument handling, and shared import safeguards.

* Add a three-step first-run setup window with repeatable source/archive folder
  selection, Cancel to quit, and Start import opening progress. Reopen setup with `--new` or
  Option held during macOS launch (also Option-click on the running Dock icon).
  Preserve remembered archives, reject overlapping folders, and keep About
  available from the application menu without showing it at startup.
* Normalize an immediate quoted MBOX delimiter into a literal `X-From:` header.
  Promote a meaningful inner envelope when the outer sender is `XXX` or
  `???@???`; retain the displaced outer value as `X-From:`. Preserve body
  quoting and record original source-payload hashes/framing as provenance. Fix
  `From XXX` wrapper detection misreading indented forwarded body text as a
  delimiter. The normalized archive is readable by ordinary RFC/MIME readers.
  Import failures now retain source-code tracebacks, validator origins, source
  references/cursors, message hashes, and bounded input previews in local run
  history, including both original framing previews. Bound source identity and
  cursor previews, exception messages/notes and total failure reports; reject
  malformed outer lines before header normalization. Double-framed Eudora
  metadata stubs remain excluded. Existing archives are not rewritten.
* Restrict automatic PKCS#12 import to
  GitHub-hosted runners and document process-argument visibility. Correct the
  certificate setup repository and distinguish deliberate unsigned builds from
  missing credentials. Existing local keychain identities remain supported.

* Build macOS DMGs in the GitHub release workflow. Sign the app and DMG when
  both optional PKCS#12 secrets are configured; otherwise warn in Actions and
  publish an explicitly named `_UNSIGNED.dmg`. Preserve failure on invalid
  configured credentials. Document secret setup and temporary keychain cleanup;
  signing does not yet include automatic notarization. Correct the native
  dependency audit to distinguish a library's own install name from an import.

* Use one file-drag path for message-list rows and the message-file icon,
  explicitly writing only `public.file-url` to copy `.eml` files (or a ZIP for
  multiple selected messages) to Finder/Desktop. Modifier-click selects several
  rows; dragging exports them instead of extending a selection range.
  Isolate prepared files from attachment exports, revoke tokens safely on close,
  wait for the result table to finish building before startup clears it, and
  discard queued clicks from a replaced result set.

* Fix source GUI startup treating the `mailsearch-gui` launcher and option
  values as archive paths. Preserve explicit archive selection and Finder opens;
  validate the actual launcher with the GUI self-test.

* Correct the macOS dependency audit to distinguish library install names from
  actual dependencies, avoiding a false failure for bundled pydantic-core.

* Fix false Sent classification from implicit owner-name substring matching.
  Every import now reviews owner include/exclude fields, with exclusions taking
  precedence and bare names matching only the exact mailbox name. Save defaults
  in archive `config.yaml` and regenerate `owner-names-detected.txt` separately.
  Existing archives need a fresh rebuild to correct historical classifications.
* Plan comparable Dioxus Desktop and Tauri trials before choosing the compiled UI;
  retain ingest, search, and archive preservation in Python. Prioritize Windows
  full ingest and defer Linux/snap delivery. This records the migration decision;
  the Dioxus frontend, worker protocol, and Windows installer are not implemented.
  The framework decision remains pending trial results.

* Add a clean-Windows development setup guide covering ARM64/x64 uv installation,
  x64 Python on ARM VMs, and the remaining full-ingest and packaging work.
  The procedure has not yet been executed in a clean Windows VM; this is not
  a Windows support announcement.

* Preserve original MBOX `From ` delimiters through import. When absent,
  synthesize a delimiter from the latest valid header timestamp instead of
  import time, with deterministic documented fallbacks. Existing archives are
  not automatically repaired.


* Complete the Email Collection Toolkit display-name and repository-link rename,
  preserving access to existing preferences and OAuth configuration. Add the
  Searching guide, refreshed website navigation, real interface screenshots,
  and credited Wikimedia keyboard clipart.

* Introduce the Email Collection Toolkit website identity and stacked-envelope
  application icons; preserve Gmail setup and Advanced navigation, responsive
  access, and equal personal and archival use cases. Validate Zola TOML before
  builds and report read/decode failures without a traceback.
- Add an experimental read-only ePADD address-book exporter in
  `dev/addressbook-exporter.py`, with explicit owner addresses, separate
  address-level contacts, private output, and exclusion/hash reporting.
  It avoids address-shaped display-name aliases; live ePADD repair remains
  unvalidated.

- Audit all query selectors with production-SQL EXPLAIN and execution-budget tests.
  Fix Any-address searches, sender counts, date filters under alternate sorts,
  attachment-inclusive counts, mailbox filtering, and subject candidate scans
  to use their filtering indexes before result ordering.

- Show invalid search syntax inline instead of raising a pywebview exception.
- Use the existing recipient address index for To/Cc/Bcc substring searches,
  avoiding per-message recipient probes and forced full-catalog sort scans.

* Inspect Apple Mail provider metadata using private database/WAL copies, avoiding
  source shared-memory writes. Abort on scanner helper execution errors before
  removing a daemon socket or launching a replacement.

* Reject empty-domain contacts and report zero-byte partial EMLX files instead
  of silently skipping them; direct selection of partial records still fails.

* Reject duplicate deferred AI request IDs and reserve h3 review destinations
  exclusively so a late-created empty directory is not overwritten.

* Explicitly attach h3 review catalogs read-only, stage name-evidence summaries
  before publication, and roll back database publication if the summary link
  fails. Restore the CSS-injection regression's intended validation path.

* Treat missing, non-executable, and invalid-format ClamAV health-check helpers
  as unavailable instead of allowing OS execution errors to escape the probe.

* Validate all contact-filter regexes at policy load time and report YAML or
  regex typos as path-qualified CLI errors, without tracebacks or archive writes.

* Use platform-correct read-only catalog URIs for Contacts. The standalone
  message scrolling regression now guarantees overflow and verifies actual
  scrolling to source locations, independent of platform font metrics.

* Distinguish bogus-domain contact-filter diagnostics from bogus local parts
  without changing which addresses are excluded.

* Use installed package metadata for BagIt writer versions, verify release tags
  before project installation/artifact execution, and keep all mobile navigation
  links visible regardless of their order.

* Use `gh` with the authorized review-request-only identity for Copilot requests
  instead of controlling the browser.

* Resolve committed cleanup-conflict markers and restore generated skill
  wrappers. Require pr-to-ready to integrate stranded task work before handoff
  and perform verified post-merge checkout cleanup. Retain dirty, unmerged,
  and private evidence-bearing worktrees until their disposition is settled.

* Require pr-to-ready to disclose potential conflicts with active work and obtain
  user approval for the coordination plan before proceeding. Add explicit
  handoff cleanup with verified publication, artifact preservation, retained
  unmerged branch refs, and removal of retired skill-distribution entries.

* Limit Ruff discovery to tracked and non-ignored new Python files, avoiding
  generated directories while supporting project-local linked worktrees.

* Clarify installed verifier usage and make GUI asset HEAD/redirect response
  lengths explicit without reading asset bodies for HEAD.

- Standardize the agent PR workflow as `pr-to-ready`, retain
  `codex-to-complete` and `codex-to-ready` aliases, and add shared
  Codex, Claude, and Copilot implementer/reviewer instructions.


* Add the desktop document controller, archive writer leases, document options,
  coordinated import/quit handling, and macOS application packaging.
* Add the Gmail authorization developer preview and read-only Apple Mail cache
  comparison. Direct Gmail and Microsoft 365 ingestion remain unavailable.

* Tighten plug-in method contracts, native-window failure handling, and integrity
  version validation while adding complete ty and Pyright coverage.

* Require Ruff and Pylint, followed by ty and Pyright, before tests in
  `make check`, with locked development dependencies and ordered stages.

* Document the browser-driven pr-to-ready workflow, ten-minute review
  checks, signed Codex identity, and explicit human handoff for review loops.

* Make `refresh-index` observable and safe to interrupt: it now reports
  message-weighted verification/indexing progress bars with ETA, announces its
  Ctrl-C safety before work begins, and discards an incomplete replacement
  on **Ctrl-C**, retaining the existing search index. Its bounded all-core
  default (or two workers if core detection is unavailable) now parallelizes
  verified MBOX reads, SHA-256 checks, and MIME parsing
  while one ordered SQLite writer builds the replacement safely.
* Stop opening message links immediately. The message viewer now shows an
  allowed link destination in the bottom status bar on hover and requires an
  explicit **Open Link**, **Copy Link**, or **Ignore** choice on click.
* Make graphical searches complete across the full archival time span instead
  of favoring the newest 10,000 catalog rows. Probe at most 2,001 matches,
  display all sets up to 2,000, and automatically load larger remainders with
  a red background-search status. Remove manual result paging and show the
  complete search language with examples at startup and after an empty query.
* Add the rainbow-envelope identity to the Python GUI and create the Zola
  `envelope-rainbow` GitHub Pages site. The site links to project documents,
  curation resources, discussions, and tag-derived stable/beta release data.
  Add a pinned draft-release workflow modeled on bulk_extractor's signed-tag,
  source-artifact, checksum, and draft-publication flow.
* Add an OCR-engine-independent standalone printed-email PDF extractor. It
  streams page-addressable native text through Poppler, accounts for message
  and non-message pages, records PDF/page/policy and handwriting provenance,
  and atomically writes a standard derived MBOX without modifying the source.
  A focused real-PDF pytest compares the six-page SIPBADMIN fixture with its
  human-reviewed MBOX ground truth.
* Persist each ingest's typed progress and final statistics in its own
  atomically updated `status/ingest-*.json` operational BagIt tag file. Add a
  bottom GUI status line plus a singleton **Windows → Ingest** history window
  that displays every retained run and all configured worker threads without a
  catalog schema change.
* Preserve the read-only data-quality investigation as maintained scripts and
  documentation. Generated message exports and metadata evidence remain private
  ignored artifacts and are not retained in the repository.
* Treat complete `cur`/`new`/`tmp` Maildir structures and Apple Mail `.mbox`
  package chains as logical mailboxes while retaining every physical message
  file as provenance. Within Maildir, a structural single-message match yields
  to exactly one content parser, fixing envelope-prefixed messages that also
  match MBOX without using priority to hide genuine parser ambiguity. Mark
  Apple `[Gmail].mbox` observations as local Gmail caches and prefer a retained
  direct-provider observation in provenance displays when both exist.
* Rank address completions by deduplicated message count and then by the most
  recent matching message. Retain per-message suggestion dates so replacement
  and index maintenance recalculate recency correctly, while preserving the
  three-character threshold, 120 ms debounce, 20-result limit, and stale-query
  suppression in the graphical interface.
* Add read-only ingest for extensionless Emacs RMAIL Babyl files. Detection is
  based on the case-insensitive `BABYL OPTIONS:` header, and the streaming
  reader supports both LF and CRLF containers, falls back to visible headers
  when a record has no original-header block, and excludes Babyl labels and
  redundant visible-header blocks from reconstructed RFC 5322 messages.
* Compare `Date:` with a UTC-normalized, outlier-trimmed median of all valid
  `Received:` timestamps. Differences greater than two days use the computed
  date, store `received-median` in the catalog, and show a warning banner plus
  a subtle red message background in the graphical viewer. Add
  `--earliest-year` so an archive can reject earlier epoch-like header dates
  and use the same source/stream/path fallbacks; the default remains 1900.
* Add API-v1, manifest-discovered source and physical-file plug-ins. The loader
  validates every packaged and explicitly trusted `--plugin-dir` manifest
  before importing external code, rejects duplicate or ambiguous ownership,
  orders deterministically, and freezes both registries before inventory. The
  local source yields typed containers, delegates to MBOX, Babyl, EMLX, EML,
  Maildir, or external file generators, and returns typed mail objects without
  owning threads or status output. A timezone-aware source timestamp can retain
  undated provider mail with a documented `source-fallback` catalog tag. Gmail,
  IMAP, O365, Microsoft Exchange, and NUL-delimited stdin are explicit
  unavailable source stubs.
* Move local complete-file and MBOX-prefix SHA-256 behind source integrity
  controls. The framework persists append-only typed decisions and evidence;
  only completed checks can drive a later skip or resume. Provider version
  tokens and cursors are represented without being mislabeled as hashes. A
  separate archive-integrity adapter owns BagIt/Mailbag and `h1`/`h2`/`h3`
  initialization, checkpointing, and verification.
* Print every unrecognized input filename and reason once, and separately
  report unchanged containers skipped by source integrity. Add source-neutral
  cursors, provider containers, per-source concurrency limits, and a temporary
  deduplicated discovery snapshot. Stable inventories are verified before
  ClamAV; live providers are captured once; concurrency keys are fairly
  interleaved. Preserve per-container hierarchy/provenance, nullable numeric
  cursor projections, provider phases, and unknown-byte progress. Acceptance
  coverage runs a directory-loaded multi-account provider through common
  workers, status, ClamAV, catalog, hierarchy display, and canonical publication.
* Replace the unreleased development V1 catalog layout with source plug-in,
  work-ID, opaque-cursor, and typed source-integrity tables. Existing
  development archives using the earlier V1 layout are intentionally rejected
  and must be re-imported into a new archive directory.
* Suppress exact empty Eudora MBCP metadata stubs with a retained
  `source-metadata-excluded` observation, and unwrap narrowly recognized
  `From XXX` status containers so the nested RFC 5322 message supplies its
  actual sender and metadata.

### Checkout reconciliation — 2026-09-08

Recovered work from historical development checkouts:

- Read-only human-contact reports and archive-local filtering policies.
- Provider-stratified Apple Mail comparison and private, hash-verified h3 review exports.
- Experimental name/signature evidence extraction, kept separate from production matching.
- Bounded ClamAV subprocesses and confirmation for active, unknown, or mismatched attachments.
- Directory imports report partial EMLX records and continue with complete records.
- Wheel/sdist installation checks, website-build CI, and retained browser failure traces.

Contacts/geography GUI, live IMAP sources, and Refresh/Rebuild are documented
plans, not newly implemented features. No source mailbox or real archive is
changed by reconciliation or its fixture tests.

## Historical Windows delivery work (October 2026)

The initial Rust reader/MSIX prototype expanded into shared x64/ARM64 installed
acceptance, then the October 10 restoration selected the Python desktop. Python
consolidation added x64 private CPython, ClamAV, WinSparkle, standard Open,
Windows writer/publication fixes and native Close/Quit acceptance.
The earlier ARM64 package, Rust updater and frozen-executable recipes are
superseded. [RUST_GUI_EXPERIMENTS.md](RUST_GUI_EXPERIMENTS.md) retains the
historical revision/run evidence; [MSIX packaging](RELEASING.md#msix-packaging)
owns the current package and acceptance contract. Public signing preparation is
recorded above; neither these notes nor local tests establish hosted trust.
