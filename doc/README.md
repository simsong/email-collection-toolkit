<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

# Documentation

This folder is for developers and maintainers. **The user guide is on the
[project website](https://simsong.github.io/email-collection-toolkit/manual/)**,
written from `website/content/`. Plans and dated investigations are kept
separate from instructions that apply today.

## Use the toolkit

- [User manual](https://simsong.github.io/email-collection-toolkit/manual/):
  quick start, importing, searching, archive care, command line and troubleshooting.
- [Command-line walkthrough](https://simsong.github.io/email-collection-toolkit/command-line/):
  install, create, import and search, step by step.
- [Command-line reference](CLI_REFERENCE.md): every command and option.
- [Gmail](GMAIL.md), [Microsoft 365](M365.md), and [Apple Mail caches](APPLE_MAIL_CACHE.md):
  acquisition paths and their completeness limits.
- [Customizable lists](CUSTOMIZABLE_DEFAULT_LISTS.md): owner rules and contact filters.
- [Release notes](RELEASE_NOTES.md): version history.
- [Licensing](LICENSING.md): project licenses and bundled components.

## Develop and maintain the toolkit

- [Developing](DEVELOPING.md): **start here.** Setup, repository layout,
  everyday commands, tests, benchmarks, Rust tools and all Make targets.
- [Releasing](RELEASING.md): versions, the release sequence, macOS signing
  recipes, Windows packaging, public signing and the installer checklist.
- [Testing](END_TO_END_TESTING.md) and [regression policy](REGRESSION.md): fixture
  safety, acceptance layers and corpus comparisons.
- [DevOps](DEVOPS.md): CI, release and website workflow triggers and gates.
- [macOS distribution](MACOS_DISTRIBUTION.md), [certificates](CERTIFICATE_MANAGEMENT.md)
  and [application updates](SPARKLE_UPDATES.md). Windows development, MSIX
  packaging and public signing are in [Releasing](RELEASING.md).
- [Antivirus](EMBEDDED_CLAMAV.md), [plugins](PLUGINS.md), and [data-quality tools](DATA_QUALITY_AUDIT.md).

## Understand the archive and implementation

- [Requirements](requirements.md) and [implementation](implementation.md):
  subsystem indexes and shared invariants.
- [Integrity format](INTEGRITY_CONTROLS.md): canonical message transformations,
  hashes, manifests and independent verification.
- [MBOX handling](MBOX_READING.md) and [date handling](DATE_HANDLING.md).
- [PST/OST importers](PST_IMPORTER.md) and [importer API](MCT_IMPORTER_API.md).
- [Threading](THREADING.md), [timing audit](TIMING_AUDIT.md), and [toolkit audit](TOOLKIT_AUDIT.md):
  implementation reviews and their validation boundaries.

## Plans, research and history

- [Plans](plans/README.md): unimplemented acquisition, archive, Contacts and OCR extensions.
- [Name-linkage research](research/name-matcher/README.md) and
  [research design](Name%20Resolution%20Record%20Linkage.md): methods and experiments.
- [Format/backend research](ON_DISK_MAIL_FORMATS.md) and
  [historical project direction](project_direction.md): research snapshots, not current feature inventories.
- [History](history/README.md): dated audits, comparisons and superseded decisions.
- [Retired Rust GUI](RUST_GUI_EXPERIMENTS.md): archive pointers only; maintained
  Rust importer and verification tools remain supported.

User instructions belong on the website; keep each command's full syntax in
the command-line reference. Build and test recipes belong in developer
documentation. Behavior changes update the owning requirement, implementation,
validation and website pages together. Historical evidence must retain its date
and scope.
