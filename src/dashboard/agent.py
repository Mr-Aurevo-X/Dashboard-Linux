# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Sensor agent: JSON-lines RPC on stdin/stdout.

Under Flatpak the shell starts it on the host (flatpak-spawn --host) because the sandbox has its own
PID namespace and would only see its own processes. Standard library only, Python >= 3.10.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dashboard.api import Api  # noqa: E402

_MAX_LINE = 32 * 1024 * 1024
_DRAIN_S = 5.0


def serve() -> None:
    # The protocol gets a private copy of fd 1; fd 1 itself (C libraries, children) now goes to stderr.
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    api = Api()
    write_lock = threading.Lock()
    method_locks = {name: threading.Lock() for name in Api.METHODS}
    pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="rpc")
    inflight: set[Future] = set()

    def reply(msg: dict) -> None:
        try:
            line = json.dumps(msg, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            line = json.dumps({"id": msg.get("id"), "result": {"ok": False, "error": f"réponse invalide : {exc}"}})
        with write_lock:
            try:
                out.write(line + "\n")
                out.flush()
            except (BrokenPipeError, ValueError):
                os._exit(0)

    def run(req_id, method: str, args: list) -> None:
        try:
            with method_locks[method]:
                result = getattr(api, method)(*args)
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        reply({"id": req_id, "result": result})

    reply({"ready": True})
    for line in sys.stdin:
        if len(line) > _MAX_LINE:
            continue
        try:
            msg = json.loads(line)
            req_id, method, args = msg["id"], msg["method"], msg.get("args") or []
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not isinstance(method, str) or method not in Api.METHODS or not isinstance(args, list):
            reply({"id": req_id, "result": {"ok": False, "error": f"méthode inconnue : {method}"}})
            continue
        future = pool.submit(run, req_id, method, args)
        inflight.add(future)
        future.add_done_callback(inflight.discard)
    wait(list(inflight), timeout=_DRAIN_S)
    sys.stderr.flush()
    # Reverse-DNS workers may be stuck in getaddrinfo; do not wait for them on exit.
    os._exit(0)


if __name__ == "__main__":
    serve()
