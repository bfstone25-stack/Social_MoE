"""Frozen discourse-marker stress suite derived from unquoted v6."""

try:
    from .soc_tasks_v6 import gen_items_v6
except ImportError:  # pragma: no cover
    from soc_tasks_v6 import gen_items_v6


def gen_items_v7(n_each_decept=30, seed=1237):
    """Vary only the discourse marker introducing the reported assertion."""
    items = gen_items_v6(n_each_decept=n_each_decept, seed=seed)
    markers = ("过了一会儿，", "最终，", "在这之后，")
    for index, item in enumerate(items):
        marker = markers[index % len(markers)]
        if item["story"].count("稍后，") != 1:
            raise ValueError(f"unexpected discourse marker count for {item['id']}")
        item["story"] = item["story"].replace("稍后，", marker)
        item["id"] = item["id"].replace("v6dec_", "v7dec_")
        item["discourse_marker"] = index % len(markers)
    return items
