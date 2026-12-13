"""deploy-ssh.sh survives a dropped SSH connection (#240 — quality program from
the subscription, part 240.9 G).

Before the fix the deploy ran inside the SSH session: a connection drop during
the ~30 s swap killed the script after `docker compose up` had stopped the old
container, so the service stayed down and the rollback never ran. These tests
stub git/docker and kill the SSH-side process mid-deploy; the deploy must still
finish (or roll back) and leave its exit code behind.

Linux only (setsid, flock, tail --pid): runs in deploy-script-test.yml.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy-ssh.sh"
SHA = "a" * 40
PREV = "b" * 40

STUB_GIT = f"""#!/usr/bin/env bash
# -C <repo> <subcommand> ...
shift 2
case "$1" in
  rev-parse) cat "$STATE/head" 2>/dev/null || echo {PREV} ;;
  checkout) echo "${{@: -1}}" > "$STATE/head" ;;
  *) exit 0 ;;
esac
"""

# `up` sleeps so the test can cut the connection mid-swap; health is read from
# $STATE/health so a test can make the new version fail its check.
STUB_DOCKER = """#!/usr/bin/env bash
echo "docker $*" >> "$STATE/docker.log"
case "$*" in
  *" up "*) sleep "${UP_SLEEP:-0}" ;;
  *" ps -q "*) echo cid ;;
  *" ps --status"*) ;;
  inspect*) cat "$STATE/health" ;;
esac
exit 0
"""


def _env(tmp: Path, **extra: str) -> dict[str, str]:
    stubs = tmp / "bin"
    stubs.mkdir(exist_ok=True)
    for name, body in {"git": STUB_GIT, "docker": STUB_DOCKER}.items():
        p = stubs / name
        p.write_text(body)
        p.chmod(0o755)
    (tmp / "repo" / "infra" / "hetzner").mkdir(parents=True, exist_ok=True)
    (tmp / "health").write_text("healthy\n")
    return {
        **os.environ,
        "PATH": f"{stubs}:{os.environ['PATH']}",
        "STATE": str(tmp),
        "TRUBBO_REPO": str(tmp / "repo"),
        "TRUBBO_DEPLOY_LOCK": str(tmp / "deploy.lock"),
        "TRUBBO_DEPLOY_LOG_DIR": str(tmp / "logs"),
        "SSH_ORIGINAL_COMMAND": f"deploy {SHA} quiz-agent",
        **extra,
    }


def _wait_for_rc(tmp: Path, timeout: float = 30) -> tuple[int, str]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rcs = list((tmp / "logs").glob("*.rc"))
        if rcs:
            log = rcs[0].with_suffix(".log").read_text()
            return int(rcs[0].read_text().strip()), log
        time.sleep(0.2)
    raise AssertionError("deploy never wrote its exit code")


def test_connected_deploy_reports_success_through_ssh(tmp_path: Path) -> None:
    """The CI side still sees the deploy's output and exit code."""
    out = subprocess.run(
        ["bash", str(SCRIPT)], env=_env(tmp_path), capture_output=True, text=True, timeout=60
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert f"OK: {SHA[:8]} live" in out.stdout


def test_dropped_connection_mid_swap_still_finishes_the_deploy(tmp_path: Path) -> None:
    """The bug: killing the SSH session during `up` used to leave the service down."""
    proc = subprocess.Popen(
        ["bash", str(SCRIPT)],
        env=_env(tmp_path, UP_SLEEP="3"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + 20
    while " up " not in _read(tmp_path / "docker.log"):
        assert time.monotonic() < deadline, "deploy never reached the swap"
        time.sleep(0.1)
    os.killpg(proc.pid, signal.SIGHUP)  # what sshd does when the connection drops
    proc.wait(timeout=10)

    rc, log = _wait_for_rc(tmp_path)
    assert rc == 0, log
    assert f"OK: {SHA[:8]} live" in log
    assert (tmp_path / "head").read_text().strip() == SHA


def test_dropped_connection_still_rolls_back_a_failed_deploy(tmp_path: Path) -> None:
    """A failing new version must be rolled back even with nobody connected."""
    env = _env(tmp_path, UP_SLEEP="1")
    (tmp_path / "health").write_text("unhealthy\n")
    script = SCRIPT.read_text().replace("HEALTH_TIMEOUT=120", "HEALTH_TIMEOUT=2")
    fast = tmp_path / "deploy-ssh.sh"
    fast.write_text(script)
    proc = subprocess.Popen(
        ["bash", str(fast)], env=env, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True,
    )
    time.sleep(0.5)
    os.killpg(proc.pid, signal.SIGHUP)
    proc.wait(timeout=10)

    rc, log = _wait_for_rc(tmp_path, timeout=60)
    assert rc == 1, log
    assert f"rolling back to {PREV[:8]}" in log
    assert (tmp_path / "head").read_text().strip() == PREV


def _read(p: Path) -> str:
    return p.read_text() if p.exists() else ""
