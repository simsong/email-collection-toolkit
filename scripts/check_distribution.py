#!/usr/bin/env python3
# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Build and install both distribution formats, then smoke their entry points."""

from __future__ import annotations

import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path


REQUIRED_PACKAGE_MEMBERS = (
    "mailarchiver/apple_summary.swift",
    "mailarchiver/configuration.yaml",
    "mailarchiver/contact_filters.yaml",
    "mailarchiver/local_source_rules.yaml",
    "mailarchiver/message_patterns.yaml",
    "mailarchiver/whats_new.yaml",
    "mailarchiver/plugins/files/mbox/plugin.toml",
    "mailarchiver/plugins/files/pst/plugin.toml",
    "mailarchiver/plugins/files/ost/plugin.toml",
    "mailarchiver/pff_source.py",
    "mailarchiver/public_suffix_list.dat",
    "mailarchiver/plugins/processors/clamav/plugin.toml",
    "mailarchiver/plugins/processors/mime/plugin.toml",
    "mailarchiver/plugins/processors/identity-evidence/plugin.toml",
    "mailarchiver/plugins/sources/file-folder/plugin.toml",
    "mailarchiver/processing/sql/V2__processing.sql",
    "mailarchiver/sql/V1__archive.sql",
    "mailarchiver/sql/V1__search.sql",
)
SMOKE_COMMANDS = (
    ("ect", ("--help",), 0),
    ("ect", ("processors", "--archive", "."), 0),
    ("ect", ("compare-apple-mail", "--help"), 0),
    ("ect", ("h3-review", "--help"), 0),
    ("ect", ("gui", "--help"), 0),
    ("ect", ("summarize",), 2),
    ("ect", ("verify", "--help"), 0),
    ("ect", ("validation", "--help"), 0),
    ("ect", ("extract-pdf-mail", "--help"), 0),
    ("ect-create", ("--help",), 0),
    ("ect-import", ("--help",), 0),
    ("ect-search", ("--help",), 0),
)


def archive_members(path: Path) -> set[str]:
    """Return normalized names from a wheel or gzipped source distribution."""
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            return set(archive.namelist())
    with tarfile.open(path, "r:gz") as archive:
        return set(archive.getnames())


def require_package_members(path: Path) -> None:
    """Require the runtime resources already declared as package data."""
    members = archive_members(path)
    missing = [
        member
        for member in REQUIRED_PACKAGE_MEMBERS
        if not any(name.endswith(member) for name in members)
    ]
    if missing:
        raise RuntimeError(f"{path.name} is missing package data: {', '.join(missing)}")


def install_and_smoke(uv: str, artifact: Path, root: Path) -> None:
    """Install one artifact in isolation and invoke every console entry point."""
    environment = root / artifact.name.replace(".", "-")
    subprocess.run([uv, "venv", "--python", sys.executable, str(environment)], check=True)
    python = environment / "bin" / "python"
    subprocess.run([uv, "pip", "install", "--python", str(python), str(artifact)], check=True)
    for command, arguments, expected in SMOKE_COMMANDS:
        result = subprocess.run(
            [str(environment / "bin" / command), *arguments],
            check=False,
            capture_output=True,
            input="",
            text=True,
            cwd=root,
            timeout=30,
        )
        if result.returncode != expected:
            raise RuntimeError(
                f"{artifact.name}: {command} returned {result.returncode}, expected {expected}: "
                f"{result.stdout}{result.stderr}"
            )

    # CLI acceptance: an installed artifact must complete the user workflow outside a checkout.
    source = environment / "synthetic.eml"
    raw = (b"From: owner@example.org\nTo: other@example.org\nMessage-ID: <installed@example.org>\n"
           b"Date: Fri, 01 May 2026 10:00:00 +0000\nSubject: Installed archive fixture\n\n"
           b"From preserved installed bytes\n")
    source.write_bytes(raw)
    collection = environment / "collection.mailarchive"
    commands = (
        ("ect-create", str(collection), "--owner", "owner@example.org"),
        ("ect-import", "--archive", str(collection), "--no-scan", "--workers", "1", str(source)),
        ("ect", "import", "--archive", str(collection), "--no-scan", "--workers", "1", str(source)),
        ("ect", "verify", str(collection)),
    )
    for command, *arguments in commands:
        subprocess.run([str(environment / "bin" / command), *arguments], check=True,
                       cwd=root, capture_output=True, text=True, timeout=60)
    found = subprocess.run([str(environment / "bin/ect-search"), "--archive", str(collection), "installed"],
                           check=True, cwd=root, capture_output=True, text=True, timeout=30)
    assert found.stdout.count("Installed archive fixture") == 1, found.stdout
    assert source.read_bytes() == raw

    # Exercise resource lookup from the installed artifact, outside the checkout.
    subprocess.run([str(python), "-I", "-c",
        "from importlib.util import find_spec; "
        "from mailarchiver.plugin_loader import load_plugins; load_plugins(); "
        "from mailarchiver.public_suffix import registrable_domain; "
        "assert registrable_domain('mail.example.co.uk') == 'example.co.uk'; "
        "assert all(find_spec(name) is None for name in "
        "('pypff', 'google_auth_oauthlib', 'requests', 'requests_file', 'tldextract'))"],
        check=True, cwd=root, capture_output=True, text=True, timeout=30)
    archive = environment / "framework-fixture"
    for command in ("init", "status"):
        subprocess.run(
            [str(python), "-I", "-m", "mailarchiver.processing",
             "--archive", str(archive), command],
            check=True, cwd=root, capture_output=True, text=True, timeout=30,
        )


def main() -> int:
    project = Path(__file__).parents[1]
    with tempfile.TemporaryDirectory(prefix="mailarchiver-distribution-") as temporary:
        root = Path(temporary)
        distribution = root / "dist"
        subprocess.run(
            ["uv", "build", "--sdist", "--wheel", "--out-dir", str(distribution)],
            cwd=project,
            check=True,
        )
        artifacts = sorted((*distribution.glob("*.tar.gz"), *distribution.glob("*.whl")))
        if len(artifacts) != 2:
            raise RuntimeError(f"expected one sdist and one wheel, found {len(artifacts)} artifacts")
        for artifact in artifacts:
            require_package_members(artifact)
            install_and_smoke("uv", artifact, root)
    print("sdist and wheel install with packaged resources and working entry points")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
