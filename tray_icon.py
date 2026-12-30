"""Optional system-tray icon (pystray + Pillow).

If the libraries are not installed the manager still works as a normal
window; closing it then minimises instead of hiding to the tray.
"""
from __future__ import annotations

import threading


def tray_available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        return False


def _make_image():
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, 60, 60], radius=12, fill=(31, 111, 235, 255))
    d.ellipse([22, 22, 42, 42], fill=(255, 255, 255, 255))
    return img


class TrayIcon:
    def __init__(self, on_show, on_start_autostart, on_stop_all, on_quit):
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("管理画面を表示", lambda: on_show(), default=True),
            pystray.MenuItem("自動起動対象を起動", lambda: on_start_autostart()),
            pystray.MenuItem("全て停止", lambda: on_stop_all()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("終了", lambda: on_quit()),
        )
        self.icon = pystray.Icon("LocalServiceManager", _make_image(),
                                 "ローカルサービス管理", menu)
        self._thread = threading.Thread(target=self.icon.run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        try:
            self.icon.stop()
        except Exception:
            pass
