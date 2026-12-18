import json
from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from autonomo_taxes import google_tasks_client as client
from autonomo_taxes import google_tasks_sync as sync
from autonomo_taxes.cli import main
from autonomo_taxes.google_tasks_source import Action, collect, depreciation, government
from autonomo_taxes.ledger_db import LedgerDB
from autonomo_taxes.services.application import AccountingService, RuntimeConfig
from test_government_cases import action, create

CONFIG = client.Config(
    "list", "Synthetic", "https://private.invalid", "2026-01-01T00:00:00+01:00", Path("unused"), {}, True
)
ROW = Action("depreciation:2030-Q1", "Synthetic charge", "2030-03-31", "/assets?period=2030-Q1", "Sample")


class Fake:
    def __init__(self):
        self.items = {}
        self.writes = []

    def snapshot(self):
        return deepcopy(self.items)

    def get(self, task_id):
        return deepcopy(self.items[task_id])

    def create(self, fields):
        task_id = str(len(self.items) + 1)
        self.writes.append("insert")
        self.items[task_id] = {"id": task_id, "etag": "v1", **fields}
        return self.get(task_id)

    def update(self, task, fields):
        self.writes.append("patch")
        assert task["etag"] == self.items[task["id"]]["etag"]
        self.items[task["id"]].update(fields)
        return self.get(task["id"])


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "test.sqlite"
    with LedgerDB.initialize(path) as db:
        yield db, Fake(), AccountingService(RuntimeConfig(tmp_path, path, None, None, tmp_path))


def run(db, google, row=ROW, config=CONFIG, **kwargs):
    return sync.reconcile(db, config, google, {row.key: row}, **kwargs)["items"][0]


def test_preview_is_read_only_and_repeated_runs_are_noops(setup):
    db, google, _ = setup
    before = db.connection.total_changes
    assert run(db, google, preview=True)["operation"] == "create"
    assert db.connection.total_changes == before and not google.writes
    assert run(db, google)["operation"] == "create"
    assert run(db, google)["operation"] == "unchanged"
    google.items["1"]["notes"] = "Keep this note\n" + google.items["1"]["notes"]
    later = replace(ROW, due="2030-04-02", detail="New amount")
    assert run(db, google, later)["operation"] == "update"
    assert google.items["1"]["due"].startswith("2030-04-02")
    assert google.items["1"]["notes"].startswith("Keep this note")
    assert run(db, google, replace(later, outcome="done"))["operation"] == "complete"
    assert run(db, google, replace(later, outcome="done"))["operation"] == "unchanged"
    assert google.writes == ["insert", "patch", "patch"]
    assert google.items["1"]["status"] == "completed"


@pytest.mark.parametrize(
    "edit",
    [
        {"status": "completed"},
        {"deleted": True},
        {"title": "Manual"},
        {"due": "2031-02-01"},
        {"notes": "removed marker"},
    ],
)
def test_user_changes_are_not_overwritten(setup, edit):
    db, google, _ = setup
    run(db, google)
    google.items["1"].update(edit)
    assert run(db, google)["operation"] == "conflict"
    row = run(db, google)
    assert row["operation"] == "conflict"
    with pytest.raises(sync.SyncError, match="stale"):
        run(db, google, resolution={"key": ROW.key, "revision": 0, "choice": "restore"})
    run(db, google, resolution={"key": ROW.key, "revision": row["revision"], "choice": "keep"})
    assert run(db, google)["operation"] == "ignore"
    assert google.writes == ["insert"]


def test_bind_by_verified_id_and_resolve_ambiguous_match(setup):
    db, google, _ = setup
    google.create({"title": ROW.title, "notes": "Original", "status": "needsAction"})
    google.create({"title": ROW.title, "notes": "Another", "status": "completed", "hidden": True})
    assert len(run(db, google)["candidates"]) == 2
    decision = run(db, google, preview=True)
    run(
        db,
        google,
        resolution={"key": ROW.key, "revision": decision["revision"], "choice": "bind", "task_id": "1"},
    )
    assert google.items["1"]["notes"].startswith("Original")
    assert google.items["2"]["notes"] == "Another"
    assert run(db, google)["operation"] == "unchanged"
    assert len(google.items) == 2


def test_bootstrap_existing_never_duplicates_and_keeps_notes(setup):
    db, google, _ = setup
    google.create({"title": ROW.title, "notes": "Manual", "status": "needsAction"})
    config = replace(CONFIG, bindings={ROW.key: "1"})
    assert run(db, google, config=config)["operation"] == "update"
    assert google.items["1"]["notes"].startswith("Manual")
    assert run(db, google)["operation"] == "unchanged"
    assert google.writes == ["insert", "patch"]


