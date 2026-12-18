"""Read-only projection of accounting work. Keys identify work, never its due date."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from .ledger_db import default_period_bounds
from .periodic_actions import build_periodic_actions
from .services.calendar import (
    _local_day,
    _references,
    _reta,
    _tax_events,
    tax_schedules,
)
from .tax_calendar import (
    build_period_schedule_events,
    obligation_has_confirmed_schedule,
)
from .tax_result_view import compact_tax_preview


@dataclass(frozen=True)
class Action:
    key: str
    title: str
    due: str | None
    path: str
    detail: str = ""
    outcome: str = "open"


def money(amount):
    return f"{Decimal(amount) / 100:.2f} €".replace(".", ",")


def quarter_label(period):
    if "-Q" not in period:
        return period
    year, n = period.split("-Q")
    return f"{('I', 'II', 'III', 'IV')[int(n) - 1]} квартал {year}"


def depreciation(db):
    groups = defaultdict(list)
    for row in db.connection.execute("""
        SELECT p.period_key, a.description, e.amount_minor, e.recognition_on,
            e.include_in_books, t.lifecycle_status, d.last_depreciable_on
        FROM amortization_entries e JOIN assets a USING(asset_id)
        JOIN asset_depreciation_plans plan USING(asset_id) JOIN periods p USING(period_id)
        LEFT JOIN transactions t ON t.transaction_id=e.recognition_transaction_id
        LEFT JOIN asset_disposals d USING(asset_id)
        WHERE e.recognition_on IS NOT NULL AND e.amount_minor>0 AND e.entry_kind='quarter_schedule'
        ORDER BY p.period_key,a.asset_id"""):
        groups[row["period_key"]].append(row)
    for period, rows in groups.items():
        valid = [
            r for r in rows if not r["last_depreciable_on"] or r["recognition_on"] <= r["last_depreciable_on"]
        ]
        pending = [
            r
            for r in valid
            if not (r["include_in_books"] and r["lifecycle_status"] in ("posted", "included_in_snapshot"))
        ]
        lines = []
        for i, r in enumerate(valid, 1):
            # Asset codes can embed invoice data. Only emit a generic equipment label.
            model = re.search(
                r"\b(MacBook (?:Pro|Air)(?: [0-9]{2})?|iPhone [0-9]{1,2}(?: Pro)?(?: Max)?|AirPods(?: Max| Pro)?|Xbox|iPad(?: Pro| Air)?)\b",
                r["description"] or "",
                re.IGNORECASE,
            )
            label = model[0] if model else f"Актив {i}"
            lines.append(f"{label}, {money(r['amount_minor'])}" + ("" if r in pending else " (проведено)"))
        lines.append("Итого " + money(sum(r["amount_minor"] for r in valid)))
        yield Action(
            "depreciation:" + period,
            f"Провести амортизацию техники за {quarter_label(period)} года",
            min((r["recognition_on"] for r in pending or valid), default=None),
            "/assets?period=" + period,
            "\n".join(lines),
            "open" if pending else "done" if valid else "cancelled",
        )


CASE_LABELS = {
    "receive": "Получить уведомление",
    "respond": "Ответить на обращение",
    "pay": "Проверить и оплатить",
    "decide_appeal": "Решить вопрос об обжаловании",
    "check_response": "Проверить ответ",
}


def government(db, start):
    groups = defaultdict(list)
    for r in db.connection.execute("""
        SELECT a.action_id,a.kind,a.due_on,a.confirmed,a.status,a.created_at,c.work_state,
               a.case_id,c.authority_code,c.opened_at,e.occurred_at
        FROM government_actions a JOIN aeat_cases c ON c.aeat_case_id=a.case_id
        LEFT JOIN government_case_events e ON e.event_id=a.correspondence_event_id
        ORDER BY a.action_id"""):
        code = r["authority_code"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", code):
            code = "Ведомство"
        state = (
            "cancelled"
            if r["status"] == "cancelled"
            else "done"
            if r["status"] == "completed" or r["work_state"] == "closed"
            else "open"
        )
        if r["kind"] == "check_response" and not r["due_on"] and r["created_at"] <= start:
            year = (_local_day(r["occurred_at"] or r["opened_at"]) or r["created_at"])[:4]
            groups[code, year].append(state)
            continue
        detail = "Срок требует проверки" if not r["confirmed"] else ""
        yield Action(
            "case:" + r["action_id"],
            f"{code} · {CASE_LABELS[r['kind']]}",
            r["due_on"],
            "/government-cases?" + urlencode({"case": r["case_id"]}),
            detail,
            state,
        )
    for (code, year), states in groups.items():
        count = states.count("open")
        yield Action(
            f"responses:{code}:{year}",
            f"{code} · Проверить ответы за {year} год",
            None,
            "/government-cases",
            f"Открытых проверок {count}",
            "open" if count else "done",
        )


STEPS = {
    "intake-close": "Собрать счета и расходы",
    "draft": "Подготовить декларации",
    "blockers": "Устранить препятствия для подачи",
    "internal": "Завершить проверку налогов",
    "cash": "Проверить средства для уплаты налогов",
    "direct-debit": "Проверить срок списания со счета",
    "evidence": "Сохранить подтверждения подачи",
}
PERIODIC = {
    "electronic_notifications_check": "Проверить уведомления AEAT, DEHú и Seguridad Social",
    "reta_contribution_funds_check": "Проверить средства для списания RETA",
    "period_backup_and_filed_confirmation": "Сохранить книги и сверить поданные декларации",
    "modelo303_q4_refund_choice": "Проверить выбор возврата IVA в Modelo 303",
    "modelo720_721_threshold_review": "Проверить пороги Modelo 720 и 721",
    "reta_base_change_window": "Проверить возможность изменения базы RETA",
}


def tax_actions(db, app, today, start):
    reference = tax_schedules(db)
    obligations = {(o["period_key"], o["obligation_code"]): o for o in db.list_obligations()}
    unknown = defaultdict(list)
    checkpoints = defaultdict(list)
    for e in _tax_events(db, today.isoformat(), app._load_cached_dashboard):
        kind, day = e["kind"], e["date"]
        if kind == "regime":
            yield Action(e["id"], "Проверить выбор налогового режима", day, "/calendar?date=" + day)
            continue
        if kind not in {"deadline", "pay"}:
            continue
        period, form = e["period"], e["form"]
        key = period, form
        ob = obligations.get(key, {})
        path = "/taxes?period=" + period if "-Q" in period else "/calendar" + ("?date=" + day if day else "")
        suffix = f"Modelo {form} · {quarter_label(period)}"
        if kind == "pay":
            paid = e["status"] in ("done", "zero")
            check = (
                (day is not None and day < today.isoformat())
                or e["status"] in ("overpaid", "verify")
                or e.get("estimate")
                or e["amount_minor"] is None
            )
            title = "Проверить оплату" if check else "Доплатить" if e["status"] == "partial" else "Оплатить"
            detail = (
                ""
                if e["amount_minor"] is None
                else ("Оценка " if e.get("estimate") else "Сумма ") + money(e["amount_minor"])
            )
            yield Action(
                f"payment:{period}:{form}", f"{title} {suffix}", day, path, detail, "done" if paid else "open"
            )
            continue
        if e["applicability"] == "unknown":
            if not ob and (not day or day < start[:10]):
                continue
            if (day or default_period_bounds(period)[1]) < start[:10] and not ob.get("due_on"):
                unknown[period[:4]].append(suffix)
            else:
                yield Action(f"classify:{period}:{form}", "Проверить обязанность подать " + suffix, day, path)
            continue
        status = "done" if e["status"] == "done" else "open"
        verb = (
            "Сверить подтверждение подачи"
            if ob.get("filing_status") == "filed"
            else "Проверить срок подачи"
            if e["status"] == "verify"
            else "Подать"
        )
        yield Action(f"filing:{period}:{form}", f"{verb} {suffix}", day, path, outcome=status)
        yield Action(
            f"classify:{period}:{form}", "Проверить обязанность подать " + suffix, day, path, outcome="done"
        )
        record = {**reference.get(key, {}), **ob, "due_on": day}
        if status == "open" and e["status"] == "pending" and obligation_has_confirmed_schedule(record):
            for step in build_period_schedule_events(
                period_key=period,
                period_ends_on=date.fromisoformat(default_period_bounds(period)[1]),
                obligations=[record],
            ):
                if step.kind in STEPS:
                    checkpoints[period, step.kind].append((step.event_date.isoformat(), form, path))
    for (period, kind), items in checkpoints.items():
        day, _, path = min(items)
        yield Action(
            f"prepare:{period}:{kind}",
            f"{STEPS[kind]} · {quarter_label(period)}",
            day,
            path,
            "Modelo " + ", ".join(sorted(v[1] for v in items)),
        )
    for (period, form), ob in obligations.items():
        if (
            ob["determination"] == "unknown"
            and ob["filing_status"] not in ("filed", "waived")
            and not ob.get("due_on")
            and (period, form) not in reference
        ):
            title = f"Modelo {form} · {quarter_label(period)}"
            if default_period_bounds(period)[1] < start[:10]:
                unknown[period[:4]].append(title)
            else:
                yield Action(
                    f"classify:{period}:{form}",
                    "Проверить обязанность подать " + title,
                    None,
                    "/taxes?period=" + period if "-Q" in period else "/calendar",
                )
        if ob["determination"] == "not_due" or ob["filing_status"] == "waived":
            for prefix in ("classify", "filing", "payment"):
                yield Action(
                    f"{prefix}:{period}:{form}",
                    f"Modelo {form} · {quarter_label(period)}",
                    None,
                    "/calendar",
                    outcome="cancelled",
                )
    for year, forms in unknown.items():
        yield Action(
            "classify:" + year,
            "Сверить налоговые обязательства за " + year + " год",
            None,
            "/calendar?date=" + year + "-12-31",
            "\n".join(sorted(forms)),
        )


def recurring(db, app, today, start):
    years = {r["calendar_year"] for r in _references()}
    years.update(
        int(r["statutory_due_on"][:4]) for r in db.list_tax_calendar_entries() if r.get("statutory_due_on")
    )
    last_year = max(years | {today.year})
    first = date.fromisoformat(start[:10])
    dates = [(first, date(last_year + 1, 1, 1))]
    months = {e["date"][:7]: e["date"] for e in _reta(db, dates) if e["kind"] == "reta"}
    tasks = {}
    for month, day in months.items():
        if day >= first.isoformat():
            tasks["reta:" + month] = Action(
                "reta:" + month,
                "Сверить списание RETA · " + month,
                day,
                "/calendar?date=" + day,
                "Расчетная дата",
            )
    for year in range(first.year, last_year + 1):
        for n in range(1, 5):
            period = f"{year}-Q{n}"
            end = default_period_bounds(period)[1]
            if not any(m[:4] == str(year) and (int(m[5:]) - 1) // 3 + 1 == n for m in months):
                continue
            for event in build_periodic_actions(
                period={"period_key": period, "ends_on": end},
                as_of=today,
                obligations=db.list_obligations_with_deadlines(period_key=period),
                calculations={"303": compact_tax_preview(app._load_cached_dashboard(period)).get("modelo303")}
                if n == 4
                else None,
            ):
                code, day = event["code"], event["due_on"]
                if (
                    day < first.isoformat()
                    or day[:7] not in months
                    and code not in {"period_backup_and_filed_confirmation", "modelo303_q4_refund_choice"}
                ):
                    continue
                tag = (
                    period
                    if code in {"period_backup_and_filed_confirmation", "modelo303_q4_refund_choice"}
                    else day[:7]
                )
                key = f"periodic:{code}:{tag}"
                tasks[key] = Action(key, PERIODIC[code] + " · " + tag, day, "/calendar?date=" + day)
    yield from tasks.values()


def review(db, app, today):
    for p in db.list_periods():
        period = p["period_key"]
        if not re.fullmatch(r"20\d\d-Q[1-4]", period) or p["starts_on"] > today.isoformat():
            continue
        data = app.dashboard(period)
        queue = data["posting_summary"]
        rates = max(0, data["missing_fx_count"] - data["missing_fx_blocked_count"])
        for kind, count, title, tab in (
            ("review", queue["needs_review"], "Проверить документы", ""),
            ("post", queue["ready"], "Провести проверенные документы", "&tab=posting"),
            ("blocked", queue["blocked"], "Разобрать заблокированные операции", "&tab=posting"),
            ("fx", rates, "Подтвердить валютные курсы", ""),
            ("issues", data["open_issue_count"], "Разобрать замечания к документам", "&tab=documents"),
        ):
            yield Action(
                f"documents:{period}:{kind}",
                title + " · " + quarter_label(period),
                None,
                "/review?period=" + period + tab,
                f"Осталось {count}",
                "open" if count else "done",
            )
        if p["status"] == "open" and (data["recent_transactions"] or db.list_obligations(period_key=period)):
            unavailable = all(
                data["tax_forms"].get(k, {}).get("display_state", "unavailable") == "unavailable"
                for k in ("modelo130", "modelo303")
            )
            yield Action(
                "calculate:" + period,
                "Рассчитать налоги · " + quarter_label(period),
                None,
                "/taxes?period=" + period,
                outcome="open" if unavailable else "done",
            )


def collect(db, app, today, start):
    actions = {}
    for source in (
        depreciation(db),
        government(db, start),
        tax_actions(db, app, today, start),
        recurring(db, app, today, start),
        review(db, app, today),
    ):
        for row in source:
            if row.key in actions and actions[row.key] != row:
                raise ValueError("Inconsistent action identity")
            actions[row.key] = row
    # Only retire a group when the ledger gives positive evidence about its members.
    for saved in db.connection.execute("SELECT action_json FROM google_task_links"):
        old = Action(**json.loads(saved[0]))
        if old.key in actions:
            current = actions[old.key]
            if current.outcome != "open":
                actions[old.key] = replace(old, detail=current.detail or old.detail, outcome=current.outcome)
            continue
        parts = old.key.split(":")
        if parts[0] == "periodic" and parts[1] == "modelo303_q4_refund_choice":
            ob = next(
                (r for r in db.list_obligations(period_key=parts[2]) if r["obligation_code"] == "303"), None
            )
            if ob and (ob["filing_status"] in ("filed", "waived") or ob["determination"] == "not_due"):
                actions[old.key] = replace(old, outcome="done")
        elif parts[0] == "prepare":
            forms = [r for r in db.list_obligations(period_key=parts[1]) if r["determination"] == "due"]
            if forms and all(
                actions.get("filing:" + parts[1] + ":" + r["obligation_code"], old).outcome
                in ("done", "cancelled")
                for r in forms
            ):
                actions[old.key] = replace(old, outcome="done")
        elif parts[0] == "responses":
            # The last undated item may have acquired its own deadline.
            actions[old.key] = replace(
                old, outcome="cancelled", detail="Для проверок назначены отдельные действия"
            )
        elif parts[0] == "classify" and len(parts) == 2:
            obligations = [o for o in db.list_obligations() if o["period_key"][:4] == parts[1]]
            if obligations and not any(
                o["determination"] == "unknown"
                and o["filing_status"] not in ("filed", "waived")
                and (o.get("due_on") or default_period_bounds(o["period_key"])[1]) < start[:10]
                for o in obligations
            ):
                actions[old.key] = replace(old, outcome="done")
        elif parts[0] == "calculate" and any(
            p["period_key"] == parts[1] and p["status"] == "closed" for p in db.list_periods()
        ):
            actions[old.key] = replace(old, outcome="done")
    return actions
