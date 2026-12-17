"""Read-only explanation of register dates, IRPF recognition and Modelo 130."""
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from .income_dates import income_dates
from .ledger_db import LedgerDB, default_period_bounds
from .modelo130 import difficult_expenses
from .tax_engine import CalculationBlocked, project_tax_rows
from .tax_result_view import select_filed_form_snapshot, _money_to_minor, form_preview_from_cache
from .tax_row_loader import load_tax_rows
from .tax_rules import difficult_expense_rule_for_year


def _period(day: date) -> str:
    return f"{day.year}-Q{(day.month - 1) // 3 + 1}"


def quarter_irpf(db: LedgerDB, period: str, *, private_root: Path | None = None) -> dict[str, Any]:
    """Current reviewed books, independent of the existence of a filed snapshot."""
    start, end = map(date.fromisoformat, default_period_bounds(period))
    rows = load_tax_rows(
        db, start.year, allow_authoritative_history=True,
        include_approved_periods={period}, through=end,
    )
    selected = project_tax_rows(rows, "irpf", date(start.year, 1, 1), end)
    invoices = [
        row for row in rows
        if row.component == "transaction" and row.kind == "income" and row.include_modelo130
        and period in {_period(row.tax_date), _period(row.effective_date("irpf"))}
    ]
    dates = income_dates(db, invoices, private_root)
    entries = []
    for row in invoices:
        day = row.effective_date("irpf")
        if row.irpf_basis and row.irpf_basis.error:
            raise CalculationBlocked("Stale IRPF attribution")
        basis = row.irpf_basis or row
        entries.append({
            **dates[row.transaction_id],
            "transaction_id": row.transaction_id,
            "document_number": row.document_number,
            "counterparty": row.counterparty_name,
            "register_date": row.tax_date.isoformat(),
            "register_period": _period(row.tax_date),
            "register_minor": int(row.amount_eur * 100),
            "irpf_date": day.isoformat(),
            "attributed": row.irpf_basis is not None,
            "irpf_period": _period(day),
            "income_minor": int((basis.taxable_base_eur or basis.amount_eur) * 100),
        })

    fx = []
    income = expenses = prior_income = prior_expenses = Decimal(0)
    for row in selected:
        base = (row.taxable_base_eur or row.amount_eur) if row.kind == "income" else Decimal(0)
        cost = row.deductible_irpf_eur if row.kind != "income" else Decimal(0)
        if row.tax_date < start:
            prior_income += base
            prior_expenses += cost
            continue
        income += base
        expenses += cost
        if row.component in {"fx_gain", "fx_loss"}:
            fx.append({
                "document_number": row.document_number,
                "date": row.tax_date.isoformat(),
                "amount_minor": int((base - cost) * 100),
            })
    quarter = int(period[-1])
    activities = db.list_business_activities()
    rule = difficult_expense_rule_for_year(start.year, quarter=quarter, activities=activities)
    allowance = difficult_expenses(
        prior_income + income, prior_expenses + expenses, rate=rule.rate, cap=rule.annual_cap_eur,
    )
    prior_rule = difficult_expense_rule_for_year(
        start.year, quarter=max(1, quarter - 1), activities=activities,
    )
    prior_allowance = difficult_expenses(
        prior_income, prior_expenses, rate=prior_rule.rate, cap=prior_rule.annual_cap_eur,
    )
    return {
        "entries": entries,
        "fx": fx,
        "income_minor": int(income * 100),
        "expenses_minor": int(expenses * 100),
        "prior_income_minor": int(prior_income * 100),
        "prior_expenses_minor": int((prior_expenses + prior_allowance) * 100),
        "prior_allowance_minor": int(prior_allowance * 100),
        "ytd_expenses_minor": int((prior_expenses + expenses + allowance) * 100),
    }


def modelo130_breakdown(db: LedgerDB, period: str, summary: dict, form: dict, cached: dict) -> dict | None:
    """Use exactly the result selected by the headline, including historical filings."""
    if summary["calculation_source"] == "filed":
        source, values = "filed", form["values"]
    elif summary["estimated_payable_minor"] is not None:
        source, values = "preview", form_preview_from_cache(cached)["modelo130"]["values"]
    else:
        return None
    boxes = {k: _money_to_minor(values.get(k)) for k in ("01", "02", "03", "04", "05", "06", "19")}
    if any(boxes[k] is None for k in ("01", "02", "03", "04", "05", "19")):
        return None
    start = date.fromisoformat(default_period_bounds(period)[0])
    previous = None
    if start.month == 1:
        previous = {"01": 0, "02": 0}
    else:
        prior = _period(start - timedelta(days=1))
        if db.connection.execute(
            """SELECT 1 FROM obligations o JOIN periods p USING(period_id)
               WHERE p.period_key=? AND o.obligation_code='130' AND o.filing_status='filed'""",
            (prior,),
        ).fetchone():
            snapshot = select_filed_form_snapshot(db.connection, period_key=prior, form_code="130")
            if snapshot:
                amounts = {k: _money_to_minor(snapshot["values"].get(k)) for k in ("01", "02")}
                if None not in amounts.values():
                    previous = amounts
    rule = difficult_expense_rule_for_year(
        start.year, quarter=int(period[-1]), activities=db.list_business_activities(),
    )
    return {
        "source": source, "boxes_minor": boxes, "previous_boxes_minor": previous,
        "allowance_minor": _money_to_minor(values.get("difficult_expenses")) if source == "preview" else None,
        "allowance_percent": int(rule.rate * 100) if source == "preview" else None,
        "allowance_cap_minor": int(rule.annual_cap_eur * 100) if source == "preview" else None,
    }
