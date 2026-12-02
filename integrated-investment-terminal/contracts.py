"""Canonical, provenance-first data contracts for the integrated workspace.

This module defines the interchange boundary. It deliberately does not write to
any engine database until an engine-specific adapter and migration are reviewed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import math
import re
from typing import Any, Mapping
from urllib.parse import urlparse


CURRENCIES = {"IDR", "USD", "SGD", "EUR", "GBP", "JPY", "AUD", "HKD"}
MARKETS = {"IDX", "US", "PRIVATE", "MULTI"}
RECORD_STATUSES = {"DRAFT", "REVIEW_REQUIRED", "VERIFIED", "REJECTED"}
VALUATION_SNAPSHOT_STATUSES = RECORD_STATUSES | {"INSUFFICIENT_DATA"}
PERIOD_TYPES = {"FY", "Q1", "Q2", "Q3", "Q4", "TTM", "AS_OF", "LTM"}
MODEL_STATUSES = {"SUCCESS", "REVIEW_REQUIRED", "BLOCKED", "FAILED"}


def _nonblank(value: Any, field: str) -> str:
    result = str(value or "").strip()
    if not result:
        raise ValueError(f"{field} wajib diisi.")
    return result


def _iso_datetime(value: str, field: str) -> str:
    raw = _nonblank(value, field)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} harus berupa ISO-8601 datetime.") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} wajib menyertakan timezone.")
    return parsed.isoformat()


def _finite_decimal(value: Any, field: str) -> str:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field} harus numerik.") from exc
    if not number.is_finite():
        raise ValueError(f"{field} harus finite.")
    return format(number, "f")


@dataclass(frozen=True)
class SourceProvenance:
    source_name: str
    source_url: str
    document_sha256: str
    retrieved_at: str
    page_reference: str
    analyst_id: str
    verification_status: str = "REVIEW_REQUIRED"

    def __post_init__(self) -> None:
        _nonblank(self.source_name, "source_name")
        _nonblank(self.analyst_id, "analyst_id")
        _nonblank(self.page_reference, "page_reference")
        parsed = urlparse(_nonblank(self.source_url, "source_url"))
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("source_url wajib HTTPS dan memiliki host.")
        digest = str(self.document_sha256 or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("document_sha256 harus SHA-256 hex 64 karakter.")
        if self.verification_status not in RECORD_STATUSES:
            raise ValueError("verification_status tidak dikenal.")
        object.__setattr__(self, "document_sha256", digest)
        object.__setattr__(self, "retrieved_at", _iso_datetime(self.retrieved_at, "retrieved_at"))


@dataclass(frozen=True)
class FinancialMetric:
    metric_name: str
    entity_id: str
    market: str
    period_type: str
    period_end: str
    value: str | int | float | Decimal
    unit: str
    currency: str
    accounting_basis: str
    provenance: SourceProvenance

    def __post_init__(self) -> None:
        _nonblank(self.metric_name, "metric_name")
        _nonblank(self.entity_id, "entity_id")
        _nonblank(self.accounting_basis, "accounting_basis")
        if self.market not in MARKETS:
            raise ValueError("market tidak dikenal.")
        if self.period_type not in PERIOD_TYPES:
            raise ValueError("period_type tidak dikenal.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(self.period_end)):
            raise ValueError("period_end harus YYYY-MM-DD.")
        datetime.strptime(self.period_end, "%Y-%m-%d")
        if self.currency not in CURRENCIES:
            raise ValueError("currency harus kode ISO-4217 yang didukung.")
        _nonblank(self.unit, "unit")
        object.__setattr__(self, "value", _finite_decimal(self.value, "value"))


@dataclass(frozen=True)
class ValuationSnapshot:
    snapshot_id: str
    owner_id: str
    entity_id: str
    market: str
    model_name: str
    model_version: str
    as_of: str
    currency: str
    enterprise_value: str | int | float | Decimal | None
    equity_value: str | int | float | Decimal | None
    status: str
    assumptions_hash: str
    input_fingerprint: str
    warnings: tuple[str, ...] = ()
    equity_value_per_share: str | int | float | Decimal | None = None
    current_price_per_share: str | int | float | Decimal | None = None

    def __post_init__(self) -> None:
        for field in ("snapshot_id", "owner_id", "entity_id", "model_name", "model_version"):
            _nonblank(getattr(self, field), field)
        if self.market not in MARKETS or self.currency not in CURRENCIES:
            raise ValueError("market atau currency tidak didukung.")
        if self.status not in VALUATION_SNAPSHOT_STATUSES:
            raise ValueError("status valuasi tidak dikenal.")
        object.__setattr__(self, "as_of", _iso_datetime(self.as_of, "as_of"))
        for field in ("enterprise_value", "equity_value", "equity_value_per_share", "current_price_per_share"):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, _finite_decimal(value, field))
        for field in ("assumptions_hash", "input_fingerprint"):
            if not re.fullmatch(r"[0-9a-fA-F]{64}", str(getattr(self, field) or "")):
                raise ValueError(f"{field} harus SHA-256 hex 64 karakter.")
        object.__setattr__(self, "warnings", tuple(str(x) for x in self.warnings))


@dataclass(frozen=True)
class PortfolioPosition:
    owner_id: str
    portfolio_id: str
    instrument_id: str
    market: str
    quantity: str | int | float | Decimal
    average_cost: str | int | float | Decimal
    currency: str
    as_of: str
    source_fingerprint: str

    def __post_init__(self) -> None:
        for field in ("owner_id", "portfolio_id", "instrument_id"):
            _nonblank(getattr(self, field), field)
        if self.market not in MARKETS or self.currency not in CURRENCIES:
            raise ValueError("market atau currency tidak didukung.")
        for field in ("quantity", "average_cost"):
            number = Decimal(_finite_decimal(getattr(self, field), field))
            if number < 0:
                raise ValueError(f"{field} tidak boleh negatif.")
            object.__setattr__(self, field, format(number, "f"))
        object.__setattr__(self, "as_of", _iso_datetime(self.as_of, "as_of"))
        if not re.fullmatch(r"[0-9a-fA-F]{64}", str(self.source_fingerprint or "")):
            raise ValueError("source_fingerprint harus SHA-256 hex 64 karakter.")


@dataclass(frozen=True)
class ModelRunEnvelope:
    run_id: str
    owner_id: str
    engine: str
    model_name: str
    model_version: str
    started_at: str
    completed_at: str
    status: str
    input_fingerprint: str
    assumptions_hash: str
    output_fingerprint: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field in ("run_id", "owner_id", "engine", "model_name", "model_version"):
            _nonblank(getattr(self, field), field)
        if self.status not in MODEL_STATUSES:
            raise ValueError("status model run tidak dikenal.")
        start = datetime.fromisoformat(_iso_datetime(self.started_at, "started_at"))
        end = datetime.fromisoformat(_iso_datetime(self.completed_at, "completed_at"))
        if end < start:
            raise ValueError("completed_at tidak boleh lebih awal dari started_at.")
        for field in ("input_fingerprint", "assumptions_hash"):
            if not re.fullmatch(r"[0-9a-fA-F]{64}", str(getattr(self, field) or "")):
                raise ValueError(f"{field} harus SHA-256 hex 64 karakter.")
        if self.output_fingerprint is not None and not re.fullmatch(
            r"[0-9a-fA-F]{64}", str(self.output_fingerprint)
        ):
            raise ValueError("output_fingerprint harus SHA-256 hex 64 karakter.")
        object.__setattr__(self, "warnings", tuple(str(x) for x in self.warnings))


def canonical_dict(record: Any) -> dict[str, Any]:
    """Convert a validated record to a JSON-compatible canonical dictionary."""
    if not hasattr(record, "__dataclass_fields__"):
        raise TypeError("record harus berupa dataclass contract.")
    return asdict(record)


def canonical_fingerprint(payload: Mapping[str, Any]) -> str:
    """Stable SHA-256 for JSON-like inputs; rejects non-finite float values."""
    import json

    def reject_non_finite(value: Any) -> None:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Payload mengandung nilai float non-finite.")
        if isinstance(value, Mapping):
            for nested in value.values():
                reject_non_finite(nested)
        elif isinstance(value, (list, tuple)):
            for nested in value:
                reject_non_finite(nested)

    reject_non_finite(payload)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
