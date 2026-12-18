"""Display-only dates for income. No effect on recognition, payment or filing."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from .ledger_db import LedgerDB
from .tax_engine import TaxRow


def _day(value: object) -> str | None:
    if isinstance(value, str):
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    return None


def _workpaper(root: Path | None, filename: str):
    """Only read explicitly referenced local review files. Never follow links."""
    if not root or not filename or not filename.endswith(".json"):
        return None
    try:
        path = Path(filename)
        relative = path.relative_to(root)
        if len(relative.parts) < 2 or relative.parts[0] not in {"prepare", "maintenance"} or ".." in relative.parts:
            return None
        if path.resolve(strict=True) != root.resolve(strict=True) / relative or not path.is_file():
            return None
        limit = 2 * 1024 * 1024
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) <= limit:
            return json.loads(raw, parse_float=Decimal)
    except (OSError, RuntimeError, ValueError, InvalidOperation):
        pass
    return None


def _matrix_dates(data, anchor: str, row: TaxRow) -> tuple[str | None, str | None]:
    """Accept a unique transaction per scenario. All scenarios must agree."""
    if not anchor:
        return None, None
    if isinstance(data, list):
        tables = [data]
    elif isinstance(data, dict) and isinstance(data.get("cases"), list):
        tables = [case.get("matrix") if isinstance(case, dict) else None for case in data["cases"]]
    else:
        return None, None
    dates = set()
    for table in tables:
        if not isinstance(table, list):
            return None, None
        matches = [item for item in table if isinstance(item, dict)
                   and item.get("invoice") == anchor.removeprefix("matrix:")
                   and item.get("original_transaction_id") == row.transaction_id]
        if len(matches) != 1:
            return None, None
        item = matches[0]
        dates.add((_day(item.get("service_end")), _day(item.get("payment_on") or item.get("payment_date"))))
    return dates.pop() if len(dates) == 1 else (None, None)


def _service_end(data, anchor: str, row: TaxRow) -> str | None:
    # A reviewed accrual can predate the transaction. Require all identifying
    # fields before using its service date, never use it as payment evidence.
    if not isinstance(data, list) or not row.irpf_basis or not row.document_number or not row.issued_on:
        return None
    matches = [
        item for item in data if isinstance(item, dict)
        and item.get("invoice") == anchor
        and item.get("literal_source_identifier") == row.document_number
        and item.get("invoice_issue_date") == row.issued_on.isoformat()
        and item.get("irpf_recognition_date") == row.irpf_basis.date.isoformat()
        and str(item.get("irpf_revenue_eur")) in {str(row.irpf_basis.amount_eur), f"{row.irpf_basis.amount_eur:.2f}"}
    ]
    return _day(matches[0].get("service_end")) if len(matches) == 1 else None


def _receipt_date(data, event: dict) -> str | None:
    if not isinstance(data, dict) or data.get("full_settlement_confirmed") is not True:
        return None
    operation = data.get("bank_operation")
    if not isinstance(operation, dict) or operation.get("deleted") or operation.get("hold"):
        return None
    reference = operation.get("incomeBankID")
    if not reference or data.get("event_key") != event["event_key"] or event["event_key"] != f"receipt:{reference}":
        return None
    if operation.get("date") == event["recognized_on"]:
        return _day(operation["date"])
    return None


def income_dates(db: LedgerDB, rows: list[TaxRow], private_root: Path | None) -> dict[str, dict]:
    """Read linked dates in batches, including payments outside the selected year."""
    result = {}
    if not rows:
        return result

    @lru_cache(maxsize=8)
    def read(filename):
        return _workpaper(private_root, filename)

    receipts: dict[str, set[str]] = {}
    services: dict[str, str] = {}
    events: dict[str, list[dict]] = {}
    for start in range(0, len(rows), 400):
        batch = rows[start:start + 400]
        keys = [row.transaction_id for row in batch]
        placeholders = ",".join("?" for _ in keys)
        for tx, paid_on in db.connection.execute(
            f"""SELECT transaction_id, paid_on FROM payments
                WHERE transaction_id IN ({placeholders}) AND obligation_id IS NULL
                  AND match_status IN ('exact','manual') AND amount_minor > 0""", keys,
        ):
            if _day(paid_on):
                receipts.setdefault(tx, set()).add(paid_on)
        for tx, day in db.connection.execute(
            f"""SELECT transaction_id, service_on FROM outgoing_invoice_drafts
                WHERE transaction_id IN ({placeholders}) AND lifecycle_status='issued'""", keys,
        ):
            if _day(day):
                services[tx] = day
        if not private_root:
            continue
        for event in db.connection.execute(
            f"""SELECT attribution_id, event_key, recognized_on, evidence_ref
                FROM tax_attribution_fx_events WHERE attribution_id IN ({placeholders})""",
            [row.attribution_id for row in batch],
        ):
            events.setdefault(event["attribution_id"], []).append(dict(event))

    for row in rows:
        tx = row.transaction_id
        service = services.get(tx)
        dates = receipts.get(tx, set())
        if row.attribution_id and private_root:
            filename, _, anchor = row.attribution_evidence_ref.partition("#")
            service_end, payment = _matrix_dates(read(filename), anchor, row)
            service = service or service_end
            if not service and row.irpf_basis:
                source, _, key = row.irpf_basis.evidence_ref.partition("#")
                if key:
                    service = _service_end(read(source), key, row)
            if not dates:
                if payment:
                    dates.add(payment)
                for event in events.get(row.attribution_id, []):
                    if event["evidence_ref"] == filename:
                        confirmed = _receipt_date(read(filename), event)
                        if confirmed:
                            dates.add(confirmed)
        result[tx] = {
            "issued_on": row.issued_on.isoformat() if row.issued_on else None,
            "service_on": service,
            "payment_dates": sorted(dates),
        }
    return result
