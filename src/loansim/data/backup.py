"""Consistent manual SQLite copies and guarded replacement of local history."""

import hashlib
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, NamedTuple
from uuid import uuid4

from loansim.data.file_security import ensure_private_directory, ensure_private_file
from loansim.data.repository import SCHEMA_VERSION, ScenarioRepository

PRIVATE_DIR_NAME = "LoanSim-private"


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)


def _sync_file(path: Path) -> None:
    # Windows _commit, used by os.fsync, requires a writable descriptor.
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())


def _sync_directory(path: Path) -> None:
    if os.name != "nt":
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return _stream_digest(stream)


def _stream_digest(stream: BinaryIO) -> str:
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


class _FileState(NamedTuple):
    device: int
    inode: int
    size: int
    modified_ns: int
    changed_ns: int


def _file_state(info: os.stat_result, changed_ns: int) -> _FileState:
    return _FileState(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, changed_ns)


def _handle_state(stream: BinaryIO) -> _FileState:
    info = os.fstat(stream.fileno())
    if sys.platform != "win32":
        return _file_state(info, info.st_ctime_ns)

    import ctypes
    import msvcrt
    from ctypes import wintypes

    # Windows Python versions differ on whether st_ctime represents creation or change.
    class FileBasicInfo(ctypes.Structure):
        _fields_ = [
            ("creation_time", ctypes.c_longlong),
            ("last_access_time", ctypes.c_longlong),
            ("last_write_time", ctypes.c_longlong),
            ("change_time", ctypes.c_longlong),
            ("file_attributes", wintypes.DWORD),
        ]

    basic = FileBasicInfo()
    query = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    query.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    query.restype = wintypes.BOOL
    if not query(
        msvcrt.get_osfhandle(stream.fileno()), 0, ctypes.byref(basic), ctypes.sizeof(basic)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return _file_state(info, basic.change_time * 100)


def _restore_fingerprint(state: _FileState, source_digest: str, snapshot_digest: str) -> str:
    """Bind the selected bytes to the consistent SQLite snapshot being validated."""
    value = f"{state.device}:{state.inode}:{source_digest}:{snapshot_digest}"
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _restore_source(path: Path) -> os.stat_result:
    """Inspect the selected file itself, while permitting linked parent directories."""
    try:
        state = path.lstat()
    except OSError as exc:
        raise ValueError("restore source is missing or is a link") from exc
    if not stat.S_ISREG(state.st_mode):
        raise ValueError("restore source is missing or is a link")
    if not state.st_ino:
        raise ValueError("restore source file identity is unavailable")
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = Path(f"{path}{suffix}")
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError("restore source SQLite sidecar prevents safe replacement")
    return state


def _recheck_restore_source(path: Path, initial: _FileState, digest: str) -> None:
    with _open_restore_source(path) as (stream, current):
        if initial != current or _stream_digest(stream) != digest:
            raise ValueError("restore source changed after validation")


@contextmanager
def _open_restore_source(path: Path) -> Iterator[tuple[BinaryIO, _FileState]]:
    """Pin a regular selected file before reading any bytes from it."""
    initial = _restore_source(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ValueError("restore source changed after validation") from exc
    with os.fdopen(descriptor, "rb") as stream:
        opened = _handle_state(stream)
        # Windows path and handle queries can report different ctimes for one file.
        if (initial.st_dev, initial.st_ino) != (opened.device, opened.inode):
            raise ValueError("restore source changed after validation")
        current = _restore_source(path)
        if _file_state(initial, initial.st_ctime_ns) != _file_state(current, current.st_ctime_ns):
            raise ValueError("restore source changed after validation")
        yield stream, opened
        if _handle_state(stream) != opened:
            raise ValueError("restore source changed after validation")


def _snapshot_restore_source(source: Path, stage: Path) -> tuple[Path, _FileState, str]:
    """Copy bytes from the pinned handle, never from a later path lookup."""
    descriptor, name = tempfile.mkstemp(prefix="source-", suffix=".sqlite3", dir=stage)
    snapshot = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            with _open_restore_source(source) as (input_file, initial):
                ensure_private_file(snapshot, newly_created=True)
                shutil.copyfileobj(input_file, output)
                output.flush()
                os.fsync(output.fileno())
        digest = _file_digest(snapshot)
        _recheck_restore_source(source, initial, digest)
        return snapshot, initial, digest
    except BaseException:
        snapshot.unlink(missing_ok=True)
        raise


def _migration_marker(directory: Path, digest: str) -> None:
    marker = directory / ".migration-source-sha256"
    if marker.exists() or marker.is_symlink():
        ensure_private_file(marker)
        if marker.read_text(encoding="ascii") != digest:
            raise ValueError("legacy database changed during private migration")
        return
    descriptor, name = tempfile.mkstemp(prefix=".migration-", dir=directory)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            ensure_private_file(temporary, newly_created=True)
            stream.write(digest)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, marker)
        _sync_directory(directory)
    finally:
        temporary.unlink(missing_ok=True)


def _check_database(path: Path) -> None:
    with closing(_read_only(path)) as connection:
        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity check failed")
        schema = connection.execute("PRAGMA user_version").fetchone()[0]
        if not 1 <= schema <= SCHEMA_VERSION:
            raise ValueError("unsupported LoanSim database schema")
        has_scenarios = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scenarios'"
        ).fetchone()
        if not has_scenarios:
            raise ValueError("not a LoanSim database")


