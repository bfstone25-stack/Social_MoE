"""参数隔离专家的训练语料自生成(exp024→exp025 路线的 arena 落地)。

思路:两个 coder 专家按**领域**参数隔离——
  expert_a 字符串/解析领域;expert_b 数据结构/数值领域。
语料 = 用 7B 底座自生成:每个领域 30 个训练题(与 12 个评测任务零重叠)× 3 个采样,
过滤掉抽不出代码/编译不过的,各留 ~80 条。样本格式 {"prompt","solution"} 供 train_expert.py。

为什么自生成有效:目标不是教会新知识,而是把该领域的**作答分布**烙进 adapter
(exp007 结论:completion-only 微调 = 格式/风格对齐,+6~+20)——参数上真正分家,
让 R-MoE 路由和 ToM 切换有"值得切"的差异存在(exp024 的教训)。
"""
import json
import subprocess
import sys

from backbone import LLM
from methods import extract_code

DOMAIN_A = [  # 字符串/解析(与评测任务同域不同题)
    "统计字符串中每个元音出现次数,返回 dict",
    "把驼峰命名转下划线命名",
    "判断字符串是否回文(忽略大小写与空格)",
    "从文本中提取所有 email 地址返回列表",
    "把 'k1=v1;k2=v2' 格式解析成 dict",
    "字符串按单词反转('a b c'→'c b a')",
    "实现凯撒密码加密(偏移 n)",
    "去掉字符串中重复字符保持首次出现顺序",
    "把数字字符串按千分位加逗号",
    "统计段落中最高频的单词(忽略大小写)",
    "判断两个字符串编辑距离是否<=1",
    "把 markdown 链接 [t](u) 提取为 (t,u) 列表",
    "IPv4 地址合法性校验",
    "模板字符串替换 {name} 占位符",
    "查找字符串中最长不含重复字符的子串长度",
    "把蛇形命名转帕斯卡命名",
    "解析 'HH:MM:SS' 为总秒数",
    "字符串压缩 aab→a2b1 若更长则返回原串",
    "判断括号字符串的最少补全数",
    "提取 URL 的域名部分",
    "把查询串 a=1&b=2 解析为 dict",
    "首字母大写化每个单词(其余小写)",
    "移除字符串中的 HTML 标签",
    "计算两字符串的最长公共子串长度",
    "把罗马数字转整数的逆过程(整数转罗马)",
    "检查密码强度返回 0-4 等级",
    "按分隔符切分但保留引号内内容",
    "统计文本行数/词数/字符数(wc)",
    "把 CSV 一行转 json 对象(带表头)",
    "在句子中高亮关键词(用 ** 包裹)",
]
DOMAIN_B = [  # 数据结构/数值
    "合并两个有序列表为一个有序列表",
    "找列表中第 k 大的元素",
    "两数之和:返回和为 target 的两个下标",
    "计算列表的中位数",
    "实现简单栈类(push/pop/peek)",
    "二分查找返回下标或 -1",
    "列表去重并保持顺序",
    "计算斐波那契第 n 项(迭代法)",
    "找出列表中出现次数超过一半的元素",
    "旋转数组 k 位",
    "计算两个集合的 Jaccard 相似度",
    "嵌套列表拍平成一维",
    "实现最小堆的插入和弹出",
    "区间列表中插入新区间并合并",
    "计算移动中位数(窗口 k)",
    "判断数独 9x9 某行列是否合法",
    "矩阵转置",
    "计算列表的众数(可多个)",
    "用字典实现 LRU 缓存(容量 n)",
    "整数转二进制补码字符串(8位)",
    "判断链表式 dict 结构是否有环",
    "前缀和数组与区间求和",
    "计算标准差(总体)",
    "螺旋顺序遍历矩阵",
    "找数组中缺失的最小正整数",
    "股票买卖一次的最大利润",
    "把摄氏温度列表转华氏并四舍五入2位",
    "计算直方图中最大矩形面积",
    "阶乘尾零个数",
    "GCD 与 LCM 计算",
]


def compiles(code: str) -> bool:
    """样本质检:能编译 + 含函数定义。"""
    if "def " not in code:
        return False
    try:
        compile(code, "<gen>", "exec")
        return True
    except Exception:
        return False


def main():
    llm = LLM(cache_path="cache/expert_gen_cache.jsonl")
    style = {
        "a": "你是字符串处理与文本解析专家,偏好简洁的纯函数实现,输出 python 代码块。",
        "b": "你是数据结构与数值计算专家,偏好防御式编程、显式处理边界情况,输出 python 代码块。",
    }
    for tag, prompts in [("a", DOMAIN_A), ("b", DOMAIN_B)]:
        out_path = f"expert_data_{tag}.jsonl"
        rows = []
        for i, p in enumerate(prompts):
            for s in range(3):
                text = llm.chat(
                    [{"role": "system", "content": style[tag]},
                     {"role": "user", "content": f"实现函数:{p}。只给最终代码。"}],
                    max_tokens=320, temperature=0.8, seed=9000 + i * 10 + s)
                code = extract_code(text)
                if compiles(code):
                    rows.append({"prompt": f"实现函数:{p}。只给最终代码。",
                                 "solution": f"```python\n{code}\n```"})
            print(f"[gen-{tag}] {i+1}/{len(prompts)} kept={len(rows)}", flush=True)
        with open(out_path, "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"[gen-{tag}] wrote {len(rows)} -> {out_path}", flush=True)
    print(f"[usage] {llm.usage}", flush=True)


if __name__ == "__main__":
    main()
