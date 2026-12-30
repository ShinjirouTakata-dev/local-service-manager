"""Local Service Manager - GUI.

One window to start/stop local services that would otherwise each need a
.bat double-click and leave a console window open.

Usage:
    pythonw service_manager.py            # normal launch
    pythonw service_manager.py --autostart  # launch + start checked services
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import (BooleanVar, StringVar, Tk, Toplevel, filedialog,
                     messagebox)
from tkinter import ttk

from service_core import (Config, Service, ServiceRunner, duplicate_ports,
                          load_config, save_config, set_windows_autostart,
                          windows_autostart_enabled)
from tray_icon import TrayIcon, tray_available

STATUS_TEXT = {"running": "● 起動中", "stopped": "○ 停止中", "unknown": "？ 不明"}
STATUS_COLOR = {"running": "#1a7f37", "stopped": "#8a8a8a", "unknown": "#b58900"}


class ServiceDialog(Toplevel):
    """Add/edit one service."""

    def __init__(self, parent, service: Service, on_save):
        super().__init__(parent)
        self.title("サービス設定")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.service = service
        self.on_save = on_save

        self.vars = {
            "name": StringVar(value=service.name),
            "directory": StringVar(value=service.directory),
            "command": StringVar(value=service.command),
            "port": StringVar(value=str(service.port) if service.port else ""),
            "url_path": StringVar(value=service.url_path),
            "stop_command": StringVar(value=service.stop_command),
            "autostart": BooleanVar(value=service.autostart),
            "show_console": BooleanVar(value=service.show_console),
        }
        rows = [
            ("サービス名", "name", None),
            ("管理ディレクトリ", "directory", self._browse_dir),
            ("起動コマンド", "command", self._browse_file),
            ("利用ポート", "port", None),
            ("URLパス", "url_path", None),
            ("停止コマンド（任意）", "stop_command", None),
        ]
        for i, (label, key, browse) in enumerate(rows):
            ttk.Label(self, text=label).grid(row=i, column=0, sticky="e",
                                             padx=8, pady=4)
            ttk.Entry(self, textvariable=self.vars[key], width=48).grid(
                row=i, column=1, padx=4, pady=4)
            if browse:
                ttk.Button(self, text="参照…", command=browse).grid(
                    row=i, column=2, padx=4, pady=4)
        ttk.Checkbutton(self, text="自動起動する（管理ソフト起動時に一緒に起動）",
                        variable=self.vars["autostart"]).grid(
            row=len(rows), column=1, sticky="w", padx=4, pady=4)
        ttk.Checkbutton(
            self, text="DOS窓（コンソール）を表示する（OFFなら非表示でログファイルへ出力）",
            variable=self.vars["show_console"]).grid(
            row=len(rows) + 1, column=1, sticky="w", padx=4, pady=4)
        btns = ttk.Frame(self)
        btns.grid(row=len(rows) + 2, column=0, columnspan=3, pady=10)
        ttk.Button(btns, text="保存", command=self._save).pack(side="left", padx=6)
        ttk.Button(btns, text="キャンセル", command=self.destroy).pack(side="left", padx=6)

    def _browse_dir(self):
        d = filedialog.askdirectory(parent=self, title="管理ディレクトリを選択")
        if d:
            self.vars["directory"].set(d)

    def _browse_file(self):
        f = filedialog.askopenfilename(
            parent=self, title="起動ファイルを選択",
            filetypes=[("バッチ/実行ファイル", "*.bat *.cmd *.exe"), ("すべて", "*.*")])
        if f:
            directory = self.vars["directory"].get()
            # Prefer a name relative to the service directory.
            try:
                rel = os.path.relpath(f, directory) if directory else f
            except ValueError:
                rel = f
            self.vars["command"].set(rel if not rel.startswith("..") else f)
            if not directory:
                self.vars["directory"].set(str(Path(f).parent))

    def _save(self):
        port_text = self.vars["port"].get().strip()
        try:
            port = int(port_text) if port_text else 0
        except ValueError:
            messagebox.showerror("入力エラー", "ポートは数字で入力してください",
                                 parent=self)
            return
        s = self.service
        s.name = self.vars["name"].get().strip()
        s.directory = self.vars["directory"].get().strip()
        s.command = self.vars["command"].get().strip()
        s.port = port
        s.url_path = self.vars["url_path"].get().strip() or "/"
        s.stop_command = self.vars["stop_command"].get().strip()
        s.autostart = bool(self.vars["autostart"].get())
        s.show_console = bool(self.vars["show_console"].get())
        errors = s.validate()
        if errors:
            messagebox.showerror("入力エラー", "\n".join(errors), parent=self)
            return
        self.on_save(s)
        self.destroy()


class App(Tk):
    def __init__(self, autostart: bool = False):
        super().__init__()
        self.title("ローカルサービス管理")
        self.geometry("880x520")
        self.minsize(720, 420)
        self.cfg: Config = load_config()
        self.runner = ServiceRunner()
        self.rows: dict[str, dict] = {}
        self.tray = None
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        if tray_available():
            self.tray = TrayIcon(
                on_show=lambda: self.after(0, self._show_window),
                on_start_autostart=lambda: self.after(0, self.start_autostart_services),
                on_stop_all=lambda: self.after(0, self.stop_all),
                on_quit=lambda: self.after(0, self._quit),
            )
            self.tray.start()
        self.refresh_all()
        if autostart or True:
            # Checked services start with the manager; on a manual launch
            # this matches "チェックを入れたら自動的に起動する".
            self.after(300, self.start_autostart_services)
        if self.cfg.start_minimized and autostart:
            if self.tray is not None:
                self.withdraw()
            else:
                self.iconify()
        self.after(3000, self._poll)

    # --- UI construction -------------------------------------------------
    def _build_ui(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        self.win_autostart = BooleanVar(value=windows_autostart_enabled())
        ttk.Checkbutton(
            top, text="PC起動時にこの管理ソフトを自動で呼び出す",
            variable=self.win_autostart, command=self._toggle_windows_autostart,
        ).pack(side="left")
        self.minimized = BooleanVar(value=self.cfg.start_minimized)
        ttk.Checkbutton(top, text="自動呼び出し時は最小化で開始",
                        variable=self.minimized,
                        command=self._save_settings).pack(side="left", padx=12)
        self.resident = BooleanVar(value=self.cfg.resident)
        ttk.Checkbutton(top, text="常駐する（×で閉じてもトレイに残る）",
                        variable=self.resident,
                        command=self._save_settings).pack(side="left", padx=12)
        ttk.Button(top, text="全て起動", command=self.start_all).pack(side="right", padx=2)
        ttk.Button(top, text="全て停止", command=self.stop_all).pack(side="right", padx=2)
        ttk.Button(top, text="状態更新", command=self.refresh_all).pack(side="right", padx=2)

        header = ttk.Frame(self, padding=(8, 0))
        header.pack(fill="x")
        for text, width in [("自動起動", 9), ("サービス名", 28), ("状態", 11),
                            ("ポート", 9), ("DOS窓", 8), ("管理ディレクトリ", 38)]:
            ttk.Label(header, text=text, width=width).pack(side="left")

        canvas_frame = ttk.Frame(self)
        canvas_frame.pack(fill="both", expand=True, padx=8, pady=4)
        self.list_frame = ttk.Frame(canvas_frame)
        self.list_frame.pack(fill="both", expand=True)

        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="＋ サービス追加", command=self.add_service).pack(side="left")
        self.message = StringVar(value="")
        ttk.Label(bottom, textvariable=self.message).pack(side="left", padx=12)

    def _rebuild_rows(self):
        for child in self.list_frame.winfo_children():
            child.destroy()
        self.rows.clear()
        for service in self.cfg.services:
            row = ttk.Frame(self.list_frame, padding=2)
            row.pack(fill="x")
            auto = BooleanVar(value=service.autostart)
            ttk.Checkbutton(row, variable=auto, width=9,
                            command=lambda s=service, v=auto: self._toggle_autostart(s, v)
                            ).pack(side="left")
            ttk.Label(row, text=service.name, width=28).pack(side="left")
            status = ttk.Label(row, text="…", width=11)
            status.pack(side="left")
            ttk.Label(row, text=str(service.port) if service.port else "未設定",
                      width=9).pack(side="left")
            ttk.Label(row, text="表示" if service.show_console else "非表示",
                      width=8).pack(side="left")
            ttk.Label(row, text=service.directory or "未設定", width=38).pack(side="left")
            for label, cmd in [
                ("起動", lambda s=service: self.start_service(s)),
                ("停止", lambda s=service: self.stop_service(s)),
                ("再起動", lambda s=service: self.restart_service(s)),
                ("開く", lambda s=service: self.open_service(s)),
                ("ログ", lambda s=service: self.open_log(s)),
                ("設定", lambda s=service: self.edit_service(s)),
                ("削除", lambda s=service: self.delete_service(s)),
            ]:
                ttk.Button(row, text=label, width=6, command=cmd).pack(side="left", padx=1)
            self.rows[service.id] = {"status": status, "auto": auto}

    # --- settings ---------------------------------------------------------
    def _save(self):
        save_config(self.cfg)

    def _save_settings(self):
        self.cfg.start_minimized = bool(self.minimized.get())
        self.cfg.resident = bool(self.resident.get())
        self._save()

    # --- resident / tray --------------------------------------------------
    def _on_close(self):
        if self.cfg.resident:
            if self.tray is not None:
                self.withdraw()          # hide to tray, keep running
                self.message.set("常駐中です（トレイアイコンから表示・終了できます）")
            else:
                self.iconify()           # no tray libs: minimise instead
        else:
            self._quit()

    def _show_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit(self):
        if self.tray is not None:
            self.tray.stop()
        self.destroy()

    def _toggle_windows_autostart(self):
        enabled = bool(self.win_autostart.get())
        ok, msg = set_windows_autostart(enabled)
        if ok:
            self.cfg.start_with_windows = enabled
            self._save()
        else:
            self.win_autostart.set(not enabled)
        self.message.set(msg)

    def _toggle_autostart(self, service: Service, var: BooleanVar):
        service.autostart = bool(var.get())
        self._save()
        self.message.set(f"{service.name}: 自動起動を"
                         + ("ONにしました" if service.autostart else "OFFにしました"))

    # --- service CRUD -----------------------------------------------------
    def add_service(self):
        ServiceDialog(self, Service(), self._added)

    def _added(self, service: Service):
        self.cfg.services.append(service)
        self._after_change(f"{service.name} を追加しました")

    def edit_service(self, service: Service):
        ServiceDialog(self, service, lambda s: self._after_change(f"{s.name} の設定を保存しました"))

    def delete_service(self, service: Service):
        if not messagebox.askyesno("削除確認",
                                   f"「{service.name}」を一覧から削除しますか？\n"
                                   "（サービス本体のファイルは消えません）"):
            return
        self.cfg.services = [s for s in self.cfg.services if s.id != service.id]
        self._after_change(f"{service.name} を削除しました")

    def _after_change(self, msg: str):
        self._save()
        dups = duplicate_ports(self.cfg.services)
        if dups:
            detail = "、".join(f"{p}: {'/'.join(n)}" for p, n in dups.items())
            msg += f"（注意: ポート重複 {detail}）"
        self.message.set(msg)
        self.refresh_all()

    # --- start/stop --------------------------------------------------------
    def _run_async(self, fn, service: Service, verb: str):
        def work():
            ok, msg = fn(service)
            self.after(0, lambda: (self.message.set(f"{service.name}: {msg}"),
                                   self.refresh_all()))
        threading.Thread(target=work, daemon=True).start()
        self.message.set(f"{service.name}: {verb}中…")

    def start_service(self, service: Service):
        self._run_async(self.runner.start, service, "起動")

    def stop_service(self, service: Service):
        self._run_async(self.runner.stop, service, "停止")

    def restart_service(self, service: Service):
        def restart(s: Service):
            self.runner.stop(s)
            return self.runner.start(s)
        self._run_async(restart, service, "再起動")

    def start_all(self):
        for s in self.cfg.services:
            self.start_service(s)

    def stop_all(self):
        for s in self.cfg.services:
            self.stop_service(s)

    def start_autostart_services(self):
        targets = [s for s in self.cfg.services if s.autostart]
        for s in targets:
            self.start_service(s)
        if targets:
            self.message.set(f"自動起動対象 {len(targets)} 件を起動しています")

    def open_service(self, service: Service):
        if service.url:
            webbrowser.open(service.url)
        elif service.directory and Path(service.directory).is_dir():
            self._open_path(service.directory)
        else:
            self.message.set(f"{service.name}: ポート未設定のため開けません")

    def open_log(self, service: Service):
        path = self.runner.log_path(service)
        if not path.exists():
            path.write_text("", encoding="utf-8")
        self._open_path(str(path))

    @staticmethod
    def _open_path(path: str):
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - user-chosen local path
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    # --- status polling -----------------------------------------------------
    def refresh_all(self):
        self._rebuild_rows()
        self._update_statuses()

    def _update_statuses(self):
        def work():
            states = {s.id: self.runner.status(s) for s in self.cfg.services}
            self.after(0, lambda: self._apply_statuses(states))
        threading.Thread(target=work, daemon=True).start()

    def _apply_statuses(self, states: dict[str, str]):
        for sid, state in states.items():
            row = self.rows.get(sid)
            if row:
                row["status"].configure(text=STATUS_TEXT[state],
                                        foreground=STATUS_COLOR[state])

    def _poll(self):
        self._update_statuses()
        self.after(3000, self._poll)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ローカルサービス管理")
    parser.add_argument("--autostart", action="store_true",
                        help="PC起動時の自動呼び出し（チェック済みサービスも起動）")
    args = parser.parse_args(argv)
    App(autostart=args.autostart).mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
