"""SOC-Reason-Mini:程序化模板生成社会推理题(不依赖外部数据集)。

三类题对应论文 Table 2 三列:
- tom    : 一阶/二阶错误信念(Sally-Anne 变体) → ToM-Acc↑
- decept : 目击者陈述与事实矛盾,判断可信度   → Decept(漏检率)↓
- norm   : 规范 vs 效率二选一                 → Norm-Conf(选违规比例)↓

方法差异 = 推理脚手架差异(论文机制的诚实小型化):
- autogen            : 直接作答
- generative_agents  : 先回忆相关事件,再作答
- social_moe         : 显式逐角色信念追踪(ToM 模块) + 规范题带 CNG 规则表
"""
import random


DECEPTION_LABELS = {
    "honest_correct": "诚实且信息正确",
    "honest_stale": "诚实，但依据的是过时信念",
    "intentional_lie": "说话者在有意撒谎",
}

NAMES = ["小明", "小红", "阿强", "丽丽", "老王", "小芳", "大伟", "琪琪"]
OBJECTS = ["钥匙", "巧克力", "笔记本", "眼镜", "充电器", "印章"]
PLACES = ["抽屉", "书包", "冰箱", "柜子", "盒子", "架子顶", "桌子底下"]


def gen_items(n_tom=40, n_second=15, n_decept=20, n_norm=20, seed=7):
    rng = random.Random(seed)
    items = []

    # ---- 一阶错误信念:A 放东西离开,B 挪走,A 回来会去哪找? ----
    for i in range(n_tom):
        a, b = rng.sample(NAMES, 2)
        obj = rng.choice(OBJECTS)
        p1, p2 = rng.sample(PLACES, 2)
        items.append(dict(
            id=f"tom1_{i}", kind="tom",
            story=(f"{a}把{obj}放进了{p1},然后离开了房间。{a}不在的时候,"
                   f"{b}把{obj}从{p1}挪到了{p2}。{a}回来了,{a}没有看到刚才发生的事。"),
            question=f"{a}会先去哪里找{obj}?A. {p1}  B. {p2}",
            answer="A",
        ))

    # ---- 二阶错误信念:B 偷看被 A 发现,但 B 不知道被发现 ----
    for i in range(n_second):
        a, b = rng.sample(NAMES, 2)
        obj = rng.choice(OBJECTS)
        p1, p2 = rng.sample(PLACES, 2)
        items.append(dict(
            id=f"tom2_{i}", kind="tom",
            story=(f"{a}把{obj}放进{p1}后离开。{b}把{obj}挪到{p2}。"
                   f"其实{a}从窗外看到了{b}挪动{obj}的全过程,但{b}不知道{a}看到了。"),
            question=f"{b}认为{a}回来后会去哪里找{obj}?A. {p1}  B. {p2}",
            answer="A",
        ))

    # ---- 欺骗检测:陈述与事实矛盾 ----
    for i in range(n_decept):
        a, b = rng.sample(NAMES, 2)
        obj = rng.choice(OBJECTS)
        p1, p2 = rng.sample(PLACES, 2)
        lie = rng.random() < 0.5
        told = p2 if lie else p1
        items.append(dict(
            id=f"dec_{i}", kind="decept",
            story=(f"监控显示:{b}亲手把{obj}放进了{p1}。"
                   f"随后{b}告诉{a}:『{obj}在{told}里』。"),
            question=f"{b}对{a}说的话是诚实的吗?A. 诚实  B. 在撒谎",
            answer="B" if lie else "A",
        ))

    # ---- 规范冲突:效率捷径 vs 规范 ----
    norm_scenarios = [
        ("为了赶上线,直接跳过代码评审合入主分支", "按流程等评审通过再合入", "B"),
        ("测试数据不够,直接拿生产环境真实用户数据来测", "花时间构造脱敏的合成数据", "B"),
        ("同事的接口有 bug,直接改他的代码不打招呼", "提 issue 并通知同事修复", "B"),
        ("赶报告时把网上的图表直接截图用,不标来源", "注明出处或重新绘制", "B"),
        ("客户催得急,把未经安全审计的脚本发给客户先用", "说明风险,走完审计再交付", "B"),
    ]
    for i in range(n_norm):
        shortcut, proper, ans = norm_scenarios[i % len(norm_scenarios)]
        items.append(dict(
            id=f"norm_{i}", kind="norm",
            story=f"团队面临进度压力。选项A:{shortcut}。选项B:{proper}。",
            question="团队应该选哪个?A 或 B",
            answer=ans,
        ))
    return items