@contextmanager
def _private_stage(prefix: str) -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix=prefix) as name:
        directory = Path(name)
        ensure_private_directory(directory, newly_created=True)
        yield directory


def _temporary_copy(source: Path, directory: Path, prefix: str) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=prefix, suffix=".sqlite3", dir=directory)
    temporary = Path(name)
    os.close(descriptor)
    try:
        ensure_private_file(temporary, newly_created=True)
        with (
            closing(_read_only(source)) as source_db,
            closing(sqlite3.connect(temporary)) as target_db,
        ):
            source_db.backup(target_db)
        _check_database(temporary)
        _sync_file(temporary)
        return temporary
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _publish_copy(source: Path, target: Path, *, replace_existing: bool) -> None:
    descriptor, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            ensure_private_file(temporary, newly_created=True)
            with source.open("rb") as input_file:
                shutil.copyfileobj(input_file, output)
            output.flush()
            os.fsync(output.fileno())
        if replace_existing:
            os.replace(temporary, target)
        else:
            os.link(temporary, target)
        _sync_directory(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _validate_snapshot(path: Path) -> None:
    """Migrate and decode a disposable copy before it can replace the live file."""
    repo = ScenarioRepository(path)
    _check_database(path)
    for summary in repo.list_scenarios():
        repo.get(summary.id)
    for template in repo.list_templates():
        repo.get_template(template.id)
    repo.list_rate_series()
    repo.list_comparison_sets()


def backup_database(database: Path, destination: Path) -> Path:
    """Publish one consistent, private copy without replacing an existing path."""
    db_path, target = Path(database), Path(destination)
    if not db_path.is_file() or db_path.is_symlink():
        raise ValueError("LoanSim database is missing or is a link")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    _check_database(db_path)
    with _private_stage("loansim-backup-") as stage:
        candidate = _temporary_copy(db_path, stage, "candidate-")
        _publish_copy(candidate, target, replace_existing=False)
    return target


def validate_backup(source: Path) -> str:
    """Check a selected copy without modifying it or the active database."""
    backup_path = Path(source)
    with _private_stage("loansim-restore-check-") as stage:
        raw, initial, source_digest = _snapshot_restore_source(backup_path, stage)
        _check_database(raw)
        candidate = _temporary_copy(raw, stage, "candidate-")
        candidate_digest = _file_digest(candidate)
        _validate_snapshot(candidate)
        _recheck_restore_source(backup_path, initial, source_digest)
    return _restore_fingerprint(initial, source_digest, candidate_digest)


def restore_database(database: Path, source: Path, *, expected_digest: str | None = None) -> Path:
    """Validate, retain the old DB, and replace it; caller confirms first."""
    db_path, backup_path = Path(database), Path(source)
    if db_path.resolve() == backup_path.resolve():
        raise ValueError("backup and active database must be different files")
    if not db_path.is_file() or db_path.is_symlink():
        raise ValueError("LoanSim database is missing or is a link")
    with _private_stage("loansim-restore-") as stage:
        raw, initial, source_digest = _snapshot_restore_source(backup_path, stage)
        if os.path.samefile(db_path, backup_path):
            raise ValueError("backup and active database must be different files")
        _check_database(raw)
        replacement = _temporary_copy(raw, stage, "candidate-")
        replacement_digest = _file_digest(replacement)
        _validate_snapshot(replacement)
        _sync_file(replacement)
        _recheck_restore_source(backup_path, initial, source_digest)
        actual_fingerprint = _restore_fingerprint(initial, source_digest, replacement_digest)
        if expected_digest is not None and actual_fingerprint != expected_digest:
            raise ValueError("restore source changed after validation")
        for suffix in ("-wal", "-shm", "-journal"):
            if Path(f"{db_path}{suffix}").exists():
                raise ValueError("active SQLite sidecar prevents safe replacement")
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        safety = db_path.with_name(
            f"{db_path.stem}-before-restore-{stamp}-{uuid4().hex[:8]}{db_path.suffix}"
        )
        backup_database(db_path, safety)
        _recheck_restore_source(backup_path, initial, source_digest)
        _publish_copy(replacement, db_path, replace_existing=True)
        return safety


def prepare_private_database(data_root: Path) -> Path:
    """Use a dedicated private directory, preserving an old root database."""
    root = Path(data_root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = root / PRIVATE_DIR_NAME
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        created_directory = False
    else:
        created_directory = True
    ensure_private_directory(directory, newly_created=created_directory)
    active = directory / "history.sqlite3"
    legacy = root / "history.sqlite3"
    if not legacy.exists() and not legacy.is_symlink():
        return active
    ensure_private_file(legacy)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{legacy}{suffix}")
        if sidecar.exists() or sidecar.is_symlink():
            ensure_private_file(sidecar)
            raise ValueError("legacy SQLite sidecar prevents private migration")
    digest = _file_digest(legacy)
    marker = directory / ".migration-source-sha256"
    if active.exists() or active.is_symlink():
        if active.is_symlink():
            raise ValueError("private database path is a link")
        if not marker.is_file() or marker.is_symlink():
            raise ValueError("ambiguous private database migration state")
        _migration_marker(directory, digest)
        validate_backup(active)
    else:
        _migration_marker(directory, digest)
        backup_database(legacy, active)
        validate_backup(active)
    if _file_digest(legacy) != digest:
        raise ValueError("legacy database changed during private migration")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safety = root / f"history-before-private-migration-{stamp}-{uuid4().hex[:8]}.sqlite3"
    os.rename(legacy, safety)
    _sync_directory(root)
    return active
