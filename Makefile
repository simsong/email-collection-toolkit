# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

.PHONY: benchmark-import benchmark-name-resolution benchmark-search check compare-apple-mail data-quality-audit data-quality-babyl-audit data-quality-summary extract-pdf-mail fixture-bagit fixture-e2e gui gui-smoke website-build-check website-check release-tag-check

# Windows reader uses x64 CPython and the same GUI as macOS. MSIX_TEST_CERT_PFX_BASE64
# supplies the pinned test key only to the explicit signer; never to the payload build.
.PHONY: test-python-reader msix-test test-msix msix-bundle
test-python-reader:
	uv run --locked pytest -q tests/test_python_reader.py tests/test_sqlite_paths.py

.PHONY: test-reader-welcome
test-reader-welcome:
	uv run --locked pytest -q e2e_tests/test_reader_welcome.py

.PHONY: test-windows-package-entry
test-windows-package-entry:
	uv run --locked pytest -q tests/test_python_desktop_package.py

.PHONY: test-python-reader-native
.PHONY: test-python-writer
.PHONY: test-updater-supervisor
.PHONY: test-windows-scanner
test-windows-scanner:
	uv run --locked pytest -q tests/test_windows_scanner.py tests/test_scanner.py::test_startup_deadline_reaps_worker

.PHONY: test-windows-updater
test-windows-updater:
	uv run --locked pytest -q tests/test_windows_updater.py

.PHONY: check-windows-update-feed
check-windows-update-feed:
	uv run --locked python scripts/win/check_update_feed.py

test-updater-supervisor:
	uv run --locked pytest -q tests/test_clamav_definitions.py -k owned_updater

.PHONY: test-definition-state
test-definition-state:
	uv run --locked pytest -q tests/test_clamav_definitions.py

# DEFINITIONS_DIRECTORY is a new explicit output, never an archive or user update store.
.PHONY: download-definitions test-definition-download
download-definitions:
	@test -n "$(DEFINITIONS_DIRECTORY)" || { echo 'Specify DEFINITIONS_DIRECTORY=/new/output/path'; exit 2; }
	uv run --locked ect update-definitions --directory "$(DEFINITIONS_DIRECTORY)"

test-definition-download:
	uv run --locked pytest -q tests/test_clamav_definitions.py tests/test_python_desktop_package.py tests/test_packaging.py tests/test_website_scripts.py

# Automatic refresh tests use local connectivity fixtures, never a public CDN.
# MAILARCHIVER_CLAMAV_DATABASE pins explicit test/development definitions.
.PHONY: test-definition-refresh
test-definition-refresh:
	uv run --locked pytest -q tests/test_clamav_refresh.py

# CI_DIAGNOSTICS enables fixture-only call/phase/stack evidence; its directory contains no archive.
CI_DIAGNOSTICS ?= 0
CI_DIAGNOSTICS_DIRECTORY ?= dist/ci-diagnostics
CI_DIAGNOSTICS_ARGS = $(if $(filter 1,$(CI_DIAGNOSTICS)),-p scripts.ci_diagnostics --ci-diagnostics-dir="$(CI_DIAGNOSTICS_DIRECTORY)" --capture=tee-sys)
test-python-writer:
	uv run --locked pytest -q --durations=20 $(CI_DIAGNOSTICS_ARGS) tests/test_application.py tests/test_writer_lock.py tests/test_plugin_configuration.py tests/test_portable_writer.py $(PYTEST_ARGS)

.PHONY: test-ci-diagnostics
test-ci-diagnostics: ruff
	uv run --locked pytest -q tests/test_ci_diagnostics.py

.PHONY: test-python-preservation
test-python-preservation:
	uv run --locked pytest -q tests/test_mboxrd.py tests/test_publication.py tests/test_sources.py tests/test_mbox_framing.py

# TEST_DRAGGING=1 opts into native pointer dragging only to reproduce a bug report; normally unset.
test-python-reader-native:
	uv run --locked python scripts/test_python_reader_native.py $(ARGS)

PYTHON_READER_SOURCES = src/mailarchiver/sqlite_paths.py src/mailarchiver/catalog.py \
	src/mailarchiver/gui_service.py src/mailarchiver/gui_processing.py src/mailarchiver/mailsearch.py src/mailarchiver/search_completion.py \
	scripts/check_archive_open.py tests/test_sqlite_paths.py tests/test_mailsearch.py tests/test_gui_service.py \
	src/mailarchiver/application.py src/mailarchiver/desktop_entry.py src/mailarchiver/desktop_platform.py \
	src/mailarchiver/reader_fixture.py src/mailarchiver/gui_app.py src/mailarchiver/gui_provenance.py \
	src/mailarchiver/mailbox_tree.py src/mailarchiver/search_selectors.py src/mailarchiver/plugin_configuration.py \
	src/mailarchiver/windows_storage.py src/mailarchiver/storage_sync.py src/mailarchiver/writer_lock.py src/mailarchiver/ingest_status.py \
	src/mailarchiver/windows_job.py src/mailarchiver/owned_command.py src/mailarchiver/clamav_definitions.py \
	src/mailarchiver/windows_scanner.py src/mailarchiver/scanner.py src/mailarchiver/libclamav.py src/mailarchiver/clamav_update.py tests/test_windows_scanner.py \
	src/mailarchiver/winsparkle.py src/mailarchiver/windows_update_feed.py src/mailarchiver/windows_update_preferences.py tests/test_windows_updater.py \
	scripts/win/check_update_feed.py scripts/website_screenshots.py scripts/check_runtime_licenses.py src/mailarchiver/processing/runtime.py \
	e2e_tests/test_ingest_verify.py tests/quit_probe.py tests/test_scanner.py tests/test_standalone_verify.py tests/test_clamav_definitions.py \
	src/mailarchiver/bagit.py src/mailarchiver/mbox.py src/mailarchiver/standalone_verify.py src/mailarchiver/sources.py \
	src/mailarchiver/__main__.py src/mailarchiver/processing/store.py src/mailarchiver/processing/production.py tests/test_application.py \
	tests/test_portable_writer.py tests/test_writer_lock.py \
	src/mailarchiver/pdf_mail.py src/mailarchiver/validation.py scripts/data_quality/analyze_archive.py \
	tests/test_mboxrd.py tests/test_publication.py tests/test_sources.py \
	scripts/test_python_reader_native.py scripts/win/test_windows_msix.py tests/test_python_reader.py \
	src/mailarchiver/windows_self_test.py scripts/update_appcast.py tests/test_python_desktop_package.py
.PHONY: check-python-reader-static
check-python-reader-static:
	$(MAKE) ruff
	PYTHONPATH="$(CURDIR)" uv run --locked pylint $(PYTHON_READER_SOURCES)
	uv run --locked ty check $(PYTHON_READER_SOURCES) --error-on-warning
	uv run --locked pyright $(PYTHON_READER_SOURCES) --warnings

msix-test: ruff runtime-license-check pst-importer mcti-scan pff-converter-bundle
	pwsh -NoProfile -File scripts/win/build_windows_msix.ps1 $(MSIX_ARGS)

# Explicit dependency download only: no service installation or host PATH changes.
.PHONY: prepare-windows-clamav
prepare-windows-clamav:
	pwsh -NoProfile -File scripts/win/prepare_clamav.ps1

test-msix:
	uv run --locked python scripts/win/test_windows_msix.py "$(MSIX_PACKAGE)" "$(MSIX_EVIDENCE)" --pst-fixture rust/mct-importer/tests/fixtures/mail.pst --ost-fixture tests/fixtures/pff/sample.ost

msix-bundle:
	pwsh -NoProfile -File scripts/win/bundle_test_msix.ps1 -InputDirectory "$(MSIX_PAYLOADS)" $(MSIX_ARGS)

# MSIX_PUBLISHER is the exact approved certificate subject; no private key is used.
.PHONY: verify-public-msix test-release-files
verify-public-msix:
	pwsh -NoProfile -File scripts/win/verify_public_msix.ps1 -Publisher "$(MSIX_PUBLISHER)"

test-release-files: ruff
	PYTHONPATH="$(CURDIR)/src:$(CURDIR)" uv run --locked pylint scripts/release_files.py tests/test_release_files.py
	uv run --locked ty check scripts/release_files.py tests/test_release_files.py --error-on-warning
	uv run --locked pyright scripts/release_files.py tests/test_release_files.py --warnings
	uv run --locked pytest -q tests/test_release_files.py
.PHONY: install-test-browser ocr-analyze ocr-experiment ocr-inventory ocr-profile ocr-run pylint run search summary-smoke test test-bagit test-data-quality
.PHONY: test-application test-e2e test-encoding test-gui test-headers test-mailsearch test-native-gui test-native-html-find test-pdf-mail test-plugins test-progress test-provenance test-rebuild test-website validation-aws-start validation-aws-start-all

.PHONY: test-apple-mail-compare
.PHONY: validation-fetch validation-list validation-prepare validation-run validation-run-all validation-sam-build validation-sam-deploy validation-sam-validate validation-test verify

.PHONY: addressbook-export test-addressbook-export

addressbook-export:
	uv run --locked python dev/addressbook-exporter.py $(ARGS)

test-addressbook-export: ruff
	uv run --locked pylint dev/addressbook-exporter.py tests/test_addressbook_exporter.py
	uv run --locked ty check dev/addressbook-exporter.py tests/test_addressbook_exporter.py --error-on-warning
	uv run --locked pyright dev/addressbook-exporter.py tests/test_addressbook_exporter.py --warnings
	uv run --locked pytest -q tests/test_addressbook_exporter.py

