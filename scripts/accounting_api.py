#!/usr/bin/env python3
"""Record and review income invoices through the NoAutonomo HTTP API."""

import argparse
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPCookieProcessor, Request, build_opener
from uuid import UUID, uuid4


MAX_PDF_BYTES = 30 * 1024 * 1024
FACT_FIELDS = {"kind", "period", "issued_on", "document_number", "counterparty_name",
               "gross", "taxable_base", "vat", "currency"}
POSTED_STATES = {"posted", "included_in_snapshot"}


class ApiError(Exception):
    def __init__(self, message, *, code="api_error", http_status=None, uncertain=False):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.uncertain = uncertain


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AccountingAPI:
    def __init__(self, base_url):
        url = urlsplit(base_url)
        local = url.hostname in {"127.0.0.1", "::1", "localhost"}
        if (not url.hostname or url.username is not None or url.path not in {"", "/"}
                or url.query or url.fragment
                or not (url.scheme == "https" or (local and url.scheme == "http"))):
            raise ValueError("Use an HTTPS origin or an HTTP loopback origin")
        self.origin = f"{url.scheme}://{url.netloc}"
        self.cookies = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.cookies), NoRedirect())

    def request(self, path, *, payload=None, upload=None):
        if not any(self.cookies):
            self._request("/", bootstrap=True)
            if not any(self.cookies):
                raise ApiError("The service did not issue a session cookie", code="session_missing")
        if upload is not None:
            body, content_type = upload
        elif payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"
        else:
            body, content_type = None, None
        return self._request(path, body=body, content_type=content_type)

    def _request(self, path, *, bootstrap=False, body=None, content_type=None):
        headers = {"Accept": "application/json"} if not bootstrap else {}
        if body is not None:
            headers.update({"Origin": self.origin, "Content-Type": content_type})
        try:
            with self.opener.open(Request(self.origin + path, data=body, headers=headers), timeout=30) as response:
                if bootstrap:
                    return None
                return json.load(response)
        except HTTPError as exc:
            with exc:
                try:
                    error = json.load(exc)
                except (ValueError, OSError, HTTPException):
                    error = {}
            if not isinstance(error, dict):
                error = {}
            message = error.get("error") or error.get("message") or f"HTTP {exc.code}"
            raise ApiError(message, code=error.get("code") or "http_error", http_status=exc.code,
                           uncertain=body is not None and exc.code >= 500) from exc
        except (OSError, HTTPException, ValueError) as exc:
            raise ApiError("The server did not return a usable response", code="response_unavailable",
                           uncertain=body is not None) from exc

    def list_income(self, period, query=None):
        params = {"period": period, "entry_type": "income"}
        if query:
            params["q"] = query
        return self.request("/api/transactions?" + urlencode(params))

    def show(self, transaction_id):
        return self.request(f"/api/transactions/{transaction_id}")

    def work_item(self, transaction_id):
        path = "/api/review/work-item?" + urlencode({"review_id": f"transaction:{transaction_id}"})
        result = self.request(path)
        if (result.get("fx_suggestion") or {}).get("status") == "unavailable":
            result = self.request(path)
        return result

    def preview(self, period):
        return self.request("/api/review/posting-preview?" + urlencode({"period": period}))


def invoice_upload(path, facts):
    if (set(facts) - FACT_FIELDS or any(not isinstance(value, str) or len(value) > 4096
                                        for value in facts.values())):
        raise ValueError("Provide supported intake fields as JSON strings")
    if facts.get("kind", "income_invoice") != "income_invoice":
        raise ValueError("Only income invoices are supported")
    if not all(facts.get(key, "").strip() for key in
               ("period", "issued_on", "document_number", "counterparty_name", "gross", "currency")):
        raise ValueError("Provide the period, issue date, number, counterparty, gross and currency")
    if path.suffix.lower() != ".pdf":
        raise ValueError("The invoice must be a PDF")
    with path.open("rb") as source:
        content = source.read(MAX_PDF_BYTES + 1)
    if not content.startswith(b"%PDF-") or len(content) > MAX_PDF_BYTES:
        raise ValueError("Provide a PDF of at most 30 MiB")
    boundary = uuid4().hex
    chunks = [f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
              for key, value in {**facts, "kind": "income_invoice"}.items()]
    filename = re.sub(r"[^A-Za-z0-9._-]", "_", path.name)
    chunks.extend([
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        'Content-Type: application/pdf\r\n\r\n'.encode(),
        content, f"\r\n--{boundary}--\r\n".encode(),
    ])
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def intake(api, path, facts):
    try:
        return api.request("/api/intake", upload=invoice_upload(path, facts))
    except ApiError as exc:
        if not exc.uncertain:
            raise
        try:
            candidates = api.list_income(facts["period"], facts["document_number"])
            ids = [row["transaction_id"] for row in candidates
                   if row.get("document_number") == facts["document_number"]]
        except ApiError:
            ids = None
        raise ApiError(f"Intake outcome unknown. Check the original before retrying. Candidate IDs: {ids}",
                       code="write_outcome_unknown", uncertain=True) from exc


