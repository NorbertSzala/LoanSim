"""Keep a single Qt application alive across GUI tests."""

from collections.abc import Iterator

import pytest

_APPLICATION: object | None = None


@pytest.fixture(scope="session", autouse=True)
def _qt_application() -> Iterator[None]:
    """Avoid repeated Qt creation and drain outstanding workers at teardown."""
    from PySide6.QtCore import QCoreApplication, QEvent, QThreadPool
    from PySide6.QtWidgets import QApplication

    global _APPLICATION
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])
    _APPLICATION = app
    yield
    if not QThreadPool.globalInstance().waitForDone(30_000):
        raise RuntimeError("Qt worker pool remained active after the test session")
    app.processEvents()
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
