"""讀寫 Windows 剪貼簿（Win32 API）。

OpenClipboard 要給一個視窗，否則 EmptyClipboard 會把擁有者設成 NULL、SetClipboardData 失敗，
所以每次寫入都開一個看不見的 message-only 視窗，寫完就關。

同一次可以放好幾種格式：純文字、Rich Text Format、HTML Format、圖片（CF_DIB＋PNG），
貼上的程式會自己挑它看得懂、最完整的那一種。
"""
import ctypes
import time
from ctypes import wintypes

CF_UNICODETEXT = 13
CF_DIB = 8
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002
HWND_MESSAGE = wintypes.HWND(-3)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.AddClipboardFormatListener.argtypes = [wintypes.HWND]
user32.AddClipboardFormatListener.restype = wintypes.BOOL
user32.RemoveClipboardFormatListener.argtypes = [wintypes.HWND]
user32.RemoveClipboardFormatListener.restype = wintypes.BOOL


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", _POINT),
    ]


user32.PeekMessageW.argtypes = [ctypes.POINTER(_MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.MsgWaitForMultipleObjects.argtypes = [
    wintypes.DWORD, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD,
]
user32.MsgWaitForMultipleObjects.restype = wintypes.DWORD
kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

WM_CLIPBOARDUPDATE = 0x031D
PM_REMOVE = 0x0001
QS_ALLINPUT = 0x04FF
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x00000102

_registered = {}


def fmt_id(name) -> int:
    """格式名稱（例如 "HTML Format"）→ 系統配的編號；數字直接回傳。"""
    if isinstance(name, int):
        return name
    if name not in _registered:
        n = user32.RegisterClipboardFormatW(name)
        if not n:
            raise ctypes.WinError(ctypes.get_last_error())
        _registered[name] = n
    return _registered[name]


# 密碼管理器（KeePass、1Password、Bitwarden 等）複製密碼時會加上這些標記，請別的程式不要讀
SENSITIVE_MARKS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")


class ClipboardBusy(OSError):
    pass


def _open(hwnd, wait_s=2.0):
    deadline = time.monotonic() + wait_s
    while True:
        if user32.OpenClipboard(hwnd):
            return
        if time.monotonic() > deadline:
            raise ClipboardBusy("剪貼簿正被其他程式占用，請再送一次")
        time.sleep(0.05)


def text_bytes(text: str) -> bytes:
    # Windows 慣用 CRLF，iPhone 送來的是 LF；統一轉成 CRLF，貼到記事本等舊程式才不會黏成一行
    data = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    return data.encode("utf-16-le") + b"\x00\x00"


def _put(fmt: int, raw: bytes) -> None:
    hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(1, len(raw)))
    if not hmem:
        raise ctypes.WinError(ctypes.get_last_error())
    ptr = kernel32.GlobalLock(hmem)
    if not ptr:
        kernel32.GlobalFree(hmem)
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memmove(ptr, raw, len(raw))
    kernel32.GlobalUnlock(hmem)
    if not user32.SetClipboardData(fmt, hmem):
        err = ctypes.get_last_error()
        kernel32.GlobalFree(hmem)
        raise ctypes.WinError(err)
    # 成功後記憶體歸系統管，不能再 GlobalFree


def set_formats(items) -> None:
    """一次放好幾種格式。items: [(格式編號或名稱, bytes), ...]，第一個寫不進去就整個失敗。"""
    items = [(fmt_id(f), b) for f, b in items]
    hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    if not hwnd:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        _open(hwnd)
        try:
            if not user32.EmptyClipboard():
                raise ctypes.WinError(ctypes.get_last_error())
            for i, (fmt, raw) in enumerate(items):
                try:
                    _put(fmt, raw)
                except OSError:
                    if i == 0:
                        raise
                    # 額外格式放不進去不影響主要的那一種
        finally:
            user32.CloseClipboard()
    finally:
        user32.DestroyWindow(hwnd)


def set_text(text: str) -> None:
    set_formats([(CF_UNICODETEXT, text_bytes(text))])


def is_sensitive() -> bool:
    return any(user32.IsClipboardFormatAvailable(fmt_id(n)) for n in SENSITIVE_MARKS)


def has_format(name) -> bool:
    return bool(user32.IsClipboardFormatAvailable(fmt_id(name)))


def get_bytes(name):
    """讀某一種格式的原始資料；沒有就回 None。"""
    fmt = fmt_id(name)
    hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    try:
        _open(hwnd)
        try:
            h = user32.GetClipboardData(fmt)
            if not h:
                return None
            size = kernel32.GlobalSize(h)
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return None
            try:
                return ctypes.string_at(ptr, size)
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    finally:
        if hwnd:
            user32.DestroyWindow(hwnd)


def sequence() -> int:
    """剪貼簿每變一次，系統就把這個號碼加一。"""
    return int(user32.GetClipboardSequenceNumber())


class ClipboardWatcher:
    """即時監聽 Windows 剪貼簿變動（AddClipboardFormatListener），不讀剪貼簿內容、平時 0% CPU。"""

    def __init__(self, on_change, on_tick=None, tick_ms: int = 1000):
        self.on_change = on_change
        self.on_tick = on_tick
        self.tick_ms = tick_ms
        self._stop_ev = kernel32.CreateEventW(None, True, False, None)

    def stop(self) -> None:
        if self._stop_ev:
            kernel32.SetEvent(self._stop_ev)

    def run(self) -> None:
        hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        listening = bool(hwnd and user32.AddClipboardFormatListener(hwnd))
        msg = _MSG()
        ev = wintypes.HANDLE(self._stop_ev) if self._stop_ev else None
        try:
            while True:
                if listening and ev:
                    r = user32.MsgWaitForMultipleObjects(1, ctypes.byref(ev), False, self.tick_ms, QS_ALLINPUT)
                    if r == WAIT_OBJECT_0:
                        break
                    if r == WAIT_OBJECT_0 + 1:
                        changed = False
                        while user32.PeekMessageW(ctypes.byref(msg), hwnd, 0, 0, PM_REMOVE):
                            if msg.message == WM_CLIPBOARDUPDATE:
                                changed = True
                        if changed:
                            self.on_change()
                        continue
                    if r == WAIT_TIMEOUT and self.on_tick:
                        self.on_tick()
                else:
                    # 備援：系統不支援 listener 時改用 0.2 秒輪詢
                    if ev and user32.MsgWaitForMultipleObjects(1, ctypes.byref(ev), False, 200, 0) == WAIT_OBJECT_0:
                        break
                    if not ev:
                        time.sleep(0.2)
                    self.on_change()
                    if self.on_tick:
                        self.on_tick()
        finally:
            if listening:
                user32.RemoveClipboardFormatListener(hwnd)
            if hwnd:
                user32.DestroyWindow(hwnd)
            if self._stop_ev:
                kernel32.CloseHandle(self._stop_ev)
                self._stop_ev = None


# 記憶體區塊型的標準格式才能原樣存起來；點陣圖、中繼檔、調色盤這類是 GDI 物件，私有格式不知道是什麼
_PLAIN_STD = {1, 4, 5, 6, 7, 8, 10, 11, 12, 13, 15, 16, 17}


def snapshot(max_total: int = 64_000_000):
    """把剪貼簿每一種格式的原始資料存下來，之後可以 restore 回去。
    回傳 [(格式編號, bytes), ...]；空的回 []；太大或讀不到回 None。"""
    hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    try:
        _open(hwnd)
        try:
            fmts, f = [], 0
            while True:
                f = user32.EnumClipboardFormats(f)
                if not f:
                    break
                fmts.append(f)
            have = set(fmts)
            out, total = [], 0
            for f in fmts:
                if not (f in _PLAIN_STD or f >= 0xC000):
                    continue
                if f in (1, 7, 16) and 13 in have:     # 系統由 Unicode 文字自動產生的
                    continue
                if f == 17 and 8 in have:              # 系統由 CF_DIB 自動產生的
                    continue
                h = user32.GetClipboardData(f)
                if not h:
                    continue
                size = kernel32.GlobalSize(h)
                total += size
                if total > max_total:
                    return None
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    continue
                try:
                    out.append((f, ctypes.string_at(ptr, size)))
                finally:
                    kernel32.GlobalUnlock(h)
            return out
        finally:
            user32.CloseClipboard()
    finally:
        if hwnd:
            user32.DestroyWindow(hwnd)


def restore(items) -> None:
    """把 snapshot 存的格式放回去；items 是空的就清空剪貼簿。"""
    if not items:
        hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        try:
            _open(hwnd)
            try:
                user32.EmptyClipboard()
            finally:
                user32.CloseClipboard()
        finally:
            if hwnd:
                user32.DestroyWindow(hwnd)
        return
    set_formats(sorted(items, key=lambda it: 0 if it[0] in (CF_UNICODETEXT, CF_DIB) else 1))


def get_text() -> str:
    """讀目前剪貼簿文字（測試與狀態顯示用）。"""
    hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    try:
        _open(hwnd)
        try:
            h = user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return ""
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    finally:
        if hwnd:
            user32.DestroyWindow(hwnd)
