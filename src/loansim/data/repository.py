"""Transactional SQLite history with explicit schema migrations."""

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from importlib.metadata import version
from pathlib import Path
from typing import Literal
from uuid import uuid4

from loansim.core.amortization import simulate
from loansim.core.rates import VariableRate
from loansim.data.codec import (
    ScenarioSnapshot,
    TemplateInputs,
    decode_snapshot,
    decode_template_inputs,
    encode_snapshot,
    encode_template_inputs,
)
from loansim.data.file_security import create_private_file
from loansim.providers.csv_provider import load_csv_bytes
from loansim.providers.models import RateSeries
from loansim.providers.monthly import MonthlyRatePath, select_monthly_path

SCHEMA_VERSION = 8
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
_TEMPLATE_FORM_INPUT_KEYS = frozenset(
    (
        "fields",
        "locks",
        "installment_type",
        "rate_type",
        "response",
        "notes",
        "rate_path",
        "one_time",
        "charges",
        "price",
        "down_payment",
    )
)
_TEMPLATE_CSV_PROVENANCE_KEYS = (
    "source_verified",
    "source_classifications",
    "mapping_assumption",
    "as_of_date",
)
_TEMPLATE_FORM_FIELD_KEYS = frozenset(
    (
        "name",
        "color",
        "price",
        "down_payment",
        "purchase_loan",
        "down_fraction",
        "ltv",
        "term_months",
        "start_date",
        "mandatory_installment",
        "nominal_annual",
        "index_annual",
        "margin",
        "index_name",
        "fixed_months",
        "follow_on_nominal",
        "as_of_date",
        "regular_extra",
        "monthly_cap",
    )
)
_TEMPLATE_LOCK_KEYS = frozenset(
    (
        "price",
        "down_payment",
        "purchase_loan",
        "down_fraction",
        "ltv",
        "term_months",
        "mandatory_installment",
        "nominal_annual",
        "index_annual",
        "margin",
    )
)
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


@dataclass(frozen=True, slots=True)
class TemplateSummary:
    id: str
    name: str
    created_at: str
    modified_at: str


@dataclass(frozen=True, slots=True)
class SavedTemplate(TemplateSummary):
    inputs: TemplateInputs
    rate_series_sha256: str | None


