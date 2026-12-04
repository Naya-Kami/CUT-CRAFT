#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[エラー] python3 が見つかりません。sudo apt install python3 python3-venv を実行してください。"
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[初回セットアップ] 仮想環境(.venv)を作成し、必要なライブラリを導入しています..."
  python3 -m venv .venv || {
    echo "[エラー] venv の作成に失敗しました。sudo apt install python3-venv を実行して再試行してください。"
    exit 1
  }
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
elif .venv/bin/pip show opencv-python >/dev/null 2>&1; then
  echo "[自動修復] PySide6と競合する opencv-python を opencv-python-headless へ切り替えています..."
  .venv/bin/pip uninstall -y opencv-python
  .venv/bin/pip install -r requirements.txt
fi

exec .venv/bin/python cutcraft_app.py