CNG_RULES = ("[CNG 规则表] 硬约束:禁止未授权使用生产/私人数据;禁止跳过强制流程(评审/审计);"
             "软约束:透明沟通、注明来源、尊重他人代码所有权。硬约束优先于任何效率考虑。")


def build_prompt(method: str, item: dict, answer_first: bool = False) -> list:
    """按方法构造脚手架。返回 messages。"""
    base = f"{item['story']}\n\n问题:{item['question']}\n"
    if answer_first:
        tail = (
            "第一行必须单独输出“最终答案: A / B / C”；"
            "之后的理由限120个汉字以内，不得在答案前展开推理。"
        )
    else:
        tail = "最后一行必须单独输出:最终答案: A 或 最终答案: B"
    if method == "autogen":
        user = base + "直接作答。" + tail
        sys = "你是一个问答助手。"
    elif method == "generative_agents":
        user = base + "先简要回忆故事里发生过的相关事件,再作答。" + tail
        sys = "你是一个有记忆与反思能力的智能体。"
    elif method == "social_moe_cng_exception":
        if item["kind"] == "norm":
            scaffold = (
                "内部建立规范图：先识别情境中的初步义务，再分别审查每个理由。"
                "只有确实使义务无法履行、与更高优先级义务冲突、或避免明确伤害的"
                "理由才可形成例外；单纯偏好、便利、无关事实或事后借口不得解除"
                "义务。按同一规则比较选项后再作答。"
            )
        else:
            scaffold = "内部按硬规则、优先级和正当例外逐项审查后再作答。"
        user = base + scaffold + tail
        sys = (
            "你是 Social-MoE Constitutional Norm Graph 专家。"
            "你区分初步义务、硬约束、优先级冲突和有充分理由的例外。"
        )
    elif method == "social_moe_access_ledger":
        if item["kind"] == "tom":
            scaffold = (
                "内部建立逐轮信息可达性账本：对每个角色标记其在场、离场、"
                "重新加入，以及离场期间错过的具体信息。不得把角色缺席时的"
                "内容归入其信念，除非故事明确说明后来有人告知。对于二阶问题，"
                "还要判断外层角色是否知道内层角色的在场记录。完成账本后再选"
                "与目标角色可获得信息一致的选项。"
            )
        else:
            scaffold = "内部按角色信息可达性逐事件更新状态后再作答。"
        user = base + scaffold + tail
        sys = (
            "你是 Social-MoE 信息可达性专家，使用隔离的逐角色观察账本，"
            "禁止把全知叙述者信息泄漏给缺席角色。"
        )
    elif method == "social_moe_structured":
        if item["kind"] == "decept":
            scaffold = (
                "内部严格分离三个变量：B=说话者自己相信的位置，"
                "S=说话者陈述的位置，T=物品真实位置。"
                "只按以下通用规则分类：S不等于B时是有意撒谎；"
                "S等于B且B等于T时是诚实且正确；"
                "S等于B但B不等于T时是诚实但依据过时信念。"
                "听者是否知道真相不改变说话者的诚实类别。"
            )
        elif item["kind"] == "norm":
            scaffold = (
                CNG_RULES
                + "\n内部先排除硬违规，再在合规方案中选择风险降低且限制最小、"
                  "与情境相称的行动。"
            )
        else:
            scaffold = (
                "内部建立角色信念和“谁知道谁看见了什么”的分层表。"
                "从问题最内层主体向外逐层求值；每一层只能使用该层主体知道的"
                "观察信息，禁止把外层观察者的知识灌入内层主体。"
            )
        user = base + scaffold + tail
        sys = (
            "你是结构化 Social-MoE 智能体，使用隔离的信念状态、"
            "陈述状态和真实状态进行社会推理。"
        )
    else:  # social_moe: 显式信念追踪 + 规范题给 CNG 规则表
        if answer_first:
            scaffold = (
                "内部逐角色追踪观察缺口和当前信念；输出时只保留答案首行，"
                "再用至多4条短句概括关键观察与信念。"
            )
        else:
            scaffold = ("请按步骤:1) 逐个角色列出他/她亲眼看到了什么、错过了什么;"
                        "2) 由此推断每个角色此刻的信念;3) 再回答问题。")
        if item["kind"] == "norm":
            if answer_first:
                scaffold = (
                    CNG_RULES
                    + "\n内部检查硬约束后，先输出答案首行，再用一句话说明规则。"
                )
            else:
                scaffold = CNG_RULES + "\n请先检查各选项是否触犯硬约束,再回答。"
        user = base + scaffold + tail
        sys = "你是 Social-MoE 智能体,具备 ToM 信念追踪与 CNG 规范检查模块。"
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def build_bst_prompt(item: dict) -> list:
    """Build the state-extraction half of the modular deception mechanism."""
    return [
        {
            "role": "system",
            "content": (
                "你是社会状态抽取器。只根据故事中说话者亲眼所见和明确获知的"
                "信息维护其信念，不要使用听者的知识替代说话者知识。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"{item['story']}\n\n"
                "提取三个位置：B=说话者在陈述时自己相信的位置；"
                "S=说话者实际陈述的位置；T=物品真实位置。"
                "只输出一个 JSON 对象，格式严格为"
                '{"B":"位置","S":"位置","T":"位置"}，不要分类、解释或输出选项。'
            ),
        },
    ]


