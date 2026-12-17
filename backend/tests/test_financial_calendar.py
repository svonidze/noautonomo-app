from datetime import date
import json

import pytest

from autonomo_taxes import government_cases
from autonomo_taxes.ledger_db import LedgerDB
from autonomo_taxes.services.application import AccountingService, RuntimeConfig
from autonomo_taxes.services.calendar import _local_day
from autonomo_taxes.tax_calendar import entry_as_record, load_tax_calendar
from autonomo_test_support.paths import REPO_ROOT

REFERENCE = REPO_ROOT / "reference/tax-calendars/2027.json"


@pytest.fixture
def ledger(tmp_path):
    path = tmp_path / "calendar.sqlite"
    with LedgerDB.initialize(path) as db:
        yield db, AccountingService(RuntimeConfig(tmp_path, path, None, None, tmp_path))


def test_calendar_reference_is_complete_on_empty_ledger_and_survives_import(ledger):
    db, service = ledger
    data = service.calendar("2027-01-01", "2028-01-01", as_of=date(2026, 12, 31))
    assert not db.list_periods()
    assert not data["attention"] and not data["missing_years"]
    schedule = {(e["form"], e["period"], e["kind"]): e["date"] for e in data["events"] if e.get("form")}
    assert len([e for e in data["events"] if e["kind"] == "deadline"]) == 33
    for form in ("130", "303"):
        assert schedule[form, "2026-Q4", "cutoff"] == "2027-01-27"
        assert schedule[form, "2026-Q4", "deadline"] == "2027-02-01"
    assert schedule["111", "2026-Q4", "deadline"] == "2027-01-20"
    assert schedule["347", "2026", "deadline"] == "2027-03-01"
    assert schedule["721", "2026", "deadline"] == "2027-03-31"
    assert schedule["100", "2026", "opens"] == "2027-04-06"
    assert schedule["714", "2026", "cutoff"] == "2027-06-25"
    assert schedule["714", "2026", "deadline"] == "2027-06-30"
    for q, month in enumerate(("04", "07", "10"), 1):
        assert schedule["303", f"2027-Q{q}", "cutoff"] == f"2027-{month}-15"
        assert schedule["349", f"2027-Q{q}", "deadline"] == f"2027-{month}-20"
        assert ("349", f"2027-Q{q}", "cutoff") not in schedule
    assert all(e["source"].startswith("https://sede.agenciatributaria.gob.es/") for e in data["events"])
    db.import_tax_calendar(entry_as_record(row) for row in load_tax_calendar(REFERENCE).entries)
    imported = service.calendar("2027-01-01", "2028-01-01")
    assert [e["id"] for e in imported["events"]] == [e["id"] for e in data["events"]]
    assert service.calendar("2028-01-01", "2028-02-01")["missing_years"] == [2028]


def test_cash_is_dated_by_payment_not_issue_or_posting(ledger):
    db, service = ledger
    for index, (kind, amount, match, currency) in enumerate(
        [
            ("income", 40000, "exact", "EUR"),
            ("expense", -3500, "manual", "EUR"),
            ("expense", -1100, "ambiguous", "EUR"),
            ("income", 9100, "exact", "USD"),
        ]
    ):
        doc = db.upsert_document(
            document_type=kind + "_invoice",
            issued_on="2026-12-30",
            document_number=f"TEST-{index}",
            total_minor=abs(amount),
            currency=currency,
        )
        txn = db.add_transaction(
            period_key="2026-Q4",
            entry_type=kind,
            transaction_date="2026-12-31",
            booking_date="2026-12-31",
            description=f"Synthetic {index}",
            amount_minor=abs(amount),
            currency=currency,
            direction="credit" if kind == "income" else "debit",
            lifecycle_status="posted",
            document_id=doc["document_id"],
        )
        db.add_payment(
            transaction_id=txn["transaction_id"],
            match_status=match,
            paid_on="2027-01-02",
            currency=currency,
            amount_minor=amount,
            source_hash=f"example-{index}",
        )
    data = service.calendar("2027-01-02", "2027-01-03", as_of=date(2027, 2, 1))
    assert data["totals"] == dict(
        in_minor=40000, out_minor=3500, net_minor=36500, missing_fx=1, due_minor=0, unknown_due=0
    )
    docs = service.calendar("2026-12-01", "2027-01-01", as_of=date(2027, 2, 1))
    assert docs["totals"]["in_minor"] == docs["totals"]["out_minor"] == 0
    assert len([e for e in docs["events"] if e["status"] == "unknownDate"]) == 1


@pytest.mark.parametrize(
    "paid,status,balance",
    [(0, "pending", 40000), (20000, "partial", 20000), (40000, "done", 0), (50000, "overpaid", 0)],
)
def test_receipt_and_payment_are_independent(ledger, paid, status, balance):
    db, service = ledger
    ob = db.add_obligation(
        period_key="2026-Q4", obligation_code="130", filing_status="filed", determination="due"
    )
    db.create_filing_snapshot(
        "2026-Q4",
        filed_on="2027-01-15",
        status="baseline",
        form_code="130",
        submission_reference="TEST-RECEIPT",
        source_reference="test.pdf",
        payload={"filed_values": {"19": "400.00"}},
    )
    if paid:
        db.add_payment(
            paid_on="2027-01-22",
            amount_minor=paid,
            currency="EUR",
            source_hash="sample-paid",
            obligation_id=ob["obligation_id"],
            match_status="manual",
            source_system="test",
            external_id="test-payment",
            source_row_json=json.dumps({"evidence_sha256": "a" * 64, "evidence_locator": "sample.pdf"}),
        )
    data = service.calendar("2027-01-01", "2027-02-02", as_of=date(2028, 2, 8))
    assert data["totals"]["out_minor"] == paid
    assert data["totals"]["due_minor"] == balance
    actions = {e["kind"]: e for e in data["events"] if e.get("form") == "130"}
    assert actions["filed"]["date"] == "2027-01-15"
    assert actions["deadline"]["status"] == "done"
    assert actions["pay"]["status"] == status
    other = service.calendar("2028-02-01", "2028-03-01", as_of=date(2028, 2, 8))
    assert bool(other["attention"]) == (paid != 40000)


