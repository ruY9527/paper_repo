#!/usr/bin/env bash
# PaperFlow 2026 — Linux 一键环境初始化脚本
# 用法: bash scripts/linux/setup.sh [--skip-docs]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SKIP_DOCS=0

for arg in "$@"; do
  case "$arg" in
    --skip-docs) SKIP_DOCS=1 ;;
    -h|--help)
      echo "用法: bash scripts/linux/setup.sh [--skip-docs]"
      exit 0
      ;;
  esac
done

cd "$PROJECT_ROOT"
echo "=== PaperFlow 2026 Linux 环境初始化 ==="

# 1. 检查 Python 版本 (>= 3.10)
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[ERROR] 未找到 ${PYTHON_BIN}，请先安装 Python 3.10+" >&2
  exit 1
fi
PY_VER="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "[1/5] 检测到 Python ${PY_VER}"

# 2. 创建虚拟环境
VENV_DIR="${PROJECT_ROOT}/.venv"
if [ ! -d "$VENV_DIR" ]; then
  echo "[2/5] 创建虚拟环境 .venv ..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
else
  echo "[2/5] 已存在虚拟环境 .venv，复用"
fi

VENV_PY="${VENV_DIR}/bin/python"
VENV_PIP="${VENV_DIR}/bin/pip"

# 3. 安装依赖
echo "[3/5] 安装项目与依赖..."
"$VENV_PY" -m pip install --upgrade pip -q
if [ "$SKIP_DOCS" -eq 1 ]; then
  "$VENV_PIP" install -e ".[dev]"
else
  "$VENV_PIP" install -e ".[dev,docs]"
fi

# 4. 初始化配置文件
CFG="${PROJECT_ROOT}/config/config.yaml"
EXAMPLE="${PROJECT_ROOT}/config/config.example.yaml"
if [ ! -f "$CFG" ] && [ -f "$EXAMPLE" ]; then
  cp "$EXAMPLE" "$CFG"
  echo "[4/5] 已从模板生成 config/config.yaml（请按需修改个人配置）"
else
  echo "[4/5] 配置文件 config/config.yaml 已存在"
fi

# 5. 初始化工作区、数据库并赋予所有 Linux 脚本可执行权限
echo "[5/5] 初始化工作区与数据库..."
chmod +x "${SCRIPT_DIR}"/*.sh 2>/dev/null || true
PYTHONPATH="${PROJECT_ROOT}/src" "$VENV_PY" -m paperflow init

echo ""
echo "✓ 初始化完成！"
echo "  前台启动 Web 控制台: bash scripts/linux/start_ui.sh"
echo "  后台守护启动控制台: bash scripts/linux/start_ui.sh --daemon --host 0.0.0.0 --port 8000"
