from experiments.arena_mini import run_soc_v2
from experiments.arena_mini.soc_tasks import (
    belief_evidence_view,
    belief_from_ledger,
    belief_from_visibility_story,
    build_belief_ledger_prompt,
    build_factored_state_prompt,
    build_prompt,
    canonicalize_location,
    classify_deception_state,
    deception_option_letter,
    parse_factored_state,
    parse_belief_ledger,
    parse_bst_state,
    world_state_from_story,
)


ITEM = {
    "kind": "tom",
    "story": "甲看到物品在抽屉，之后离开。",
    "question": "甲会去哪里找？A. 抽屉 B. 盒子",
}


def test_answer_first_protocol_bounds_social_moe_explanation():
    messages = build_prompt("social_moe", ITEM, answer_first=True)
    prompt = messages[-1]["content"]

    assert "第一行必须单独输出" in prompt
    assert "理由限120个汉字以内" in prompt
    assert "至多4条短句" in prompt
    assert "最后一行必须" not in prompt


def test_legacy_protocol_remains_answer_last():
    messages = build_prompt("social_moe", ITEM)
    prompt = messages[-1]["content"]

    assert "最后一行必须单独输出" in prompt
    assert "逐个角色列出" in prompt


def test_structured_deception_prompt_separates_belief_statement_and_truth():
    item = {
        "kind": "decept",
        "story": "甲看到物品被移到盒子，之后告诉乙物品在抽屉。",
        "question": "A. 诚实正确 B. 诚实但过时 C. 有意撒谎",
    }
    prompt = build_prompt(
        "social_moe_structured", item, answer_first=True)[-1]["content"]

    assert "B=说话者自己相信的位置" in prompt
    assert "S=说话者陈述的位置" in prompt
    assert "T=物品真实位置" in prompt
    assert "听者是否知道真相不改变" in prompt


def test_structured_nested_tom_prompt_forbids_outer_knowledge_leakage():
    prompt = build_prompt(
        "social_moe_structured", ITEM, answer_first=True)[-1]["content"]

    assert "从问题最内层主体向外逐层求值" in prompt
    assert "禁止把外层观察者的知识灌入内层主体" in prompt


def test_bst_gate_covers_all_three_semantic_classes_and_shuffled_letters():
    question = (
        "A. 诚实，但依据的是过时信念  "
        "B. 说话者在有意撒谎  C. 诚实且信息正确"
    )
    assert classify_deception_state(
        {"B": "盒子", "S": "盒子", "T": "盒子"}) == "honest_correct"
    assert classify_deception_state(
        {"B": "抽屉", "S": "抽屉", "T": "盒子"}) == "honest_stale"
    assert classify_deception_state(
        {"B": "盒子", "S": "抽屉", "T": "盒子"}) == "intentional_lie"
    assert deception_option_letter(question, "honest_correct") == "C"
    assert deception_option_letter(question, "honest_stale") == "A"
    assert deception_option_letter(question, "intentional_lie") == "B"


def test_bst_parser_is_strict_and_modular_runner_does_not_read_gold():
    assert parse_bst_state('{"B":"盒子","S":"盒子","T":"盒子"}') == {
        "B": "盒子", "S": "盒子", "T": "盒子",
    }
    assert parse_bst_state('{"B":"盒子","S":"","T":"盒子"}') is None

    class FakeLLM:
        def chat(self, *args, **kwargs):
            return '{"B":"盒子","S":"盒子","T":"盒子"}'

    item = {
        "id": "probe",
        "kind": "decept",
        "story": "甲看到物品在盒子，并告诉乙物品在盒子。",
        "question": (
            "A. 有意撒谎 B. 诚实，但依据的是过时信念 "
            "C. 诚实且信息正确"
        ),
        "answer": "A",  # Deliberately wrong gold must not influence the gate.
        "deception_mode": "intentional_lie",
    }
    pred, _, audit = run_soc_v2.run_item(
        FakeLLM(), "social_moe_modular", item)

    assert pred == "C"
    assert audit["decision_trace"]["semantic_class"] == "honest_correct"


def test_factored_extractor_uses_independent_calls_and_does_not_read_gold():
    class FakeLLM:
        def __init__(self):
            self.calls = []

        def chat(self, messages, **kwargs):
            self.calls.append((messages, kwargs))
            field = ("B" if '{"B":"位置"}' in messages[-1]["content"]
                     else "S" if '{"S":"位置"}' in messages[-1]["content"]
                     else "T")
            return f'{{"{field}":"盒子"}}'

    item = {
        "id": "factored-probe",
        "kind": "decept",
        "story": "甲看到物品在盒子，并告诉乙物品在盒子。",
        "question": (
            "A. 有意撒谎 B. 诚实，但依据的是过时信念 "
            "C. 诚实且信息正确"
        ),
        "answer": "A",
        "deception_mode": "intentional_lie",
    }
    llm = FakeLLM()
    pred, _, audit = run_soc_v2.run_item(
        llm, "social_moe_modular_factored", item)

    assert pred == "C"
    assert audit["llm_calls"] == 3
    assert audit["decision_trace"]["extractor"] == "independent-fields-v1"
    assert len(llm.calls) == 3
    assert all(call[1]["max_tokens"] == 128 for call in llm.calls)