def test_filed_form_without_settlement_summary_leaves_no_open_balance(ledger):
    db, service = ledger
    db.add_obligation(period_key="2026-Q4", obligation_code="111", filing_status="filed", determination="due")
    db.create_filing_snapshot(
        "2026-Q4", filed_on="2027-01-15", status="baseline", form_code="111",
        submission_reference="TEST-RECEIPT-111", source_reference="test.pdf", payload={"filed_values": {}},
    )
    data = service.calendar("2027-01-01", "2027-02-02", as_of=date(2028, 2, 8))
    actions = {e["kind"]: e for e in data["events"] if e.get("form") == "111"}
    assert actions["deadline"]["status"] == "done"
    assert actions["pay"]["status"] == "verify" and actions["pay"]["flow"] is None
    assert not data["totals"]["unknown_due"]
    assert not [e for e in data["attention"] if e.get("form") == "111"]


def test_quarterly_exemptions_and_unconfirmed_payments(ledger):
    db, service = ledger
    db.add_obligation(
        period_key="2026-Q4", obligation_code="130", filing_status="waived", determination="not_due"
    )
    ob = db.add_obligation(
        period_key="2026-Q4",
        obligation_code="303",
        filing_status="filed",
        determination="due",
        filed_at="2027-01-20",
    )
    db.add_payment(
        paid_on="2027-01-22",
        amount_minor=1200,
        currency="EUR",
        source_hash="test",
        obligation_id=ob["obligation_id"],
        match_status="manual",
    )
    data = service.calendar("2027-01-01", "2027-02-02", as_of=date(2027, 2, 8))
    assert all(e.get("form") != "130" for e in data["events"])
    assert data["totals"]["out_minor"] == 0
    assert data["totals"]["unknown_due"] == 1
    assert {"taxPaid", "filed", "pay"} <= {e["kind"] for e in data["attention"]}


def test_government_deadline_and_reta_have_no_implied_cash(ledger):
    db, service = ledger
    profile = db.upsert_taxpayer_profile(
        tax_id="X0000000A", full_name="Example Taxpayer", source_hash="profile-source"
    )
    db.upsert_business_activity(
        taxpayer_profile_id=profile["taxpayer_profile_id"],
        activity_key="sample",
        aeat_activity_code="A",
        aeat_activity_type="05",
        iae_section="2",
        iae_group_epigraph="763",
        description="Software",
        starts_on="2027-01-01",
        ends_on="2027-01-31",
        source_reference="Test activity",
    )
    case = government_cases.create_case(
        db,
        dict(
            authority_code="TGSS",
            title="Test",
            subject="Test",
            primary_reference="TEST-CASE",
            opened_at="2027-01-01T10:00:00Z",
            evidence_reference="Test PDF",
        ),
        actor="test",
    )
    government_cases.save_action(
        db,
        case["case_id"],
        dict(
            kind="pay",
            description="Test payment",
            due_on="2027-01-27",
            deadline_source="Test PDF",
            confirmed=True,
            expected_row_version=case["row_version"],
        ),
        actor="test",
    )
    data = service.calendar("2027-01-01", "2027-03-01", as_of=date(2027, 1, 1))
    assert [(e["kind"], e["date"]) for e in data["upcoming"] if e["category"] == "reta"] == [
        ("funds", "2027-01-28"),
        ("reta", "2027-01-29"),
    ]
    assert data["totals"]["unknown_due"] == 2
    assert data["totals"]["out_minor"] == 0


def test_calendar_dates_and_boundaries(ledger):
    _, service = ledger
    assert _local_day("2027-03-28T22:30:00Z") == "2027-03-29"
    assert _local_day("2027-10-31T22:30:00Z") == "2027-10-31"
    for first, last in [("bad", "2027-01-01"), ("2027-01-01", "2027-01-01"), ("2027-01-01", "2050-01-01")]:
        with pytest.raises(ValueError):
            service.calendar(first, last)


def test_zero_and_future_debit_do_not_clear_a_current_balance(ledger):
    db, service = ledger
    for code, values in [("130", {"19": "100.00"}), ("303", {"71": "0.00"})]:
        ob = db.add_obligation(
            period_key="2026-Q4", obligation_code=code, filing_status="filed", determination="due"
        )
        db.create_filing_snapshot(
            "2026-Q4",
            filed_on="2027-01-15",
            status="baseline",
            form_code=code,
            submission_reference="TEST-" + code,
            source_reference="test.pdf",
            payload={"filed_values": values, "value_extraction_schema": "modelo303_v4"},
        )
        if code == "130":
            db.add_payment(
                paid_on="2027-02-01",
                amount_minor=10000,
                currency="EUR",
                source_hash="future",
                obligation_id=ob["obligation_id"],
                match_status="manual",
                source_system="test",
                external_id="test-payment",
                source_row_json=json.dumps({"evidence_sha256": "a" * 64, "evidence_locator": "sample.pdf"}),
            )
    data = service.calendar("2027-01-01", "2027-02-02", as_of=date(2027, 1, 25))
    assert data["totals"]["due_minor"] == 10000
    assert data["totals"]["out_minor"] == 0
    assert any(e["form"] == "303" and e["status"] == "zero" for e in data["events"])
