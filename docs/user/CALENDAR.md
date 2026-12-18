# Calendar

Open **Calendar** in the private application. Choose a quarter, month, week,
day or list. Select a date to see its events, or select an event to open its
details. The list supports a custom range of up to 3,660 days including both
dates. Search, filters and the selected date survive a reload. As with other
accounting pages, treat saved URLs containing search terms as private.

The totals cover the selected interval. Only linked, confirmed payments count
as cash. Document dates, depreciation, filing receipts and expected receipts
do not contribute. A document without a matching payment has an unknown
payment date. A missing EUR value is flagged and excluded from EUR totals.
Invoices issued through the invoice workflow show their outstanding balance
on the contractual payment date. A late invoice remains under **Needs attention**
even when viewing a different month.

The next 7 and 30 days start today in Madrid. A balance due can include a
marked working estimate. Unknown amounts are counted separately. The RETA
reminder uses recorded activity dates and a weekday approximation, without
a holiday calendar. Check the actual date and amount on the TGSS receipt.

The application bundles the [2026](../../reference/tax-calendars/2026.json)
and [2027](../../reference/tax-calendars/2027.json) calendars for supported
quarterly and annual forms. The [AEAT calendar](https://sede.agenciatributaria.gob.es/Sede/ayuda/calendario-contribuyente/calendario-contribuyente-2027.html)
uses the year of the deadline, so early 2027 includes returns for 2026.
The date for requesting direct debit can be earlier than the filing deadline.
Neither date confirms a payment. Review applicability, including the
[2027 regime options](https://sede.agenciatributaria.gob.es/Sede/ayuda/calendario-contribuyente/calendario-contribuyente-2027/novedades-ano.html),
before acting. The calendar does not change calculation rules.

Opening the calendar does not create periods or import records. The existing
CLI calendar import and ICS export remain separate. The authenticated read
endpoint accepts ISO dates at `GET /api/calendar?from=2027-01-01&to=2027-02-01`.
The upper bound is exclusive. Opening this view never sends reminders. Optional [Google Tasks delivery](ACCOUNT_SETTINGS.md#google-tasks) runs separately on the private server.
