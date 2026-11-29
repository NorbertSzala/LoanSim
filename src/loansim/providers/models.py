"""Immutable rate-series observations with source and version provenance."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum


class RateKind(StrEnum):
    """What a source value represents, independently of source trust."""

    OBSERVED = "observed"
    PREPRODUCTION = "preproduction"
    RECONSTRUCTED = "reconstructed"
    PROXY = "proxy"
    SYNTHETIC = "synthetic"
    FORECAST = "forecast"


@dataclass(frozen=True, slots=True)
class SeriesObservation:
    observed_on: date
    published_on: date | None
    annual_fraction: Decimal
    kind: RateKind

    def __post_init__(self) -> None:
        if type(self.observed_on) is not date:
            raise ValueError("observation date is invalid")
        if self.published_on is not None and (
            type(self.published_on) is not date or self.published_on < self.observed_on
        ):
            raise ValueError("publication date is invalid")
        if not isinstance(self.annual_fraction, Decimal) or not self.annual_fraction.is_finite():
            raise ValueError("annual rate must be a finite Decimal")
        if not isinstance(self.kind, RateKind):
            raise ValueError("rate classification is invalid")


@dataclass(frozen=True, slots=True)
class RateSeries:
    index_name: str
    tenor: str
    index_definition: str
    source_name: str
    content_sha256: str
    imported_at: datetime
    observations: tuple[SeriesObservation, ...]
    source_verified: bool = field(default=False, kw_only=True)

    def __post_init__(self) -> None:
        for value in (self.index_name, self.tenor, self.index_definition, self.source_name):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("rate-series identity and source are required")
        if (
            not isinstance(self.content_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", self.content_sha256) is None
        ):
            raise ValueError("source content SHA-256 is invalid")
        if (
            type(self.imported_at) is not datetime
            or self.imported_at.tzinfo is None
            or self.imported_at.utcoffset() is None
        ):
            raise ValueError("import time must include a time zone")
        if type(self.source_verified) is not bool:
            raise ValueError("source verification status is invalid")
        if (
            not isinstance(self.observations, tuple)
            or not self.observations
            or not all(isinstance(point, SeriesObservation) for point in self.observations)
        ):
            raise ValueError("rate series requires observations")
        keys = [(point.observed_on, point.published_on) for point in self.observations]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate observation version")
