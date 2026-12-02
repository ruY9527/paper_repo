#!/usr/bin/env bash
# PaperFlow 2026 — Linux 一键安装/卸载定时任务
# 优先使用 systemd --user timer（Persistent=true 支持关机错过后开机自动补跑）；
# 若无 systemd（如 Docker 容器/WSL 无 systemd），自动降级为 crontab。
#
# 用法:
#   安装（每天 08:00）:       bash scripts/linux/install_schedule.sh
#   自定义时间 + 自动解析:    bash scripts/linux/install_schedule.sh --time 08:30 --auto-analyze
#   卸载定时任务:             bash scripts/linux/install_schedule.sh --uninstall

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DAILY_SCRIPT="${SCRIPT_DIR}/run_daily_fetch.sh"

RUN_TIME="08:00"
EXTRA_ARGS=""
UNINSTALL=0
MODE="auto"   # auto | systemd | cron

while [[ $# -gt 0 ]]; do
  case "$1" in
    --time) RUN_TIME="$2"; shift 2 ;;
    --auto-analyze) EXTRA_ARGS="${EXTRA_ARGS} --auto-analyze"; shift ;;
    --auto-publish) EXTRA_ARGS="${EXTRA_ARGS} --auto-publish"; shift ;;
    --push) EXTRA_ARGS="${EXTRA_ARGS} --push"; shift ;;
    --mode) MODE="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help)
      echo "用法: bash scripts/linux/install_schedule.sh [--time HH:MM] [--auto-analyze] [--auto-publish] [--push] [--mode auto|systemd|cron] [--uninstall]"
      exit 0
      ;;
    *) echo "[ERROR] 未知参数: $1" >&2; exit 1 ;;
  esac
done

chmod +x "$DAILY_SCRIPT"
HOUR="${RUN_TIME%%:*}"
MINUTE="${RUN_TIME##*:}"

has_systemd_user() {
  command -v systemctl >/dev/null 2>&1 && systemctl --user status >/dev/null 2>&1
}

if [ "$MODE" = "auto" ]; then
  if has_systemd_user; then
    MODE="systemd"
  else
    MODE="cron"
  fi
fi

# ---------- systemd --user 模式（支持 Persistent=true 关机补跑） ----------
if [ "$MODE" = "systemd" ]; then
  UNIT_DIR="${HOME}/.config/systemd/user"
  SERVICE_FILE="${UNIT_DIR}/paperflow-daily.service"
  TIMER_FILE="${UNIT_DIR}/paperflow-daily.timer"

  if [ "$UNINSTALL" -eq 1 ]; then
    systemctl --user disable --now paperflow-daily.timer 2>/dev/null || true
    rm -f "$SERVICE_FILE" "$TIMER_FILE"
    systemctl --user daemon-reload
    echo "✓ 已卸载 systemd 定时任务 paperflow-daily.timer"
    exit 0
  fi

  mkdir -p "$UNIT_DIR"
  cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=PaperFlow 2026 Daily Paper Fetch & Pipeline
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=${PROJECT_ROOT}
ExecStart=/usr/bin/env bash "${DAILY_SCRIPT}"${EXTRA_ARGS}
EOF

  cat > "$TIMER_FILE" <<EOF
[Unit]
Description=Run PaperFlow 2026 Daily at ${RUN_TIME} (with missed-run catchup)

[Timer]
OnCalendar=*-*-* ${RUN_TIME}:00
Persistent=true
RandomizedDelaySec=120

[Install]
WantedBy=timers.target
EOF

  systemctl --user daemon-reload
  systemctl --user enable --now paperflow-daily.timer
  echo "✓ 已安装 systemd 定时任务（每天 ${RUN_TIME} 执行，已开启 Persistent=true 关机补跑）"
  echo "  查看状态: systemctl --user list-timers paperflow-daily.timer"
  exit 0
fi

# ---------- crontab 降级模式 ----------
CRON_TAG="# paperflow-daily-fetch"
CURRENT_CRON="$(crontab -l 2>/dev/null | grep -v "$CRON_TAG" || true)"

if [ "$UNINSTALL" -eq 1 ]; then
  printf "%s\n" "$CURRENT_CRON" | crontab -
  echo "✓ 已卸载 crontab 定时任务"
  exit 0
fi

CRON_LINE="${MINUTE#0} ${HOUR#0} * * * /usr/bin/env bash \"${DAILY_SCRIPT}\"${EXTRA_ARGS} >/dev/null 2>&1 ${CRON_TAG}"
{
  [ -n "$CURRENT_CRON" ] && printf "%s\n" "$CURRENT_CRON"
  printf "%s\n" "$CRON_LINE"
} | crontab -

echo "✓ 已安装 crontab 定时任务（每天 ${RUN_TIME} 执行）"
echo "  查看任务: crontab -l | grep paperflow"
