"""Frozen unquoted reported-speech stress suite derived from v4 semantics."""
import re

try:
    from .soc_tasks import PLACES
    from .soc_tasks_v4 import gen_items_v4
except ImportError:  # pragma: no cover
    from soc_tasks import PLACES
    from soc_tasks_v4 import gen_items_v4


def gen_items_v6(n_each_decept=30, seed=1061):
    """Replace only the final quoted assertion with unquoted reported speech."""
    items = gen_items_v4(n_each_decept=n_each_decept, seed=seed)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    surfaces = (
        "{speaker}向{listener}明确表示，{obj}的位置是{place}。",
        "{speaker}告知{listener}：{obj}仍在{place}。",
        "{speaker}的原话是，目标物就在{place}。",
    )
    for index, item in enumerate(items):
        match = re.search(
            rf"稍后，([^，]+)对([^说]+)说：“([^”]*?({place_pattern})[^”]*)。”$",
            item["story"],
        )
        if match is None:
            raise ValueError(f"cannot rewrite assertion for {item['id']}")
        speaker, listener, quoted, place = match.groups()
        obj = quoted.split("现在在", 1)[0]
        assertion = surfaces[index % len(surfaces)].format(
            speaker=speaker, listener=listener, obj=obj, place=place,
        )
        item["story"] = item["story"][:match.start()] + "稍后，" + assertion
        item["id"] = item["id"].replace("v4dec_", "v6dec_")
        item["assertion_surface"] = index % len(surfaces)
    return items
