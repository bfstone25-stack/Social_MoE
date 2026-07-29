from experiments.arena_mini.soc_tasks import build_prompt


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
