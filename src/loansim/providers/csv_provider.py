"""Strict, offline import of the documented local rate-series CSV template."""

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from pathlib import Path

from loansim.providers.models import RateKind, RateSeries, SeriesObservation

_HEADER = (
    "index_name",
    "tenor",
    "index_definition",
    "source_name",
    "observed_on",
    "published_on",
    "annual_percent",
    "kind",
)
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_PERCENT = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z")


def _date_value(value: str, *, required: bool) -> date | None:
    if not value and not required:
        return None
    if _ISO_DATE.fullmatch(value) is None:
        raise ValueError("date must use YYYY-MM-DD")
    return date.fromisoformat(value)


def _annual_fraction(value: str) -> Decimal:
    if _PERCENT.fullmatch(value) is None:
        raise ValueError("annual_percent must be a decimal percentage")
    with localcontext() as context:
        context.prec = max(50, len(value) + 2)
        return Decimal(value) / Decimal(100)


def load_csv_bytes(raw: bytes, *, imported_at: datetime) -> RateSeries:
    """Parse one explicit template; never infer units, columns, or source trust."""
    if type(raw) is not bytes:
        raise ValueError("CSV input must be bytes")
    try:
        document = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("CSV must be UTF-8") from error
    if "\x00" in document or any(not line.strip() for line in document.splitlines()):
        raise ValueError("CSV contains a blank or invalid line")
    reader = csv.reader(io.StringIO(document, newline=""), strict=True)
    try:
        header = next(reader, None)
        if header != list(_HEADER):
            raise ValueError("CSV header does not match the documented template")
        identity: tuple[str, str, str, str] | None = None
        observations: list[SeriesObservation] = []
        seen: set[tuple[date, date | None]] = set()
        previous: tuple[date, date] | None = None
        for row_number, row in enumerate(reader, start=2):
            try:
                if len(row) != len(_HEADER):
                    raise ValueError("column count is invalid")
                current_identity = (
                    row[0].strip(),
                    row[1].strip(),
                    row[2].strip(),
                    row[3].strip(),
                )
                if any(not value for value in current_identity):
                    raise ValueError("rate-series identity is incomplete")
                if identity is None:
                    identity = current_identity
                elif current_identity != identity:
                    raise ValueError("rate-series identity changes within the file")
                observed_on = _date_value(row[4], required=True)
                assert observed_on is not None
                published_on = _date_value(row[5], required=False)
                point = SeriesObservation(
                    observed_on,
                    published_on,
                    _annual_fraction(row[6]),
                    RateKind(row[7]),
                )
                if current_identity[0].casefold().startswith("polstr") and (
                    point.kind is RateKind.OBSERVED
                    and point.observed_on < date(2025, 5, 30)
                    or point.kind is RateKind.PREPRODUCTION
                    and point.observed_on < date(2021, 1, 1)
                ):
                    raise ValueError("POLSTR date and claimed classification conflict")
                key = (point.observed_on, point.published_on)
                if key in seen:
                    raise ValueError("duplicate observation version")
                order = (point.observed_on, point.published_on or date.min)
                if previous is not None and order < previous:
                    raise ValueError("observations must be in date order")
                seen.add(key)
                previous = order
                observations.append(point)
            except (ValueError, TypeError) as error:
                raise ValueError(f"CSV row {row_number}: {error}") from error
    except csv.Error as error:
        raise ValueError(f"CSV row {reader.line_num}: {error}") from error
    if identity is None:
        raise ValueError("CSV contains no observations")
    return RateSeries(
        *identity,
        hashlib.sha256(raw).hexdigest(),
        imported_at,
        tuple(observations),
    )


@dataclass(frozen=True, slots=True)
class CsvRateProvider:
    path: Path

    def load(self, *, imported_at: datetime | None = None) -> RateSeries:
        """Read a local file without network activity or modifying its bytes."""
        return load_csv_bytes(
            self.path.read_bytes(),
            imported_at=imported_at if imported_at is not None else datetime.now(UTC),
        )
