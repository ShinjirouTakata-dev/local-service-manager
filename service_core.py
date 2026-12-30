"""Core logic for Local Service Manager (no GUI dependencies).

Manages local services that are normally started by double-clicking a .bat
file, so they can be started/stopped from one window without a pile of
console windows.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "LocalServiceManager"
CONFIG_FILENAME = "services.json"

# Services registered on first run. Directory/port are intentionally left
# blank: they differ per PC and are set from the settings screen.
PRESET_SERVICES = [
    "固定資産簿価管理",
    "図書館ESL",
    "ネットスーパー管理画面",
    "脆弱性管理",
    "ASP商材管理",
]


@dataclass
class Service:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    directory: str = ""          # working directory of the service
    command: str = "start.bat"   # command run inside `directory`
    port: int = 0                # 0 = not set (status falls back to process)
    url_path: str = "/"          # path opened by the "open" button
    autostart: bool = False      # start automatically with the manager
    stop_command: str = ""       # optional graceful stop command
    show_console: bool = False   # True = show DOS window, False = hidden + log file

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.name.strip():
            errors.append("サービス名が空です")
        if not (0 <= int(self.port) <= 65535):
            errors.append("ポートは0〜65535で指定してください")
        return errors

    @property
    def url(self) -> str:
        if not self.port:
            return ""
        path = self.url_path or "/"
        if not path.startswith("/"):
            path = "/" + path
        return f"http://localhost:{self.port}{path}"


@dataclass
class Config:
    services: list[Service] = field(default_factory=list)
    start_with_windows: bool = False   # register manager in HKCU Run key
    start_minimized: bool = False
    resident: bool = True              # close button hides to tray instead of quitting
    version: int = 1

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "start_with_windows": self.start_with_windows,
            "start_minimized": self.start_minimized,
            "resident": self.resident,
            "services": [asdict(s) for s in self.services],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        services = []
        for raw in data.get("services", []):
            known = {k: v for k, v in raw.items() if k in Service.__dataclass_fields__}
            services.append(Service(**known))
        return cls(
            services=services,
            start_with_windows=bool(data.get("start_with_windows", False)),
            start_minimized=bool(data.get("start_minimized", False)),
            resident=bool(data.get("resident", True)),
            version=int(data.get("version", 1)),
        )


def default_config() -> Config:
    return Config(services=[Service(name=n) for n in PRESET_SERVICES])


def app_dir() -> Path:
    """Directory holding config/logs: next to the exe (frozen) or script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def load_config(path: Path | None = None) -> Config:
    path = path or (app_dir() / CONFIG_FILENAME)
    if not path.exists():
        cfg = default_config()
        save_config(cfg, path)
        return cfg
    with path.open(encoding="utf-8") as f:
        return Config.from_dict(json.load(f))


def save_config(cfg: Config, path: Path | None = None) -> Path:
    path = path or (app_dir() / CONFIG_FILENAME)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def duplicate_ports(services: list[Service]) -> dict[int, list[str]]:
    seen: dict[int, list[str]] = {}
    for s in services:
        if s.port:
            seen.setdefault(int(s.port), []).append(s.name)
    return {p: names for p, names in seen.items() if len(names) > 1}


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    if not port:
        return False
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def pids_listening_on(port: int) -> list[int]:
    """PIDs listening on a TCP port (Windows: netstat, POSIX: ss/lsof)."""
    if not port:
        return []
    pids: set[int] = set()
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True, text=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[0].upper() == "TCP" \
                        and parts[3].upper() == "LISTENING" \
                        and parts[1].rsplit(":", 1)[-1] == str(port):
                    if parts[4].isdigit():
                        pids.add(int(parts[4]))
        else:
            out = subprocess.run(["ss", "-ltnp"], capture_output=True,
                                 text=True, timeout=10).stdout
            for line in out.splitlines():
                if re.search(rf":{port}\s", line):
                    pids.update(int(m) for m in re.findall(r"pid=(\d+)", line))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return sorted(pids)


def kill_pid_tree(pid: int) -> bool:
    try:
        if os.name == "nt":
            r = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, text=True, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return r.returncode == 0
        os.kill(pid, 15)
        return True
    except OSError:
        return False


