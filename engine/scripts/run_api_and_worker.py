"""Small PID-1 supervisor for the API and optional orchestrator worker.

The worker is opt-in. Keep one Render web instance when using embedded mode;
job leasing remains the concurrency and crash-recovery boundary.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Sequence


def build_commands(env: dict[str, str] | None = None) -> list[tuple[str, list[str]]]:
    values = env if env is not None else os.environ
    commands: list[tuple[str, list[str]]] = []
    for setting, process_name, module in (
        ("HIFIELD_ORCHESTRATOR_WORKER_MODE", "orchestrator-worker", "app.worker"),
        ("HIFIELD_RENDER_WORKER_MODE", "render-worker", "app.render_worker"),
    ):
        mode = values.get(setting, "disabled").strip().lower()
        if mode == "embedded":
            commands.append((process_name, [sys.executable, "-m", module]))
        elif mode not in {"disabled", "off", "0"}:
            raise ValueError(f"{setting} must be disabled or embedded")
    commands.append(("api", [
        sys.executable, "-m", "uvicorn", "app.main:app",
        "--host", "0.0.0.0", "--port", values.get("PORT", "10000"),
        "--proxy-headers",
    ]))
    return commands


def supervise(
    commands: Sequence[tuple[str, list[str]]],
    *,
    popen: Callable = subprocess.Popen,
    sleep: Callable[[float], None] = time.sleep,
    should_stop: Callable[[], bool] = lambda: False,
) -> int:
    processes: list[tuple[str, subprocess.Popen]] = []
    try:
        for name, command in commands:
            processes.append((name, popen(command)))
        while not should_stop():
            for name, process in processes:
                code = process.poll()
                if code is not None:
                    # An unexpected exit of either process invalidates this
                    # single-instance deployment; stop the sibling and restart
                    # the container rather than silently losing job execution.
                    return code if code != 0 else 1
            sleep(1)
        return 0
    finally:
        for _, process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for _, process in reversed(processes):
            if process.poll() is None:
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def main() -> int:
    stopped = False

    def request_stop(_signum, _frame):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    return supervise(build_commands(), should_stop=lambda: stopped)


if __name__ == "__main__":
    raise SystemExit(main())
