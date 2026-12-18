"""A reviewed annual control closes the gap left by posted source-book charges."""
import hashlib
import json
from uuid import uuid4

import pytest

from autonomo_taxes.asset_lifecycle import continue_asset
from autonomo_taxes.depreciation import IMPORTED_METHOD, book_year_summary
from autonomo_taxes.expense_workflow import recognize_period
from autonomo_taxes.history_migration import _ensure_derived_quarter_schedule, _stable_payload_hash
from autonomo_taxes.ledger_db import open as open_db
from test_asset_lifecycle import imported_asset
from test_aeat_books import _historical_asset_charge


@pytest.fixture
def carryover(tmp_path):
    fixture, asset_id = imported_asset(tmp_path)
    book = tmp_path / "source.xlsx"
    book.write_bytes(b"synthetic workbook")
    with open_db(fixture["database"]) as db:
        q = db.connection.execute
        q("UPDATE assets SET depreciation_method=?,aeat_amortization_method='01'", (IMPORTED_METHOD,))
        asset = q("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
        q("UPDATE documents SET document_type='gastos_book',source_path=? WHERE document_id=?",
          (str(book), asset["document_id"]))
        q("UPDATE tax_treatments SET treatment_type='expense',aeat_expense_concept='G03' WHERE transaction_id=?",
          (asset["acquisition_transaction_id"],))
        db.connection.commit()
        _historical_asset_charge(db, asset, "2025-09-30", 1875)
        db.add_amortization_entry(asset_id=asset_id, period_key="2025", amount_minor=2500,
            entry_kind="annual_evidence", source_book_line_id="book:1", source_hash="synthetic:annual")
        projection = db.add_amortization_entry(asset_id=asset_id, period_key="2025-Q4", amount_minor=630,
            source_book_line_id="book:1:derived:2025-Q4", include_in_books=False,
            source_hash=_stable_payload_hash({"kind": "derived_quarter_schedule",
                "annual_source_book_line_id": "book:1", "period_key": "2025-Q4", "amount_minor": 630}))
        args = dict(asset_id=asset_id, as_of="2025-09-30", prior_year_minor=2493, current_year_minor=1875,
                    annual_control_minor=2500, evidence_ref="synthetic annual book", reason="Reviewed continuation",
                    acquisition_sha256=hashlib.sha256(book.read_bytes()).hexdigest())
        yield db, args, projection, book


def test_reconcile_and_post_once(carryover, tmp_path):
    db, args, projection, book = carryover
    asset_id = args["asset_id"]
    q = db.connection.execute
    before = book_year_summary(db.connection, asset_id, 2025, through_date=args["as_of"])
    plan = continue_asset(db, **args)
    assert plan == continue_asset(db, **args)
    with pytest.raises(ValueError, match="overwrite"):
        _ensure_derived_quarter_schedule(db, asset_id=asset_id, row={}, year=2025)
    assert json.loads(plan["parameters_json"])["reconciliation"]["previous_projection"]["amount_minor"] == 630
    assert book_year_summary(db.connection, asset_id, 2025, through_date=args["as_of"]) == before
    rows = q("SELECT * FROM amortization_entries WHERE recognition_on IS NOT NULL ORDER BY recognition_on").fetchall()
    assert rows[0]["amount_minor"] == 625
    assert rows[0]["recognition_on"] == "2025-12-31"
    assert rows[0]["row_version"] == projection["row_version"] + 1
    assert rows[1]["amount_minor"] == 616
    assert sum(r["amount_minor"] for r in rows) == 10000 - 2493 - 1875
    assert not any(r["include_in_books"] for r in rows)
    assert book_year_summary(db.connection, asset_id, 2025)["pending"] == [projection["amortization_entry_id"]]

    def post():
        return recognize_period(db, projection["amortization_entry_id"], expected_version=rows[0]["row_version"],
                                request_id=str(uuid4()), actor="test", archive_root=tmp_path / "archive")

    original = book.read_bytes()
    book.write_bytes(b"changed")
    with pytest.raises(ValueError, match="workbook"):
        post()
    book.write_bytes(original)
    assert post()["transaction_id"] == post()["transaction_id"]
    summary = book_year_summary(db.connection, asset_id, 2025)
    assert not summary["pending"] and summary["current_minor"] == 2500
    assert book_year_summary(db.connection, asset_id, 2026)["prior_minor"] == 4993


@pytest.mark.parametrize("fault", ["control", "opening", "included", "edited", "closed", "extra", "later_charge", "digest"])
def test_unsafe_reconciliation_has_no_side_effects(carryover, fault):
    db, args, projection, book = carryover
    q = db.connection.execute
    if fault == "control":
        args["annual_control_minor"] += 1
    elif fault == "opening":
        args["prior_year_minor"] += 1
    elif fault in ("included", "edited"):
        change = "include_in_books=1" if fault == "included" else "amount_minor=42"
        q(f"UPDATE amortization_entries SET {change} WHERE amortization_entry_id=?", (projection["amortization_entry_id"],))
    elif fault == "closed":
        q("UPDATE periods SET status='closed' WHERE period_key='2025-Q4'")
    elif fault == "extra":
        db.add_amortization_entry(asset_id=args["asset_id"], period_key="2026-Q1", amount_minor=1, source_hash="extra")
    elif fault == "later_charge":
        _historical_asset_charge(db, q("SELECT * FROM assets").fetchone(), "2025-12-31", 1)
    else:
        args["acquisition_sha256"] = "invalid"
    db.connection.commit()
    before = list(db.connection.iterdump())
    with pytest.raises(ValueError):
        continue_asset(db, **args)
    assert list(db.connection.iterdump()) == before
