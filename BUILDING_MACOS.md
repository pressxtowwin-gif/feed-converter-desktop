# macOS internal beta

The internal beta is a standard, windowed macOS application built with
PyInstaller. PyInstaller includes Python, PySide6, OpenPyXL, and the application
modules in the bundle, so the test Mac does not need Python after the build.
The windowed bootloader opens the existing Qt GUI without opening Terminal.

## Build

Use an Apple Silicon Python when building for an Apple Silicon Mac, or an Intel
Python when building for an Intel Mac. Python 3.11 or 3.12 is recommended.
From the repository root on macOS, run:

```bash
./scripts/build_macos_app.sh
```

The script installs the pinned build dependencies and produces:

```text
dist/
├── Feed Converter Desktop.app
└── data/
    ├── cache/
    ├── logs/
    ├── projects/
    ├── settings/
    └── templates/
```

Double-click `dist/Feed Converter Desktop.app` in Finder. Keep `data` beside the
application: it is the portable workspace and is the only additional item the
application needs. To move the beta without losing projects or settings, move
the application and `data` directory together. Rebuilding replaces the app but
does not intentionally remove the workspace.

## Internal-beta limitations

- The app is unsigned and not notarized. Gatekeeper may block its first launch
  after it has been downloaded or copied from another machine. This is expected
  for this internal build and must be addressed before public distribution.
- There is no installer, DMG, automatic updater, or release packaging.
- The build targets the architecture of the Python used to build it. Separate
  builds, or a deliberate universal build process, are needed to support both
  Intel and Apple Silicon Macs publicly.
- The app has no custom icon or public application metadata.
- The portable `data` directory remains user-managed and must accompany the app
  when its workspace is moved or backed up.