.PHONY: test-copyright build-sdist copyright-check runtime-license-check runtime-license-bundle
DIST_DIR ?= $(CURDIR)/dist

build-sdist: ruff copyright-check runtime-license-check
	uv build --sdist --out-dir "$(DIST_DIR)"

test-copyright:
	uv run --locked pytest -q tests/test_copyright.py

# Missing copyright notices warn without failing CI or release builds.
copyright-check:
	uv run python scripts/check_copyright.py

runtime-license-check:
	uv run python scripts/check_runtime_licenses.py

runtime-license-bundle:
	@test -n "$(LICENSE_OUTPUT)" || { echo 'usage: make runtime-license-bundle LICENSE_OUTPUT=/path/to/licenses'; exit 2; }
	uv run python scripts/check_runtime_licenses.py --output "$(LICENSE_OUTPUT)"

# CARGO selects Cargo; RUST_TARGET_DIR keeps compiled artifacts in this checkout.
# RUSTUP_TOOLCHAIN explicitly overrides the compiler selected by rust-toolchain.toml.
CARGO ?= cargo
RUST_EXE_SUFFIX := $(if $(filter Windows_NT,$(OS)),.exe,)
RUST_TARGET_DIR ?= $(CURDIR)/target
# Export Cargo's native override so nested Cargo checks use the same output tree.
export CARGO_TARGET_DIR := $(RUST_TARGET_DIR)
CARGO_RUN = $(CARGO)

.PHONY: test-pst pst-import pst-smoke rust-programs mdti-validator mcti-generator pst-importer mcti-scan pst-downloader pst-download pst-download-plan test-pst-downloader rust-toolchain rust-lock rust-fmt rust-check test-rust test-mime-transfer rust-smoke
rust-programs:
	$(CARGO_RUN) build --locked --release --workspace --bins

mdti-validator mcti-generator pst-importer pst-downloader mcti-scan archive-verifier:
	$(CARGO_RUN) build --locked --release --bin $@

rust-toolchain:
	rustc --version
	$(CARGO) --version

rust-lock:
	$(CARGO_RUN) update --workspace

rust-fmt:
	$(CARGO_RUN) fmt --all

rust-check:
	$(CARGO_RUN) workspace-check

test-mime-transfer:
	$(CARGO_RUN) test --locked -p mime-transfer

test-rust:
	$(CARGO_RUN) test --locked --workspace

.PHONY: test-archive-verifier
test-archive-verifier:
	$(CARGO_RUN) fmt --check -p archive-verifier
	$(CARGO_RUN) clippy --locked -p archive-verifier --lib -- -D warnings
	$(CARGO_RUN) test --locked -p archive-verifier --lib

export PST
.PHONY: pst-input-check
pst-input-check:
	@test -n "$$PST" || { echo "usage: make pst-import PST='/path/archive.pst' (or make pst-smoke PST=...)" >&2; exit 2; }
	@test -f "$$PST" -a -r "$$PST" || { printf 'PST must be a readable file: %s\n' "$$PST" >&2; exit 2; }

# MAILARCHIVER_PST_ACTIVITY_FILE optionally creates a private eight-byte work snapshot;
# the application sets its own per-run path. Existing paths are never overwritten.
pst-import: pst-input-check
	@$(MAKE) --no-print-directory pst-importer >&2
	@"$(RUST_TARGET_DIR)/release/pst-importer$(RUST_EXE_SUFFIX)" $(ARGS) -- "$$PST"

test-pst:
	$(CARGO_RUN) test --locked --test pst

pst-smoke: pst-input-check
	@$(MAKE) --no-print-directory rust-programs >&2
	bash -o pipefail -c '"$(RUST_TARGET_DIR)/release/pst-importer$(RUST_EXE_SUFFIX)" -- "$$PST" | "$(RUST_TARGET_DIR)/release/mdti-validator$(RUST_EXE_SUFFIX)"'

rust-smoke: rust-programs
	bash -o pipefail -c '"$(RUST_TARGET_DIR)/release/mcti-generator$(RUST_EXE_SUFFIX)" "$(or $(COUNT),10)" | "$(RUST_TARGET_DIR)/release/mdti-validator$(RUST_EXE_SUFFIX)"'

.PHONY: sync-dependencies test-reconciliation distribution-check name-matcher-observations h3-ambiguous-review

sync-dependencies:
	uv sync

# After a version bump: refresh the main lock and the research lock, which pins the
# editable mailarchiver version (tests/test_lockfiles.py checks they agree).
.PHONY: lock
lock:
	uv lock
	uv lock --project research/name-matcher

# Refresh only the alerted packages and their required dependencies in every environment.
.PHONY: security-lock
security-lock:
	uv lock --upgrade-package pylint --upgrade-package setuptools
	uv lock --project converters/pff --upgrade-package pylint --upgrade-package setuptools
	uv lock --project research/name-matcher --upgrade-package brotli --upgrade-package brotlicffi --upgrade-package setuptools
	$(CARGO_RUN) update -p zip

test-reconciliation:
	uv run pytest -q tests/test_contacts.py tests/test_contact_filtering.py tests/test_name_matcher_research.py tests/test_apple_mail_compare.py tests/test_scanner.py

distribution-check:
	uv run python scripts/check_distribution.py

name-matcher-observations:
	@test -n "$(ARCHIVE)" -a -n "$(OUTPUT)" || { echo 'usage: make name-matcher-observations ARCHIVE=/path/to/archive OUTPUT=/path/to/evidence.sqlite3'; exit 2; }
	uv run python -m scripts.name_matcher.build_observations --archive "$(ARCHIVE)" --output "$(OUTPUT)" $(ARGS)

h3-ambiguous-review:
	uv run ect h3-review $(ARGS)

SPARKLE_VERSION ?= 2.10.0
SPARKLE_DIR ?= $(CURDIR)/.tools/sparkle/$(SPARKLE_VERSION)
SPARKLE_DOWNLOAD_DIR ?= $(CURDIR)/.tools/sparkle/downloads
SPARKLE_ARCHIVE := $(SPARKLE_DOWNLOAD_DIR)/Sparkle-$(SPARKLE_VERSION).tar.xz
SPARKLE_URL := https://github.com/sparkle-project/Sparkle/releases/download/$(SPARKLE_VERSION)/Sparkle-$(SPARKLE_VERSION).tar.xz
SPARKLE_SHA256 := c2bf58aa8387266ac179357b1415d6f2635f044da8be41042af32425dae6da0c
PLAYWRIGHT_INSTALL_ARGS ?= chromium
NATIVE_GUI_ARTIFACT_DIR ?= $(CURDIR)/.tmp/native-gui-diagnostics
AUDIT_OUTPUT ?= $(CURDIR)/.tmp/data-quality-audit
VALIDATION_DATA_DIR ?= $(CURDIR)/data
VALIDATION_CONFIG_DIR ?= $(CURDIR)/validation/datasets
VALIDATION_SAM_CONFIG ?= validation/samconfig.toml
OCR_OUTPUT ?= $(CURDIR)/ocr-text
OCR_WORKERS ?= 4
OCR_ENGINES ?= native,ocrmypdf,tesseract
OCR_INVENTORY_ARGS ?=
OCR_RUN_ARGS ?=

.PHONY: check check-static check-tests lint ruff types ty pyright
# Recursive recipes preserve stage ordering even with make -j.
# TMPDIR can isolate disposable test files and their shared writer guard from a live app.
check:
	$(MAKE) check-static
	$(MAKE) check-tests

check-static:
	$(MAKE) lint
	$(MAKE) types
	$(MAKE) rust-check
	$(MAKE) test-clamav-rust
	$(MAKE) copyright-check
	$(MAKE) runtime-license-check

check-tests:
	$(MAKE) test
	$(MAKE) test-e2e
	$(MAKE) website-check

# Quick tier for ordinary CI pushes: every test except those marked `slow` (real
# antivirus/IMAP/PST runs, whole-import end-to-end and recovery modules, and the
# Rust corpus import). Release candidates ([release-ci]) and [full-ci] run check-tests.
.PHONY: check-quick check-quick-tests test-quick
check-quick:
	$(MAKE) check-static
	$(MAKE) check-quick-tests

check-quick-tests:
	$(MAKE) test-quick
	uv run pytest -q -m "not slow" --browser chromium --tracing=retain-on-failure e2e_tests $(PYTEST_ARGS)
	$(MAKE) website-check

test-quick: pst-importer mcti-scan pff-converter
	uv run pytest -q -m "not slow" --durations=20 $(PYTEST_ARGS)

lint:
	$(MAKE) ruff
	$(MAKE) pylint

ruff:
	git ls-files -z --cached --others --exclude-standard -- '*.py' '*.pyi' | \
		xargs -0 uv run --locked ruff check --config pyproject.toml

types:
	$(MAKE) ty
	$(MAKE) pyright

ty:
	uv run --locked ty check --error-on-warning
	uv run --locked ty check converters/pff/src converters/pff/tests converters/pff/entry.py --error-on-warning

pyright:
	uv run --locked pyright --warnings
	uv run --locked --project converters/pff pyright --project converters/pff --warnings

.PHONY: syntax-check
syntax-check:
	uv run python -m compileall -q src scripts tests e2e_tests

