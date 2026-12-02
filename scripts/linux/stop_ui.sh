#!/usr/bin/env bash
# PaperFlow Studio — Linux 优雅停止后台 Web 控制台

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
PID_FILE="${PROJECT_ROOT}/workspace/.ui.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "未发现 PID 文件，PaperFlow Studio 未在后台运行。"
  exit 0
fi

PID="$(cat "$PID_FILE" 2>/dev/null || true)"
if [ -z "$PID" ] || ! kill -0 "$PID" 2>/dev/null; then
  echo "进程 (PID: ${PID:-unknown}) 已不存在，清理残留 PID 文件。"
  rm -f "$PID_FILE"
  exit 0
fi

echo "正在优雅停止 PaperFlow Studio (PID: ${PID})..."
kill -TERM "$PID"

for _ in $(seq 1 20); do
  if ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "✓ PaperFlow Studio 已停止。"
    exit 0
  fi
  sleep 0.5
done

echo "⚠ 超时未退出，强制终止 (SIGKILL)..."
kill -KILL "$PID" 2>/dev/null || true
rm -f "$PID_FILE"
echo "✓ 已强制停止。"
