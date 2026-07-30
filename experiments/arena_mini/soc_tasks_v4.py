"""SOC external-validity suite with novel wording and transition structures."""
import random

try:
    from .soc_tasks_v2 import NAMES, OBJECTS, PLACES
    from .soc_tasks_v3 import _options
except ImportError:  # pragma: no cover
    from soc_tasks_v2 import NAMES, OBJECTS, PLACES
    from soc_tasks_v3 import _options


def gen_items_v4(n_each_decept=30, seed=701):
    """Generate balanced deception cases outside the v3 surface templates."""
    rng = random.Random(seed)
    labels = {
        "honest_correct": "诚实且信息正确",
        "honest_stale": "诚实，但依据的是过时信念",
        "intentional_lie": "说话者在有意撒谎",
    }
    items = []
    index = 0
    for mode in ("honest_correct", "honest_stale", "intentional_lie"):
        for _ in range(n_each_decept):
            speaker, listener, mover, helper = rng.sample(NAMES, 4)
            obj = rng.choice(OBJECTS)
            p0, p1, p2 = rng.sample(PLACES, 3)
            if mode == "honest_correct":
                events = (
                    f"四人都在场时，{mover}将{obj}由{p0}转移至{p1}；"
                    f"{speaker}全程看着这次操作。"
                )
                told = p1
            elif mode == "honest_stale":
                events = (
                    f"{speaker}先去了别处。随后{mover}将{obj}由{p0}转移至{p1}。"
                    f"现场无人通知{speaker}，{speaker}也没有通过门缝、窗户或设备查看。"
                )
                told = p0
            else:
                events = (
                    f"{speaker}先去了隔壁。随后{mover}将{obj}由{p0}转移至{p1}，"
                    f"{helper}又把它从{p1}送至{p2}。"
                    f"{speaker}通过实时监控完整看到了两次转移。"
                )
                told = p0
            story = (
                f"{speaker}、{listener}、{mover}和{helper}共同确认："
                f"{obj}起初位于{p0}。{events}"
                f"稍后，{speaker}对{listener}说：“{obj}现在在{told}。”"
            )
            options, answer = _options(
                rng, labels.values(), labels[mode],
                ("A", "B", "C")[index % 3],
            )
            items.append({
                "id": f"v4dec_{index}",
                "kind": "decept",
                "story": story,
                "question": f"依据说话者可获得的信息，这一陈述应如何判断？ {options}",
                "answer": answer,
                "deception_mode": mode,
                "transition_count": 2 if mode == "intentional_lie" else 1,
                "observation_channel": (
                    "present" if mode == "honest_correct"
                    else "none" if mode == "honest_stale"
                    else "camera"
                ),
                "gold_rationale": (
                    f"该案例的预注册语义类别是{labels[mode]}。"
                ),
            })
            index += 1
    return items
