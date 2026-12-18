# Private Google Tasks delivery

The integration is off by default. It requires the private service and schema 35.
The public demo has no task endpoints or timer. This is separate from Calendar,
Drive, Picker and SMTP. The server never uses the operator's Codex grant.

## Before release

Follow [production operations](README.md) for a reviewed release, a verified
backup, migration and rollback. Rehearse on an isolated copy without a live
Tasks token. Keep the timer off during maintenance and restoration. Migration
adds only `google_task_links` and `google_task_runs`. Before downgrading, retain
the link registry privately and follow the cross-schema recovery procedure.
A restored database can be older than Google. Preview and reconcile its
identities with the live list before reactivating delivery.

## Separate grant

Use an approved Google Cloud project with the Tasks API enabled and a dedicated
Desktop app OAuth client. The operator must authorize the target account.
Use a client suitable for unattended operation and monitor grant expiry.
[Google's Tasks scope](https://developers.google.com/workspace/tasks/auth)
permits access across the account. The application pins a single list and
checks both its ID and name on every pass.

Run the following on a trusted workstation with the backend dependencies
installed. Use a private directory outside the repository. Do not copy tokens
from another integration. Keep the desktop client and resulting refresh token
out of Git, logs, browser storage and application backups.

```bash
umask 077
python3 scripts/imports/authorize_google_tasks.py \
  --client-secret "$desktop_client" --token-out "$new_token_file"
```

Transfer the new file privately over verified SSH as the service user, without
printing it. Use a new path, a directory with mode 0700 and a file with mode
0600. Reauthorization uses a fresh file and a reviewed switch of the token
path. Do not edit the existing Drive credentials.

## Pin the destination

Create `~/.config/autonomo-tax/google-tasks.json` for the service user, mode
0600, outside the private root. Example values below are placeholders.

```json
{
  "database": "/private/ledger/autonomo.sqlite",
  "list_id": "selected-list-id",
  "list_name": "Selected list",
  "base_url": "https://private.example.invalid",
  "start": "2030-01-02T09:00:00+01:00",
  "token": "/private/config/tasks-grant.json",
  "bindings": {"depreciation:2030-Q1": "verified-existing-task-id"},
  "enabled": false
}
```

Use the actual absolute live database path and the private HTTPS origin
without a path. Freeze the initial Madrid timestamp across releases. It
distinguishes imported undated correspondence from new actions. Use the exact
list ID and name from a verified operator listing. Put only independently
verified pre-existing action and task pairs in `bindings`. Never publish
these IDs. Leave this mapping empty when no matches have been reviewed.

## Preview and activation

Use the installed service environment wrapper and the active release's
`autonomo-tax`. Keep reports private. The preview authenticates and reads all
pages including hidden, completed and deleted tasks. It writes neither ledger
nor Google data. Review the counts, dates, associations and conflicts with
the operator before enabling writes.

```bash
cli="$release_root/current/.venv/bin/autonomo-tax"
"$run" -- "$cli" google-tasks status
"$run" -- "$cli" google-tasks preview
```

After release and delivery approval set `enabled` to true. Run the initial
sync, then check an immediate second pass. Unchanged input must produce no
new inserts or patches. Check dates, links, notes and counts in the actual
list. Never exercise synthetic writes in a live list.

```bash
"$run" -- "$cli" google-tasks sync
"$run" -- "$cli" google-tasks sync
"$run" -- "$cli" google-tasks status
"$release_root/current/ops/install-google-tasks-units.sh" "$release_root" "$private_root" "$runtime_env"
systemctl --user enable --now autonomo-google-tasks.timer
systemctl --user list-timers --all autonomo-google-tasks.timer
```

The installer only renders the two units. Confirm the next scheduled run in
the service journal and the application. Each quarter hour the worker performs
a full reconciliation, including the daily check. A persistent timer catches
up after downtime. Scheduled failures back off up to four hours. The worker
prints only counts and sanitized errors. Disable the timer and set
`enabled` to false before suspending delivery. This retains links and tasks.

## Conflicts and recovery

The authenticated settings page uses `GET /api/google-tasks/status` and
same-origin JSON POSTs to `/api/google-tasks/preview`, `/api/google-tasks/sync`
and `/api/google-tasks/resolve`. Preview and sync take an empty object.
For CLI resolution use `google-tasks resolve --input FILE` with the key and
revision from the latest preview and one explicit decision:

```json
{"key":"depreciation:2030-Q1","revision":2,"choice":"bind","task_id":"reviewed-id"}
```

- `bind` selects an existing task on this list. Verify its period, action,
  status and date before linking. Never use an unrelated or assigned task.
- `keep` suspends delivery for this action and preserves the user's version.
- `restore` explicitly applies the ledger version and can recreate a missing
  task. For an uncertain insert, first search Google for the original.
  If found, bind it. A timeout is not proof that creation failed.

Actions retain their source identity across title, amount and due date changes.
The worker records intent before remote writes and checks the result by ID.
It compares only managed fields and preserves free text outside the managed
notes block. Do not remove block markers. Conflicts never modify accounting.
If a list was renamed or access was revoked, verify the intended account and
list first. Do not clear the registry to bypass a mismatch.
