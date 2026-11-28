"""Versioned project model for a QiSetup build."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


CURRENT_SCHEMA_VERSION = 1


@dataclass(slots=True)
class InstallerAction:
    """A user-configured lifecycle action."""

    kind: str
    phase: str = "post_install"
    command: str = ""
    arguments: list[str] = field(default_factory=list)
    working_directory: str = "{app}"
    run_as: str = "user"
    wait: bool = True


@dataclass(slots=True)
class Project:
    """Durable settings for one independently buildable installer."""

    name: str
    version: str = "1.0.0"
    publisher: str = ""
    source_archive: str = ""
    main_executable: str = ""
    install_directory: str = "{autopf}\\{#AppName}"
    create_desktop_shortcut: bool = True
    preserve_user_data: bool = True
    require_administrator: bool = False
    generate_installer: bool = True
    actions: list[InstallerAction] = field(default_factory=list)
    schema_version: int = CURRENT_SCHEMA_VERSION

    def validate(self) -> None:
        """Raise ValueError when required project fields are invalid."""
        if self.schema_version != CURRENT_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported project schema version: {self.schema_version}"
            )
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Project name cannot be empty.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("Project version cannot be empty.")

        string_fields = {
            "publisher": self.publisher,
            "source_archive": self.source_archive,
            "main_executable": self.main_executable,
            "install_directory": self.install_directory,
        }
        for field_name, field_value in string_fields.items():
            if not isinstance(field_value, str):
                raise ValueError(f"{field_name} must be a string.")
            if any(char in field_value for char in "\r\n\x00"):
                raise ValueError(
                    f"{field_name} cannot contain line breaks or NUL characters."
                )

        if self.source_archive and Path(self.source_archive).suffix.lower() not in {
            ".zip",
            ".7z",
        }:
            raise ValueError("Source archive must be a .zip or .7z file.")

        for field_name in (
            "create_desktop_shortcut",
            "preserve_user_data",
            "require_administrator",
            "generate_installer",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise ValueError(f"{field_name} must be a boolean.")

        if not isinstance(self.actions, list):
            raise ValueError("Project actions must be a list.")
        for action in self.actions:
            if not isinstance(action, InstallerAction):
                raise ValueError("Project actions must contain InstallerAction objects.")
            if not isinstance(action.kind, str) or not isinstance(action.phase, str):
                raise ValueError("Action kind and phase must be strings.")
            if not isinstance(action.command, str):
                raise ValueError("Action command must be a string.")
            if any(char in action.command for char in "\r\n\x00"):
                raise ValueError("Action commands cannot contain line breaks or NUL characters.")
            if not isinstance(action.arguments, list) or not all(
                isinstance(argument, str) for argument in action.arguments
            ):
                raise ValueError("Action arguments must be a list of strings.")
            for value in [action.working_directory, *action.arguments]:
                if not isinstance(value, str):
                    raise ValueError("Action parameters must be strings.")
                if any(char in value for char in "\r\n\x00"):
                    raise ValueError(
                        "Action parameters cannot contain line breaks or NUL characters."
                    )
            if not isinstance(action.wait, bool):
                raise ValueError("Action wait must be a boolean.")
            if action.phase not in {
                "pre_install",
                "post_install",
                "pre_uninstall",
                "post_uninstall",
            }:
                raise ValueError(f"Unsupported action phase: {action.phase}")
            if action.kind not in {"run", "open_url", "open_directory"}:
                raise ValueError(f"Unsupported action kind: {action.kind}")
            if action.run_as not in {"user", "administrator"}:
                raise ValueError(f"Unsupported action privilege: {action.run_as}")
            if action.kind in {"run", "open_url"} and not action.command.strip():
                raise ValueError("Run and open_url actions require a command or URL.")
            if action.kind == "open_directory" and action.phase in {"pre_install", "post_uninstall"}:
                raise ValueError("Opening the install directory is only available while it exists.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        if not isinstance(data, dict):
            raise ValueError("Project document must be a JSON object.")
        actions_data = data.get("actions", [])
        if not isinstance(actions_data, list):
            raise ValueError("Project actions must be a list.")
        allowed = {
            "name",
            "version",
            "publisher",
            "source_archive",
            "main_executable",
            "install_directory",
            "create_desktop_shortcut",
            "preserve_user_data",
            "require_administrator",
            "generate_installer",
            "actions",
            "schema_version",
        }
        # Ignore legacy v1 fields: icons now come from the packaged application,
        # and Start Menu shortcuts are no longer supported.
        legacy = {"icon_source", "create_start_menu_shortcut"}
        unknown = set(data) - allowed - legacy
        if unknown:
            raise ValueError(f"Unknown project fields: {', '.join(sorted(unknown))}")
        try:
            actions = [InstallerAction(**item) for item in actions_data]
            project = cls(
                name=data["name"],
                version=data.get("version", "1.0.0"),
                publisher=data.get("publisher", ""),
                source_archive=data.get("source_archive", ""),
                main_executable=data.get("main_executable", ""),
                install_directory=data.get(
                    "install_directory", "{autopf}\\{#AppName}"
                ),
                create_desktop_shortcut=data.get("create_desktop_shortcut", True),
                preserve_user_data=data.get("preserve_user_data", True),
                require_administrator=data.get("require_administrator", False),
                generate_installer=data.get("generate_installer", True),
                actions=actions,
                schema_version=data.get("schema_version", CURRENT_SCHEMA_VERSION),
            )
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Invalid project document: {exc}") from exc
        project.validate()
        return project
