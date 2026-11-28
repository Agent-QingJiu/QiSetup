from qisetup.metadata.scanner import scan_executables


def test_scanner_finds_and_ranks_executables(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "Firefox.exe").write_bytes(b"x" * 100)
    (tmp_path / "app" / "uninstall.exe").write_bytes(b"x" * 200)

    candidates = scan_executables(tmp_path)

    assert len(candidates) == 2
    assert candidates[0].relative_path == "app/Firefox.exe"
