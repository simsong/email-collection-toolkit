<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Email Collection Toolkit

Email Collection Toolkit gathers email from old computers, backup drives, and
mail accounts into one archive that you can search today and still read decades
from now. It never changes the mail it reads. Messages are kept in standard MBOX
files inside a [BagIt](https://www.rfc-editor.org/rfc/rfc8493) /
[Mailbag](https://archives.albany.edu/mailbag/spec/) package, with SHA-256
checksums to detect damage and a record of where every message was found.

**Status: alpha.** It is safe to test with your email, and the archive format is
stable. Usability and performance are still being improved, so it is not yet
ready for production use. Feedback is welcome.

## What it reads

- MBOX files, including Google Takeout exports
- Maildir folders and `.eml` files
- Apple Mail messages
- Outlook `.pst` and `.ost` files
- Emacs RMAIL (Babyl) files
- IMAP accounts, including Gmail, read-only

## Install

**Desktop application:** download the signed installer for macOS (Apple
Silicon) or Windows (x64, which also runs on ARM) from the
[project website](https://simsong.github.io/email-collection-toolkit/), then
follow the [Quick start](https://simsong.github.io/email-collection-toolkit/quick-start/).
Python, the virus scanner and the Outlook readers are included. Windows also
needs the Microsoft Edge WebView2 Runtime, which most Windows 10 and 11
computers already have. The application updates itself with Sparkle on macOS
and WinSparkle on Windows; see
[Updates](https://simsong.github.io/email-collection-toolkit/archive-care/#updates).

**Command line:** install [uv](https://docs.astral.sh/uv/getting-started/installation/),
then:

```sh
uv tool install 'git+https://github.com/simsong/email-collection-toolkit.git'
ect create collection.mailarchive --owner sam@example.org
ect import --archive collection.mailarchive /path/to/exported-mail
ect search --archive collection.mailarchive budget
ect verify collection.mailarchive
```

The [command-line walkthrough](https://simsong.github.io/email-collection-toolkit/command-line/)
explains each step, the optional ClamAV and Outlook helpers, and what to do
when a search finds nothing, with a worked example on made-up mail.

Messages are stored in MBOX files, typically two per year: one for mail the
archive owner sent and one for mail received. Large years roll over into
additional numbered files.

## Goals

Email Collection Toolkit is preservation infrastructure for personal and research email
collections, not a mail client or a compliance appliance. Its goals are to:

* collect email from backup drives and active mail accounts into one long-term,
  deduplicated Mailbag archive whose standard MBOX and checksum files can be
  inspected with ordinary tools;
* provide one local search interface across decades of mail, regardless of the
  programs and providers that originally stored it;
* support creating redacted copies for confidentiality, donor, privacy, and
  public-release needs without modifying the original archived messages;
* maintain structured, rebuildable metadata for reproducible research reports
  about correspondents, timelines, threads, attachments, and where each message
  came from; and
* import mail from several programs, backup formats, or accounts into the same
  archive: Outlook `.pst`/`.ost`, Eudora, working IMAP client caches, MBOX, EML,
  Maildir, Apple Mail, Gmail exports, and read-only IMAP accounts.

“Plain-text archive” describes the standard, inspectable RFC 5322/MBOX
container. Binary attachments remain MIME-encoded so their original bytes are
preserved. Redaction and analysis outputs are derived products: they must be
recreatable and must never silently replace or rewrite canonical mail.

## Not yet available

- Text search inside PDF and Office attachments, including OCR of scans.
- Eudora-specific and general IMAP-cache importers.
- Gmail and Microsoft 365 sign-in without an app password (OAuth).
- IMAP account setup in the desktop application, and scheduled downloads.
- Redacted copies, richer research reports, and archive sorting/repacking.

## Documentation

- [User Manual](https://simsong.github.io/email-collection-toolkit/manual/):
  importing, searching, archive care, and troubleshooting.
- [Command line](https://simsong.github.io/email-collection-toolkit/command-line/):
  a step-by-step guide from install to search.
- [Command-line reference](doc/CLI_REFERENCE.md): every command and option.
- [Release notes](doc/RELEASE_NOTES.md): what changed in each version.
- [Developing](doc/DEVELOPING.md) and [Releasing](doc/RELEASING.md): building,
  testing, and publishing. The [documentation index](doc/README.md) covers how
  the archive works inside.

## Community

- **[ect-announce](https://groups.google.com/g/ect-announce)**: low-traffic
  announcements of new releases and changes that need an archive rebuild. Please join.
- **[ect-discuss](https://groups.google.com/g/ect-discuss)**: questions and
  discussion among users. Don't paste real email contents into posts.

No Google account? Email `ect-announce+subscribe@googlegroups.com` or
`ect-discuss+subscribe@googlegroups.com` and reply to the confirmation.
Report bugs in the
[issue tracker](https://github.com/simsong/email-collection-toolkit/issues), not on
the lists, and suggest features in the
[Community Forum](https://github.com/simsong/email-collection-toolkit/discussions).

## Copyright and licenses

Email Collection Toolkit is distributed under the [GNU GPL version 2 only](LICENSE).
Additional licenses are available from the copyright holder.

Original project material is covered by [COPYRIGHT](COPYRIGHT). Vendored and
separately licensed components are identified in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). [doc/LICENSING.md](doc/LICENSING.md)
explains the licensing choices, lists every bundled component, and gives the
license of each shipped package.
