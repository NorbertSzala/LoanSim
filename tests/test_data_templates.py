"""Template persistence uses real SQLite files and copied scenario snapshots."""

import hashlib
import json
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from loansim.data.codec import encode_template_inputs
from loansim.data.repository import ScenarioRepository
from test_data_codec import sample_snapshot
from test_data_repository import _HISTORICAL_RATE_CSV, _historical_snapshot


def test_template_survives_source_scenario_deletion_and_can_be_renamed(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    expected_inputs = {**source.snapshot.original_inputs, "notes": ""}

    created = repo.create_template(source.id, "Reusable")
    assert created.name == "Reusable"
    assert created.inputs.original_inputs == expected_inputs
    assert [item.name for item in repo.list_templates()] == ["Reusable"]

    repo.delete(source.id)
    reopened = ScenarioRepository(db)
    stored = reopened.get_template(created.id)
    assert stored is not None
    assert stored.inputs.original_inputs == expected_inputs
    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT inputs_json FROM scenario_templates WHERE id=?", (created.id,)
        ).fetchone()
    assert row is not None
    assert '"result"' not in row[0]
    assert '"rows"' not in row[0]
    renamed = reopened.rename_template(created.id, "Edited template")
    assert renamed.name == "Edited template"
    assert renamed.created_at == created.created_at
    assert reopened.list_templates()[0].name == "Edited template"
    reopened.delete_template(created.id)
    assert reopened.list_templates() == ()


