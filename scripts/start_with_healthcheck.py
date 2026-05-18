"""Запуск сервера с логом, выводом в консоль и проверкой готовности."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections import deque
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
READY_URL = "http://127.0.0.1:8000/"


def write_line(log_file: Path, line: str) -> None:
    print(line, flush=True)
    with log_file.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


def pump_output(process: subprocess.Popen[str], log_file: Path, tail: deque[str]) -> None:
    assert process.stdout is not None
    with log_file.open("a", encoding="utf-8") as file:
        for raw_line in process.stdout:
            line = raw_line.rstrip("\r\n")
            tail.append(line)
            print(line, flush=True)
            file.write(line + "\n")
            file.flush()


def wait_until_ready(process: subprocess.Popen[str], timeout_seconds: int) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(READY_URL, timeout=1.5) as response:
                if 200 <= response.status < 500:
                    return True
        except OSError:
            time.sleep(0.75)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("log_file", help="Path to server log file")
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()

    log_file = Path(args.log_file).resolve()
    log_file.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    command = [sys.executable, "-u", "scripts\\run_server.py"]
    write_line(log_file, f"Launching: {' '.join(command)}")
    write_line(log_file, f"Healthcheck: {READY_URL}")

    tail: deque[str] = deque(maxlen=40)
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    thread = threading.Thread(
        target=pump_output,
        args=(process, log_file, tail),
        daemon=True,
    )
    thread.start()

    if wait_until_ready(process, args.timeout):
        write_line(log_file, "")
        write_line(log_file, "SERVER IS READY")
        write_line(log_file, READY_URL)
        write_line(log_file, "Keep this window open while using the assistant.")
        try:
            webbrowser.open(READY_URL)
        except Exception as exc:
            write_line(log_file, f"Could not open browser automatically: {exc}")
    else:
        write_line(log_file, "")
        write_line(log_file, "SERVER DID NOT BECOME READY")
        if process.poll() is not None:
            write_line(log_file, f"Server process exited with code {process.returncode}.")
        write_line(log_file, "Last log lines:")
        for line in tail:
            write_line(log_file, line)
        if process.poll() is None:
            process.terminate()
        return process.returncode or 1

    try:
        return process.wait()
    except KeyboardInterrupt:
        write_line(log_file, "Stopping server...")
        process.terminate()
        try:
            return process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            return process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
