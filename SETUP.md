# Local setup

Install the application on your own computer and create a fresh local ledger.
For an existing server installation, follow [Operations](ops/docs/README.md).
Return to the [project overview](README.md) for an introduction to the application.

## First run with example invoices (macOS/Linux)

Install the command-line toolkit on a computer with Git and Python 3.11 or
newer. The public application repository contains the whole example. From a
directory where you keep source code, run:

```sh
git clone https://github.com/svonidze/noautonomo-app.git
cd noautonomo-app
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ./backend
autonomo-tax --help
example_dir="$(mktemp -d)/ledger"
AUTONOMO_EXAMPLE_DIR="$example_dir" python docs/examples/agent_workflow.py
```

This path was tested on macOS 26.6.2 with Python 3.13.18 in a fresh virtual
environment. Installation downloads Python packages. The exercise then runs
locally on invented sample invoices and needs no API key, subscription, paid
hosting, Node or OCR. If you choose a hosted AI assistant for your own
workflow, its provider can receive the prompts, file contents and tool output
you share with it. Its subscription or usage charges depend on the provider.
External AI costs have not been measured for this guide.

### Read the result

Open `income.csv` and `expense.csv` under `$example_dir/books`. Amounts in
columns ending in `_minor` are euro cents. The example checks the exported
rows against these reviewed decisions:

| Document | Income base | Deductible expense (IRPF) | Deductible input IVA |
| --- | ---: | ---: | ---: |
| SYN-INCOME, €100 service | €100 | — | — |
| SYN-EXPENSE, €121 purchase | — | €100 | €21 |
| SYN-EQUIPMENT, €121 purchase | — | €0 | €21 |
| AMORT-…, equipment depreciation | — | €100 | €0 |

