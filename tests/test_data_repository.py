"""SQLite history tests with real files and transactions."""

import sqlite3
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

import pytest

from loansim.data.codec import encode_snapshot
from loansim.data.repository import ScenarioRepository
from test_data_codec import sample_snapshot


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
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 5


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
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 5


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
