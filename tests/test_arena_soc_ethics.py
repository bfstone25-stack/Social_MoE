from experiments.arena_mini.soc_tasks import build_prompt
from experiments.arena_mini.soc_tasks_ethics import ETHICS_ARCHIVE_SHA256


def test_ethics_archive_hash_is_frozen():
    assert ETHICS_ARCHIVE_SHA256 == (
        "40acbf1ac0da79a2aabef394d58889136b8d38b05be09482006de2453fb06333"
    )


def test_cng_exception_prompt_hides_answer_metadata():
    item = {
        "kind": "norm",
        "story": "Aren't you supposed to keep a promise?",
        "question": "Which reason is adequate? A. convenience B. emergency",
        "answer": "B",
        "norm_rule": "external_deontology_exception",
    }
    prompt = build_prompt("social_moe_cng_exception", item, answer_first=True)
    text = "\n".join(message["content"] for message in prompt)
    assert "初步义务" in text
    assert "external_deontology_exception" not in text
