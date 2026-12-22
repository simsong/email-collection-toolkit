<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Contacts and geography design

**Planned design.** Current partial capabilities and limitations are identified below.

Implemented today: the read-only `ect human-contacts` CLI and its filtering
policy, and manual name grouping with `ect identities` (rename, merge and
affiliation decisions). The Contacts window, geographic database, updater, and
automatic identity resolution below are planned work, not shipped features.

## Planned Contacts window

A Contact is one normalized email address, not an automatically resolved person.
The proposed window displays first/last use and message counts, with a default
Meaningful filter. Use the existing [Contacts contract](../requirements/PROCESSING.md#catalog-derived-contacts)
for exact direct-correspondent semantics, evidence preservation and policy rules.
The CLI already provides that projection; its options live in the
[CLI reference](../CLI_REFERENCE.md#identities-and-contacts).

Future archive creation and File → Properties controls will maintain a reviewed
exact owner-address set for Contacts, separate from the include/exclude rules
that classify Sent mail. Name fragments cannot establish that owner predicate.
A later authoritative matcher may relate multiple Contacts to a Person without
replacing address observations; no matching engine is selected.

## Geographic evidence

Location evidence is append-only and provenance-bearing. A signature address,
city/state, ZCTA, or other contact-specific observation is **located**
evidence. A university domain or institution mapping is **affiliated**
evidence, never evidence of where an individual lives. The initial display
uses the latest credible location while preserving its source and observation
date. University mappings use only the institution's main campus.

The first United States search accepts a five-digit ZCTA such as `02139`, not a
three-digit ZIP prefix. The UI displays its city, state, and country beside the
input. A later place/radius search resolves a place centre to latitude and
longitude and applies straight-line distance; it is an estimate, not route
distance.

No per-contact public geocoding or domain-lookup service is used in this
phase. Geographic reference data is bulk-installed and refreshed locally. The
planned packaged application will include a seed US database with ZCTA, city, state,
country, and representative latitude/longitude for every available ZCTA. The
initial generator may derive it from the 2020 Census geography release. The
update pipeline may add university main-campus/domain data from downloaded
datasets; it does not infer location from arbitrary non-`.edu` domains.

## Storage and refresh

The installation-level reference database is shared by all archives:

| Platform | Directory |
|---|---|
| macOS | `~/Library/Application Support/Email Collection Toolkit/geography/` |
| Windows | `%LOCALAPPDATA%\\Email Collection Toolkit\\geography\\` |
| Linux | `$XDG_DATA_HOME/mailarchiver/geography/`, or `~/.local/share/mailarchiver/geography/` |

The planned `make geography-data` target will refresh this data. The future **Tools → Update Geo
Database** action invokes the same verified, atomic update path. Downloads
record source, release/version, retrieval date, and checksum before replacing a
local database.

An archive may optionally receive a read-only geography snapshot. The user may
also elect to load the user's geography from that snapshot rather than the
installation database. Copying is explicit: ordinary reference-data updates
never alter an archive.

## Database migration boundary

`archive.sqlite3`, `search.sqlite3`, and the installation geography database
have independent lifecycles. The archive catalog has no automatic migrations
today: unsupported schemas are rejected (see
[catalog migrations](ARCHIVE_EXTENSIONS.md#catalog-migrations-deferred)). If
migrations are added, they use Python-managed SQL with Flyway-style filenames,
an archive migration history and database version, applied in place,
transactionally where SQLite permits, with a backup/recovery plan.
Search remains disposable and is rebuilt rather than migrated. Geography
reference data has its own version and atomic replacement/update protocol. The
optional archive snapshot is migrated with the archive catalog, not with the
installation database.

This document is the contract for the Contacts/geography implementation work.
