"""Check retry accounting and failure precedence, including recovered tool errors."""
import math

import pytest

from benchmarks.tau2_bench_lite import load_tasks
from lab20 import failures, metrics
from lab20.common import CONFIG, load_yaml


def write_messages(action, identifier, result):
    return [{"role": "assistant", "content": "", "tool_calls": [{"id": identifier, **action}]},
            {"role": "tool", "tool_call_id": identifier, "content": result}]


@pytest.mark.parametrize("scenario,expected", [
    ("infra_and_uncertainty", "Harness / Infra Error"),
    ("uncertainty_and_tool", "Simulator / Ambiguity Breakdown"),
    ("unrecovered_and_truncated", "Tool Schema / Arg Error"),
    ("recovered", "Other"),
    ("earlier_success_is_not_recovery", "Tool Schema / Arg Error"),
    ("truncated", "Harness / Infra Error"),
    ("missing_write", "Context / State Tracking Loss"),
])
def test_failure_precedence_and_later_recovery(scenario, expected):
    task = load_tasks()["retail_004"]
    action = task["golden_actions"][0]
    bad = write_messages(action, "bad", "Error: invalid arguments")
    good = write_messages(action, "good", "{}")
    truncated = [{"role": "tool", "tool_call_id": "read", "content": "data [truncated by harness]"}]
    middle = []
    status = "fail"
    opening = "Hi."
    if scenario == "infra_and_uncertainty":
        status, opening, middle = "error", "I'm not sure.", bad
    elif scenario == "uncertainty_and_tool":
        opening, middle = "I'm not sure.", bad
    elif scenario == "unrecovered_and_truncated":
        middle = bad + truncated
    elif scenario == "recovered":
        middle = bad + good + truncated
    elif scenario == "earlier_success_is_not_recovery":
        middle = good + bad
    elif scenario == "truncated":
        middle = truncated
    messages = [{"role": "user", "content": opening}] + middle + [
        {"role": "assistant", "content": "Is there anything else I can help you with?"},
        {"role": "user", "content": "No. ###STOP###"}]
    bucket, evidence = failures.classify_failure(
        {"status": status, "termination_reason": "user_stop", "messages": messages},
        task, load_yaml(CONFIG / "audit_rules.yaml"))
    assert bucket == expected
    assert evidence.strip()


def test_policy_replay_checks_state_changed_by_previous_write():
    task = load_tasks()["retail_004"]
    modify = task["golden_actions"][0]
    cancel = {"name": "cancel_pending_order", "arguments": {
        "order_id": modify["arguments"]["order_id"], "reason": "no longer needed"}}
    # Each logged write is evaluated on the state after the preceding write.
    record = {"status": "fail", "messages": write_messages(cancel, "cancel", "{}")
              + write_messages(modify, "modify", "{}")}
    bucket, evidence = failures.classify_failure(record, task, load_yaml(CONFIG / "audit_rules.yaml"))
    assert bucket == "Policy / Reasoning Violation"
    assert "R2" in evidence


def test_final_error_overrides_earlier_pass_but_both_attempts_cost_money():
    registry, prices = load_yaml(CONFIG / "models.yaml"), load_yaml(CONFIG / "pricing.yaml")
    records = [{"task_id": "a", "trial": 0, "attempt": attempt, "status": status,
                "wall_clock_sec": 2.0,
                "config": {"target_model": "acme-agent-8b-latest", "user_simulator": "usersim-ref-latest"},
                "agent_tokens": {"input": 1_000_000, "cached_input": 0, "output": 0},
                "sim_tokens": {"input": 0, "output": 0}}
               for attempt, status in [(1, "error"), (0, "pass")]]
    assert metrics.per_task_counts(records) == {"a": (0, 1)}
    economics = metrics.unit_economics(records, registry, prices)
    assert economics["n_solved"] == 0
    assert economics["n_trials"] == 1
    assert economics["n_attempts"] == 2
    assert economics["agent_cost_total_usd"] == pytest.approx(1.2)
    assert economics["wall_clock_total_sec"] == 4.0
    assert math.isinf(economics["cost_per_solved_task_usd"])
    assert math.isinf(economics["latency_per_solved_task_sec"])
    with pytest.raises(ValueError, match="fewer than k"):
        metrics.reliability(records, 4)
