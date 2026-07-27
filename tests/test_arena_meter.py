"""Regression tests for Social-Arena communication accounting."""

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
