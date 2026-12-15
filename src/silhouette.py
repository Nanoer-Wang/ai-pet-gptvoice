"""Clip a WebView2 window to its rendered controls, including mouse hit testing."""
import ctypes as c
import io
import re
import struct
from ctypes import wintypes as w

from PIL import Image, ImageChops


def mask_rects(image):
    """Group foreground runs into non-overlapping scanline rectangles."""
    bg = Image.new('RGB', image.size, (20, 28, 39))
    delta = ImageChops.difference(image, bg).convert('L').point([0] * 8 + [255] * 248)
    width, height = image.size
    mask = delta.tobytes()
    runs = re.compile(b'\xff+')
    rect = struct.Struct('<4i').pack
    data = bytearray()
    for y in range(height):
        start = y * width
        for run in runs.finditer(mask, start, start + width):
            data += rect(run.start()-start, y, run.end()-start, y+1)
    if not data:
        return None
    return struct.pack('<4I4i', 32, 1, len(data)//16, len(data), 0, 0, width, height) + data


class Silhouette:
    def __init__(self, form):
        self.form = form
        self.gdi = g = c.windll.gdi32
        self.user = u = c.windll.user32
        self.hwnd = form.Handle.ToInt64()
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
        self.png = CoreWebView2CapturePreviewImageFormat.Png
        self.previous = self.pending = None
        self.generation = 0
        g.ExtCreateRegion.argtypes = [c.c_void_p, w.DWORD, c.c_char_p]
        g.ExtCreateRegion.restype = w.HRGN
        g.DeleteObject.argtypes = [w.HANDLE]
        u.SetWindowRgn.argtypes = [w.HWND,w.HRGN,w.BOOL]
        self.disable_backdrop()
        from Microsoft.Win32 import SystemEvents
        SystemEvents.UserPreferenceChanged += self.disable_backdrop

    def disable_backdrop(self, *_):
        # Windows 11's Mica fills the whole bounding box even after clipping.
        c.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 38, c.byref(c.c_int(1)), 4)

    def close(self):
        from Microsoft.Win32 import SystemEvents
        SystemEvents.UserPreferenceChanged -= self.disable_backdrop
        self.pending = None

    def reset(self, full=False):
        self.previous = None
        self.generation += 1
        if full:
            self.user.SetWindowRgn(self.hwnd,None,True)

    def update(self):
        from System.IO import MemoryStream
        if self.pending:
            task, stream, generation = self.pending
            if not task.IsCompleted:
                return
            self.pending = None
            try:
                if not task.IsFaulted and not task.IsCanceled and self.generation == generation:
                    self.apply(bytes(stream.ToArray()))
            finally:
                stream.Dispose()
        stream = MemoryStream()
        task = self.form.webview.CoreWebView2.CapturePreviewAsync(self.png,stream)
        self.pending = task,stream,self.generation

    def apply(self, png):
        with Image.open(io.BytesIO(png)) as image:
            frame = image.convert('RGB')
        size = (self.form.ClientSize.Width, self.form.ClientSize.Height)
        if frame.size != size:
            # Fractional display scaling can give WebView2 one extra row or column.
            if abs(frame.width-size[0]) <= 1 and abs(frame.height-size[1]) <= 1:
                frame = frame.crop((0, 0, *size))
            else:
                # Old viewport while the browser is switching views.
                return
        data = mask_rects(frame)
        if data is None or data == self.previous:
            return
        region = self.gdi.ExtCreateRegion(None,len(data),data)
        if region:
            if self.user.SetWindowRgn(self.hwnd,region,True):
                self.previous = data
            else:
                self.gdi.DeleteObject(region)