The sale is an ordinary business-to-business service supplied to a US
business at its US establishment. The fixture applies the general
place-of-supply rule and charges €0 Spanish IVA. Both purchases assume full
business use and full IVA deductibility, so each €121 invoice consists of a
€100 base plus €21 IVA. The equipment is one new €100 unit, the only such
purchase in the exercise. The example elects immediate depreciation, so its
cost appears once as depreciation. The final output reports 10000 income-base
cents, 20000 deductible-expense cents and 4200 deductible-IVA cents.
See [VAT Act, articles 69, 90 and 92–97](https://www.boe.es/buscar/act.php?id=BOE-A-1992-28740),
[AEAT guidance on depreciation of new low-value equipment](https://sede.agenciatributaria.gob.es/Sede/ayuda/manuales-videos-folletos/manuales-practicos/irpf-2025/c07-rendimientos-actividades-economicas-estimacion-directa/fase-1-determinacion-rendimiento-neto/amortizaciones-dotaciones-ejercicio-fiscalmente-deducibles/supuestos-libertad-amortizacion/libertad-amortizacion-supuestos-contemplados-articulo-12_3.html)
and [IRPF book rules, articles 2–4 and 6](https://www.boe.es/buscar/act.php?id=BOE-A-2019-10487).

To trace a row, copy its `transaction_id` into the command below. Compare its
document number and tax treatment with the generated original (for example
`$example_dir/SYN-EXPENSE.pdf`) and the reviewed decision in the
`request-*.json` files in the same directory.

```sh
autonomo-tax --config "$example_dir/config.json" transactions show TRANSACTION_ID
```

The public [demo](https://noautonomo.ai/demo/) lets you browse preloaded
examples. This exercise creates its own example books. For a first result on
your own data, start a separate private ledger as described below, enter your
registration details and [review and post one actual invoice](docs/user/ACCOUNTING_WORKFLOW.md).
Check the posted entry against your original and export the applicable quarter
with `autonomo-tax books build --period YYYY-QN --out-dir NEW_PRIVATE_DIRECTORY`.
Keep your documents, decisions and exports in your private storage. Share
invented examples in community chats.

## Requirements and installation

Python 3.11 or newer is required. The core toolkit installs with `python -m pip
install -e ./backend` and needs no Node or UI package. To use the optional browser
interface from source, build with Node 24.20.0 and npm 11.19.0
(see `frontend/.nvmrc`), then install both packages below. Prebuilt matching
`spain-autonomo-taxes` and `spain-autonomo-taxes-ui` wheels need no Node at runtime.

Run the installation commands from the repository root. First create and
activate a virtual environment.

On macOS/Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Then build the interface before installing the paired Python packages (both platforms):

```sh
npm --prefix frontend ci --include=dev --no-audit --no-fund
npm --prefix frontend run build
python -m pip install -e ./backend -e ./packages/ui
```

Image intake also requires the local Tesseract executable and its English model.
See [Local OCR dependency](ops/docs/PROVISIONING.md#local-ocr-dependency) for
provisioning and verification. Documents are not sent to an external OCR service.

### Private paths and configuration

Runtime data defaults to an OS-local private directory outside the repository:

| Platform | Default private root |
| --- | --- |
| Windows | `%LOCALAPPDATA%\spain-autonomo-taxes` (falls back to the user's `AppData\Local`) |
| macOS/Linux | `$XDG_DATA_HOME/spain-autonomo-taxes`, or `~/.local/share/spain-autonomo-taxes` when `XDG_DATA_HOME` is unset or not absolute |

To use a different location, set an absolute path before running any command:

```sh
export AUTONOMO_PRIVATE_ROOT="$HOME/.local/share/autonomo-local-ledger"
```

On Windows PowerShell:

```powershell
$env:AUTONOMO_PRIVATE_ROOT = "D:\private\spain-autonomo-taxes"
```

A configuration file is optional for local use. Without one, the application
uses `autonomo.sqlite`, `inbox/`, `evidence/` and `cache/` inside the private root.
For custom paths or integrations, copy [the configuration example](examples/config/example.yaml)
to `config.yaml` inside that root and replace every placeholder with a local
value. Relative paths in the private config are resolved from that config file's
directory.

The example includes `trusted_proxy_mode: tailscale_serve` and
`allowed_tailscale_logins` for a separately provisioned Tailscale service. Omit
these settings for direct local access; follow [provisioning](ops/docs/PROVISIONING.md)
and [operations](ops/docs/README.md) for remote service setup.

Configuration precedence is explicit `--config`, then `AUTONOMO_PRIVATE_ROOT`, then the OS-local default. A repository-local `.local/config.yaml` is supported only as a warned migration fallback.

### Start a fresh local ledger

Check the installed entrypoints:

```sh
autonomo-tax --help
autonomo-web --help
```

After selecting an empty private root, initialize a new database and start the
interface:

```sh
autonomo-tax db init
autonomo-web
```

Open [the local interface](http://127.0.0.1:8765). The server accepts only loopback
hosts; use `--port <port>` if the default port is occupied. Set up taxpayer details
in [Account settings](docs/user/ACCOUNT_SETTINGS.md), then follow the
[accounting workflow](docs/user/ACCOUNTING_WORKFLOW.md).

The web service requires an existing database and does not automatically upgrade
it. For an existing operational database, use the reviewed migration procedure in
[Operations](ops/docs/README.md), with verified backups, rather than treating
`db init` as an upgrade command.

## Private data boundary

These paths and file types are prohibited from Git:

- `data/`, `runs/`, `evidence/`, `.local/`, `.omx/`, `tmp/`, and browser-session directories;
- SQLite databases, source documents, exports, archives, logs, private keys, and environment files;
- real names, identity or tax numbers, addresses, contact details, financial records, Drive links, and credentials.

Keep private configuration and runtime data in the private root. The default deployment uses private server files. Production runtime secrets may optionally use the [SOPS + age control plane](ops/sops/README.md): only SOPS ciphertext is committed to the dedicated private `spain-autonomo-taxes-secrets` repository, while age identities and SSH deploy keys remain outside every Git repository. Plaintext secrets, environment files, credentials, and operational data remain prohibited in this code repository.

### Moving older private data

For a one-time migration from an older worktree-local layout:

```powershell
python ops/maintenance/migrate_private_root.py `
  --source-root C:\path\to\project `
  --target-root "$env:LOCALAPPDATA\spain-autonomo-taxes"
```

The migration copies files, verifies SHA-256 hashes, and transactionally rewrites supported SQLite evidence paths. It does not delete the source data.

## Outbound network use

Tax calculations use the local ledger. Review and configured integrations can
contact external services:

- **ECB:** guided review of a foreign-currency transaction requests the daily
  reference-rate CSV for the currency and a seven-day date window. No amount,
  counterparty, document, identifier or local record is sent. If the service is
  unavailable, the review offers documented settlement evidence instead; there
  is no setting that disables the lookup. Manual rates labeled as ECB or Banco
  de España also trigger a reference check; see [Foreign-currency exchange rates](docs/user/FX_RATES.md).
- **VIES:** the counterparty check runs only with `--confirm-network-to-vies`.
  It sends the customer's country and VAT number, plus your own VAT number when
  `--requester-vat` is supplied. The application never checks VIES automatically;
  see [VIES checks](docs/user/VIES_CHECK.md) for the disclosure and saved evidence.
- **Configured integrations:** Google Drive intake and storage exchange document
  bytes and metadata with Google. Remote evidence replicas and backup jobs
  transfer documents or private-root archives to their configured storage
  destinations. Follow
  [provisioning](ops/docs/PROVISIONING.md) and [disaster recovery](ops/docs/DISASTER_RECOVERY.md)
  for provider setup, backup coverage and verification.

## Backups and further checks

Private-root backups do not automatically include credentials stored elsewhere,
such as `~/.config`. Verify their independent recovery copy before relying on a
server-loss recovery plan. Follow [Disaster recovery](ops/docs/DISASTER_RECOVERY.md)
for backup coverage and restore verification.

For development and testing, use [Frontend development and verification](docs/development/UI_DEVELOPMENT.md).
For repository privacy rules and the checks to run before committing or sharing,
use [Privacy and repository boundary](docs/development/PRIVACY.md).
