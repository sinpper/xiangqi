#!/usr/bin/env bash
# 在 Linux / WSL2 Ubuntu 中构建移动端 debug APK。
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v buildozer >/dev/null 2>&1; then
    python3 -m pip install --user buildozer cython
fi

buildozer -v android debug
