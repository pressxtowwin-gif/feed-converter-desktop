from pathlib import Path

from core import paths


def test_frozen_macos_bundle_uses_directory_beside_app(monkeypatch) -> None:
    executable = Path(
        "/Applications/Internal Beta/Feed Converter Desktop.app/Contents/MacOS/Feed Converter Desktop"
    )
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "platform", "darwin")
    monkeypatch.setattr(paths.sys, "executable", str(executable))

    assert paths.get_app_root() == Path("/Applications/Internal Beta")


def test_frozen_non_bundle_uses_executable_directory(monkeypatch) -> None:
    executable = Path("/opt/feed-converter/FeedConverter")
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "platform", "linux")
    monkeypatch.setattr(paths.sys, "executable", str(executable))

    assert paths.get_app_root() == executable.parent
