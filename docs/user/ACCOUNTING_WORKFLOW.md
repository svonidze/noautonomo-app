# Reviewing and posting an accounting entry

Posting makes an approved income or expense transaction eligible for the
working accounting calculations. The application checks whether the transaction
can be posted, then records its posted status. You, or an operator acting on
your instructions, confirm the facts and accounting decisions first.

Approval and posting do not transfer money, prove that an invoice was paid,
or send a tax return to AEAT. A posted entry also does not establish that a
whole period is complete or ready to file.

Routine review and posting use the application. You do not need administrator
access, a terminal, or a maintenance script for these actions. Missing editing
features and service failures may require an operator, as described below.

## Expenses: document to posting in one screen

These actions require the expense workflow release (schema 22 or later).
Merging code does not update an installed server. Deployment is a separate
administrative operation; it never appears in the expense form.

1. Open **Expenses → New entry**, choose the period and upload the original.
   Extraction supplies candidates, not confirmed accounting facts. An existing
   document should be reopened rather than uploaded again to correct its data.
2. The expense review opens beside the original in three steps: Document, Taxes
   and deductions, Result. **Still to do** above them lists the source's open
   questions and missing facts; each item jumps to its field. Check or edit the
   number, issue date, transaction date and gross amount; the currency and
   booking date sit under one folded line while they are EUR and the
   transaction date. Select the business activity and enter the business
   purpose. The app records the decision when you confirm and post.
3. A supplier that already matches shows as one line; **Change** opens the
   search. Search the supplier by name or tax identifier. Select the existing
   card when its identifier matches. **New supplier** creates a card only at
   confirmation; a collision with any existing identifier blocks creation. A
   shop's name does not rename a shared supplier. Use the separate contact
   correction action if a verified shared name correction is needed.
4. The expense type reads **Ordinary expense**; **Change** switches it to
   **Equipment**. Confirm the tax classification, base, IVA quota and rate,
   the IVA deduction, and the separate IVA current/investment choice.
   Ordinary expenses also show the current IRPF deduction. Foreign-currency
   amounts need a confirmed exchange rate and reconciled EUR tax amounts. A
   **Deduction rule** can cap these amounts; see below.
5. **Save draft** saves on the server so you can close the browser and resume.
   Unsaved fields are not durable. A saved change to an approved but unposted
   entry invalidates approval and requires a reason, retained in audit history;
   the reason field also appears after a source fact is corrected.
   If another session changed the source, reload and review it explicitly.
6. **Preview result** validates the current data without posting and moves to
   the Result step, where **Confirm and post** becomes the main action. Check
   the exact purchase, IVA deduction, IRPF deduction now and future
   depreciation. The tax amounts must reconcile to the original's converted
   gross. Mixed-rate or composite invoices need a separate workflow; do not
   force them into one row.
7. **Confirm and post** posts only this expense and the depreciation explicitly
   shown as due. It neither pays an invoice nor submits a return. Repeated
   requests use the saved action result and cannot create another acquisition.
8. Check **Posted**. If cleanup or calculation refresh failed, **Retry follow-up**
   runs only those steps. The warning survives reopening the posted expense.
   Never re-create or re-post the expense to repair a refresh failure.

If extraction misses the issue date, total, or currency, intake asks for the
missing value and keeps the selected source. In the expense form, confirm that
the invoice facts and amounts match the original. The app records that answer
with the tax decision and resolves this invoice's supported extraction issues
when it posts. Missing or altered originals, closed or future periods,
unresolved unrelated blockers, and unreviewed tax or FX decisions still block
posting.

Incoming supplier invoices require a recipient check before approval or posting.
The recipient's Spanish NIF must match the taxpayer profile, or the full name
and Spanish billing address must both match. For invoice layouts without a
labelled recipient section, the verifier can also use an unambiguous Spanish
postal block with customer-specific VAT details in the invoice header. An exact
NIF match allows surname and given name order to differ. The expense checklist
shows which recipient details could not be verified and links to the original.
Conflicting or unreadable recipient details keep the invoice in review. The
same verification applies to manual classification and command-line posting.

To enable address matching, the operator can set `invoice_billing_address` with
`profile set --input` using the existing taxpayer profile and its current row
version. Use the confirmed street, postal code and locality, keeping the
country in the separate residency field.

### Prepaid subscriptions across quarters