@pytest.mark.parametrize("accepted", [True, False])
def test_lost_create_response_cannot_duplicate(setup, monkeypatch, accepted):
    db, google, _ = setup
    create = google.create

    def timeout(fields):
        if accepted:
            create(fields)
        raise sync.SyncError("unknown")

    monkeypatch.setattr(google, "create", timeout)
    with pytest.raises(sync.SyncError, match="unknown"):
        run(db, google)
    monkeypatch.setattr(google, "create", create)
    assert run(db, google)["operation"] == ("link" if accepted else "conflict")
    assert google.writes == (["insert"] if accepted else [])


def test_confirmed_cancellation_and_changed_deadline(setup):
    db, google, _ = setup
    run(db, google)
    assert run(db, google, replace(ROW, due=None))["operation"] == "update"
    assert google.items["1"]["due"] is None
    run(db, google, replace(ROW, outcome="cancelled"))
    assert google.items["1"]["status"] == "completed"
    assert "Отменено" in google.items["1"]["notes"]


def test_exclusive_run_and_retry_delay(setup, monkeypatch):
    db, google, app = setup
    monkeypatch.setattr(sync, "configuration", lambda app: CONFIG)
    monkeypatch.setattr(sync, "GoogleTasks", lambda config: google)
    monkeypatch.setattr(sync, "collect", lambda *a: {ROW.key: ROW})
    with sync.exclusive(db.path), pytest.raises(sync.SyncError, match="busy"):
        sync.execute(app, "sync")
    with (
        patch.object(google, "snapshot", side_effect=sync.SyncError("authorization")),
        pytest.raises(sync.SyncError),
    ):
        sync.execute(app, "sync")
    assert sync.execute(app, "status")["result"] == "authorization"
    assert sync.execute(app, "sync", scheduled=True) == {"deferred": True}
    assert sync.execute(app, "sync")["counts"] == {"create": 1}
    assert sync.execute(app, "status")["last_success"]


def test_migration_from_previous_schema_preserves_original_rows(tmp_path):
    path = tmp_path / "old.sqlite"
    with patch("autonomo_taxes.ledger_db.LATEST_SCHEMA_VERSION", 34), LedgerDB.initialize(path) as db:
        original = db.ensure_period("2032-Q1")
    with LedgerDB.open(path, apply_migrations=True) as db:
        assert original == db.list_periods()[0]
        assert db.connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.connection.execute("PRAGMA foreign_key_check").fetchall()
        assert sync.status(db, CONFIG)["linked"] == 0


def test_projection_grouping_and_dates(setup):
    db, _google, app = setup
    db.add_obligation(
        period_key="2026-Q4", obligation_code="130", filing_status="unknown", determination="due"
    )
    db.add_obligation(
        period_key="2023-Q2", obligation_code="303", filing_status="unknown", determination="unknown"
    )
    db.add_obligation(
        period_key="2023-Q3", obligation_code="303", filing_status="unknown", determination="unknown"
    )
    before = db.connection.total_changes
    projections = collect(db, app, date(2026, 12, 16), CONFIG.start)
    assert projections["filing:2026-Q4:130"].due == "2027-02-01"
    assert projections["prepare:2026-Q4:direct-debit"].due == "2027-01-27"
    assert projections["classify:2023"].detail.count("Modelo") == 2
    assert projections["payment:2026-Q4:130"].title.startswith("Проверить")
    assert db.connection.total_changes == before


def test_undated_checks_group_by_authority_and_individual_actions_stay_distinct(setup):
    from autonomo_taxes.government_cases import save_action

    db, _google, _app = setup
    for i in range(3):
        case = create(db, authority="AEAT", reference=f"test{i}")
        save_action(
            db,
            case["case_id"],
            {
                "kind": "check_response",
                "description": "Private",
                "confirmed": False,
                "expected_row_version": case["row_version"],
            },
            actor="test",
        )
    action(db, create(db))
    rows = list(government(db, "2099-01-01T00:00:00Z"))
    assert len(rows) == 2
    assert rows[-1].key == "responses:AEAT:2032" and "3" in rows[-1].detail
    assert "Private" not in repr(rows) and rows[0].due == "2032-04-08"


def test_group_depreciation_only_for_native_plan(setup):
    db, _, _ = setup
    for i in range(3):
        a = db.add_asset(
            asset_code=f"asset{i}",
            cost_minor=10000,
            currency="EUR",
            depreciation_method="linear",
            source_hash=f"example{i}",
        )
        entry = db.add_amortization_entry(
            asset_id=a["asset_id"],
            period_key="2030-Q1",
            amount_minor=400 + i,
            source_hash="schedule",
            include_in_books=False,
        )
        if i < 2:
            db.connection.execute(
                "INSERT INTO asset_depreciation_plans VALUES (?,?,?,?,?)",
                (a["asset_id"], "linear", "v1", "{}", "abc"),
            )
            db.connection.execute(
                "UPDATE amortization_entries SET recognition_on='2030-03-31' WHERE amortization_entry_id=?",
                (entry["amortization_entry_id"],),
            )
        db.connection.commit()
    (row,) = depreciation(db)
    assert row.key == ROW.key and row.due == ROW.due and "8.01".replace(".", ",") in row.detail


