"""Manual SQLite backup and guarded restore with real database files."""

import os
import shutil
import sqlite3
import stat
from pathlib import Path
from typing import BinaryIO

import pytest

import loansim.data.backup as backup_module
from loansim.data.backup import (
    PRIVATE_DIR_NAME,
    backup_database,
    prepare_private_database,
    restore_database,
    validate_backup,
)
from loansim.data.repository import ScenarioRepository
from test_data_codec import sample_snapshot
from test_data_repository import _HISTORICAL_RATE_CSV


def test_sync_file_uses_writable_descriptor_without_changing_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = tmp_path / "candidate.sqlite3"
    original_bytes = b"synthetic SQLite copy"
    candidate.write_bytes(original_bytes)
    original_fsync = os.fsync

    def require_writable(descriptor: int) -> None:
        assert os.write(descriptor, b"") == 0
        original_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", require_writable)
    backup_module._sync_file(candidate)
    assert candidate.read_bytes() == original_bytes


def test_backup_restore_round_trip_retains_previous_database(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    assert backup_database(db, copy) == copy
    validate_backup(copy)
    second = repo.save("Second", "#3355AA", "", sample_snapshot())

    safety = restore_database(db, copy)

    assert safety.exists()
    assert first.id in {item.id for item in ScenarioRepository(db).list_scenarios()}
    assert second.id not in {item.id for item in ScenarioRepository(db).list_scenarios()}
    assert {item.id for item in ScenarioRepository(safety).list_scenarios()} == {
        first.id,
        second.id,
    }
    if os.name != "nt":
        assert stat.S_IMODE(copy.stat().st_mode) == 0o600
        assert stat.S_IMODE(safety.stat().st_mode) == 0o600
        assert stat.S_IMODE(db.stat().st_mode) == 0o600


def test_manual_copy_retains_scenarios_templates_csv_and_comparison_state(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#3355AA", "", sample_snapshot())
    repo.set_group(first.id, "Household")
    repo.set_labels(first.id, ("Candidate",))
    template = repo.create_template(first.id, "Reusable")
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    comparison = repo.save_comparison_set("Review", (first.id, second.id), visible_ids=(second.id,))
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    copied = ScenarioRepository(copy)
    assert copied.get(first.id) == repo.get(first.id)
    assert copied.get(second.id) == repo.get(second.id)
    assert copied.get_template(template.id) == template
    assert copied.get_rate_series(series.content_sha256) == series
    assert copied.get_comparison_set(comparison.id) == comparison
    repo.save("Later", "#3355AA", "", sample_snapshot())
    safety = restore_database(db, copy, expected_digest=validate_backup(copy))
    restored = ScenarioRepository(db)
    assert len(ScenarioRepository(safety).list_scenarios()) == 3
    assert restored.list_scenarios() == copied.list_scenarios()
    assert restored.get(first.id) == copied.get(first.id)
    assert restored.get_template(template.id) == template
    assert restored.get_rate_series(series.content_sha256) == series
    assert restored.get_comparison_set(comparison.id) == comparison


def test_corrupt_or_unrelated_backup_cannot_replace_live_database(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"not SQLite")
    foreign = tmp_path / "foreign.sqlite3"
    with sqlite3.connect(foreign) as connection:
        connection.execute("CREATE TABLE unrelated (value TEXT)")
        connection.execute("PRAGMA user_version=1")
    for candidate in (corrupt, foreign):
        with pytest.raises((ValueError, sqlite3.DatabaseError)):
            validate_backup(candidate)
        with pytest.raises((ValueError, sqlite3.DatabaseError)):
            restore_database(db, candidate)
    assert {item.id for item in ScenarioRepository(db).list_scenarios()} == {saved.id}
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_newer_schema_and_damaged_record_cannot_replace_live_database(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    newer = tmp_path / "newer.sqlite3"
    damaged = tmp_path / "damaged.sqlite3"
    backup_database(db, newer)
    backup_database(db, damaged)
    with sqlite3.connect(newer) as connection:
        connection.execute("PRAGMA user_version=999")
    with sqlite3.connect(damaged) as connection:
        connection.execute("UPDATE scenarios SET snapshot_json='broken' WHERE id=?", (saved.id,))
    for candidate in (newer, damaged):
        with pytest.raises((ValueError, sqlite3.DatabaseError)):
            validate_backup(candidate)
        with pytest.raises((ValueError, sqlite3.DatabaseError)):
            restore_database(db, candidate)
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


@pytest.mark.parametrize("suffix", ("-journal", "-wal", "-shm"))
def test_live_sidecar_refuses_restore_without_safety_copy(tmp_path: Path, suffix: str) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    sidecar = Path(f"{db}{suffix}")
    sidecar.write_bytes(b"recoverable state")
    with pytest.raises(ValueError, match="sidecar"):
        restore_database(db, copy)
    assert sidecar.read_bytes() == b"recoverable state"
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_failed_replacement_preserves_live_database_and_safety_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    old = repo.save("Old", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    newer = repo.save("New", "#3355AA", "", sample_snapshot())

    def fail(_source: Path, _destination: Path) -> None:
        raise OSError("replacement denied")

    monkeypatch.setattr("loansim.data.backup.os.replace", fail)
    with pytest.raises(OSError, match="replacement denied"):
        restore_database(db, copy)
    assert {item.id for item in ScenarioRepository(db).list_scenarios()} == {old.id, newer.id}
    safety = list(tmp_path.glob("history-before-restore-*"))
    assert len(safety) == 1
    assert {item.id for item in ScenarioRepository(safety[0]).list_scenarios()} == {
        old.id,
        newer.id,
    }
    assert not list(tmp_path.glob(".history.sqlite3.restore.*"))


def test_backup_never_overwrites_existing_file(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    copy = tmp_path / "manual.sqlite3"
    copy.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        backup_database(db, copy)
    assert copy.read_bytes() == b"keep"


def test_interrupted_manual_copy_leaves_no_destination_or_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"

    def interrupt(source: BinaryIO, output: BinaryIO) -> None:
        output.write(b"partial")
        raise OSError("copy interrupted")

    monkeypatch.setattr(shutil, "copyfileobj", interrupt)
    with pytest.raises(OSError, match="copy interrupted"):
        backup_database(db, copy)
    assert not copy.exists()
    assert not list(tmp_path.glob(".manual.sqlite3.*.tmp"))
    assert ScenarioRepository(db).get(saved.id) is not None


def test_restore_source_symlink_is_rejected_without_creating_safety_copy(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    link = tmp_path / "selected.sqlite3"
    try:
        link.symlink_to(copy)
    except (NotImplementedError, OSError):
        pytest.skip("filesystem does not permit symlinks")

    with pytest.raises(ValueError, match="link"):
        validate_backup(link)
    with pytest.raises(ValueError, match="link"):
        restore_database(db, link)
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_restore_rechecks_source_before_creating_safety_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    expected = validate_backup(copy)
    original = backup_module._validate_snapshot
    link = tmp_path / "replacement-link"
    try:
        link.symlink_to(db)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows token cannot create a symlink")
        raise

    def switch_source(path: Path) -> None:
        original(path)
        link.replace(copy)

    monkeypatch.setattr(backup_module, "_validate_snapshot", switch_source)
    with pytest.raises(ValueError, match="link"):
        restore_database(db, copy, expected_digest=expected)
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_restore_rechecks_source_sidecars_before_creating_safety_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    expected = validate_backup(copy)
    original = backup_module._validate_snapshot
    sidecar = Path(f"{copy}-wal")

    def add_sidecar(path: Path) -> None:
        original(path)
        sidecar.write_bytes(b"recoverable state")

    monkeypatch.setattr(backup_module, "_validate_snapshot", add_sidecar)
    with pytest.raises(ValueError, match="sidecar"):
        restore_database(db, copy, expected_digest=expected)
    assert sidecar.read_bytes() == b"recoverable state"
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_regular_restore_source_through_linked_parent_is_permitted(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    linked_parent = tmp_path / "alias"
    try:
        linked_parent.symlink_to(tmp_path, target_is_directory=True)
    except (NotImplementedError, OSError):
        pytest.skip("filesystem does not permit directory symlinks")
    assert validate_backup(linked_parent / copy.name) == validate_backup(copy)


def test_identical_replacement_after_validation_preserves_live_and_previous_safety_copy(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db)
    selected = tmp_path / "selected.sqlite3"
    backup_database(db, selected)
    safety = restore_database(db, selected)
    before = db.read_bytes(), safety.read_bytes()
    expected = validate_backup(selected)
    replacement = tmp_path / "replacement"
    shutil.copyfile(selected, replacement)
    replacement.replace(selected)
    with pytest.raises(ValueError, match="changed"):
        restore_database(db, selected, expected_digest=expected)
    assert (db.read_bytes(), safety.read_bytes()) == before
    assert list(tmp_path.glob("history-before-restore-*")) == [safety]


def test_changed_source_after_gui_validation_is_refused_before_safety_copy(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    expected = validate_backup(copy)
    with sqlite3.connect(copy) as connection:
        connection.execute("UPDATE scenarios SET name='Altered' WHERE id=?", (saved.id,))
    with pytest.raises(ValueError, match="changed"):
        restore_database(db, copy, expected_digest=expected)
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


@pytest.mark.parametrize("use_symlink", (False, True), ids=("regular-file", "symlink"))
def test_restore_uses_selected_file_when_path_is_swapped_during_sqlite_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, use_symlink: bool
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    selected = tmp_path / "selected.sqlite3"
    backup_database(db, selected)
    second = repo.save("Second", "#3355AA", "", sample_snapshot())
    other = tmp_path / "other.sqlite3"
    backup_database(db, other)
    expected = validate_backup(selected)
    original_copy = backup_module._temporary_copy
    switched = False

    def swap_during_copy(source: Path, directory: Path, prefix: str) -> Path:
        nonlocal switched
        if not source.name.startswith("source-"):
            return original_copy(source, directory, prefix)
        parked = tmp_path / "selected-parked.sqlite3"
        selected.rename(parked)
        try:
            if use_symlink:
                selected.symlink_to(other)
            else:
                shutil.copyfile(other, selected)
        except (NotImplementedError, OSError):
            parked.rename(selected)
            if not use_symlink:
                raise
            pytest.skip("filesystem does not permit symlinks")
        try:
            switched = True
            return original_copy(source, directory, prefix)
        finally:
            selected.unlink()
            parked.rename(selected)

    monkeypatch.setattr(backup_module, "_temporary_copy", swap_during_copy)
    with pytest.raises(ValueError, match="changed"):
        restore_database(db, selected, expected_digest=expected)
    assert switched
    live_ids = {item.id for item in ScenarioRepository(db).list_scenarios()}
    assert live_ids == {first.id, second.id}
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_restore_rejects_link_swap_between_stat_and_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    selected = tmp_path / "selected.sqlite3"
    backup_database(db, selected)
    other = tmp_path / "other.sqlite3"
    backup_database(db, other)
    expected = validate_backup(selected)
    original_open = os.open
    switched = False

    def swap_before_open(
        path: os.PathLike[str] | str,
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal switched

        def open_original() -> int:
            if dir_fd is None:
                return original_open(path, flags, mode)
            return original_open(path, flags, mode, dir_fd=dir_fd)

        if Path(path) != selected:
            return open_original()
        parked = tmp_path / "selected-parked.sqlite3"
        selected.rename(parked)
        try:
            selected.symlink_to(other)
        except (NotImplementedError, OSError):
            parked.rename(selected)
            pytest.skip("filesystem does not permit symlinks")
        try:
            switched = True
            return open_original()
        finally:
            selected.unlink()
            parked.rename(selected)

    monkeypatch.setattr("loansim.data.backup.os.open", swap_before_open)
    with pytest.raises(ValueError, match="changed"):
        restore_database(db, selected, expected_digest=expected)
    assert switched
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_active_wal_restore_source_is_refused_without_losing_state(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("Original", "#3355AA", "", sample_snapshot())
    source = tmp_path / "manual.sqlite3"
    backup_database(db, source)
    later = repo.save("Later", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(source) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("UPDATE scenarios SET name='From WAL' WHERE id=?", (first.id,))
        connection.commit()
        wal = Path(f"{source}-wal")
        assert wal.is_file()
        wal_bytes = wal.read_bytes()
        with pytest.raises(ValueError, match="sidecar"):
            validate_backup(source)
        with pytest.raises(ValueError, match="sidecar"):
            restore_database(db, source)
        assert wal.read_bytes() == wal_bytes
        assert ScenarioRepository(db).get(later.id) is not None
        assert not list(tmp_path.glob("history-before-restore-*"))


@pytest.mark.parametrize("suffix", ("-journal", "-wal", "-shm"))
def test_restore_source_sidecars_are_refused_before_safety_copy(
    tmp_path: Path, suffix: str
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Current", "#3355AA", "", sample_snapshot())
    source = tmp_path / "manual.sqlite3"
    backup_database(db, source)
    sidecar = Path(f"{source}{suffix}")
    sidecar.write_bytes(b"recoverable state")
    with pytest.raises(ValueError, match="sidecar"):
        validate_backup(source)
    with pytest.raises(ValueError, match="sidecar"):
        restore_database(db, source)
    assert sidecar.read_bytes() == b"recoverable state"
    assert ScenarioRepository(db).get(saved.id) is not None
    assert not list(tmp_path.glob("history-before-restore-*"))


def test_private_location_migrates_existing_database_and_retains_original(
    tmp_path: Path,
) -> None:
    legacy = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(legacy).save("Original", "#3355AA", "", sample_snapshot())

    active = prepare_private_database(tmp_path)

    assert active == tmp_path / PRIVATE_DIR_NAME / "history.sqlite3"
    assert not legacy.exists()
    safety = list(tmp_path.glob("history-before-private-migration-*.sqlite3"))
    assert len(safety) == 1
    assert ScenarioRepository(active).get(saved.id) is not None
    assert ScenarioRepository(safety[0]).get(saved.id) is not None
    assert prepare_private_database(tmp_path) == active
    assert len(list(tmp_path.glob("history-before-private-migration-*.sqlite3"))) == 1
    if os.name != "nt":
        assert stat.S_IMODE(active.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(active.stat().st_mode) == 0o600
        assert stat.S_IMODE(safety[0].stat().st_mode) == 0o600


@pytest.mark.parametrize("suffix", ("-journal", "-wal", "-shm"))
def test_private_location_rejects_legacy_sidecar_without_moving_data(
    tmp_path: Path, suffix: str
) -> None:
    legacy = tmp_path / "history.sqlite3"
    ScenarioRepository(legacy)
    sidecar = Path(f"{legacy}{suffix}")
    sidecar.write_bytes(b"potential recovery data")

    with pytest.raises(ValueError, match="sidecar"):
        prepare_private_database(tmp_path)

    assert legacy.exists()
    assert sidecar.exists()
    assert not (tmp_path / PRIVATE_DIR_NAME / "history.sqlite3").exists()


def test_private_location_recovers_after_rename_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(legacy).save("Original", "#3355AA", "", sample_snapshot())
    real_rename = os.rename
    attempts = 0

    def once(source: Path, destination: Path) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("rename denied")
        real_rename(source, destination)

    monkeypatch.setattr("loansim.data.backup.os.rename", once)
    with pytest.raises(OSError, match="rename denied"):
        prepare_private_database(tmp_path)
    assert legacy.exists()
    active = tmp_path / PRIVATE_DIR_NAME / "history.sqlite3"
    assert ScenarioRepository(active).get(saved.id) is not None
    assert prepare_private_database(tmp_path) == active
    assert not legacy.exists()
    assert len(list(tmp_path.glob("history-before-private-migration-*.sqlite3"))) == 1


def test_private_location_refuses_ambiguous_existing_files(tmp_path: Path) -> None:
    legacy = tmp_path / "history.sqlite3"
    ScenarioRepository(legacy)
    private = tmp_path / PRIVATE_DIR_NAME
    private.mkdir()
    active = private / "history.sqlite3"
    ScenarioRepository(active)

    with pytest.raises(ValueError, match="ambiguous"):
        prepare_private_database(tmp_path)

    assert legacy.exists()
    assert active.exists()
    assert not list(tmp_path.glob("history-before-private-migration-*.sqlite3"))


def test_private_location_refuses_changed_source_after_interrupted_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(legacy)
    repo.save("Initial", "#3355AA", "", sample_snapshot())
    real_rename = os.rename

    def fail(_source: Path, _destination: Path) -> None:
        raise OSError("rename denied")

    monkeypatch.setattr("loansim.data.backup.os.rename", fail)
    with pytest.raises(OSError, match="rename denied"):
        prepare_private_database(tmp_path)
    monkeypatch.setattr("loansim.data.backup.os.rename", real_rename)
    repo.save("Later", "#3355AA", "", sample_snapshot())

    with pytest.raises(ValueError, match="changed"):
        prepare_private_database(tmp_path)

    assert legacy.exists()
    assert (tmp_path / PRIVATE_DIR_NAME / "history.sqlite3").exists()