class ScenarioRepository:
    """One connection per operation permits safe use from a worker thread."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        create_private_file(self.path)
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
                current = 5
            if current == 5:
                connection.execute(
                    "CREATE TABLE rate_series_versions (content_sha256 TEXT PRIMARY KEY, "
                    "imported_at TEXT NOT NULL, raw_csv BLOB NOT NULL)"
                )
                connection.execute("PRAGMA user_version = 6")
                current = 6
            if current == 6:
                connection.execute("ALTER TABLE scenarios ADD COLUMN rate_series_sha256 TEXT")
                connection.execute("PRAGMA user_version = 7")
                current = 7
            if current == 7:
                connection.execute(
                    "CREATE TABLE scenario_templates (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                    "created_at TEXT NOT NULL, modified_at TEXT NOT NULL, "
                    "inputs_json TEXT NOT NULL, inputs_sha256 TEXT NOT NULL, "
                    "rate_series_sha256 TEXT)"
                )
                connection.execute("PRAGMA user_version = 8")

    @staticmethod
    def _digest(payload: str) -> str:
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _stored_rate_series(row: sqlite3.Row) -> RateSeries:
        raw = row["raw_csv"]
        if not isinstance(raw, bytes) or hashlib.sha256(raw).hexdigest() != row["content_sha256"]:
            raise ValueError("rate-series source integrity check failed")
        try:
            imported_at = datetime.fromisoformat(row["imported_at"])
            return load_csv_bytes(raw, imported_at=imported_at)
        except (TypeError, ValueError) as error:
            raise ValueError("stored rate-series version is invalid") from error

    def import_rate_series(self, raw: bytes, *, imported_at: datetime | None = None) -> RateSeries:
        """Keep the first exact import of each byte-identical local CSV version."""
        when = imported_at if imported_at is not None else datetime.now(UTC)
        series = load_csv_bytes(raw, imported_at=when)
        with self._transaction() as connection:
            previous = connection.execute(
                "SELECT raw_csv FROM rate_series_versions WHERE content_sha256=?",
                (series.content_sha256,),
            ).fetchone()
            if previous is None:
                connection.execute(
                    "INSERT INTO rate_series_versions "
                    "(content_sha256, imported_at, raw_csv) VALUES (?, ?, ?)",
                    (series.content_sha256, when.isoformat(), raw),
                )
            elif previous["raw_csv"] != raw:
                raise ValueError("rate-series source integrity check failed")
        saved = self.get_rate_series(series.content_sha256)
        if saved is None:
            raise RuntimeError("imported rate-series version disappeared")
        return saved

    def get_rate_series(self, content_sha256: str) -> RateSeries | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                "WHERE content_sha256=?",
                (content_sha256,),
            ).fetchone()
        return self._stored_rate_series(row) if row is not None else None

    def list_rate_series(self) -> tuple[RateSeries, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                "ORDER BY imported_at DESC, content_sha256"
            ).fetchall()
        return tuple(self._stored_rate_series(row) for row in rows)

    def delete_rate_series(self, content_sha256: str) -> None:
        """Delete only an explicit version that no saved scenario or template needs."""
        with self._transaction() as connection:
            linked = connection.execute(
                "SELECT 1 FROM scenarios WHERE rate_series_sha256=? LIMIT 1",
                (content_sha256,),
            ).fetchone()
            if linked is not None:
                raise ValueError("rate-series version is linked to a saved scenario")
            template_link = connection.execute(
                "SELECT 1 FROM scenario_templates WHERE rate_series_sha256=? LIMIT 1",
                (content_sha256,),
            ).fetchone()
            if template_link is not None:
                raise ValueError("rate-series version is linked to a saved template")
            cursor = connection.execute(
                "DELETE FROM rate_series_versions WHERE content_sha256=?", (content_sha256,)
            )
            if cursor.rowcount != 1:
                raise KeyError("rate-series version does not exist")

    @staticmethod
    def _historical_series_hash(snapshot: ScenarioSnapshot | TemplateInputs) -> str | None:
        return ScenarioRepository._historical_inputs_hash(snapshot.original_inputs)

    @staticmethod
    def _historical_inputs_hash(original: dict[str, object]) -> str | None:
        if "historical_series_sha256" not in original:
            return None
        digest = original["historical_series_sha256"]
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("historical rate-series version hash is invalid")
        return digest

    @staticmethod
    def _validate_historical_snapshot(
        snapshot: ScenarioSnapshot,
        series: RateSeries,
        *,
        check_result_with_current_engine: bool = True,
    ) -> None:
        selected = ScenarioRepository._validate_historical_path(snapshot, series)
        if not check_result_with_current_engine:
            return
        details = snapshot.original_inputs["historical_backtest"]
        assert isinstance(details, dict)
        expected = simulate(
            snapshot.terms,
            selected.rate_plan,
            snapshot.overpayments,
            charges=snapshot.charges,
        )
        if snapshot.result != expected:
            raise ValueError("historical result does not match its CSV version")
        if details.get("historical_months") != sum(
            row.rate_source_kind == "historical" for row in expected.rows
        ) or details.get("future_constant_months") != sum(
            row.rate_source_kind == "constant_future" for row in expected.rows
        ):
            raise ValueError("historical period counts do not match the saved result")

    @staticmethod
    def _validate_historical_path(
        inputs: ScenarioSnapshot | TemplateInputs, series: RateSeries
    ) -> MonthlyRatePath:
        details = inputs.original_inputs.get("historical_backtest")
        if not isinstance(details, dict) or not isinstance(inputs.rate_plan, VariableRate):
            raise ValueError("historical rate path and provenance are required")
        as_of_text = details.get("as_of_date")
        if (
            not isinstance(as_of_text, str)
            or re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of_text) is None
        ):
            raise ValueError("historical as-of date is invalid")
        try:
            as_of_date = date.fromisoformat(as_of_text)
            selected = select_monthly_path(
                series,
                start_date=inputs.terms.start_date,
                term_months=inputs.terms.term_months,
                margin=inputs.rate_plan.margin,
                as_of_date=as_of_date,
            )
        except ValueError as error:
            raise ValueError("historical rate path cannot be reproduced from CSV") from error
        if inputs.rate_plan != selected.rate_plan:
            raise ValueError("historical rate path does not match its CSV version")
        if (
            details.get("source_verified") is not series.source_verified
            or details.get("source_classifications")
            != sorted({point.kind.value for point in selected.selected_observations})
            or details.get("mapping_assumption") != selected.assumption
        ):
            raise ValueError("historical source provenance does not match its CSV version")
        return selected

    @staticmethod
    def _validate_historical_form_state(snapshot: ScenarioSnapshot | TemplateInputs) -> None:
        """Prevent an editable form from contradicting its saved historical path."""
        original = snapshot.original_inputs
        if "rate_path" not in original and "fields" not in original:
            return
        if not isinstance(snapshot.rate_plan, VariableRate) or original.get("rate_type") not in (
            None,
            "variable",
        ):
            raise ValueError("historical form rate path does not match saved rate plan")
        if "rate_path" in original:
            expected = [
                [
                    str(point.period),
                    str(point.index_annual),
                    point.kind,
                    point.source_name,
                    point.observed_on.isoformat() if point.observed_on else "",
                    point.published_on.isoformat() if point.published_on else "",
                ]
                for point in snapshot.rate_plan.observations
            ]
            if original["rate_path"] != expected:
                raise ValueError("historical form rate path does not match saved rate plan")
        if "fields" not in original:
            return
        fields = original["fields"]
        if not isinstance(fields, dict):
            raise ValueError("historical form rate fields are invalid")
        text_values = {
            "start_date": snapshot.terms.start_date.isoformat(),
            "index_name": snapshot.rate_plan.index_name,
            "as_of_date": snapshot.rate_plan.as_of_date.isoformat(),
        }
        if any(key in fields and fields[key] != value for key, value in text_values.items()):
            raise ValueError("historical form rate fields do not match saved rate plan")
        decimals = {
            "index_annual": snapshot.rate_plan.observations[0].index_annual,
            "margin": snapshot.rate_plan.margin,
            "nominal_annual": (
                snapshot.rate_plan.observations[0].index_annual + snapshot.rate_plan.margin
            ),
        }
        try:
            if "term_months" in fields and int(fields["term_months"]) != snapshot.terms.term_months:
                raise ValueError("term differs")
            if any(
                key in fields
                and (not isinstance(fields[key], str) or Decimal(fields[key]) != value)
                for key, value in decimals.items()
            ):
                raise ValueError("rate differs")
        except (ValueError, TypeError, InvalidOperation) as error:
            raise ValueError("historical form rate fields do not match saved rate plan") from error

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
        linked_hash = self._historical_series_hash(snapshot)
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
            if linked_hash is not None:
                source_row = connection.execute(
                    "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                    "WHERE content_sha256=?",
                    (linked_hash,),
                ).fetchone()
                if source_row is None:
                    raise ValueError("historical rate-series version is missing")
                self._validate_historical_form_state(snapshot)
                self._validate_historical_snapshot(snapshot, self._stored_rate_series(source_row))
            if scenario_id is None:
                resolved_version = (
                    engine_version if engine_version is not None else version("loansim")
                )
                connection.execute(
                    "INSERT INTO scenarios (id, name, color, notes, created_at, modified_at, "
                    "snapshot_json, engine_version, snapshot_sha256, group_name, "
                    "rate_series_sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                        linked_hash,
                    ),
                )
            else:
                previous = connection.execute(
                    "SELECT snapshot_json, snapshot_sha256, engine_version, "
                    "rate_series_sha256 FROM scenarios "
                    "WHERE id=?",
                    (identifier,),
                ).fetchone()
                if previous is None:
                    raise KeyError("scenario does not exist")
                if self._digest(previous["snapshot_json"]) != previous["snapshot_sha256"]:
                    raise ValueError("scenario snapshot integrity check failed")
                prior_snapshot = decode_snapshot(previous["snapshot_json"])
                if previous["rate_series_sha256"] != self._historical_series_hash(prior_snapshot):
                    raise ValueError("historical rate-series link integrity check failed")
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
                    "group_name=COALESCE(?, group_name), rate_series_sha256=? WHERE id=?",
                    (
                        name.strip(),
                        color,
                        notes,
                        now,
                        payload,
                        resolved_version,
                        digest,
                        group_name.strip() if group_name is not None else None,
                        linked_hash,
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
            source_row = (
                connection.execute(
                    "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                    "WHERE content_sha256=?",
                    (row["rate_series_sha256"],),
                ).fetchone()
                if row is not None and row["rate_series_sha256"] is not None
                else None
            )
        if row is None:
            return None
        if self._digest(row["snapshot_json"]) != row["snapshot_sha256"]:
            raise ValueError("scenario snapshot integrity check failed")
        snapshot = decode_snapshot(row["snapshot_json"])
        if row["rate_series_sha256"] != self._historical_series_hash(snapshot):
            raise ValueError("historical rate-series link integrity check failed")
        if row["rate_series_sha256"] is not None:
            if source_row is None:
                raise ValueError("historical rate-series version is missing")
            series = self._stored_rate_series(source_row)
            self._validate_historical_form_state(snapshot)
            self._validate_historical_snapshot(
                snapshot, series, check_result_with_current_engine=False
            )
        return SavedScenario(
            id=row["id"],
            name=row["name"],
            color=row["color"],
            created_at=row["created_at"],
            modified_at=row["modified_at"],
            notes=row["notes"],
            engine_version=row["engine_version"],
            snapshot=snapshot,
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

    @staticmethod
    def _template_name(name: str) -> str:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise ValueError("template name must contain 1-80 characters")
        return name.strip()

    def create_template(self, scenario_id: str, name: str) -> SavedTemplate:
        """Copy validated inputs; application always recalculates a new draft."""
        normalized = self._template_name(name)
        with closing(self._connect()) as read_connection:
            source_row = read_connection.execute(
                "SELECT snapshot_json, snapshot_sha256 FROM scenarios WHERE id=?", (scenario_id,)
            ).fetchone()
        if source_row is None:
            raise KeyError("scenario does not exist")
        if self._digest(source_row["snapshot_json"]) != source_row["snapshot_sha256"]:
            raise ValueError("scenario snapshot integrity check failed")
        source_digest = source_row["snapshot_sha256"]
        source = self.get(scenario_id)
        if source is None:
            raise ValueError("source scenario changed while creating template")
        if decode_snapshot(source_row["snapshot_json"]) != source.snapshot:
            raise ValueError("source scenario changed while creating template")
        linked_hash = self._historical_series_hash(source.snapshot)
        original_inputs = {
            key: deepcopy(value)
            for key, value in source.snapshot.original_inputs.items()
            if key in _TEMPLATE_FORM_INPUT_KEYS
        }
        fields_state = original_inputs.get("fields")
        if isinstance(fields_state, dict):
            original_inputs["fields"] = {
                **{
                    key: value
                    for key, value in fields_state.items()
                    if key in _TEMPLATE_FORM_FIELD_KEYS
                },
                "name": source.name,
                "color": source.color,
            }
        locks_state = original_inputs.get("locks")
        if isinstance(locks_state, list):
            original_inputs["locks"] = [key for key in locks_state if key in _TEMPLATE_LOCK_KEYS]
        original_inputs["notes"] = source.notes
        if linked_hash is not None:
            details = source.snapshot.original_inputs.get("historical_backtest")
            if isinstance(details, dict):
                original_inputs["historical_backtest"] = {
                    key: deepcopy(details[key])
                    for key in _TEMPLATE_CSV_PROVENANCE_KEYS
                    if key in details
                }
            original_inputs["historical_series_sha256"] = linked_hash
        payload = encode_template_inputs(
            TemplateInputs(
                original_inputs,
                source.snapshot.terms,
                source.snapshot.rate_plan,
                source.snapshot.overpayments,
                source.snapshot.charges,
            )
        )
        digest = self._digest(payload)
        now = datetime.now(UTC).isoformat()
        identifier = str(uuid4())
        with self._transaction() as connection:
            current = connection.execute(
                "SELECT snapshot_json, snapshot_sha256, name, color, notes, modified_at, "
                "rate_series_sha256 FROM scenarios WHERE id=?",
                (scenario_id,),
            ).fetchone()
            if current is None:
                raise ValueError("source scenario changed while creating template")
            if self._digest(current["snapshot_json"]) != current["snapshot_sha256"]:
                raise ValueError("scenario snapshot integrity check failed")
            if (
                current["name"] != source.name
                or current["color"] != source.color
                or current["notes"] != source.notes
                or current["modified_at"] != source.modified_at
                or current["snapshot_sha256"] != source_digest
                or current["rate_series_sha256"] != linked_hash
                or decode_snapshot(current["snapshot_json"]) != source.snapshot
            ):
                raise ValueError("source scenario changed while creating template")
            if linked_hash is not None:
                source_row = connection.execute(
                    "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                    "WHERE content_sha256=?",
                    (linked_hash,),
                ).fetchone()
                if source_row is None:
                    raise ValueError("historical rate-series version is missing")
                self._validate_historical_form_state(source.snapshot)
                self._validate_historical_snapshot(
                    source.snapshot,
                    self._stored_rate_series(source_row),
                    check_result_with_current_engine=False,
                )
            connection.execute(
                "INSERT INTO scenario_templates (id, name, created_at, modified_at, "
                "inputs_json, inputs_sha256, rate_series_sha256) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    identifier,
                    normalized,
                    now,
                    now,
                    payload,
                    digest,
                    linked_hash,
                ),
            )
        created = self.get_template(identifier)
        if created is None:
            raise RuntimeError("created template disappeared")
        return created

    def get_template(self, template_id: str) -> SavedTemplate | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM scenario_templates WHERE id=?", (template_id,)
            ).fetchone()
            source_row = (
                connection.execute(
                    "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                    "WHERE content_sha256=?",
                    (row["rate_series_sha256"],),
                ).fetchone()
                if row is not None and row["rate_series_sha256"] is not None
                else None
            )
        if row is None:
            return None
        return self._template_from_row(row, source_row)

    def _template_from_row(self, row: sqlite3.Row, source_row: sqlite3.Row | None) -> SavedTemplate:
        if self._digest(row["inputs_json"]) != row["inputs_sha256"]:
            raise ValueError("template input integrity check failed")
        inputs = decode_template_inputs(row["inputs_json"])
        if row["rate_series_sha256"] != self._historical_series_hash(inputs):
            raise ValueError("historical template rate-series link integrity check failed")
        if row["rate_series_sha256"] is not None:
            if source_row is None:
                raise ValueError("historical rate-series version is missing")
            self._validate_historical_form_state(inputs)
            self._validate_historical_path(inputs, self._stored_rate_series(source_row))
        return SavedTemplate(
            id=row["id"],
            name=row["name"],
            created_at=row["created_at"],
            modified_at=row["modified_at"],
            inputs=inputs,
            rate_series_sha256=row["rate_series_sha256"],
        )

    def list_templates(self) -> tuple[TemplateSummary, ...]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, name, created_at, modified_at FROM scenario_templates "
                "ORDER BY modified_at DESC, id"
            ).fetchall()
        return tuple(
            TemplateSummary(row["id"], row["name"], row["created_at"], row["modified_at"])
            for row in rows
        )

    def rename_template(self, template_id: str, name: str) -> SavedTemplate:
        normalized = self._template_name(name)
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT * FROM scenario_templates WHERE id=?", (template_id,)
            ).fetchone()
            if row is None:
                raise KeyError("template does not exist")
            source_row = (
                connection.execute(
                    "SELECT content_sha256, imported_at, raw_csv FROM rate_series_versions "
                    "WHERE content_sha256=?",
                    (row["rate_series_sha256"],),
                ).fetchone()
                if row["rate_series_sha256"] is not None
                else None
            )
            previous = self._template_from_row(row, source_row)
            now = datetime.now(UTC).isoformat()
            cursor = connection.execute(
                "UPDATE scenario_templates SET name=?, modified_at=? WHERE id=?",
                (normalized, now, template_id),
            )
            if cursor.rowcount != 1:
                raise KeyError("template does not exist")
        return replace(previous, name=normalized, modified_at=now)

    def delete_template(self, template_id: str) -> None:
        with self._transaction() as connection:
            cursor = connection.execute("DELETE FROM scenario_templates WHERE id=?", (template_id,))
            if cursor.rowcount != 1:
                raise KeyError("template does not exist")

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
