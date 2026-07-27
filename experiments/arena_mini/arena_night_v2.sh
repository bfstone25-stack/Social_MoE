#!/bin/bash
# arena_night_v2.sh —— v2 战役编排:SOC加难 → 缩放梯队 → recovery → 参数隔离专家 → (14B best-effort)
# 与 v1 同款 yield 协议(等训练收工→停 win-llm→跑→恢复);阶段级断点(*.stage.done 标记)。
# 本轮默认只做 eval；训练与依赖新 adapter 的专家臂仅在显式授权时启用：
#   RUN_EXPERT_TRAINING=1 ./arena_night_v2.sh
RUN_EXPERT_TRAINING="${RUN_EXPERT_TRAINING:-0}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARENA_DIR="${ARENA_DIR:-$SCRIPT_DIR}"
CONDA_ROOT="${CONDA_ROOT:-/root/miniconda3}"
WIN_LLM_SERVICE="${WIN_LLM_SERVICE:-win-llm}"
QUEUE_MANAGED_GPU="${QUEUE_MANAGED_GPU:-0}"
exec 9>/tmp/arena_night.lock
flock -n 9 || { echo "[arena] 已有实例在跑, 退出"; exit 0; }

LOG="${ARENA_LOG:-$ARENA_DIR/arena_night.log}"
D="$ARENA_DIR"
cd $D
source "$CONDA_ROOT/bin/activate" && conda activate unsloth
export PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1

echo "[arena-v2] $(date '+%m-%d %H:%M') 排队等训练收工..." >> "$LOG"
while pgrep -f "train_app.py" >/dev/null || pgrep -f "night_runner.sh" >/dev/null; do
  sleep 120
done
echo "[arena-v2] $(date '+%m-%d %H:%M') 接卡(yield 协议)" >> "$LOG"
if [ "$QUEUE_MANAGED_GPU" != "1" ]; then
  systemctl stop "$WIN_LLM_SERVICE" 2>/dev/null
fi
restore() { pkill -f llm_server.py 2>/dev/null
            if [ "$QUEUE_MANAGED_GPU" != "1" ]; then systemctl start "$WIN_LLM_SERVICE" 2>/dev/null; fi
            echo "[arena-v2] $(date '+%m-%d %H:%M') win-llm 已恢复" >> "$LOG"; }
trap restore EXIT
sleep 5

start_server() {  # start_server <MODEL> [ADAPTERS]
  pkill -f llm_server.py 2>/dev/null; sleep 5
  MODEL="$1" ADAPTERS="$2" nohup python llm_server.py > server.log 2>&1 &
  for i in $(seq 1 90); do
    curl -s --max-time 3 http://127.0.0.1:8008/ | grep -q '"ok"' && return 0
    sleep 10
  done
  echo "[arena-v2] !!! 底座 $1 15min 未就绪" >> "$LOG"; return 1
}

stage() {  # stage <名字> <命令...>  — 带断点标记
  local name=$1; shift
  [ -f "$D/$name.stage.done" ] && { echo "[arena-v2] 跳过已完成阶段 $name" >> "$LOG"; return 0; }
  echo "[arena-v2] $(date '+%m-%d %H:%M') ==> $name" >> "$LOG"
  "$@" >> "$D/$name.log" 2>&1 && touch "$D/$name.stage.done" \
    || echo "[arena-v2] !!! $name 失败(继续后续阶段)" >> "$LOG"
}

Q7=unsloth/Qwen2.5-7B-Instruct-bnb-4bit

# ---- 1. SOC v2(加难) @7B ----
start_server $Q7 || exit 1
stage soc_v2 python run_soc_v2.py

# ---- 2. 缩放梯队 1.5B / 3B(main+robust, 2 seeds) ----
if start_server unsloth/Qwen2.5-1.5B-Instruct-bnb-4bit; then
  RESULTS=results/eng_1.5b.jsonl SEEDS=1,2 stage ladder_1.5b python run_eng.py main robust
fi
if start_server unsloth/Qwen2.5-3B-Instruct-bnb-4bit; then
  RESULTS=results/eng_3b.jsonl SEEDS=1,2 stage ladder_3b python run_eng.py main robust
fi

# ---- 3. recovery(确定性掉线) + 4. 专家语料 @7B ----
start_server $Q7 || exit 1
stage recovery python run_eng.py recovery
stage expert_data python gen_expert_data.py

# ---- 5/6. 可选:训练两个参数隔离专家 + 专家臂评测 ----
# 默认跳过，以保证当前战役是严格的 eval-only 流程。
if [ "$RUN_EXPERT_TRAINING" = "1" ]; then
  if [ ! -f "$D/train_experts.stage.done" ]; then
    pkill -f llm_server.py; sleep 8
    echo "[arena-v2] $(date '+%m-%d %H:%M') ==> train experts" >> "$LOG"
    { python train_expert.py --tag a && python train_expert.py --tag b; } \
        >> "$D/train_experts.log" 2>&1 && touch "$D/train_experts.stage.done" \
        || echo "[arena-v2] !!! 专家训练失败" >> "$LOG"
  fi

  if [ -d ~/models/lora/arena-expert-a ] && [ -d ~/models/lora/arena-expert-b ]; then
    if start_server $Q7 "expert_a=$HOME/models/lora/arena-expert-a,expert_b=$HOME/models/lora/arena-expert-b"; then
      RESULTS=results/eng_expert.jsonl SEEDS=1,2 stage expert_arm python run_eng.py expert
    fi
  fi
else
  echo "[arena-v2] eval-only: 跳过专家训练与 adapter 专家臂（设 RUN_EXPERT_TRAINING=1 才启用）" >> "$LOG"
fi

# ---- 7. 14B best-effort(下载完成才跑; 1 seed main) ----
if ls ~/.cache/huggingface/hub | grep -q "Qwen2.5-14B-Instruct-bnb-4bit"; then
  if MAX_SEQ=4096 PROMPT_CAP=3400 start_server unsloth/Qwen2.5-14B-Instruct-bnb-4bit; then
    RESULTS=results/eng_14b.jsonl SEEDS=1 stage ladder_14b python run_eng.py main
  fi
else
  echo "[arena-v2] 14B 未下载完成, 跳过(可下夜补)" >> "$LOG"
fi

echo "[arena-v2] $(date '+%m-%d %H:%M') v2 全部阶段结束" >> "$LOG"
touch $D/V2_DONE.flag
