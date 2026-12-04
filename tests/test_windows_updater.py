# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.
# Verify authenticated feed filtering against the current release mapper.
# Tampering, unsigned metadata, and incompatible package identities are rejected.
# Exercise the actual local HTTP gateway without substituting network methods.
# On Windows, initialize the prepared native SDK and retain its callback objects.
# Tests never launch an installer or change a production archive.
"""Requirements: signed Windows update discovery and historical Rust isolation."""
from __future__ import annotations

import base64
from importlib.metadata import version
import os
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
import xml.etree.ElementTree as xml

from Cryptodome.Signature import eddsa
from bs4 import BeautifulSoup
from packaging.version import Version
import pytest
import webview

from mailarchiver.release_versions import release_metadata
from mailarchiver.updates import (PREVIEW_STREAM_LABEL, RELEASE_STREAM_LABEL,
                                UpdateService, UpdateStatus, allowed_channels)
from mailarchiver.windows_update_feed import FeedGateway, PACKAGE_NAMESPACE, SPARKLE, filtered_feed
from scripts.update_appcast import AppcastRelease, SignedArchive, append_item
from scripts.check_appcast import check_appcast
from mailarchiver.application import ApplicationController, ApplicationPreferencesStore
from mailarchiver.windows_update_preferences import PAGE, UpdatePreferencesApi, show_windows_update_preferences
from tests.deadlines import fail_after


def test_published_windows_item_reaches_the_authenticated_reader(tmp_path: Path) -> None:
    """The release publisher must emit the identity that the installed updater selects."""
    tag, channel, build, display = release_metadata(version("mailarchiver"))
    path = tmp_path / "appcast.xml"
    path.write_text("<rss><channel/></rss>", encoding="utf-8")
    append_item(path, AppcastRelease(tag=tag, channel=channel, sparkle_version=build,
        display_version=display, platform="windows", hardware=None,
        url=f"https://github.com/simsong/email-collection-toolkit/releases/download/{tag}/fixture.msixbundle",
        archive=SignedArchive(signature=base64.b64encode(bytes(64)).decode(), length=100)))
    data = path.read_bytes()
    key = eddsa.import_private_key(bytes(range(32)))
    signature = base64.b64encode(eddsa.new(key, "rfc8032").sign(data))
    signed = data + b"<!-- sparkle-signatures:\nedSignature: " + signature + f"\nlength: {len(data)}\n-->\n".encode()
    public = base64.b64encode(key.public_key().export_key(format="raw")).decode()
    selected = xml.fromstring(filtered_feed(signed, public, "preview")).findall("channel/item/enclosure")
    assert len(selected) == 1 and selected[0].get("url", "").endswith("fixture.msixbundle")
    check_appcast(path, tag, expected_platforms=frozenset({"windows"}))
    for field, invalid in (("packageIdentity", "ECT.LocalTest"), ("architecture", "arm64")):
        tree = xml.fromstring(data)
        enclosure = tree.find("channel/item/enclosure")
        assert enclosure is not None
        enclosure.set(f"{{{PACKAGE_NAMESPACE}}}{field}", invalid)
        path.write_bytes(xml.tostring(tree))
        with pytest.raises(ValueError, match="incompatible package"):
            check_appcast(path, tag, expected_platforms=frozenset({"windows"}))


def test_preferences_bridge_does_not_expose_native_window(tmp_path: Path) -> None:
    """Desktop: bridge discovery must not traverse native window/COM state on reopen."""
    controller = ApplicationController(ApplicationPreferencesStore(tmp_path / "preferences.json"))
    service = UpdateService(UpdateStatus(version=version("mailarchiver"), channel="release"), lambda: False)
    window = show_windows_update_preferences(service, controller.configure_updates)
    try:
        bridge = window._js_api
        names = {name for name in dir(bridge) if not name.startswith("_")}
        assert names == {"state", "save", "check", "close_saved", "save_drag_format"}
        assert all(callable(getattr(bridge, name)) for name in names)
        with pytest.raises(AttributeError):
            getattr(bridge, "window")
        with pytest.raises(AttributeError):
            getattr(bridge, "close_requested")
        bridge.save("preview", False)
        assert controller.preferences.update_channel == "preview"
        assert not controller.preferences.automatic_update_checks
        assert not bridge.state()["automatic_checks"]
    finally:
        webview.windows.remove(window)