def save_work_item(path, work_item):
    if any((parent / ".git").exists() for parent in path.resolve().parents):
        raise ValueError("Save the review packet in a private directory outside Git")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(work_item, file, ensure_ascii=False, indent=2)
        file.write("\n")
    fx = work_item.get("fx_suggestion") or {}
    return {"review_id": work_item["review_id"], "output": str(path),
            "fx": {key: fx.get(key) for key in ("status", "rate_date", "amount_eur")}}


def confirm(api, work_item):
    packet = work_item["packet"]
    transaction = packet["state"]["transaction"]
    if transaction["entry_type"] != "income" or packet["decision"]["outcome"] != "approve":
        raise ValueError("Provide an income review packet with an explicit approval decision")
    transaction_id = UUID(transaction["transaction_id"])
    currency = transaction.get("original_currency") or transaction["currency"]
    fx = None
    if currency != "EUR" and not transaction.get("fx_rate_id"):
        suggestion = work_item.get("fx_suggestion") or {}
        if suggestion.get("status") not in {"exact", "prior"} or suggestion.get("rate_source") != "ecb":
            raise ApiError("No ECB rate available. Obtain and review a new work item", code="fx_unavailable")
        fx = {"rate_date": suggestion["rate_date"], "rate": suggestion["eur_per_unit"],
              "rate_source": "ecb", "source_reference": None, "raw_observation": None,
              "raw_observation_hash": None, "supersedes_rate_id": None}
    try:
        return api.request("/api/review/confirm", payload={"packet": packet, "fx": fx})
    except ApiError as exc:
        if exc.uncertain:
            check_outcome(api, transaction_id, exc)
        raise


def check_outcome(api, transaction_id, error, *, posting=False):
    try:
        detail = api.show(transaction_id)
    except ApiError:
        status = "unavailable"
    else:
        status = detail["transaction"]["lifecycle_status"]
        if posting and status in POSTED_STATES:
            return {"recovered_after_uncertain_response": True, "record": detail}
    raise ApiError(f"Write outcome unknown for {transaction_id}. Observed status: {status}. "
                   "Inspect the saved record before retrying.",
                   code="write_outcome_unknown", uncertain=True) from error


def post(api, period, transaction_id, expected_version):
    transaction_id = str(transaction_id)
    current = api.show(transaction_id)
    if current["transaction"]["entry_type"] != "income" or current["period"]["period_key"] != period:
        raise ValueError("Select an income transaction in the requested quarter")
    preview = api.preview(period)
    if not any(row["transaction_id"] == transaction_id and row["expected_row_version"] == expected_version
               for row in preview["ready"]):
        raise ApiError("Transaction is not ready at the requested version; review preview again",
                       code="posting_not_ready")
    try:
        result = api.request("/api/review/post-ready", payload={"period": period, "items": [
            {"transaction_id": transaction_id, "expected_row_version": expected_version}
        ]})
    except ApiError as exc:
        if exc.uncertain:
            return check_outcome(api, transaction_id, exc, posting=True)
        raise
    try:
        detail = api.show(transaction_id)
    except ApiError as exc:
        raise ApiError(f"Posting response received but status could not be verified for {transaction_id}",
                       code="posting_unverified", uncertain=True) from exc
    if detail["transaction"]["lifecycle_status"] not in POSTED_STATES:
        raise ApiError("Posting did not complete; inspect the saved transaction and preview",
                       code="posting_incomplete")
    return {"result": result, "record": detail}


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--base-url", required=True, help="HTTPS origin of the accounting service")
    commands = root.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List income in a quarter")
    listing.add_argument("--period", required=True)
    listing.add_argument("--query")
    commands.add_parser("show", help="Read a transaction").add_argument("transaction_id", type=UUID)
    upload = commands.add_parser("intake", help="Upload one income invoice PDF")
    upload.add_argument("pdf", type=Path)
    upload.add_argument("--facts", type=Path, required=True)
    review = commands.add_parser("review", help="Save the review packet and FX suggestion privately")
    review.add_argument("transaction_id", type=UUID)
    review.add_argument("--out", type=Path, required=True)
    confirm_parser = commands.add_parser("confirm", help="Confirm a reviewed packet and its FX")
    confirm_parser.add_argument("--input", type=Path, required=True)
    commands.add_parser("preview", help="Read posting readiness").add_argument("--period", required=True)
    posting = commands.add_parser("post", help="Post one ready income transaction")
    posting.add_argument("transaction_id", type=UUID)
    posting.add_argument("--period", required=True)
    posting.add_argument("--expected-row-version", type=int, required=True)
    return root


def read_object(path):
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        api = AccountingAPI(args.base_url)
        if args.command == "list":
            result = api.list_income(args.period, args.query)
        elif args.command == "show":
            result = api.show(args.transaction_id)
        elif args.command == "intake":
            result = intake(api, args.pdf, read_object(args.facts))
        elif args.command == "review":
            result = save_work_item(args.out, api.work_item(args.transaction_id))
        elif args.command == "confirm":
            result = confirm(api, read_object(args.input))
        elif args.command == "preview":
            result = api.preview(args.period)
        else:
            result = post(api, args.period, args.transaction_id, args.expected_row_version)
    except ApiError as exc:
        print(json.dumps({"error": str(exc), "code": exc.code, "http_status": exc.http_status,
                          "outcome_uncertain": exc.uncertain}, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc), "code": "invalid_input"}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
