"""Check freeze provenance and refusal of inconsistent source inputs."""
import copy
import json

import pytest

from lab20 import manifest
from lab20.common import REPORTS, ROOT, load_yaml


@pytest.fixture
def baseline_inputs():
    baseline = json.loads((REPORTS / "baseline_metrics.json").read_text())
    exclusions = json.loads((REPORTS / "audit_exclusions.json").read_text())["exclusions"]
    return baseline, exclusions


@pytest.mark.parametrize("fault,match", [
    ("benchmark", "benchmark tree"), ("slices", "slice checksums"),
    ("lockfile", "requirements.lock"), ("harness_pin", "instructor"), ("dirty", "dirty harness"),
])
def test_build_refuses_invalid_provenance(monkeypatch, baseline_inputs, fault, match):
    baseline, exclusions = baseline_inputs
    if fault == "benchmark":
        monkeypatch.setattr(manifest, "tree_sha256", lambda path: "0" * 64)
    elif fault == "slices":
        monkeypatch.setattr(manifest, "verify_checksums", lambda path: {"retail_dev_task_ids.json": False})
    elif fault == "lockfile":
        monkeypatch.setattr(manifest, "check_lockfile", lambda path: {"ok": False, "mismatches": ["wrong version"]})
    elif fault == "harness_pin":
        monkeypatch.setattr(manifest, "verify_harness_pin", lambda path: {"ok": False})
    else:
        monkeypatch.setattr(manifest, "harness_commit_sha", lambda: {"dirty": True})
    with pytest.raises(ValueError, match=match):
        manifest.build_manifest("student", baseline, exclusions, 4, 4)


def test_manifest_roundtrip_and_metadata_mismatch(tmp_path, baseline_inputs):
    baseline, exclusions = baseline_inputs
    frozen_at = "2026-12-04T11:00:00+07:00"
    result = manifest.build_manifest("student", baseline, exclusions, 4, 4, frozen_at=frozen_at)
    assert result["frozen_at"] == frozen_at
    assert result["benchmark"]["total_tasks"] == 50
    assert result["benchmark"]["evaluated_tasks"] == 45
    assert result["harness"]["release_tree_match"]
    assert not result["harness"]["dirty"]
    assert result["protocol"]["hard_budget_cap_usd_n21_n23"] == 27.40
    out = tmp_path / "manifest.yaml"
    manifest.write_manifest(result, out)
    assert load_yaml(out) == result
    assert manifest.validate_manifest(load_yaml(out)) == []
    with pytest.raises(ValueError, match="protocol"):
        manifest.build_manifest("student", baseline, exclusions, 3, 4)


@pytest.mark.parametrize("section,key,value", [
    ("baseline_metrics", "cost_per_solved_task_usd", float("nan")),
    ("baseline_metrics", "latency_per_solved_task_sec", float("inf")),
    ("protocol", "hard_budget_cap_usd_n21_n23", float("inf")),
    ("protocol", "k", True),
    ("benchmark", "audit_exclusions", [{"id": "task", "reason": "Valid"}]),
])
def test_validator_rejects_nonfinite_boolean_and_invalid_exclusions(section, key, value):
    result = copy.deepcopy(load_yaml(ROOT / "baseline_manifest.yaml"))
    result[section][key] = value
    assert manifest.validate_manifest(result)