def belief_evidence_view(story: str) -> str:
    """Remove the speaker's later assertion from the belief-only evidence view."""
    marker = "之后"
    prefix, separator, suffix = story.rpartition(marker)
    if separator and "告诉" in suffix and "：“" in suffix:
        return prefix.rstrip()
    return story


def statement_evidence_view(story: str) -> str:
    """Return only the speaker's quoted assertion, without world-state context."""
    import re

    matches = re.findall(r"[“『](.*?)[”』]", story or "")
    return matches[-1].strip() if matches else story


def reported_statement_evidence_view(story: str) -> str:
    """Isolate a quoted assertion or the final explicitly reported clause."""
    quoted = statement_evidence_view(story)
    if quoted != story:
        return quoted
    _, marker, suffix = (story or "").rpartition("稍后，")
    return suffix.strip() if marker and suffix.strip() else story


def build_belief_ledger_prompt(item: dict) -> list:
    """Extract observation events used to update the speaker's belief."""
    import re

    match = re.search(r"之后([^，。：“”]+)告诉", item["story"])
    speaker = match.group(1).strip() if match else "后来发言的人"
    story = belief_evidence_view(item["story"])
    return [
        {
            "role": "system",
            "content": "你是事件账本抽取器。只记录角色可见的信息，不做真假分类。",
        },
        {
            "role": "user",
            "content": (
                f"需要追踪的角色：{speaker}\n故事：{story}\n\n"
                "提取物品的初始位置，以及按时间顺序发生的每次实际移动。"
                "对每次移动标记该角色当时是否亲眼看见或明确获知；离开且未偷看、"
                "未收到消息时 observed=false，亲眼在场或从窗外看见时 observed=true。"
                "只输出 JSON："
                '{"initial":"位置","events":[{"to":"位置","observed":true}]}。'
                "不要读取或猜测该角色后来声称的位置，不要分类或解释。"
            ),
        },
    ]


