<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Acquisition

**Planned work.** These requirements/designs are not current executable features.
Existing partial capabilities are identified explicitly. See the
[implementation overview](../implementation.md) for the current system.

## Per-archive sources and import modes

**Implemented:** each archive's `config.yaml` lists its sources:
`local_sources` (a directory or a single file, each with a stable `local-…` id
and an `enabled` flag) and `imap_sources` (saved IMAP accounts). Every local
import records its roots there. The search window's Sources tab shows them,
and **Rescan Imports…** imports every enabled source again: a known local file
whose size and modification time are unchanged since its last completed import
is not opened, hashed or parsed, and IMAP sources resume from their UID
checkpoints. This is an intentional performance tradeoff: a file changed while
keeping its size and modification time is not detected. **File → Revalidate
Archive** rereads the archive itself, not the sources. Passwords live only in
the operating-system credential store.

**Planned:**

* A full source rescan that ignores the size/modification-time shortcut,
  recomputes the SHA-256 of every local source file, and performs complete
  IMAP folder and UID reconciliation instead of relying on the incremental
  cursor. It stays message-idempotent, retains source observations, and never
  clears or recreates canonical mail. It is unrelated to `ect rebuild`, which
  rebuilds derived databases from already archived mail.
* Adding IMAP accounts from the desktop application (today the CLI adds them;
  the Sources tab can reconfigure them).
* OAuth sources whose `config.yaml` entry holds a credential reference, never
  a token, with system-browser authorization and the same secrets boundary.
  Noninteractive imports with missing credentials fail closed.

## Additional local source adapters

* Eudora ingest recognizes mailbox files together with their table-of-contents,
  attachment, and embedded-content conventions. It records which companion
  files were present and never treats an absent or stale index as proof that a
  message or attachment does not exist.
* Working IMAP client-cache ingest is an offline, read-only source distinct from
  live IMAP. It recognizes supported cache/profile layouts, records account and
  folder context when recoverable, and explicitly reports placeholders,
  evicted bodies, partial downloads, and detached parts. It does not contact a
  server unless the user separately configures and authorizes live IMAP ingest.
  A live Apple Mail cache is best-effort evidence rather than proof of complete
  provider acquisition. Complete `.emlx` records are accepted, known partial
  records are rejected, and a cache-completeness preflight must report partial
  records and attachment policy before a completeness claim. The observed
  machine-specific access boundary and preflight are maintained in
  [APPLE_MAIL_CACHE.md](../APPLE_MAIL_CACHE.md). Complete staged EMLX remains a
  local bridge when direct account authorization is unavailable; it is not
  provider-complete acquisition.

## Legacy missing-sender remediation

Remaining missing-sender remediation is staged: first identify each legacy
Eudora/MBOX dialect from container evidence and use its reliable boundaries or
content lengths so unescaped body lines beginning `From ` cannot create false
records. Then add explicitly tagged `Reply-To` or `Return-Path` identity
fallbacks only for structurally recovered messages; those fields describe a
route and must not silently masquerade as an ordinary author. Validate each
dialect by reingesting copied fixtures into a fresh archive and comparing
record counts, source offsets, logical identities, and canonical hashes before
any derivative archive is replaced.

## Planned remote sources

### Provider APIs

The later Gmail API adapter will use least-privilege OAuth where the required
raw-message read scope is available, paginate message IDs, fetch raw bytes and
labels, and record Gmail ID/thread ID/labels as provenance. Incremental Gmail
API sync stores the last successfully committed history checkpoint, with a
complete-list fallback when history has expired.

The existing [standalone IMAP adapter](../implementation/ACQUISITION.md#standalone-imap-cli)
already handles verified TLS and account-scoped UID/Gmail checkpoints; the
provider API design here does not change that implemented path.

The planned Gmail API `--days N` option would use `newer_than:Nd` on `messages.list`; `--after`
accepts an epoch for timezone-precise collection. Google Takeout is an MBOX
directory input. The program does not automate personal Takeout creation or
download and does not yet extract Takeout ZIP parts.

## Local adapter design

Each source package retains the physical origin of recovered companion content.
Layout-specific offline cache readers emit incomplete records for placeholders,
evicted bodies and detached parts; they never fall through to network fetches.
The formats and completeness contract are defined above under
[Additional local adapters](#additional-local-source-adapters).
