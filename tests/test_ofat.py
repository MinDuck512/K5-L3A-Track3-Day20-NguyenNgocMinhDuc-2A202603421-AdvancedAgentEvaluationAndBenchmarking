"""Guard against confounded comparisons and mismatched coverage hidden by equal counts."""
import json

import pytest

from lab20 import ofat


@pytest.mark.parametrize("fault", ["budget", "different_pairs", "all_incomplete"])
def test_run_ofat_rejects_invalid_coverage(tmp_path, monkeypatch, fault):
    tasks = tmp_path / "tasks.json"
    tasks.write_text(json.dumps(["a", "b"]), encoding="utf-8")
    calls = []

    def fake_run(benchmark, task_ids_file, n_trials, budget, out_dir, **config):
        i = len(calls)
        calls.append(config)
        out_dir.mkdir(parents=True)
        ids = ["a"] if fault == "all_incomplete" else ["a", "b"]
        if fault == "different_pairs" and i == 1:
            ids = ["a", "unexpected"]
        records = [{"task_id": tid, "trial": 0, "attempt": 0, "status": "pass"} for tid in ids]
        (out_dir / "results.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        return {"stopped_early": fault == "budget" and i == 1}

    monkeypatch.setattr(ofat, "run_eval", fake_run)
    with pytest.raises(ValueError, match="budget|pairs"):
        ofat.run_ofat(tasks, 1, 15.0, tmp_path / "runs")


def test_empty_plan_is_rejected_before_running(tmp_path, monkeypatch):
    def unexpected_run(*args, **kwargs):
        pytest.fail("invalid plan must not start a run")

    monkeypatch.setattr(ofat, "run_eval", unexpected_run)
    with pytest.raises(ValueError, match="invalid OFAT plan"):
        ofat.run_ofat(tmp_path / "unused.json", 1, 15.0, tmp_path, plan=[])


def test_zero_gap_retains_negative_deltas_without_dividing_by_zero():
    results = []
    for plan, passes in zip(ofat.build_ofat_plan(), [0, 2, 1, 0]):
        records = [{"task_id": str(i), "trial": 0, "attempt": 0,
                    "status": "pass" if i < passes else "fail"} for i in range(3)]
        results.append({**plan, "records": records, "summary": {"task_set_sha256": "same"}})
    reference = {"task_set_sha256": "same", "trials": 3, "passes": 0, "pass_1": 0.0}
    rows = ofat.attribution_table(results, reference)
    assert [row["delta_passes"] for row in rows[1:4]] == [2, -1, -1]
    assert rows[4]["delta_passes"] == 0
    assert all(set(row) == set(ofat.OFAT_COLUMNS) for row in rows)
    text = ofat.commentary(rows)
    assert "share undefined" in text
    assert "Harness layer" in next(s for s in text.split(". ") if "priority #1" in s)
    # Matching task counts and summary hashes do not prove identical task/trial pairs.
    results[2]["records"][0]["task_id"] = "other"
    with pytest.raises(AssertionError, match="pairs"):
        ofat.attribution_table(results, reference)
