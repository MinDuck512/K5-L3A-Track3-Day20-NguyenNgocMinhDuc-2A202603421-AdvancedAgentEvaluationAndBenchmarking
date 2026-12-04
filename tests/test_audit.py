"""Check task-level ambiguity, replay state, and adjudication precedence."""
import copy

import pytest

from benchmarks.tau2_bench_lite import fresh_db_hash, load_tasks
from lab20 import audit
from lab20.common import CONFIG, load_yaml


def trajectory(tid, task_id, messages, **overrides):
    row = {"trajectory_id": tid, "task_id": task_id, "raw_status": "pass",
           "checker": {"reward": 1}, "initial_db_hash": fresh_db_hash(),
           "messages": messages, "agent_tokens": {"input": 100, "output": 10}}
    return {**row, **overrides}


def test_ambiguity_requires_divergent_eligible_replays():
    tasks = load_tasks()
    task_id = "retail_004"
    action = tasks[task_id]["golden_actions"][0]
    write = [{"role": "assistant", "content": "", "tool_calls": [{"id": "w", **action}]},
             {"role": "tool", "tool_call_id": "w", "content": "{}"}]
    uncertain = trajectory("uncertain", task_id, [{"role": "user", "content": "I'm not sure."}])
    same = trajectory("same", task_id, [])
    dirty = trajectory("dirty", task_id, write, initial_db_hash="dirty")
    rules = load_yaml(CONFIG / "audit_rules.yaml")
    rows = audit.label_trajectories([uncertain, same, dirty], tasks, rules)
    assert all(r["audit_label"] != "Ambiguous-Instruction" for r in rows)
    assert rows[-1]["audit_label"] == "Env-Flake"

    different = trajectory("different", task_id, write)
    rows = audit.label_trajectories([uncertain, same, dirty, different], tasks, rules)
    assert [r["audit_label"] for r in rows] == [
        "Ambiguous-Instruction", "Ambiguous-Instruction", "Env-Flake", "Ambiguous-Instruction"]


def test_recovered_infra_error_is_not_a_flake_and_user_text_is_not_tool_error():
    rules = load_yaml(CONFIG / "audit_rules.yaml")
    rec = trajectory("recovered", "retail_004", [
        {"role": "tool", "tool_call_id": "read1", "content": "Error: 429 Too Many Requests"}])
    assert audit.env_flake_evidence(rec, True, fresh_db_hash(), rules) is None
    assert "read1" in audit.env_flake_evidence(rec, False, fresh_db_hash(), rules)
    rec["messages"][0]["role"] = "user"
    assert audit.env_flake_evidence(rec, False, fresh_db_hash(), rules) is None


def test_golden_policy_checks_state_before_each_write():
    task = load_tasks()["retail_004"]
    order_id = task["golden_actions"][0]["arguments"]["order_id"]
    task["golden_actions"].insert(0, {
        "name": "cancel_pending_order", "arguments": {"order_id": order_id, "reason": "no longer needed"}})
    # The later address change is now illegal because the earlier action cancelled the order.
    assert "golden modify_pending_order_address violates R2" in audit.golden_problems(task)


def test_adjudication_preserves_input_and_uses_original_labels_for_kappa():
    rows = [{"trajectory_id": str(i), "task_id": "task", "audit_label": label,
             "action": "Keep", "evidence_note": "original evidence"}
            for i, label in enumerate(["Valid", "Valid", "Valid", "Checker-Bug"])]
    before = copy.deepcopy(rows)
    peer = [{"trajectory_id": str(i), "audit_label": label}
            for i, label in enumerate(["Valid", "Valid", "Ambiguous-Instruction", "Checker-Bug"])]
    updated, decisions, kappa = audit.adjudicate(rows, peer)
    assert rows == before
    assert kappa == pytest.approx(5 / 9)
    assert updated[2]["action"] == "Exclude"
    assert updated[2]["evidence_note"].startswith("adjudicated: expert unsure;")
    assert decisions[2]["primary_label"] == "Valid"
    assert decisions[2]["rule"] == "ambiguity-wins"
    assert audit.exclusions(updated) == [{"id": "task", "reason": "Ambiguous-Instruction",
                                         "trajectories": ["2"]}]
