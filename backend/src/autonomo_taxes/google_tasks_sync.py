"""One-way task delivery. Only the two integration tables are writable here."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .google_tasks_client import GoogleTasks, SyncError, configuration
from .google_tasks_source import Action, collect
from .ledger_db import open as open_db

MADRID = ZoneInfo("Europe/Madrid")
END = "[/NoAutonomo]"


def stamp():
    return datetime.now(UTC).isoformat()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def marker(key):
    return "[NoAutonomo:" + digest(key)[:32] + "]"


def managed(notes, key):
    tag = marker(key)
    if tag not in notes:
        return ""
    start = notes.index(tag)
    end = notes.find(END, start)
    if end < 0 or notes.count(tag) != 1:
        return "invalid"
    return notes[start : end + len(END)]


def fingerprint(task, key):
    return digest(
        json.dumps(
            [
                task.get("title"),
                (task.get("due") or "")[:10],
                task.get("status"),
                managed(task.get("notes", ""), key),
            ],
            ensure_ascii=False,
        )
    )


def desired(action, config, task):
    key = action.key
    old = task.get("notes", "")
    previous = managed(old, key)
    if previous == "invalid" or "[NoAutonomo:" in old and not previous:
        raise SyncError("notes")
    block = "\n".join(
        filter(
            None,
            [
                marker(key),
                action.detail,
                "Отменено в NoAutonomo" if action.outcome == "cancelled" else "",
                config.base_url + action.path,
                END,
            ],
        )
    )
    notes = old.replace(previous, block, 1) if previous else old + ("\n\n" if old else "") + block
    if len(notes) > 8192:
        raise SyncError("notes")
    return {
        "title": action.title,
        "notes": notes,
        "due": action.due + "T00:00:00.000Z" if action.due else None,
        "status": "needsAction" if action.outcome == "open" else "completed",
    }


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold().replace("ё", "е")))


def related(action, task):
    """Candidates are for review only. Never claim an unmarked task by its title."""
    title = normalize(task.get("title", ""))
    expected = normalize(action.title)
    if not title:
        return False
    if title == expected:
        return True
    when = (task.get("due") or "")[:10]
    interval = action.key.split(":")[-1]
    if re.fullmatch(r"\d{4}-\d{2}", interval) and when[:7] != interval:
        return False
    if action.key.startswith("depreciation:"):
        period = action.key.split(":")[1]
        return ("амортиз" in title or "amortiza" in title) and (
            when == action.due
            or period.lower() in task.get("title", "").lower()
            or normalize(action.title.split(" за ")[-1]).removesuffix(" года") in title
        )
    if action.key.startswith(("filing:", "payment:", "classify:")) and action.key.count(":") == 2:
        _, period, form = action.key.split(":")
        return form in title.split() and (
            bool(when and when == action.due) or period.lower() in task.get("title", "").lower()
        )
    if action.key.startswith("periodic:electronic_notifications_check:"):
        return "уведомлен" in title and ("aeat" in title or "deh" in title)
    if action.key.startswith("periodic:period_backup_and_filed_confirmation:"):
        return "книг" in title and bool(when and action.due and when[:7] == action.due[:7])
    if not when or when != action.due:
        return False
    return len(set(expected.split()) & set(title.split()) - {"за", "на", "и", "в", "года", "квартал"}) >= 2


@dataclass
class Decision:
    action: Action
    operation: str
    task: dict | None = None
    fields: dict | None = None
    reason: str = ""
    candidates: tuple = ()


def decide(action, config, link, tasks, owners, resolution=None):
    key = action.key
    state = link.get("state")
    override = (resolution or {}).get("choice")
    if state == "ignored" or override == "keep":
        return Decision(action, "ignore")
    task_id = link.get("task_id") or config.bindings.get(key)
    if override == "bind":
        task_id = resolution["task_id"]
    task = tasks.get(task_id)
    tag = marker(key)
    matches = [t for t in tasks.values() if not t.get("deleted") and tag in t.get("notes", "")]
    if (
        not task_id
        and not matches
        and not override
        and any(t.get("deleted") and tag in t.get("notes", "") for t in tasks.values())
    ):
        return Decision(action, "conflict", reason="missing")
    if len(matches) > 1 or (matches and task_id and matches[0]["id"] != task_id):
        return Decision(action, "conflict", reason="duplicate")
    if not task_id and matches:
        task = matches[0]
        task_id = task["id"]
    if override == "bind" and (not task_id or not task or task.get("deleted")):
        raise SyncError("stale")
    if task_id and (not task or task.get("deleted")):
        if override != "restore":
            return Decision(action, "conflict", reason="missing")
        task = None
    if task and (owners.get(task["id"], key) != key or task.get("assignmentInfo") or task.get("deleted")):
        return Decision(action, "conflict", reason="reserved")
    if (
        task
        and not override
        and not link.get("remote_hash")
        and link.get("intent_hash")
        and fingerprint(task, key) != link["intent_hash"]
    ):
        return Decision(action, "conflict", task, reason="manual")
    if not task and not override:
        candidates = tuple(
            {
                "id": t["id"],
                "title": t.get("title", ""),
                "due": (t.get("due") or "")[:10],
                "status": t.get("status"),
            }
            for t in tasks.values()
            if not t.get("deleted") and t["id"] not in owners and related(action, t)
        )
        if state == "creating" or link.get("reason") == "unknown":
            return Decision(action, "conflict", reason="unknown", candidates=candidates)
        if candidates or state == "conflict":
            return Decision(action, "conflict", reason=link.get("reason") or "match", candidates=candidates)
    if not task and action.outcome != "open":
        return Decision(action, "ignore")
    if task and override == "bind" and task.get("status") == "completed" and action.outcome == "open":
        raise SyncError("stale")
    if task and not override:
        current = fingerprint(task, key)
        if link.get("remote_hash") and current not in (link["remote_hash"], link.get("intent_hash")):
            return Decision(action, "conflict", task, reason="manual")
        if not link.get("remote_hash") and task.get("status") == "completed" and action.outcome == "open":
            return Decision(action, "conflict", task, reason="manual")
        if state == "conflict" and not (
            link.get("reason") == "unknown" and link.get("intent_hash") == current
        ):
            return Decision(action, "conflict", task, reason=link["reason"])
    try:
        fields = desired(action, config, task or {})
    except SyncError:
        return Decision(action, "conflict", task, reason="notes")
    if not task:
        return Decision(action, "create", fields={k: v for k, v in fields.items() if v is not None})
    if (
        not override
        and not link.get("remote_hash")
        and not link.get("intent_hash")
        and managed(task.get("notes", ""), key)
    ) and fingerprint(task, key) != fingerprint(fields, key):
        return Decision(action, "conflict", task, reason="manual")
    changed = {k: v for k, v in fields.items() if task.get(k) != v}
    if not changed:
        return Decision(action, "unchanged" if state == "synced" else "link", task)
    return Decision(action, "complete" if changed.get("status") == "completed" else "update", task, changed)


def links(db, config):
    rows = {r["action_key"]: dict(r) for r in db.connection.execute("SELECT * FROM google_task_links")}
    if any(r["list_id"] != config.list_id for r in rows.values()):
        raise SyncError("target")
    return rows


def save(db, config, action, state, task_id, remote_hash=None, intent=None, reason=""):
    with db.transaction():
        db.connection.execute(
            """INSERT INTO google_task_links
            (action_key,list_id,task_id,state,reason,action_json,remote_hash,intent_hash,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(action_key) DO UPDATE SET
            task_id=excluded.task_id,state=excluded.state,reason=excluded.reason,
            action_json=excluded.action_json,remote_hash=excluded.remote_hash,intent_hash=excluded.intent_hash,
            revision=revision+1,updated_at=excluded.updated_at""",
            (
                action.key,
                config.list_id,
                task_id,
                state,
                reason,
                json.dumps(asdict(action), ensure_ascii=False),
                remote_hash,
                intent,
                stamp(),
            ),
        )


def deliver(db, config, client, decision, link):
    action, task, op = decision.action, decision.task, decision.operation
    task_id = task["id"] if task else link.get("task_id")
    old_hash = link.get("remote_hash")
    if op == "unchanged" or (op == "ignore" and link.get("state") == "ignored"):
        return
    if op == "ignore":
        save(db, config, action, "ignored", task_id, old_hash)
        return
    if op == "conflict":
        if decision.reason == "reserved":
            task_id = link.get("task_id")
        if link.get("state") != "conflict" or link.get("reason") != decision.reason:
            save(
                db,
                config,
                action,
                "conflict",
                task_id,
                old_hash,
                link.get("intent_hash"),
                reason=decision.reason,
            )
        return
    if op == "link":
        save(db, config, action, "synced", task_id, fingerprint(task, action.key))
        return
    expected = fingerprint({**(task or {}), **decision.fields}, action.key)
    creating = op == "create"
    if creating:
        task_id = None
    elif task:
        old_hash = fingerprint(task, action.key)
    # Commit the intent before network I/O. An interrupted insert must not be replayed blindly.
    save(db, config, action, "creating" if creating else "pending", task_id, old_hash, expected)
    try:
        if creating:
            result = client.create(decision.fields)
            task_id = result.get("id")
            if not task_id:
                raise SyncError("unknown")
            save(db, config, action, "pending", task_id, None, expected)
        else:
            client.update(task, decision.fields)
        actual = client.get(task_id)
        if (
            actual.get("id") != task_id
            or actual.get("deleted")
            or fingerprint(actual, action.key) != expected
            or any(actual.get(k) != v for k, v in decision.fields.items())
        ):
            raise SyncError("changed")
    except SyncError as exc:
        reason = str(exc)
        state = "conflict" if reason in ("changed", "unknown", "request") else "pending"
        save(db, config, action, state, task_id, old_hash, expected, reason)
        raise
    save(db, config, action, "synced", task_id, expected)


def enqueue(db, config, actions):
    """Persist outstanding work even if authorization or listing fails."""
    saved = links(db, config)
    with db.transaction():
        for key, a in actions.items():
            previous = saved.get(key)
            if not previous and a.outcome == "open":
                save(db, config, a, "pending", config.bindings.get(key))
            elif (
                previous
                and previous["state"] == "synced"
                and json.loads(previous["action_json"]) != asdict(a)
            ):
                save(db, config, a, "pending", previous["task_id"], previous["remote_hash"])


def reconcile(db, config, client, actions, *, preview=False, resolution=None):
    saved = links(db, config)
    if resolution:
        key = resolution.get("key")
        if (
            not isinstance(key, str)
            or key not in saved
            or saved[key]["state"] != "conflict"
            or resolution.get("revision") != saved[key]["revision"]
            or resolution.get("choice") not in ("keep", "restore", "bind")
            or (resolution["choice"] == "bind" and not isinstance(resolution.get("task_id"), str))
        ):
            raise SyncError("stale")
    remote = client.snapshot()
    owners = {r["task_id"]: key for key, r in saved.items() if r["task_id"]}
    for key, task_id in config.bindings.items():
        if key not in saved and task_id in owners and owners[task_id] != key:
            raise SyncError("target")
        if key not in saved:
            owners[task_id] = key
    result = []
    for key, action in sorted(actions.items()):
        link = saved.get(key, {})
        if resolution and key != resolution["key"]:
            continue
        if not link and action.outcome != "open":
            continue
        d = decide(action, config, link, remote, owners, resolution)
        if resolution and d.operation == "conflict":
            raise SyncError("stale")
        result.append(
            {
                "key": key,
                "title": action.title,
                "due": action.due,
                "path": action.path,
                "operation": d.operation,
                "reason": d.reason,
                "revision": link.get("revision", 0),
                "candidates": d.candidates,
                "task_id": link.get("task_id") or config.bindings.get(key),
            }
        )
        if not preview:
            try:
                deliver(db, config, client, d, link)
            except SyncError as exc:
                if str(exc) not in {"changed", "request"}:
                    raise
                result[-1].update(operation="conflict", reason=str(exc))
    if resolution and not result:
        raise SyncError("stale")
    return {"counts": dict(Counter(r["operation"] for r in result)), "items": result}


@contextmanager
def exclusive(path):
    # All writers (HTTP and timer) take the same advisory lock, including resolution.
    import fcntl

    # Do not flock the ledger itself. On macOS that interferes with SQLite locks.
    fd = os.open(path.resolve().parent, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SyncError("busy") from None
        yield
    finally:
        os.close(fd)


def status(db, config):
    saved = links(db, config)
    last = db.connection.execute("SELECT * FROM google_task_runs ORDER BY run_id DESC LIMIT 1").fetchone()
    success = db.connection.execute(
        "SELECT MAX(finished_at) FROM google_task_runs WHERE result='ok'"
    ).fetchone()[0]
    counts = Counter(r["state"] for r in saved.values())
    return {
        "configured": True,
        "enabled": config.enabled,
        "list": config.list_name,
        "last_success": success,
        "result": last["result"] if last else "never",
        "linked": counts["synced"],
        "pending": counts["creating"] + counts["pending"],
        "conflicts": counts["conflict"],
        "ignored": counts["ignored"],
    }


def execute(app, op, payload=None, *, scheduled=False):
    config = configuration(app)
    if not config:
        if op == "status":
            return {"configured": False}
        raise SyncError("configuration")
    if op not in ("status", "preview", "sync", "resolve") or (op == "resolve" and not payload):
        raise SyncError("request")
    write = op in ("sync", "resolve")
    if write and not config.enabled:
        raise SyncError("disabled")
    with open_db(app.config.database, read_only=not write) as db:
        if op == "status":
            return status(db, config)
        with exclusive(app.config.database):
            c = db.connection
            if scheduled:
                last = c.execute(
                    "SELECT retry_at FROM google_task_runs ORDER BY run_id DESC LIMIT 1"
                ).fetchone()
                if last and last[0] and last[0] > stamp():
                    return {"deferred": True}
            if write:
                with db.transaction():
                    run = c.execute(
                        "INSERT INTO google_task_runs(started_at,result) VALUES(?,'running')", (stamp(),)
                    ).lastrowid
            try:
                now = datetime.now(MADRID)
                c.execute("BEGIN")
                try:
                    actions = collect(db, app, now.date(), config.start)
                finally:
                    c.rollback()
                if op == "sync":
                    enqueue(db, config, actions)
                result = reconcile(
                    db,
                    config,
                    GoogleTasks(config),
                    actions,
                    preview=not write,
                    resolution=payload if op == "resolve" else None,
                )
            except Exception as exc:  # noqa: BLE001 - record failures without leaking the provider payload
                reason = str(exc) if isinstance(exc, SyncError) else "internal"
                if write:
                    failures = c.execute(
                        "SELECT count(*) FROM (SELECT result FROM google_task_runs WHERE run_id<? ORDER BY run_id DESC LIMIT 4) WHERE result<>'ok'",
                        (run,),
                    ).fetchone()[0]
                    retry = datetime.now(UTC) + timedelta(minutes=min(240, 15 * 2**failures))
                    with db.transaction():
                        c.execute(
                            "UPDATE google_task_runs SET result=?,finished_at=?,retry_at=? WHERE run_id=?",
                            (reason, stamp(), retry.isoformat(), run),
                        )
                raise SyncError(reason) from None
            if write:
                with db.transaction():
                    c.execute(
                        "UPDATE google_task_runs SET result='ok',finished_at=?,counts=? WHERE run_id=?",
                        (stamp(), json.dumps(result["counts"]), run),
                    )
            return result
