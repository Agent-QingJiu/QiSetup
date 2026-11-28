"""Compile, install, and uninstall a sample application in Windows CI."""

from __future__ import annotations

import subprocess
import tempfile
import time
from pathlib import Path

from qisetup.builder.inno import compile_installer, generate_inno_script
from qisetup.domain.models import Project


def _build_and_test(root: Path, preserve_user_data: bool) -> None:
    payload = root / "payload"
    payload.mkdir(parents=True)
    (payload / "sample.exe").write_bytes(b"MZ" + bytes(256))
    output = root / "output"
    project = Project(
        name="QiSetup CI Sample",
        version="1.0.0",
        main_executable="sample.exe",
        create_desktop_shortcut=False,
        create_start_menu_shortcut=False,
        preserve_user_data=preserve_user_data,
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

    install_dir = root / "installed-app"
    subprocess.run(
        [
            str(installer),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            f"/DIR={install_dir}",
        ],
        check=True,
        timeout=120,
    )
    installed_exe = install_dir / "sample.exe"
    if not installed_exe.is_file():
        raise RuntimeError("The sample application was not installed.")

    user_data = install_dir / "user-data.txt"
    user_data.write_text("keep this file", encoding="utf-8")
    uninstaller = install_dir / "unins000.exe"
    if not uninstaller.is_file():
        raise RuntimeError("The generated uninstaller is missing.")
    subprocess.run(
        [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
        check=True,
        timeout=120,
    )

    if preserve_user_data:
        if not user_data.is_file():
            raise RuntimeError("Uninstall did not preserve user data.")
    else:
        deadline = time.monotonic() + 15
        while install_dir.exists() and time.monotonic() < deadline:
            time.sleep(0.25)
        if install_dir.exists():
            remaining = [item.name for item in install_dir.iterdir()]
            raise RuntimeError(
                "Uninstall did not remove the application directory; "
                f"remaining entries: {remaining}"
            )

    print(
        f"Verified install/uninstall (preserve_user_data={preserve_user_data}): "
        f"{installer.stat().st_size} bytes"
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="qisetup-ci-") as temporary:
        root = Path(temporary)
        _build_and_test(root / "preserve", preserve_user_data=True)
        _build_and_test(root / "remove", preserve_user_data=False)


if __name__ == "__main__":
    main()