def test_windows_settings_report_failed_save_and_restore_choices(tmp_path: Path) -> None:
    """Settings must expose actual persistence failures and retain prior choices."""
    path = tmp_path / "preferences.json"
    controller = ApplicationController(ApplicationPreferencesStore(path))
    before = controller.preferences
    path.mkdir()
    sentinel = path / "existing"
    sentinel.write_bytes(b"preserve")
    service = UpdateService(UpdateStatus(version=version("mailarchiver"), channel="release",
                                        automatic_checks=False), lambda: False)
    api = UpdatePreferencesApi(service,
        lambda channel, automatic: controller.configure_updates(channel, automatic, strict=True))
    with pytest.raises(OSError, match="Could not write application preferences"):
        api.save("preview", True)
    assert service.status.channel == "release" and not service.status.automatic_checks
    assert controller.preferences == before
    assert sentinel.read_bytes() == b"preserve"


def test_preferences_select_the_shared_sparkle_and_winsparkle_stream(tmp_path: Path) -> None:
    """App-only stream choices persist and drive both native updater filtering policies."""
    installed = version("mailarchiver")
    stable = Version(installed).base_version
    preview = installed if Version(installed).is_prerelease else stable + "a1"
    feed = tmp_path / "appcast.xml"
    feed.write_text("<rss><channel/></rss>", encoding="utf-8")
    tags = []
    for candidate in (stable, preview):
        tag, channel, build, display = release_metadata(candidate)
        tags.append(tag)
        append_item(feed, AppcastRelease(tag=tag, channel=channel, sparkle_version=build,
            display_version=display, platform="windows", hardware=None,
            url=f"https://github.com/simsong/email-collection-toolkit/releases/download/{tag}/fixture.msixbundle",
            archive=SignedArchive(signature=base64.b64encode(bytes(64)).decode(), length=100)))
    key = eddsa.import_private_key(bytes(range(32)))
    data = feed.read_bytes()
    signature = base64.b64encode(eddsa.new(key, "rfc8032").sign(data))
    signed = data + b"<!-- sparkle-signatures:\nedSignature: " + signature + f"\nlength: {len(data)}\n-->\n".encode()
    public = base64.b64encode(key.public_key().export_key(format="raw")).decode()
    options = BeautifulSoup(PAGE, "html.parser").select("#channel option")
    assert [(option.get("value"), option.text) for option in options] == [
        ("release", RELEASE_STREAM_LABEL), ("preview", PREVIEW_STREAM_LABEL)]
    store = ApplicationPreferencesStore(tmp_path / "preferences.json")
    controller = ApplicationController(store)
    service = UpdateService(UpdateStatus(version=installed, channel="release"), lambda: False)
    api = UpdatePreferencesApi(service,
        lambda channel, automatic: controller.configure_updates(channel, automatic, strict=True))
    for channel in ("preview", "release"):
        api.save(channel, False)
        reopened = ApplicationController(store)
        assert reopened.initialize_updates(installed) == channel
        assert not reopened.preferences.automatic_update_checks
        assert service.status.channel == channel
        assert allowed_channels(service.status.channel) == (frozenset({"preview"}) if channel == "preview" else frozenset())
        items = xml.fromstring(filtered_feed(signed, public, service.status.channel)).findall("channel/item")
        assert {item.findtext("guid") for item in items} == set(tags if channel == "preview" else tags[:1])


def signed_feed(identity: str = "ECT.PythonReader") -> tuple[bytes, str]:
    tag, channel, build, _ = release_metadata(version("mailarchiver"))
    key = eddsa.import_private_key(bytes(range(32)))  # Purpose-made test key, never a release key.
    document = (f'<rss xmlns:sparkle="{SPARKLE}" xmlns:ect="{PACKAGE_NAMESPACE}"><channel>'
        f'<item><guid>{tag}</guid><sparkle:version>{build}</sparkle:version>'
        f'<sparkle:channel>{channel}</sparkle:channel><enclosure sparkle:os="windows" '
        f'ect:packageIdentity="{identity}" ect:architecture="x64" '
        f'url="https://github.com/simsong/email-collection-toolkit/releases/download/{tag}/fixture.msix" '
        f'length="100" sparkle:edSignature="{base64.b64encode(bytes(64)).decode()}"/></item>'
        '<item><enclosure sparkle:os="macos" url="https://example.test/fixture.dmg"/></item>'
        '</channel></rss>\n').encode()
    signature = base64.b64encode(eddsa.new(key, "rfc8032").sign(document))
    return (document + b"<!-- sparkle-signatures:\nedSignature: " + signature
            + f"\nlength: {len(document)}\n-->\n".encode(),
            base64.b64encode(key.public_key().export_key(format="raw")).decode())