.PHONY: sparkle-tools sparkle-keys
sparkle-tools:
	@mkdir -p "$(SPARKLE_DOWNLOAD_DIR)"
	@test -f "$(SPARKLE_ARCHIVE)" || curl --fail --location --output "$(SPARKLE_ARCHIVE)" "$(SPARKLE_URL)"
	@printf '%s  %s\n' "$(SPARKLE_SHA256)" "$(SPARKLE_ARCHIVE)" | shasum -a 256 -c -
	@if test -e "$(SPARKLE_DIR)"; then \
		test -x "$(SPARKLE_DIR)/bin/generate_keys" -a -x "$(SPARKLE_DIR)/bin/sign_update" || { echo "incomplete Sparkle tools directory: $(SPARKLE_DIR)" >&2; exit 1; }; \
	else \
		mkdir -p "$(SPARKLE_DIR)"; \
		tar -xJf "$(SPARKLE_ARCHIVE)" --strip-components=1 -C "$(SPARKLE_DIR)"; \
		test -x "$(SPARKLE_DIR)/bin/generate_keys" -a -x "$(SPARKLE_DIR)/bin/sign_update"; \
	fi
	uv run --locked python scripts/sparkle_bundle.py "$(SPARKLE_ARCHIVE)" "$(SPARKLE_DIR)"

sparkle-keys: sparkle-tools
	"$(SPARKLE_DIR)/bin/generate_keys"

.PHONY: update-appcast
update-appcast: sparkle-tools
	@test -n "$(ARCHIVE)" -a -n "$(RELEASE_TAG)" -a -n "$(RELEASE_URL)" || { echo 'usage: make update-appcast ARCHIVE=/path/to/image.dmg RELEASE_TAG=v1.0.0 RELEASE_URL=https://example.invalid/image.dmg'; exit 2; }
	@test -x "$(SPARKLE_DIR)/bin/sign_update" || { echo 'run make sparkle-tools before update-appcast'; exit 2; }
	PYTHONPATH="$(CURDIR)/src:$(CURDIR)" uv run --locked --group packaging python scripts/update_appcast.py --appcast "$(or $(APPCAST),website/static/updates/mac/appcast.xml)" --archive "$(ARCHIVE)" --tag "$(RELEASE_TAG)" --url "$(RELEASE_URL)" --signer "$(SPARKLE_DIR)/bin/sign_update" $(if $(WINDOWS_ARCHIVE),--windows-archive "$(WINDOWS_ARCHIVE)" --windows-url "$(WINDOWS_RELEASE_URL)")

# WINDOWS_ARCHIVE/WINDOWS_RELEASE_URL identify the tested MSIX enclosure.
# APPCAST selects the feed copy; candidate identity comes from pyproject.toml.
.PHONY: release-files release-candidate-base release-candidate-feed release-package-check
release-files:
	uv run --locked python scripts/release_files.py stage
release-candidate-base:
	uv run --locked python scripts/release_files.py base --appcast "$(APPCAST)"
release-candidate-feed:
	uv run --locked --group packaging python scripts/release_files.py sign --appcast "$(APPCAST)"
