"""Reviewed official bank statement bridge for RIM inputs.

The bridge accepts only analyst-normalized statement values with explicit
source provenance. PDF extraction candidates are never accepted directly.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import re
from urllib.parse import urlsplit

ISSUER_DOMAINS = {
    "BBCA": ("bca.co.id",),
    "BBRI": ("bri.co.id", "ir-bri.com"),
    "BMRI": ("bankmandiri.co.id",),
}
FIELDS = ("equity", "net_income", "shares", "average_equity")
UNITS = {
    "IDR": 1.0,
    "IDR_THOUSAND": 1_000.0,
    "IDR_MILLION": 1_000_000.0,
    "IDR_BILLION": 1_000_000_000.0,
    "SHARES": 1.0,
    "SHARES_THOUSAND": 1_000.0,
    "SHARES_MILLION": 1_000_000.0,
}


class BankStatementBridgeError(ValueError):
    """Raised when official statement inputs cannot safely feed bank RIM."""


def _finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _period(value):
    try:
        return date.fromisoformat(str(value or "").strip()[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def _approved_url(ticker, url):
    parsed = urlsplit(str(url or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = ISSUER_DOMAINS.get(ticker, ())
    return bool(
        parsed.scheme.lower() == "https"
        and host
        and any(host == domain or host.endswith("." + domain) for domain in allowed)
        and not parsed.username
        and not parsed.password
    )


def validate_and_apply_official_statement(data: dict, packet: dict) -> dict:
    """Return a copied data object with reviewed parent-basis inputs applied.

    Packet schema:
      ticker, period, source_name, source_url, document_sha256,
      currency='IDR', analyst_confirmed=True,
      fields: {equity, net_income, shares, average_equity}, each containing
      value, unit, page, basis, period.
    Amounts are converted to absolute IDR; shares to absolute shares.
    Net income may be negative. All other values must be positive.
    """
    if not isinstance(data, dict) or not isinstance(packet, dict):
        raise BankStatementBridgeError("Data saham atau packet laporan tidak valid.")
    ticker = str(data.get("ticker") or "").upper().replace(".JK", "").strip()
    if ticker not in ISSUER_DOMAINS or str(packet.get("ticker") or "").upper().replace(".JK", "").strip() != ticker:
        raise BankStatementBridgeError("Ticker packet laporan tidak cocok atau belum didukung.")
    period = _period(packet.get("period"))
    if not period:
        raise BankStatementBridgeError("Periode laporan harus berupa tanggal ISO yang valid.")
    # The reviewed filing is the authoritative replacement for stale provider
    # statement dates. Each submitted field is independently required to match
    # this packet period below; do not block the bridge merely because provider
    # financials are older.
    if str(packet.get("currency") or "").upper() != "IDR":
        raise BankStatementBridgeError("Mata uang laporan harus IDR.")
    if not _approved_url(ticker, packet.get("source_url")):
        raise BankStatementBridgeError("URL harus HTTPS dari domain resmi emiten yang sesuai.")
    if not str(packet.get("source_name") or "").strip():
        raise BankStatementBridgeError("Nama sumber laporan resmi wajib diisi.")
    document_hash = str(packet.get("document_sha256") or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", document_hash):
        raise BankStatementBridgeError("SHA-256 dokumen harus berupa 64 karakter heksadesimal.")
    if packet.get("analyst_confirmed") is not True:
        raise BankStatementBridgeError("Analis belum mengonfirmasi pemeriksaan laporan.")
    fields = packet.get("fields") if isinstance(packet.get("fields"), dict) else {}
    normalized = {}
    for name in FIELDS:
        item = fields.get(name) if isinstance(fields.get(name), dict) else {}
        value = _finite(item.get("value"))
        unit = str(item.get("unit") or "").upper()
        page = item.get("page")
        field_period = _period(item.get("period"))
        basis = str(item.get("basis") or "").strip()
        if value is None or unit not in UNITS or not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise BankStatementBridgeError(f"{name}: nilai, unit, atau referensi halaman tidak valid.")
        if field_period != period or not basis:
            raise BankStatementBridgeError(f"{name}: periode dan basis akuntansi harus dinyatakan dan cocok.")
        if name in ("equity", "average_equity", "shares") and value <= 0:
            raise BankStatementBridgeError(f"{name}: nilai harus positif.")
        if name in ("equity", "average_equity") and not unit.startswith("IDR"):
            raise BankStatementBridgeError(f"{name}: unit harus berupa IDR.")
        if name == "net_income" and not unit.startswith("IDR"):
            raise BankStatementBridgeError("net_income: unit harus berupa IDR.")
        if name == "shares" and not unit.startswith("SHARES"):
            raise BankStatementBridgeError("shares: unit harus berupa SHARES.")
        normalized[name] = value * UNITS[unit]
    if normalized["equity"] <= 0 or normalized["average_equity"] <= 0 or normalized["shares"] <= 0:
        raise BankStatementBridgeError("Ekuitas, average equity, dan shares harus positif.")
    annualization_factor = _finite(packet.get("net_income_annualization_factor", 1.0))
    if annualization_factor is None or not 0.25 <= annualization_factor <= 4.0:
        raise BankStatementBridgeError("Faktor annualisasi laba harus berada di antara 0,25 dan 4,00.")
    reported_net_income = normalized["net_income"]
    normalized["net_income"] = reported_net_income * annualization_factor
    result = deepcopy(data)
    ratios = dict(result.get("ratios") or {})
    ratios.update({
        "Total stockholders equity": normalized["equity"],
        "Net income attributable to parent": normalized["net_income"],
        "Shares outstanding": normalized["shares"],
        "Average stockholders equity": normalized["average_equity"],
        "Calculated ROE (%)": normalized["net_income"] / normalized["average_equity"] * 100.0,
    })
    result["ratios"] = ratios
    result["latest_balance_period"] = period
    result["latest_financial_period"] = period
    result["core_fundamentals_attestation"] = {
        "ticker": ticker, "period": period, "currency": "IDR", "unit": "IDR",
        "source_name": packet["source_name"], "source_url": packet["source_url"],
        "document_sha256": document_hash, "analyst_confirmed": True,
        "pages": {key: fields[key]["page"] for key in FIELDS},
        "values": normalized,
        "reported_net_income": reported_net_income,
        "net_income_annualization_factor": annualization_factor,
        "equity_basis": fields["equity"]["basis"],
        "earnings_basis": fields["net_income"]["basis"],
        "shares_basis": fields["shares"]["basis"],
        "average_equity_basis": fields["average_equity"]["basis"],
    }
    result["core_fundamentals_official"] = True
    result["data_source"] = "Analyst-reviewed official bank filing bridge"
    return result
