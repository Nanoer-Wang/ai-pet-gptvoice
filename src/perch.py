"""The native desktop surface. Units passed to the page are CSS pixels."""
import ctypes
import threading
import time
from ctypes import wintypes


class LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("timestamp", wintypes.DWORD)]


def idle_seconds():
    info = LastInput(ctypes.sizeof(LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0
    return ((ctypes.windll.kernel32.GetTickCount() - info.timestamp) & 0xffffffff) // 1000


class Perch:
    def __init__(self, window, smoke=False):
        self.window = window
        self.smoke = smoke
        self.installed = False
        self.tray = None
        self.drag = None
        self.walk = None
        self.place = None
        self.view = "pet"
        self.shape = None
        self._stop = threading.Event()

    def _on_ui(self, callback):
        from System import Action
        form = self.window.native
        if form and not form.IsDisposed:
            if form.InvokeRequired:
                form.Invoke(Action(callback))
            else:
                callback()

    def attach(self):
        if self.installed:
            return
        def initialize():
            from System.Drawing import Color, SystemIcons, Icon
            from System.Windows.Forms import ContextMenuStrip, NotifyIcon, Timer
            from pathlib import Path
            form = self.window.native
            self.form = form
            from src.silhouette import Silhouette
            key = Color.FromArgb(20, 28, 39)
            form.BackColor = key
            form.webview.DefaultBackgroundColor = key
            self.shape = Silhouette(form)
            self.mask_timer = Timer()
            self.mask_timer.Interval = 42
            self.mask_timer.Tick += self._clip
            self.mask_timer.Start()
            form.webview.CoreWebView2.Settings.AreDefaultContextMenusEnabled = False
            form.webview.CoreWebView2.Settings.IsStatusBarEnabled = False
            self.timer = Timer()
            self.timer.Interval = 25
            self.timer.Tick += self._frame
            if not self.smoke:
                menu = ContextMenuStrip()
                for title, target in (("回到桌面", "pet"), ("打开小屋", "home"),
                                      ("安静收纳", "mini"), ("退出", "quit")):
                    item = menu.Items.Add(title)
                    item.Click += self._handler(target)
                self.tray = NotifyIcon()
                self.tray.Text = "芽芽 · 桌面伙伴"
                asset = Path(__file__).parent / "garden" / "pet.ico"
                self.tray.Icon = Icon(str(asset)) if asset.exists() else SystemIcons.Application
                form.Icon = self.tray.Icon
                self.tray.ContextMenuStrip = menu
                self.tray.DoubleClick += self._handler("pet")
                self.tray.Visible = True
            form.FormClosed += self._cleanup
            self._resize("pet")
            self.installed = True
        self._on_ui(initialize)

    def _clip(self, *_):
        if self.view == "home" or not self.form.Visible or self.form.IsDisposed:
            return
        try:
            self.shape.update()
        except Exception:
            # The WebView can be disposed while a preview is in flight. Keep
            # the controls usable even on a runtime without preview support.
            self.mask_timer.Stop()
            self.shape.reset(full=True)

    def _cleanup(self, *_):
        self.mask_timer.Stop()
        self.mask_timer.Dispose()
        self.shape.close()
        self._stop.set()
        self.timer.Stop()
        self.timer.Dispose()
        if self.tray:
            self.tray.Visible = False
            self.tray.Dispose()

    def _handler(self, target):
        def click(*_):
            if target == "quit":
                self.form.Close()
                return
            self.form.Show()
            threading.Thread(target=self.window.evaluate_js,
                             args=(f"window.changeView('{target}')",), daemon=True).start()
        return click

    def _area(self):
        from System.Windows.Forms import Screen
        return Screen.FromControl(self.form).WorkingArea

    def _position(self, x, y, area=None):
        area = area or self._area()
        x = max(area.Left, min(area.Right - self.form.Width, round(x)))
        y = max(area.Top, min(area.Bottom - self.form.Height, round(y)))
        from System.Drawing import Point
        self.form.Location = Point(x, y)

    def _resize(self, view):
        from System.Drawing import Size
        f = self.form
        scale = f._scale
        a = self._area()
        width, height = {"pet": (224, 231), "menu": (316, 320),
                         "chat": (346, 396), "home": (430, 770), "mini": (80, 78)}[view]
        if self.installed and self.view == "pet":
            self.place = (f.Left + f.Width // 2, f.Bottom)
        if not self.place:
            self.place = (a.Right - round(155 * scale), a.Bottom)
        if view == "home":
            x, y = a.Right - round(246 * scale), a.Bottom - round(12 * scale)
        elif view == "mini":
            x, y = a.Right, a.Bottom
        else:
            x, y = self.place
        self.drag = self.walk = None
        self.timer.Stop()
        self.view = view
        self.shape.reset(full=view=="home")
        f.Size = Size(min(a.Width, round(width * scale)), min(a.Height, round(height * scale)))
        self._position(x - f.Width / 2, y - f.Height, a)

    def _frame(self, *_):
        if self.drag:
            from System.Windows.Forms import Cursor, MouseButtons, Control
            if Control.MouseButtons != MouseButtons.Left:
                self._release()
                return
            p = Cursor.Position
            self._position(p.X - self.drag[0], p.Y - self.drag[1])
        elif self.walk:
            start, x, y, dx, dy, duration = self.walk
            t = min(1, (time.monotonic() - start) / duration)
            smooth = t*t*(3-2*t)
            self._position(x + dx*smooth, y + dy*smooth)
            if t >= 1:
                self.walk = None
                self.timer.Stop()
        else:
            self.timer.Stop()

    def _release(self):
        self.drag = None
        self.timer.Stop()
        if self.view == "pet":
            f = self.form
            bottom = self._area().Bottom
            self._position(f.Left, bottom - f.Height if bottom - f.Bottom < 70*f._scale else f.Top)
            self.place = (f.Left + f.Width//2, f.Bottom)

    def command(self, op, value=None):
        if op == "idle":
            return idle_seconds()
        if op == "quit":
            self.window.destroy()
            return
        def run():
            from System.Windows.Forms import Cursor
            f = self.form
            if op == "view":
                self._resize(value)
            elif op == "hide" and self.tray:
                f.Hide()
            elif op == "drag":
                self.walk = None
                if isinstance(value, list) and len(value) == 2:
                    self.drag = tuple(round(n*f._scale) for n in value)
                else:
                    self.drag = (Cursor.Position.X - f.Left, Cursor.Position.Y - f.Top)
                self.timer.Start()
            elif op == "release":
                self._release()
            elif op == "walk" and self.view == "pet" and not self.drag:
                area = self._area()
                dx = round(max(-210, min(210, value)) * f._scale)
                if f.Left + dx < area.Left or f.Right + dx > area.Right:
                    dx = -dx
                self.walk = (time.monotonic(), f.Left, f.Top, dx, 0, 3.5)
                self.timer.Start()
            elif op == "land":
                self._position(f.Left, self._area().Bottom - f.Height)
                self.place = (f.Left + f.Width//2, f.Bottom)
        self._on_ui(run)
