from __future__ import annotations

import hashlib
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from autonomo_taxes.ledger_db import LedgerDB
from autonomo_taxes.services.application import AccountingService, RuntimeConfig


def _config(tmp_path: Path) -> RuntimeConfig:
    return RuntimeConfig(
        project_root=tmp_path,
        database=tmp_path / "autonomo.sqlite",
        inbox_root=None,
        archive_root=None,
        cache_root=tmp_path / "cache",
    )


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dump(database: Path) -> str:
    with sqlite3.connect(database) as connection:
        return "\n".join(connection.iterdump())


def test_fx_projection_surfaces_original_currency_eur_and_rate_details_across_endpoints(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    period = "2026-Q3"
    with LedgerDB.initialize(config.database) as db:
        party = db.upsert_counterparty(
            external_key="synthetic-us-vendor",
            display_name="Synthetic Cloud LLC",
            country_code="US",
        )
        doc = db.upsert_document(
            external_key="synthetic-usd-doc",
            counterparty_id=party["counterparty_id"],
            document_type="expense_invoice",
            document_number="SYN-USD-100",
            issued_on="2026-08-10",
            period_key=period,
            currency="USD",
            total_minor=9900,
            lifecycle_status="approved",
            source_hash=_sha("synthetic-usd-doc"),
        )
        ecb_rate = db.add_fx_rate(
            rate_date="2026-08-10",
            base_currency="USD",
            quote_currency="EUR",
            rate="0.87262626",
            rate_source="ecb",
            source_hash=_sha("ecb-usd-2026-08-10"),
            source_reference="https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A",
            provenance={
                "provenance_kind": "official",
                "primary_source_reference": "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A",
                "raw_observation": "2026-08-10,USD,1.145966",
                "raw_observation_hash": _sha("2026-08-10,USD,1.145966"),
            },
        )
        converted = db.add_transaction(
            external_key="synthetic-usd-converted",
            period_key=period,
            transaction_date="2026-08-10",
            booking_date="2026-08-10",
            entry_type="expense",
            description="Synthetic cloud subscription",
            amount_minor=9900,
            currency="USD",
            amount_original_minor=9900,
            original_currency="USD",
            amount_eur_minor=8639,
            fx_rate_id=ecb_rate["fx_rate_id"],
            direction="debit",
            lifecycle_status="approved",
            document_id=doc["document_id"],
            counterparty_id=party["counterparty_id"],
            source_hash=_sha("synthetic-usd-converted"),
        )
        db.connection.execute(
            """
            INSERT INTO fx_verifications (
                transaction_id, fx_rate_id, source_url, raw_observation, raw_observation_hash, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                converted["transaction_id"],
                ecb_rate["fx_rate_id"],
                "https://data-api.ecb.europa.eu/verified/2026-08-10",
                "VERIFIED:2026-08-10,USD,1.145966",
                _sha("VERIFIED:2026-08-10,USD,1.145966"),
                "2026-08-11T08:00:00Z",
            ),
        )
        db.add_detailed_tax_treatment(
            transaction_id=converted["transaction_id"],
            treatment_type="expense",
            tax_code="non_eu_service_reverse_charge",
            deductible_irpf_minor=8639,
            deductible_vat_minor=0,
            include_modelo130=True,
            source_hash=_sha("synthetic-usd-converted-tt"),
        )

        settlement_rate = db.add_fx_rate(
            rate_date="2026-08-12",
            base_currency="GBP",
            quote_currency="EUR",
            rate="1.1850",
            rate_source="actual_settlement",
            source_hash=_sha("settlement-gbp-2026-08-12"),
            source_reference="Bank statement #SYN-42",
            provenance={
                "provenance_kind": "documented_settlement",
                "primary_source_reference": "Bank statement #SYN-42",
                "raw_observation": "100.00 GBP settled at 118.50 EUR",
                "raw_observation_hash": _sha("100.00 GBP settled at 118.50 EUR"),
            },
        )
        settlement_tx = db.add_transaction(
            external_key="synthetic-gbp-settlement",
            period_key=period,
            transaction_date="2026-08-12",
            booking_date="2026-08-12",
            entry_type="income",
            description="Synthetic consulting invoice",
            amount_minor=10000,
            currency="GBP",
            amount_original_minor=10000,
            original_currency="GBP",
            amount_eur_minor=11850,
            fx_rate_id=settlement_rate["fx_rate_id"],
            direction="credit",
            lifecycle_status="posted",
            counterparty_id=party["counterparty_id"],
            source_hash=_sha("synthetic-gbp-settlement"),
        )

        # Booked with legacy currency='EUR' while original_currency is USD and no EUR amount yet.
        unconfirmed = db.add_transaction(
            external_key="synthetic-usd-unconfirmed",
            period_key=period,
            transaction_date="2026-08-15",
            booking_date="2026-08-15",
            entry_type="expense",
            description="Synthetic pending USD expense",
            amount_minor=4325,
            currency="EUR",
            amount_original_minor=4325,
            original_currency="USD",
            amount_eur_minor=None,
            direction="debit",
            lifecycle_status="approved",
            counterparty_id=party["counterparty_id"],
            source_hash=_sha("synthetic-usd-unconfirmed"),
        )
        db.connection.execute(
            "UPDATE transactions SET amount_eur_minor = NULL WHERE transaction_id = ?",
            (unconfirmed["transaction_id"],),
        )

        eur_tx = db.add_transaction(
            external_key="synthetic-eur-expense",
            period_key=period,
            transaction_date="2026-08-16",
            booking_date="2026-08-16",
            entry_type="expense",
            description="Synthetic local expense",
            amount_minor=12100,
            currency="EUR",
            amount_original_minor=12100,
            original_currency="EUR",
            amount_eur_minor=12100,
            direction="debit",
            lifecycle_status="posted",
            counterparty_id=party["counterparty_id"],
            source_hash=_sha("synthetic-eur-expense"),
        )
        db.connection.commit()

    before = _dump(config.database)
    app = AccountingService(config)

    tx_rows = {row["transaction_id"]: row for row in app.transactions(period)}
    usd_row = tx_rows[converted["transaction_id"]]
    assert usd_row["original_currency"] == "USD"
    assert usd_row["amount_original"] == "99.00"
    assert usd_row["amount_eur"] == "86.39"
    assert usd_row["fx_rate"] == {
        "fx_rate_id": ecb_rate["fx_rate_id"],
        "rate": "0.87262626",
        "base_currency": "USD",
        "quote_currency": "EUR",
        "rate_date": "2026-08-10",
        "rate_source": "ecb",
        "source_reference": "https://data-api.ecb.europa.eu/verified/2026-08-10",
        "provenance_kind": "official",
        "raw_observation": "VERIFIED:2026-08-10,USD,1.145966",
        "raw_observation_hash": _sha("VERIFIED:2026-08-10,USD,1.145966"),
        "verified_at": "2026-08-11T08:00:00Z",
        "rule_version_id": None,
    }

    gbp_row = tx_rows[settlement_tx["transaction_id"]]
    assert gbp_row["original_currency"] == "GBP"
    assert gbp_row["amount_original"] == "100.00"
    assert gbp_row["amount_eur"] == "118.50"
    assert gbp_row["fx_rate"]["rate"] == "1.185"
    assert gbp_row["fx_rate"]["rate_source"] == "actual_settlement"
    assert gbp_row["fx_rate"]["source_reference"] == "Bank statement #SYN-42"
    assert gbp_row["fx_rate"]["provenance_kind"] == "documented_settlement"
    assert gbp_row["fx_rate"]["verified_at"] is None

    pending_row = tx_rows[unconfirmed["transaction_id"]]
    assert pending_row["original_currency"] == "USD"
    assert pending_row["amount_original"] == "43.25"
    assert pending_row["amount_eur"] is None
    assert pending_row["fx_rate"] is None

    eur_row = tx_rows[eur_tx["transaction_id"]]
    assert eur_row["original_currency"] == "EUR"
    assert eur_row["amount_original"] == "121.00"
    assert eur_row["amount_eur"] == "121.00"
    assert eur_row["fx_rate"] is None

    # Expenses endpoint and summary must respect original_currency over currency.
    expense_page = app.expenses(period, today=date(2026, 8, 20))
    assert expense_page["summary"]["purchase"]["approved"]["missing_amount_count"] == 1
    assert expense_page["summary"]["purchase"]["approved"]["known_amount_minor"] == 8639
    exp_by_id = {row["transaction_id"]: row for row in expense_page["rows"]}
    assert exp_by_id[converted["transaction_id"]]["fx_rate"]["rate"] == "0.87262626"
    assert exp_by_id[unconfirmed["transaction_id"]]["amount_eur"] is None

    # Contact operations and dashboard recent transactions carry the same FX details.
    contact_rows = {
        row["transaction_id"]: row
        for row in app.counterparty_transactions(party["counterparty_id"], period_key=period)["rows"]
    }
    assert contact_rows[converted["transaction_id"]]["fx_rate"]["rate"] == "0.87262626"

    # Transaction detail includes fx_rate for converted rows and omits it for EUR rows.
    usd_detail = app.transaction_detail(converted["transaction_id"])
    assert usd_detail["fx_rate"]["rate"] == "0.87262626"
    assert usd_detail["fx_rate"]["rate_source"] == "ecb"
    eur_detail = app.transaction_detail(eur_tx["transaction_id"])
    assert "fx_rate" not in eur_detail

    # Posting preview carries original_currency, amount_original, and fx_rate.
    preview = app.posting_preview(period)
    preview_items = {
        item["transaction_id"]: item
        for bucket in ("ready", "deferred", "blocked")
        for item in preview[bucket]
    }
    assert preview_items[converted["transaction_id"]]["original_currency"] == "USD"
    assert preview_items[converted["transaction_id"]]["amount_original"] == "99.00"
    assert preview_items[converted["transaction_id"]]["amount_eur"] == "86.39"
    assert preview_items[converted["transaction_id"]]["fx_rate"]["rate"] == "0.87262626"
    assert preview_items[unconfirmed["transaction_id"]]["original_currency"] == "USD"
    assert preview_items[unconfirmed["transaction_id"]]["amount_original"] == "43.25"
    assert preview_items[unconfirmed["transaction_id"]]["amount_eur"] is None

    # Documents include total_original even when non-EUR.
    docs = app.documents(period)
    assert docs[0]["currency"] == "USD"
    assert docs[0]["total_original"] == "99.00"
    assert docs[0]["total_eur"] is None

    assert _dump(config.database) == before