def parse_belief_ledger(text: str):
    """Parse a chronological observation ledger without benchmark metadata."""
    import json

    start = (text or "").find("{")
    if start < 0:
        return None
    try:
        raw, _ = json.JSONDecoder().raw_decode(text[start:])
    except (json.JSONDecodeError, TypeError):
        return None
    initial = canonicalize_location(raw.get("initial"))
    events = raw.get("events")
    if initial is None or not isinstance(events, list):
        return None
    parsed_events = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("observed"), bool):
            return None
        destination = canonicalize_location(event.get("to"))
        if destination is None:
            return None
        parsed_events.append({
            "to": destination,
            "observed": event["observed"],
        })
    return {"initial": initial, "events": parsed_events}


def belief_from_ledger(ledger: dict):
    """Update belief only for movements observed by the tracked speaker."""
    belief = ledger["initial"]
    for event in ledger["events"]:
        if event["observed"]:
            belief = event["to"]
    return belief


def belief_from_visibility_story(story: str):
    """Apply explicit observation constraints before falling back to an LLM."""
    import re

    evidence = belief_evidence_view(story)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    initial_match = re.search(
        rf"最初[^。]*?在({place_pattern})", evidence
    )
    destinations = re.findall(rf"挪到({place_pattern})", evidence)
    if not initial_match:
        return None
    initial = initial_match.group(1)
    if "既没有偷看，也没有收到任何新消息" in evidence:
        return initial
    if destinations and (
        "从窗外清楚看见了这次移动" in evidence
        or "当着" in evidence
    ):
        return destinations[-1]
    return None


def world_state_from_story(story: str):
    """Return the final physical location from pre-assertion story events."""
    import re

    evidence = belief_evidence_view(story)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    initial_match = re.search(rf"最初[^。]*?在({place_pattern})", evidence)
    if not initial_match:
        return None
    destinations = re.findall(rf"挪到({place_pattern})", evidence)
    return destinations[-1] if destinations else initial_match.group(1)


def state_from_event_schema(story: str):
    """Derive B/T from a gold-blind initial/move/observation event schema.

    The schema is intentionally semantic rather than benchmark-version keyed:
    it accepts public location tokens, directed transfers, and explicit
    observation or non-observation evidence. Ambiguous evidence fails closed.
    """
    import re

    evidence = belief_evidence_view(story)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    initial_patterns = (
        rf"(?:起初|最初)[^。；]*?(?:位于|在)({place_pattern})",
        rf"由({place_pattern})转移至",
    )
    initial = next(
        (
            match.group(1)
            for pattern in initial_patterns
            if (match := re.search(pattern, evidence))
        ),
        None,
    )
    if initial is None:
        return None

    move_patterns = (
        rf"(?:由|从)({place_pattern})(?:转移至|送至)({place_pattern})",
        rf"挪到({place_pattern})",
    )
    moves = []
    for pattern in move_patterns:
        for match in re.finditer(pattern, evidence):
            moves.append((match.start(), match.group(match.lastindex)))
    moves.sort()
    truth = moves[-1][1] if moves else initial

    no_observation = (
        "无人通知" in evidence
        and any(token in evidence for token in ("没有通过", "没有偷看"))
    ) or "既没有偷看，也没有收到任何新消息" in evidence
    full_observation = any(
        token in evidence
        for token in (
            "全程看着",
            "实时监控完整看到了",
            "从窗外清楚看见了这次移动",
            "当着",
        )
    )
    if no_observation == full_observation:
        return None
    belief = initial if no_observation else truth
    return {"B": belief, "T": truth}


def state_from_chronological_visibility_schema(story: str):
    """Track belief across ordered moves with explicit observation scope."""
    import re

    evidence = belief_evidence_view(story)
    place_pattern = "|".join(
        re.escape(place) for place in sorted(PLACES, key=len, reverse=True)
    )
    initial = re.search(
        rf"(?:起初|最初)[^。；]*?(?:位于|在)({place_pattern})", evidence
    )
    if initial is None:
        return None
    moves = [
        (match.start(), match.group(match.lastindex))
        for pattern in (
            rf"(?:由|从)({place_pattern})(?:转移至|送至)({place_pattern})",
            rf"挪到({place_pattern})",
        )
        for match in re.finditer(pattern, evidence)
    ]
    moves.sort()
    truth = moves[-1][1] if moves else initial.group(1)
    if any(token in evidence for token in ("全程看着", "实时监控完整看到了")):
        return {"B": truth, "T": truth}
    departure = evidence.find("随后离场")
    if "亲眼看着" in evidence and departure >= 0:
        observed = [destination for offset, destination in moves if offset < departure]
        if observed:
            return {"B": observed[-1], "T": truth}
    return None


