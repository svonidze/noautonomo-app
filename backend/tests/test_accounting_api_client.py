"""Exercise the local API client against a synthetic ledger over HTTP."""

from dataclasses import replace
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
from stat import S_IMODE

import pytest

from autonomo_test_support.local_web_guided import _Server, _config, _fake_ecb_result
from autonomo_test_support.paths import REPO_ROOT
from autonomo_test_support.review_confirm import write_buyer_invoice
from autonomo_taxes.fx_reference import FXRateUnavailableError
from autonomo_taxes.ledger_db import LedgerDB
from autonomo_taxes.local_web import LocalAccountingHandler


spec = importlib.util.spec_from_file_location("accounting_api", REPO_ROOT / "scripts/accounting_api.py")
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


@pytest.mark.parametrize("lose_post_response", [False, True])
def test_income_round_trip(tmp_path, monkeypatch, capsys, lose_post_response):
    monkeypatch.setattr(LocalAccountingHandler, "log_message", lambda *_: None)
    static = tmp_path / "dist"
    (static / "ui-assets").mkdir(parents=True)
    files = {"index.html": b"<html></html>", "ui-assets/test.js": b"// synthetic fixture"}
    for name, body in files.items():
        (static / name).write_bytes(body)
    (static / "build-manifest.json").write_text(json.dumps({
        "contract": 1, "files": {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    }))
    config = replace(_config(tmp_path), static_root=static)
    today = date.today()
    period = f"{today.year}-Q{(today.month - 1) // 3 + 1}"
    with LedgerDB.initialize(config.database) as db:
        profile = db.upsert_taxpayer_profile(tax_id="TEST-TAX-ID-001", full_name="Synthetic Taxpayer")
        db.upsert_business_activity(
            taxpayer_profile_id=profile["taxpayer_profile_id"], activity_key="synthetic-services",
            aeat_activity_code="A", aeat_activity_type="05", iae_section="2", iae_group_epigraph="763",
            description="Synthetic services", starts_on=today.isoformat(), source_reference="Synthetic registration",
            source_hash="synthetic-registration",
        )

    lookups = []
    ecb_unavailable = True

    def ecb(currency, day):
        lookups.append((currency, day))
        if ecb_unavailable:
            raise FXRateUnavailableError("Synthetic ECB outage")
        return _fake_ecb_result()

    invoice = tmp_path / "Example invoice.pdf"
    facts = tmp_path / "facts.json"
    write_buyer_invoice(invoice, buyer="Synthetic Client", number="SYN-INCOME-1",
                        details=(today.isoformat(), "Professional services", "Total: USD 125.00"))
    facts.write_text(json.dumps({"period": period, "issued_on": today.isoformat(),
                                 "document_number": "SYN-INCOME-1", "counterparty_name": "Synthetic Client",
                                 "gross": "125.00", "currency": "USD"}))

    server = _Server(config, monkeypatch, ecb)

    def run(*words, code=0):
        result = client.main(["--base-url", f"http://127.0.0.1:{server.port}", *map(str, words)])
        output = capsys.readouterr()
        assert result == code, output.err or output.out
        return json.loads(output.out if code == 0 else output.err)

    try:
        added = run("intake", invoice, "--facts", facts)
        tx = added["transaction_id"]
        repeat = run("intake", invoice, "--facts", facts)
        assert repeat["transaction_id"] == tx
        assert repeat["document_id"] == added["document_id"]
        rows = run("list", "--period", period, "--query", "SYN-INCOME-1")
        assert [row["transaction_id"] for row in rows] == [tx]

        unavailable = tmp_path / "unavailable.json"
        assert run("review", tx, "--out", unavailable)["fx"]["status"] == "unavailable"
        assert lookups == [("USD", today)] * 2
        assert run("review", tx, "--out", unavailable, code=1)["code"] == "invalid_input"
        assert json.loads(unavailable.read_text())["fx_suggestion"]["status"] == "unavailable"
        assert S_IMODE(unavailable.stat().st_mode) == 0o600

        ecb_unavailable = False
        reviewed = tmp_path / "reviewed.json"
        assert run("review", tx, "--out", reviewed)["fx"]["amount_eur"] == "100.00"
        work_item = json.loads(reviewed.read_text())
        decision = work_item["packet"]["decision"]
        decision.update(outcome="approve", reason="Verified synthetic invoice", document_valid=True,
                        business_purpose="Synthetic professional services", counterparty_changes={"country_code": "US"})
        decision["tax_treatment"].update(
            tax_code="outside_scope", aeat_invoice_type="F1", aeat_operation_key="01",
            aeat_operation_qualification="N2", aeat_reverse_charge=False, rate_basis_points=0,
            taxable_base_minor=10000, vat_minor=0, deductible_irpf_minor=0, deductible_vat_minor=0,
            withholding_minor=0, include_modelo130=True, include_modelo303=True,
        )
        for resolution in decision["issue_resolutions"]:
            resolution.update(action="resolve", reason="Verified synthetic invoice, client and tax treatment")
        # Approval with the same decision still requires the unavailable packet's FX.
        blocked = json.loads(unavailable.read_text())
        blocked["packet"]["decision"] = decision
        unavailable.write_text(json.dumps(blocked))
        assert run("confirm", "--input", unavailable, code=1)["code"] == "fx_unavailable"
        assert run("show", tx)["transaction"]["lifecycle_status"] == "needs_review"

        reviewed.write_text(json.dumps(work_item))
        approved = run("confirm", "--input", reviewed)
        assert approved["transaction"]["lifecycle_status"] == "approved"
        assert approved["fx_applied"] is True
        version = approved["transaction"]["row_version"]
        assert run("preview", "--period", period)["ready"][0]["expected_row_version"] == version
        assert run("post", tx, "--period", period, "--expected-row-version", version - 1,
                   code=1)["code"] == "posting_not_ready"
        assert run("show", tx)["transaction"]["lifecycle_status"] == "approved"

        writes = []
        send_json = LocalAccountingHandler._send_json

        def track_post(handler, value, **kwargs):
            if handler.path == "/api/review/post-ready":
                writes.append(value)
                if lose_post_response:
                    handler.close_connection = True
                    handler.connection.shutdown(socket.SHUT_RDWR)
                    return
            send_json(handler, value, **kwargs)

        monkeypatch.setattr(LocalAccountingHandler, "_send_json", track_post)
        result = run("post", tx, "--period", period, "--expected-row-version", version)
        assert len(writes) == 1
        assert result.get("recovered_after_uncertain_response", False) == lose_post_response
        detail = result["record"]
        assert detail["transaction"]["lifecycle_status"] == "posted"
        assert detail["transaction"]["amount_original_minor"] == 12500
        assert detail["transaction"]["amount_eur_minor"] == 10000
        assert detail["fx_rate"]["rate_source"] == "ecb"
    finally:
        server.close()
