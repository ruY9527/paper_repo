# PaperFlow 2026 — Windows 一键环境初始化脚本
# 用法: powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1

param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$PythonExe = "python",
    [switch]$SkipDocs
)

$ErrorActionPreference = "Stop"
Set-Location $ProjectRoot

Write-Host "=== PaperFlow 2026 Windows 环境初始化 ===" -ForegroundColor Cyan

# 1. 检查 Python 版本
$pyVer = & $PythonExe --version 2>&1
Write-Host "[1/5] 检测到 $pyVer" -ForegroundColor Green

# 2. 创建虚拟环境
$venvDir = Join-Path $ProjectRoot ".venv"
if (-not (Test-Path $venvDir)) {
    Write-Host "[2/5] 创建虚拟环境 .venv ..."
    & $PythonExe -m venv $venvDir
} else {
    Write-Host "[2/5] 已存在虚拟环境 .venv，复用"
}

$venvPy = Join-Path $venvDir "Scripts\python.exe"
$venvPip = Join-Path $venvDir "Scripts\pip.exe"

# 3. 安装依赖
Write-Host "[3/5] 安装项目与依赖..."
& $venvPy -m pip install --upgrade pip -q
if ($SkipDocs) {
    & $venvPip install -e ".[dev]"
} else {
    & $venvPip install -e ".[dev,docs]"
}

# 4. 初始化配置文件
$cfg = Join-Path $ProjectRoot "config\config.yaml"
$example = Join-Path $ProjectRoot "config\config.example.yaml"
if (-not (Test-Path $cfg) -and (Test-Path $example)) {
    Copy-Item $example $cfg
    Write-Host "[4/5] 已从模板生成 config\config.yaml（请按需修改个人关键词与博客地址）" -ForegroundColor Yellow
} else {
    Write-Host "[4/5] 配置文件 config\config.yaml 已存在"
}

# 5. 初始化工作区与 SQLite 账本
Write-Host "[5/5] 初始化工作区与数据库..."
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
& $venvPy -m paperflow init

Write-Host "`n✓ 初始化完成！双击 scripts\start_ui.bat 即可打开 Web 控制台。" -ForegroundColor Green