def test_signed_feed_filters_platform_package_and_channel() -> None:
    data, key = signed_feed()
    result = xml.fromstring(filtered_feed(data, key, "preview"))
    enclosures = result.findall("channel/item/enclosure")
    assert len(enclosures) == 1 and enclosures[0].get("url", "").endswith("fixture.msix")
    assert enclosures[0].get(f"{{{PACKAGE_NAMESPACE}}}packageIdentity") == "ECT.PythonReader"
    _, channel, _, _ = release_metadata(version("mailarchiver"))
    assert len(xml.fromstring(filtered_feed(data, key, "release")).findall("channel/item")) == int(channel == "release")
    rust, key = signed_feed("ECT.LocalTest")
    assert xml.fromstring(filtered_feed(rust, key, "preview")).findall("channel/item") == []


def test_complete_feed_signature_rejects_metadata_tampering() -> None:
    data, key = signed_feed()
    for invalid in (data.replace(b"fixture.msix", b"altered.msix"), data + b"extra", data.split(b"<!--")[0]):
        with pytest.raises(ValueError, match="signature"):
            filtered_feed(invalid, key, "preview")


def test_gateway_rejects_other_paths_before_remote_access() -> None:
    errors: list[str] = []
    gateway = FeedGateway("https://example.invalid/feed", "unused", lambda: "preview", errors.append)
    try:
        with pytest.raises(HTTPError) as error:
            urlopen(gateway.url + "/wrong", timeout=2)
        assert error.value.code == 404 and errors == []
    finally:
        gateway.close()
    assert not gateway.thread.is_alive()


@pytest.mark.skipif(os.name != "nt", reason="Actual WinSparkle Windows DLL")
def test_native_sdk_initialization_and_source_install_fence() -> None:
    from mailarchiver.winsparkle import WinSparkleBackend
    service = UpdateService(UpdateStatus(version=version("mailarchiver"), channel="preview"), lambda: False)
    library = Path(__file__).parents[1] / ".tmp/winsparkle/WinSparkle.dll"
    backend = WinSparkleBackend(service, library, lambda: None, installed=False)
    try:
        assert service.status.available and not service.status.automatic_checks
        assert service.status.build == str(release_metadata(service.status.version)[2])
        assert backend.ready_callback() == 0
        assert backend.installer_callback("fixture.msix") == -1
        service.configure("release", True)
        assert service.status.channel == "release" and not service.status.automatic_checks
    finally:
        backend.close()
    assert backend.stopped.is_set() and not backend.gateway.thread.is_alive()

@pytest.mark.skipif(os.name != "nt", reason="Actual WinSparkle shutdown callback")
@pytest.mark.parametrize("already_quitting", [False, True])
def test_native_update_shutdown_exits_with_reservation(tmp_path: Path, already_quitting: bool) -> None:
    """Accepted Windows updates must exit even after an earlier deferred Quit."""
    code = '''
import os, sys, time
from pathlib import Path
from mailarchiver.application import ApplicationController, ApplicationPreferencesStore
from mailarchiver.gui_app import PyWebViewApplication
from mailarchiver.winsparkle import WinSparkleBackend
root, library = Path(sys.argv[1]), Path(sys.argv[2])
def exit_verified(status):
    assert app._updating and app.updates.status.phase == 'installing'
    try:
        with app.writer_activity():
            raise AssertionError('writer entered during installation')
    except ValueError:
        pass
    (root / 'exited-with-reservation').write_text('verified', encoding='utf-8')
    os._exit(status)
app = PyWebViewApplication(ApplicationController(ApplicationPreferencesStore(root / 'preferences.json')), exit_process=exit_verified)
app.updates.status.automatic_checks = False
backend = WinSparkleBackend(app.updates, library, app.request_update_quit, installed=True)
assert backend.ready_callback() == 1
app._quitting = sys.argv[3] == 'True'
backend.callbacks[0]()  # Registered native shutdown_request callback.
__import__("threading").Event().wait()
raise AssertionError('native shutdown callback did not exit')
'''
    library = Path(__file__).parents[1] / ".tmp/winsparkle/WinSparkle.dll"
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path), str(library), str(already_quitting)],
                            capture_output=True, text=True, timeout=fail_after(10), check=False)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "exited-with-reservation").read_text(encoding="utf-8") == "verified"
