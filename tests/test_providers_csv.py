"""The local CSV template must preserve exact units and source bytes."""

import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from loansim.providers.csv_provider import CsvRateProvider, load_csv_bytes
from loansim.providers.models import RateKind

HEADER = (
    "index_name,tenor,index_definition,source_name,observed_on,published_on,annual_percent,kind\n"
)
ROW = "TEST 1M,1M,Example annual index,Synthetic test source,2025-01-02,2025-01-03,3.5,synthetic\n"
IMPORTED_AT = datetime(2026, 11, 29, tzinfo=UTC)


def test_csv_import_preserves_exact_percent_dates_and_content_hash() -> None:
    raw = (HEADER + ROW).encode("utf-8")
    series = load_csv_bytes(raw, imported_at=IMPORTED_AT)

    assert series.index_name == "TEST 1M"
    assert series.tenor == "1M"
    assert series.source_verified is False
    assert series.content_sha256 == hashlib.sha256(raw).hexdigest()
    assert len(series.observations) == 1
    assert series.observations[0].annual_fraction == Decimal("0.035")
    assert series.observations[0].observed_on == date(2025, 1, 2)
    assert series.observations[0].published_on == date(2025, 1, 3)
    assert series.observations[0].kind is RateKind.SYNTHETIC


def test_csv_provider_reads_local_file_without_changing_source_bytes(tmp_path: Path) -> None:
    path = tmp_path / "rates.csv"
    raw = (HEADER + ROW).encode("utf-8")
    path.write_bytes(raw)

    series = CsvRateProvider(path).load(imported_at=IMPORTED_AT)

    assert series.content_sha256 == hashlib.sha256(raw).hexdigest()
    assert path.read_bytes() == raw


def test_csv_import_keeps_distinct_publication_revisions() -> None:
    revised = ROW.replace("2025-01-03,3.5", "2025-01-04,3.6")

    series = load_csv_bytes((HEADER + ROW + revised).encode(), imported_at=IMPORTED_AT)

    assert [point.published_on for point in series.observations] == [
        date(2025, 1, 3),
        date(2025, 1, 4),
    ]
    assert [point.annual_fraction for point in series.observations] == [
        Decimal("0.035"),
        Decimal("0.036"),
    ]


def test_csv_import_rejects_false_production_polstr_history() -> None:
    false_history = ROW.replace("TEST 1M", "POLSTR 1M Stopa Składana").replace(
        "2025-01-02,2025-01-03,3.5,synthetic", "2003-01-02,2003-01-03,3.5,observed"
    )

    with pytest.raises(ValueError, match="POLSTR"):
        load_csv_bytes((HEADER + false_history).encode(), imported_at=IMPORTED_AT)


@pytest.mark.parametrize(
    "raw,match",
    [
        (b"\xff", "UTF-8"),
        ((HEADER.replace("annual_percent", "annual_fraction") + ROW).encode(), "header"),
        ((HEADER + ROW.replace("2025-01-02", "2025-02-30")).encode(), "row 2"),
        ((HEADER + ROW.replace("3.5,synthetic", "3.5%,synthetic")).encode(), "row 2"),
        ((HEADER + ROW.replace("3.5,synthetic", '"3,5",synthetic')).encode(), "row 2"),
        ((HEADER + ROW.replace("2025-01-03", "2025-01-01")).encode(), "row 2"),
        ((HEADER + ROW + ROW).encode(), "row 3"),
        ((HEADER + ROW + ROW.replace("TEST 1M", "OTHER 1M")).encode(), "row 3"),
        (
            (HEADER + ROW + ROW.replace("2025-01-02,2025-01-03", "2025-01-01,2025-01-02")).encode(),
            "row 3",
        ),
    ],
)
def test_csv_import_rejects_malformed_or_ambiguous_rows(raw: bytes, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        load_csv_bytes(raw, imported_at=IMPORTED_AT)
