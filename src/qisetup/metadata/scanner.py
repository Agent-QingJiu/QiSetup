"""Discover likely application entry points in an extracted payload."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

EXECUTABLE_SUFFIXES = {".exe"}
IGNORED_DIRECTORY_NAMES = {
    "__macosx", ".git", "node_modules", "cache", "caches", "temp", "tmp"
}
PREFERRED_NAMES = {
    "setup.exe": -100,
    "uninstall.exe": -100,
    "unins000.exe": -100,
    "updater.exe": -50,
    "update.exe": -50,
}


@dataclass(frozen=True, slots=True)
class ExecutableCandidate:
    path: Path
    relative_path: str
    size: int
    score: int


def scan_executables(root: str | Path, limit: int = 5000) -> list[ExecutableCandidate]:
    """Find executable files and rank plausible application launchers."""
    base = Path(root).resolve()
    if not base.is_dir():
        raise NotADirectoryError(base)

    candidates: list[ExecutableCandidate] = []
    visited = 0
    for path in base.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in EXECUTABLE_SUFFIXES:
            continue
        visited += 1
        if visited > limit:
            raise ValueError(f"Archive contains more than {limit} executable candidates.")
        try:
            relative = path.relative_to(base)
            size = path.stat().st_size
        except (OSError, ValueError):
            continue

        if any(part.casefold() in IGNORED_DIRECTORY_NAMES for part in relative.parts):
            continue
        name = path.name.casefold()
        score = 100
        score += min(size // (1024 * 1024), 50)
        score -= max(len(relative.parts) - 1, 0) * 4
        score += 20 if name in {"firefox.exe", "chrome.exe", "msedge.exe"} else 0
        score += 15 if name.endswith(("launcher.exe", "client.exe")) else 0
        score += PREFERRED_NAMES.get(name, 0)
        candidates.append(
            ExecutableCandidate(path, relative.as_posix(), size, int(score))
        )

    return sorted(candidates, key=lambda item: (-item.score, item.relative_path.casefold()))
