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


def test_extracts_password_protected_7z(tmp_path):
    import py7zr

    source = tmp_path / "source.txt"
    source.write_text("secret payload", encoding="utf-8")
    archive = tmp_path / "protected.7z"
    destination = tmp_path / "extracted"

    with py7zr.SevenZipFile(archive, mode="w", password="correct horse") as bundle:
        bundle.write(source, "folder/source.txt")

    extract_archive(archive, destination, "correct horse")

    assert (destination / "folder" / "source.txt").read_text(encoding="utf-8") == "secret payload"


def test_rejects_symlink_destination(tmp_path):
    import os

    target = tmp_path / "actual"
    target.mkdir()
    link = tmp_path / "link"
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not available on this runner.")

    archive = tmp_path / "empty.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("file.txt", "data")

    with pytest.raises(UnsafeArchiveError):
        extract_archive(archive, link)


def test_extracts_aes_encrypted_zip(tmp_path):
    import pyzipper

    archive = tmp_path / "aes-protected.zip"
    destination = tmp_path / "aes-extracted"
    with pyzipper.AESZipFile(
        archive,
        mode="w",
        compression=pyzipper.ZIP_DEFLATED,
        encryption=pyzipper.WZ_AES,
    ) as bundle:
        bundle.setpassword(b"archive secret")
        bundle.writestr("program/app.ini", b"[application]")

    extract_archive(archive, destination, "archive secret")

    assert (destination / "program" / "app.ini").read_bytes() == b"[application]"
