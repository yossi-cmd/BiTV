from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .paths import API_DIR, API_PORT, LOG_DIR, WEB_DIR, WEB_PORT, find_node, find_npm, is_windows
from .runtime import api_python, ensure_web_build, ensure_web_deps, http_ok, merged_env, port_open, web_is_built


class ManagedProcess:
    def __init__(self, name: str) -> None:
        self.name = name
        self.process: subprocess.Popen[str] | None = None
        self.started_at: str | None = None
        self.lines: deque[str] = deque(maxlen=800)
        self._lock = threading.Lock()
        self.log_path = LOG_DIR / f"{name}.log"

    def append(self, line: str) -> None:
        text = line.rstrip("\n")
        stamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{stamp}] {text}"
        with self._lock:
            self.lines.append(entry)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(entry + "\n")

    def snapshot(self) -> list[str]:
        with self._lock:
            return list(self.lines)

    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None


class ProcessManager:
    def __init__(self) -> None:
        self.api = ManagedProcess("api")
        self.web = ManagedProcess("web")
        self._lock = threading.Lock()

    def _pump(self, managed: ManagedProcess) -> None:
        process = managed.process
        if process is None or process.stdout is None:
            return
        for line in process.stdout:
            managed.append(line)
        code = process.poll()
        managed.append(f"{managed.name} exited with code {code}")

    def _popen(self, command: list[str], cwd: Path) -> subprocess.Popen[str]:
        kwargs: dict[str, object] = {
            "cwd": str(cwd),
            "env": merged_env(),
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "bufsize": 1,
        }
        if is_windows():
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
        else:
            kwargs["start_new_session"] = True
        return subprocess.Popen(command, **kwargs)  # type: ignore[arg-type]

    def start_api(self) -> dict[str, object]:
        with self._lock:
            if self.api.running() or port_open(API_PORT):
                return self.status()
            python_path = api_python()
            self.api.append("Starting API on port 8090")
            self.api.process = self._popen(
                [
                    str(python_path),
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    str(API_PORT),
                ],
                API_DIR,
            )
            self.api.started_at = datetime.now(timezone.utc).isoformat()
            threading.Thread(target=self._pump, args=(self.api,), daemon=True).start()
        self._wait_for_port(API_PORT, timeout=40)
        return self.status()

    def start_web(self) -> dict[str, object]:
        with self._lock:
            if self.web.running() and http_ok(f"http://127.0.0.1:{WEB_PORT}"):
                return self.status()
            if port_open(WEB_PORT) and http_ok(f"http://127.0.0.1:{WEB_PORT}"):
                return self.status()
            if port_open(WEB_PORT):
                self.web.append("Web port is open but the site is not responding. Restarting.")
                self._stop(self.web, WEB_PORT)
            ensure_web_deps()
            node = find_node()
            next_bin = WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
            if web_is_built() and node and next_bin.exists():
                self.web.append("Starting Web on port 3000")
                command = [
                    node,
                    str(next_bin),
                    "start",
                    "--hostname",
                    "0.0.0.0",
                    "--port",
                    str(WEB_PORT),
                ]
            else:
                ensure_web_build()
                if web_is_built() and node and next_bin.exists():
                    self.web.append("Starting Web on port 3000")
                    command = [
                        node,
                        str(next_bin),
                        "start",
                        "--hostname",
                        "0.0.0.0",
                        "--port",
                        str(WEB_PORT),
                    ]
                else:
                    npm = find_npm()
                    if not npm:
                        raise RuntimeError("npm is missing")
                    self.web.append("Starting Web on port 3000")
                    command = [npm, "run", "dev", "--", "--hostname", "0.0.0.0", "--port", str(WEB_PORT)]
            self.web.process = self._popen(command, WEB_DIR)
            self.web.started_at = datetime.now(timezone.utc).isoformat()
            threading.Thread(target=self._pump, args=(self.web,), daemon=True).start()
        self._wait_for_port(WEB_PORT, timeout=90)
        self._wait_for_http(f"http://127.0.0.1:{WEB_PORT}", timeout=30)
        return self.status()

    def start_all(self) -> dict[str, object]:
        self.start_api()
        self.start_web()
        return self.status()

    def stop_api(self) -> dict[str, object]:
        self._stop(self.api, API_PORT)
        return self.status()

    def stop_web(self) -> dict[str, object]:
        self._stop(self.web, WEB_PORT)
        return self.status()

    def stop_all(self) -> dict[str, object]:
        self.stop_web()
        self.stop_api()
        return self.status()

    def _stop(self, managed: ManagedProcess, port: int) -> None:
        process = managed.process
        if process and process.poll() is None:
            managed.append(f"Stopping {managed.name}")
            self._kill(process)
            managed.process = None
        if port_open(port):
            managed.append(f"Stopping listener on port {port}")
            self._kill_port(port)

    def _kill_port(self, port: int) -> None:
        if is_windows():
            completed = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True,
                text=True,
                check=False,
            )
            pids: set[str] = set()
            for line in (completed.stdout or "").splitlines():
                if f":{port}" in line and "LISTENING" in line.upper():
                    pid = line.split()[-1]
                    if pid.isdigit():
                        pids.add(pid)
            for pid in pids:
                subprocess.run(
                    ["taskkill", "/PID", pid, "/T", "/F"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            return
        completed = subprocess.run(
            ["lsof", "-tiTCP:%s" % port, "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            check=False,
        )
        for pid in (completed.stdout or "").split():
            try:
                os.kill(int(pid), signal.SIGTERM)
            except (ProcessLookupError, ValueError):
                continue

    def _kill(self, process: subprocess.Popen[str]) -> None:
        try:
            if is_windows():
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            else:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except ProcessLookupError:
            return

    def _wait_for_port(self, port: int, timeout: float) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if port_open(port):
                return
            time.sleep(0.3)

    def _wait_for_http(self, url: str, timeout: float) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if http_ok(url):
                return
            time.sleep(0.3)

    def status(self) -> dict[str, object]:
        api_owned = self.api.running()
        web_owned = self.web.running()
        api_up = api_owned or port_open(API_PORT)
        web_up = web_owned or port_open(WEB_PORT)
        return {
            "api": {
                "running": api_up,
                "owned": api_owned,
                "external": api_up and not api_owned,
                "pid": self.api.process.pid if api_owned and self.api.process else None,
                "started_at": self.api.started_at,
            },
            "web": {
                "running": web_up,
                "owned": web_owned,
                "external": web_up and not web_owned,
                "pid": self.web.process.pid if web_owned and self.web.process else None,
                "started_at": self.web.started_at,
            },
        }

    def logs(self) -> dict[str, list[str]]:
        return {"api": self.api.snapshot(), "web": self.web.snapshot()}


PROCESSES = ProcessManager()
