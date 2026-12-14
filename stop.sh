#!/bin/bash
# 停止由 start.sh 啟動的 hkciv 本地伺服器。
set -uo pipefail
cd "$(dirname "$0")"

PIDFILE=.server.pid
PORTFILE=.server.port

PID=$(cat "$PIDFILE" 2>/dev/null || true)
# 環境變數優先於記錄檔：PORT=9000 ./stop.sh 即使 .server.port 過期也照指定端口處理
PORT=${PORT:-$(cat "$PORTFILE" 2>/dev/null || true)}

# 先結束子進程（uv 會再派生一個 python 進程），再結束父進程
kill_tree() {
  local pid=$1 sig=$2 kid
  for kid in $(pgrep -P "$pid" 2>/dev/null); do
    kill_tree "$kid" "$sig"
  done
  kill -"$sig" "$pid" 2>/dev/null
  return 0
}

# pidfile 裡的 PID 在伺服器崩潰／重啟後可能被無關進程复用：先核對命令行確定真的是本项目的
# 伺服器（uv run python -m pipeline serve 或其 python 子進程），才認它、才殺它。
is_ours() {
  [ -n "$1" ] && kill -0 "$1" 2>/dev/null \
    && ps -p "$1" -o command= 2>/dev/null | grep -q -- "-m pipeline"
}

stop_strays() {
  # 沒有有效記錄時按端口找遺留的伺服器進程
  local p=${1:-8765} strays
  strays=$(lsof -nP -tiTCP:"$p" -sTCP:LISTEN 2>/dev/null || true)
  if [ -z "$strays" ]; then
    echo "hkciv 服务器没有在运行。"
    return 0
  fi
  echo "没有找到启动记录，但端口 $p 上有进程，正在结束…"
  # shellcheck disable=SC2086
  kill -TERM $strays 2>/dev/null
  sleep 1
  strays=$(lsof -nP -tiTCP:"$p" -sTCP:LISTEN 2>/dev/null || true)
  if [ -n "$strays" ]; then
    # shellcheck disable=SC2086
    kill -KILL $strays 2>/dev/null
  fi
  echo "hkciv 服务器已停止。"
}

if is_ours "$PID"; then
  kill_tree "$PID" TERM
  for _ in $(seq 1 20); do
    kill -0 "$PID" 2>/dev/null || break
    sleep 0.25
  done
  if kill -0 "$PID" 2>/dev/null; then
    echo "进程未响应 TERM，强制结束…"
    kill_tree "$PID" KILL
    sleep 0.5
  fi
  echo "hkciv 服务器已停止。"
elif [ -n "$PID" ]; then
  echo "启动记录中的进程（PID ${PID}）已不是 hkciv 服务器（已退出或 PID 被复用），不会误杀它。"
  # 記錄的伺服器可能留下了孤兒監聽進程：按端口再找一次
  stop_strays "${PORT:-8765}"
else
  stop_strays "${PORT:-8765}"
fi

rm -f "$PIDFILE" "$PORTFILE"

# 确认端口已释放
if [ -n "$PORT" ] && lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "警告：端口 $PORT 仍被占用。" >&2
  exit 1
fi
exit 0