def test_pin_list_paginate_hidden_and_fail_closed(monkeypatch):
    api = object.__new__(client.GoogleTasks)
    api.config = CONFIG
    api.path = "/example"
    replies = iter(
        [
            {"id": "list", "title": "Synthetic"},
            {"items": [{"id": "first"}], "nextPageToken": "next"},
            {"items": [{"id": "second", "hidden": True}]},
        ]
    )

    def request(method, path, **options):
        if "params" in options:
            assert options["params"]["showHidden"] == "true"
            assert options["params"]["showCompleted"] == "true"
        return next(replies)

    monkeypatch.setattr(api, "request", request)
    assert set(api.snapshot()) == {"first", "second"}
    monkeypatch.setattr(api, "request", lambda *a, **kw: {"id": "other", "title": "Synthetic"})
    with pytest.raises(sync.SyncError, match="target"):
        api.snapshot()


def test_cli_status_disabled_without_network(setup, monkeypatch, capsys, tmp_path):
    db, _google, _app = setup
    monkeypatch.setattr(client, "CONFIG", tmp_path / "absent")
    assert main(["google-tasks", "status", "--db", str(db.path)]) == 0
    assert json.loads(capsys.readouterr().out) == {"configured": False}
    assert main(["google-tasks", "sync", "--db", str(db.path)]) == 1
    assert "google_tasks_configuration" in capsys.readouterr().err


def test_confirmed_restore_recreates_only_after_human_resolution(setup):
    db, google, _ = setup
    run(db, google)
    google.items["1"].update(deleted=True)
    run(db, google)
    report = run(db, google, preview=True)
    assert report["reason"] == "missing"
    run(db, google, resolution={"key": ROW.key, "revision": report["revision"], "choice": "restore"})
    assert run(db, google)["operation"] == "unchanged"
    assert google.writes == ["insert", "insert"]


def test_separate_scope_mode_and_database_pin(setup, tmp_path, monkeypatch):
    db, _, app = setup
    path = tmp_path / "settings.json"
    monkeypatch.setattr(client, "CONFIG", path)
    token = tmp_path / "grant.json"
    data = {
        "list_id": CONFIG.list_id,
        "list_name": CONFIG.list_name,
        "base_url": CONFIG.base_url,
        "token": str(token),
        "start": CONFIG.start,
        "database": str(db.path),
    }
    path.write_text(json.dumps(data))
    path.chmod(0o644)
    with pytest.raises(sync.SyncError, match="configuration"):
        client.configuration(app)
    path.chmod(0o600)
    config = client.configuration(app)
    assert not config.enabled
    with pytest.raises(sync.SyncError, match="disabled"):
        sync.execute(app, "sync")
    token.write_text(json.dumps({"scopes": ["unexpected"]}))
    token.chmod(0o600)
    with pytest.raises(sync.SyncError, match="authorization"):
        client.GoogleTasks(config)
    assert client.configuration(AccountingService(replace(app.config, public_demo=True))) is None
    data["database"] = str(tmp_path / "other.sqlite")
    path.write_text(json.dumps(data))
    assert client.configuration(app) is None


def test_pending_work_is_durable_on_provider_failure(setup, monkeypatch):
    _db, google, app = setup
    monkeypatch.setattr(sync, "configuration", lambda app: CONFIG)
    monkeypatch.setattr(sync, "GoogleTasks", lambda config: google)
    monkeypatch.setattr(sync, "collect", lambda *a: {ROW.key: ROW})
    with patch.object(google, "snapshot", side_effect=sync.SyncError("retry")), pytest.raises(sync.SyncError):
        sync.execute(app, "sync")
    assert sync.execute(app, "status")["pending"] == 1
    assert sync.execute(app, "sync")["counts"] == {"create": 1}
    assert sync.execute(app, "status")["pending"] == 0
    assert sync.execute(app, "sync")["counts"] == {"unchanged": 1}
    assert len(google.writes) == 1


@pytest.mark.parametrize(
    "code,reason", [(403, "authorization"), (412, "changed"), (429, "retry"), (503, "unknown")]
)
def test_transport_does_not_disclose_messages_or_retry_an_uncertain_insert(code, reason):
    from unittest.mock import Mock

    api = object.__new__(client.GoogleTasks)
    api.path = "/example"
    api.session = Mock()
    api.session.request.return_value.status_code = code
    with pytest.raises(sync.SyncError, match=reason):
        api.create({"title": "synthetic"})
    api.session.request.assert_called_once()
    assert api.session.request.call_args.kwargs["allow_redirects"] is False
