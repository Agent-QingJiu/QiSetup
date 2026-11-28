from qisetup.domain.models import InstallerAction, Project
from qisetup.storage.project_file import load_project, save_project


def test_project_round_trip(tmp_path):
    original = Project(
        name="Firefox",
        version="1.2.3",
        source_archive=r"D:\\Packages\\Firefox.7z",
        main_executable="firefox.exe",
        icon_source=r"D:\\Assets\\firefox.dll",
        actions=[
            InstallerAction(
                kind="run",
                command="helper.exe",
                arguments=["--quiet"],
                working_directory="{app}",
            )
        ],
    )

    saved = save_project(original, tmp_path / "Firefox")
    loaded = load_project(saved)

    assert saved.suffix == ".qisetup"
    assert loaded == original


def test_project_rejects_unsupported_schema():
    try:
        Project.from_dict({"name": "Example", "schema_version": 999})
    except ValueError as exc:
        assert "schema version" in str(exc)
    else:
        raise AssertionError("Unsupported schema version was accepted")
