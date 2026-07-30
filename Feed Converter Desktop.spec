# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller definition for the internal macOS application bundle."""

from pathlib import Path


project_root = Path(SPECPATH)

analysis = Analysis(
    [str(project_root / "app.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)

executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Feed Converter Desktop",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
contents = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="Feed Converter Desktop",
)
application = BUNDLE(
    contents,
    name="Feed Converter Desktop.app",
    icon=None,
    bundle_identifier="local.feed-converter.desktop",
    version="0.9.3",
    info_plist={
        "CFBundleDisplayName": "Feed Converter Desktop",
        "CFBundleName": "Feed Converter Desktop",
        "NSHighResolutionCapable": True,
    },
)
