"""Single-worker loopback server for the compiled local dashboard."""
import os
from pathlib import Path
import socket

import uvicorn

ROOT = Path(__file__).resolve().parents[2]


def main():
    os.umask(0o077)
    os.environ["JOBAGENT_PRODUCTION"] = "1"
    from app.main import create_app

    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build JobAgent with ./scripts/jobagent setup first.")
    with socket.socket() as server_socket:
        # Reserve the port before lifecycle hooks can start background work.
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server_socket.bind(("127.0.0.1", 8000))
        except OSError:
            raise SystemExit("Cannot bind loopback port 8000. Stop the existing listener and retry.") from None
        server = uvicorn.Server(uvicorn.Config(
            create_app(frontend=dist), workers=1, host="127.0.0.1", port=8000,
            proxy_headers=False, access_log=False, timeout_graceful_shutdown=15,
        ))
        server.run(sockets=[server_socket])
        if not server.started:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
