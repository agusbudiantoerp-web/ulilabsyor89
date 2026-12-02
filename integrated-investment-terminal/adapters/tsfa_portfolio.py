"""Adapter for TSFA V1.3 Indonesia/IDR portfolio positions."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from contracts import PortfolioPosition


def tsfa_positions_to_contracts(
    result: Any,
    *,
    owner_id: str,
    portfolio_id: str,
    as_of: str,
    source_fingerprint: str,
) -> list[PortfolioPosition]:
    """Map validated TSFA positions without persisting or changing the TSFA ledger.

    TSFA V1.3 currently supports Indonesia/IDR only. The adapter rejects other
    markets/currencies rather than guessing a conversion or market mapping.
    """
    frame = getattr(result, "positions", None)
    if frame is None or not hasattr(frame, "to_dict"):
        raise ValueError("Hasil TSFA harus memiliki positions DataFrame.")
    records = frame.to_dict("records")
    if not records:
        raise ValueError("Tidak ada posisi TSFA untuk dipetakan.")
    mapped = []
    for row in records:
        market_name = str(row.get("Market") or "").strip().lower()
        currency = str(row.get("Currency") or "").strip().upper()
        if market_name not in {"indonesia", "indonesia (bei)", "bei"} or currency != "IDR":
            raise ValueError("Adapter TSFA V1.3 hanya menerima Indonesia / IDR.")
        mapped.append(
            PortfolioPosition(
                owner_id=owner_id,
                portfolio_id=portfolio_id,
                instrument_id=str(row.get("Ticker") or "").strip().upper(),
                market="IDX",
                quantity=row.get("Quantity_Shares"),
                average_cost=row.get("Average_Cost"),
                currency="IDR",
                as_of=as_of,
                source_fingerprint=source_fingerprint,
            )
        )
    return mapped
