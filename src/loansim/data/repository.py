"""Transactional SQLite history with explicit schema migrations."""

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Literal
from uuid import uuid4

from loansim.data.codec import ScenarioSnapshot, decode_snapshot, encode_snapshot

SCHEMA_VERSION = 5
_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_COMPARISON_METRICS = frozenset(
    (
        "balance",
        "mandatory_payment",
        "actual_cash_outflow",
        "cumulative_interest",
        "cumulative_financing_cost",
        "nominal_annual",
        "remaining_months",
    )
)
_COMPARISON_AXES = frozenset(("period", "date"))
SaveKind = Literal["metadata_only", "recalculated"]


@dataclass(frozen=True, slots=True)
class ScenarioSummary:
    id: str
    name: str
    color: str
    created_at: str
    modified_at: str
    group_name: str = field(default="", kw_only=True)
    labels: tuple[str, ...] = field(default=(), kw_only=True)


@dataclass(frozen=True, slots=True)
class SavedScenario(ScenarioSummary):
    notes: str
    engine_version: str
    snapshot: ScenarioSnapshot


@dataclass(frozen=True, slots=True)
class ComparisonSet:
    id: str
    name: str
    scenario_ids: tuple[str, ...]
    created_at: str
    modified_at: str
    metric: str
    axis: str
    visible_ids: tuple[str, ...]


