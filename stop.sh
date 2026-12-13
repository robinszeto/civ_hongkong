#!/bin/bash
# 停止由 start.sh 启动的 hkciv 本地服务器。
set -uo pipefail
cd "$(dirname "$0")"

PIDFILE=.server.pid
PORTFILE=.server.port

PID=$(cat "$PIDFILE" 2>/dev/null || true)
PORT=$(cat "$PORTFILE" 2>/dev/null || true)

# 先结束子进程（uv 会再派生一个 python 进程），再结束父进程
kill_tree() {
  local pid=$1 sig=$2 kid
  for kid in $(pgrep -P "$pid" 2>/dev/null); do
    kill_tree "$kid" "$sig"
  done
  kill -"$sig" "$pid" 2>/dev/null
  return 0
}

if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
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
  echo "没有正在运行的服务器（记录中的进程 $PID 已不存在）。"
else
  # 没有记录：尝试按端口查找遗留进程
  PORT=${PORT:-8765}
  STRAYS=$(lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
  if [ -n "$STRAYS" ]; then
    echo "没有找到启动记录，但端口 $PORT 上有进程，正在结束…"
    # shellcheck disable=SC2086
    kill -TERM $STRAYS 2>/dev/null
    sleep 1
    STRAYS=$(lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
    if [ -n "$STRAYS" ]; then
      # shellcheck disable=SC2086
      kill -KILL $STRAYS 2>/dev/null
    fi
    echo "hkciv 服务器已停止。"
  else
    echo "hkciv 服务器没有在运行。"
  fi
fi

rm -f "$PIDFILE" "$PORTFILE"

# 确认端口已释放
if [ -n "$PORT" ] && lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "警告：端口 $PORT 仍被占用。" >&2
  exit 1
fi
exit 0
