"""Private, read-only cash and deadlines calendar. All ranges are half open."""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

from ..aeat_documents import unified_aeat_documents
from ..ledger_db import LedgerDB
from ..periodic_actions import _last_business_day, _previous_business_day, RETA_CONTRIBUTION_FUNDS_CHECK
from ..tax_calendar import entry_as_record, load_tax_calendar
from ..tax_payments import tax_settlement_payment_summary
from ..tax_result_view import build_tax_summary, form_results

MADRID = ZoneInfo("Europe/Madrid")
PAYING_FORMS = {"100", "714", "111", "115", "216", "130", "303"}
REGIME_SOURCE = "https://sede.agenciatributaria.gob.es/Sede/ayuda/calendario-contribuyente/calendario-contribuyente-2027/novedades-ano.html"


def _local_day(value):
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (stamp.astimezone(MADRID) if stamp.tzinfo else stamp).date().isoformat()


@cache
def _references():
    package = Path(__file__).resolve().parents[1]
    root = package / "tax_calendars"
    if not root.is_dir():
        project = package.parents[2]
        if not (project / "backend/pyproject.toml").is_file():
            return ()
        root = project / "reference/tax-calendars"
    return tuple(
        entry_as_record(entry)
        for path in sorted(root.glob("*.json"))
        for entry in load_tax_calendar(path).entries
    )


def _event(key, day, kind, category, status, *, amount=None, flow=None, **details):
    return dict(
        id=key,
        date=day,
        kind=kind,
        category=category,
        status=status,
        amount_minor=amount,
        flow=flow,
        **details,
    )


