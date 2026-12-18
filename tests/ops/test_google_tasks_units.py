import os
import subprocess
from pathlib import Path


def test_private_timer_is_installed_but_not_started(tmp_path):
    root = Path(__file__).resolve().parents[2]
    work = tmp_path.resolve()
    runtime = work / "runtime.env"
    runtime.write_text("")
    runtime.chmod(0o600)
    systemctl = work / "systemctl"
    systemctl.write_text('#!/bin/sh\necho "$@" >> "$XDG_CONFIG_HOME/commands"\n')
    systemctl.chmod(0o700)
    env = {**os.environ, "PATH": str(work) + os.pathsep + os.environ["PATH"], "XDG_CONFIG_HOME": str(work)}
    command = ["bash", str(root / "ops/install-google-tasks-units.sh"), work, work, runtime]
    subprocess.run(command, check=True, env=env)
    assert (work / "commands").read_text() == "--user daemon-reload\n"
    units = work / "systemd/user"
    service = (units / "autonomo-google-tasks.service").read_text()
    assert "google-tasks sync --scheduled" in service and "@" not in service
    assert "Persistent=true" in (units / "autonomo-google-tasks.timer").read_text()
    runtime.chmod(0o644)
    assert subprocess.run(command, env=env, check=False).returncode != 0
