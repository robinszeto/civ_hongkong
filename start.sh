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

# 已经有一个由本脚本启动的实例在跑？pidfile 里的 PID 可能已被无关进程复用（崩溃／重启后），
# 核对命令行确定真的是本项目的服务器才认它。
OLD_PID=$(cat "$PIDFILE" 2>/dev/null || true)
if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null \
   && ps -p "$OLD_PID" -o command= 2>/dev/null | grep -q -- "-m pipeline"; then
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

# 等待服务器就绪（uv 冷启动要建 venv／下载 Python，给足 60 秒）；进程死了就立刻失败，
# curl 成功也要求我们的进程还活着，免得把别人抢占端口的服务当成自己的。
SERVER_PID=$(cat "$PIDFILE")
for _ in $(seq 1 120); do
  if kill -0 "$SERVER_PID" 2>/dev/null && curl -sf -o /dev/null "http://127.0.0.1:$PORT/"; then
    echo "hkciv 已啟動：http://127.0.0.1:$PORT/"
    echo "日志：$(pwd)/$LOGFILE   停止：./stop.sh"
    [ "$OPEN_BROWSER" = 1 ] && open "http://127.0.0.1:$PORT/"
    exit 0
  fi
  kill -0 "$SERVER_PID" 2>/dev/null || break
  sleep 0.5
done

echo "错误：服务器未能启动。最近日志：" >&2
tail -20 "$LOGFILE" >&2 || true
# 不留孤儿：uv 可能还在慢慢启动，把它（和它的 python 子进程）结束掉再删记录
for kid in $(pgrep -P "$SERVER_PID" 2>/dev/null); do kill "$kid" 2>/dev/null; done
kill "$SERVER_PID" 2>/dev/null
rm -f "$PIDFILE" "$PORTFILE"
exit 1
