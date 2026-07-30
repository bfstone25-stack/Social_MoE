"""Crossed discourse-marker by assertion-surface stress suite."""

try:
    from .soc_tasks_v6 import gen_items_v6
except ImportError:  # pragma: no cover
    from soc_tasks_v6 import gen_items_v6


def gen_items_v8(n_each_decept=30, seed=1279):
    """Cross three markers with all three v6 assertion surfaces."""
    items = gen_items_v6(n_each_decept=n_each_decept, seed=seed)
    markers = ("过了一会儿，", "最终，", "在这之后，")
    for index, item in enumerate(items):
        marker_index = (index // 3) % len(markers)
        if item["story"].count("稍后，") != 1:
            raise ValueError(f"unexpected discourse marker count for {item['id']}")
        item["story"] = item["story"].replace("稍后，", markers[marker_index])
        item["id"] = item["id"].replace("v6dec_", "v8dec_")
        item["discourse_marker"] = marker_index
    return items
