"""Entry point that behaves like a host and like a local dev server.

Hosts that run a repository as it is (fadehost.com, Render, Railway, …) start
``python main.py`` and expect the process to answer on ``$PORT``, reachable from outside
the container, so when ``PORT`` is set we serve web/ on 0.0.0.0:$PORT.

Locally no one sets ``PORT``: we then stay on loopback and take the first free port from
8765 (the same range ./start.sh uses), so ``uv run python main.py`` is a safe local
preview and nothing on the machine is exposed to the network. ./start.sh remains the
friendlier option: it runs in the background, opens the browser and can stop the server.

The app also has to live with a read-only checkout: this only ever reads web/.
"""

import os
import socket

from pipeline.__main__ import cmd_serve

LOCAL_PORT = 8765
LOCAL_PORT_LAST = 8965


def _free_local_port(start: int = LOCAL_PORT, last: int = LOCAL_PORT_LAST) -> int:
    """First port in start..last that can be bound on loopback.

    Probing and then binding leaves a theoretical race with another program taking the
    port in between; for a local preview that is a fair trade for a predictable URL.
    """
    for port in range(start, last + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit(f"no free port in {start}–{last}")


if __name__ == "__main__":
    port_env = os.environ.get("PORT")
    if port_env:
        # A host (or a proxy in front of us) decides the port and needs the wider bind.
        cmd_serve(port=int(port_env), host="0.0.0.0")
    else:
        cmd_serve(port=_free_local_port(), host="127.0.0.1")
