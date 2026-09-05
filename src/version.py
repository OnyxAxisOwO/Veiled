"""Application version helpers.

The public version uses the build timestamp format ``vYYYY.M.D.H.m.s``.
PyInstaller writes ``src/_build_version.py`` before packaging so the version
shown by a frozen build stays equal to the version embedded in its metadata.
"""

from datetime import datetime
import os


def timestamp_version(now: datetime | None = None) -> str:
    now = now or datetime.now()
    return f"v{now.year}.{now.month}.{now.day}.{now.hour}.{now.minute}.{now.second}"


def normalize_version(value: str) -> str:
    raw = (value or "").strip()
    if raw[:1].lower() == "v":
        raw = raw[1:]
    parts = raw.split(".")
    if len(parts) != 6 or any(not part.isdigit() for part in parts):
        raise ValueError("Version must use vYYYY.M.D.H.m.s format")
    return "v" + ".".join(str(int(part)) for part in parts)


try:
    from ._build_version import VERSION as _BUILT_VERSION
except ImportError:
    _BUILT_VERSION = ""


_ENV_VERSION = os.environ.get("VEILED_VERSION", "")
if _ENV_VERSION:
    VERSION = normalize_version(_ENV_VERSION)
elif _BUILT_VERSION:
    VERSION = normalize_version(_BUILT_VERSION)
else:
    VERSION = timestamp_version()


def windows_file_version(version: str = VERSION) -> tuple[int, int, int, int]:
    """Return the first four components accepted by Windows VERSIONINFO."""
    parts = [int(part) for part in normalize_version(version)[1:].split(".")]
    return tuple(parts[:4])
