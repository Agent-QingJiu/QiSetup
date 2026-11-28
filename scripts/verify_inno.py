"""Compile a real sample installer in Windows CI."""

from __future__ import annotations

import tempfile
from pathlib import Path

from qisetup.builder.inno import compile_installer, generate_inno_script
from qisetup.domain.models import Project


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="qisetup-ci-") as temporary:
        root = Path(temporary)
        payload = root / "payload"
        payload.mkdir()
        (payload / "sample.exe").write_bytes(b"MZ" + bytes(256))
        output = root / "output"
        project = Project(
            name="QiSetup CI Sample",
            version="1.0.0",
            main_executable="sample.exe",
            create_desktop_shortcut=True,
            create_start_menu_shortcut=True,
        )
        script = root / "sample.iss"
        script.write_text(
            generate_inno_script(project, payload, output),
            encoding="utf-8-sig",
        )
        compile_installer(script)
        installer = output / "QiSetupCISample-Setup.exe"
        if not installer.is_file() or installer.stat().st_size < 50_000:
            raise RuntimeError("Inno Setup did not produce a valid sample installer.")
        print(f"Verified installer: {installer} ({installer.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
