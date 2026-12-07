"""Read-only projection of stored FX rate provenance for UI and preview payloads."""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Mapping


def effective_transaction_original(row: Mapping[str, Any]) -> tuple[int | None, str]:
    """Return the canonical (original_minor, original_currency) pair for a transaction."""
    currency = str(row.get("original_currency") or row.get("currency") or "").strip().upper()
    original_minor = row.get("amount_original_minor")
    if original_minor is None:
        original_minor = row.get("amount_minor")
    return (int(original_minor) if original_minor is not None else None, currency)


def load_fx_rate_details(
    connection: sqlite3.Connection,
    pairs: Iterable[tuple[str, str | None]],
) -> dict[str, dict[str, Any]]:
    """Batch-load FX rate, provenance, and latest verification details per transaction."""
    linked = [
        (str(transaction_id), str(fx_rate_id))
        for transaction_id, fx_rate_id in pairs
        if transaction_id and fx_rate_id
    ]
    if not linked:
        return {}

    rate_ids = list(dict.fromkeys(fx_rate_id for _, fx_rate_id in linked))
    rate_placeholders = ", ".join("?" for _ in rate_ids)
    rate_rows = connection.execute(
        f"""
        SELECT
            fx.fx_rate_id,
            fx.rate_date,
            fx.base_currency,
            fx.quote_currency,
            fx.rate,
            fx.rate_source,
            fx.source_reference,
            fx.rule_version_id,
            fp.provenance_kind,
            fp.primary_source_reference,
            fp.raw_observation,
            fp.raw_observation_hash
        FROM fx_rates fx
        LEFT JOIN fx_provenance fp ON fp.fx_rate_id = fx.fx_rate_id
        WHERE fx.fx_rate_id IN ({rate_placeholders})
        """,
        rate_ids,
    ).fetchall()
    rates_by_id = {str(row["fx_rate_id"]): row for row in rate_rows}
    if not rates_by_id:
        return {}

    tx_ids = list(dict.fromkeys(tx_id for tx_id, _ in linked))
    tx_placeholders = ", ".join("?" for _ in tx_ids)
    verification_rows = connection.execute(
        f"""
        SELECT
            transaction_id,
            fx_rate_id,
            source_url,
            raw_observation,
            raw_observation_hash,
            created_at
        FROM fx_verifications
        WHERE transaction_id IN ({tx_placeholders})
        ORDER BY verification_id DESC
        """,
        tx_ids,
    ).fetchall()
    verifications: dict[tuple[str, str], sqlite3.Row] = {}
    for row in verification_rows:
        key = (str(row["transaction_id"]), str(row["fx_rate_id"]))
        if key not in verifications:
            verifications[key] = row

    result: dict[str, dict[str, Any]] = {}
    for tx_id, fx_rate_id in linked:
        rate_row = rates_by_id.get(fx_rate_id)
        if rate_row is None:
            continue
        verification = verifications.get((tx_id, fx_rate_id))
        source_reference = (
            verification["source_url"]
            if verification is not None and verification["source_url"]
            else rate_row["source_reference"] or rate_row["primary_source_reference"]
        )
        raw_observation = (
            verification["raw_observation"]
            if verification is not None and verification["raw_observation"]
            else rate_row["raw_observation"]
        )
        raw_observation_hash = (
            verification["raw_observation_hash"]
            if verification is not None and verification["raw_observation_hash"]
            else rate_row["raw_observation_hash"]
        )
        result[tx_id] = {
            "fx_rate_id": str(rate_row["fx_rate_id"]),
            "rate": str(rate_row["rate"]),
            "base_currency": str(rate_row["base_currency"]).upper(),
            "quote_currency": str(rate_row["quote_currency"]).upper(),
            "rate_date": str(rate_row["rate_date"])[:10],
            "rate_source": str(rate_row["rate_source"]),
            "source_reference": source_reference,
            "provenance_kind": rate_row["provenance_kind"],
            "raw_observation": raw_observation,
            "raw_observation_hash": raw_observation_hash,
            "verified_at": verification["created_at"] if verification is not None else None,
            "rule_version_id": rate_row["rule_version_id"],
        }
    return result
