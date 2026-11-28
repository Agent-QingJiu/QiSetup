from qisetup.builder.inno import generate_inno_script
from qisetup.domain.models import InstallerAction, Project


def test_generates_standalone_installer_script(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "app.exe").write_bytes(b"binary")

    project = Project(
        name="Example App",
        main_executable="app.exe",
        actions=[
            InstallerAction(
                kind="run",
                phase="post_install",
                command="helper.exe",
                arguments=["--quiet"],
                wait=True,
            ),
            InstallerAction(
                kind="open_url",
                phase="post_uninstall",
                command="https://example.invalid",
            ),
        ],
    )

    script = generate_inno_script(project, payload, tmp_path / "out")

    assert "[Setup]" in script
    assert "[Files]" in script
    assert "AppId=QiSetup-ExampleApp" in script
    assert "PrivilegesRequired=lowest" in script
    assert "ExecAsOriginalUser" in script
    assert "post" not in script.lower() or "CurUninstallStepChanged" in script
    assert "CurStepChanged" in script
    assert "CurUninstallStepChanged" in script
    assert "app.exe" in script
    assert "[Icons]" in script
    assert "{autodesktop}" in script
    assert "{autoprograms}" not in script


def test_rejects_empty_payload(tmp_path):
    payload = tmp_path / "empty"
    payload.mkdir()
    try:
        generate_inno_script(Project(name="Empty"), payload, tmp_path / "out")
    except ValueError as exc:
        assert "empty" in str(exc)
    else:
        raise AssertionError("Empty payload should be rejected")



def test_admin_action_requests_elevation_and_can_remove_user_data(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "app.exe").write_bytes(b"binary")
    project = Project(
        name="Admin Tool",
        preserve_user_data=False,
        actions=[
            InstallerAction(
                kind="run",
                phase="pre_install",
                command="helper.exe",
                run_as="administrator",
            )
        ],
    )

    script = generate_inno_script(project, payload, tmp_path / "out")

    assert "PrivilegesRequired=admin" in script
    assert "UninstallDelete" in script
    assert "Exec(" in script


def test_expands_payload_relative_install_action_paths(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "app.exe").write_bytes(b"binary")
    project = Project(
        name="Dependency App",
        main_executable="app.exe",
        actions=[
            InstallerAction(
                kind="run",
                phase="post_install",
                command=r"{app}\Prerequisites\setup.exe",
                arguments=["/quiet", r"{app}\config\settings.ini"],
                working_directory="{app}",
                wait=True,
            )
        ],
    )

    script = generate_inno_script(project, payload, tmp_path / "out")

    assert r"ExpandConstant('{app}\Prerequisites\setup.exe')" in script
    assert r"ExpandConstant('/quiet {app}\config\settings.ini')" in script


def test_disables_all_shortcuts_without_main_executable(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "data.txt").write_text("data", encoding="utf-8")
    script = generate_inno_script(Project(name="Data Only"), payload, tmp_path / "out")
    assert "[Icons]" not in script
    assert "{autoprograms}" not in script






def test_compile_installer_streams_compiler_output(tmp_path, monkeypatch):
    from io import StringIO
    from types import SimpleNamespace

    import qisetup.builder.inno as inno

    script = tmp_path / "sample.iss"
    script.write_text("; sample", encoding="utf-8")
    compiler = tmp_path / "ISCC.exe"
    compiler.write_bytes(b"compiler")
    captured = []
    monkeypatch.setattr(inno, "find_iscc", lambda _path=None: compiler)
    monkeypatch.setattr(
        inno.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=StringIO("Compiling setup..." + chr(10) + "Output written." + chr(10)),
            wait=lambda: 0,
        ),
    )

    result = inno.compile_installer(script, log_callback=captured.append)

    assert result == script.resolve()
    assert captured == ["Compiling setup...", "Output written."]



def test_self_extract_mode_disables_uninstaller_and_keeps_desktop_shortcut(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "app.exe").write_bytes(b"binary")
    project = Project(
        name="Portable App",
        main_executable="app.exe",
        generate_installer=False,
    )

    script = generate_inno_script(project, payload, tmp_path / "out")

    assert "Uninstallable=no" in script
    assert "Uninstallable=yes" not in script
    assert "OutputBaseFilename=PortableApp-Extract" in script
    assert "[Icons]" in script
    assert "{autodesktop}" in script
    assert "[UninstallDelete]" not in script
    assert "[Code]" not in script



def test_both_modes_use_simplified_chinese_and_extracted_icon(tmp_path):
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "app.exe").write_bytes(b"binary")
    icon = tmp_path / "app.ico"
    icon.write_bytes(b"icon")

    for installer_mode in (True, False):
        project = Project(
            name="Localized App",
            main_executable="app.exe",
            generate_installer=installer_mode,
        )
        script = generate_inno_script(
            project, payload, tmp_path / "out", icon_path=icon
        )

        assert "[Languages]" in script
        assert 'Name: "chinesesimp"' in script
        assert "ChineseSimplified.isl" in script
        assert f'SetupIconFile="{icon.resolve()}"' in script

def test_installer_mode_defaults_to_enabled():
    assert Project(name="Default").generate_installer is True
