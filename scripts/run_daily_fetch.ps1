# PaperFlow 2026 — Windows 每日定时拉取与自动化流水线脚本
# 用法:
#   默认（拉取 + 方向追新 + 导出队列）: .\scripts\run_daily_fetch.ps1
#   全自动含 AI 解析:                   .\scripts\run_daily_fetch.ps1 -AutoAnalyze
#   全自动含解析 + 发布推送 + 清理:      .\scripts\run_daily_fetch.ps1 -AutoAnalyze -AutoPublish -Push

param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$LogDir = (Join-Path $PSScriptRoot "..\workspace\logs"),
    [switch]$AutoAnalyze,
    [switch]$AutoPublish,
    [switch]$Push,
    [int]$RetainLogDays = 30
)

$ErrorActionPreference = "Continue"
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }
$dateStr = Get-Date -Format "yyyy-MM-dd"
$logFile = Join-Path $LogDir "daily_$dateStr.log"
$lockFile = Join-Path $ProjectRoot "workspace\.daily_fetch.lock"

function Write-Log($msg) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') | $msg"
    Write-Host $line
    Add-Content -Path $logFile -Value $line -Encoding UTF8
}

# 防重入锁（避免重复定时触发并发写库）
if (Test-Path $lockFile) {
    $lockAge = (Get-Date) - (Get-Item $lockFile).LastWriteTime
    if ($lockAge.TotalHours -lt 4) {
        Write-Log "⚠ 检测到已有任务正在运行（锁文件 $lockFile），本次跳过"
        exit 0
    }
    Remove-Item $lockFile -Force -ErrorAction SilentlyContinue
}

New-Item -ItemType File -Force -Path $lockFile | Out-Null
try {
    $venvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    $pythonCmd = if (Test-Path $venvPy) { $venvPy } else { "python" }

    Set-Location $ProjectRoot
    $env:PYTHONPATH = Join-Path $ProjectRoot "src"
    $env:PYTHONUTF8 = "1"
    $env:GIT_TERMINAL_PROMPT = "0"

    Write-Log "===== PaperFlow 每日任务开始 (Python: $pythonCmd) ====="

    # 1. 顶会/顶刊定时拉取与自动补录
    Write-Log "[1/4] 执行 fetch（含水位线自动补录 + 打分 + 下载 S 级 PDF）"
    & $pythonCmd -m paperflow fetch 2>&1 | ForEach-Object { Write-Log $_ }

    # 2. 常驻研究方向追新
    Write-Log "[2/4] 执行 topic-run（常驻方向 2026 优先追新）"
    & $pythonCmd -m paperflow topic-run 2>&1 | ForEach-Object { Write-Log $_ }

    # 3. 导出待分析队列
    Write-Log "[3/4] 执行 export-queue（导出分析队列）"
    & $pythonCmd -m paperflow export-queue 2>&1 | ForEach-Object { Write-Log $_ }

    # 4. 可选：自动 AI 解析
    if ($AutoAnalyze) {
        Write-Log "[4/4] 执行 analyze（自动调用默认 AI 引擎解析队列）"
        & $pythonCmd -m paperflow analyze 2>&1 | ForEach-Object { Write-Log $_ }
    }

    # 5. 可选：自动校验、发布与清理
    if ($AutoPublish) {
        $pubArgs = @("-m", "paperflow", "publish", "--clean")
        if ($Push) { $pubArgs += "--push" }
        Write-Log "[Publish] 执行 $($pubArgs -join ' ')"
        & $pythonCmd @pubArgs 2>&1 | ForEach-Object { Write-Log $_ }
    }

    # 清理超过 N 天的旧日志
    Get-ChildItem -Path $LogDir -Filter "daily_*.log" -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetainLogDays) } |
        Remove-Item -Force -ErrorAction SilentlyContinue

    Write-Log "===== PaperFlow 每日任务结束 ====="

    # 发送运行简报（桌面通知 + 可选 Webhook）
    $summary = "PaperFlow 日报 ($dateStr)：每日任务执行完成，详情见 $logFile"
    $notifier = @"
import sys
sys.path.insert(0, r'$ProjectRoot\src')
from paperflow.config import load_config
from paperflow.db.repository import PaperRepository
from paperflow.utils.notifier import notify_daily
from paperflow.utils.timeutil import today_date
cfg = load_config()
repo = PaperRepository(cfg.db_path)
papers = repo.get_all_papers()
day = today_date().isoformat()
counts = {
    "new_today": sum(p.fetch_date == day for p in papers),
    "pending": sum(p.status in ("DOWNLOADED", "QUEUED") for p in papers),
}
summary = f"PaperFlow 日报 ({day})：今日新增 {counts['new_today']} 篇，待分析 {counts['pending']} 篇。"
print(summary)
notify_daily(cfg, summary)
"@
    $notifier | & $pythonCmd - 2>&1 | ForEach-Object { Write-Log $_ }
} finally {
    Remove-Item $lockFile -Force -ErrorAction SilentlyContinue
}
