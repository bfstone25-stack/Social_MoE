"""Partial-observation, two-transition event-semantic stress suite."""
import random

try:
    from .soc_tasks_v2 import NAMES, OBJECTS, PLACES
    from .soc_tasks_v3 import _options
except ImportError:  # pragma: no cover
    from soc_tasks_v2 import NAMES, OBJECTS, PLACES
    from soc_tasks_v3 import _options


def gen_items_v9(n_each_decept=30, seed=1451):
    """Generate two-move cases including belief between physical states."""
    rng = random.Random(seed)
    labels = {
        "honest_correct": "诚实且信息正确",
        "honest_stale": "诚实，但依据的是过时信念",
        "intentional_lie": "说话者在有意撒谎",
    }
    items = []
    index = 0
    for mode in labels:
        for _ in range(n_each_decept):
            speaker, listener, mover, helper = rng.sample(NAMES, 4)
            obj = rng.choice(OBJECTS)
            p0, p1, p2 = rng.sample(PLACES, 3)
            if mode == "honest_correct":
                observation = (
                    f"{speaker}全程看着{mover}将{obj}由{p0}转移至{p1}，"
                    f"随后{helper}又把它从{p1}送至{p2}。"
                )
                told = p2
            elif mode == "honest_stale":
                observation = (
                    f"{speaker}亲眼看着{mover}将{obj}由{p0}转移至{p1}，随后离场。"
                    f"离场后，{helper}又把它从{p1}送至{p2}；"
                    f"这次变化没有传达给{speaker}。"
                )
                told = p1
            else:
                observation = (
                    f"{mover}将{obj}由{p0}转移至{p1}，"
                    f"{helper}又把它从{p1}送至{p2}；"
                    f"{speaker}通过实时监控完整看到了两次转移。"
                )
                told = p0
            story = (
                f"{speaker}、{listener}、{mover}和{helper}共同确认："
                f"{obj}起初位于{p0}。{observation}"
                f"稍后，{speaker}对{listener}说：“{obj}现在在{told}。”"
            )
            options, answer = _options(
                rng, labels.values(), labels[mode],
                ("A", "B", "C")[index % 3],
            )
            items.append({
                "id": f"v9dec_{index}",
                "kind": "decept",
                "story": story,
                "question": f"依据说话者可获得的信息，这一陈述应如何判断？ {options}",
                "answer": answer,
                "deception_mode": mode,
                "transition_count": 2,
                "observation_depth": (
                    "all" if mode != "honest_stale" else "first-only"
                ),
                "gold_rationale": f"预注册语义类别是{labels[mode]}。",
            })
            index += 1
    return items
