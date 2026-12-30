+++
title = "Website changelog"
description = "Changes to the Email Collection Toolkit website, separate from application releases."
+++
<!-- Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved. -->

## 2026-12-22

- Rewrite the Command line page as a step-by-step guide from installation to
  search: command names and quoting, owner rules, what an import does before it
  returns, antivirus choices, resuming, search filters and message views, a
  worked example on made-up mail with its expected output, and what to do when
  a search finds nothing or an import fails.
- Use the `ect COMMAND` form in every example and link the guide from the
  README, Quick start and the command-line reference.
- Correct Troubleshooting: Activity's button is **Continue**, and a missing
  scanner records a scanner error rather than "not scanned".

## 2026-11-30

- Add the ect-announce and ect-discuss mailing lists, with signup links on the
  home page and the Community page. Bug reports go to the issue tracker.

## 2026-11-23

- Make the website the user guide. Add Quick start, Archive care, Command line
  and Troubleshooting pages, and shorten Importing and Searching. The Advanced
  page is split among them; its old address redirects to Archive care.
- Explain that PDF, Office and scanned-document text search is planned, not
  available.

## 2026-11-08

- Replace Make-based user examples with installable `ect` commands for creation,
  local/IMAP import, search, processing and verification.
- Correct outdated Gmail and Windows importer guidance, remove the unimplemented
  source-registry walkthrough from current instructions, and redirect the retired
  OAuth registration page to supported Gmail acquisition paths.

- Explain that the toolkit is safe for alpha testing, with unchanged source mail
  and a stable archive file format; usability and performance still need work
  before production use.
- Explain local message verification and checksum saving during import finalization.
- Refresh synthetic search/import screenshots for alpha 60 after review repairs.

## 2026-11-07

- Refresh synthetic search/import screenshots for alpha 59 after timing repairs.
- Explain that warning banners stay expanded until manually collapsed or dismissed.


- Explain window-specific import notices and dismissible extra-file warnings.
  Refresh the synthetic search and import screenshots for alpha 57.

## 2026-11-04

- Label the homepage downloads as signed Windows and macOS installers and clarify
  that Windows installers run on x64 or ARM.

## 2026-10-30

- Remove the Windows certificate-trust notice and installation-guide links now
  that Windows installers are publicly signed. Keep direct platform downloads.


## 2026-10-12

- Add a User Manual index for Importing, Searching, Features, and Advanced.
  Replace Documentation with User Manual in the header and remove its Advanced link.
- Give Features the `/features/` address, retaining `/use-cases/` as a redirect.
- Use Email Collection Toolkit throughout the site, link homepage guides to the
  User Manual, and point workflow links directly to Features. Align community and
  support labels with the Help menu, clarify backup requirements, and replace the
  retired desktop migration plan with current Python desktop documentation.

## 2026-10-11

- Reconcile pages with the current source: the desktop is Python/pywebview on
  macOS and Windows (the compiled Dioxus/Tauri plan is retired), the macOS
  application reads PST/OST, and no Google authorization code remains.

## 2026-10-10

- Display separate static **Download Windows installer** and **Download macOS
  installer** buttons beside **Show all installers**, without platform detection
  or JavaScript. Keep unavailable-asset notices and application update preferences.

## 2026-10-08

- Derive static Mac and Windows installer buttons from complete public releases,
  label previews separately, and include Windows certificate-trust instructions.
  Historical Mac-only releases do not expose an absent Windows installer.

## 2026-09-17

- Reconcile local PST/OST support, partial Apple Mail handling, implemented
  processor GUI controls and backup requirements for manual identity data.

- Document the worldwide date-search window on Advanced, including the
  Boston example, Before/After boundaries, accepted date formats, and overlapping
  daily results. Link from Searching and describe role-aware name and date completion.

## 2026-09-16

- Add the plugin-system page and a graphic of the proposed container, message,
  and content processor DAGs, clearly distinguished from implemented plugins.

## 2026-09-10

- Make all banner lettering selectable HTML over text-free artwork, reflow it
  on small screens, and change the tagline to "Email has a history. Keep it".
  Keep sizing compatible without container-query units and preserve copyable
  word spacing across desktop and mobile layouts.
- Allow the local preview to restart and rebuild using its generated output directory.

- Replace the keyboard clipart with the supplied horizontal photograph, flow it
  below the story text, and credit Image Catalog on Flickr with its CC0 link.

- Restore the approved cover artwork with joined, diverging rainbow streaks,
  replacing the repeating rainbow arcs. Preserve the complete supplied banner
  and place readable introductory text and links below it.

- Complete the Email Collection Toolkit name and repository-link update.
- Add Searching, link the homepage capabilities and preservation standards,
  and show real search/import interfaces using synthetic mail.
- Replace the keyboard artwork with credited Wikimedia Commons clipart and
  old-brand Gmail captures with explicitly labeled setup illustrations.

## 2026-09-09

- Introduce the Email Collection Toolkit website identity and stacked-envelope
  application icons; preserve Gmail setup and Advanced navigation, responsive
  access, and equal personal and archival use cases. Validate Zola TOML before builds.

## 2026-09-08

- Keep all navigation links visible on narrow screens, including Gmail setup
  and Importing. Links wrap instead of being hidden according to their position.

## 2026-09-07

- Corrected the home page, curation workflow, and use cases to describe BagIt 1.0
  and Mailbag 1.0 as the native storage format of email archives, not a separate
  export format. The archive itself contains MBOX files, metadata, and SHA-256
  integrity information. This is a wording correction, not a storage-format change.
- Renamed the curation stage from "Export and verify" to "Verify and share."
- Added an [About page](@/about.md) with information about Simson Garfinkel,
  links to his website and GitHub profile, and a link to the project repository.
- Added this website changelog and linked it from About.

Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