def _movements(connection, start, end, today):
    # A payment can fall outside both the invoice quarter and the selected range.
    # Reconcile the complete history before slicing by the date of each event.
    paid = defaultdict(list)
    for row in connection.execute(
        """
        SELECT pay.payment_id,pay.transaction_id,pay.obligation_id,pay.paid_on,pay.match_status,
               pay.amount_minor,pay.amount_eur_minor,pay.currency,pay.counterparty_name,
               pay.source_system,pay.external_id,
               CASE WHEN pay.obligation_id IS NOT NULL THEN pay.source_row_json END AS source_row_json,
               t.entry_type,t.direction,t.description,t.document_id,d.document_number,
               t.lifecycle_status, c.display_name, o.obligation_code, p.period_key,
               EXISTS (SELECT 1 FROM tax_treatments tt WHERE tt.transaction_id=t.transaction_id
                       AND tt.aeat_expense_concept='G45') AS social
        FROM payments pay
        LEFT JOIN transactions t ON t.transaction_id=pay.transaction_id
        LEFT JOIN documents d ON d.document_id=t.document_id
        LEFT JOIN counterparties c ON c.counterparty_id=t.counterparty_id
        LEFT JOIN obligations o ON o.obligation_id=pay.obligation_id
        LEFT JOIN periods p ON p.period_id=COALESCE(o.period_id,t.period_id)
        WHERE pay.obligation_id IS NOT NULL OR (
            pay.transaction_id IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM amortization_entries a WHERE a.recognition_transaction_id=t.transaction_id)
            AND NOT EXISTS (SELECT 1 FROM tax_treatments tt WHERE tt.transaction_id=t.transaction_id
                            AND tt.tax_code='historical_g03')
            AND ((pay.paid_on>=? AND pay.paid_on<?) OR (d.issued_on>=? AND d.issued_on<?)
                OR EXISTS (SELECT 1 FROM outgoing_invoice_drafts i WHERE i.transaction_id=t.transaction_id AND i.lifecycle_status='issued'))
        )
    """,
        (start, end, start, end),
    ):
        day = row["paid_on"]
        if row["obligation_id"]:
            confirmed = tax_settlement_payment_summary(row)["evidence_ready"] and day <= today
            yield _event(
                row["payment_id"],
                day,
                "taxPaid",
                "tax",
                "done" if confirmed else "verify",
                amount=row["amount_minor"],
                currency=row["currency"],
                flow="out" if confirmed else None,
                attention=not confirmed,
                form=row["obligation_code"],
                period=row["period_key"],
            )
            continue
        if not (row["entry_type"] or "").startswith(("income", "expense")) or row["lifecycle_status"] in {
            "void",
            "duplicate",
            "rejected",
        }:
            continue
        confirmed = row["match_status"] in {"exact", "manual"} and day <= today
        if confirmed:
            paid[row["transaction_id"]].append(row)
        if not confirmed or not start <= day < end:
            continue
        income = row["direction"] == "credit"
        currency = row["currency"]
        amount = abs(row["amount_minor"])
        eur = amount if currency == "EUR" else row["amount_eur_minor"]
        yield _event(
            row["payment_id"],
            day,
            "received" if income else "spent",
            "reta" if row["social"] else "income" if income else "expense",
            "done",
            amount=amount,
            currency=currency,
            eur_minor=abs(eur) if eur is not None else None,
            flow="in" if income else "out",
            title=row["display_name"] or row["counterparty_name"] or row["description"],
            transaction=row["transaction_id"],
            document=row["document_id"],
            number=row["document_number"],
            entry=row["entry_type"],
            period=row["period_key"],
        )

    for row in connection.execute(
        """
        SELECT t.transaction_id,t.entry_type,t.description,t.document_id,p.period_key,
               d.issued_on,d.document_number,d.total_minor,d.currency,c.display_name,
               i.payment_due_on,i.total_minor AS expected,i.currency AS expected_currency
        FROM transactions t JOIN periods p USING(period_id)
        LEFT JOIN documents d ON d.document_id=t.document_id
        LEFT JOIN counterparties c ON c.counterparty_id=t.counterparty_id
        LEFT JOIN outgoing_invoice_drafts i ON i.transaction_id=t.transaction_id AND i.lifecycle_status='issued'
        WHERE t.lifecycle_status NOT IN ('duplicate','rejected','void')
          AND (t.entry_type='income' OR t.entry_type='expense')
          AND (d.document_id IS NULL OR d.lifecycle_status NOT IN ('duplicate','rejected','void'))
          AND ((d.issued_on>=? AND d.issued_on<?) OR i.payment_due_on IS NOT NULL)
          AND NOT EXISTS (SELECT 1 FROM amortization_entries a WHERE a.recognition_transaction_id=t.transaction_id)
          AND NOT EXISTS (SELECT 1 FROM tax_treatments tt WHERE tt.transaction_id=t.transaction_id
                          AND tt.tax_code='historical_g03')
    """,
        (start, end),
    ):
        txn = row["transaction_id"]
        matches = paid[txn]
        info = dict(
            transaction=txn,
            document=row["document_id"],
            entry=row["entry_type"],
            title=row["display_name"] or row["description"],
            number=row["document_number"],
            period=row["period_key"],
        )
        if row["issued_on"]:
            yield _event(
                "doc:" + txn,
                row["issued_on"],
                "issued" if row["entry_type"] == "income" else "bill",
                "documents",
                "document" if matches else "unknownDate",
                amount=row["total_minor"],
                currency=row["currency"],
                **info,
            )
        if row["payment_due_on"]:
            currency = row["expected_currency"]
            remaining = row["expected"] - sum(
                abs(p["amount_minor"]) for p in matches if p["currency"] == currency
            )
            if remaining > 0:
                day = row["payment_due_on"]
                status = (
                    "verify"
                    if any(p["currency"] != currency for p in matches)
                    else "partial"
                    if matches
                    else "pending"
                )
                yield _event(
                    "expected:" + txn,
                    day,
                    "expected",
                    "expected",
                    status,
                    amount=None if status == "verify" else remaining,
                    currency=currency,
                    attention=day < today,
                    **info,
                )


def tax_schedules(db):
    references = _references()
    schedules = {(r["period_key"], r["form_code"]): r for r in references}
    for row in db.list_tax_calendar_entries():
        key = row["period_key"], row["form_code"]
        existing = schedules.get(key)
        if not existing or (
            row["deadline_status"] == "confirmed"
            and row["source_checked_on"] >= existing["source_checked_on"]
        ):
            schedules[key] = row
    return schedules