release-package-check: dmg
	@set -eu; set -- dist/*.dmg; test "$$#" -eq 1; case "$$1" in *_UNSIGNED.dmg) exit 1;; esac; $(MAKE) notarize-dmg DMG="$$1"; $(MAKE) test-dmg DMG="$$1"

.PHONY: release-appcast-base
# RELEASE_TAG is the candidate tag; APPCAST is the output copy of the prior feed.
# GITHUB_REPOSITORY selects the release source and GH_TOKEN authorizes API reads.
release-appcast-base:
	@test -n "$(RELEASE_TAG)" -a -n "$(APPCAST)" || { echo 'usage: make release-appcast-base RELEASE_TAG=v1.2.3 APPCAST=/path/to/base.xml' >&2; exit 2; }
	bash scripts/fetch_release_appcast.sh "$(RELEASE_TAG)" "$(APPCAST)"

.PHONY: sign-historical-appcast
# This local migration requires SPARKLE_ED25519_PRIVATE_KEY_BASE64 for feed
# signing; Apple Developer ID/notary credentials are used by release jobs only.
# Native trust checks ignore DEVELOPER_DIR, TOOLCHAINS, SDKROOT, and
# CODESIGN_ALLOCATE so inherited Apple toolchain overrides cannot redirect them.
# Sparkle signer subprocesses exclude unrelated release secrets.
sign-historical-appcast: sparkle-tools
	@test "$(RELEASE_TAG)" = v1.0.0a10 || { echo 'this reviewed migration supports only RELEASE_TAG=v1.0.0a10' >&2; exit 2; }
	@test -n "$(DMG)" -a -n "$(APPCAST)" -a -n "$(OUTPUT)" || { echo 'usage: make sign-historical-appcast RELEASE_TAG=v1.0.0a10 DMG=/path/to/original.dmg APPCAST=/path/to/downloaded/appcast.xml OUTPUT=/path/to/new-signed-appcast.xml'; exit 2; }
	@test -f "$(DMG)" -a -r "$(DMG)" -a -f "$(APPCAST)" -a -r "$(APPCAST)" || { echo 'DMG and appcast inputs must be readable files' >&2; exit 2; }
	PYTHONPATH="$(CURDIR)/src:$(CURDIR)" uv run --locked --group packaging python scripts/sign_historical_appcast.py --appcast "$(APPCAST)" --archive "$(DMG)" --output "$(OUTPUT)" --tag "$(RELEASE_TAG)" --signer "$(SPARKLE_DIR)/bin/sign_update"

.PHONY: dmg dmg-signed notarize-dmg list-signatures check-release test-dmg preview-dmg self-test self-test-gui test-packaging
dmg: python-dmg

.PHONY: python-dmg
python-dmg: ruff syntax-check sparkle-tools pst-importer mcti-scan pff-converter-bundle
	uv run --group packaging python scripts/build_macos.py $(if $(SIGNING_IDENTITY),--signing-identity "$(SIGNING_IDENTITY)") $(ARGS)

# APPLE_CERTIFICATE_P12_BASE64 and APPLE_CERTIFICATE_PASSWORD import the
# Developer ID identity on hosted release runners; local builds use Keychain.
# Use the first valid Developer ID Application identity in the Keychain search list.
dmg-signed: SIGNING_IDENTITY ?= $(shell /usr/bin/security find-identity -v -p codesigning | awk '/"Developer ID Application: / {print $$2; exit}')
dmg-signed:
	@test -n "$(strip $(SIGNING_IDENTITY))" -a "$(strip $(SIGNING_IDENTITY))" != '-' || { echo 'No Developer ID Application identity selected. Run make list-signatures or set SIGNING_IDENTITY.' >&2; exit 2; }
	$(MAKE) dmg ARGS='$(ARGS) --signing-identity "$(SIGNING_IDENTITY)"'

# APPLE_NOTARY_KEY_ID, APPLE_NOTARY_ISSUER_ID, and
# APPLE_NOTARY_PRIVATE_KEY_BASE64 authenticate Apple's notarization service.
notarize-dmg:
	@test -n "$(DMG)" || { echo 'usage: make notarize-dmg DMG=/path/to/Email-Collection-Toolkit.dmg'; exit 2; }
	uv run --group packaging python scripts/build_macos.py --notarize-dmg "$(DMG)"

list-signatures:
	/usr/bin/security find-identity -v -p codesigning

check-release: ruff syntax-check $(if $(DMG),,python-dmg)
ifneq ($(strip $(DMG)),)
	uv run --group packaging python scripts/build_macos.py --check-release --test-dmg "$(DMG)" $(ARGS)
else
	@set -eu; set -- dist/*.dmg; test "$$#" -eq 1; uv run --group packaging python scripts/build_macos.py --check-release --test-dmg "$$1" $(ARGS)
endif

test-dmg:
	@test -n "$(DMG)" || { echo 'usage: make test-dmg DMG=/path/to/Email-Collection-Toolkit.dmg'; exit 2; }
	uv run --group packaging python scripts/build_macos.py --test-dmg "$(DMG)"

# Internal migration check: exercise the same authenticated read-only mount.
.PHONY: test-mounted-dmg
test-mounted-dmg:
	@test -n "$(DMG)" -a -n "$(MOUNT)" || { echo 'usage: make test-mounted-dmg DMG=/path/to/image.dmg MOUNT=/mounted/image'; exit 2; }
	uv run --group packaging python scripts/build_macos.py --test-mounted-dmg "$(MOUNT)" --source-dmg "$(DMG)" $(if $(HISTORICAL_TAG),--historical-tag "$(HISTORICAL_TAG)",)

preview-dmg: ruff
	@test -n "$(DMG)" || { echo 'usage: make preview-dmg DMG=/path/to/Email-Collection-Toolkit.dmg'; exit 2; }
	uv run --group packaging python scripts/build_macos.py --preview-dmg "$(DMG)"

self-test:
	uv run python scripts/desktop_entry.py --self-test $(ARGS)

self-test-gui:
	uv run ect gui --self-test-gui $(ARGS)

test-packaging:
	uv run --group packaging pytest -q tests/test_packaging.py tests/test_macos_signing.py tests/test_self_test.py

.PHONY: test-self-test
test-self-test: ruff
	PYTHONPATH="$(CURDIR)" uv run --locked pylint src/mailarchiver/self_test.py scripts/build_macos.py tests/test_self_test.py
	uv run --locked ty check src/mailarchiver/self_test.py scripts/build_macos.py tests/test_self_test.py --error-on-warning
	uv run --locked pyright src/mailarchiver/self_test.py scripts/build_macos.py tests/test_self_test.py --warnings
	uv run --locked pytest -q tests/test_self_test.py tests/test_packaging.py

.PHONY: test-signing
test-signing: ruff
	PYTHONPATH="$(CURDIR)" uv run --locked pylint scripts/macos_signing.py scripts/build_macos.py scripts/update_appcast.py tests/test_macos_signing.py
	uv run --locked ty check scripts/macos_signing.py scripts/build_macos.py scripts/update_appcast.py tests/test_macos_signing.py --error-on-warning
	uv run --locked pyright scripts/macos_signing.py scripts/build_macos.py scripts/update_appcast.py tests/test_macos_signing.py --warnings
	uv run --locked pytest -q tests/test_macos_signing.py tests/test_website_scripts.py

.PHONY: test-sparkle-signing
test-sparkle-signing: sparkle-tools ruff
	uv run --locked --group packaging pytest -q tests/test_sparkle_signing.py

.PHONY: test-update-presentation
test-update-presentation:
	$(MAKE) lint
	$(MAKE) types
	uv run --locked --group packaging pytest -q tests/test_sparkle_signing.py tests/test_gui_service.py tests/test_clamav_definitions.py
	uv run --locked --group packaging pytest -q --browser chromium e2e_tests/test_update_notes.py e2e_tests/test_clamav_about.py

.PHONY: sparkle-probe test-updates
sparkle-probe: sparkle-tools ruff
	uv run --locked --group packaging python scripts/sparkle_probe.py $(ARGS)

test-updates: ruff
	uv run --locked pytest -q tests/test_updates.py tests/test_writer_lock.py tests/test_application.py tests/test_clamav_definitions.py tests/test_website_scripts.py

compare-apple-mail:
	uv run ect compare-apple-mail --apple-mail "$(HOME)/Library/Mail" --archive "$(HOME)/mail-archive" $(ARGS)

data-quality-audit:
	@test -n "$(ARCHIVE)" || { echo 'usage: make data-quality-audit ARCHIVE=/path/to/mailbag EARLY_SOURCE=/path/to/source'; exit 2; }
	@test -n "$(EARLY_SOURCE)" || { echo 'usage: make data-quality-audit ARCHIVE=/path/to/mailbag EARLY_SOURCE=/path/to/source'; exit 2; }
	@echo "Writing private data-quality evidence under $(AUDIT_OUTPUT)"
	@mkdir -p "$(AUDIT_OUTPUT)"
	uv run python scripts/data_quality/analyze_archive.py --archive "$(ARCHIVE)" --early-source "$(EARLY_SOURCE)" --output "$(AUDIT_OUTPUT)"

data-quality-babyl-audit:
	@test -n "$(EARLY_SOURCE)" || { echo 'usage: make data-quality-babyl-audit EARLY_SOURCE=/path/to/source'; exit 2; }
	@echo "Writing private Babyl evidence under $(AUDIT_OUTPUT)"
	@mkdir -p "$(AUDIT_OUTPUT)"
	uv run python scripts/data_quality/audit_babyl.py --source "$(EARLY_SOURCE)" --output "$(AUDIT_OUTPUT)"

benchmark-name-resolution:
	uv run python scripts/benchmark_name_resolution.py

# Import throughput on a deterministic synthetic corpus; appends to
# benchmarks/import/results.jsonl. BENCH_MB sets corpus size (default 50),
# BENCH_LABEL tags the row, BENCH_WORKERS overrides --workers.
BENCH_MB ?= 50
benchmark-import:
	uv run python scripts/benchmark_import.py --megabytes $(BENCH_MB) $(if $(BENCH_LABEL),--label "$(BENCH_LABEL)") $(if $(BENCH_WORKERS),--workers $(BENCH_WORKERS))

# End-to-end desktop search latency on an existing archive, opened read-only;
# appends to benchmarks/search/results.jsonl. BENCH_ARCHIVE (required) names the
# archive, BENCH_QUERIES the words (default gandalf), BENCH_LABEL tags the row.
# Fails if a latency goal is missed.
BENCH_QUERIES ?= gandalf
benchmark-search:
	@test -n "$(BENCH_ARCHIVE)" || { echo "set BENCH_ARCHIVE=/path/to/archive"; exit 2; }
	uv run python scripts/benchmark_search.py --check --archive "$(BENCH_ARCHIVE)" $(if $(BENCH_LABEL),--label "$(BENCH_LABEL)") $(BENCH_QUERIES)

data-quality-summary:
	@test -d "$(AUDIT_OUTPUT)" || { echo "missing audit output directory: $(AUDIT_OUTPUT)"; exit 2; }
	uv run python scripts/data_quality/summarize_evidence.py "$(AUDIT_OUTPUT)"

fixture-bagit:
	uv run python tests/generate_bagit_fixture.py tests/data/three-message-mailbag

fixture-e2e:
	uv run python e2e_tests/generate_corpus.py e2e_tests/data/source

extract-pdf-mail:
	uv run ect extract-pdf-mail $(ARGS)

pylint:
	uv run --locked pylint src tests e2e_tests scripts conftest.py
	uv run --locked --project converters/pff pylint --rcfile=pyproject.toml converters/pff/src converters/pff/tests converters/pff/entry.py

.PHONY: create import test-cli
# ARCHIVE is a new destination; ARGS supplies owner rules or import options.
create:
	uv run --locked ect-create "$(ARCHIVE)" $(ARGS)

import:
	uv run --locked ect-import --archive "$(ARCHIVE)" $(ARGS)

test-cli:
	uv run --locked pytest -q tests/test_cli.py

# Real invalid-config fixtures verify concise CLI warnings, readable GUI history and private diagnostics.
.PHONY: test-config-diagnostics
test-config-diagnostics: ruff
	uv run --locked pytest -q tests/test_archive_config.py tests/test_cli.py::test_configuration_failure_prints_repair_message tests/test_cli.py::test_installation_configuration_failure_stays_concise_in_console_and_history tests/test_gui_processing.py::test_history_labels_preserve_saved_imap_locators tests/test_gui_processing.py::test_invalid_configuration_warns_without_error_trace tests/test_gui_service.py tests/test_plugin_configuration.py tests/test_ingest_diagnostics.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py $(PYTEST_ARGS)

# Preserve producer launch versions across metadata updates and old failure-history reads.
.PHONY: test-ingest-version
test-ingest-version: ruff
	uv run --locked pytest -q tests/test_build_info.py::test_about_keeps_launch_version_after_installed_metadata_changes tests/test_progress.py tests/test_ingest_diagnostics.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py $(PYTEST_ARGS)

run:
	uv run ect $(ARGS)

search:
	uv run ect-search $(ARGS)

verify:
	@test -n "$(ARCHIVE)" || { echo 'usage: make verify ARCHIVE=/path/to/mailbag'; exit 2; }
	uv run ect verify "$(ARCHIVE)"

summary-smoke:
	@printf '%s\n' 'During verification, the archiver reads every canonical MBOX file without changing it. It checks BagIt payload and tag manifests, Mailbag metadata, and every declared complete-MBOX, raw-message, and semantic-message digest. Derived SQLite search data can be regenerated from canonical MBOX files. A failure is reported for investigation rather than repaired automatically.' | uv run ect summarize

# __PYVENV_LAUNCHER__ is set internally for the signed macOS development bundle;
# PYTHONEXECUTABLE is removed from that child environment to preserve the active venv.
gui:
	uv run python scripts/run_gui.py $(ARGS)

.PHONY: test-build-identity
test-build-identity: ruff
	uv run --locked pytest -q tests/test_build_info.py
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_verify.py::test_about_window_displays_version_disk_and_warnings

.PHONY: test-processor-graph
test-processor-graph: ruff
	uv run --locked pytest -q tests/test_processor_graph.py tests/test_processing.py
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_verify.py::test_processor_graph_renders_registry_and_retries_busy_archive e2e_tests/test_ingest_verify.py::test_about_window_displays_version_disk_and_warnings

.PHONY: matcher-prototype test-matcher-prototype
matcher-prototype:
	uv run --locked python scripts/matcher_prototype.py $(ARGS)

test-matcher-prototype: ruff
	uv run --locked pylint scripts/matcher_prototype.py e2e_tests/test_matcher_prototype.py
	uv run --locked ty check scripts/matcher_prototype.py e2e_tests/test_matcher_prototype.py --error-on-warning
	uv run --locked pyright scripts/matcher_prototype.py e2e_tests/test_matcher_prototype.py --warnings
	uv run --locked pytest -q --browser chromium --tracing=retain-on-failure e2e_tests/test_matcher_prototype.py

gui-smoke: test-native-gui

# Native focus/menu checks require a logged-in, unlocked desktop.
.PHONY: test-native-application
test-native-application: ruff
	MAILARCHIVER_NATIVE_APPLICATION_E2E=1 uv run pytest -q e2e_tests/test_ingest_verify.py::test_native_application_lifecycle

# Reuse the native opt-in for menu/confirmation replay against actual synthetic canonical mail.
.PHONY: test-native-rebuild
test-native-rebuild: ruff
	MAILARCHIVER_NATIVE_APPLICATION_E2E=1 uv run --locked pytest -q e2e_tests/test_ingest_verify.py::test_native_curator_rebuilding

.PHONY: check-archive-open
check-archive-open:
	@test -n "$(ARCHIVE)" || { echo 'usage: make check-archive-open ARCHIVE=/path/to/archive'; exit 2; }
	uv run --locked python scripts/check_archive_open.py "$(ARCHIVE)"

# RELEASES_JSON is public GitHub release/asset metadata, not credentials.
# RELEASE_TAG optionally requires a complete published release before site deployment.
.PHONY: website-release-data
website-release-data:
	@test -n "$(RELEASES_JSON)" || { echo 'usage: make website-release-data RELEASES_JSON=/path/to/public-releases.json'; exit 2; }
	uv run --locked python scripts/update_site_releases.py --output website/data/releases.toml --releases-json "$(RELEASES_JSON)" $(if $(RELEASE_TAG),--require-complete-tag "$(RELEASE_TAG)")

website-check:
	uv run python scripts/check_website.py

.PHONY: website-preview
WEBSITE_PREVIEW_PORT ?= 1111
website-preview:
	zola --root website serve --interface 127.0.0.1 --port $(WEBSITE_PREVIEW_PORT) --output-dir "$(CURDIR)/.tmp/website-preview" --force

# Run rendered manual links and release-metadata cases after CI provisions Zola.
.PHONY: website-download-check
website-download-check:
	@command -v zola >/dev/null || { echo 'Zola is required for rendered download validation'; exit 2; }
	uv run --locked pytest -q tests/test_website_scripts.py::test_manual_index_links_to_built_guides tests/test_website_scripts.py::test_static_platform_downloads_render_without_javascript
	uv run --locked pytest -q --browser chromium e2e_tests/test_website_downloads.py

website-build-check: website-check
	zola --root website build --output-dir "$(CURDIR)/.tmp/website-check" --force

release-tag-check:
	@test -n "$(GITHUB_REF_NAME)" || { echo 'usage: make release-tag-check GITHUB_REF_NAME=v1.2.3'; exit 2; }
	PYTHONPATH=src uv run --no-project --with packaging --python '>=3.12' python scripts/release_tag.py --tag "$(GITHUB_REF_NAME)" $(ARGS)

.PHONY: check-appcast
check-appcast:
	@test -n "$(APPCAST)" || { echo 'usage: make check-appcast APPCAST=path [RELEASE_TAG=v1.2.3]'; exit 2; }
	PYTHONPATH=src uv run --no-project --with pycryptodomex==3.23.0 --python '>=3.12' python scripts/check_appcast.py "$(APPCAST)" $(if $(RELEASE_TAG),--tag "$(RELEASE_TAG)",) $(ARGS)

.PHONY: test-workflow-gates
test-workflow-gates:
	uv run --locked pytest -q tests/test_website_scripts.py tests/test_macos_signing.py

test: pst-importer mcti-scan pff-converter test-pff-converter
	uv run pytest -q --durations=20 $(PYTEST_ARGS)

.PHONY: archive-verifier verify-database test-import-e2e test-corpus-import update-corpus-expectations
# ARCHIVE selects the quiescent archive; verification never repairs it.
verify-database: archive-verifier
	@test -n "$(ARCHIVE)" || { echo 'usage: make verify-database ARCHIVE=/path/to/archive'; exit 2; }
	"$(RUST_TARGET_DIR)/release/archive-verifier$(RUST_EXE_SUFFIX)" "$(ARCHIVE)"

# uv supplies the application Python executable; all test assertions run in Rust.
# MAILARCHIVER_CLAMAV_* retain their existing scanner meanings (README.md).
test-import-e2e:
	uv run --locked $(CARGO_RUN) test --locked -p archive-verifier --test imports -- --ignored --skip update_corpus_expectations

test-corpus-import:
	uv run --locked $(CARGO_RUN) test --locked -p archive-verifier --test imports complete_corpus_import -- --ignored --exact

update-corpus-expectations:
	uv run --locked $(CARGO_RUN) test --locked -p archive-verifier --test imports update_corpus_expectations -- --ignored --exact --nocapture

test-application:
	uv run pytest -q tests/test_application.py tests/test_writer_lock.py tests/test_loopback.py

.PHONY: test-quit test-native-quit
test-quit: ruff
	uv run --locked pytest -q tests/test_quit.py tests/test_quit_writes.py tests/test_quit_processing.py tests/test_quit_import.py tests/test_application.py tests/test_gui_processing.py tests/test_updates.py tests/test_publication.py

# MAILARCHIVER_NATIVE_GUI_E2E enables real macOS windows in the disposable quit probe.
test-native-quit: ruff
	MAILARCHIVER_NATIVE_GUI_E2E=1 uv run --locked pytest -q tests/test_quit.py::test_native_quit_during_status_polling

# Disposable native window checks SDK replies; browser faults check visible loss handling.
.PHONY: test-native-replies
test-native-replies: ruff
	uv run --locked pylint src/mailarchiver/native_javascript.py src/mailarchiver/desktop_platform.py tests/test_native_javascript.py e2e_tests/native_reply_probe.py e2e_tests/test_ingest_diagnostics.py
	uv run --locked ty check src/mailarchiver/native_javascript.py src/mailarchiver/desktop_platform.py tests/test_native_javascript.py e2e_tests/native_reply_probe.py e2e_tests/test_ingest_diagnostics.py --error-on-warning
	uv run --locked pyright src/mailarchiver/native_javascript.py src/mailarchiver/desktop_platform.py tests/test_native_javascript.py e2e_tests/native_reply_probe.py e2e_tests/test_ingest_diagnostics.py --warnings
	MAILARCHIVER_NATIVE_GUI_E2E=1 uv run --locked pytest -q tests/test_native_javascript.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py $(PYTEST_ARGS)

test-apple-mail-compare:
	uv run pytest -q tests/test_apple_mail_compare.py

test-e2e:
	$(MAKE) test-import-e2e
	uv run pytest -q --browser chromium --tracing=retain-on-failure e2e_tests $(PYTEST_ARGS)

test-encoding:
	uv run pytest -q tests/test_encoding.py

test-native-gui:
	MAILARCHIVER_NATIVE_GUI_ARTIFACT_DIR="$(NATIVE_GUI_ARTIFACT_DIR)" MAILARCHIVER_NATIVE_GUI_E2E=1 uv run pytest -q e2e_tests/test_ingest_verify.py::test_native_search_ui_smoke

test-native-html-find:
	@test "$$(uname)" = Darwin || { echo 'test-native-html-find requires macOS'; exit 1; }
	MAILARCHIVER_NATIVE_GUI_ARTIFACT_DIR="$(NATIVE_GUI_ARTIFACT_DIR)" MAILARCHIVER_NATIVE_HTML_FIND_E2E=1 uv run pytest -q e2e_tests/test_ingest_verify.py::test_native_html_find_smoke

test-pdf-mail:
	@command -v pdftotext >/dev/null || { echo 'test-pdf-mail requires Poppler pdftotext'; exit 1; }
	uv run pytest -q tests/test_pdf_mail.py

test-bagit:
	uv run pytest -q tests/test_bagit.py tests/test_standalone_verify.py

test-data-quality:
	uv run pytest -q tests/test_data_quality_scripts.py

test-mailsearch:
	uv run pytest -q tests/test_mailsearch.py

# IMAP_ARGS supplies standalone CLI arguments; no password environment variable is supported.
.PHONY: imap test-imap test-imap-auth
imap:
	uv run --locked ect imap $(IMAP_ARGS)

# Pytest starts/stops loopback TLS IMAP, seeds three INBOX messages, and checks CLI/GUI search.
# The fixture sets FQDN=localhost so server greetings never query host DNS.
test-imap:
	uv run --locked pytest -q tests/test_imap.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_imap_pause.py $(PYTEST_ARGS)

# Authenticate to disposable TLS servers; check diagnostics, vault updates and the real password form.
test-imap-auth:
	uv run --locked pytest -q tests/test_imap.py tests/test_gui_processing.py::test_history_labels_preserve_saved_imap_locators -k 'login_rejections or server_echoed or credentials_only or gui_replacement or connection_cap or connection_backoff or connection_limit or shared_cli_login or history_labels_preserve_saved_imap_locators' $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_imap_pause.py -k 'password or connection_backoff' $(PYTEST_ARGS)

# Quiet legacy timeout presentation and real pause/Resume traffic-light rendering.
# MAILARCHIVER_TEST_DEADLINE_SCALE lengthens test failure deadlines on slow hosts (Windows default 3).
.PHONY: test-timeout-presentation
test-timeout-presentation: ruff
	uv run --locked pytest -q tests/test_gui_processing.py tests/test_imap.py::test_network_pause_does_not_hide_finalization_failure $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py e2e_tests/test_imap_pause.py $(PYTEST_ARGS)

# Regression acceptance for Macroscope's Unicode folder, report and phone findings.
.PHONY: test-macroscope-fixes
MACROSCOPE_FIX_SOURCES = src/mailarchiver/imap_protocol.py src/mailarchiver/processing/phones.py scripts/name_matcher/evaluate.py tests/imap_fixture.py tests/test_imap.py tests/test_processing.py tests/test_name_linkage_experiments.py
test-macroscope-fixes: ruff
	PYTHONPATH="$(CURDIR):$(CURDIR)/tests" uv run --locked pylint --source-roots="$(CURDIR)" $(MACROSCOPE_FIX_SOURCES)
	uv run --locked ty check $(MACROSCOPE_FIX_SOURCES) --error-on-warning
	uv run --locked pyright $(MACROSCOPE_FIX_SOURCES) --warnings
	uv run --locked pytest -q tests/test_imap.py tests/test_processing.py tests/test_name_linkage_experiments.py $(PYTEST_ARGS)
.PHONY: test-natural-search
test-natural-search:
	uv run --locked pytest -q tests/test_search_text.py tests/test_mailsearch.py tests/test_search.py tests/test_search_completion.py tests/test_gui_service.py

test-name-resolution:
	uv run pytest -q tests/test_name_resolution_benchmark.py tests/test_name_matcher_research.py

test-gui:
	uv run pytest -q tests/test_gui_service.py tests/test_search_completion.py

.PHONY: test-archive-status
test-archive-status:
	uv run --locked pytest -q --browser chromium e2e_tests/test_archive_status.py

test-provenance:
	uv run pytest -q tests/test_catalog.py tests/test_sources.py

test-rebuild:
	uv run pytest -q tests/test_rebuild.py tests/test_end_to_end.py::test_rebuild_excludes_quarantine_mailboxes_from_search tests/test_end_to_end.py::test_rebuild_interrupt_retains_prior_databases

.PHONY: test-ingest-recovery
test-ingest-recovery:
	uv run --locked pytest -q tests/test_ingest_recovery.py tests/test_end_to_end.py::test_clamav_startup_failure_records_error_and_continues

.PHONY: test-source-coordination
SOURCE_COORDINATION_CHECK_FILES = src/mailarchiver/future_coordinator.py src/mailarchiver/__main__.py \
	src/mailarchiver/processing/runtime.py src/mailarchiver/processing/production.py src/mailarchiver/processing/store.py tests/test_future_coordinator.py
SOURCE_COORDINATION_TESTS ?= tests/test_future_coordinator.py tests/test_progress.py tests/test_end_to_end.py tests/test_ingest_recovery.py tests/test_sources.py tests/test_source_integrity.py tests/test_imap.py tests/test_quit_import.py
test-source-coordination: ruff
	uv run --locked pylint $(SOURCE_COORDINATION_CHECK_FILES)
	uv run --locked ty check $(SOURCE_COORDINATION_CHECK_FILES) --error-on-warning
	uv run --locked pyright $(SOURCE_COORDINATION_CHECK_FILES) --warnings
	uv run --locked pytest -q $(SOURCE_COORDINATION_TESTS)

.PHONY: test-concurrent-imap
# CONCURRENT_IMAP_TESTS optionally narrows Python regressions after a fixture repair.
CONCURRENT_IMAP_TESTS ?= tests/test_imap.py tests/test_progress.py tests/test_ingest_recovery.py tests/test_processing.py tests/test_processing_objects.py tests/test_future_coordinator.py tests/test_quit_import.py
test-concurrent-imap: ruff
	$(MAKE) pylint
	$(MAKE) types
	uv run --locked pytest -q $(CONCURRENT_IMAP_TESTS) $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py $(PYTEST_ARGS)

test-headers:
	uv run pytest -q tests/test_message.py tests/test_search.py

test-progress:
	uv run pytest -q tests/test_progress.py tests/test_sources.py

# Live source/saved-mail progress and worker pools; shared by Windows acceptance.
.PHONY: test-ingest-progress-service test-ingest-progress
test-ingest-progress-service: ruff
	$(MAKE) test-progress
	uv run --locked pytest -q tests/test_ingest_recovery.py::test_cli_saved_content_uses_worker_pool_and_preserves_search_and_bytes tests/test_ingest_recovery.py::test_saved_message_count_waits_for_body_and_attachment_tasks

# Full progress acceptance adds the browser case already run by test-gui-processing.
test-ingest-progress: test-ingest-progress-service
	uv run --locked pytest -q --browser chromium e2e_tests/test_gui_processing.py::test_processing_history_shows_jobs_instead_of_zero_source_progress

.PHONY: test-interrupt
test-interrupt:
	uv run --locked pytest -q tests/test_progress.py tests/test_end_to_end.py::test_interrupt_stops_cleanly


test-website:
	uv run pytest -q tests/test_website_scripts.py

.PHONY: test-website-navigation
test-website-navigation:
	uv run pytest -q --browser chromium e2e_tests/test_website_navigation.py

test-plugins:
	uv run pytest -q tests/test_plugin_loader.py tests/test_source_integrity.py tests/test_archive_integrity.py

validation-list:
	@echo "Listing validation datasets configured in $(VALIDATION_CONFIG_DIR)"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" list

validation-fetch:
	@test -n "$(DATASET)" || { echo 'usage: make validation-fetch DATASET=dataset-id'; exit 2; }
	@echo "Downloading and fixity-recording validation dataset $(DATASET) under $(VALIDATION_DATA_DIR)"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" fetch "$(DATASET)"

validation-prepare:
	@test -n "$(DATASET)" || { echo 'usage: make validation-prepare DATASET=dataset-id'; exit 2; }
	@echo "Safely extracting and preprocessing validation dataset $(DATASET) under $(VALIDATION_DATA_DIR)"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" prepare "$(DATASET)"

validation-run:
	@test -n "$(DATASET)" || { echo 'usage: make validation-run DATASET=dataset-id'; exit 2; }
	@echo "Acquiring, preprocessing, ingesting, independently verifying, and packaging $(DATASET)"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" run "$(DATASET)"

validation-run-all:
	@echo "Running every enabled public validation dataset locally and sequentially"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" run-all

validation-test:
	uv run pytest -q tests/test_validation.py tests/test_validation_launcher.py

validation-sam-build:
	@echo "Building the validation EC2 launcher SAM application"
	sam build --template-file validation/template.yaml

validation-sam-validate:
	@echo "Validating the validation EC2 launcher SAM template"
	sam validate --lint --template-file validation/template.yaml

validation-sam-deploy: validation-sam-build
	@test -f "$(VALIDATION_SAM_CONFIG)" || { echo "Create ignored $(VALIDATION_SAM_CONFIG) from validation/samconfig.example.toml"; exit 2; }
	@echo "Deploying the long-lived validation control plane; the configured output bucket remains external"
	sam deploy --config-file "$(VALIDATION_SAM_CONFIG)"

validation-aws-start:
	@test -n "$(DATASET)" || { echo 'usage: make validation-aws-start DATASET=dataset-id STACK=stack-name'; exit 2; }
	@test -n "$(STACK)" || { echo 'usage: make validation-aws-start DATASET=dataset-id STACK=stack-name'; exit 2; }
	@echo "Launching one self-terminating EC2 worker for validation dataset $(DATASET)"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" aws-start "$(DATASET)" --stack "$(STACK)"

validation-aws-start-all:
	@test -n "$(STACK)" || { echo 'usage: make validation-aws-start-all STACK=stack-name'; exit 2; }
	@echo "Launching one independent self-terminating EC2 worker for every enabled validation dataset"
	uv run ect validation --config-dir "$(VALIDATION_CONFIG_DIR)" --data-dir "$(VALIDATION_DATA_DIR)" aws-start-all --stack "$(STACK)"

install-test-browser:
	uv run playwright install $(PLAYWRIGHT_INSTALL_ARGS)


ocr-inventory:
	@test -n "$(ARCHIVE)" || { echo 'usage: make ocr-inventory ARCHIVE=/path/to/mailbag'; exit 2; }
	@echo "Reading PDF attachments without modifying $(ARCHIVE)"
	@echo "Writing private, resumable experiment data under $(OCR_OUTPUT)"
	uv run python scripts/ocr_experiment.py inventory --archive "$(ARCHIVE)" --output "$(OCR_OUTPUT)" $(OCR_INVENTORY_ARGS)

ocr-profile:
	@test -f "$(OCR_OUTPUT)/documents.jsonl" || { echo "missing OCR inventory: $(OCR_OUTPUT)/documents.jsonl"; exit 2; }
	@echo "Profiling every unique PDF without changing it"
	uv run python scripts/ocr_experiment.py profile --output "$(OCR_OUTPUT)" --workers "$(OCR_WORKERS)"

ocr-analyze:
	@test -f "$(OCR_OUTPUT)/documents.jsonl" || { echo "missing OCR inventory: $(OCR_OUTPUT)/documents.jsonl"; exit 2; }
	@echo "Scanning every available text result for OCR artifacts and email-like structure"
	uv run python scripts/ocr_experiment.py analyze --output "$(OCR_OUTPUT)" --engines "$(OCR_ENGINES)"

ocr-run:
	@test -f "$(OCR_OUTPUT)/documents.jsonl" || { echo "missing OCR inventory: $(OCR_OUTPUT)/documents.jsonl"; exit 2; }
	@echo "Running OCR engines: $(OCR_ENGINES)"
	@echo "Each successful engine result is a separate text file; source PDFs are never rewritten."
	uv run python scripts/ocr_experiment.py run --output "$(OCR_OUTPUT)" --engines "$(OCR_ENGINES)" --workers "$(OCR_WORKERS)" $(OCR_RUN_ARGS)

ocr-experiment: ocr-inventory ocr-run

.PHONY: test-writer-lock
test-writer-lock:
	uv run pytest -q tests/test_writer_lock.py

.PHONY: website-icons
website-icons:
	uv run python -m scripts.render_website_icons

.PHONY: website-screenshots
website-screenshots:
	uv run --group dev python -m scripts.website_screenshots $(ARGS)

.PHONY: website-gmail-illustrations
website-gmail-illustrations:
	uv run --group dev python -m scripts.gmail_setup_illustrations

.PHONY: test-envelopes
.PHONY: test-mboxrd
test-mboxrd:
	uv run --locked pytest -q tests/test_mboxrd.py tests/test_envelopes.py tests/test_standalone_verify.py tests/test_publication.py tests/test_sources.py tests/test_pdf_mail.py tests/test_data_quality_scripts.py tests/test_validation.py

test-envelopes:
	uv run pytest -q tests/test_envelopes.py tests/test_sources.py tests/test_publication.py tests/test_standalone_verify.py tests/test_ingest_diagnostics.py tests/test_mbox_framing.py \
		tests/test_end_to_end.py::test_parser_failure_records_source_identity_and_failed_run

.PHONY: test-startup test-native-setup
test-startup:
	uv run pytest -q tests/test_application.py e2e_tests/test_startup.py --browser chromium

test-native-setup:
	MAILARCHIVER_NATIVE_SETUP_E2E=1 uv run pytest -q e2e_tests/test_startup.py -k native

.PHONY: test-file-drag
# TEST_DRAGGING=1 additionally runs native macOS dragging diagnostics; normally unset.
test-file-drag:
	uv run --locked pytest -q tests/test_file_drag.py

.PHONY: test-owner-rules
test-owner-rules: ruff
	uv run pytest -q tests/test_owner_rules.py tests/test_gui_service.py tests/test_application.py

.PHONY: processor test-processors
processor:
	uv run --locked ect processor $(ARGS)

test-processors: ruff
	uv run --locked pylint src/mailarchiver/processing src/mailarchiver/plugin_configuration.py tests/test_processing.py tests/test_plugin_configuration.py
	uv run --locked ty check src/mailarchiver/processing src/mailarchiver/plugin_configuration.py tests/test_processing.py tests/test_plugin_configuration.py --error-on-warning
	uv run --locked pyright src/mailarchiver/processing src/mailarchiver/plugin_configuration.py tests/test_processing.py tests/test_plugin_configuration.py --warnings
	uv run --locked pytest -q tests/test_processing.py tests/test_plugin_configuration.py tests/test_catalog.py

.PHONY: test-cli-processors
test-cli-processors: ruff pst-importer
	uv run --locked pytest -q tests/test_cli_processing.py tests/test_future_coordinator.py tests/test_search_completion.py

.PHONY: test-rollover
test-rollover: ruff
	uv run --locked pytest -q tests/test_rollover.py tests/test_publication.py tests/test_mboxrd.py

.PHONY: test-mime-limits
test-mime-limits: ruff
	uv run --locked pytest -q tests/test_mime_limits.py tests/test_cli_processing.py tests/test_gui_processing.py

# PST corpus acquisition is opt-in; ordinary checks never contact corpus servers.
PST_DOWNLOAD_ARGS ?=
pst-download: pst-downloader
	"$(RUST_TARGET_DIR)/release/pst-downloader$(RUST_EXE_SUFFIX)" $(PST_DOWNLOAD_ARGS)

pst-download-plan: pst-downloader
	"$(RUST_TARGET_DIR)/release/pst-downloader$(RUST_EXE_SUFFIX)" --dry-run $(PST_DOWNLOAD_ARGS)

test-pst-downloader:
	$(CARGO_RUN) test --locked -p pst-downloader

.PHONY: test-pff
test-pff: pst-importer mcti-scan pff-converter test-pff-converter
	uv run --locked pytest -q --durations=20 $(CI_DIAGNOSTICS_ARGS) tests/test_pff_source.py tests/test_cli_processing.py tests/test_plugin_loader.py tests/test_source_integrity.py $(PYTEST_ARGS)

.PHONY: test-gui-processing
.PHONY: test-search-placeholder
test-search-placeholder: ruff
	uv run --locked pylint e2e_tests/test_gui_processing.py
	uv run --locked ty check e2e_tests/test_gui_processing.py --error-on-warning
	uv run --locked pyright e2e_tests/test_gui_processing.py --warnings
	uv run --locked pytest -q --browser chromium e2e_tests/test_gui_processing.py::test_searching_does_not_claim_there_are_no_messages $(PYTEST_ARGS)

.PHONY: test-worker-columns
test-worker-columns: ruff
	uv run --locked pylint e2e_tests/test_gui_processing.py
	uv run --locked ty check e2e_tests/test_gui_processing.py --error-on-warning
	uv run --locked pyright e2e_tests/test_gui_processing.py --warnings
	uv run --locked pytest -q --browser chromium e2e_tests/test_gui_processing.py::test_worker_columns_stay_fixed_during_status_changes $(PYTEST_ARGS)

.PHONY: test-worker-preferences test-native-worker-preferences
test-worker-preferences: ruff
	uv run --locked pytest -q tests/test_worker_preferences.py tests/test_updates.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_worker_preferences.py $(PYTEST_ARGS)

# MAILARCHIVER_NATIVE_APPLICATION_E2E enables disposable, visible macOS preference acceptance.
test-native-worker-preferences: ruff
	MAILARCHIVER_NATIVE_APPLICATION_E2E=1 uv run --locked pytest -q e2e_tests/test_worker_preferences.py -k native $(PYTEST_ARGS)

IDENTITY_SEARCH_CHECK_FILES = src/mailarchiver/name_entities.py src/mailarchiver/gui_processing.py src/mailarchiver/gui_app.py \
	src/mailarchiver/gui_service.py src/mailarchiver/mailsearch.py src/mailarchiver/search_selectors.py \
	src/mailarchiver/processing/identities.py src/mailarchiver/processing/phones.py tests/test_gui_processing.py tests/test_search_completion.py \
	e2e_tests/test_gui_processing.py e2e_tests/native_application_probe.py
test-gui-processing: ruff
	uv run --locked pylint $(IDENTITY_SEARCH_CHECK_FILES)
	uv run --locked ty check $(IDENTITY_SEARCH_CHECK_FILES) --error-on-warning
	uv run --locked pyright $(IDENTITY_SEARCH_CHECK_FILES) --warnings
	uv run --locked pytest -q tests/test_gui_processing.py tests/test_search_completion.py tests/test_mailsearch.py $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_gui_processing.py $(PYTEST_ARGS)

.PHONY: website-preview-screenshots
website-preview-screenshots: website-build-check
	uv run --group dev python -m scripts.website_screenshots --site-only $(ARGS)

.PHONY: test-plugin-inventory
test-plugin-inventory: ruff
	uv run --locked pytest -q tests/test_plugin_loader.py
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_verify.py -k about_window_displays

# CI uses GITHUB_ENV to select the checkout-local engine, updater and certificates.
# OPENSSL_DIR/LIB_DIR/INCLUDE_DIR and OPENSSL_NO_VENDOR pin Rust's OpenSSL discovery.
# PKG_CONFIG_PATH and CARGO_BUILD_JOBS select the same build prefix and bound parallelism.
.PHONY: ci-clamav ci-clamav-check test-clamav clamav-update freshclam
ci-clamav:
	bash scripts/ci_clamav.sh

ci-clamav-check:
	bash -n scripts/ci_clamav.sh
	. "$(CURDIR)/.tmp/ci-clamav/environment.sh" && $(MAKE) freshclam && $(MAKE) test-clamav test-packaging

test-clamav:
	uv run --locked pytest -q tests/test_scanner.py tests/test_clamav_definitions.py

clamav-update:
	uv run --locked ect update-definitions $(ARGS)

.PHONY: test-clamav-gui
test-clamav-gui:
	uv run --locked pytest -q --browser chromium e2e_tests/test_clamav_about.py

freshclam:
	uv run --locked ect update-definitions --development

.PHONY: test-clamav-rust
test-clamav-rust:
	MAILARCHIVER_SCAN=1 \
	MAILARCHIVER_CLAMAV_LIBRARY="$$(uv run --locked python -c 'from mailarchiver.clamav_definitions import library_path; print(library_path())')" \
	MAILARCHIVER_CLAMAV_DATABASE="$(CURDIR)/etc/clamdb" \
	MAILARCHIVER_CLAMAV_CERTIFICATES="$$(uv run --locked python -c 'from mailarchiver.clamav_definitions import certificates_path; print(certificates_path() or "")')" \
	$(CARGO_RUN) test --locked -p mct-importer --lib -- --include-ignored

.PHONY: pff-converter pff-converter-lock pff-converter-bundle test-pff-converter
pff-converter-lock:
	uv lock --project converters/pff

pff-converter:
	uv sync --locked --project converters/pff

pff-converter-bundle: pff-converter
	uv run --locked --project converters/pff pyinstaller --noconfirm --onedir --name pff-converter --recursive-copy-metadata pff-converter --distpath "$(CURDIR)/target" --workpath "$(CURDIR)/.tmp/pff-build" --specpath "$(CURDIR)/.tmp" converters/pff/entry.py

test-pff-converter: pff-converter
	uv run --locked --project converters/pff pytest -q converters/pff/tests

.PHONY: test-python-desktop-package
test-python-desktop-package: ruff
	uv run --locked --group packaging pytest -q tests/test_python_desktop_package.py tests/test_packaging.py tests/test_macos_signing.py tests/test_website_scripts.py
.PHONY: prepare-windows-updater
prepare-windows-updater:
	pwsh -NoProfile -File scripts/win/prepare_winsparkle.ps1 -Architecture x64 -OutputDirectory .tmp/winsparkle

# SEED_DIRECTORY supplies a read-only local baseline; the app verifies its copy.
.PHONY: clamav-seed
clamav-seed:
	@test -n "$(SEED_DIRECTORY)" || { echo 'Specify SEED_DIRECTORY containing existing ClamAV definitions'; exit 2; }
	uv run --locked ect update-definitions --seed "$(SEED_DIRECTORY)"

# Disposable archives exercise object cleanup, recovery and canonical replay.
.PHONY: test-processing-cleanup
test-processing-cleanup:
	uv run --locked pytest -q tests/test_processing_objects.py $(PYTEST_ARGS)

# Build a disposable frozen CLI and exercise manifest-loaded sources with synthetic mail.
.PHONY: test-frozen-source-plugins
test-frozen-source-plugins: ruff
	uv run --locked --group packaging python scripts/check_frozen_source_plugins.py

# NAME_RESEARCH_ENV selects the isolated, locked optional matcher dependencies.
# ARCHIVE is read-only; EVIDENCE is a verified extraction; OUTPUT is a private derivative directory.
NAME_RESEARCH_ENV ?= research/name-matcher
.PHONY: name-matcher-experiments test-name-matcher-experiments
name-matcher-experiments:
	uv run --project "$(NAME_RESEARCH_ENV)" --locked python -m scripts.name_matcher.experiments --archive "$(ARCHIVE)" --evidence "$(EVIDENCE)" --output "$(OUTPUT)" $(ARGS)

test-name-matcher-experiments: ruff
	uv run --locked python -m pylint --source-roots="$(CURDIR)" scripts/name_matcher/linkage.py scripts/name_matcher/engines.py scripts/name_matcher/experiments.py scripts/name_matcher/evaluate.py tests/test_name_linkage_experiments.py
	uv run --locked ty check scripts/name_matcher/linkage.py scripts/name_matcher/engines.py scripts/name_matcher/experiments.py scripts/name_matcher/evaluate.py tests/test_name_linkage_experiments.py --error-on-warning
	uv run --locked pyright scripts/name_matcher/linkage.py scripts/name_matcher/engines.py scripts/name_matcher/experiments.py scripts/name_matcher/evaluate.py tests/test_name_linkage_experiments.py --warnings
	uv run --project "$(NAME_RESEARCH_ENV)" --locked python -m pytest -q tests/test_name_linkage_experiments.py

# DATABASE is a frozen experimental comparison; LABELS is an exported owner review.
.PHONY: name-matcher-owner-review
name-matcher-owner-review:
	uv run --project "$(NAME_RESEARCH_ENV)" --locked python -m scripts.name_matcher.evaluate --database "$(DATABASE)" --labels "$(LABELS)" --output "$(OUTPUT)"

.PHONY: test-name-matcher-report
test-name-matcher-report: ruff
	uv run --locked python -m pylint --source-roots="$(CURDIR)" e2e_tests/test_name_experiment_report.py
	uv run --locked ty check e2e_tests/test_name_experiment_report.py --error-on-warning
	uv run --locked pyright e2e_tests/test_name_experiment_report.py --warnings
	uv run --locked pytest -q --browser chromium e2e_tests/test_name_experiment_report.py

# Isolated fixtures only; no real archive or user preference files are edited.
CUSTOM_LIST_SOURCES = e2e_tests/native_application_probe.py tests/test_gui_service.py src/mailarchiver/custom_lists.py src/mailarchiver/list_catalog.py src/mailarchiver/list_models.py src/mailarchiver/reply_addresses.py src/mailarchiver/gui_default_lists.py
.PHONY: test-customizable-lists
test-customizable-lists: ruff
	uv run --locked pylint $(CUSTOM_LIST_SOURCES) src/mailarchiver/configuration.py src/mailarchiver/contact_filtering.py src/mailarchiver/document_options.py src/mailarchiver/message.py src/mailarchiver/sources.py src/mailarchiver/gui_app.py src/mailarchiver/gui_processing.py src/mailarchiver/processing tests/test_custom_lists.py e2e_tests/test_default_lists.py
	uv run --locked ty check $(CUSTOM_LIST_SOURCES) src/mailarchiver/gui_app.py src/mailarchiver/processing tests/test_custom_lists.py e2e_tests/test_default_lists.py --error-on-warning
	uv run --locked pyright $(CUSTOM_LIST_SOURCES) src/mailarchiver/gui_app.py src/mailarchiver/processing tests/test_custom_lists.py e2e_tests/test_default_lists.py --warnings
	uv run --locked pytest -q tests/test_custom_lists.py tests/test_owner_rules.py tests/test_sources.py tests/test_message.py tests/test_contact_filtering.py
	$(MAKE) test-customizable-lists-browser

.PHONY: test-customizable-lists-browser
test-customizable-lists-browser:
	uv run --locked pytest -q --browser chromium e2e_tests/test_default_lists.py

# Validate honest unknown-size ETA and run-specific IMAP date/year coverage.
.PHONY: test-imap-progress
test-imap-progress: ruff
	uv run --locked pylint e2e_tests/test_ingest_diagnostics.py scripts/imap_acceptance.py
	uv run --locked ty check e2e_tests/test_ingest_diagnostics.py scripts/imap_acceptance.py --error-on-warning
	uv run --locked pyright e2e_tests/test_ingest_diagnostics.py scripts/imap_acceptance.py --warnings
	uv run --locked pytest -q tests/test_progress.py tests/test_imap.py -k 'overall_progress or unknown_byte_inventory or scratch_' $(PYTEST_ARGS)
	uv run --locked pytest -q --browser chromium e2e_tests/test_ingest_diagnostics.py $(PYTEST_ARGS)

# IMAP_ACCEPTANCE_ARGS selects source/scratch archives and the acquisition deadline.
.PHONY: imap-acceptance
imap-acceptance:
	uv run --locked python -m scripts.imap_acceptance $(IMAP_ACCEPTANCE_ARGS)

# Native platform subscriptions use registered synthetic callbacks only.
LIFECYCLE_SOURCES = src/mailarchiver/desktop_lifecycle.py src/mailarchiver/macos_lifecycle.py \
	src/mailarchiver/windows_lifecycle.py src/mailarchiver/imap_transport.py \
	tests/test_desktop_lifecycle.py tests/test_windows_lifecycle.py tests/test_native_javascript.py
.PHONY: test-frozen-lifecycle
test-frozen-lifecycle: ruff
	PYTHONPATH="$(CURDIR):$(CURDIR)/scripts" uv run --locked pylint scripts/check_frozen_lifecycle.py scripts/build_macos.py
	uv run --locked ty check scripts/check_frozen_lifecycle.py scripts/build_macos.py --error-on-warning
	uv run --locked pyright scripts/check_frozen_lifecycle.py scripts/build_macos.py --warnings
	uv run --locked --group packaging python scripts/check_frozen_lifecycle.py

.PHONY: test-desktop-lifecycle test-windows-lifecycle
test-desktop-lifecycle: ruff
	PYTHONPATH="$(CURDIR)" uv run --locked pylint $(LIFECYCLE_SOURCES)
	uv run --locked ty check $(LIFECYCLE_SOURCES) --error-on-warning
	uv run --locked ty check $(LIFECYCLE_SOURCES) --python-platform win32 --error-on-warning
	uv run --locked pyright $(LIFECYCLE_SOURCES) --warnings
	uv run --locked pyright $(LIFECYCLE_SOURCES) --pythonplatform Windows --warnings
	uv run --locked pytest -q tests/test_desktop_lifecycle.py tests/test_windows_lifecycle.py tests/test_native_javascript.py $(PYTEST_ARGS)

test-windows-lifecycle: test-desktop-lifecycle
	uv run --locked python -c "import sys; assert sys.platform == 'win32', 'Requires native Windows execution'"

# Durability fallback tests plus Windows-targeted checks of the shared sync code.
STORAGE_SOURCES = src/mailarchiver/storage_sync.py src/mailarchiver/standalone_verify.py \
	tests/test_storage_durability.py tests/test_portable_writer.py
.PHONY: test-storage-durability
test-storage-durability: ruff
	uv run --locked pylint $(STORAGE_SOURCES)
	uv run --locked ty check $(STORAGE_SOURCES) --error-on-warning
	uv run --locked ty check $(STORAGE_SOURCES) --python-platform win32 --error-on-warning
	uv run --locked pyright $(STORAGE_SOURCES) --warnings
	uv run --locked pyright $(STORAGE_SOURCES) --pythonplatform Windows --warnings
	uv run --locked pytest -q tests/test_storage_durability.py tests/test_portable_writer.py $(PYTEST_ARGS)

# Real TLS transient faults, persistent pause fallback and source-byte validation.
.PHONY: test-imap-recovery
test-imap-recovery: ruff
	uv run --locked pylint src/mailarchiver/imap_source.py src/mailarchiver/imap_cli.py src/mailarchiver/ingest_status.py scripts/imap_acceptance.py
	uv run --locked ty check src/mailarchiver/imap_source.py src/mailarchiver/imap_cli.py src/mailarchiver/ingest_status.py scripts/imap_acceptance.py --error-on-warning
	uv run --locked pyright src/mailarchiver/imap_source.py src/mailarchiver/imap_cli.py src/mailarchiver/ingest_status.py scripts/imap_acceptance.py --warnings
	uv run --locked pytest -q tests/test_imap.py -k 'transient_reads or reconnect_epoch or standalone_cli_reports_network_pause or invalid_imap_response or scratch_ or desktop_transport_signal or captive_portal or connectivity_wait or dns_unavailability or host_down' $(PYTEST_ARGS)