class ServiceRunner:
    """Starts/stops services without showing console windows."""

    def __init__(self, log_dir: Path | None = None):
        self.log_dir = log_dir or (app_dir() / "logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.processes: dict[str, subprocess.Popen] = {}

    def log_path(self, service: Service) -> Path:
        safe = re.sub(r'[\\/:*?"<>|]', "_", service.name) or service.id
        return self.log_dir / f"{safe}.log"

    def is_tracked_running(self, service: Service) -> bool:
        proc = self.processes.get(service.id)
        return proc is not None and proc.poll() is None

    def status(self, service: Service) -> str:
        """'running' | 'stopped' | 'unknown' (port not set, not tracked)."""
        if service.port:
            return "running" if port_open(service.port) else "stopped"
        if self.is_tracked_running(service):
            return "running"
        return "unknown" if service.id not in self.processes else "stopped"

    def start(self, service: Service) -> tuple[bool, str]:
        if self.status(service) == "running":
            return True, "既に起動しています"
        directory = Path(service.directory) if service.directory else None
        if directory is None or not directory.is_dir():
            return False, "管理ディレクトリが未設定か存在しません"
        if not service.command.strip():
            return False, "起動コマンドが空です"
        kwargs: dict = dict(cwd=str(directory), stdin=subprocess.DEVNULL)
        if service.show_console:
            # DOS window visible; output goes to that window, not the log.
            if os.name == "nt":
                kwargs["creationflags"] = getattr(
                    subprocess, "CREATE_NEW_CONSOLE", 0)
                kwargs.pop("stdin")
            else:
                kwargs["start_new_session"] = True
        else:
            log = self.log_path(service).open("ab")
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} start: "
                      f"{service.command} (cwd={directory}) ===\n".encode())
            log.flush()
            kwargs.update(stdout=log, stderr=subprocess.STDOUT)
            if os.name == "nt":
                kwargs["creationflags"] = (
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                )
            else:
                kwargs["start_new_session"] = True
        if os.name == "nt":
            cmd = ["cmd.exe", "/c", service.command]
        else:
            cmd = ["/bin/sh", "-c", service.command]
        try:
            self.processes[service.id] = subprocess.Popen(cmd, **kwargs)
        except OSError as e:
            return False, f"起動に失敗しました: {e}"
        return True, "起動しました"

    def stop(self, service: Service) -> tuple[bool, str]:
        # 1) Graceful stop command, if configured.
        if service.stop_command.strip() and service.directory:
            try:
                if os.name == "nt":
                    cmd = ["cmd.exe", "/c", service.stop_command]
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                else:
                    cmd = ["/bin/sh", "-c", service.stop_command]
                    flags = 0
                subprocess.run(cmd, cwd=service.directory, timeout=20,
                               capture_output=True, creationflags=flags)
            except (OSError, subprocess.TimeoutExpired):
                pass
            if service.port and not port_open(service.port):
                self.processes.pop(service.id, None)
                return True, "停止しました（停止コマンド）"
        # 2) Kill the process tree we started.
        proc = self.processes.pop(service.id, None)
        if proc is not None and proc.poll() is None:
            kill_pid_tree(proc.pid)
        # 3) Anything still listening on the port (started outside manager).
        if service.port and port_open(service.port):
            for pid in pids_listening_on(service.port):
                kill_pid_tree(pid)
        if service.port:
            for _ in range(20):
                if not port_open(service.port):
                    return True, "停止しました"
                time.sleep(0.25)
            return False, "停止を確認できませんでした（ポートがまだ開いています）"
        return True, "停止しました"

    def wait_running(self, service: Service, timeout: float = 30.0) -> bool:
        if not service.port:
            return self.is_tracked_running(service)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if port_open(service.port):
                return True
            time.sleep(0.5)
        return False


# --- Windows logon autostart (HKCU Run key) -------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else Path(sys.executable)
    script = Path(__file__).resolve().parent / "service_manager.py"
    return f'"{exe}" "{script}" --autostart'


def set_windows_autostart(enabled: bool) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Windows以外では自動起動登録は未対応です"
    import winreg  # Windows only

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ,
                                  autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    except OSError as e:
        return False, f"自動起動の登録に失敗しました: {e}"
    return True, "PC起動時の自動呼び出しを" + ("有効にしました" if enabled else "無効にしました")


def windows_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False
