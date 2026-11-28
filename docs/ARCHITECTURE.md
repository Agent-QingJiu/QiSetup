# QiSetup Architecture

## Product boundary

QiSetup is a Windows desktop authoring tool. It turns an application archive (ZIP or 7Z) and a saved project configuration into a standalone Windows installer executable.

The generated installer must not require QiSetup, Python, or a separately installed 7-Zip runtime on the target computer.

## Build pipeline

1. **Project input** — load or create a `.qisetup` project.
2. **Archive inspection** — enumerate archive entries without executing content; identify candidate executables and inspect metadata.
3. **Safe staging** — extract into a fresh build workspace after validating every destination path. Reject path traversal and unsafe archive entries.
4. **Payload preparation** — resolve the selected application root, icon, install layout, shortcuts, and configured actions.
5. **Installer compilation** — generate an Inno Setup script and invoke the configured Inno Setup Compiler (ISCC).
6. **Artifact validation** — verify the output exists, has the expected metadata, and can be inspected before reporting a successful build.

The archive password is used only by the build process to extract the source archive. It must not be written to project files, build logs, generated scripts, or the final installer.

## Main modules

- `qisetup.ui`: PySide6 windows, dialogs, and presentation only.
- `qisetup.domain`: project models and validation rules; no GUI dependencies.
- `qisetup.archive`: ZIP/7Z inspection and safe extraction.
- `qisetup.metadata`: executable discovery and icon/version metadata extraction.
- `qisetup.builder`: staging, Inno Setup script generation, compiler invocation, and output checks.
- `qisetup.actions`: typed install/uninstall action definitions and validation.
- `qisetup.storage`: versioned `.qisetup` project serialization and recent-project state.
- `qisetup.infrastructure`: filesystem, process, and toolchain boundaries.

Modules should remain independently testable. UI code must not contain archive extraction or installer-generation logic.

## Project files

A `.qisetup` file is a versioned, human-readable project document. It stores durable build settings such as source archive path, application identity, selected executable, install directory, shortcuts, and actions.

Secrets are deliberately excluded. A password may be requested when opening/building a project and held in memory only for the duration of the operation.

Project loading must validate the schema version and reject malformed or unsupported data without silently discarding fields.

## Security requirements

- Never execute files or scripts merely because they are present in an archive.
- Normalize and validate archive paths before extraction; reject absolute paths, drive-qualified paths, parent traversal, and escaping symlinks.
- Extract only into a newly created workspace owned by the current build.
- Do not interpolate untrusted values directly into Inno Setup code. Use a dedicated escaping/serialization layer.
- Treat configured commands and lifecycle actions as explicit user-authored operations. Show their command, arguments, working directory, and privilege level in the project UI.
- Do not log archive passwords, environment secrets, or sensitive command arguments.
- Clean temporary build workspaces safely; never recursively delete a user-selected source or output directory.

## Installer behavior

The generated installer owns the application files it installs. Uninstallation should remove those managed files and shortcuts while preserving user data by default. User data locations must be distinguished from application binaries and documented in the project configuration.

Administrator elevation is opt-in and should be requested only when the selected installation target or configured operation requires it.

## Toolchain

- Python 3.10+
- PySide6 for the desktop UI
- Python standard library ZIP support and py7zr for 7Z support
- pefile and Pillow for PE resource/icon inspection
- Inno Setup Compiler (ISCC) for standalone installer generation

The exact supported Inno Setup versions and Windows test matrix will be recorded after integration testing.
