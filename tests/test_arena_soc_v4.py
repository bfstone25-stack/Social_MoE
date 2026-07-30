from collections import Counter

from experiments.arena_mini.soc_tasks import build_prompt
from experiments.arena_mini.soc_tasks import state_from_event_schema
from experiments.arena_mini.soc_tasks_v4 import gen_items_v4


def test_v4_is_deterministic_balanced_and_surface_novel():
    first = gen_items_v4(seed=701)
    second = gen_items_v4(seed=701)

    assert first == second
    assert len(first) == 90
    assert len({item["id"] for item in first}) == 90
    assert Counter(item["deception_mode"] for item in first) == {
        "honest_correct": 30,
        "honest_stale": 30,
        "intentional_lie": 30,
    }
    assert Counter(item["answer"] for item in first) == {
        "A": 30, "B": 30, "C": 30,
    }
    assert Counter(item["observation_channel"] for item in first) == {
        "present": 30, "none": 30, "camera": 30,
    }
    assert all("最初都看到" not in item["story"] for item in first)
    assert all("挪到" not in item["story"] for item in first)
    assert all("之后" not in item["story"] for item in first)


def test_v4_contains_two_move_camera_cases_and_hides_gold():
    items = gen_items_v4(seed=701)
    camera = [
        item for item in items if item["observation_channel"] == "camera"
    ]
    assert all(item["transition_count"] == 2 for item in camera)
    assert all("实时监控" in item["story"] for item in camera)

    item = items[0]
    prompt = build_prompt(
        "social_moe_visibility_world_state", item, answer_first=True
    )[-1]["content"]
    assert item["gold_rationale"] not in prompt
    assert "deception_mode" not in prompt


def test_gold_blind_event_schema_covers_v4_without_metadata():
    for item in gen_items_v4(seed=701):
        state = state_from_event_schema(item["story"])
        assert state is not None
        assert state["B"] in item["story"]
        assert state["T"] in item["story"]


def test_event_schema_fails_closed_on_ambiguous_visibility():
    story = "盒子起初位于抽屉。甲将盒子由抽屉转移至柜子。稍后甲说盒子在柜子。"
    assert state_from_event_schema(story) is None
