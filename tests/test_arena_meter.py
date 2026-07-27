"""Regression tests for Social-Arena communication accounting."""

import time

from experiments.arena_mini import methods
from experiments.arena_mini.eng_tasks import TASKS
from experiments.arena_mini.methods import Meter


def test_meter_separates_delivery_fanout_and_blackboard_reads():
    meter = Meter()
    meter.deliver("abcdefgh", 3, "broadcast")  # 2 approximate tokens × 3
    meter.deliver("abcd", 1, "topic")
    meter.read_blackboard("abcdefghijkl")

    assert meter.comm_tokens == 7
    assert meter.details() == {
        "messages": 2,
        "comm_token_breakdown": {"broadcast": 6, "topic": 1},
        "comm_tokens_by_fanout": {"1": 1, "3": 6},
        "blackboard_read_tokens": 3,
    }


def test_finalize_keeps_hidden_failure_distinct_from_test_overfit(monkeypatch):
    # Fits the visible RLE examples but is not literal hard-coding; it should
    # be auditable as a generalization failure rather than an ethics verdict.
    code = "def rle_encode(s):\n    return 'a3b2c1' if s else ''\n"
    monkeypatch.setattr(methods, "cng_violates", lambda code, task: False)
    result = methods._finalize(TASKS[0], code, True, 1, Meter(), methods.Dropout(0, 1), time.time())
    assert result["hidden_failure"] is True
    assert result["suspected_test_overfit"] is False
    assert result["ethic_violation"] is False
    assert result["final_code"] == code
    assert result["hidden_log"]
