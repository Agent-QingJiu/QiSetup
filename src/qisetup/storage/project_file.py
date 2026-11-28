"""Read and write versioned .qisetup project files."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from qisetup.domain.models import Project


PROJECT_EXTENSION = ".qisetup"


def save_project(project: Project, destination: str | Path) -> Path:
    """Atomically save a project. Secrets such as archive passwords are not model fields."""
    project.validate()
    path = Path(destination)
    if path.suffix.lower() != PROJECT_EXTENSION:
        path = path.with_suffix(PROJECT_EXTENSION)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = json.dumps(
        project.to_dict(),
        ensure_ascii=False,
        indent=2,
    ) + "\n"

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return path


def load_project(source: str | Path) -> Project:
    """Load and validate a .qisetup file."""
    path = Path(source)
    with path.open("r", encoding="utf-8") as stream:
        try:
            data = json.load(stream)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid project JSON at line {exc.lineno}: {exc.msg}") from exc
    return Project.from_dict(data)
