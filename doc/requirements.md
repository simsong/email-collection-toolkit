<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Email Collection Toolkit requirements

These are the current behavior contracts. The linked subsystem files own the
details; this overview is an index, not a second feature changelog. A requirement
does not establish that every platform or release gate has passed.

| Subsystem | Scope |
| --- | --- |
| [Archive](requirements/ARCHIVE.md) | Canonical MBOX, hashes, deduplication, provenance and recovery |
| [Acquisition](requirements/ACQUISITION.md) | Read-only local/IMAP import, source support and importer boundaries |
| [Processing](requirements/PROCESSING.md) | Durable jobs, MIME extraction, identities and saved manual decisions |
| [Search](requirements/SEARCH.md) | Indexes, query semantics, dates and verified message display |
| [Desktop](requirements/DESKTOP.md) | Archive documents, windows, native UI and progress |
| [Scanning](requirements/SCANNING.md) | Embedded ClamAV, definitions, failure evidence and isolation |
| [Delivery](requirements/DELIVERY.md) | Installable commands, packaging, versions, signing and updates |
| [Validation](requirements/VALIDATION.md) | Fixtures, test gates, platform acceptance and corpus checks |

## Shared boundaries

- IMAP credential checks authenticate without mailbox access or archive writes;
  replacement passwords are tested before saving. The search window's IMAP
  authentication error offers Update IMAP Credentials. Account acquisition uses
  a saved per-account limit (default 8, range 1–15) and cancellable capacity backoff while retaining the
  full processing worker pool. Interrupted sessions retry with fresh TLS and
  epoch checks, retaining delivered UID state. Desktop connectivity failures wait
  for network sign-in and retest every 150 seconds until recovery or cancellation.
  CLI recovery exhaustion pauses safely. Protocol failures and private diagnostics
  retain their distinct handling, including malformed greetings and full CLI login
  diagnostics. IMAP verifies the declared body literal length and treats
  RFC822.SIZE disagreements as warnings.
  Expected configuration problems use actionable warnings without
  validator dumps or tracebacks. Retry classification precedes redaction; CLI backoff remains visible,
  console cancellation wakes discovery, and pending password validation blocks Escape. See [acquisition](requirements/ACQUISITION.md).

- Source files and accounts are read-only. Preserve message bytes except the
  documented IMAP CRLF-to-LF acquisition policy, with original wire provenance.
- Standard MBOX and SHA-256 manifests are the canonical preservation record.
  Search indexes are rebuildable; manual decisions, configuration and history
  require backups of the whole archive.
- Canonical writes use the [writer lease](implementation/ARCHIVE.md#writer-lock) and recoverable publication protocol.
  Interrupted work retains completed checkpoints; errors do not silently drop mail.
- ClamAV runs in owned workers. Detections and scanner failures retain messages
  and evidence; no resident service or manual-review gate is introduced.
- Jobs, windows and import progress follow actual work and change notifications.
  Source acquisition and saved-message processing run concurrently after mandatory
  ingest recovery, sharing one owner for database and canonical publication.
  Verified working inputs stay in place while processors read them. Cleanup
  preserves working objects whose bytes fail SHA-256 verification.
  Failure deadlines remain explicit; readiness must be observed.
  Native API replies use one-way delivery; lost Activity replies display an unknown
  outcome without retrying a command or marking the import failed.
  Desktop wake refreshes Activity, and route changes wake pending IMAP reconnects.
  Unfinished unknown-size acquisition reports ETA unavailable, including mixed
  local and remote runs. Source counts and dates exclude promoted attachments.
  IMAP run details show
  complete source downloads, IMAP INTERNALDATE UTC bounds and per-year coverage.
  Older IMAP history without download counts shows them as unavailable.
  Run history shows the producing application's launch version in parentheses
  after the timestamp, including failures. Older snapshots show it as unavailable.
  The per-year coverage table is sized to its contents.
  Worker activity updates keep four table columns fixed; task/source expands
  into the remaining width. See [desktop](requirements/DESKTOP.md).
- Pending GUI searches show progress without claiming no matches before
  completion. See [search](requirements/SEARCH.md).
- User commands are `ect`, `ect-create`, `ect-import` and `ect-search`. They invoke
  application code directly. Make is the developer build/test convenience layer.
- Versions come from `pyproject.toml`; launch/build provenance discloses local
  changes. Release publication and installed-platform acceptance have separate gates.
- Dependency security fixes cover the application, converter, optional research
  and Rust locks; ZIP acquisition must reject contradictory member headers.

## Documentation and evidence

Concurrency tests must synchronize with actual readiness and completion events,
retain bounded failure waits, and preserve durable-state assertions. Elapsed-time
guesses must not determine whether cancellation or crash checkpoints were reached.
Dragging diagnostics on macOS and Windows require `TEST_DRAGGING=1` and run only
for bug-report reproduction. Normal CI and releases leave it unset and report
omitted gesture coverage as skipped; deterministic export/fixity checks remain required.

[The user manual](https://simsong.github.io/email-collection-toolkit/manual/) explains workflows; [the command-line reference](CLI_REFERENCE.md)
owns installed command syntax. [Developing](DEVELOPING.md) covers
builds, tests and release recipes. Unimplemented work belongs to [plans](plans/README.md);
dated investigations belong to [history](history/README.md).

Change the owning subsystem requirement and implementation together. Validate
through the real authorized execution path and report the tested revision,
platform and remaining limits. [The toolkit audit](TOOLKIT_AUDIT.md),
[threading review](THREADING.md) and [timing audit](TIMING_AUDIT.md) retain their
review scopes and evidence; they are not blanket acceptance claims.

Shared storage primitives must pass Windows-targeted type checks as well as
native durability tests before installer publication. Windows shared-reader
replacement must satisfy the [archive contract](requirements/ARCHIVE.md).
Native filename buffers must own the complete UTF-16 string and its terminator.
Windows installer assembly must wait for native storage acceptance in the shared
installer workflow; a parallel CI result is not an assembly prerequisite.
