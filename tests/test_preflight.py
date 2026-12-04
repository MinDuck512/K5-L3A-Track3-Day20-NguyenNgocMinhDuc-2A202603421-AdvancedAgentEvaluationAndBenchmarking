"""Additional checks for malformed pilots and isolation across retried attempts."""
import json

from agent_harness.agent import EpisodeResult
from benchmarks.tau2_bench_lite import fresh_db_hash, load_fresh_db
from eval_runner import runner
from lab20.preflight import should_fallback, verify_pilot


def test_pilot_reports_missing_and_malformed_records(tmp_path):
    assert verify_pilot(tmp_path)
    path = tmp_path / "results.jsonl"
    path.write_text("not json", encoding="utf-8")
    assert verify_pilot(tmp_path)
    record = {
        "task_id": "a", "trial": True, "attempt": 0, "status": "unknown",
        "agent_tokens": {"input": 0, "cached_input": 0, "output": False},
        "sim_tokens": {"input": 0}, "wall_clock_sec": True,
        "initial_db_hash": fresh_db_hash(), "messages": [],
    }
    path.write_text(json.dumps(record) + "\n[]\n", encoding="utf-8")
    problems = verify_pilot(tmp_path, 1)
    for fragment in ("trial", "status", "agent_tokens.output", "sim_tokens.output", "wall_clock_sec", "object"):
        assert any(fragment in p for p in problems)


def test_retry_gets_own_database_and_clock_and_exact_budget_stops(tmp_path, monkeypatch):
    environments = []

    def episode(task, env, *args, **kwargs):
        assert env.db == load_fresh_db()
        environments.append(env)
        env.db["attempt_marker"] = True
        return EpisodeResult(messages=[], termination_reason=(
            "rate_limited" if len(environments) == 1 else "user_stop"))

    monkeypatch.setattr(runner, "run_episode", episode)
    monkeypatch.setattr(runner, "evaluate", lambda task, db: 1)
    monkeypatch.setattr(runner.CostMeter, "attempt_total_usd", lambda self, rec: 0.1)
    summary = runner.run("tau2-bench-retail", runner.ROOT / "slices/retail_dev_task_ids.json",
                         2, 0.2, tmp_path, limit=1)
    assert summary["attempts"] == 2
    assert summary["completed_trials"] == 1
    assert summary["stopped_early"]
    assert environments[0] is not environments[1]
    assert environments[0].clock is not environments[1].clock


def test_fallback_success_breaks_streak_and_budget_equality_is_allowed():
    events = [
        {"ts": "2026-12-03T10:00:00+07:00", "ok": False},
        {"ts": "2026-12-03T10:10:00+07:00", "ok": False},
        {"ts": "2026-12-03T10:11:00+07:00", "ok": True},
        {"ts": "2026-12-03T10:12:00+07:00", "ok": False},
        {"ts": "2026-12-03T10:22:00+07:00", "ok": False},
    ]
    decision, reason = should_fallback(list(reversed(events)), 15.0, 15.0)
    assert not decision
    assert "10.0 min" in reason
