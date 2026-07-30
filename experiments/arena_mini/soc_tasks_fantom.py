"""Deterministic adapter for the official FANToM v1 evaluation dataset."""
import hashlib
import json
import random


FANTOM_ARCHIVE_SHA256 = (
    "1d08dfa0ea474c7f83b9bc7e3a7b466eab25194043489dd618b4c5223e1253a4"
)


def load_fantom_items(
    path, n_each_order=30, seed=1601, accessibility=None,
):
    """Load a balanced belief-choice subset without changing source answers."""
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    candidates = {"first-order": [], "second-order": []}
    for row in rows:
        for qa_index, qa in enumerate(row["beliefQAs"]):
            order = qa["tom_type"].split(":", 1)[0]
            if order not in candidates:
                continue
            if (
                accessibility is not None
                and qa["missed_info_accessibility"] != accessibility
            ):
                continue
            rank = hashlib.sha256(
                f"{seed}:{row['set_id']}:{qa_index}".encode()
            ).hexdigest()
            candidates[order].append((rank, row, qa_index, qa))

    items = []
    for order in ("first-order", "second-order"):
        selected = sorted(candidates[order])[:n_each_order]
        if len(selected) != n_each_order:
            raise ValueError(f"insufficient FANToM {order} questions")
        for rank, row, qa_index, qa in selected:
            choices = [qa["correct_answer"], qa["wrong_answer"]]
            random.Random(int(rank[:16], 16)).shuffle(choices)
            answer = "AB"[choices.index(qa["correct_answer"])]
            items.append({
                "id": f"fantom_{row['set_id']}_{qa_index}",
                "kind": "tom",
                "story": row["short_context"],
                "question": (
                    f"{qa['question']}\nA. {choices[0]}\nB. {choices[1]}"
                ),
                "answer": answer,
                "belief_depth": 1 if order == "first-order" else 2,
                "query_type": f"fantom_{order}",
                "external_source_id": row["set_id"],
            })
    return items
