from datetime import date

import pytest

from autonomo_taxes.incoming_invoice import expense_issue_date, match_recipient


PROFILE = {
    "tax_id": "X0000000A",
    "full_name": "Example Taxpayer",
    "invoice_billing_address": "Calle Example 7 28080 Example City",
}


@pytest.mark.parametrize(("buyer", "result"), [
    ("Example Taxpayer\nNIF: ES X0000000A", "tax_id"),
    ("Example Taxpayer\nNIF/CIF: X0000000A", "tax_id"),
    ("Example Taxpayer\nNIF/NIE: ES X0000000A", "tax_id"),
    ("Example Taxpayer\nDNI: X0000000A", "tax_id"),
    ("Example Taxpayer\nCalle Example 7\n28080 Example City\nSpain", "name_address"),
    ("Example Taxpayer\nCalle Example 7\n28080 Example City, Spain", "name_address"),
    ("Example Taxpayer\nNIF: X0000000A\nCalle Otra 12\n28001 Madrid, España", "tax_id"),
    ("Example Taxpayer\nNIF: X0000000A\nCalle Otra 12\n28001 Madrid", "address_conflict"),
    ("Example Taxpayer\nNIF: X0000000A\nCountry: Kazakhstan", "address_conflict"),
    ("Example Taxpayer\nNIF: X0000000A\nKazakhstan\nSpain", "address_conflict"),
    ("Example Taxpayer\nNIF: X0000000A\nKazakhstan, Spain", "address_conflict"),
    ("Example Taxpayer\nNIF: X0000000A\n28001 Fake City, Kazakhstan", "address_conflict"),
    ("Example Taxpayer\nForeign City\nKazakhstan", "address_conflict"),
    ("Example Taxpayer\nVAT ID: SYNTH-OTHER-BUYER\nCalle Example 7\n28080 Example City\nSpain", "tax_id_conflict"),
    ("Another Person\nNIF: X0000000A", "name_conflict"),
    ("Example Taxpayer\nSpain", "missing"),
])
def test_match_buyer_in_its_own_block(buyer, result):
    text = f"Supplier Example\nNIF: X0000000A\nBill to\n{buyer}\nDescription\nSynthetic Product"
    assert match_recipient(text, PROFILE)[0] == result


def test_supplier_nif_does_not_identify_buyer():
    assert match_recipient("Supplier Example\nNIF: X0000000A", PROFILE)[0] == "missing"


def test_invoice_date_ignores_payment_and_service_dates():
    text = "Date paid October 11, 2026\nDate of issue September 10, 2026\nDate due October 1, 2026"
    assert expense_issue_date(text) == date(2026, 9, 10)
    assert expense_issue_date("Date due October 1, 2026") is None


def test_conflicting_issue_dates_are_not_inferred():
    with pytest.raises(ValueError, match="conflicting issue dates"):
        expense_issue_date("Date of issue: 2026-09-10\nInvoice date: 2026-10-11")
