#!/usr/bin/env bash
# 离线跑完所有 demo，确认环境正常。
set -euo pipefail

cd "$(dirname "$0")"

PY=".venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "未找到 .venv，请先按 README 第 1 节创建虚拟环境" >&2
  exit 1
fi

export AS_PROVIDER="${AS_PROVIDER:-mock}"

for f in demos/[0-9][0-9]_*.py; do
  echo
  echo "############################## $f ##############################"
  "$PY" "$f"
done

echo
echo "全部 demo 运行完成（AS_PROVIDER=$AS_PROVIDER）"
