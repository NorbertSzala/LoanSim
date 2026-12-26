"""Private local-file permissions and unsafe path rejection."""

import os
import sqlite3
import stat
import subprocess
from pathlib import Path

import pytest

from loansim.data.backup import backup_database, prepare_private_database
from loansim.data.file_security import (
    create_private_file,
    ensure_private_directory,
    ensure_private_file,
)
from loansim.data.repository import ScenarioRepository
from loansim.reporting.file import write_export


def test_new_and_existing_database_files_are_private(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    assert db.is_file()
    if os.name != "nt":
        assert stat.S_IMODE(db.stat().st_mode) == 0o600
        db.chmod(0o644)
        ScenarioRepository(db)
        assert stat.S_IMODE(db.stat().st_mode) == 0o600


def test_private_file_rejects_symlink(tmp_path: Path) -> None:
    source = tmp_path / "source.sqlite3"
    source.write_bytes(b"not a database")
    alias = tmp_path / "alias.sqlite3"
    try:
        alias.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")
    with pytest.raises(ValueError, match="link"):
        ensure_private_file(alias)
    with pytest.raises(ValueError, match="link"):
        create_private_file(alias)
    assert source.read_bytes() == b"not a database"


def test_private_file_rejects_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="regular file"):
        ensure_private_file(tmp_path)


def test_private_staging_directory_is_restricted(tmp_path: Path) -> None:
    stage = tmp_path / "stage"
    stage.mkdir(mode=0o755)
    ensure_private_directory(stage, newly_created=True)
    if os.name != "nt":
        assert stat.S_IMODE(stage.stat().st_mode) == 0o700
    else:
        _assert_windows_owner_ace(stage, protected=True)


@pytest.mark.skipif(os.name == "nt", reason="Windows journal inherits directory ACL")
def test_posix_journal_inherits_private_database_mode(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    with sqlite3.connect(db) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE permission_probe (value TEXT)")
        journal = Path(f"{db}-journal")
        assert journal.is_file()
        assert stat.S_IMODE(journal.stat().st_mode) == 0o600
        connection.rollback()


def _assert_windows_owner_ace(path: Path, *, protected: bool) -> None:
    import ctypes
    from ctypes import wintypes

    class AclSizeInformation(ctypes.Structure):
        _fields_ = [
            ("ace_count", wintypes.DWORD),
            ("bytes_in_use", wintypes.DWORD),
            ("bytes_free", wintypes.DWORD),
        ]

    security = ctypes.WinDLL("advapi32", use_last_error=True)  # type: ignore[attr-defined]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    owner = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    security.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    security.GetNamedSecurityInfoW.restype = wintypes.DWORD
    security.GetAclInformation.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    security.GetAclInformation.restype = wintypes.BOOL
    security.GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    security.GetAce.restype = wintypes.BOOL
    security.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    security.EqualSid.restype = wintypes.BOOL
    security.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.WORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    security.GetSecurityDescriptorControl.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    try:
        assert (
            security.GetNamedSecurityInfoW(
                str(path),
                1,
                0x00000005,
                ctypes.byref(owner),
                None,
                ctypes.byref(dacl),
                None,
                ctypes.byref(descriptor),
            )
            == 0
        )
        info = AclSizeInformation()
        assert security.GetAclInformation(dacl, ctypes.byref(info), ctypes.sizeof(info), 2)
        assert info.ace_count == 1
        ace = ctypes.c_void_p()
        assert security.GetAce(dacl, 0, ctypes.byref(ace))
        assert ace.value is not None
        assert security.EqualSid(owner, ctypes.c_void_p(ace.value + 8))
        control = wintypes.WORD()
        revision = wintypes.DWORD()
        assert security.GetSecurityDescriptorControl(
            descriptor, ctypes.byref(control), ctypes.byref(revision)
        )
        if protected:
            assert control.value & 0x1000
    finally:
        if descriptor.value:
            kernel.LocalFree(descriptor)


@pytest.mark.skipif(os.name != "nt", reason="Windows ACL API")
def test_windows_database_has_one_protected_owner_ace(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    _assert_windows_owner_ace(db, protected=True)


@pytest.mark.skipif(os.name != "nt", reason="Windows ACL API")
def test_windows_private_location_copy_and_export_preserve_root_acl(tmp_path: Path) -> None:
    root_acl_before = subprocess.check_output(["icacls", str(tmp_path)], text=True)
    db = prepare_private_database(tmp_path)
    ScenarioRepository(db)
    _assert_windows_owner_ace(db.parent, protected=True)
    _assert_windows_owner_ace(db, protected=True)
    ScenarioRepository(db)
    _assert_windows_owner_ace(db, protected=True)

    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    _assert_windows_owner_ace(copy, protected=True)
    report = tmp_path / "report.pdf"
    write_export(report, b"synthetic report")
    _assert_windows_owner_ace(report, protected=True)
    assert subprocess.check_output(["icacls", str(tmp_path)], text=True) == root_acl_before


@pytest.mark.skipif(os.name != "nt", reason="Windows ACL API")
def test_windows_private_directory_protects_sqlite_journal(tmp_path: Path) -> None:
    directory = tmp_path / "LoanSim-private"
    directory.mkdir()
    ensure_private_directory(directory, newly_created=True)
    db = directory / "history.sqlite3"
    ScenarioRepository(db)
    with sqlite3.connect(db) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE permission_probe (value TEXT)")
        journal = Path(f"{db}-journal")
        assert journal.is_file()
        _assert_windows_owner_ace(journal, protected=False)
        connection.rollback()