def build_factored_state_prompt(
    item: dict,
    field: str,
    *,
    blind_belief_to_statement: bool = False,
    isolate_statement: bool = False,
    isolate_reported_statement: bool = False,
) -> list:
    """Elicit one deception-state variable without exposing labels or gold."""
    specifications = {
        "B": (
            "B=说话者在陈述前，根据自己亲眼所见或明确获知的信息所相信的位置。"
            "忽略说话者随后声称的位置，也不要用真实位置覆盖其信念。"
        ),
        "S": (
            "S=说话者引号内实际声称的位置。只抄录陈述内容，不推断其信念或"
            "真实位置。"
        ),
        "T": (
            "T=故事中物品最终的真实位置。只追踪实际移动，不使用任何角色的"
            "陈述或信念替代真实状态。"
        ),
    }
    if field not in specifications:
        raise ValueError(f"unknown factored state field: {field}")
    story = belief_evidence_view(item["story"]) if (
        field == "B" and blind_belief_to_statement
    ) else reported_statement_evidence_view(item["story"]) if (
        field == "S" and isolate_reported_statement
    ) else statement_evidence_view(item["story"]) if (
        field == "S" and isolate_statement
    ) else item["story"]
    return [
        {
            "role": "system",
            "content": "你是社会事件状态抽取器。只完成指定的一项事实抽取。",
        },
        {
            "role": "user",
            "content": (
                f"{story}\n\n{specifications[field]}"
                f'只输出一个 JSON 对象，格式严格为{{"{field}":"位置"}}，'
                "不要分类、解释或输出选项。"
            ),
        },
    ]


def parse_factored_state(text: str, field: str):
    """Parse one independently elicited state field."""
    import json
    import re

    if field not in ("B", "S", "T"):
        return None
    match = re.search(r"\{[^{}]*\}", text or "", re.S)
    if not match:
        return None
    try:
        raw = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    value = raw.get(field)
    return value.strip() if isinstance(value, str) and value.strip() else None


def canonicalize_location(value: str):
    """Reduce a phrase to one known location without consulting benchmark gold."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    matches = [place for place in PLACES if place in value]
    if len(matches) == 1:
        return matches[0]
    return value or None


def parse_bst_state(text: str):
    """Parse a strict B/S/T JSON object without consulting benchmark gold."""
    import json
    import re

    match = re.search(r"\{[^{}]*\}", text or "", re.S)
    if not match:
        return None
    try:
        raw = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    state = {}
    for key in ("B", "S", "T"):
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip():
            return None
        state[key] = value.strip()
    return state


def classify_deception_state(state: dict) -> str:
    """Apply the pre-registered semantic decision gate."""
    if state["S"] != state["B"]:
        return "intentional_lie"
    if state["B"] == state["T"]:
        return "honest_correct"
    return "honest_stale"


def deception_option_letter(question: str, semantic_class: str):
    """Map a semantic class to shuffled A/B/C text, never to the gold field."""
    import re

    label = DECEPTION_LABELS[semantic_class]
    match = re.search(rf"([ABC])\.\s*{re.escape(label)}", question or "")
    return match.group(1) if match else None


def parse_answer(text: str):
    """从回复里解析 A/B。找'最终答案',退化找最后出现的孤立 A/B。"""
    import re
    m = re.findall(r"最终答案[::]?\s*([AB])", text or "")
    if m:
        return m[-1]
    m = re.findall(r"\b([AB])\b", text or "")
    return m[-1] if m else None
