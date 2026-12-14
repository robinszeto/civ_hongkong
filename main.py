"""Entry point for hosts that run a repository as it is (fadehost.com, Render, Railway, …).

They start ``python main.py`` and expect the process to answer on ``$PORT``, reachable from
outside the container, so web/ is served on 0.0.0.0:$PORT (PORT defaults to 8080, the value
those hosts use when they do not set it). Locally, keep using ./start.sh: it picks a free
port, opens the browser and can stop the server again.

The app also has to live with a read-only checkout: this only ever reads web/.
"""

import os

from pipeline.__main__ import cmd_serve

if __name__ == "__main__":
    cmd_serve(port=int(os.environ.get("PORT", "8080")), host="0.0.0.0")