def _tax_events(db, today, load_cache):
    schedules = tax_schedules(db)
    obligations = {(o["period_key"], o["obligation_code"]): o for o in db.list_obligations()}
    periods = {p["period_key"]: p for p in db.list_periods()}
    receipts = set()
    valid_snapshots = {
        r[0]
        for r in db.connection.execute(
            "SELECT filing_snapshot_id FROM filing_snapshots WHERE status IN ('baseline','submitted','filed','final')"
        )
    }
    seen = set()
    for item in sorted(
        unified_aeat_documents(db.connection), key=lambda r: r["record_source"] != "filing_snapshot"
    ):
        if item["document_kind"] != "submission_receipt":
            continue
        if item["record_source"] == "filing_snapshot" and item["record_id"] not in valid_snapshots:
            continue
        identity = item["submission_reference"] or item["justificante_number"] or item["record_id"]
        day = _local_day(item["occurred_at"])
        if identity in seen or not day or day > today:
            continue
        seen.add(identity)
        form = str(item["form_code"] or "").lower().removeprefix("modelo").strip()
        key = item["period_key"], form
        receipts.add(key)
        yield _event(
            "receipt:" + item["record_id"],
            day,
            "filed",
            "tax",
            "done",
            period=key[0],
            form=form,
            content=item["content_url"] if item["source_available"] else None,
            case=item["aeat_case_id"],
        )

    summaries = {}
    for period, code in sorted(schedules.keys() | obligations.keys()):
        key = period, code
        schedule = schedules.get(key, {})
        ob = obligations.get(key, {})
        prefix = f"{period}:{code}:"
        info = dict(period=period, form=code, recorded=period in periods)
        filed = ob.get("filing_status") == "filed"
        if filed and key not in receipts:
            yield _event(
                prefix + "filed",
                _local_day(ob.get("filed_at")),
                "filed",
                "tax",
                "verify",
                attention=True,
                **info,
            )
        if ob.get("determination") == "not_due" or ob.get("filing_status") == "waived":
            continue
        due = ob.get("determination") == "due"
        info["applicability"] = "due" if due else "unknown"
        official = schedule.get("statutory_due_on")
        deadline = ob.get("due_on") or official
        conflict = bool(official and deadline != official)
        confirmed = not conflict and bool(ob.get("due_on") or schedule.get("deadline_status") == "confirmed")
        if not deadline and not due:
            continue
        source = schedule.get("source_url", "")
        if source.startswith("https://sede.agenciatributaria.gob.es/"):
            info.update(source=source, checked=schedule["source_checked_on"])
        if conflict:
            info["official"] = official
        complete = filed and key in receipts
        status = "done" if complete else "pending" if due and confirmed and not filed else "verify"
        for field, kind in (("filing_opens_on", "opens"), ("direct_debit_cutoff_on", "cutoff")):
            if schedule.get(field):
                yield _event(
                    prefix + kind,
                    schedule[field],
                    kind,
                    "tax",
                    "verify" if not confirmed or not due else "info",
                    **info,
                )
        overdue = bool(confirmed and deadline and deadline < today)
        yield _event(
            prefix + "due",
            deadline,
            "deadline",
            "tax",
            status,
            attention=due and not complete and (overdue or not confirmed),
            **info,
        )
        if not due or code not in PAYING_FORMS:
            continue
        if period not in summaries and code in {"130", "303"}:
            rows = db.list_obligations_with_deadlines(period_key=period)
            cached = load_cache(period)
            forms = form_results(db.connection, period_key=period, obligations=rows, cached=cached)
            _, summary = build_tax_summary(
                db.connection,
                period=periods[period],
                obligations=rows,
                tax_forms=forms,
                cached=cached,
                as_of=date.fromisoformat(today),
                payment_through=date.fromisoformat(today),
            )
            summaries[period] = summary["forms"]
        if code not in {"130", "303"} and complete:
            # No settlement summary exists for these forms: a filed return is a check, not a debt.
            yield _event(prefix + "pay", deadline, "pay", "tax", "verify", **info)
            continue
        tax = summaries.get(period, {}).get(code, {})
        outstanding = tax.get("outstanding_minor")
        state = tax.get("settlement_status")
        final = tax.get("calculation_source") == "filed" and complete
        settled = final and state in {"paid", "no_payment_required", "overpaid"}
        status = (
            {"paid": "done", "no_payment_required": "zero", "overpaid": "overpaid"}.get(state)
            if settled
            else None
        )
        if not status:
            status = "partial" if state == "partially_paid" else "pending" if confirmed else "verify"
        if not final and outstanding == 0:
            outstanding = None
        yield _event(
            prefix + "pay",
            deadline,
            "pay",
            "tax",
            status,
            amount=outstanding,
            flow="due" if not settled else None,
            estimate=not final and outstanding is not None,
            overpaid=tax.get("overpaid_minor") if final else None,
            attention=bool(
                (not settled and (overdue or not confirmed))
                or tax.get("unconfirmed_payment_count")
                or status == "overpaid"
            ),
            **info,
        )
    yield _event(
        "regime:2027", "2027-03-01", "regime", "tax", "verify", source=REGIME_SOURCE, checked="2026-12-17"
    )


