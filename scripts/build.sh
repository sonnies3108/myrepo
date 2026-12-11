#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build
mkdir -p build/package
python3 -m pip install -r functions/requirements.txt -t build/package --upgrade --quiet
cp -r functions/src/* build/package/
find build/package -name '__pycache__' -type d -prune -exec rm -rf {} +
echo "OK: build/package ready ($(du -sh build/package | cut -f1))"
