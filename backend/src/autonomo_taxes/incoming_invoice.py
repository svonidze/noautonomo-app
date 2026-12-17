"""Verify the recipient of an incoming invoice against the taxpayer profile."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import hashlib
from pathlib import Path
import re
from typing import Any, Mapping

from .counterparty_names import normalize_counterparty_name
from .intake import inspect_document
from .parsers import parse_any_date


BUYER = re.compile(
    r"(?im)^[ \t]*(?:bill(?:ed)?\s+to|sold\s+to|invoice\s+to|"
    r"facturad[oa]\s+a|datos\s+del\s+cliente|cliente|destinatario|"
    r"billing address|rechnung\s+an|rechnungsempf[aä]nger|factur[ée]\s+[àa])\b[ \t]*:?[ \t]*"
    r"|^[ \t]*(?:buyer|customer|recipient|acheteur|k[aä]ufer)\b"
    r"(?:[ \t]*:?[ \t]+misc(?:ellaneous)?[ \t]*$|[ \t]*(?::[ \t]*|$))"
)
END_BUYER = re.compile(
    r"(?i)^(?:ship(?:ped)? to|enviar a|date of issue|invoice date|date due|due date|"
    r"fecha\b|(?:qty|quantity)[ \t]+description\b|description\b|descripci[oó]n\b|subtotal\b|total\b|"
    r"amount (?:due|paid)\b|payment\b|invoice number\b|n[uú]mero de factura\b|"
    r"supplier\b|seller\b|proveedor\b|issued by\b|from\s*:)"
)
TAX_LABEL = (
    r"(?:tax\s*id|vat(?:\s*(?:reg(?:istration)?\.?\s+)?(?:id|no|number))?|"
    r"nif-iva|nif\s*/\s*(?:cif|nie)|nif|nie|cif|dni)"
)
TAX_ID = re.compile(
    rf"(?i)^(?:{TAX_LABEL}"
    r"\b\.?\s*[:#]?\s*(?P<labelled>.+)|(?P<bare>(?:ES[ -]?)?"
    r"(?:[0-9]{8}[A-Z]|[A-Z][0-9]{7}[0-9A-Z])))$"
)
INLINE_TAX_ID = re.compile(rf"(?i)[,;][ \t]*(?={TAX_LABEL}\b)")
NAME_LABEL = re.compile(r"(?i)^(?:name|nombre)(?:[ \t]*:[ \t]*|[ \t]+)")
ADDRESS_LABEL = re.compile(r"(?i)^(?:address|city)(?:[ \t]*:[ \t]*|[ \t]+)")
BUYER_PHONE = re.compile(r"(?i)(?:phone|tel(?:ephone)?\.?|fax)[ \t]*:?[ \t]+[+\d][\d(). +\-]*")
ADJACENT_DATE = re.compile(
    r"(?i)[ \t]+(?:today date|invoice date|due date|date due|peri(?:od|d) (?:start|end))"
    r"[ \t]*:?[ \t]*(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})$"
)
SPAIN = {"es", "esp", "españa", "espana", "spain", "espagne", "spanien"}
TRAILING_COUNTRY = re.compile(r"^(?P<street>.+?),\s*(?P<country>[^,]+)$")
SUFFIX_POSTCODE = re.compile(r"(?i)[ \t]+(?:zip(?: code)?|postal code|postcode)[ \t]*:?[ \t]+(\d{5})$")
SPANISH_POSTAL_CODE = re.compile(r"\b(?:0[1-9]|[1-4][0-9]|5[0-2])[0-9]{3}\b")
ISSUE_DATE = re.compile(
    r"(?im)^\s*(?:date of issue|invoice date|fecha de (?:emisi[oó]n|factura))"
    r"\s*[:.]?\s*(?P<date>[^\r\n]+)"
)
CUSTOMER_REFERENCE = re.compile(r"(?i)(?:customer|client)\s+(?:id|no\.?|number)\s*:\s*\S.*")
CUSTOMER_VAT = re.compile(
    r"(?i)(?:VAT\s+(?:reg(?:istration)?\.?\s+)?(?:no\.?|number|id)|NIF-IVA)\s*:\s*(\S.*)"
)


@dataclass(frozen=True)
class RecipientCheck:
    code: str
    message: str
    source_hash: str | None = None
    profile_id: str | None = None
    profile_version: int | None = None

    @property
    def allowed(self) -> bool:
        return self.code in {"not_applicable", "tax_id", "name_address"}


def expense_issue_date(text: str) -> date | None:
    dates = set()
    for match in ISSUE_DATE.finditer(text):
        try:
            dates.add(parse_any_date(match["date"]))
        except ValueError:
            return None
    dates.discard(None)
    if len(dates) > 1:
        raise ValueError("The original invoice shows conflicting issue dates")
    return next(iter(dates), None)


def _tax_id(value: str) -> str:
    return re.sub(r"[\s.\-]", "", value).upper().removeprefix("ES")


def _buyer_lines(text: str) -> list[str]:
    headers = list(BUYER.finditer(text))
    if not headers:
        return _postal_buyer_lines(text)
    if len(headers) != 1:
        return []
    lines = []
    for line in text[headers[0].end():].splitlines():
        line = line.strip()
        if END_BUYER.match(line):
            break
        # PDF extraction can put a neighbouring invoice date on the buyer row.
        line = ADJACENT_DATE.sub("", line)
        if line:
            lines.append(line)
    return lines


def _postal_buyer_lines(text: str) -> list[str]:
    """Use a single postal block with adjacent customer-specific VAT metadata."""
    issue_date = ISSUE_DATE.search(text)
    if not issue_date:
        return []
    header = [line.strip() for line in text[:issue_date.start()].splitlines() if line.strip()]
    references = [i for i, line in enumerate(header) if CUSTOMER_REFERENCE.fullmatch(line)]
    if len(references) != 1 or references[0] + 1 >= len(header):
        return []
    index = references[0]
    vat = CUSTOMER_VAT.fullmatch(header[index + 1])
    if not vat:
        return []
    # Require a full address before the customer metadata. A VAT number in a
    # footer, payment instruction or supplier block never identifies the buyer.
    addresses = [header[i - 3:i + 1] for i in range(3, index)
                 if header[i].casefold() in SPAIN and SPANISH_POSTAL_CODE.match(header[i - 1])]
    if len(addresses) != 1:
        return []
    return [*addresses[0], f"VAT ID: {vat[1]}"]


def match_recipient(text: str, profile: Mapping[str, Any]) -> tuple[str, str]:
    lines = _buyer_lines(text)
    if not lines:
        return "buyer_missing", "The recipient could not be identified in the original invoice. Check its buyer details against the taxpayer profile."

    identifiers = set()
    buyer_details = []
    for line in lines:
        if BUYER_PHONE.fullmatch(line) or re.fullmatch(r"[^\s@]+@[^\s@]+", line):
            continue
        fields = INLINE_TAX_ID.split(NAME_LABEL.sub("", line)) if not buyer_details else [line]
        for field in fields:
            identifier = TAX_ID.fullmatch(field)
            if identifier:
                identifiers.add(_tax_id(identifier["labelled"] or identifier["bare"]))
            else:
                buyer_details.append(field)

    raw_name = buyer_details[0] if buyer_details else ""
    name = normalize_counterparty_name(raw_name)
    expected_name = normalize_counterparty_name(profile["full_name"])
    address_lines = buyer_details[1:]
    countries = set()
    street_lines = []
    for line in address_lines:
        line = ADDRESS_LABEL.sub("", line)
        if postal := SUFFIX_POSTCODE.search(line):
            line = f"{postal[1]} {line[:postal.start()]}"
        labelled = re.fullmatch(r"(?i)(?:country|pa[ií]s)\s*:\s*(.+)", line)
        if labelled or line.casefold() in SPAIN:
            countries.add((labelled[1] if labelled else line).casefold())
        else:
            trailing = TRAILING_COUNTRY.fullmatch(line)
            if trailing and trailing["country"].strip().casefold() in SPAIN:
                countries.add(trailing["country"].strip().casefold())
                street_lines.append(trailing["street"].strip())
            else:
                street_lines.append(line)
    expected_address = normalize_counterparty_name(profile.get("invoice_billing_address") or "")
    address = normalize_counterparty_name(" ".join(street_lines))
    address_matches = bool(address and address == expected_address)
    visibly_spanish_address = bool(
        countries and street_lines and SPANISH_POSTAL_CODE.search(street_lines[-1])
    )
    if countries - SPAIN or (address and not address_matches and not visibly_spanish_address):
        return "address_conflict", "The invoice buyer needs a verified Spanish billing address."
    if identifiers:
        if identifiers != {_tax_id(profile["tax_id"])}:
            return "tax_id_conflict", "The Spanish NIF in the invoice buyer details must match the taxpayer."
        if name and name != expected_name:
            # The same verified NIF can be printed with either name order.
            printed_words = re.findall(r"[^\W_]+", raw_name.casefold())
            profile_words = re.findall(r"[^\W_]+", profile["full_name"].casefold())
            if sorted(printed_words) != sorted(profile_words):
                return "name_conflict", "The invoice buyer name must match the taxpayer."
        return "tax_id", ""
    if name and name != expected_name:
        return "name_conflict", "The invoice buyer name must match the taxpayer."
    if address_matches and name:
        return "name_address", ""
    return "missing", "The invoice buyer needs a matching Spanish NIF or full name and confirmed Spanish address."


def check_recipient(connection, transaction: Mapping[str, Any], *, use_receipt: bool = False,
                    defer_ocr: bool = False) -> RecipientCheck:
    document_id = transaction.get("document_id")
    if transaction.get("entry_type") != "expense" or not document_id:
        return RecipientCheck("not_applicable", "")
    document = connection.execute(
        "SELECT document_type, source_path, source_hash FROM documents WHERE document_id = ?",
        (document_id,),
    ).fetchone()
    if document is None or document["document_type"] != "expense_invoice":
        return RecipientCheck("not_applicable", "")
    profiles = connection.execute(
        """SELECT tp.* FROM taxpayer_profile tp
        WHERE tp.taxpayer_profile_id = (SELECT a.taxpayer_profile_id FROM business_activities a
        WHERE a.business_activity_id = ?) OR
        ((SELECT count(*) FROM taxpayer_profile) = 1)""",
        (transaction.get("business_activity_id"),),
    ).fetchall()
    if len(profiles) != 1 or profiles[0]["residency_country"] != "ES":
        return RecipientCheck("profile_missing", "Configure the Spanish taxpayer profile before approving this invoice.")
    profile = dict(profiles[0])
    source_hash = str(document["source_hash"]).lower()
    profile_id, version = profile["taxpayer_profile_id"], profile["row_version"]
    receipt = connection.execute(
        """SELECT matched_by FROM invoice_recipient_checks WHERE document_id = ?
        AND source_hash = ? AND taxpayer_profile_id = ? AND profile_version = ?""",
        (document_id, source_hash, profile_id, version),
    ).fetchone()
    if use_receipt and receipt:
        return RecipientCheck(receipt["matched_by"], "", source_hash, profile_id, version)

    value = document["source_path"]
    if not value:
        return RecipientCheck("source_missing", "Attach the original supplier invoice before verifying its buyer.")
    try:
        path = Path(value)
        if path.suffix.lower() not in {".pdf", ".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}:
            return RecipientCheck("source_missing", "Attach the original supplier invoice PDF or image to verify its buyer.")
        if receipt:
            with path.open("rb") as original:
                actual_hash = hashlib.file_digest(original, "sha256").hexdigest()
            if actual_hash != source_hash:
                return RecipientCheck("source_changed", "The original supplier invoice no longer matches its saved fingerprint.")
            return RecipientCheck(receipt["matched_by"], "", source_hash, profile_id, version)
        if defer_ocr and path.suffix.lower() != ".pdf":
            return RecipientCheck("deferred", "")
        result = inspect_document(path, "expense_invoice")
    except OSError:
        return RecipientCheck("source_missing", "The original supplier invoice is unavailable for buyer verification.")
    if result.sha256 != source_hash:
        return RecipientCheck("source_changed", "The original supplier invoice no longer matches its saved fingerprint.")
    if not result.extracted_text.strip():
        return RecipientCheck("unreadable", "The original invoice text could not be read. Use a readable copy from the supplier.")
    code, message = match_recipient(result.extracted_text, profile)
    return RecipientCheck(code, message, source_hash, profile_id, version)


def save_recipient_check(connection, document_id: str | None, check: RecipientCheck) -> None:
    if check.code in {"tax_id", "name_address"}:
        connection.execute(
            """INSERT INTO invoice_recipient_checks
            (document_id, source_hash, taxpayer_profile_id, profile_version, matched_by)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(document_id) DO UPDATE SET
                source_hash=excluded.source_hash, taxpayer_profile_id=excluded.taxpayer_profile_id,
                profile_version=excluded.profile_version, matched_by=excluded.matched_by""",
            (document_id, check.source_hash, check.profile_id, check.profile_version, check.code),
        )
