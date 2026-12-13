"""SQLite history tests with real files and transactions."""

import hashlib
import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

import pytest

from loansim.analysis.backtest import run_historical_backtest
from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import VariableRate
from loansim.data.codec import ScenarioSnapshot, encode_snapshot
from loansim.data.repository import ScenarioRepository
from loansim.providers.models import RateSeries
from loansim.providers.monthly import select_monthly_path
from test_data_codec import sample_snapshot

_RATE_CSV = (
    b"index_name,tenor,index_definition,source_name,observed_on,published_on,annual_percent,kind\n"
    b"TEST 1M,1M,Synthetic index,Synthetic test source,2025-01-02,2025-01-03,3.5,synthetic\n"
)
_HISTORICAL_RATE_CSV = (
    b"index_name,tenor,index_definition,source_name,observed_on,published_on,annual_percent,kind\n"
    b"TEST INDEX,1M,Fictional index,User test CSV,2024-12-30,2024-12-31,12,reconstructed\n"
    b"TEST INDEX,1M,Fictional index,User test CSV,2025-01-30,2025-01-31,24,reconstructed\n"
)


def _historical_snapshot(series: RateSeries) -> ScenarioSnapshot:
    terms = LoanTerms(Decimal("1000.00"), 2, date(2025, 1, 1), InstallmentType.DECLINING)
    path = select_monthly_path(
        series,
        start_date=terms.start_date,
        term_months=terms.term_months,
        margin=Decimal("0"),
        as_of_date=date(2025, 2, 1),
    )
    return run_historical_backtest(
        terms,
        path.rate_plan,
        OverpaymentPlan(),
        (),
        original_inputs={},
        derived_inputs={},
        series_sha256=series.content_sha256,
        source_verified=False,
        source_classifications=("reconstructed",),
        mapping_assumption=path.assumption,
    ).snapshot