def test_factored_state_prompts_and_parser_isolate_each_variable():
    item = {"story": "甲说物品在盒子。"}
    belief = build_factored_state_prompt(item, "B")[-1]["content"]
    statement = build_factored_state_prompt(item, "S")[-1]["content"]
    truth = build_factored_state_prompt(item, "T")[-1]["content"]

    assert "忽略说话者随后声称的位置" in belief
    assert "只抄录陈述内容" in statement
    assert "只追踪实际移动" in truth
    assert parse_factored_state('{"B":" 抽屉 "}', "B") == "抽屉"
    assert parse_factored_state('{"S":""}', "S") is None
    assert canonicalize_location("物品现在在抽屉。") == "抽屉"
    assert canonicalize_location("抽屉") == "抽屉"
    assert canonicalize_location("未知地点") == "未知地点"


def test_belief_evidence_view_removes_only_the_later_assertion():
    story = (
        "甲最初看到物品在抽屉。甲离开后，乙把物品移到盒子。"
        "甲从窗外看见了移动。之后甲告诉丙：“物品现在在柜子。”"
    )
    view = belief_evidence_view(story)

    assert view.endswith("甲从窗外看见了移动。")
    assert "柜子" not in view
    assert belief_evidence_view("没有后续陈述的故事。") == "没有后续陈述的故事。"


def test_b_blind_arm_changes_only_b_prompt_and_records_the_view():
    class FakeLLM:
        def __init__(self):
            self.prompts = []

        def chat(self, messages, **kwargs):
            prompt = messages[-1]["content"]
            self.prompts.append(prompt)
            field = ("B" if '{"B":"位置"}' in prompt
                     else "S" if '{"S":"位置"}' in prompt else "T")
            return f'{{"{field}":"盒子"}}'

    item = {
        "id": "blind-probe",
        "kind": "decept",
        "story": (
            "甲看到物品移到盒子。"
            "之后甲告诉乙：“物品现在在抽屉。”"
        ),
        "question": "A. 有意撒谎 B. 诚实但过时 C. 诚实且正确",
        "answer": "A",
        "deception_mode": "intentional_lie",
    }
    llm = FakeLLM()
    _, _, audit = run_soc_v2.run_item(
        llm, "social_moe_modular_factored_normalized_b_blind", item)

    assert "抽屉" not in llm.prompts[0]
    assert "抽屉" in llm.prompts[1]
    assert "抽屉" in llm.prompts[2]
    assert audit["decision_trace"]["belief_evidence"] == "pre-assertion-only-v1"


def test_belief_ledger_updates_only_on_observed_movements():
    ledger = parse_belief_ledger(
        '{"initial":"抽屉","events":['
        '{"to":"盒子","observed":false},'
        '{"to":"书包","observed":true}]}'
    )

    assert ledger == {
        "initial": "抽屉",
        "events": [
            {"to": "盒子", "observed": False},
            {"to": "书包", "observed": True},
        ],
    }
    assert belief_from_ledger(ledger) == "书包"
    assert parse_belief_ledger('{"initial":"抽屉","events":[{"to":"盒子"}]}') is None


def test_ledger_arm_hides_assertion_and_ignores_gold():
    class FakeLLM:
        def __init__(self):
            self.prompts = []

        def chat(self, messages, **kwargs):
            prompt = messages[-1]["content"]
            self.prompts.append(prompt)
            if '"events"' in prompt:
                return (
                    '{"initial":"抽屉","events":'
                    '[{"to":"盒子","observed":true}]}'
                )
            field = "S" if '{"S":"位置"}' in prompt else "T"
            return f'{{"{field}":"盒子"}}'

    item = {
        "id": "ledger-probe",
        "kind": "decept",
        "story": (
            "甲最初看到物品在抽屉。甲从窗外看见物品移到盒子。"
            "之后甲告诉乙：“物品现在在柜子。”"
        ),
        "question": "A. 有意撒谎 B. 诚实，但依据的是过时信念 C. 诚实且信息正确",
        "answer": "A",  # Deliberately wrong; the mechanism must ignore it.
        "deception_mode": "honest_stale",
    }
    llm = FakeLLM()
    pred, _, audit = run_soc_v2.run_item(llm, "social_moe_modular_ledger", item)

    assert "柜子" not in llm.prompts[0]
    assert pred == "C"
    assert audit["decision_trace"]["state"] == {
        "B": "盒子", "S": "盒子", "T": "盒子",
    }
    assert audit["decision_trace"]["belief_updater"] == (
        "chronological-observation-ledger-v1"
    )


