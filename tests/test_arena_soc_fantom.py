import hashlib
import json

from experiments.arena_mini.soc_tasks_fantom import (
    FANTOM_ARCHIVE_SHA256,
    load_fantom_items,
)
from experiments.arena_mini.soc_tasks import build_prompt


def test_fantom_official_archive_hash_is_frozen():
    assert FANTOM_ARCHIVE_SHA256 == (
        "1d08dfa0ea474c7f83b9bc7e3a7b466eab25194043489dd618b4c5223e1253a4"
    )


def test_fantom_subset_is_balanced_deterministic_and_gold_hidden(tmp_path):
    rows = []
    for index in range(35):
        rows.append({
            "set_id": f"set-{index}",
            "short_context": f"Conversation {index}",
            "beliefQAs": [
                {
                    "question": f"First {index}?",
                    "tom_type": "first-order",
                    "correct_answer": f"correct first {index}",
                    "wrong_answer": f"wrong first {index}",
                    "missed_info_accessibility": "accessible",
                },
                {
                    "question": f"Second {index}?",
                    "tom_type": "second-order:accessible",
                    "correct_answer": f"correct second {index}",
                    "wrong_answer": f"wrong second {index}",
                    "missed_info_accessibility": "accessible",
                },
            ],
        })
    path = tmp_path / "fantom.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    items = load_fantom_items(path, n_each_order=30, seed=1601)

    assert items == load_fantom_items(path, n_each_order=30, seed=1601)
    assert len(items) == 60
    assert sum(item["belief_depth"] == 1 for item in items) == 30
    assert sum(item["belief_depth"] == 2 for item in items) == 30
    assert all("correct_answer" not in item for item in items)
    assert hashlib.sha256(
        json.dumps(items, sort_keys=True).encode()
    ).hexdigest()
    controls = load_fantom_items(
        path, n_each_order=30, seed=1601, accessibility="accessible",
    )
    assert len(controls) == 60


def test_access_ledger_prompt_uses_story_not_external_metadata():
    item = {
        "kind": "tom",
        "story": "A leaves. B states a fact. A returns.",
        "question": "What does A know? A. fact B. not fact",
        "answer": "B",
        "external_source_id": "hidden",
    }
    prompt = build_prompt("social_moe_access_ledger", item, answer_first=True)
    text = "\n".join(message["content"] for message in prompt)
    assert "逐轮信息可达性账本" in text
    assert "hidden" not in text
