"""infra/ci/release_gate.py and its wiring in ios-release.yml.

Why (founder 2026-12-25, #266): nobody reads every agent session any more, so
the machine must stop a bad App Store build. Beta builds must stay light: the
strict set may never hold one up.
"""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "release_gate", ROOT / "infra" / "ci" / "release_gate.py"
)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

# Written out here on purpose: dropping a check from the script must fail a test.
STRICT = ["checks", "backend-checks", "security-checks"]
GREEN = dict.fromkeys(STRICT, "success")


def _run(monkeypatch, capsys, store, results):
    monkeypatch.setenv("STORE", store)
    monkeypatch.setenv(
        "NEEDS",
        json.dumps({k: {"result": v, "outputs": {}} for k, v in results.items()}),
    )
    code = gate.main()
    return code, capsys.readouterr().out


def test_store_build_goes_when_everything_is_green(monkeypatch, capsys):
    assert _run(monkeypatch, capsys, "true", GREEN)[0] == 0


@pytest.mark.parametrize("bad", ["failure", "cancelled", "skipped", None])
@pytest.mark.parametrize("job", STRICT)
def test_store_build_refused_on_any_red_or_missing_check(monkeypatch, capsys, job, bad):
    results = {**GREEN, job: bad}
    if bad is None:
        del results[job]
    code, out = _run(monkeypatch, capsys, "true", results)
    assert code == 1
    # The message names the check that stops the build, and only that one.
    assert out.count("::error::") == 1
    assert gate.STORE_CHECKS[job][0] in out


@pytest.mark.parametrize("strict_result", ["skipped", "failure"])
@pytest.mark.parametrize("ios", ["success", "skipped"])
def test_beta_build_never_blocked_by_the_strict_set(
    monkeypatch, capsys, ios, strict_result
):
    results = {
        "checks": ios,
        "backend-checks": strict_result,
        "security-checks": strict_result,
    }
    assert _run(monkeypatch, capsys, "false", results)[0] == 0


@pytest.mark.parametrize("ios", ["failure", "cancelled"])
def test_beta_build_still_needs_its_own_ios_check(monkeypatch, capsys, ios):
    assert _run(monkeypatch, capsys, "false", {**GREEN, "checks": ios})[0] == 1


def test_unreadable_store_input_is_refused(monkeypatch, capsys):
    assert _run(monkeypatch, capsys, "", GREEN)[0] == 1


# The script is worth nothing if the workflow stops asking it.


@pytest.fixture(scope="module")
def jobs():
    text = (ROOT / ".github/workflows/ios-release.yml").read_text()
    return yaml.safe_load(text)["jobs"]


def test_build_job_waits_for_the_gate(jobs):
    assert jobs["testflight"]["needs"] == "gate"
    assert "needs.gate.result == 'success'" in jobs["testflight"]["if"]
    assert set(jobs["gate"]["needs"]) == set(STRICT)
    [step] = [s for s in jobs["gate"]["steps"] if "run" in s]
    assert step["run"] == "python3 infra/ci/release_gate.py"
    assert step["env"] == {
        "STORE": "${{ inputs.store }}",
        "NEEDS": "${{ toJSON(needs) }}",
    }
    assert not any("continue-on-error" in x for x in (step, jobs["gate"]))


def test_store_build_always_runs_the_full_ios_check(jobs):
    ios = jobs["checks"]
    assert ios["uses"] == "./.github/workflows/ios-ci.yml"
    assert ios["if"] == "${{ inputs.store || !inputs.skip_checks }}"
    assert ios["with"]["quick"] == "${{ inputs.quick_check && !inputs.store }}"


@pytest.mark.parametrize(
    "job, workflow",
    [("backend-checks", "backend-ci.yml"), ("security-checks", "security-scan.yml")],
)
def test_strict_checks_run_for_store_builds_only(jobs, job, workflow):
    assert jobs[job]["uses"] == f"./.github/workflows/{workflow}"
    assert jobs[job]["if"] == "${{ inputs.store }}"
