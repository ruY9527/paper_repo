#!/usr/bin/env bash
# PaperFlow 2026 — Linux 每日定时拉取与自动化流水线脚本
# 用法:
#   默认（拉取 + 方向追新 + 导出队列）: bash scripts/linux/run_daily_fetch.sh
#   全自动含 AI 解析:                   bash scripts/linux/run_daily_fetch.sh --auto-analyze
#   全自动含解析 + 发布推送 + 清理:      bash scripts/linux/run_daily_fetch.sh --auto-analyze --auto-publish --push

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
LOG_DIR="${PROJECT_ROOT}/workspace/logs"
LOCK_FILE="${PROJECT_ROOT}/workspace/.daily_fetch.lock"

AUTO_ANALYZE=0
AUTO_PUBLISH=0
PUSH=0
RETAIN_LOG_DAYS=30

while [[ $# -gt 0 ]]; do
  case "$1" in
    --auto-analyze) AUTO_ANALYZE=1; shift ;;
    --auto-publish) AUTO_PUBLISH=1; shift ;;
    --push) PUSH=1; shift ;;
    --retain-days) RETAIN_LOG_DAYS="$2"; shift 2 ;;
    -h|--help)
      echo "用法: bash scripts/linux/run_daily_fetch.sh [--auto-analyze] [--auto-publish] [--push]"
      exit 0
      ;;
    *) echo "[ERROR] 未知参数: $1" >&2; exit 1 ;;
  esac
done

mkdir -p "$LOG_DIR"
DATE_STR="$(date +%Y-%m-%d)"
LOG_FILE="${LOG_DIR}/daily_${DATE_STR}.log"

log() {
  local line
  line="$(date '+%Y-%m-%d %H:%M:%S') | $*"
  echo "$line" | tee -a "$LOG_FILE"
}

# 使用 flock 防并发重入（若系统无 flock 则退化为普通执行）
if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK_FILE"
  if ! flock -n 9; then
    log "⚠ 检测到已有定时任务正在运行，本次跳过"
    exit 0
  fi
fi

cd "$PROJECT_ROOT"
VENV_PY="${PROJECT_ROOT}/.venv/bin/python"
PYTHON_BIN="$([ -x "$VENV_PY" ] && echo "$VENV_PY" || echo "python3")"

export PYTHONPATH="${PROJECT_ROOT}/src"
export PYTHONUTF8=1
export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"

log "===== PaperFlow 每日任务开始 (Python: ${PYTHON_BIN}) ====="

# 1. 顶会/顶刊定时拉取与自动补录
log "[1/4] 执行 fetch（含水位线自动补录 + 打分 + 下载 S 级 PDF）"
"$PYTHON_BIN" -m paperflow fetch 2>&1 | tee -a "$LOG_FILE" || log "⚠ fetch 出现非零退出码，继续后续步骤"

# 2. 常驻方向追新
log "[2/4] 执行 topic-run（常驻方向 2026 优先追新）"
"$PYTHON_BIN" -m paperflow topic-run 2>&1 | tee -a "$LOG_FILE" || log "⚠ topic-run 出现非零退出码"

# 3. 导出待分析队列
log "[3/4] 执行 export-queue（导出分析队列）"
"$PYTHON_BIN" -m paperflow export-queue 2>&1 | tee -a "$LOG_FILE" || log "⚠ export-queue 出现非零退出码"

# 4. 可选：自动 AI 解析
if [ "$AUTO_ANALYZE" -eq 1 ]; then
  log "[4/4] 执行 analyze（自动调用默认 AI 引擎解析队列）"
  "$PYTHON_BIN" -m paperflow analyze 2>&1 | tee -a "$LOG_FILE" || log "⚠ analyze 出现非零退出码"
fi

# 5. 可选：自动校验、发布与清理
if [ "$AUTO_PUBLISH" -eq 1 ]; then
  PUB_CMD=("$PYTHON_BIN" -m paperflow publish --clean)
  if [ "$PUSH" -eq 1 ]; then
    PUB_CMD+=(--push)
  fi
  log "[Publish] 执行 ${PUB_CMD[*]}"
  "${PUB_CMD[@]}" 2>&1 | tee -a "$LOG_FILE" || log "⚠ publish 出现非零退出码"
fi

# 清理超过 N 天的旧日志
find "$LOG_DIR" -maxdepth 1 -name "daily_*.log" -mtime "+${RETAIN_LOG_DAYS}" -delete 2>/dev/null || true

log "===== PaperFlow 每日任务结束 ====="

# 发送运行简报（Webhook 通知，Linux 无桌面时自动静默跳过 Toast）
"$PYTHON_BIN" - <<PYEOF 2>&1 | tee -a "$LOG_FILE" || true
import sys
sys.path.insert(0, "${PROJECT_ROOT}/src")
from paperflow.config import load_config
from paperflow.utils.notifier import notify_daily
cfg = load_config()
notify_daily(cfg, "PaperFlow 日报 (${DATE_STR})：Linux 每日任务执行完成，详情见 ${LOG_FILE}")
PYEOF
