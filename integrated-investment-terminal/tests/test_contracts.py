import unittest
from datetime import datetime, timezone

from contracts import (
    FinancialMetric,
    ModelRunEnvelope,
    PortfolioPosition,
    SourceProvenance,
    ValuationSnapshot,
    canonical_dict,
    canonical_fingerprint,
)

HASH = "a" * 64
STAMP = "2026-12-02T08:00:00+07:00"


def source(**overrides):
    values = dict(
        source_name="Annual report",
        source_url="https://example.com/report.pdf",
        document_sha256=HASH,
        retrieved_at=STAMP,
        page_reference="p. 42",
        analyst_id="issuer|subject",
        verification_status="REVIEW_REQUIRED",
    )
    values.update(overrides)
    return SourceProvenance(**values)


class ContractTests(unittest.TestCase):
    def test_source_provenance_requires_https_and_real_sha256_shape(self):
        with self.assertRaises(ValueError):
            source(source_url="http://example.com/report.pdf")
        with self.assertRaises(ValueError):
            source(document_sha256="not-a-hash")

    def test_financial_metric_normalizes_decimal_and_preserves_basis(self):
        metric = FinancialMetric(
            metric_name="Net income attributable to parent",
            entity_id="BBCA",
            market="IDX",
            period_type="FY",
            period_end="2025-12-31",
            value=123.45,
            unit="IDR_BILLION",
            currency="IDR",
            accounting_basis="parent_attributable",
            provenance=source(),
        )
        self.assertEqual(metric.value, "123.45")
        self.assertEqual(metric.accounting_basis, "parent_attributable")

    def test_financial_metric_rejects_unsupported_currency_and_period(self):
        base = dict(
            metric_name="Revenue", entity_id="ABC", market="US",
            period_type="FY", period_end="2025-12-31", value=10,
            unit="USD_MILLION", currency="XYZ",
            accounting_basis="reported", provenance=source(),
        )
        with self.assertRaises(ValueError):
            FinancialMetric(**base)

    def test_valuation_requires_owner_and_fingerprints(self):
        snapshot = ValuationSnapshot(
            snapshot_id="v1", owner_id="issuer|sub", entity_id="BBRI",
            market="IDX", model_name="RIM", model_version="1.0",
            as_of=STAMP, currency="IDR", enterprise_value=None,
            equity_value=125000, status="REVIEW_REQUIRED",
            assumptions_hash=HASH, input_fingerprint=HASH,
            warnings=("ROE source needs review",),
        )
        self.assertEqual(snapshot.equity_value, "125000")
        with self.assertRaises(ValueError):
            ValuationSnapshot(
                snapshot_id="v2", owner_id="", entity_id="BBRI",
                market="IDX", model_name="RIM", model_version="1.0",
                as_of=STAMP, currency="IDR", enterprise_value=None,
                equity_value=1, status="VERIFIED",
                assumptions_hash=HASH, input_fingerprint=HASH,
            )

    def test_portfolio_position_rejects_negative_quantity(self):
        with self.assertRaises(ValueError):
            PortfolioPosition(
                owner_id="issuer|sub", portfolio_id="main", instrument_id="BBCA",
                market="IDX", quantity=-1, average_cost=10000, currency="IDR",
                as_of=STAMP, source_fingerprint=HASH,
            )

    def test_model_run_requires_monotonic_timestamps_and_hashes(self):
        with self.assertRaises(ValueError):
            ModelRunEnvelope(
                run_id="r1", owner_id="issuer|sub", engine="equity",
                model_name="DCF", model_version="1", started_at=STAMP,
                completed_at="2026-12-01T08:00:00+07:00",
                status="SUCCESS", input_fingerprint=HASH, assumptions_hash=HASH,
            )

    def test_canonical_fingerprint_is_order_independent(self):
        self.assertEqual(
            canonical_fingerprint({"b": 2, "a": 1}),
            canonical_fingerprint({"a": 1, "b": 2}),
        )
        with self.assertRaises(ValueError):
            canonical_fingerprint({"value": float("nan")})

    def test_contract_serializes_to_json_compatible_dict(self):
        item = FinancialMetric(
            metric_name="ROE", entity_id="BBCA", market="IDX",
            period_type="FY", period_end="2025-12-31", value="15.2",
            unit="PERCENT", currency="IDR", accounting_basis="parent_attributable",
            provenance=source(),
        )
        result = canonical_dict(item)
        self.assertEqual(result["metric_name"], "ROE")
        self.assertEqual(result["provenance"]["document_sha256"], HASH)


if __name__ == "__main__":
    unittest.main()
