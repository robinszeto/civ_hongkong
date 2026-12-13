#!/bin/bash
# 啟動 hkciv 本地服务器（後台運行），並（默認）打開瀏覽器。
#   ./start.sh            # 啟動並在瀏覽器中打開
#   ./start.sh --no-open  # 只啟動，不打開瀏覽器
#   PORT=9000 ./start.sh  # 從指定端口開始尋找空閒端口
set -euo pipefail
cd "$(dirname "$0")"

PIDFILE=.server.pid
PORTFILE=.server.port
LOGFILE=.server.log
OPEN_BROWSER=1
[ "${1:-}" = "--no-open" ] && OPEN_BROWSER=0

command -v uv >/dev/null 2>&1 || {
  echo "错误：找不到 uv。请先安装：https://docs.astral.sh/uv/" >&2
  exit 1
}

# 已经有一个由本脚本启动的实例在跑？
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  PORT=$(cat "$PORTFILE" 2>/dev/null || echo 8765)
  echo "服务器已在运行：http://127.0.0.1:$PORT/"
  [ "$OPEN_BROWSER" = 1 ] && open "http://127.0.0.1:$PORT/"
  exit 0
fi

# 找一个空闲端口
PORT=${PORT:-8765}
while lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; do
  PORT=$((PORT + 1))
  [ "$PORT" -gt 8965 ] && { echo "错误：8765–8965 端口都已被占用。" >&2; exit 1; }
done

nohup uv run python -m pipeline serve --port "$PORT" >"$LOGFILE" 2>&1 &
echo $! >"$PIDFILE"
echo "$PORT" >"$PORTFILE"

# 等待服务器就绪
for _ in $(seq 1 60); do
  if curl -sf -o /dev/null "http://127.0.0.1:$PORT/"; then
    echo "hkciv 已啟動：http://127.0.0.1:$PORT/"
    echo "日志：$(pwd)/$LOGFILE   停止：./stop.sh"
    [ "$OPEN_BROWSER" = 1 ] && open "http://127.0.0.1:$PORT/"
    exit 0
  fi
  kill -0 "$(cat "$PIDFILE")" 2>/dev/null || break
  sleep 0.5
done

echo "错误：服务器未能启动。最近日志：" >&2
tail -20 "$LOGFILE" >&2 || true
rm -f "$PIDFILE" "$PORTFILE"
exit 1
