"""Executable version of benchmarks/tau2_bench_lite/policy.md (rules R1-R4).

Used twice:
  * Block 1 — to detect an INVALID golden answer (a checker bug),
  * Block 3 — to detect agent policy violations in failed runs.

The tools of the environment do NOT enforce R1-reason / R3-refund rules; you must.
"""
from __future__ import annotations

ALLOWED_CANCEL_REASONS = {"no longer needed", "ordered by mistake"}


def check_action(db: dict, name: str, arguments: dict) -> list[str]:
    """Return the sorted list of violated rule ids for ONE write action, evaluated on ``db`` = the state
    *before* the action. Return [] for read/terminal tools or compliant actions.

    Rule ids:
      "R0"  the order does not exist in ``db`` (no other rule is checked then)
      "R1"  cancel_pending_order: order not 'pending' OR reason not exactly one of ALLOWED_CANCEL_REASONS
      "R2"  modify_pending_order_address: order not 'pending'
      "R3"  return_delivered_order_items: order not 'delivered' OR payment_method_id is neither the order's
            ORIGINAL payment method (payment_history[0]; an order with an empty payment_history has no original
            method) nor a gift card ('gift_card_' prefix) that belongs to the order's user
      "R4"  exchange_delivered_order_items: order not 'delivered' OR any new item is not an available variant
            of the SAME product as the old item at the same position, or equals the old item, OR item_ids and
            new_item_ids are empty or of different lengths (positions must pair up one-to-one)
    Each rule id appears at most once.
    """
    rules = {"cancel_pending_order": "R1", "modify_pending_order_address": "R2",
             "return_delivered_order_items": "R3", "exchange_delivered_order_items": "R4"}
    if name not in rules:
        return []
    order = db["orders"].get(arguments.get("order_id"))
    if order is None:
        return ["R0"]
    rule = rules[name]
    required_status = "pending" if rule in {"R1", "R2"} else "delivered"
    violated = order["status"] != required_status
    if rule == "R1":
        violated |= arguments.get("reason") not in ALLOWED_CANCEL_REASONS
    elif rule == "R3":
        payment = arguments.get("payment_method_id")
        history = order.get("payment_history", [])
        original = bool(history) and payment == history[0]["payment_method_id"]
        gift = (isinstance(payment, str) and payment.startswith("gift_card_")
                and payment in db["users"][order["user_id"]]["payment_methods"])
        violated |= not (original or gift)
    elif rule == "R4":
        old_ids, new_ids = arguments.get("item_ids", []), arguments.get("new_item_ids", [])
        if not old_ids or not new_ids or len(old_ids) != len(new_ids):
            violated = True
        else:
            items = {item["item_id"]: item for item in order["items"]}
            for old, new in zip(old_ids, new_ids):
                if old not in items or old == new:
                    violated = True
                    continue
                product = db["products"][items[old]["product_id"]]
                variant = product["variants"].get(new)
                if variant is None or not variant["available"]:
                    violated = True
    return [rule] if violated else []
