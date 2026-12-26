"""Atomic report writes and collision handling."""

import os
import stat
from pathlib import Path

import pytest

from loansim.reporting.file import write_export


def test_new_export_uses_a_sibling_temporary_file(tmp_path: Path) -> None:
    target = tmp_path / "raport.pdf"
    write_export(target, b"new report")
    assert target.read_bytes() == b"new report"
    assert list(tmp_path.iterdir()) == [target]
    if os.name != "nt":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_existing_export_requires_explicit_replacement(tmp_path: Path) -> None:
    target = tmp_path / "raport.xlsx"
    target.write_bytes(b"old report")
    with pytest.raises(FileExistsError):
        write_export(target, b"new report")
    assert target.read_bytes() == b"old report"
    assert list(tmp_path.iterdir()) == [target]

    write_export(target, b"new report", replace_existing=True)
    assert target.read_bytes() == b"new report"
    assert list(tmp_path.iterdir()) == [target]


def test_failed_replacement_preserves_destination_and_cleans_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "raport.pdf"
    target.write_bytes(b"old report")

    def fail(_source: Path, _destination: Path) -> None:
        raise OSError("write interrupted")

    monkeypatch.setattr("loansim.reporting.file.os.replace", fail)
    with pytest.raises(OSError, match="write interrupted"):
        write_export(target, b"new report", replace_existing=True)
    assert target.read_bytes() == b"old report"
    assert list(tmp_path.iterdir()) == [target]
