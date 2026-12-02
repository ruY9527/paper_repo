#!/usr/bin/env bash
# PaperFlow Studio — Linux 启动本地 Web 控制台（支持前台与 --daemon 后台模式）
# 用法:
#   前台启动:         bash scripts/linux/start_ui.sh
#   服务器后台运行:   bash scripts/linux/start_ui.sh --daemon --host 0.0.0.0 --port 8000

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

BIND_HOST="127.0.0.1"
PORT="8000"
DAEMON=0
OPEN_BROWSER=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --host) BIND_HOST="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --daemon|-d) DAEMON=1; shift ;;
    --open) OPEN_BROWSER=1; shift ;;
    -h|--help)
      echo "用法: bash scripts/linux/start_ui.sh [--host 127.0.0.1] [--port 8000] [--daemon] [--open]"
      exit 0
      ;;
    *) echo "[ERROR] 未知参数: $1" >&2; exit 1 ;;
  esac
done

cd "$PROJECT_ROOT"
VENV_PY="${PROJECT_ROOT}/.venv/bin/python"
PYTHON_BIN="$([ -x "$VENV_PY" ] && echo "$VENV_PY" || echo "python3")"

export PYTHONPATH="${PROJECT_ROOT}/src"
export PYTHONUTF8=1

LOG_DIR="${PROJECT_ROOT}/workspace/logs"
PID_FILE="${PROJECT_ROOT}/workspace/.ui.pid"
mkdir -p "$LOG_DIR"

# 检查是否已有后台实例在运行
if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "⚠ PaperFlow Studio 已在运行 (PID: ${OLD_PID}): http://${BIND_HOST}:${PORT}"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

CMD=("$PYTHON_BIN" -m paperflow ui --host "$BIND_HOST" --port "$PORT")
if [ "$OPEN_BROWSER" -eq 1 ] && [ "$DAEMON" -eq 0 ]; then
  CMD+=(--open)
fi

if [ "$DAEMON" -eq 1 ]; then
  LOG_FILE="${LOG_DIR}/ui.log"
  nohup "${CMD[@]}" >>"$LOG_FILE" 2>&1 </dev/null &
  NEW_PID=$!
  echo "$NEW_PID" > "$PID_FILE"
  sleep 1
  if kill -0 "$NEW_PID" 2>/dev/null; then
    echo "🚀 PaperFlow Studio 已在后台启动 (PID: ${NEW_PID})"
    echo "   地址: http://${BIND_HOST}:${PORT}"
    echo "   日志: ${LOG_FILE}"
    echo "   停止: bash scripts/linux/stop_ui.sh"
  else
    rm -f "$PID_FILE"
    echo "[ERROR] 启动失败，请查看日志: ${LOG_FILE}" >&2
    tail -n 20 "$LOG_FILE" >&2 || true
    exit 1
  fi
else
  echo "🚀 正在启动 PaperFlow Studio: http://${BIND_HOST}:${PORT}（按 Ctrl+C 停止）"
  exec "${CMD[@]}"
fi
