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
    ("Example Taxpayer\nVAT Reg. No.: ESX0000000A", "tax_id"),
    ("Taxpayer, Example\nNIF: X0000000A", "tax_id"),
    ("Taxpayer Example\nCalle Example 7\n28080 Example City\nSpain", "name_conflict"),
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
    assert match_recipient("Supplier Example\nNIF: X0000000A", PROFILE)[0] == "buyer_missing"


@pytest.mark.parametrize("label", ["Customer:", "Buyer", "Recipient:"])
def test_recognizes_alternate_recipient_labels(label):
    text = f"Supplier Example\n{label}\nExample Taxpayer\nNIF: ESX0000000A\nInvoice date: 2025-03-05"
    assert match_recipient(text, PROFILE)[0] == "tax_id"


@pytest.mark.parametrize(
    ("name", "inline_id", "country", "extra", "result"),
    [
        ("Taxpayer Example", ", NIE X0000000A", "Spain", "", "tax_id"),
        ("Example Taxpayer", "", "Spain", "", "name_address"),
        ("Another Buyer", ", NIE X0000000A", "Spain", "", "name_conflict"),
        ("Example Taxpayer", ", NIE SYNTH-OTHER-BUYER", "Spain", "", "tax_id_conflict"),
        ("Example Taxpayer", ", NIE X0000000A", "Spain", "NIF: SYNTH-OTHER-BUYER\n", "tax_id_conflict"),
        ("Example Taxpayer", ", NIE X0000000A", "Portugal", "", "address_conflict"),
    ],
)
def test_customer_block_with_buyer_fields_and_adjacent_invoice_dates(
    name, inline_id, country, extra, result,
):
    text = (
        "Synthetic Supplier\nNIF: X0000000A\nCustomer Misc\n"
        f"Name {name}{inline_id} Today Date 2025-03-05\n"
        "Address Calle Example 7 Due Date 2025-04-15\n"
        f"City Example City, {country} ZIP 28080 Period Start 2025-01-01\n"
        f"Phone +00 000 00 00 00 Perid End 2025-02-28\n{extra}"
        "Qty Description Unit Price TOTAL\nSynthetic Product\n"
        "Payment Wire Transfer\nName\n"
    )
    assert match_recipient(text, PROFILE)[0] == result


def test_inline_tax_id_in_supplier_block_does_not_identify_customer():
    text = (
        "Name Example Taxpayer, NIE X0000000A\n"
        "Customer ID: SYNTH-CUSTOMER\n"
        "Invoice Date: 2025-03-05\n"
        "Qty Description Unit Price TOTAL\n"
    )
    assert match_recipient(text, PROFILE)[0] == "buyer_missing"


@pytest.mark.parametrize(("name", "country", "tax_id", "result"), [
    ("Example Taxpayer", "Spain", "ESX0000000A", "tax_id"),
    ("Taxpayer Example", "Spain", "ESX0000000A", "tax_id"),
    ("Another Buyer", "Spain", "ESX0000000A", "name_conflict"),
    ("Example Taxpayer", "Spain", "ESY0000000B", "tax_id_conflict"),
    ("Example Taxpayer", "Portugal", "ESX0000000A", "buyer_missing"),
])
def test_postal_recipient_with_customer_vat_metadata(name, country, tax_id, result):
    text = (
        "Synthetic Supplier GmbH · Sample Street · Germany\n"
        f"{name}\nCalle Example 7\n28080 Example City\n{country}\n"
        "Tel.: 0000\nCustomer ID: SYNTH-CUSTOMER\n"
        f"VAT Reg. No.: {tax_id}\nInvoice no.: SYNTH-001\nInvoice date: 2025-03-05\n"
        "Total EUR 10.00\nVAT Reg. No.: DE-TEST-TAX-ID\n"
        f"Customer ID: SYNTH-CUSTOMER\nVAT Reg. No.: {tax_id}\nInvoice date: 2025-03-05\n"
    )
    assert match_recipient(text, PROFILE)[0] == result


def test_postal_fallback_does_not_use_supplier_vat_or_guess_between_addresses():
    header = "Synthetic Supplier GmbH\nExample Taxpayer\nCalle Example 7\n28080 Example City\nSpain\n"
    assert match_recipient(header + "Customer ID: SYNTH\nInvoice date: 2025-03-05\n"
                           "VAT Reg. No.: ESX0000000A", PROFILE)[0] == "buyer_missing"
    second_postal_block = "Another Buyer\nCalle Other 4\n28080 Example City\nSpain\n"
    assert match_recipient(header + second_postal_block + "Customer ID: SYNTH\n"
                           "VAT Reg. No.: ESX0000000A\nInvoice date: 2025-03-05", PROFILE)[0] == "buyer_missing"


def test_invoice_date_ignores_payment_and_service_dates():
    text = "Date paid October 11, 2026\nDate of issue September 10, 2026\nDate due October 1, 2026"
    assert expense_issue_date(text) == date(2026, 9, 10)
    assert expense_issue_date("Date due October 1, 2026") is None


def test_conflicting_issue_dates_are_not_inferred():
    with pytest.raises(ValueError, match="conflicting issue dates"):
        expense_issue_date("Date of issue: 2026-09-10\nInvoice date: 2026-10-11")
