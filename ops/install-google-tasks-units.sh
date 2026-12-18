#!/usr/bin/env bash
# Install only these two units. Activation follows the reviewed first import.
set -euo pipefail
umask 077
if [[ $# != 3 ]]; then
  echo 'Usage: install-google-tasks-units.sh RELEASE_ROOT PRIVATE_ROOT RUNTIME_ENV' >&2
  exit 2
fi
source_dir="$(cd "$(dirname "$0")" && pwd)"
units_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
python3 - "$source_dir" "$units_dir" "$1" "$2" "$3" <<'PY'
from pathlib import Path
import re
import sys
source, units, release, private, runtime = map(Path, sys.argv[1:])
for value in (release,private,runtime):
    if not value.is_absolute() or value != value.resolve() or not re.fullmatch(r'/[A-Za-z0-9_./-]+',str(value)):
        raise SystemExit("Expected canonical absolute paths without systemd specifiers")
if len(private.parts)<4 or not release.is_dir() or not private.is_dir() or not runtime.is_file():
    raise SystemExit("Check release root, private data directory and runtime file")
if runtime.stat().st_mode & 0o077:
    raise SystemExit("The runtime file must be private")
content=(source/'systemd/autonomo-google-tasks.service.template').read_text()
for key,value in {'RELEASE_ROOT':release,'PRIVATE_ROOT':private,'RUNTIME_ENV':runtime}.items():
    content=content.replace('@'+key+'@',str(value))
if '@' in content:
    raise SystemExit("Unresolved unit token")
units.mkdir(parents=True,exist_ok=True)
for name,text in (('autonomo-google-tasks.service',content),
                  ('autonomo-google-tasks.timer',(source/'systemd/autonomo-google-tasks.timer').read_text())):
    path=units/name
    if path.is_symlink() or (path.exists() and path.read_text()!=text):
        raise SystemExit("Existing unit differs, preserve and review it first")
    if not path.exists():
        with path.open('x') as out:
            out.write(text)
PY
systemctl --user daemon-reload
printf '%s\n' 'Google Tasks units installed without starting the timer.'