def _government(connection, today):
    for row in connection.execute("""
        SELECT e.event_id, e.case_id, e.occurred_at, c.title
        FROM government_case_events e JOIN aeat_cases c ON c.aeat_case_id=e.case_id
        WHERE (e.kind='notification' OR (e.kind='correspondence' AND json_extract(e.payload_json,'$.direction')='incoming'))
          AND NOT EXISTS (SELECT 1 FROM government_case_events r WHERE r.supersedes_event_id=e.event_id)
    """):
        yield _event(
            row["event_id"],
            _local_day(row["occurred_at"]),
            "notice",
            "cases",
            "done",
            case=row["case_id"],
            title=row["title"],
        )
    for row in connection.execute("""
        SELECT a.*, c.title FROM government_actions a JOIN aeat_cases c ON c.aeat_case_id=a.case_id
        WHERE a.status <> 'cancelled'
    """):
        day = row["due_on"]
        done = row["status"] == "completed"
        status = "done" if done else "pending" if row["confirmed"] else "verify"
        yield _event(
            row["action_id"],
            day,
            row["kind"],
            "cases",
            status,
            title=row["title"],
            description=row["description"],
            case=row["case_id"],
            flow="due" if row["kind"] == "pay" and not done and row["confirmed"] else None,
            attention=not done and (not row["confirmed"] or not day or day < today),
        )
    for row in connection.execute("""
        SELECT d.aeat_document_id, d.aeat_case_id, d.document_id, g.received_at, c.title
        FROM government_document_context g JOIN aeat_documents d USING(aeat_document_id)
        JOIN aeat_cases c USING(aeat_case_id) WHERE g.received_at IS NOT NULL
    """):
        yield _event(
            row["aeat_document_id"],
            _local_day(row["received_at"]),
            "notice",
            "cases",
            "done",
            case=row["aeat_case_id"],
            document=row["document_id"],
            title=row["title"],
        )


def _reta(db, ranges):
    activities = db.list_business_activities()
    if not activities:
        return
    months = set()
    for start, end in ranges:
        month = start.replace(day=1)
        while month < end:
            months.add(month)
            month = (month + timedelta(days=32)).replace(day=1)
    for month in months:
        debit = _last_business_day(month.year, month.month)
        following = (month + timedelta(days=32)).replace(day=1)
        if not any(
            a["starts_on"] < following.isoformat() and (not a["ends_on"] or a["ends_on"] >= month.isoformat())
            for a in activities
        ):
            continue
        for kind, day in (("funds", _previous_business_day(debit)), ("reta", debit)):
            yield _event(
                f"{kind}:{month}",
                day.isoformat(),
                kind,
                "reta",
                "estimate",
                flow="due" if kind == "reta" else None,
                source=RETA_CONTRIBUTION_FUNDS_CHECK.source_url,
            )


def _totals(events):
    totals = dict(in_minor=0, out_minor=0, due_minor=0, unknown_due=0, missing_fx=0)
    for event in events:
        flow = event["flow"]
        if not flow:
            continue
        amount = event.get("eur_minor", event["amount_minor"])
        if amount is None:
            totals["unknown_due" if flow == "due" else "missing_fx"] += 1
        else:
            totals[flow + "_minor"] += amount
    totals["net_minor"] = totals["in_minor"] - totals["out_minor"]
    return totals


class CalendarService:
    def calendar(self, start: str, end: str, *, as_of: date | None = None):
        first, until = date.fromisoformat(start), date.fromisoformat(end)
        if (
            first.year < 1900
            or until.year > 2101
            or first.isoformat() != start
            or until.isoformat() != end
            or not 0 < (until - first).days <= 3660
        ):
            raise ValueError("Expected a non-empty calendar range of at most ten years")
        now = as_of or datetime.now(MADRID).date()
        today = now.isoformat()
        horizon = now + timedelta(days=30)
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            db = LedgerDB(connection)
            events = [
                *_movements(connection, start, end, today),
                *_tax_events(db, today, self._load_cached_dashboard),
                *_government(connection, today),
                *[e for e in _reta(db, [(first, until), (now, horizon)]) if e["date"] >= today],
            ]
        events.sort(key=lambda e: (e["date"] or "", e["id"]))
        selected = [e for e in events if e["date"] and start <= e["date"] < end]
        upcoming = [
            e
            for e in events
            if e["date"]
            and today <= e["date"] < horizon.isoformat()
            and e["status"] not in {"done", "zero", "overpaid", "document", "unknownDate"}
            and e["category"] != "documents"
            and e["kind"] not in {"taxPaid", "filed"}
        ]
        years = {row["calendar_year"] for row in _references()}
        return dict(
            schema_version=1,
            today=today,
            events=selected,
            totals=_totals(selected),
            upcoming=upcoming,
            attention=[e for e in events if e.get("attention")],
            missing_years=sorted(set(range(first.year, (until - timedelta(days=1)).year + 1)) - years),
        )
