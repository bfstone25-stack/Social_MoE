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
