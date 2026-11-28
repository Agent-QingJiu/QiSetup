import zipfile

import pytest

from qisetup.archive.safe_extract import (
    UnsafeArchiveError,
    _validated_relative_path,
    extract_archive,
)


def test_rejects_parent_traversal():
    with pytest.raises(UnsafeArchiveError):
        _validated_relative_path("../outside.txt")


def test_rejects_windows_absolute_path():
    with pytest.raises(UnsafeArchiveError):
        _validated_relative_path(r"C:\\Windows\\system.ini")


@pytest.mark.parametrize("name", ["CON.txt", "folder\\NUL", "trailing. ", "file:stream"])
def test_rejects_invalid_windows_names(name):
    with pytest.raises(UnsafeArchiveError):
        _validated_relative_path(name)


def test_extracts_normal_zip(tmp_path):
    archive = tmp_path / "application.zip"
    destination = tmp_path / "staging"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("Firefox/firefox.exe", b"test executable")
        bundle.writestr("Firefox/browser/config.ini", b"[test]")

    extract_archive(archive, destination)

    assert (destination / "Firefox" / "firefox.exe").read_bytes() == b"test executable"
    assert (destination / "Firefox" / "browser" / "config.ini").exists()


def test_rejects_zip_path_traversal_before_writing(tmp_path):
    archive = tmp_path / "malicious.zip"
    destination = tmp_path / "staging"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../escaped.txt", b"must not escape")

    with pytest.raises(UnsafeArchiveError):
        extract_archive(archive, destination)

    assert not (tmp_path / "escaped.txt").exists()
