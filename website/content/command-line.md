+++
title = "Command line"
description = "Create an archive, import mail, and search it with the ect command-line tools."
+++
<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

This page walks through the whole job from the command line: install the
tools, create an archive, import mail, and search it. It ends with a worked
example you can run on three made-up messages before you touch real mail.
The [command-line reference](https://github.com/simsong/email-collection-toolkit/blob/main/doc/CLI_REFERENCE.md)
lists every option, and `ect COMMAND --help` shows them too.

## 1. Install and check {#install}

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It
   provides Python 3.12 if you need it.
2. Install the tools and check the version:

   ```sh
   uv tool install 'git+https://github.com/simsong/email-collection-toolkit.git'
   ect --version
   ```

   To upgrade later, run `uv tool upgrade mailarchiver`.

Two parts are optional and installed separately. The desktop installers
include both.

- **Virus scanning** uses ClamAV. Install it, for example with
  `brew install clamav` on macOS or `sudo apt install clamav` on Debian and
  Ubuntu, then download the virus definitions with `ect update-definitions`.
  See [Antivirus](#antivirus) for what happens without it.
- **Outlook `.pst` and `.ost` files** need the
  [importer helpers](https://github.com/simsong/email-collection-toolkit/blob/main/doc/PST_IMPORTER.md).
  Every other format works without them.

### Command names

`ect` runs every operation as `ect COMMAND`. Three shortcuts do exactly the
same thing as their long forms:

| Shortcut | Same as |
| --- | --- |
| `ect-create` | `ect create` |
| `ect-import` | `ect import` |
| `ect-search` | `ect search` |

This page uses the `ect COMMAND` form throughout.

### Quoting

Put double quotes around a path that contains spaces, and single quotes around
a search that contains spaces or double quotes:

```sh
ect import --archive ~/Archives/sam.mailarchive "/Volumes/Backup Drive/Mail Export"
ect search --archive ~/Archives/sam.mailarchive --query 'subject:"annual report"'
```

The examples on this page use macOS and Linux shell syntax.

## 2. Create an archive {#create}

```sh
ect create ~/Archives/sam.mailarchive --owner sam@example.org
```

- The archive is a new or empty folder. `ect create` refuses a folder that
  already has anything in it, so it can never overwrite anything.
- Keep the archive outside the mail you are importing. Neither folder may
  contain the other. The mail you import is only read, never changed, so it
  can be on a read-only disk.
- `--owner` gives your own address, so that mail you sent is filed apart from
  mail you received. Repeat it for each address you have used, or give a rule
  such as `--owner 'sam*'`. The [owner rules](@/importing.md#your-own-addresses)
  are the same as in the application.

**Owner rules are required before the first import.** If you created the
archive without `--owner`, `ect import` stops with *Set owner include rules in
config.yaml or supply --owner-names-file before importing.* Put one rule per
line in a text file and add `--owner-names-file owners.txt` to that first
import. The rules are then saved in the archive's `config.yaml` and used for
later imports.

## 3. Import mail {#import}

```sh
ect import --archive ~/Archives/sam.mailarchive ~/Exports/old-laptop ~/Exports/takeout.mbox
```

Give any number of files and folders. Folders are searched all the way down.
`ect import` reads MBOX files (including Google Takeout), Maildir folders,
`.eml` files, Emacs RMAIL files, Apple Mail `.emlx` messages, and, with the
helpers, Outlook `.pst` and `.ost` files. Unrecognized files are listed and
skipped. [Importing](@/importing.md#what-you-can-import) has the details.

The command prints progress lines while it works, then a summary of messages
by year and the top senders and recipients. It does three things before it
returns:

1. **Saves each message** into the archive's MBOX files with checksums. This
   is the canonical copy of your mail.
2. **Processes the saved mail**: it extracts text and builds the search
   index. The search index and the SQLite databases are derived from the MBOX
   files and can always be rebuilt from them.
3. **Verifies the saved mail** and updates the checksum files.

When `ect import` finishes, the new mail is searchable. There is no separate
indexing step to run. (The `--defer-content` option skips step 2; finish that
later with `ect process --archive ~/Archives/sam.mailarchive`.)

### Antivirus

Scanning is on by default. A message ClamAV flags is kept, not deleted, in the
archive's `INFECTED1.mbox` and left out of search. If ClamAV or its
definitions are missing, the import still runs: it prints
*ClamAV startup failed*, keeps every message, and records a scanner error for
each one. To import without scanning on purpose, add `--no-scan`; the
messages are then recorded as explicitly not scanned rather than as scanner
errors. Outlook `.pst` and `.ost` files are the exception: their helper scans
while it reads, so those imports stop if ClamAV is missing. Install ClamAV or
add `--no-scan`. Messages are not rescanned later automatically.

### Stopping and resuming

Press Ctrl-C to stop. Everything saved up to the last completed message is
kept, and the command exits with status 130. To resume, run the same
`ect import` command again. It first finishes any saved work, then skips
source files whose size and modification time have not changed since the last
import. Messages already in the archive are never stored twice: a message
counts as a duplicate when its `Message-ID` and its exact bytes both match.
Run the command again whenever a source grows.

## 4. Search {#search}

```sh
ect search --archive ~/Archives/sam.mailarchive budget
```

Each result line starts with the message number, followed by the recipient,
sender, subject and date (in UTC). Search reads the archive without changing
it.

- Every word must match. Case and accents are ignored.
- Put a phrase in double quotes, and the whole search in single quotes:
  `'"annual report"'`.
- `from:`, `to:`, `cc:`, `bcc:` and `any:` match addresses; `subject:` matches
  subject text; `date:`, `before:` and `after:` take `YYYY-MM-DD` dates. See
  [Searching](@/searching.md#words-phrases-and-selectors) for the full syntax.
- `--query '...'` takes the whole search as one string, exactly as you would
  type it in the application's search box.
- Ten results are shown, newest first. `--limit 25` shows 25, and `--limit 0`
  shows all of them.
- With no search words, `ect search` lists the newest messages.

To read a message, give its number:

| Command | Shows |
| --- | --- |
| `ect search --archive ARCHIVE 42` | The main headers and the message text |
| `ect search --archive ARCHIVE --headers 42` | Every header, then the message text |
| `ect search --archive ARCHIVE --html 42` | The decoded HTML part |
| `ect search --archive ARCHIVE --mime 42` | The complete original message, exactly as stored |

Set `MAIL_ARCHIVE_DIR` to the archive's path to leave out `--archive`.

## 5. Verify and back up {#verify}

```sh
ect verify ~/Archives/sam.mailarchive
```

Run this when no import is running. It rereads all the mail and checks it
against the saved checksums, prints *Archive integrity verified.* and exits 0
when everything matches. Back up the whole archive folder. See
[Archive care](@/archive-care.md#back-up-and-verify).

## Worked example

This example uses three made-up messages and a throwaway folder. Run it in an
empty folder on macOS or Linux.

```sh
mkdir ect-demo && cd ect-demo && mkdir mail
cat > mail/sample.mbox <<'EOF'
From sam@example.org Mon Mar  4 09:15:00 2024
From: Sam Archivist <sam@example.org>
To: Alice Reviewer <alice@example.org>
Subject: Annual report draft
Date: Mon, 4 Mar 2024 09:15:00 -0500
Message-ID: <report-1@example.org>

Alice, the annual report draft is attached in spirit. The budget table
still needs the travel figures.

From alice@example.org Tue Mar  5 14:02:00 2024
From: Alice Reviewer <alice@example.org>
To: Sam Archivist <sam@example.org>
Subject: Re: Annual report draft
Date: Tue, 5 Mar 2024 14:02:00 -0500
Message-ID: <report-2@example.org>
In-Reply-To: <report-1@example.org>

Sam, travel figures added. The budget now balances.

From bob@example.net Fri Nov 15 08:30:00 2023
From: Bob Neighbor <bob@example.net>
To: Sam Archivist <sam@example.org>
Subject: Garden club meeting
Date: Fri, 15 Nov 2023 08:30:00 -0500
Message-ID: <garden-1@example.net>

The garden club meets Thursday. Bring seed catalogs.
EOF

ect create demo.mailarchive --owner sam@example.org
ect import --archive demo.mailarchive --no-scan mail
```

The import ends with this summary. Sam's own message is counted as sent, and
Sam's own address is left out of the top senders and recipients:

```text
  year    sent    received    people
------  ------  ----------  --------
  2023       0           1         2
  2024       1           1         2

top senders
sender               messages  first       last
-----------------  ----------  ----------  ----------
alice@example.org           1  2024-03-05  2024-03-05
bob@example.net             1  2023-11-15  2023-11-15

top recipients
recipient            messages  first       last
-----------------  ----------  ----------  ----------
alice@example.org           1  2024-03-04  2024-03-04
```

Now search. Messages are numbered in the order they were imported.

```console
$ ect search --archive demo.mailarchive budget
2 to:sam@example.org from:alice@example.org subject:Re: Annual report draft date:2024-03-05T19:02:00+00:00
1 to:alice@example.org from:sam@example.org subject:Annual report draft date:2024-03-04T14:15:00+00:00

$ ect search --archive demo.mailarchive '"annual report"'
(the same two messages)

$ ect search --archive demo.mailarchive from:alice@example.org
2 to:sam@example.org from:alice@example.org subject:Re: Annual report draft date:2024-03-05T19:02:00+00:00

$ ect search --archive demo.mailarchive subject:garden
3 to:sam@example.org from:bob@example.net subject:Garden club meeting date:2023-11-15T13:30:00+00:00

$ ect search --archive demo.mailarchive --query 'subject:"annual report" after:2024-03-04'
2 to:sam@example.org from:alice@example.org subject:Re: Annual report draft date:2024-03-05T19:02:00+00:00

$ ect search --archive demo.mailarchive --limit 1 budget
2 to:sam@example.org from:alice@example.org subject:Re: Annual report draft date:2024-03-05T19:02:00+00:00

$ ect search --archive demo.mailarchive 1
To: Alice Reviewer <alice@example.org>
From: Sam Archivist <sam@example.org>
Subject: Annual report draft
Date: Mon, 4 Mar 2024 09:15:00 -0500

Alice, the annual report draft is attached in spirit. The budget table
still needs the travel figures.
```

`ect search --archive demo.mailarchive --mime 2` prints message 2 exactly as
it was stored, including its `Message-ID` and `In-Reply-To` headers. Run the
`ect import` command again and it reports the unchanged file as skipped and
adds nothing. Delete the `ect-demo` folder when you are done.

## When something goes wrong

**No results.** `ect search` prints nothing and exits 0 when nothing matches.
Check that every word is really in the messages, since all of them must
match, and remove filters one at a time. Search does not match word stems, so
`report` does not find `reports`. Messages in `INFECTED1.mbox` are never
shown. Text inside attachments is not searched unless the archive was indexed
with `--index-attachments`, and text inside PDF and Office attachments is not
searchable yet.

**Processing not finished.** `ect processing-status --archive ARCHIVE` prints
counts of completed, pending and failed processing jobs. If `pending` is not
zero, for example after `--defer-content` or an interrupted import, run
`ect process --archive ARCHIVE` to finish. If the search index itself seems
wrong, `ect rebuild --archive ARCHIVE` rebuilds it and the catalog from the
saved mail. See [Rebuilding derived data](@/archive-care.md#rebuilding-derived-data).

**An import failed.** The error is printed when the command stops. Runs that
got as far as reading sources also leave a summary, including the failure, in
the archive's `status/ingest-*.json` files. Fix the cause and run the same
command again. That is always
safe: nothing already saved is stored twice. See
[Troubleshooting](@/troubleshooting.md).

## IMAP accounts

```sh
ect import --archive ~/Archives/sam.mailarchive --imap
```

The first run asks for the server, port, user name, and password or app
password, and stores the password in macOS Keychain or Windows Credential
Manager. Later runs download new mail from the saved accounts and exit.
Downloads are read-only and never mark mail as read.

| Command | Does |
| --- | --- |
| `ect import ... --imap --add-source` | Add another account |
| `ect import ... --imap --source ID --configure` | Change a saved account |
| `ect imap --archive ARCHIVE --check-credentials` | Test the saved password without downloading |
| `ect imap --archive ARCHIVE --source ID --set-password` | Replace a password after testing it |

Never put a password in a command, an environment variable, or a file. If the
connection drops, the download retries on its own. If it cannot reconnect, the
command exits with status 75; run it again when you are back online.

## Other commands

| Command | Does |
| --- | --- |
| `ect report --archive ARCHIVE --year 2024` | Message counts by year, sender, and recipient |
| `ect human-contacts --archive ARCHIVE` | Likely correspondents with dates and counts |
| `ect identities --archive ARCHIVE addresses` | List and edit name groupings |
| `ect processing-status --archive ARCHIVE` | Count finished and pending processing work |
| `ect process --archive ARCHIVE` | Finish or resume processing saved mail |
| `ect rebuild --archive ARCHIVE` | Rebuild catalog details and the search index from saved mail |
| `ect compare-apple-mail --apple-mail ~/Library/Mail --archive ARCHIVE` | Compare an Apple Mail cache with the archive |
| `ect extract-pdf-mail printed.pdf --output recovered.mboxrd` | Recover printed email from a PDF into a new MBOX for review |
| `ect gui --archive ARCHIVE` | Open the desktop application on an archive |

## Environment variables

Most people need none of these. Never put passwords in environment variables.

| Variable | Purpose |
| --- | --- |
| `MAIL_ARCHIVE_DIR` | Default archive when `--archive` is not given |
| `MAILARCHIVER_CLAMAV_LIBRARY` | Path to the ClamAV library |
| `MAILARCHIVER_CLAMAV_DATABASE` | Fixed virus-definition folder; turns off automatic updates |
| `MAILARCHIVER_CLAMAV_UPDATES` | Where downloaded virus definitions are kept |
| `MAILARCHIVER_FRESHCLAM` | Path to the ClamAV `freshclam` updater |
| `MAILARCHIVER_CLAMAV_CERTIFICATES` | Certificates for checking virus definitions |
| `SSL_CERT_FILE`, `SSL_CERT_DIR` | Extra trusted certificates for private IMAP servers |