def test_schema_seven_database_migrates_without_changing_saved_scenarios(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(db) as connection:
        connection.execute("DROP TABLE scenario_templates")
        connection.execute("PRAGMA user_version = 7")

    migrated = ScenarioRepository(db)

    assert migrated.get(source.id) == source
    assert migrated.list_templates() == ()
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 8


def test_template_rejects_missing_source_and_blank_name_without_write(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    source = repo.save("Original", "#3355AA", "", sample_snapshot())

    with pytest.raises(KeyError):
        repo.create_template("missing", "Reusable")
    with pytest.raises(ValueError, match="name"):
        repo.create_template(source.id, "   ")
    assert repo.list_templates() == ()


def test_template_uses_latest_saved_color_and_notes_after_metadata_update(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    initial = replace(
        snapshot,
        original_inputs={
            **snapshot.original_inputs,
            "fields": {"name": "Old", "color": "#3355AA"},
            "notes": "Old note",
        },
    )
    saved = repo.save("Old", "#3355AA", "Old note", initial)
    repo.save(
        "Current",
        "#AA5533",
        "Current note",
        initial,
        scenario_id=saved.id,
        save_kind="metadata_only",
    )

    template = repo.create_template(saved.id, "Reusable")

    fields = template.inputs.original_inputs["fields"]
    assert isinstance(fields, dict)
    assert fields["name"] == "Current"
    assert fields["color"] == "#AA5533"
    assert template.inputs.original_inputs["notes"] == "Current note"


def test_template_creation_uses_one_metadata_version_during_concurrent_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    snapshot = replace(
        sample_snapshot(),
        original_inputs={
            "fields": {"name": "Old", "color": "#3355AA"},
            "notes": "Old note",
        },
    )
    saved = repo.save("Old", "#3355AA", "Old note", snapshot)
    original_transaction = repo._transaction
    updated = False

    @contextmanager
    def update_before_write() -> Iterator[sqlite3.Connection]:
        nonlocal updated
        if not updated:
            updated = True
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(
                    ScenarioRepository(db).save,
                    "Current",
                    "#AA5533",
                    "Current note",
                    snapshot,
                    scenario_id=saved.id,
                    save_kind="metadata_only",
                ).result(timeout=3)
        with original_transaction() as connection:
            yield connection

    monkeypatch.setattr(repo, "_transaction", update_before_write)
    try:
        created = repo.create_template(saved.id, "Reusable")
    except ValueError as error:
        assert "source scenario changed" in str(error)
        assert repo.list_templates() == ()
    else:
        fields = created.inputs.original_inputs["fields"]
        assert isinstance(fields, dict)
        assert fields["name"] == "Current"
        assert fields["color"] == "#AA5533"
        assert created.inputs.original_inputs["notes"] == "Current note"


def test_template_accepts_valid_noncanonical_snapshot_json(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT snapshot_json FROM scenarios WHERE id=?", (source.id,)
        ).fetchone()
        assert row is not None
        reformatted = json.dumps(json.loads(row[0]), indent=2, ensure_ascii=False)
        connection.execute(
            "UPDATE scenarios SET snapshot_json=?, snapshot_sha256=? WHERE id=?",
            (reformatted, hashlib.sha256(reformatted.encode()).hexdigest(), source.id),
        )
    assert repo.get(source.id) is not None

    template = repo.create_template(source.id, "Reusable")

    assert template.inputs.terms == source.snapshot.terms
    assert repo.get_template(template.id) == template


def test_template_rejects_snapshot_reformat_during_creation_without_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    original_transaction = repo._transaction
    updated = False

    @contextmanager
    def reformat_before_write() -> Iterator[sqlite3.Connection]:
        nonlocal updated
        if not updated:
            updated = True
            with sqlite3.connect(db) as connection:
                row = connection.execute(
                    "SELECT snapshot_json FROM scenarios WHERE id=?", (source.id,)
                ).fetchone()
                assert row is not None
                reformatted = json.dumps(json.loads(row[0]), indent=2)
                connection.execute(
                    "UPDATE scenarios SET snapshot_json=?, snapshot_sha256=? WHERE id=?",
                    (reformatted, hashlib.sha256(reformatted.encode()).hexdigest(), source.id),
                )
        with original_transaction() as connection:
            yield connection

    monkeypatch.setattr(repo, "_transaction", reformat_before_write)
    with pytest.raises(ValueError, match="source scenario changed"):
        repo.create_template(source.id, "Reusable")
    assert repo.list_templates() == ()


def test_template_rejects_snapshot_reformat_between_source_and_digest_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    original_get = repo.get

    def get_then_reformat(scenario_id: str) -> object:
        record = original_get(scenario_id)
        with sqlite3.connect(db) as connection:
            row = connection.execute(
                "SELECT snapshot_json FROM scenarios WHERE id=?", (scenario_id,)
            ).fetchone()
            assert row is not None
            reformatted = json.dumps(json.loads(row[0]), indent=2)
            connection.execute(
                "UPDATE scenarios SET snapshot_json=?, snapshot_sha256=? WHERE id=?",
                (reformatted, hashlib.sha256(reformatted.encode()).hexdigest(), scenario_id),
            )
        return record

    monkeypatch.setattr(repo, "get", get_then_reformat)
    with pytest.raises(ValueError, match="source scenario changed"):
        repo.create_template(source.id, "Reusable")
    assert repo.list_templates() == ()


def test_template_payload_excludes_non_input_snapshot_data(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = replace(
        sample_snapshot(),
        original_inputs={
            "price": "1250.00",
            "down_payment": "250.00",
            "result": {"personal_data": "old result"},
            "schedule": ["old schedule"],
            "derived_inputs": {"personal_data": "old derivation"},
            "unrecognized": {"personal_data": "unrelated"},
        },
    )
    source = repo.save("Original", "#3355AA", "", snapshot)

    template = repo.create_template(source.id, "Reusable")

    assert template.inputs.original_inputs == {
        "price": "1250.00",
        "down_payment": "250.00",
        "notes": "",
    }


def test_template_payload_excludes_unrecognized_form_fields(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = replace(
        sample_snapshot(),
        original_inputs={
            "fields": {
                "name": "Original",
                "price": "1250.00",
                "result": "old result",
            },
            "locks": ["price", "result"],
        },
    )
    source = repo.save("Original", "#3355AA", "", snapshot)

    template = repo.create_template(source.id, "Reusable")

    assert template.inputs.original_inputs["fields"] == {
        "name": "Original",
        "price": "1250.00",
        "color": "#3355AA",
    }
    assert template.inputs.original_inputs["locks"] == ["price"]


def test_template_omits_non_csv_backtest_data(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = replace(
        sample_snapshot(),
        original_inputs={"historical_backtest": {"historical_months": 99}},
    )
    source = repo.save("Original", "#3355AA", "", snapshot)

    template = repo.create_template(source.id, "Reusable")

    assert "historical_backtest" not in template.inputs.original_inputs


def test_template_keeps_only_necessary_csv_provenance(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    snapshot = _historical_snapshot(series)
    details = snapshot.original_inputs["historical_backtest"]
    assert isinstance(details, dict)
    altered = replace(
        snapshot,
        original_inputs={
            **snapshot.original_inputs,
            "historical_backtest": {**details, "old_result_summary": "private"},
        },
    )
    source = repo.save("Historical", "#3355AA", "", altered)

    template = repo.create_template(source.id, "Reusable")

    assert template.inputs.original_inputs["historical_backtest"] == {
        key: details[key]
        for key in (
            "source_verified",
            "source_classifications",
            "mapping_assumption",
            "as_of_date",
        )
    }


def test_historical_template_payload_omits_result_counts_and_derived_state(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    source = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))

    template = repo.create_template(source.id, "Reusable")

    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT inputs_json FROM scenario_templates WHERE id=?", (template.id,)
        ).fetchone()
    assert row is not None
    document = json.loads(row[0])
    inputs = document["inputs"]
    assert set(inputs) == {"original_inputs", "terms", "rate_plan", "overpayments", "charges"}
    assert "result" not in inputs
    assert "schedule" not in inputs
    assert "derived_inputs" not in inputs
    original = inputs["original_inputs"]["__dict__"]
    details = original["historical_backtest"]["__dict__"]
    assert "historical_months" not in details
    assert "future_constant_months" not in details
    assert original["historical_series_sha256"] == series.content_sha256


def test_template_detects_modified_input_bytes(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", sample_snapshot())
    template = repo.create_template(source.id, "Reusable")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenario_templates SET inputs_json=? WHERE id=?",
            ("{}", template.id),
        )

    with pytest.raises(ValueError, match="integrity"):
        repo.get_template(template.id)


def test_historical_template_retains_csv_link_and_blocks_source_deletion(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    source = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))
    template = repo.create_template(source.id, "Historical template")
    repo.delete(source.id)

    with pytest.raises(ValueError, match="linked"):
        repo.delete_rate_series(series.content_sha256)
    stored = repo.get_template(template.id)
    assert stored is not None
    assert stored.inputs.original_inputs["historical_series_sha256"] == series.content_sha256

    repo.delete_template(template.id)
    repo.delete_rate_series(series.content_sha256)
    assert repo.get_rate_series(series.content_sha256) is None


def test_historical_template_rejects_a_rewritten_rate_path_under_old_csv_link(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    source = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))
    template = repo.create_template(source.id, "Historical template")
    changed = replace(template.inputs, rate_plan=sample_snapshot().rate_plan)
    payload = encode_template_inputs(changed)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenario_templates SET inputs_json=?, inputs_sha256=? WHERE id=?",
            (payload, hashlib.sha256(payload.encode()).hexdigest(), template.id),
        )

    with pytest.raises(ValueError, match="historical"):
        repo.get_template(template.id)


def test_rename_does_not_commit_when_linked_csv_is_corrupt(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    source = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))
    template = repo.create_template(source.id, "Before")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE rate_series_versions SET raw_csv=? WHERE content_sha256=?",
            (b"corrupted", series.content_sha256),
        )

    with pytest.raises(ValueError, match="integrity"):
        repo.rename_template(template.id, "After")
    assert repo.list_templates()[0].name == "Before"