def test_rate_import_is_immutable_and_survives_reopen_without_source_file(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    source = tmp_path / "rates.csv"
    source.write_bytes(_RATE_CSV)
    imported_at = datetime(2026, 11, 29, tzinfo=UTC)
    repo = ScenarioRepository(path)

    first = repo.import_rate_series(source.read_bytes(), imported_at=imported_at)
    source.unlink()
    second = repo.import_rate_series(_RATE_CSV, imported_at=datetime(2026, 11, 30, tzinfo=UTC))
    reopened = ScenarioRepository(path)

    assert first.content_sha256 == hashlib.sha256(_RATE_CSV).hexdigest()
    assert second == first
    assert reopened.get_rate_series(first.content_sha256) == first
    assert reopened.list_rate_series() == (first,)


def test_rate_import_keeps_changed_file_as_a_separate_version(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.import_rate_series(_RATE_CSV, imported_at=datetime(2026, 11, 29, tzinfo=UTC))
    revised = _RATE_CSV.replace(b"3.5,synthetic", b"3.6,synthetic")
    second = repo.import_rate_series(revised, imported_at=datetime(2026, 11, 30, tzinfo=UTC))

    assert first.content_sha256 != second.content_sha256
    assert repo.get_rate_series(first.content_sha256) == first
    assert repo.get_rate_series(second.content_sha256) == second
    assert repo.list_rate_series() == (second, first)


def test_rate_import_rejects_invalid_csv_without_storing_a_version(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")

    with pytest.raises(ValueError, match="header"):
        repo.import_rate_series(
            b"not-a-rate-series", imported_at=datetime(2026, 11, 29, tzinfo=UTC)
        )

    assert repo.list_rate_series() == ()


def test_rate_version_integrity_detects_modified_source_bytes(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(path)
    saved = repo.import_rate_series(_RATE_CSV, imported_at=datetime(2026, 11, 29, tzinfo=UTC))
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE rate_series_versions SET raw_csv=? WHERE content_sha256=?",
            (_RATE_CSV + b" ", saved.content_sha256),
        )

    with pytest.raises(ValueError, match="integrity"):
        repo.get_rate_series(saved.content_sha256)


def test_linked_rate_version_cannot_be_deleted_until_all_scenarios_are_removed(
    tmp_path: Path,
) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    series = repo.import_rate_series(
        _HISTORICAL_RATE_CSV, imported_at=datetime(2026, 11, 29, tzinfo=UTC)
    )
    first = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))
    copy = repo.duplicate(first.id, "Historical copy")

    with pytest.raises(ValueError, match="linked"):
        repo.delete_rate_series(series.content_sha256)
    repo.delete(first.id)
    with pytest.raises(ValueError, match="linked"):
        repo.delete_rate_series(series.content_sha256)
    repo.delete(copy.id)
    repo.delete_rate_series(series.content_sha256)

    assert repo.get_rate_series(series.content_sha256) is None


def test_historical_scenario_cannot_reference_an_unknown_rate_version(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    original = dict(snapshot.original_inputs)
    original["historical_series_sha256"] = "a" * 64

    with pytest.raises(ValueError, match="missing"):
        repo.save("Historical", "#3355AA", "", replace(snapshot, original_inputs=original))

    assert repo.list_scenarios() == ()


def test_historical_scenario_rejects_an_unrelated_rate_plan_and_result(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    unrelated = sample_snapshot()
    claimed = replace(
        unrelated,
        original_inputs={
            **unrelated.original_inputs,
            **_historical_snapshot(series).original_inputs,
        },
    )

    with pytest.raises(ValueError, match="historical.*rate path|historical.*result"):
        repo.save("False history", "#3355AA", "", claimed)
    assert repo.list_scenarios() == ()


def test_historical_scenario_rejects_a_result_unrelated_to_its_csv_path(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    historical = _historical_snapshot(series)
    incorrect = replace(historical, result=sample_snapshot().result)

    with pytest.raises(ValueError, match="historical result"):
        repo.save("False result", "#3355AA", "", incorrect)
    assert repo.list_scenarios() == ()


def test_historical_form_rate_rows_must_match_saved_rate_plan_on_save_and_reopen(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    historical = _historical_snapshot(series)
    assert isinstance(historical.rate_plan, VariableRate)
    rows = [
        [
            str(point.period),
            str(point.index_annual),
            point.kind,
            point.source_name,
            point.observed_on.isoformat() if point.observed_on else "",
            point.published_on.isoformat() if point.published_on else "",
        ]
        for point in historical.rate_plan.observations
    ]
    consistent = replace(
        historical,
        original_inputs={**historical.original_inputs, "rate_path": rows},
    )
    saved = repo.save("Historical", "#3355AA", "", consistent)
    changed_rows = [row.copy() for row in rows]
    changed_rows[1] = ["2", "0.30", "hypothetical", "manual", "", ""]
    misleading = replace(
        historical,
        original_inputs={**historical.original_inputs, "rate_path": changed_rows},
    )

    with pytest.raises(ValueError, match="historical form rate path"):
        repo.save("Misleading", "#3355AA", "", misleading)
    with sqlite3.connect(db) as connection:
        payload = encode_snapshot(misleading)
        connection.execute(
            "UPDATE scenarios SET snapshot_json=?, snapshot_sha256=? WHERE id=?",
            (payload, hashlib.sha256(payload.encode()).hexdigest(), saved.id),
        )
    with pytest.raises(ValueError, match="historical form rate path"):
        repo.get(saved.id)


def test_historical_form_rate_fields_must_match_saved_rate_plan(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    historical = _historical_snapshot(series)
    assert isinstance(historical.rate_plan, VariableRate)
    fields = {
        "start_date": "2025-01-01",
        "term_months": "2",
        "index_name": historical.rate_plan.index_name,
        "index_annual": "0.12",
        "margin": "0",
        "nominal_annual": "0.12",
        "as_of_date": "2025-02-01",
    }
    consistent = replace(
        historical,
        original_inputs={**historical.original_inputs, "fields": fields},
    )
    repo.save("Historical", "#3355AA", "", consistent)
    misleading = replace(
        historical,
        original_inputs={
            **historical.original_inputs,
            "fields": {**fields, "index_annual": "0.30"},
        },
    )

    with pytest.raises(ValueError, match="historical form rate fields"):
        repo.save("Misleading", "#3355AA", "", misleading)


def test_reopen_rejects_missing_or_modified_linked_source(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    saved = repo.save("Historical", "#3355AA", "", _historical_snapshot(series))

    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE rate_series_versions SET raw_csv=? WHERE content_sha256=?",
            (_HISTORICAL_RATE_CSV + b" ", series.content_sha256),
        )
    with pytest.raises(ValueError, match="integrity"):
        repo.get(saved.id)

    with sqlite3.connect(db) as connection:
        connection.execute(
            "DELETE FROM rate_series_versions WHERE content_sha256=?", (series.content_sha256,)
        )
    with pytest.raises(ValueError, match="missing"):
        repo.get(saved.id)


def test_reopen_rejects_a_rewritten_rate_path_under_the_original_csv_hash(
    tmp_path: Path,
) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_HISTORICAL_RATE_CSV)
    historical = _historical_snapshot(series)
    saved = repo.save("Historical", "#3355AA", "", historical)
    assert isinstance(historical.rate_plan, VariableRate)
    first, second = historical.rate_plan.observations
    changed_plan = replace(
        historical.rate_plan,
        observations=(first, replace(second, index_annual=Decimal("0.30"))),
    )
    misleading = replace(
        historical,
        rate_plan=changed_plan,
        result=simulate(historical.terms, changed_plan, historical.overpayments),
    )
    payload = encode_snapshot(misleading)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenarios SET snapshot_json=?, snapshot_sha256=? WHERE id=?",
            (payload, hashlib.sha256(payload.encode()).hexdigest(), saved.id),
        )

    with pytest.raises(ValueError, match="historical rate path"):
        repo.get(saved.id)


def test_create_reopen_update_duplicate_delete(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    first = repo.save("Apartment", "#3355AA", "note", snapshot)
    assert first.id
    assert first.snapshot == snapshot
    assert datetime.fromisoformat(first.created_at).tzinfo is not None
    assert repo.get(first.id) == first
    assert [item.name for item in repo.list_scenarios()] == ["Apartment"]

    updated = repo.save(
        "Updated",
        "#3355AA",
        "new note",
        snapshot,
        scenario_id=first.id,
        save_kind="metadata_only",
    )
    assert updated.created_at == first.created_at
    assert updated.name == "Updated"
    copy = repo.duplicate(first.id, "Copy")
    assert copy.id != first.id
    assert copy.snapshot == snapshot
    assert {item.name for item in repo.list_scenarios()} == {"Updated", "Copy"}

    repo.delete(first.id)
    assert repo.get(first.id) is None
    assert repo.get(copy.id) == copy


def test_resaving_old_result_with_metadata_edit_preserves_engine_version(tmp_path: Path) -> None:
    # A name/input-state edit must not relabel an unchanged schedule as newly calculated.
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")
    updated_inputs = dict(first.snapshot.original_inputs)
    updated_inputs["name"] = "Renamed"
    updated = repo.save(
        "Renamed",
        first.color,
        first.notes,
        replace(first.snapshot, original_inputs=updated_inputs),
        scenario_id=first.id,
        save_kind="metadata_only",
    )

    assert updated.engine_version == "0.0.9"
    assert updated.snapshot.result == first.snapshot.result


def test_changed_result_without_explicit_version_uses_current_engine(tmp_path: Path) -> None:
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate

    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")
    new_rate = FixedRate(Decimal("0.08"))
    changed = replace(
        first.snapshot,
        rate_plan=new_rate,
        result=simulate(first.snapshot.terms, new_rate, first.snapshot.overpayments),
    )
    updated = repo.save(
        "Recalculated",
        first.color,
        first.notes,
        changed,
        scenario_id=first.id,
        save_kind="recalculated",
    )

    assert updated.engine_version == version("loansim")
    assert updated.snapshot.result != first.snapshot.result


def test_recalculation_with_identical_result_gets_current_engine_version(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")

    updated = repo.save(
        "Recalculated",
        first.color,
        first.notes,
        first.snapshot,
        scenario_id=first.id,
        save_kind="recalculated",
    )

    assert updated.snapshot.result == first.snapshot.result
    assert updated.engine_version == version("loansim")


def test_update_requires_explicit_save_kind(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")

    with pytest.raises(ValueError, match="save kind"):
        repo.save("Ambiguous", first.color, first.notes, first.snapshot, scenario_id=first.id)

    assert repo.get(first.id) == first


def test_metadata_only_update_rejects_changed_financial_result(tmp_path: Path) -> None:
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate

    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")
    new_rate = FixedRate(Decimal("0.08"))
    changed = replace(
        first.snapshot,
        rate_plan=new_rate,
        result=simulate(first.snapshot.terms, new_rate, first.snapshot.overpayments),
    )

    with pytest.raises(ValueError, match="financial"):
        repo.save(
            "Invalid",
            first.color,
            first.notes,
            changed,
            scenario_id=first.id,
            save_kind="metadata_only",
        )

    assert repo.get(first.id) == first


def test_metadata_only_update_rejects_changed_entered_financial_state(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")
    entered = dict(first.snapshot.original_inputs)
    entered["price"] = "9000.00"

    with pytest.raises(ValueError, match="financial"):
        repo.save(
            "Tampered",
            first.color,
            first.notes,
            replace(first.snapshot, original_inputs=entered),
            scenario_id=first.id,
            save_kind="metadata_only",
        )

    assert repo.get(first.id) == first


def test_metadata_only_update_rejects_changed_derived_provenance(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("Old", "#3355AA", "", sample_snapshot(), engine_version="0.0.9")
    derived = dict(first.snapshot.derived_inputs)
    derived["purchase_loan"] = {"value": "9000.00", "formula": "fabricated"}

    with pytest.raises(ValueError, match="financial"):
        repo.save(
            "Tampered",
            first.color,
            first.notes,
            replace(first.snapshot, derived_inputs=derived),
            scenario_id=first.id,
            save_kind="metadata_only",
        )

    assert repo.get(first.id) == first


def test_recalculation_does_not_overwrite_corrupted_history(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("Old", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenarios SET snapshot_json=? WHERE id=?", ("corrupted", first.id)
        )

    with pytest.raises(ValueError, match="integrity"):
        repo.save(
            "Recalculated",
            first.color,
            first.notes,
            first.snapshot,
            scenario_id=first.id,
            save_kind="recalculated",
        )

    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT name, snapshot_json FROM scenarios WHERE id=?", (first.id,)
        ).fetchone()
    assert row == ("Old", "corrupted")


def test_groups_and_named_comparison_sets_survive_reopen_and_missing_member(tmp_path: Path) -> None:
    # Catches lost grouping, lost selection order, and silent removal after deletion.
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())

    repo.set_group(first.id, "Offers")
    saved_set = repo.save_comparison_set("Two offers", (second.id, first.id))
    reopened = ScenarioRepository(db)

    grouped = reopened.get(first.id)
    assert grouped is not None and grouped.group_name == "Offers"
    assert {item.id: item.group_name for item in reopened.list_scenarios()}[first.id] == "Offers"
    comparison = reopened.get_comparison_set(saved_set.id)
    assert comparison is not None and comparison.scenario_ids == (second.id, first.id)
    assert [item.name for item in reopened.list_comparison_sets()] == ["Two offers"]

    reopened.delete(second.id)
    comparison = reopened.get_comparison_set(saved_set.id)
    assert comparison is not None and comparison.scenario_ids == (second.id, first.id)
    reopened.delete_comparison_set(saved_set.id)
    assert reopened.list_comparison_sets() == ()


def test_named_comparison_set_restores_view_settings_after_reopen(tmp_path: Path) -> None:
    # Catches a set that remembers its members but loses the chosen plot and hidden series.
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    saved = repo.save_comparison_set(
        "Interest view",
        (second.id, first.id),
        metric="cumulative_interest",
        axis="date",
        visible_ids=(first.id,),
    )

    restored = ScenarioRepository(db).get_comparison_set(saved.id)

    assert restored is not None
    assert restored.scenario_ids == (second.id, first.id)
    assert restored.metric == "cumulative_interest"
    assert restored.axis == "date"
    assert restored.visible_ids == (first.id,)


def test_named_comparison_set_rejects_invalid_view_without_overwriting(tmp_path: Path) -> None:
    # Catches an invalid metric or unrelated visible ID replacing a valid saved view.
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    saved = repo.save_comparison_set("Pair", (first.id, second.id))

    with pytest.raises(ValueError, match="metric"):
        repo.save_comparison_set("Broken", saved.scenario_ids, metric="unknown", set_id=saved.id)
    with pytest.raises(ValueError, match="visible"):
        repo.save_comparison_set(
            "Broken", saved.scenario_ids, visible_ids=("unrelated",), set_id=saved.id
        )

    assert repo.get_comparison_set(saved.id) == saved


def test_version_four_comparison_set_migrates_to_default_view(tmp_path: Path) -> None:
    # Catches a migration that hides legacy members or changes their original order.
    db = tmp_path / "history.sqlite3"
    with sqlite3.connect(db) as connection:
        connection.execute(
            "CREATE TABLE scenarios (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
            "color TEXT NOT NULL, notes TEXT NOT NULL, created_at TEXT NOT NULL, "
            "modified_at TEXT NOT NULL, snapshot_json TEXT NOT NULL, "
            "engine_version TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL, "
            "group_name TEXT NOT NULL, labels_json TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE comparison_sets (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
            "scenario_ids_json TEXT NOT NULL, created_at TEXT NOT NULL, modified_at TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO comparison_sets VALUES (?, ?, ?, ?, ?)",
            ("set", "Old", '["second","first"]', "2026-11-08", "2026-11-08"),
        )
        connection.execute("PRAGMA user_version = 4")

    restored = ScenarioRepository(db).get_comparison_set("set")

    assert restored is not None
    assert restored.scenario_ids == ("second", "first")
    assert restored.metric == "balance"
    assert restored.axis == "period"
    assert restored.visible_ids == ("second", "first")
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 8


def test_custom_labels_survive_edits_duplicate_and_reopen(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    labeled = repo.set_labels(first.id, ("Bank A", "Fixed rate"))
    assert labeled.labels == ("Bank A", "Fixed rate")
    assert ScenarioRepository(db).list_scenarios()[0].labels == labeled.labels
    edited = repo.save(
        "Updated",
        "#3355AA",
        "",
        sample_snapshot(),
        scenario_id=first.id,
        save_kind="metadata_only",
    )
    assert edited.labels == labeled.labels
    assert repo.duplicate(first.id, "Copy").labels == labeled.labels
    with pytest.raises(ValueError, match="label"):
        repo.set_labels(first.id, ("",))
    unchanged = repo.get(first.id)
    assert unchanged is not None and unchanged.labels == labeled.labels


def test_failed_comparison_set_update_keeps_previous_members(tmp_path: Path) -> None:
    # Catches a partial write when a selected scenario does not exist.
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    saved = repo.save_comparison_set("Pair", (first.id, second.id))

    with pytest.raises(ValueError, match="missing"):
        repo.save_comparison_set("Broken", (first.id, "unknown"), set_id=saved.id)

    assert repo.get_comparison_set(saved.id) == saved


def test_duplicate_preserves_engine_provenance_and_renames_entered_state(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    snapshot = replace(
        sample_snapshot(),
        original_inputs={"fields": {"name": "Original", "price": "1250.00"}, "locks": []},
    )
    original = repo.save("Original", "#3355AA", "note", snapshot)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenarios SET engine_version=? WHERE id=?", ("0.0.9", original.id)
        )

    copied = repo.duplicate(original.id, "Copy")

    assert copied.engine_version == "0.0.9"
    assert copied.snapshot.result == snapshot.result
    assert copied.snapshot.original_inputs["fields"]["name"] == "Copy"  # type: ignore[index]
    assert repo.get(original.id).snapshot.original_inputs["fields"]["name"] == "Original"  # type: ignore[index,union-attr]


def test_failed_update_does_not_change_previous_snapshot(tmp_path: Path) -> None:
    repo = ScenarioRepository(tmp_path / "history.sqlite3")
    original = repo.save("Before", "#3355AA", "", sample_snapshot())
    with pytest.raises(ValueError):
        repo.save(
            "After",
            "invalid",
            "",
            sample_snapshot(),
            scenario_id=original.id,
            save_kind="metadata_only",
        )
    assert repo.get(original.id) == original


def test_sqlite_abort_during_update_preserves_record(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    original = repo.save("Before", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(db) as connection:
        connection.execute(
            "CREATE TRIGGER fail_update BEFORE UPDATE ON scenarios "
            "BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
        )
    with pytest.raises(sqlite3.IntegrityError, match="forced failure"):
        repo.save(
            "After",
            "#3355AA",
            "",
            sample_snapshot(),
            scenario_id=original.id,
            save_kind="metadata_only",
        )
    assert repo.get(original.id) == original


def test_modified_snapshot_is_rejected_instead_of_displayed(tmp_path: Path) -> None:
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Apartment", "#3355AA", "", sample_snapshot())
    with sqlite3.connect(db) as connection:
        payload = connection.execute(
            "SELECT snapshot_json FROM scenarios WHERE id=?", (saved.id,)
        ).fetchone()[0]
        assert '"15.02"' in payload
        connection.execute(
            "UPDATE scenarios SET snapshot_json=? WHERE id=?",
            (payload.replace('"15.02"', '"15.03"', 1), saved.id),
        )
    with pytest.raises(ValueError, match="integrity"):
        repo.get(saved.id)


def test_migrate_v1_preserves_existing_record(tmp_path: Path) -> None:
    db = tmp_path / "legacy.sqlite3"
    snapshot = sample_snapshot()
    with sqlite3.connect(db) as connection:
        connection.execute(
            "CREATE TABLE scenarios (id TEXT PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL, "
            "notes TEXT NOT NULL, created_at TEXT NOT NULL, modified_at TEXT NOT NULL, "
            "snapshot_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO scenarios VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "old-id",
                "Old",
                "#3355AA",
                "legacy",
                "2026-01-01T12:00:00+00:00",
                "2026-01-01T12:00:00+00:00",
                encode_snapshot(snapshot),
            ),
        )
        connection.execute("PRAGMA user_version = 1")
    repo = ScenarioRepository(db)
    old = repo.get("old-id")
    assert old is not None
    assert old.snapshot == snapshot
    assert old.created_at == "2026-01-01T12:00:00+00:00"
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 8


def test_future_schema_is_rejected_without_mutation(tmp_path: Path) -> None:
    db = tmp_path / "future.sqlite3"
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(ValueError, match="newer"):
        ScenarioRepository(db)
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 99


def test_failed_migration_keeps_legacy_schema_and_version(tmp_path: Path) -> None:
    db = tmp_path / "broken-legacy.sqlite3"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE scenarios (id TEXT PRIMARY KEY, engine_version TEXT)")
        connection.execute("INSERT INTO scenarios VALUES ('old-id', 'old-version')")
        connection.execute("PRAGMA user_version = 1")
    with pytest.raises(sqlite3.OperationalError):
        ScenarioRepository(db)
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert (
            connection.execute("SELECT engine_version FROM scenarios").fetchone()[0]
            == "old-version"
        )


def test_new_database_creation_rolls_back_if_migration_is_interrupted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "interrupted.sqlite3"

    def blocked_connect(self: ScenarioRepository) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.set_authorizer(
            lambda action, *_args: (
                sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ALTER_TABLE else sqlite3.SQLITE_OK
            )
        )
        return connection

    with monkeypatch.context() as patcher:
        patcher.setattr(ScenarioRepository, "_connect", blocked_connect)
        with pytest.raises(sqlite3.DatabaseError):
            ScenarioRepository(db)
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='scenarios'"
            ).fetchone()
            is None
        )
