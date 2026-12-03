#!/usr/bin/env bash
# IntentGuard 單一指令啟動腳本：檢查環境、安裝相依、seed、同時啟動前後端。
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
cd "$ROOT" || exit 1

# 1. 檢查必要工具
missing=0
if ! command -v python3 >/dev/null 2>&1; then
  echo "[錯誤] 找不到 python3。請參考 README「安裝」章節安裝 Python 3。" >&2
  missing=1
fi
if ! command -v node >/dev/null 2>&1; then
  echo "[錯誤] 找不到 node。請參考 README「安裝」章節安裝 Node.js。" >&2
  missing=1
fi
if [ "$missing" -ne 0 ]; then
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "[錯誤] 找不到 npm。請參考 README「安裝」章節安裝 Node.js（含 npm）。" >&2
  exit 1
fi

# 2. 建立 .env
if [ ! -f "$ROOT/.env" ]; then
  if [ -f "$ROOT/.env.example" ]; then
    cp "$ROOT/.env.example" "$ROOT/.env"
    echo "[提示] 已由 .env.example 建立 .env。"
    echo "       請在 .env 填入 AWS 憑證與 BEDROCK_MODEL_ID，"
    echo "       或將 LLM_MODE 設為 fallback 以離線運行（不呼叫 Bedrock）。"
    echo "       詳見 README「設定 .env」章節。"
  else
    echo "[錯誤] 找不到 .env 與 .env.example。請參考 README「設定 .env」章節。" >&2
    exit 1
  fi
fi

# 3. 安裝相依套件
VENV="$ROOT/backend/.venv"
if [ ! -d "$VENV" ]; then
  echo "[資訊] 首次執行，建立 Python 虛擬環境並安裝後端相依套件..."
  if ! python3 -m venv "$VENV"; then
    rm -rf "$VENV"
    echo "[錯誤] 建立虛擬環境失敗。請參考 README「安裝」章節。" >&2
    exit 1
  fi
  if ! "$VENV/bin/pip" install -r "$ROOT/backend/requirements.txt"; then
    rm -rf "$VENV"
    echo "[錯誤] 後端相依套件安裝失敗，請檢查網路後重新執行。" >&2
    exit 1
  fi
fi

if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "[資訊] 首次執行，安裝前端相依套件（npm install）..."
  if ! (cd "$ROOT/frontend" && npm install); then
    echo "[錯誤] 前端相依套件安裝失敗，請檢查網路後重新執行。" >&2
    exit 1
  fi
fi

# 4. 資料庫不存在時執行 Seed_Script
DB_FILE="$ROOT/backend/intentguard.db"
if [ ! -f "$DB_FILE" ]; then
  echo "[資訊] 資料庫尚未建立，執行 seed..."
  if ! (cd "$ROOT/backend" && "$VENV/bin/python" -m seed); then
    echo "[錯誤] Seed 執行失敗。" >&2
    exit 1
  fi
fi

# 5. 啟動前後端
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  trap - INT TERM EXIT
  echo
  echo "[資訊] 正在關閉後端與前端..."
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null
  wait 2>/dev/null
  exit 0
}
trap cleanup INT TERM EXIT

(cd "$ROOT/backend" && exec "$VENV/bin/uvicorn" main:app --port 8000) &
BACKEND_PID=$!
(cd "$ROOT/frontend" && exec npm run dev) &
FRONTEND_PID=$!

echo "=============================================="
echo " IntentGuard 已啟動"
echo "   後端 API： http://localhost:8000"
echo "   前端網頁： http://localhost:5173"
echo " 按 Ctrl-C 可同時結束兩個程序"
echo "=============================================="

# 任一程序結束即一併關閉
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done
echo "[警告] 有程序已結束，將關閉其餘程序。" >&2
cleanup