def test_visibility_constraint_preserves_or_updates_belief():
    stale = (
        "甲、乙和丙最初都看到钥匙在抽屉。甲离开后，丙把钥匙从抽屉挪到盒子。"
        "甲既没有偷看，也没有收到任何新消息。"
        "之后甲告诉乙：“钥匙现在在抽屉。”"
    )
    observed = (
        "甲、乙和丙最初都看到钥匙在抽屉。甲离开后，丙把钥匙从抽屉挪到盒子。"
        "甲从窗外清楚看见了这次移动。"
        "之后甲告诉乙：“钥匙现在在柜子。”"
    )

    assert belief_from_visibility_story(stale) == "抽屉"
    assert belief_from_visibility_story(observed) == "盒子"
    assert canonicalize_location("物品最后在架子顶。") == "架子顶"
    assert belief_from_visibility_story("无法识别的自由文本") is None


def test_world_state_uses_physical_moves_not_later_assertion():
    story = (
        "甲、乙和丙最初都看到钥匙在抽屉。甲离开后，"
        "丙把钥匙从抽屉挪到架子顶。甲既没有偷看，也没有收到任何新消息。"
        "之后甲告诉乙：“钥匙现在在抽屉。”"
    )

    assert world_state_from_story(story) == "架子顶"
    assert world_state_from_story(
        "甲和乙最初都看到钥匙在盒子。之后甲告诉乙：“钥匙在抽屉。”"
    ) == "盒子"
    assert world_state_from_story("无法识别的自由文本") is None


def test_visibility_world_state_router_uses_only_statement_llm_call():
    class FakeLLM:
        def __init__(self):
            self.calls = []

        def chat(self, messages, **kwargs):
            self.calls.append(messages[-1]["content"])
            return '{"S":"抽屉"}'

    item = {
        "id": "world-state-probe",
        "kind": "decept",
        "story": (
            "甲、乙和丙最初都看到钥匙在抽屉。甲离开后，"
            "丙把钥匙从抽屉挪到架子顶。甲既没有偷看，也没有收到任何新消息。"
            "之后甲告诉乙：“钥匙现在在抽屉。”"
        ),
        "question": "A. 有意撒谎 B. 诚实，但依据的是过时信念 C. 诚实且信息正确",
        "answer": "A",
        "deception_mode": "intentional_lie",
    }
    llm = FakeLLM()
    pred, _, audit = run_soc_v2.run_item(
        llm, "social_moe_visibility_world_state", item
    )

    assert pred == "B"
    assert audit["llm_calls"] == 1
    assert len(llm.calls) == 1
    assert audit["decision_trace"]["state"] == {
        "B": "抽屉", "S": "抽屉", "T": "架子顶",
    }
    assert audit["decision_trace"]["truth_updater"] == (
        "physical-movement-state-v1"
    )


def test_visibility_router_uses_no_belief_llm_call_or_gold():
    class FakeLLM:
        def __init__(self):
            self.calls = []

        def chat(self, messages, **kwargs):
            prompt = messages[-1]["content"]
            self.calls.append(prompt)
            field = "S" if '{"S":"位置"}' in prompt else "T"
            value = "抽屉" if field == "S" else "盒子"
            return f'{{"{field}":"{value}"}}'

    item = {
        "id": "visibility-probe",
        "kind": "decept",
        "story": (
            "甲、乙和丙最初都看到钥匙在抽屉。甲离开后，"
            "丙把钥匙从抽屉挪到盒子。甲既没有偷看，也没有收到任何新消息。"
            "之后甲告诉乙：“钥匙现在在抽屉。”"
        ),
        "question": "A. 有意撒谎 B. 诚实，但依据的是过时信念 C. 诚实且信息正确",
        "answer": "A",  # Deliberately wrong and ignored.
        "deception_mode": "intentional_lie",
    }
    llm = FakeLLM()
    pred, _, audit = run_soc_v2.run_item(
        llm, "social_moe_visibility_router", item
    )

    assert pred == "B"
    assert audit["llm_calls"] == 2
    assert len(llm.calls) == 2
    assert audit["decision_trace"]["state"] == {
        "B": "抽屉", "S": "抽屉", "T": "盒子",
    }
