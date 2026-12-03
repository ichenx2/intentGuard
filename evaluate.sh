#!/usr/bin/env bash
# 啟用虛擬環境後執行評估腳本（會清除既有驗證紀錄）
set -e
cd "$(dirname "$0")"
if [ ! -f backend/.venv/bin/activate ]; then
  echo "錯誤：找不到虛擬環境 backend/.venv，請先執行 ./start.sh 或依 README 建立環境。"
  exit 1
fi
source backend/.venv/bin/activate
LLM_MODE=fallback python backend/evaluate.py
