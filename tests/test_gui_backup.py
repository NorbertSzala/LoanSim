"""Offscreen manual backup and restore controls."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from loansim.data.backup import PRIVATE_DIR_NAME, backup_database
from loansim.data.repository import ScenarioRepository
from loansim.gui.main_window import create_window
from loansim.gui.strings import localize_backup_error
from test_data_codec import sample_snapshot


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("asynchronous operation did not finish")


def test_manual_backup_and_confirmed_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    window.show()
    _until(app, lambda: not window._tasks)
    copy = tmp_path / "manual.sqlite3"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(copy), ""))
    window._backup_database()
    _until(app, lambda: copy.exists() and not window._tasks)
    assert copy.is_file()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(copy), ""))
    questions: list[str] = []

    def refuse(*args: object) -> QMessageBox.StandardButton:
        questions.append(str(args[2]))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", refuse)
    window._restore_database()
    _until(app, lambda: not window._tasks)
    assert len(questions) == 1
    assert "Niezapisane dane formularza" in questions[0]
    assert window.isVisible()
    assert not list(tmp_path.glob("history-before-restore-*"))

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    window._restore_database()
    _until(app, lambda: not window.isVisible())
    assert len(list(tmp_path.glob("history-before-restore-*"))) == 1
    assert ScenarioRepository(db).list_scenarios() == ()


def test_invalid_copy_never_reaches_restore_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    window.show()
    _until(app, lambda: not window._tasks)
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"not a database")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(corrupt), ""))
    questions: list[str] = []
    warnings: list[str] = []

    def reject_question(*args: object) -> QMessageBox.StandardButton:
        questions.append(str(args[2]))
        return QMessageBox.StandardButton.No

    def capture_warning(*args: object) -> QMessageBox.StandardButton:
        warnings.append(str(args[2]))
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "question", reject_question)
    monkeypatch.setattr(QMessageBox, "warning", capture_warning)
    window._restore_database()
    _until(app, lambda: bool(warnings) and not window._tasks)
    assert not questions
    assert "prawidłową kopią" in warnings[0]
    assert window.isVisible()
    window.close()


def test_active_worker_blocks_copy_and_restore_dialogs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    _until(app, lambda: not window._tasks)
    window._tasks.append(object())  # type: ignore[arg-type]
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: pytest.fail("dialog opened"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: pytest.fail("dialog opened"))
    window._backup_database()
    window._restore_database()
    assert window._tasks
    window._tasks.clear()
    window.close()


def test_symlink_copy_never_reaches_restore_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    window.show()
    _until(app, lambda: not window._tasks)
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    link = tmp_path / "selected.sqlite3"
    try:
        link.symlink_to(copy)
    except (NotImplementedError, OSError):
        window.close()
        pytest.skip("filesystem does not permit symlinks")
    dialog_options: list[QFileDialog.Option] = []

    def select_link(*args: object) -> tuple[str, str]:
        assert isinstance(args[5], QFileDialog.Option)
        dialog_options.append(args[5])
        return str(link), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", select_link)
    questions: list[str] = []
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: questions.append(str(args[2])))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(str(args[2])))
    window._restore_database()
    _until(app, lambda: bool(warnings) and not window._tasks)
    assert not questions
    assert dialog_options == [QFileDialog.Option.DontResolveSymlinks]
    assert not list(tmp_path.glob("history-before-restore-*"))
    assert window.isVisible()
    window.close()


def test_source_sidecar_never_reaches_restore_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    window.show()
    _until(app, lambda: not window._tasks)
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    sidecar = Path(f"{copy}-wal")
    sidecar.write_bytes(b"recoverable state")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(copy), ""))
    questions: list[str] = []
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: questions.append(str(args[2])))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(str(args[2])))
    window._restore_database()
    _until(app, lambda: bool(warnings) and not window._tasks)
    assert not questions
    assert "Baza jest używana przez SQLite" in warnings[0]
    assert sidecar.read_bytes() == b"recoverable state"
    assert not list(tmp_path.glob("history-before-restore-*"))
    assert window.isVisible()
    window.close()


def test_source_changed_to_symlink_at_confirmation_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    link = tmp_path / "replacement-link"
    try:
        link.symlink_to(db)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows token cannot create a symlink")
        raise
    window = create_window(db_path=db)
    window.show()
    _until(app, lambda: not window._tasks)
    saved = ScenarioRepository(db).save("Current", "#3355AA", "", sample_snapshot())
    copy = tmp_path / "manual.sqlite3"
    backup_database(db, copy)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(copy), ""))
    questions: list[str] = []
    warnings: list[str] = []

    def switch_at_confirmation(*args: object) -> QMessageBox.StandardButton:
        questions.append(str(args[2]))
        link.replace(copy)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", switch_at_confirmation)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(str(args[2])))
    window._restore_database()
    _until(app, lambda: bool(warnings) and not window._tasks)
    assert len(questions) == 1
    assert not list(tmp_path.glob("history-before-restore-*"))
    assert ScenarioRepository(db).get(saved.id) is not None
    assert window.isVisible()
    window.close()


def test_migration_errors_are_explained_in_polish() -> None:
    assert "dziennika SQLite" in localize_backup_error(
        "legacy SQLite sidecar prevents private migration"
    )
    assert "dwie bazy" in localize_backup_error("ambiguous private database migration state")
    assert "zmieniła się" in localize_backup_error("restore source changed after validation")


def test_copy_controls_wait_for_private_location_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    _until(app, lambda: not window._tasks)
    window._legacy_data_root = tmp_path
    window._private_location_ready = False
    warnings: list[str] = []

    def capture_warning(*args: object) -> QMessageBox.StandardButton:
        warnings.append(str(args[2]))
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "warning", capture_warning)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: pytest.fail("dialog opened"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: pytest.fail("dialog opened"))
    window._backup_database()
    window._restore_database()
    assert len(warnings) == 2
    assert all("migracji" in message for message in warnings)
    window.close()


@pytest.mark.skipif(os.name != "nt", reason="Windows default data location")
def test_windows_custom_data_root_migrates_before_gui_history_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    old = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(old).save("Original", "#3355AA", "", sample_snapshot())
    monkeypatch.setenv("LOANSIM_DATA_DIR", str(tmp_path))

    window = create_window()
    window.show()
    _until(app, lambda: not window._tasks and window.history.scenarios.count() == 1)

    assert window.db_path == tmp_path / PRIVATE_DIR_NAME / "history.sqlite3"
    assert ScenarioRepository(window.db_path).get(saved.id) is not None
    assert not old.exists()
    assert len(list(tmp_path.glob("history-before-private-migration-*.sqlite3"))) == 1
    window.close()
