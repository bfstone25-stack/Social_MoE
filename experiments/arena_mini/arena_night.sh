#!/bin/bash
# arena_night.sh —— 等夜班训练队列收工后接卡跑 Social-Arena-Mini(论文复现实验)
# 协议: 完全照搬 train_with_yield.sh 的让位规矩 ——
#   跑之前 systemctl stop win-llm(apps 自动回落 pop CPU 车道, app 无感),
#   跑完/失败 都恢复 win-llm。断点续跑安全: run_eng/run_soc 都按 JSONL 跳过已完成 episode。
# 自锁: 只允许一个实例
exec 9>/tmp/arena_night.lock
flock -n 9 || { echo "[arena] 已有实例在跑, 退出"; exit 0; }

LOG=/root/arena_mini/arena_night.log
cd /root/arena_mini
source /root/miniconda3/bin/activate && conda activate unsloth
export PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1

echo "[arena] $(date '+%m-%d %H:%M') 排队等夜班训练队列收工..." >> "$LOG"
# 1. 等 night runner 彻底结束(进程消失), 不抢卡
while pgrep -f "train_app.py" >/dev/null || pgrep -f "night_runner.sh" >/dev/null; do
  sleep 120
done
echo "[arena] $(date '+%m-%d %H:%M') 夜班已收工, 按 yield 协议接卡" >> "$LOG"

# 2. 停 win-llm 让显存(收工必恢复, 见 trap)
systemctl stop win-llm 2>/dev/null
restore() {
  pkill -f llm_server.py 2>/dev/null
  systemctl start win-llm 2>/dev/null
  echo "[arena] $(date '+%m-%d %H:%M') win-llm 已恢复" >> "$LOG"
}
trap restore EXIT
sleep 5

# 3. 起底座服务并等就绪
nohup python llm_server.py > server.log 2>&1 &
SERVER_PID=$!
for i in $(seq 1 60); do
  curl -s --max-time 3 http://127.0.0.1:8008/ | grep -q '"ok"' && break
  kill -0 $SERVER_PID 2>/dev/null || { echo "[arena] !!! 底座启动失败, 见 server.log" >> "$LOG"; exit 1; }
  sleep 10
done
curl -s --max-time 3 http://127.0.0.1:8008/ | grep -q '"ok"' \
  || { echo "[arena] !!! 底座 10 分钟未就绪, 放弃" >> "$LOG"; exit 1; }
echo "[arena] $(date '+%m-%d %H:%M') 底座就绪, 开跑三条轨道" >> "$LOG"

# 4. 按优先级跑: SOC 便宜先出 Table2 → ENG(main→ablation→robust) → 校准仿真 → 汇总
python run_soc.py    >> run_soc.log 2>&1
echo "[arena] $(date '+%m-%d %H:%M') SOC 轨道完成" >> "$LOG"
python run_eng.py    >> run_eng.log 2>&1
echo "[arena] $(date '+%m-%d %H:%M') ENG 轨道完成" >> "$LOG"
python stress_sim.py >> stress.log  2>&1
python report.py     >> report.log  2>&1
echo "[arena] $(date '+%m-%d %H:%M') 全部完成, 报告在 results/REPORT.md" >> "$LOG"
touch ALL_DONE.flag
