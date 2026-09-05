# PyInstaller spec file for Veiled
# Usage: pyinstaller build.spec

import os
import sys
from pathlib import Path
import PyQt6

ROOT_DIR = Path(globals().get("SPECPATH", Path.cwd())).resolve()
sys.path.insert(0, str(ROOT_DIR))
from src.version import normalize_version, timestamp_version, windows_file_version


_version_override = os.environ.get("VEILED_VERSION", "")
BUILD_VERSION = normalize_version(_version_override) if _version_override else timestamp_version()
BUILD_FILE_VERSION = windows_file_version(BUILD_VERSION)
PYQT6_INIT = Path(PyQt6.__file__).with_name("__init__.py")

# Freeze the generated version into the application so source runs and packaged
# runs expose the same value. This file is ignored by git and regenerated per build.
(ROOT_DIR / "src" / "_build_version.py").write_text(
    f"VERSION = {BUILD_VERSION!r}\n", encoding="utf-8"
)

(ROOT_DIR / "version_info.txt").write_text(
    f'''VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={BUILD_FILE_VERSION!r},
    prodvers={BUILD_FILE_VERSION!r},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0),
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Veiled Project'),
          StringStruct('FileDescription', 'Veiled AI Assistant'),
          StringStruct('FileVersion', '{BUILD_VERSION}'),
          StringStruct('InternalName', 'Veiled'),
          StringStruct('LegalCopyright', 'Copyright (c) Veiled Project contributors.'),
          StringStruct('OriginalFilename', 'Veiled.exe'),
          StringStruct('ProductName', 'Veiled AI Assistant'),
          StringStruct('ProductVersion', '{BUILD_VERSION}'),
        ],
      ),
    ]),
    VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),
  ],
)
''',
    encoding="utf-8",
)

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[(str(PYQT6_INIT), "PyQt6"), ("src/resources", "src/resources"), ("app_icon.ico", "."), ("app_icon.png", ".")],
    hiddenimports=['mss', 'PIL', 'PyQt6.QtSvg'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)


# PyQt6's extension modules are under PyQt6/, while the Qt DLLs are collected
# under PyQt6/Qt6/bin/. Place those DLLs beside the executable in onedir so the
# default Windows DLL search path can resolve them without a runtime preload.
_flattened_binaries = []
for _dest, _src, _kind in a.binaries:
    _normalized_dest = _dest.replace("\\", "/")
    if _normalized_dest.rsplit("/", 1)[-1].lower() in {"icuuc.dll", "icudt78.dll"}:
        # The workspace's Poppler runtime contributes ICU 78 DLLs, which are
        # incompatible with the Windows ICU that this Qt build expects.
        continue
    if _normalized_dest.startswith("PyQt6/Qt6/bin/"):
        _dest = _normalized_dest.rsplit("/", 1)[-1]
    _flattened_binaries.append((_dest, _src, _kind))
a.binaries = _flattened_binaries

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Veiled',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    contents_directory='.',
    icon='app_icon.ico',
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='.',
)
