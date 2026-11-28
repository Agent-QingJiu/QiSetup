"""Archive path validation and extraction helpers."""

from __future__ import annotations

import stat
import pyzipper
from pathlib import Path, PureWindowsPath

import py7zr


class UnsafeArchiveError(ValueError):
    """Raised when an archive contains an unsafe or ambiguous entry."""


_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _validated_relative_path(raw_name: str) -> Path:
    if not raw_name or "\x00" in raw_name:
        raise UnsafeArchiveError("Archive contains an empty or invalid path.")

    normalized = raw_name.replace("\\", "/")
    if normalized.endswith("/"):
        normalized = normalized[:-1]

    windows = PureWindowsPath(raw_name)
    parts = normalized.split("/")
    if (
        not normalized
        or normalized.startswith("/")
        or windows.is_absolute()
        or windows.drive
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise UnsafeArchiveError(f"Unsafe archive path: {raw_name!r}")

    for part in parts:
        if any(ord(char) < 32 for char in part):
            raise UnsafeArchiveError(f"Control character in archive path: {raw_name!r}")
        if any(char in part for char in '<>"|?*:') or part.endswith((" ", ".")):
            raise UnsafeArchiveError(f"Invalid Windows path component: {part!r}")
        device_name = part.split(".", 1)[0].upper()
        if device_name in _WINDOWS_RESERVED_NAMES:
            raise UnsafeArchiveError(f"Reserved Windows device name: {part!r}")

    return Path(*parts)


def _validate_entries(names: list[str]) -> None:
    seen: set[str] = set()
    for name in names:
        relative = _validated_relative_path(name)
        key = relative.as_posix().casefold()
        if key in seen:
            raise UnsafeArchiveError(f"Duplicate or case-colliding path: {name!r}")
        seen.add(key)


def extract_archive(
    archive_path: str | Path,
    destination: str | Path,
    password: str | None = None,
) -> Path:
    """Extract ZIP/7Z content after validating entry paths.

    The destination must be a new or empty directory dedicated to this build.
    Symbolic links are rejected because they can redirect writes outside it.
    """
    archive = Path(archive_path)
    target = Path(destination)

    if not archive.is_file():
        raise FileNotFoundError(archive)
    if archive.suffix.lower() not in {".zip", ".7z"}:
        raise ValueError("Only .zip and .7z archives are supported.")
    if target.is_symlink():
        raise UnsafeArchiveError("Extraction destination cannot be a symbolic link.")
    if target.exists() and any(target.iterdir()):
        raise ValueError("Extraction destination must be empty.")
    target.mkdir(parents=True, exist_ok=True)

    if archive.suffix.lower() == ".zip":
        _extract_zip(archive, target, password)
    else:
        _extract_7z(archive, target, password)
    return target


def _extract_zip(archive: Path, target: Path, password: str | None) -> None:
    with pyzipper.AESZipFile(archive) as bundle:
        entries = bundle.infolist()
        _validate_entries([item.filename for item in entries])
        for item in entries:
            mode = item.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise UnsafeArchiveError(
                    f"Symbolic links are not allowed in archives: {item.filename!r}"
                )
        pwd = password.encode("utf-8") if password else None
        for item in entries:
            relative = _validated_relative_path(item.filename)
            output = target.joinpath(relative)
            if item.is_dir():
                output.mkdir(parents=True, exist_ok=True)
                continue
            output.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item, "r", pwd=pwd) as source, output.open("wb") as sink:
                while chunk := source.read(1024 * 1024):
                    sink.write(chunk)


def _extract_7z(archive: Path, target: Path, password: str | None) -> None:
    with py7zr.SevenZipFile(archive, mode="r", password=password) as bundle:
        entries = bundle.list()
        names = [item.filename for item in entries]
        _validate_entries(names)
        for item in entries:
            if getattr(item, "is_symlink", False):
                raise UnsafeArchiveError(
                    f"Symbolic links are not allowed in archives: {item.filename!r}"
                )
        bundle.extractall(path=target)
