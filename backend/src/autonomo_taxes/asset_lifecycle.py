"""Continue reviewed opening balances and prevent depreciation after disposal."""
from __future__ import annotations

from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
from typing import Any

from .depreciation import (
    CALCULATION_VERSION, IMPORTED_METHOD, RECONCILED_VERSION, continuation_schedule,
    historical_year_summary, quarter_end,
)
from .ledger_db import LedgerDB


def reconciliation_evidence(db: LedgerDB, asset, opening: dict[str, Any]) -> dict[str, Any]:
    """Bind the plan to posted source-book charges and the actual acquisition workbook."""
    year = int(opening["as_of"][:4])
    asset_id = asset["asset_id"]
    if (opening["as_of"] != f"{year}-09-30" or asset["depreciation_method"] != IMPORTED_METHOD
            or asset["aeat_amortization_method"] != "01"):
        raise ValueError("Reconciliation requires a reviewed linear import at September close")
    summary = historical_year_summary(db.connection, asset_id, year, through_date=opening["as_of"])
    full = historical_year_summary(db.connection, asset_id, year)
    if (not summary or summary["pending"] or not full
            or full["pending"] != ["historical_annual_recognition_mismatch"]
            or full["source_hash"] != summary["source_hash"]
            or summary["annual_control_minor"] != opening["annual_control_minor"]
            or summary["prior_minor"] != opening["prior_year_minor"]
            or summary["current_minor"] != opening["current_year_minor"]):
        raise ValueError("Reviewed opening does not match the posted history and annual control")
    control = db.connection.execute("""SELECT ae.* FROM amortization_entries ae JOIN periods p USING(period_id)
        WHERE ae.asset_id=? AND ae.entry_kind='annual_evidence' AND p.period_key=?
        AND ae.include_in_books=0 AND ae.recognition_transaction_id IS NULL""", (asset_id, str(year))).fetchone()
    if not control or not control["source_book_line_id"] or control["amount_minor"] != opening["annual_control_minor"]:
        raise ValueError("Missing source-book annual evidence")
    source = db.connection.execute("""SELECT t.transaction_id,d.document_id,d.source_hash,d.source_path
        FROM transactions t JOIN documents d ON d.document_id=t.document_id
        WHERE t.transaction_id=? AND t.lifecycle_status IN ('posted','included_in_snapshot')
        AND t.entry_type='expense' AND d.document_type='gastos_book'
        AND d.lifecycle_status IN ('approved','posted','included_in_snapshot')
        AND EXISTS (SELECT 1 FROM tax_treatments tt WHERE tt.transaction_id=t.transaction_id
                    AND tt.treatment_type='expense' AND tt.aeat_expense_concept='G03')""",
        (asset["acquisition_transaction_id"],)).fetchone()
    if not source or not source["source_hash"] or not source["source_path"]:
        raise ValueError("Missing posted source-book acquisition")
    path = Path(source["source_path"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != opening["acquisition_sha256"]:
        raise ValueError("Acquisition workbook is missing or changed")
    return {"annual_line": control["source_book_line_id"], "annual_hash": control["source_hash"],
            "history_hash": summary["source_hash"], "acquisition_id": source["transaction_id"],
            "document_id": source["document_id"], "document_hash": source["source_hash"]}


def reviewed_projection(db, asset, opening, later):
    from .history_migration import _stable_payload_hash

    proof = reconciliation_evidence(db, asset, opening)
    period = opening["as_of"][:4] + "-Q4"
    if len(later) != 1:
        raise ValueError("Expected only one derived fourth quarter projection")
    row = later[0]
    expected = _stable_payload_hash({"kind": "derived_quarter_schedule",
        "annual_source_book_line_id": proof["annual_line"], "period_key": period,
        "amount_minor": row["amount_minor"]})
    if (row["period_key"] != period or row["status"] != "open" or row["entry_kind"] != "quarter_schedule"
            or row["source_book_line_id"] != proof["annual_line"] + ":derived:" + period
            or row["source_hash"] != expected or row["include_in_books"]
            or row["recognition_on"] or row["recognition_transaction_id"]):
        raise ValueError("Only an unchanged, unposted derived projection may be reconciled")
    return {"evidence": proof, "previous_projection": dict(row)}


def continue_asset(db: LedgerDB, *, asset_id: str, as_of: str, prior_year_minor: int,
                   current_year_minor: int, evidence_ref: str, reason: str,
                   annual_control_minor: int | None = None, acquisition_sha256: str | None = None) -> dict[str, Any]:
    from .expense_workflow import digest

    day = date.fromisoformat(as_of)
    if as_of != day.isoformat() or quarter_end(day) != day or day > date.today():
        raise ValueError("Opening balance must be at a completed quarter end")
    if any(type(value) is not int or value < 0 for value in (prior_year_minor, current_year_minor)):
        raise ValueError("Opening balances must be nonnegative EUR minor units")
    if not evidence_ref.strip() or not reason.strip():
        raise ValueError("Opening balance evidence and review reason are required")
    opening = dict(as_of=as_of, prior_year_minor=prior_year_minor, current_year_minor=current_year_minor,
                   evidence_ref=evidence_ref, reason=reason)
    reconcile = annual_control_minor is not None or acquisition_sha256 is not None
    if reconcile:
        if type(annual_control_minor) is not int or annual_control_minor <= current_year_minor or not acquisition_sha256:
            raise ValueError("A positive annual remainder and acquisition workbook digest are required")
        opening.update(annual_control_minor=annual_control_minor, acquisition_sha256=acquisition_sha256)
    with db.transaction():
        asset = db.connection.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
        if asset is None or asset["currency"] != "EUR" or asset["depreciation_method"] != (IMPORTED_METHOD if reconcile else "linear"):
            raise ValueError("Continuation requires an existing linear EUR asset")
        if not asset["placed_in_service_on"] or asset["placed_in_service_on"] > as_of:
            raise ValueError("Opening balance must follow the in-service date")
        if not asset["aeat_asset_type"] or not asset["amortizable_base_minor"] or not asset["annual_rate_basis_points"] or asset["business_use_ratio"] is None:
            raise ValueError("Review the asset category, basis and annual rate before continuation")
        if db.connection.execute("SELECT 1 FROM asset_disposals WHERE asset_id=?", (asset_id,)).fetchone():
            raise ValueError("A disposed asset cannot start a continuation plan")
        existing = db.connection.execute("SELECT * FROM asset_depreciation_plans WHERE asset_id=?", (asset_id,)).fetchone()
        if existing:
            if json.loads(existing["parameters_json"]).get("opening") == opening:
                return dict(existing)
            raise ValueError("An existing depreciation plan cannot be replaced by an opening balance")
        later = db.connection.execute("""SELECT ae.*,p.period_key,p.status FROM amortization_entries ae JOIN periods p USING(period_id)
            WHERE ae.asset_id=? AND ae.entry_kind<>'annual_evidence' AND p.ends_on>?""", (asset_id, as_of)).fetchall()
        if later and not reconcile:
            raise ValueError("Existing depreciation after the opening date requires reconciliation; no rows were replaced")
        values = dict(basis_minor=asset["amortizable_base_minor"], business_use_ratio=asset["business_use_ratio"],
            annual_rate_basis_points=asset["annual_rate_basis_points"], placed_in_service_on=asset["placed_in_service_on"],
            method="linear", aeat_asset_type=asset["aeat_asset_type"], opening=opening,
            opening_accumulated_minor=prior_year_minor+current_year_minor,
            recognition_starts_on=(day+timedelta(days=1)).isoformat())
        version = CALCULATION_VERSION
        if reconcile:
            values["reconciliation"] = reviewed_projection(db, asset, opening, later)
            version = RECONCILED_VERSION
        rows = continuation_schedule(values)
        db.connection.execute("INSERT INTO asset_depreciation_plans VALUES(?,?,?,?,?)",
                              (asset_id,"linear",version,json.dumps(values),digest(values)))
        for row in rows:
            entry = db.add_amortization_entry(asset_id=asset_id,period_key=row["period_key"],amount_minor=row["amount_minor"],
                source_hash=digest({"parameters":values,"row":row,"version":version}),include_in_books=False)
            db.connection.execute("UPDATE amortization_entries SET recognition_on=? WHERE amortization_entry_id=?",
                                  (row["recognition_on"],entry["amortization_entry_id"]))
        return dict(db.connection.execute("SELECT * FROM asset_depreciation_plans WHERE asset_id=?", (asset_id,)).fetchone())


def record_disposal(db: LedgerDB, *, asset_id: str, disposed_on: str, last_depreciable_on: str,
                    reason: str, evidence_ref: str) -> dict[str, Any]:
    day = date.fromisoformat(disposed_on)
    last = date.fromisoformat(last_depreciable_on)
    if disposed_on != day.isoformat() or last_depreciable_on != last.isoformat() or last > day or day > date.today():
        raise ValueError("Disposal and last-use dates must be valid, ordered and not future dated")
    if not reason.strip() or not evidence_ref.strip():
        raise ValueError("Disposal reason and evidence are required")
    values = dict(asset_id=asset_id,disposed_on=disposed_on,last_depreciable_on=last_depreciable_on,
                  reason=reason,evidence_ref=evidence_ref)
    with db.transaction():
        asset = db.connection.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
        if asset is None or not asset["placed_in_service_on"] or last_depreciable_on < asset["placed_in_service_on"]:
            raise ValueError("Disposal requires an asset already placed in service")
        existing = db.connection.execute("SELECT * FROM asset_disposals WHERE asset_id=?", (asset_id,)).fetchone()
        if existing:
            if dict(existing) == values:
                return values
            raise ValueError("Recorded disposal is immutable")
        overlap = db.connection.execute("""SELECT 1 FROM amortization_entries ae
            JOIN periods p USING(period_id) WHERE ae.asset_id=? AND ae.include_in_books=1
            AND ae.entry_kind<>'annual_evidence' AND COALESCE(ae.recognition_on,p.ends_on)>? LIMIT 1""",
            (asset_id,last_depreciable_on)).fetchone()
        if overlap:
            raise ValueError("Depreciation already recognized after disposal requires an explicit historical correction")
        db.connection.execute("""INSERT INTO asset_disposals VALUES
            (:asset_id,:disposed_on,:last_depreciable_on,:reason,:evidence_ref)""", values)
    return values