For IRPF under accrual accounting (*devengo*), the subscription cost belongs to
the time when access is provided. If the paid service crosses a quarter boundary,
each quarter takes its share of the cost. Paying the whole bill in advance does
not move all of that expense into the payment quarter. Confirm the taxpayer's
accounting method before applying this split; an elected cash method
(*cobros y pagos*) follows different timing. See AEAT's guidance on
[accrual accounting](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c06-rendimientos-actividades-economicas-cuestiones-generales/criterios-imputacion-temporal-componentes-rendimiento-neto/criterio-general-imputacion-fiscal-principio-devengo.html)
and the [cash method](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c06-rendimientos-actividades-economicas-cuestiones-generales/criterios-imputacion-temporal-componentes-rendimiento-neto/criterios-especiales-imputacion-fiscal-reglamento-irpf.html).

IVA has its own rule for advances: for ordinary taxable services, it arises when
the supplier receives the advance, on the amount received. A full advance can
therefore put all the IVA in the first quarter even though access continues into
the next quarter. This explains why IRPF and IVA can use different quarters.
See [AEAT's advance-payment rule](https://sede.agenciatributaria.gob.es/Sede/iva/calculo-iva-repercutido-clientes/que-momento-tengo-que-repercutir-iva.html).

A made-up example: a subscription costs EUR 60 before IVA, is paid in full on
21 March and provides access evenly from 21 March through 19 April, inclusive.
That is 30 days at EUR 2 per day: 11 days in Q1 and 19 days in Q2. Assume the
business cost is fully deductible and ordinary IVA applies at 21%.

| Item | Q1 | Q2 |
|---|---|---|
| IRPF expense for the days of access | EUR 22 | EUR 38 |
| IVA arising on the full advance | EUR 12.60 | EUR 0 |

If the reviewed treatment for a foreign business service is reverse charge,
declare the IVA yourself. When the documentation and business use support a
full deduction in that quarter, the same amount appears as IVA due and as
deductible IVA, so their effect on the total IVA payable is zero. A deduction
still needs its own confirmed basis; prepayment alone does not establish it.
See [AEAT's rules for foreign services](https://sede.agenciatributaria.gob.es/Sede/iva/iva-operaciones-comercio-exterior/prestaciones-servicios.html).

In the application, keep the original invoice and a linked note showing each
quarter's share and the remaining cost. An operator can record the expense for
service already provided gradually or process the remainder once the cycle ends.
Future service remains a plan.

For a posted invoice, use a reviewed correction linked to the original document
and transaction to recognize only the remaining IRPF expense in an open period.
If all IVA was already recorded, the later entry adds zero IVA due and zero IVA
deduction. Do not upload the invoice again or create another purchase or payment.
Check that the two IRPF portions total the reviewed deductible cost and preserve
filed returns and their snapshots. See
[separate IRPF and IVA recognition](TAX_ATTRIBUTION.md) for the tax registers and
the saved tax dates.

### Equipment and depreciation

One new asset is supported per expense. Confirm its description/category,
service date, amortizable basis before business share, and business-use share.
The acquisition itself has zero current IRPF deduction; depreciation creates
separate internal accounting entries linked directly to schedule rows.

- **New low-value equipment:** full depreciation requires an object costing at
  most EUR 300 before business share and an available annual EUR 25,000 limit.
  The application conservatively counts recorded low-value assets in the same
  service year and requires a direct-estimation activity. This does not prove
  that unrecorded assets are absent. Confirm a complete register and the
  decision's basis; short tax years or other special regimes need separate
  review. See [AEAT's depreciation guidance](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-ayuda-presentacion/irpf-2025/7-cumplimentacion-irpf/7_4-rendimientos-actividades-economicas/7_4_2-regimen-estimacion-directa/7_4_2_3-gastos-fiscalmente-deducibles/dotaciones-amotizacion.html).
- **Linear schedule:** enter the reviewed annual rate (the app does not choose
  the legally appropriate rate). The calculation applies business share once,
  accrues by actual calendar days using 365/366 days, rounds cumulative totals
  at quarter ends and caps the last installment at the remaining basis.

Immediate depreciation becomes due on the service date. Linear installments
become due at quarter end. Already-due rows are shown in the purchase preview;
future rows remain a plan. In **Assets → Schedule and recognized depreciation**,
choose the asset and explicitly **Post** the eligible quarter. Closed or future
rows cannot be posted, and an already recognized row cannot create a duplicate.

New schedules retain their calculation version and reviewed parameters. Annual
actuals come from linked posted journals, not the plan and not a fabricated
external `annual_evidence` document. Imported schedules and historical amounts
are not recalculated. Only unambiguous legacy service links are migrated.
Existing acquisitions already linked to an asset continue through their legacy
review rather than creating a second asset in this wizard.

### Deduction rules are ceilings

A draft can name a deduction rule from the built-in catalog. The rule proposes
the highest IRPF and IVA deduction the law allows for that kind of expense.
You may enter less, never more: **Preview result** blocks amounts above the
proposal. Without a rule, you enter the amounts yourself, as before. Intake
may preselect a rule from the parser category; check it or change it.

In the expense form, **Deduction rule** lists the catalog rules and **No rule —
enter manually**; while no rule is chosen it is one folded line naming that
choice. A rule preselected by intake is marked "from document parser". Fill
in the facts the rule asks for and **Save draft**: the proposal card then
shows the IRPF and IVA ceilings, how they were calculated, any
missing facts, the risk and the sources with their check dates. After an
unsaved change the card asks you to save the draft to recalculate. **Copy into
fields** writes the amounts shown above the button. When IVA is manual, it
keeps the entered IVA. Run **Preview result** again afterwards. A newly opened draft may need one
save before copying, because the form fills some defaults the server has not
seen yet. The preview shows how far each amount is
below the rule's ceiling.

| Rule | IRPF ceiling | IVA ceiling | Legal basis |
|---|---|---|---|
| Ordinary business expense | whole cost | invoice IVA | [LIRPF art. 28.1](https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#a28), [LIVA art. 97](https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740#a97) |
| RETA contribution | whole amount | none | [AEAT practical manual](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c07-rendimientos-actividades-economicas-estimacion-directa/fase-1-determinacion-rendimiento-neto/gastos-fiscalmente-deducibles/gastos-titular-actividad.html) |
| Supplies of the habitual home, partly used for work | 30% of the floor-area share | manual entry | [LIRPF art. 30.2.5.ª b)](https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#a30), [LIVA art. 95](https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740#a95), [TEAC 00/06654/2022](https://serviciostelematicosext.hacienda.gob.es/TEAC/DYCTEA/criterio.aspx?id=00%2F06654%2F2022%2F00%2F0%2F1) |
| Health insurance | EUR 500 per person a year, EUR 1,500 with disability | none (exempt) | [LIRPF art. 30.2.5.ª a)](https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#a30) |
| Own meals, one day per draft | EUR 26.67 a day in Spain, 48.08 abroad; 53.34 / 91.35 with an overnight stay | your decision, zero once the day's cap is used | [LIRPF art. 30.2.5.ª c)](https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#a30), [RIRPF art. 9.A.3.a)](https://www.boe.es/buscar/act.php?id=BOE-A-2007-6820#a9), [AEAT manual](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-ayuda-presentacion/irpf-2024/7-cumplimentacion-irpf/7_4-rendimientos-actividades-economicas/7_4_2-regimen-estimacion-directa/7_4_2_3-gastos-fiscalmente-deducibles/gastos-manutencion-contribuyente.html), [LIVA art. 96.Uno.6.º](https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740#a96) |
| Fine, sanction or surcharge | zero | zero | [LIS art. 15.c)](https://www.boe.es/buscar/act.php?id=BOE-A-2014-12328#a15) |

- Every IVA ceiling needs a complete invoice (AEAT document type F1, F3 or a
  rectifying R1–R4; LIVA art. 97.Uno). With another document type, including
  a rectified simplified invoice (R5), the IVA ceiling is zero and the rule
  reports the missing invoice.
- Amounts are proposed only in EUR. A foreign-currency document needs a
  confirmed exchange rate first.
- The floor-area share is saved for the IRPF supplies calculation. Its
  **Floor-area share** field starts empty rather than at 100%. IVA amounts
  remain an independent manual decision.
  An intake business-use percentage fills it only when it is below 100,
  because a blank intake value is stored as 100.
- The supplies rule applies only to your habitual home (vivienda habitual).
  Its 30% coefficient applies unless you can prove another percentage; to
  claim a proven different percentage, choose no rule. Decide IVA from actual
  business use and supporting evidence; the proposal does not infer it from
  floor area.
- Rent of a home stays on **No rule — enter manually** until its eligibility
  and evidence are verified independently.
- Health insurance covers you, your spouse and children under 25 who live
  with you.
- Meals must be your own, in a restaurant or hotel, during the activity and
  paid electronically; a meal paid in cash has a zero ceiling. One draft
  covers one day; for several days, choose no rule or split the expense. The
  overnight limits apply only to a stay in a municipality other than both your
  usual workplace and your home. AEAT's guidance for the self-employed sets no
  municipality condition for the lower limits. When a meal costs more than
  the daily cap, only the IVA in proportion to the deductible part may be
  deducted.
- IVA that cannot be recovered adds to the IRPF cost, within the same ceiling.
  IVA the rule allows you to recover never raises the IRPF ceiling, even if
  you do not claim it.
- RETA and rent payments are proved by a bank statement or receipt, which the
  application cannot check; you confirm that you keep it.
- Yearly and daily caps subtract only earlier postings made under the same
  rule. Premiums or meals posted without the rule are not counted, so check
  them yourself.
- The rules do not cover equipment; choose no rule for the equipment branch.
- Confirmation records the rule and catalog date with the tax treatment and
  adds a line to its notes. If the recorded rule for the same catalog date
  differs from the installed one, posting stops until the catalog is fixed.

The installed catalog uses primary sources checked on 2026-10-01. The rental
rule is deferred and home-supplies IVA stays manual; neither depends on a
secondary DGT reproduction.

### Income and legacy review

The existing **Confirm review** API and legacy review form still save approval
without posting. Their **Post ready** action is a separate batch action: inspect
all listed rows before confirming it. It may include more than the last opened
entry. Routine new expense posting should use the scoped wizard above.

For a foreign-currency income entry, check the proposed rate, observation date,
converted EUR amount and provenance before confirming the review. See
[Foreign-currency exchange rates](FX_RATES.md) for the ECB quote convention,
weekend fallback, rounding, settlement alternative and failure boundaries.

## What the statuses mean

This table describes transaction statuses for ordinary current accounting.
Documents have their own statuses: a linked document remaining `approved`
while its transaction is `posted` is normal.

| Status | Meaning | Included in actual calculations? | Next action and owner |
|---|---|---|---|
| `received` | The entry has been recorded for processing. | No. | The service attempts extraction; an operator investigates if processing cannot continue. |
| `extracted` | Candidate data has been extracted. | No. | The user or authorized operator checks the facts and decision. |
| `needs_review` | Internal confirmation or issue resolution is still needed. | No. | The authorized operator completes the supported review or identifies the exact missing fact or decision, its owner and next action. |
| `approved` | The review decision is saved; posting has not happened. | No, in the ordinary actuals path. It may appear in a clearly labeled preview or forecast. | The user or operator checks posting readiness and explicitly posts the intended rows. If deferred or blocked, follow the reason. |
| `posted` | The transaction has passed the posting checks and is recorded as posted. | Eligible, subject to the reviewed treatment and report rules. | Check the result and calculation freshness. Use the correction workflow if a saved fact is wrong. |
| `included_in_snapshot` | The transaction is linked to a saved accounting calculation snapshot. | Eligible; saved snapshots retain their historical values. | Inspect the saved result. The operator handles any required correction or amendment without rewriting the snapshot. |
| `duplicate`, `rejected`, `void` | The entry is excluded from the active accounting set. | No. | The operator explains the exclusion and identifies the valid entry or correction, if needed. Do not recreate it blindly. |

Eligibility is not a promise that an amount appears in every form or on every
chart. Period/date filters, form-inclusion flags, deductions and other reviewed
fields still apply. Historical reconciliation and explicit preview modes can
include approved rows under separate rules; that does not post them. See the
[analytics status policy](../../DESIGN.md#lifecycle-status-policy) for chart details.

Snapshot inclusion is not an AEAT submission receipt. Filing and its evidence
are separate from recording an entry or saving a calculation snapshot.

## Dates, source documents and missing details

Keep these facts separate:

- **Document issue date:** when the current document was issued or composed.
- **Service period:** when the work or supply covered by the document occurred.
- **Payment date:** when money was received or paid, supported by payment
  evidence or an explicitly recorded confirmation. Confirmation is not bank
  reconciliation.

The app also has **Transaction date** and a booking date. Do not assume those
fields universally mean the payment date or change them to force a desired
period. Their recorded accounting meaning must be checked for the operation.
A sent-email date alone does not prove a document's issue date.

Intake compares these dates for a new income entry. An invoice issued after the
15th of the month following its service period end gets the non-blocking
`invoice_issue_deadline_missed` issue (RD 1619/2012 art. 11.1 for business
customers; the ledger cannot recognise a private individual, so every customer is
treated as a business). A corrective invoice (`correction_of`) is exempt from this
check, because art. 15.3 allows up to four years. Income dated, or with a service
period starting, before the earliest recorded business activity start gets the
blocking `income_before_activity_start` issue, which needs an explicit resolution
reason.
Outgoing invoice drafts report the same deadline check in `warnings`.

Names, addresses and identifiers may be supplemented from verified earlier
documents for the same party, after checking that they remain applicable.
Record which source supports each addition and any explicit confirmation.
Prefer the relevant current evidence over an outdated address. Conflicting
identities require resolution, not an automatic merge.

Do not carry forward another document's amount, number, issue date, service
period, payment date, contract reference or tax classification. An earlier
treatment can inform a review, but it does not approve the current transaction.

The original file remains evidence. Correcting the accounting record does not
edit that file, reissue an invoice or automatically establish fiscal-document
validity. Record any discrepancy and the source of the correction. Do not
request a second invoice merely because the file has an unexpected title;
identify the specific missing fact or document requirement and explain why it
is needed. If a corrected or additional source document is genuinely required,
keep its relationship to the original explicit.

For a reviewed non-EU service expense supported by an F6 accounting document,
a new supplier may have no tax identifier. Confirm the supplier's country and
the original's validity; do not invent an identifier. This follows
[RD 1619/2012, art. 2.4](https://www.boe.es/buscar/act.php?id=BOE-A-2012-14696#a2-2).
Posting and AEAT book-export readiness remain separate: export still requires
a primary source-backed foreign counterparty identity.

The expense list shows the original amount and currency when the EUR conversion
is not confirmed. Its exchange-rate note does not mean the source amount is
missing or include the unconverted amount in EUR totals.

For supported name corrections, see [Correcting a counterparty name](COUNTERPARTY_NAMES.md).
Other metadata is not necessarily editable through that action.

## Reviewing foreign electronic service invoices

An invoice from a foreign supplier does not by itself settle the IVA treatment.
Review the service and the evidence, rather than copying another invoice's
classification or treating a supplier's VAT line as automatically deductible.

1. Establish the supplier's place of establishment, the nature of the service,
   the recipient's business status, business purpose and business-use share.
   Check the issue date, service period and payment terms, including advance
   payments where relevant. Establish the applicable tax point; do not substitute
   upload or review time for it.
2. Check the effective ROI registration and VAT ID validity in VIES,
   and whether and when the VAT ID was communicated to the supplier. A personal
   NIF printed in a customer name is not proof of a validated VAT ID. A request
   for registration is not proof of its approval. Registration timing alone
   does not determine the whole treatment or change an actual business customer's
   taxable status.
3. Determine the place of supply, who accounts for IVA and any reporting duties
   from applicable primary sources. The [AEAT cross-border services guidance](https://sede.agenciatributaria.gob.es/Sede/iva/iva-operaciones-comercio-exterior/prestaciones-servicios.html)
   gives the general business-service rule. For electronic services, also check
   Regulation 282/2011 art. 18(2): the supplier's option to treat a customer without
   a communicated VAT ID as non-taxable is distinct from the recipient's status
   and obligations. The [European Commission explanatory notes, section 5](https://taxation-customs.ec.europa.eu/system/files/2016-09/explanatory_notes_2015_en.pdf)
   discuss this distinction and supplier correction; they are guidance, not
   binding law. Supplier billing policy explains a charge but does not establish
   the recipient's right to deduct it. Check the applicable invoicing rules,
   including the state of identification if an OSS scheme is used.
4. Decide IRPF cost and IVA independently. Separate supplier-charged IVA,
   self-assessed IVA where required, and amounts recoverable from the supplier.
   Distinguish permanently non-deductible IVA from a deduction merely deferred
   or not claimed: choosing zero IVA deduction does not automatically make the
   whole gross amount an IRPF expense. A later supplier refund or correction
   needs its own supported accounting adjustment, without a double deduction.
5. Preserve original amounts and currency. Verify the appropriate rate date,
   rate and provenance, then reconcile the EUR gross, base and quotas; see
   [Foreign-currency exchange rates](FX_RATES.md). Record the source facts, user
   confirmations, legal basis, chosen treatment and any remaining requirement.
   If a corrected invoice is needed, explain the exact defect and retain its
   relationship to the original.

These are separate accounting judgments, not separate posting controls. The
current expense wizard requires a completed, supported review before
**Confirm and post**; it does not post IRPF while leaving IVA unresolved. Keep
an unresolved case in its draft. Do not replace gross with net, suppress a tax
line or choose a false tax classification to bypass reconciliation.

Synthetic examples:

- A fictional cloud subscription has a supplier VAT line and confirmed business
  use, but the place of supply and responsibility for IVA are unresolved. The
  operator checks the applicable rules and billing evidence, then records the
  supported treatment or the specific remaining legal question and next action.
- A fictional EU software invoice says "reverse charge", but the relevant VAT
  ID and its validity date are unverified. The operator checks the evidence and
  identifies the remaining requirement; the printed wording alone does not
  establish the classification, deduction or readiness to post.

## When the workflow stops

| Situation | What it means | What happens next |
|---|---|---|
| OCR is unavailable or unreadable. | Extraction failed; this is not a tax-authority check. | Use the documented manual-original check in the expense wizard when the original is readable. Missing/unreadable files remain blockers; an operator can investigate the [OCR dependency](../../ops/docs/PROVISIONING.md#local-ocr-dependency). |
| A fact or accounting decision is missing. | The entry still needs internal confirmation. | The operator checks the original, applicable sources and existing confirmations, then records the decision or names the exact remaining requirement and next action. Ask the user only for an unresolved fact, with an explanation of its effect. Do not invent a value. |
| The transaction is approved but absent from posted totals. | Approval is saved, but posting has not happened. | The user or operator checks the posting preview, addresses any blocker and posts only the intended rows. |
| An unposted expense has incorrect data. | Its server draft can be edited before posting. | Correct the facts beside the original and record the reason; an earlier approval is invalidated. Posted data requires the separate correction procedure. |
| A save or posting response is lost. | The server may already have saved some or all of the work. | Reload first. The operator compares the actual status, current versions and saved decision before retrying only unfinished work. Keep intervening changes. |
| Posting succeeded but refresh or cleanup failed. | The accounting write may be complete even though follow-up work is not. | Check the saved transaction. Use **Retry follow-up** on the posted expense; ask an operator about a persistent cleanup problem. Do not treat this as an unposted entry. |
| A posted entry needs correction. | Posting is not a license to reopen and overwrite finalized data. | Ask the operator for the supported correction procedure, respecting period and snapshot restrictions. The read-only expense card is not an editor. |

An operator's update should say what is already saved, what remains and who
will do it. For example: "The details are saved. The entry still needs internal
confirmation of its accounting treatment; the operator will review it next."
"Posted in the application; nothing submitted to AEAT" describes a different,
completed step. Neither statement implies approval by a tax authority.

## IRPF assets and IVA investment goods

Expense review requires a separate **IVA purchase classification** choice.
`vat_investment_good=false` means a current purchase for IVA; `true` means an
IVA investment good. Neither choice establishes business use or the deductible
percentage. Confirm those facts and amounts independently.

An asset amortized for IRPF need not be an IVA investment good. In particular,
the IVA definition excludes goods valued below EUR 3,005.06. See
[AEAT's investment goods definition](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/manual-iva-2025/capitulo-05-deducciones-devoluciones/deducciones/regularizacion-deducciones-bienes-inversion/concepto-bienes-inversion.html).
Do not remove the IRPF asset link to change IVA boxes, or deduct an acquisition
again as a current IRPF expense when its cost is recognized through amortization.

New expense approvals require an explicit boolean in the review packet. Empty
legacy values stay null: existing calculations retain their previous asset-link
classification and report an unreviewed-classification warning. This fallback
is compatibility behavior, not tax approval. The warning is carried into the
annual IVA summary and AEAT book projection. Migration does not reclassify old
records or rewrite saved snapshots; stale packets must be prepared again.

Reviewed classification controls the current/investment input categories in
Modelo 303 and the corresponding Modelo 390 totals, plus `bien_inversion` in
the expense book. The IRPF asset and its amortization remain in the unified
asset register independently. The read-only expense card shows the saved choice
or that the IVA classification has not been reviewed.

## Modelo 347 and clients established abroad

The annual third-party report lists every person or entity with whom operations
exceeded 3,005.06 EUR in the calendar year (art. 33.1 RD 1065/2007). The client's
country does not exclude the relationship: the exclusions in art. 33.2 are specific
(operations for which no invoice had to be issued, goods imports and exports, and a
few others), and none of them covers services invoiced to a customer established
outside Spain or outside the EU. The Direccion General de Tributos confirmed this in
binding ruling V0516-19 (12 March 2019): a self-employed designer working for an
organisation established in Switzerland had to include those services in Modelo 347
once they exceeded the threshold.

Advisers frequently assume the opposite for non-EU clients. The obligation engine in
this toolkit therefore keeps foreign-established counterparties reportable and only
excludes intra-Community operators (reported in Modelo 349) and payments already
reported through withholding returns.

## Issuing your own invoices and the Verifactu timeline

Outgoing invoice drafts in this toolkit are a numbering and review aid. They are
not accompanied by a manufacturer's declaration of RRSIF conformity, and the
toolkit does not send invoice records to the AEAT. The draft workflow calculates
amounts and can link an externally issued PDF to an accounting transaction;
calling it a draft does not establish that it falls outside the SIF rules.

A draft and `invoice show` list `invoice_mentions` to add in the external channel;
they never change totals. `eu_service_income` for an EU customer with a VAT id
requires "Inversión del sujeto pasivo" (RD 1619/2012 art. 6.1.m); services
located outside Spain get the recommended, practice-based reference to art. 69
LIVA. `export` and `eu_goods_income` require the exempting provision (art.
6.1.j), and Spanish VAT charged in another currency must also be stated in EUR
(art. 12.1). When the tax code and customer country, VAT id or ROI status do not
settle the case, the result is status `unknown_review` instead of a guess:
`reverse_charge` for an unconfirmed EU customer, `place_of_supply_review` when the
customer country is Spain, unknown or conflicts with the tax code.

Templates and drafts accept the professional withholding presets 0, 700 and 1500
basis points (LIRPF art. 101.5, RIRPF art. 95.1), and only 0 for a client outside
Spain; record a client operating through a Spanish permanent establishment with
country ES. A draft may use 700 only when its issue year falls in the year of the
earliest recorded professional activity start (IAE section 2 or 3) or the two
following years. Such a draft always warns that the client must hold your signed
written notice, which the ledger does not record. The permanent 7% rates of RIRPF
art. 95.1 a-d and the Ceuta/Melilla reduction are not modelled. These checks run
when a template or draft is saved, so historical rows stay readable and a legacy
template can still be deactivated. The ledger cannot recognise a private
individual, who does not withhold; choose 0 for such a client yourself.

Current timeline for the Verifactu obligation (Real Decreto 1007/2023 as amended by
Real Decreto-ley 15/2025 of 2 December, BOE 3 December 2025):

- taxpayers subject to Impuesto sobre Sociedades: systems adapted by 1 January 2027;
- all other taxpayers, including autonomos under IRPF: by 1 July 2027;
- software vendors: since 29 July 2025.

The postponement changed the dates only; the technical requirements (record hash
chain, unalterability, QR code, optional submission to the AEAT) are unchanged. See
the AEAT notice on the extension:
https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/nota-informativa-ampliacion-plazo-adaptacion-facturacion.html

Whether a spreadsheet or template used to produce invoices counts as a SIF is a
question about its actual workflow, including subsequent processing of invoice
data. The [AEAT scope FAQ](https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/preguntas-frecuentes/cuestiones-generales-ambitos-aplicacion.html)
distinguishes basic spreadsheet invoicing from systems that also build accounting
books. Assess the distributed toolkit separately from a user's external template.
Resolve any uncertain producer classification before releasing affected invoicing
functionality; the later taxpayer deadlines do not defer a producer's obligation.
Do not describe a release as RRSIF compliant without the required implementation,
verification and manufacturer's declaration under [RD 1007/2023, article 13](https://www.boe.es/buscar/act.php?id=BOE-A-2023-24840).
Suppliers already issuing Verifactu invoices print a "QR tributario" and the text
"Factura verificable en la sede electronica de la AEAT" on them — such invoices
still import like any other document.
