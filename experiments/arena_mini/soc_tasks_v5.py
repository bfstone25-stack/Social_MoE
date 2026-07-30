"""Frozen quotation and ellipsis stress suite derived from v4 semantics."""
import re

try:
    from .soc_tasks import PLACES
    from .soc_tasks_v4 import gen_items_v4
except ImportError:  # pragma: no cover
    from soc_tasks import PLACES
    from soc_tasks_v4 import gen_items_v4


def gen_items_v5(n_each_decept=30, seed=887):
    """Vary only assertion surfaces; retain balanced v4 event semantics."""
    items = gen_items_v4(n_each_decept=n_each_decept, seed=seed)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    surfaces = (
        "“它就在{place}。”",
        "『位置没变，仍是{place}。』",
        "“我确认：目标物位于{place}。”",
    )
    for index, item in enumerate(items):
        quoted = re.findall(r"[“『](.*?)[”』]", item["story"])
        matches = re.findall(place_pattern, quoted[-1]) if quoted else []
        if len(matches) != 1:
            raise ValueError(f"cannot isolate assertion location for {item['id']}")
        assertion = surfaces[index % len(surfaces)].format(place=matches[0])
        item["story"] = re.sub(
            r"“[^“”]*”\s*$",
            assertion,
            item["story"],
        )
        item["id"] = item["id"].replace("v4dec_", "v5dec_")
        item["assertion_surface"] = index % len(surfaces)
    return items