class ScenarioRepository:
    """One connection per operation permits safe use from a worker thread."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _migrate(self) -> None:
        with self._transaction() as connection:
            current = connection.execute("PRAGMA user_version").fetchone()[0]
            if current > SCHEMA_VERSION:
                raise ValueError("database schema is newer than this application")
            if current == 0:
                connection.execute(
                    "CREATE TABLE scenarios (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                    "color TEXT NOT NULL, notes TEXT NOT NULL, created_at TEXT NOT NULL, "
                    "modified_at TEXT NOT NULL, snapshot_json TEXT NOT NULL)"
                )
                connection.execute("PRAGMA user_version = 1")
                current = 1
            if current == 1:
                connection.execute(
                    "ALTER TABLE scenarios ADD COLUMN engine_version TEXT NOT NULL DEFAULT 'pre-v2'"
                )
                connection.execute(
                    "ALTER TABLE scenarios ADD COLUMN snapshot_sha256 TEXT NOT NULL DEFAULT ''"
                )
                for row in connection.execute("SELECT id, snapshot_json FROM scenarios").fetchall():
                    connection.execute(
                        "UPDATE scenarios SET snapshot_sha256=? WHERE id=?",
                        (self._digest(row["snapshot_json"]), row["id"]),
                    )
                connection.execute("PRAGMA user_version = 2")
                current = 2
            if current == 2:
                connection.execute(
                    "ALTER TABLE scenarios ADD COLUMN group_name TEXT NOT NULL DEFAULT ''"
                )
                connection.execute(
                    "CREATE TABLE comparison_sets (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                    "scenario_ids_json TEXT NOT NULL, created_at TEXT NOT NULL, "
                    "modified_at TEXT NOT NULL)"
                )
                connection.execute("PRAGMA user_version = 3")
                current = 3
            if current == 3:
                connection.execute(
                    "ALTER TABLE scenarios ADD COLUMN labels_json TEXT NOT NULL DEFAULT '[]'"
                )
                connection.execute("PRAGMA user_version = 4")
                current = 4
            if current == 4:
                connection.execute(
                    "ALTER TABLE comparison_sets ADD COLUMN metric TEXT NOT NULL DEFAULT 'balance'"
                )
                connection.execute(
                    "ALTER TABLE comparison_sets ADD COLUMN axis TEXT NOT NULL DEFAULT 'period'"
                )
                connection.execute(
                    "ALTER TABLE comparison_sets ADD COLUMN visible_ids_json "
                    "TEXT NOT NULL DEFAULT 'null'"
                )
                connection.execute("PRAGMA user_version = 5")

    @staticmethod
    def _digest(payload: str) -> str:
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _validate(name: str, color: str, notes: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("scenario name is required")
        if not isinstance(color, str) or _COLOR.fullmatch(color) is None:
            raise ValueError("scenario color must be #RRGGBB")
        if not isinstance(notes, str):
            raise ValueError("scenario notes must be text")

    @staticmethod
    def _labels(payload: str) -> tuple[str, ...]:
        try:
            labels = json.loads(payload)
        except (TypeError, ValueError) as error:
            raise ValueError("scenario labels are invalid") from error
        if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
            raise ValueError("scenario labels are invalid")
        return tuple(labels)

    @staticmethod
    def _validate_labels(labels: tuple[str, ...]) -> tuple[str, ...]:
        if (
            not isinstance(labels, tuple)
            or len(labels) > 20
            or any(
                not isinstance(label, str)
                or not label.strip()
                or len(label.strip()) > 60
                or "," in label
                for label in labels
            )
        ):
            raise ValueError("scenario labels must be 1-60 characters each")
        normalized = tuple(label.strip() for label in labels)
        if len(set(normalized)) != len(normalized):
            raise ValueError("scenario labels must be distinct")
        return normalized

    @staticmethod
    def _financial_original_inputs(state: dict[str, object]) -> dict[str, object]:
        financial = {
            key: value for key, value in state.items() if key not in ("name", "color", "notes")
        }
        fields = financial.get("fields")
        if isinstance(fields, dict):
            financial["fields"] = {
                key: value for key, value in fields.items() if key not in ("name", "color")
            }
        return financial

    def save(
        self,
        name: str,
        color: str,
        notes: str,
        snapshot: ScenarioSnapshot,
        *,
        scenario_id: str | None = None,
        engine_version: str | None = None,
        group_name: str | None = None,
        save_kind: SaveKind | None = None,
    ) -> SavedScenario:
        """Insert or update atomically, preserving creation time on edits."""
        self._validate(name, color, notes)
        payload = encode_snapshot(snapshot)
        digest = self._digest(payload)
        now = datetime.now(UTC).isoformat()
        if engine_version is not None and (
            not isinstance(engine_version, str) or not engine_version.strip()
        ):
            raise ValueError("engine version is required")
        if group_name is not None and (
            not isinstance(group_name, str) or len(group_name.strip()) > 80
        ):
            raise ValueError("scenario group must be at most 80 characters")
        if scenario_id is None and save_kind is not None:
            raise ValueError("save kind applies only to scenario updates")
        if scenario_id is not None and save_kind not in ("metadata_only", "recalculated"):
            raise ValueError("an explicit save kind is required for scenario updates")
        if scenario_id is not None and engine_version is not None:
            raise ValueError("engine version for updates follows the explicit save kind")
        identifier = scenario_id or str(uuid4())
        with self._transaction() as connection:
            if scenario_id is None:
                resolved_version = (
                    engine_version if engine_version is not None else version("loansim")
                )
                connection.execute(
                    "INSERT INTO scenarios (id, name, color, notes, created_at, modified_at, "
                    "snapshot_json, engine_version, snapshot_sha256, group_name) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        identifier,
                        name.strip(),
                        color,
                        notes,
                        now,
                        now,
                        payload,
                        resolved_version,
                        digest,
                        group_name.strip() if group_name else "",
                    ),
                )
            else:
                previous = connection.execute(
                    "SELECT snapshot_json, snapshot_sha256, engine_version FROM scenarios "
                    "WHERE id=?",
                    (identifier,),
                ).fetchone()
                if previous is None:
                    raise KeyError("scenario does not exist")
                if self._digest(previous["snapshot_json"]) != previous["snapshot_sha256"]:
                    raise ValueError("scenario snapshot integrity check failed")
                prior_snapshot = decode_snapshot(previous["snapshot_json"])
                if save_kind == "metadata_only":
                    same_calculation = (
                        snapshot.terms == prior_snapshot.terms
                        and snapshot.rate_plan == prior_snapshot.rate_plan
                        and snapshot.overpayments == prior_snapshot.overpayments
                        and snapshot.charges == prior_snapshot.charges
                        and snapshot.result == prior_snapshot.result
                        and snapshot.derived_inputs == prior_snapshot.derived_inputs
                        and self._financial_original_inputs(snapshot.original_inputs)
                        == self._financial_original_inputs(prior_snapshot.original_inputs)
                    )
                    if not same_calculation:
                        raise ValueError("metadata-only update changed financial inputs or result")
                    resolved_version = previous["engine_version"]
                else:
                    resolved_version = version("loansim")
                cursor = connection.execute(
                    "UPDATE scenarios SET name=?, color=?, notes=?, modified_at=?, "
                    "snapshot_json=?, engine_version=?, snapshot_sha256=?, "
                    "group_name=COALESCE(?, group_name) WHERE id=?",
                    (
                        name.strip(),
                        color,
                        notes,
                        now,
                        payload,
                        resolved_version,
                        digest,
                        group_name.strip() if group_name is not None else None,
                        identifier,
                    ),
                )
                if cursor.rowcount != 1:
                    raise KeyError("scenario does not exist")
        saved = self.get(identifier)
        if saved is None:
            raise RuntimeError("saved scenario disappeared")
        return saved

    def get(self, scenario_id: str) -> SavedScenario | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM scenarios WHERE id=?", (scenario_id,)
            ).fetchone()
        if row is None:
            return None
        if self._digest(row["snapshot_json"]) != row["snapshot_sha256"]:
            raise ValueError("scenario snapshot integrity check failed")
        return SavedScenario(
            id=row["id"],
            name=row["name"],
            color=row["color"],
            created_at=row["created_at"],
            modified_at=row["modified_at"],
            notes=row["notes"],
            engine_version=row["engine_version"],
            snapshot=decode_snapshot(row["snapshot_json"]),
            group_name=row["group_name"],
            labels=self._labels(row["labels_json"]),
        )

    def list_scenarios(self) -> tuple[ScenarioSummary, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, name, color, created_at, modified_at, group_name, "
                "labels_json FROM scenarios "
                "ORDER BY modified_at DESC, id"
            ).fetchall()
        return tuple(
            ScenarioSummary(
                id=row["id"],
                name=row["name"],
                color=row["color"],
                created_at=row["created_at"],
                modified_at=row["modified_at"],
                group_name=row["group_name"],
                labels=self._labels(row["labels_json"]),
            )
            for row in rows
        )

    def duplicate(self, scenario_id: str, new_name: str) -> SavedScenario:
        existing = self.get(scenario_id)
        if existing is None:
            raise KeyError("scenario does not exist")
        self._validate(new_name, existing.color, existing.notes)
        original_inputs = dict(existing.snapshot.original_inputs)
        fields_state = original_inputs.get("fields")
        if isinstance(fields_state, dict):
            renamed_fields = dict(fields_state)
            renamed_fields["name"] = new_name.strip()
            original_inputs["fields"] = renamed_fields
        copied_snapshot = replace(existing.snapshot, original_inputs=original_inputs)
        copied = self.save(
            new_name,
            existing.color,
            existing.notes,
            copied_snapshot,
            engine_version=existing.engine_version,
            group_name=existing.group_name,
        )
        return self.set_labels(copied.id, existing.labels)

    def delete(self, scenario_id: str) -> None:
        with self._transaction() as connection:
            cursor = connection.execute("DELETE FROM scenarios WHERE id=?", (scenario_id,))
            if cursor.rowcount != 1:
                raise KeyError("scenario does not exist")

    def set_group(self, scenario_id: str, group_name: str) -> SavedScenario:
        if not isinstance(group_name, str) or len(group_name.strip()) > 80:
            raise ValueError("scenario group must be at most 80 characters")
        with self._transaction() as connection:
            cursor = connection.execute(
                "UPDATE scenarios SET group_name=?, modified_at=? WHERE id=?",
                (group_name.strip(), datetime.now(UTC).isoformat(), scenario_id),
            )
            if cursor.rowcount != 1:
                raise KeyError("scenario does not exist")
        saved = self.get(scenario_id)
        if saved is None:
            raise RuntimeError("grouped scenario disappeared")
        return saved

    def set_labels(self, scenario_id: str, labels: tuple[str, ...]) -> SavedScenario:
        normalized = self._validate_labels(labels)
        with self._transaction() as connection:
            cursor = connection.execute(
                "UPDATE scenarios SET labels_json=?, modified_at=? WHERE id=?",
                (
                    json.dumps(normalized, ensure_ascii=False),
                    datetime.now(UTC).isoformat(),
                    scenario_id,
                ),
            )
            if cursor.rowcount != 1:
                raise KeyError("scenario does not exist")
        saved = self.get(scenario_id)
        if saved is None:
            raise RuntimeError("labeled scenario disappeared")
        return saved

    @staticmethod
    def _comparison_set(row: sqlite3.Row) -> ComparisonSet:
        try:
            identifiers = json.loads(row["scenario_ids_json"])
            visible = json.loads(row["visible_ids_json"])
        except (TypeError, ValueError) as error:
            raise ValueError("comparison set members are invalid") from error
        if (
            not isinstance(identifiers, list)
            or len(identifiers) < 2
            or not all(isinstance(item, str) and item for item in identifiers)
            or len(set(identifiers)) != len(identifiers)
        ):
            raise ValueError("comparison set members are invalid")
        if visible is None:
            visible = identifiers
        if (
            not isinstance(visible, list)
            or not all(isinstance(item, str) for item in visible)
            or len(set(visible)) != len(visible)
            or not set(visible) <= set(identifiers)
        ):
            raise ValueError("comparison set visible members are invalid")
        if row["metric"] not in _COMPARISON_METRICS or row["axis"] not in _COMPARISON_AXES:
            raise ValueError("comparison set view settings are invalid")
        return ComparisonSet(
            row["id"],
            row["name"],
            tuple(identifiers),
            row["created_at"],
            row["modified_at"],
            row["metric"],
            row["axis"],
            tuple(visible),
        )

    def save_comparison_set(
        self,
        name: str,
        scenario_ids: tuple[str, ...],
        *,
        set_id: str | None = None,
        metric: str = "balance",
        axis: str = "period",
        visible_ids: tuple[str, ...] | None = None,
    ) -> ComparisonSet:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            raise ValueError("comparison set name is invalid")
        if (
            not isinstance(scenario_ids, tuple)
            or len(scenario_ids) < 2
            or not all(isinstance(item, str) and item for item in scenario_ids)
            or len(set(scenario_ids)) != len(scenario_ids)
        ):
            raise ValueError("comparison set needs distinct scenario IDs")
        if metric not in _COMPARISON_METRICS:
            raise ValueError("comparison set metric is invalid")
        if axis not in _COMPARISON_AXES:
            raise ValueError("comparison set axis is invalid")
        visible_ids = scenario_ids if visible_ids is None else visible_ids
        if (
            not isinstance(visible_ids, tuple)
            or not all(isinstance(item, str) for item in visible_ids)
            or len(set(visible_ids)) != len(visible_ids)
            or not set(visible_ids) <= set(scenario_ids)
        ):
            raise ValueError("comparison set visible members are invalid")
        now = datetime.now(UTC).isoformat()
        identifier = set_id or str(uuid4())
        with self._transaction() as connection:
            placeholders = ",".join("?" for _ in scenario_ids)
            found = {
                row["id"]
                for row in connection.execute(
                    f"SELECT id FROM scenarios WHERE id IN ({placeholders})", scenario_ids
                )
            }
            if found != set(scenario_ids):
                raise ValueError("comparison set has missing scenarios")
            payload = json.dumps(scenario_ids, ensure_ascii=False, separators=(",", ":"))
            visible_payload = json.dumps(visible_ids, ensure_ascii=False, separators=(",", ":"))
            if set_id is None:
                connection.execute(
                    "INSERT INTO comparison_sets "
                    "(id, name, scenario_ids_json, created_at, modified_at, "
                    "metric, axis, visible_ids_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (identifier, name.strip(), payload, now, now, metric, axis, visible_payload),
                )
            else:
                cursor = connection.execute(
                    "UPDATE comparison_sets SET name=?, scenario_ids_json=?, "
                    "modified_at=?, metric=?, axis=?, visible_ids_json=? WHERE id=?",
                    (name.strip(), payload, now, metric, axis, visible_payload, identifier),
                )
                if cursor.rowcount != 1:
                    raise KeyError("comparison set does not exist")
        saved = self.get_comparison_set(identifier)
        if saved is None:
            raise RuntimeError("saved comparison set disappeared")
        return saved

    def get_comparison_set(self, set_id: str) -> ComparisonSet | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM comparison_sets WHERE id=?", (set_id,)
            ).fetchone()
        return self._comparison_set(row) if row is not None else None

    def list_comparison_sets(self) -> tuple[ComparisonSet, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM comparison_sets ORDER BY modified_at DESC, id"
            ).fetchall()
        return tuple(self._comparison_set(row) for row in rows)

    def delete_comparison_set(self, set_id: str) -> None:
        with self._transaction() as connection:
            cursor = connection.execute("DELETE FROM comparison_sets WHERE id=?", (set_id,))
            if cursor.rowcount != 1:
                raise KeyError("comparison set does not exist")
