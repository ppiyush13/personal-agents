"""Run the official Bayline proxy with an unexposed verifier/control port."""

from __future__ import annotations

import argparse
import socket
import sys
from contextlib import ExitStack
from pathlib import Path

import uvicorn


class PublicAndControl:
    def __init__(self, app, public_port: int):
        self.app = app
        self.public_port = public_port

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["server"][1] == self.public_port:
            path = scope["path"]
            if path != "/__health" and not path.startswith("/s/"):
                await send({"type": "http.response.start", "status": 404, "headers": []})
                await send({"type": "http.response.body", "body": b""})
                return
        await self.app(scope, receive, send)


def local_socket(port: int) -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
        return listener
    except BaseException:
        listener.close()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench-dir", type=Path, required=True)
    parser.add_argument("--traceroot-harbor-dir", type=Path, required=True)
    parser.add_argument("--task", default="cancel-dog-food-subscription")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--control-port", type=int, default=8789)
    args = parser.parse_args()
    example = args.traceroot_harbor_dir.resolve() / "examples" / "bayline-pay-rent"
    sys.path.insert(0, str(example))
    from hosted_world_proxy import HostedWorldProxy

    app = HostedWorldProxy(args.bench_dir, args.task)
    wrapped = PublicAndControl(app, args.port)
    server = uvicorn.Server(uvicorn.Config(wrapped, log_level="warning"))
    with ExitStack() as stack:
        sockets = [stack.enter_context(local_socket(port)) for port in (args.port, args.control_port)]
        server.run(sockets=sockets)


if __name__ == "__main__":
    main()
