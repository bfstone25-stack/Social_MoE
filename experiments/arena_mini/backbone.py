"""LLM 客户端:带磁盘缓存与用量记账(纯标准库)。

省资源妙招之一:每次调用按 (messages, max_tokens, temperature, seed) 哈希落盘缓存。
消融实验和断点重跑会命中大量相同调用,直接免费。
"""
import hashlib
import json
import os
import time
import urllib.request


def approx_tokens(text: str) -> int:
    """粗略 token 估算(中英混合按 1 token≈4 字符),用于通信开销记账。

    注意:这只用于"消息 token"这一论文指标的统一口径,不是模型真实 tokenizer。
    """
    return max(1, len(text) // 4)


class LLM:
    def __init__(self, url: str = "http://127.0.0.1:8008/chat",
                 cache_path: str = "cache/llm_cache.jsonl"):
        self.url = url
        self.cache_path = cache_path
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        self.cache = {}
        if os.path.exists(cache_path):
            with open(cache_path) as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                        self.cache[rec["key"]] = rec
                    except Exception:
                        pass  # 尾部半行(断电)容忍
        # 累计用量,跑完打印,方便估算下次预算
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0,
                      "calls": 0, "cache_hits": 0, "truncations": 0}

    def chat(self, messages, max_tokens=384, temperature=0.7, seed=0,
             adapter=None) -> str:
        # v2: adapter=参数隔离专家名(llm_server 里热切换),None=裸底座;进缓存键
        key = hashlib.sha256(json.dumps(
            [messages, max_tokens, temperature, seed, adapter],
            ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key in self.cache:
            self.usage["cache_hits"] += 1
            return self.cache[key]["text"]

        payload = json.dumps({
            "messages": messages, "max_tokens": max_tokens,
            "temperature": temperature, "seed": seed, "adapter": adapter,
        }).encode()
        last_err = None
        for attempt in range(3):  # 网络/服务抖动重试
            try:
                req = urllib.request.Request(
                    self.url, data=payload,
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=900) as resp:
                    out = json.loads(resp.read())
                break
            except Exception as e:
                last_err = e
                time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f"LLM server unreachable: {last_err}")

        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += out["usage"]["prompt_tokens"]
        self.usage["completion_tokens"] += out["usage"]["completion_tokens"]
        if out.get("truncated"):
            self.usage["truncations"] += 1

        rec = {"key": key, "text": out["text"], "usage": out["usage"],
               "truncated": out.get("truncated", False)}
        self.cache[key] = rec
        with open(self.cache_path, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return out["text"]
