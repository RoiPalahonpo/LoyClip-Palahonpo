"""手機剪貼簿同步（clip-bridge）：Windows 系統匣常駐程式。

支援三種連線方式（可在電腦設定頁一鍵切換）：
  - quick ：免費臨時連線（Cloudflare Quick Tunnel，預設，免買網域、免帳號、開機即用）
  - lan   ：家裡同 Wi-Fi 模式（免買網域、網址固定不換，適合 iPhone 捷徑）
  - custom：綁定自有網域（Cloudflare Named Tunnel，永久固定＋4G/5G 全通）

用法：
  clip-bridge.exe / pythonw app.py   正常常駐（系統匣，手動開啟時自動跳出設定頁）
  python app.py --headless           不開系統匣，前景執行（除錯用，Ctrl+C 結束）
  python app.py --no-tunnel          不啟動 cloudflared（只在本機測試）
  python app.py --autostart          開機自動啟動用（靜默縮在右下角系統匣）
  python app.py --data-dir D         設定、金鑰、紀錄放在 D（預設是程式所在的資料夾）
"""
import argparse
import ctypes
import hashlib
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
import winreg
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
if not IS_FROZEN:
    sys.path.insert(0, str(APP_DIR))

import appicon  # noqa: E402
import bridge  # noqa: E402
import clipboard_win  # noqa: E402
import images  # noqa: E402
import tunnel as tunnel_mod  # noqa: E402

APP_TITLE = "洛伊手機剪貼簿同步 · Palahonpo.com"
OFFICIAL_URL = "https://palahonpo.com/clip/"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_ASCII_HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")

# 這幾個路徑會被 --data-dir 改掉（use_data_dir）
DATA_DIR = APP_DIR
CONFIG_PATH = APP_DIR / "config.json"
KEY_PATH = APP_DIR / ".clip_key"
LOG_DIR = APP_DIR / "logs"
TUNNEL_CONFIG = APP_DIR / "tunnel.yml"

DEFAULT_CONFIG = {
    "connection_mode": "",       # 空值時：已有 hostname+tunnel.yml 用 custom，否則預設 quick（免費臨時連線）
    "hostname": "",              # 自有網域模式用，例如 clip.example.com
    "lan_host": "",              # 同 Wi-Fi 模式指定位址（空值則自動偵測本機 IP）
    "tunnel_name": "clip-bridge",
    "public_port": 8790,
    "admin_port": 8791,
    "metrics_port": 8792,
    "max_bytes": 50_000_000,
    "notify": True,
    "pull_enabled": True,
    "image_to_album": True,
    "auto_mode": "auto",
    "auto_flip_seconds": 60,
    "auto_fresh_seconds": 25,
}

log = logging.getLogger("clip-bridge")

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateMutexW.restype = wintypes.HANDLE
_k32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateEventW.restype = wintypes.HANDLE
_k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_k32.OpenEventW.restype = wintypes.HANDLE
_k32.SetEvent.argtypes = [wintypes.HANDLE]
_k32.SetEvent.restype = wintypes.BOOL
_k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.WaitForSingleObject.restype = wintypes.DWORD
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.CloseHandle.restype = wintypes.BOOL

EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0


def use_data_dir(d: Path):
    global DATA_DIR, CONFIG_PATH, KEY_PATH, LOG_DIR, TUNNEL_CONFIG
    DATA_DIR = d.resolve()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH = DATA_DIR / "config.json"
    KEY_PATH = DATA_DIR / ".clip_key"
    LOG_DIR = DATA_DIR / "logs"
    TUNNEL_CONFIG = DATA_DIR / "tunnel.yml"


def _instance_tag() -> str:
    return hashlib.sha1(str(DATA_DIR).lower().encode("utf-8")).hexdigest()[:12]


def setup_logging():
    LOG_DIR.mkdir(exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = RotatingFileHandler(LOG_DIR / "clip-bridge.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)
    if sys.stderr:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        log.addHandler(sh)
    log.setLevel(logging.INFO)


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        save_config(dict(DEFAULT_CONFIG))
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    if cfg.get("connection_mode") not in ("quick", "lan", "custom"):
        cfg["connection_mode"] = "custom" if (cfg.get("hostname") and TUNNEL_CONFIG.exists()) else "quick"
    return cfg


def tunnel_ready(cfg: dict) -> bool:
    """有網址、也有 tunnel.yml，才啟動自有網域的 cloudflared。"""
    return bool(cfg.get("hostname")) and TUNNEL_CONFIG.exists()


def save_config(cfg: dict):
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def single_instance() -> bool:
    tag = _instance_tag()
    single_instance.handle = _k32.CreateMutexW(None, False, f"Local\\ClipBridge-{tag}")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def signal_existing_instance() -> bool:
    """若程式已在執行，喚醒它打開瀏覽器設定頁（小白重複點桌面圖示也不會找不到視窗）。"""
    ev = _k32.OpenEventW(EVENT_MODIFY_STATE, False, f"Local\\ClipBridgeShow-{_instance_tag()}")
    if not ev:
        return False
    try:
        return bool(_k32.SetEvent(ev))
    finally:
        _k32.CloseHandle(ev)


def message_box(text: str):
    ctypes.windll.user32.MessageBoxW(None, text, APP_TITLE, 0x40)


# ---------- 區網偵測與空閒 port ----------

def _pick_free_loopback_port(preferred: int) -> int:
    for port in (int(preferred), 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
        except OSError:
            continue
    return int(preferred)


def detect_lan_candidates(port: int) -> list:
    """偵測區網位址（不發任何封包，只問系統預設出口網卡）與本機 .local 名稱。"""
    out = []
    seen = set()
    for target in ("8.8.8.8", "1.1.1.1"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((target, 80))
                ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in seen:
                seen.add(ip)
                out.append({"host": ip, "url": f"http://{ip}:{port}", "label": f"區網 IP：{ip}（推薦，馬上可連）"})
                break
        except OSError:
            continue
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith(("127.", "169.254.")) and ip not in seen:
                seen.add(ip)
                out.append({"host": ip, "url": f"http://{ip}:{port}", "label": f"其他網卡 IP：{ip}"})
    except OSError:
        pass
    name = socket.gethostname().strip()
    if name and _ASCII_HOST_RE.match(name):
        local = f"{name}.local"
        out.append({"host": local, "url": f"http://{local}:{port}", "label": f"電腦名稱：{local}（IP 變動也不改網址）"})
    return out


# ---------- 開機自動啟動（Windows 登錄檔 + 舊版啟動捷徑相容） ----------

def _autostart_reg_name() -> str:
    return "ClipBridge" if DATA_DIR == APP_DIR else f"ClipBridge-{_instance_tag()}"


def _legacy_startup_lnk() -> Path:
    appdata = Path(os.environ.get("APPDATA", ""))
    return appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "手機剪貼簿同步.lnk"


def _autostart_command() -> str:
    extra = f' --data-dir "{DATA_DIR}"' if DATA_DIR != APP_DIR else ""
    if IS_FROZEN:
        return f'"{Path(sys.executable).resolve()}" --autostart{extra}'
    pyw = Path(sys.executable).resolve().with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable).resolve()
    return f'"{exe}" "{APP_DIR / "app.py"}" --autostart{extra}'


def is_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, _autostart_reg_name())
            if val:
                return True
    except OSError:
        pass
    return DATA_DIR == APP_DIR and _legacy_startup_lnk().exists()


def set_autostart(enabled: bool) -> bool:
    name = _autostart_reg_name()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, _autostart_command())
        else:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
    if not enabled and DATA_DIR == APP_DIR:
        lnk = _legacy_startup_lnk()
        if lnk.exists():
            try:
                lnk.unlink()
            except OSError:
                pass
    log.info("開機自動啟動：%s", "開" if enabled else "關")
    return is_autostart()


# ---------- 系統匣圖示 ----------

def make_icon(state: str):
    visual = "up" if state in ("up", "lan") else "down" if state in ("down", "no_cf") else "connecting"
    return appicon.draw(64, visual)


STATE_TEXT = {
    "up": "已連線，手機可以掃條碼或同步",
    "lan": "同 Wi-Fi 模式已就緒",
    "connecting": "正在建立連線…",
    "downloading": "正在下載連線小工具…",
    "down": "連線中斷，正在重試",
    "unrouted": "網址還沒通（請檢查網域設定）",
    "off": "只在本機測試",
    "unset": "請在設定頁輸入自己的網址",
    "no_cf": "找不到連線小工具（cloudflared.exe）",
}


class App:
    def __init__(self, args):
        self.args = args
        self.cfg = load_config()
        self.icon = None
        self.tunnel = None
        self._watcher = None
        self._show_ev = None
        self._stop_ev = threading.Event()
        self._mode_lock = threading.RLock()
        self._own_seq = None   # 這個程式自己寫剪貼簿後的序號，監看時不算「電腦上剛複製」
        self._last_seq = clipboard_win.sequence()
        self._quick_url = ""
        self._public_bind = "0.0.0.0" if self.cfg.get("connection_mode") == "lan" else "127.0.0.1"
        self._custom_setup = {"running": False, "step": "", "error": "", "auth_url": ""}
        self._downloading_cf = False
        self._cf_error = ""

        self.state = bridge.State(self.cfg, KEY_PATH, self.on_clip, self.on_pull, on_peek=self.on_peek,
                                  pc_snapshot=self.pc_snapshot, pc_restore=self.pc_restore, notify=self._notify)
        self.state.on_changed = self._refresh_menu
        self.state.get_public_base = self.current_public_base
        self.state.get_mode_info = self._mode_info
        self.state.on_set_mode = self._api_set_mode
        self.state.on_set_autostart = self._api_set_autostart
        self.state.on_setup_custom = self._api_setup_custom
        self.state.on_toggle_setting = self._api_toggle_setting

        mode = self.cfg.get("connection_mode", "quick")
        self.public, self.admin = bridge.make_servers(
            self.state, public_host=self._public_bind,
            fallback_admin=True, fallback_public=(mode in ("quick", "lan")),
        )
        self._public_port = self.public.server_address[1]
        self._admin_port = self.admin.server_address[1]

        self._tstate = "connecting"
        self._tinfo = {"state": "connecting", "connections": 0}
        self._probe_reset = threading.Event()
        self.state.tunnel_status = lambda: self._tinfo

    def _cf_dirs(self) -> tuple:
        return (APP_DIR, DATA_DIR)

    def _ensure_cloudflared(self) -> str:
        try:
            return tunnel_mod.find_cloudflared(self.cfg.get("cloudflared", ""), self._cf_dirs())
        except FileNotFoundError:
            pass
        self._downloading_cf = True
        self._cf_error = ""
        try:
            dest = DATA_DIR / "cloudflared.exe"
            tunnel_mod.download_cloudflared(dest)
            return str(dest)
        except Exception as e:
            self._cf_error = str(e)
            log.exception("自動下載 cloudflared.exe 失敗")
            raise
        finally:
            self._downloading_cf = False

    def current_public_base(self) -> str:
        mode = self.cfg.get("connection_mode", "quick")
        if mode == "lan":
            host = (self.cfg.get("lan_host") or "").strip()
            if not host:
                cands = detect_lan_candidates(self._public_port)
                host = cands[0]["host"] if cands else ""
            return f"http://{host}:{self._public_port}" if host else ""
        if mode == "quick":
            return self._quick_url
        h = (self.cfg.get("hostname") or "").strip()
        return f"https://{h}" if (h and TUNNEL_CONFIG.exists()) else ""

    def _mode_info(self) -> dict:
        mode = self.cfg.get("connection_mode", "quick")
        cands = detect_lan_candidates(self._public_port)
        lan_host = (self.cfg.get("lan_host") or "").strip() or (cands[0]["host"] if cands else "")
        return {
            "mode": mode,
            "lan_candidates": cands,
            "lan_host": lan_host,
            "autostart": is_autostart(),
            "custom_setup": dict(self._custom_setup),
            "has_cloudflared": tunnel_mod.has_cloudflared(self.cfg.get("cloudflared", ""), self._cf_dirs()),
        }

    def _notify(self, msg: str, title: str = None):
        """Windows 通知：標題寫方向（例如「手機 → 電腦」），內文第一行是內容預覽、第二行是放到哪裡。"""
        if self.icon and self.cfg.get("notify", True):
            try:
                self.icon.notify(msg, title or APP_TITLE)
            except Exception:
                log.exception("通知失敗")

    # 收到手機送來的東西：純文字、格式版（RTF／HTML）或圖片一起放進剪貼簿
    def on_clip(self, clip):
        clipboard_win.set_formats(clip.formats())
        self._own_seq = clipboard_win.sequence()
        self._last_seq = self._own_seq
        if getattr(clip, "page", None) is not None:
            self._notify(bridge.say(bridge.clip_preview(clip), "放進電腦的是網址，不是圖片。要傳圖片，先在手機存到「照片」再拷貝"),
                         bridge.PHONE_TO_PC)
        else:
            where = "已放進電腦剪貼簿，保留原本的格式" if clip.styled else "已放進電腦剪貼簿"
            self._notify(bridge.say(bridge.clip_preview(clip), f"{where}，按 Ctrl+V 貼上"), bridge.PHONE_TO_PC)
        self._refresh_menu()

    # 手機要拿電腦剪貼簿
    def on_pull(self):
        if clipboard_win.is_sensitive():
            return "refused", "電腦剪貼簿現在是密碼管理器複製的密碼，為了安全不傳到手機"
        text = clipboard_win.get_text()
        if text and text.strip():
            text = text.replace("\r\n", "\n")
            self._pulled(bridge.preview_text(text))
            return "text", text
        im = images.clipboard_image()
        if im == "files":
            return "empty", "電腦剪貼簿裡是檔案，目前只能拿文字、圖片或圖片檔"
        if im is not None:
            data, mime = images.encode_for_phone(im)
            w, h = im.size
            self._pulled(f"圖片 {w}×{h}", album=self.state.album_pull)
            return "image", (data, mime, w, h)
        return "empty", "電腦剪貼簿是空的，先在電腦上複製文字或圖片"

    def _pulled(self, preview: str, album: bool = False):
        if time.time() > self.state.mute_pull_until:      # 改方向時的那一次已經跳過「已改方向」
            if album:
                self._notify(bridge.say(preview, "已存進手機相簿"), bridge.PC_TO_ALBUM)
            else:
                self._notify(bridge.say(preview, "已放進手機剪貼簿"), bridge.PC_TO_PHONE)
        self._refresh_menu()

    # 自動判斷用：看電腦剪貼簿是什麼，回種類、指紋、摘要與通知用的預覽（預覽只放進回給手機的通知，不寫紀錄）
    def on_peek(self):
        self._sync_pc_change()
        if clipboard_win.is_sensitive():
            return {"kind": "refused"}
        text = clipboard_win.get_text()
        if text and text.strip():
            text = text.replace("\r\n", "\n")
            return {"kind": "text", "fp": bridge.text_fp(text), "summary": f"{len(text)} 字",
                    "preview": bridge.preview_text(text)}
        im = images.clipboard_image()
        if im == "files":
            return {"kind": "files"}
        if im is not None:
            fp = images.fingerprint(im)
            return {"kind": "image", "fp": fp, "summary": f"{fp['w']}×{fp['h']} 圖片",
                    "preview": f"圖片 {fp['w']}×{fp['h']}"}
        return {"kind": "empty"}

    def pc_snapshot(self):
        return None if clipboard_win.is_sensitive() else clipboard_win.snapshot()

    def pc_restore(self, items):
        clipboard_win.restore(items)
        self._own_seq = clipboard_win.sequence()
        self._last_seq = self._own_seq
        self._refresh_menu()

    def _sync_pc_change(self):
        """檢查電腦剪貼簿序號是否變動；若不是本程式自己寫入，立刻更新 pc_changed_at。"""
        seq = clipboard_win.sequence()
        if seq != self._last_seq:
            self._last_seq = seq
            if seq != self._own_seq:
                self.state.pc_changed_at = time.time()

    def _watch_clipboard(self):
        """即時監聽電腦剪貼簿變動，記下被其他程式改動的時間（自動判斷「電腦是不是剛剛複製的」）。"""
        def on_change():
            try:
                with self.state.clip_lock:
                    self._sync_pc_change()
            except Exception:
                log.exception("監看剪貼簿失敗")

        def on_tick():
            try:
                with self.state.clip_lock:
                    self._sync_pc_change()
                    self.state.expire_undo()
            except Exception:
                log.exception("監看剪貼簿失敗")

        self._watcher = clipboard_win.ClipboardWatcher(on_change, on_tick, tick_ms=1000)
        self._watcher.run()

    def _watch_show_event(self):
        """監聽重複開啟訊號：使用者再點桌面圖示時直接打開設定頁。"""
        ev = _k32.CreateEventW(None, False, False, f"Local\\ClipBridgeShow-{_instance_tag()}")
        self._show_ev = ev
        if not ev:
            return
        try:
            while not self._stop_ev.is_set():
                if _k32.WaitForSingleObject(ev, 500) == WAIT_OBJECT_0:
                    if not self._stop_ev.is_set():
                        self.open_setup()
        finally:
            _k32.CloseHandle(ev)
            self._show_ev = None

    def _refresh_menu(self):
        if self.icon:
            try:
                self.icon.update_menu()
            except Exception:
                pass

    def setup_url(self) -> str:
        return f"http://127.0.0.1:{self._admin_port}/{self.state.admin_token}/"

    def open_setup(self, *_):
        webbrowser.open(self.setup_url())

    # ---------- 連線模式切換與自有網域設定 ----------

    def _start_tunnel_for_mode(self):
        """在 _mode_lock 下啟動對應模式的 tunnel（不阻塞主線程下載）。"""
        if self.args.no_tunnel:
            return
        mode = self.cfg.get("connection_mode", "quick")
        if mode == "lan":
            return
        if mode == "custom" and not tunnel_ready(self.cfg):
            log.info("自有網域模式尚未綁定網址，等待使用者在設定頁設定")
            return

        def boot():
            try:
                exe = self._ensure_cloudflared()
            except Exception:
                return
            with self._mode_lock:
                if self._stop_ev.is_set() or self.cfg.get("connection_mode") != mode:
                    return
                if self.tunnel:
                    self.tunnel.stop()
                    self.tunnel = None
                mport = _pick_free_loopback_port(int(self.cfg["metrics_port"]))
                if mode == "quick":
                    self._quick_url = ""

                    def on_url(url):
                        self._quick_url = url
                        self._probe_reset.set()

                    self.tunnel = tunnel_mod.QuickTunnel(
                        exe, self._public_port, mport, LOG_DIR / "cloudflared.log", on_url=on_url
                    )
                    self.tunnel.start()
                elif mode == "custom" and tunnel_ready(self.cfg):
                    self.tunnel = tunnel_mod.Tunnel(
                        exe, TUNNEL_CONFIG, self.cfg["tunnel_name"], mport, LOG_DIR / "cloudflared.log"
                    )
                    self.tunnel.start()

        threading.Thread(target=boot, name="tunnel-boot", daemon=True).start()

    def apply_mode(self, mode: str, lan_host: str = None) -> dict:
        if mode not in ("quick", "lan", "custom"):
            raise ValueError("不支援的連線模式")
        with self._mode_lock:
            old_mode = self.cfg.get("connection_mode")
            self.cfg["connection_mode"] = mode
            if lan_host is not None:
                self.cfg["lan_host"] = lan_host.strip()
            save_config(self.cfg)

            if self.tunnel:
                self.tunnel.stop()
                self.tunnel = None
            self._quick_url = ""

            want_bind = "0.0.0.0" if mode == "lan" else "127.0.0.1"
            if want_bind != self._public_bind:
                old_srv = self.public
                old_srv.shutdown()
                old_srv.server_close()
                try:
                    self.public = bridge.make_public_server(
                        self.state, bind_host=want_bind,
                        fallback_port=(mode in ("quick", "lan")),
                    )
                except OSError:
                    # 還原原本監聽，避免服務中斷
                    self.public = bridge.make_public_server(
                        self.state, bind_host=self._public_bind,
                        port=self._public_port, fallback_port=True,
                    )
                    threading.Thread(target=self.public.serve_forever, daemon=True).start()
                    self.cfg["connection_mode"] = old_mode
                    save_config(self.cfg)
                    raise OSError(f"連接埠 {self.cfg['public_port']} 正被其他程式占用，無法切換模式")
                self._public_bind = want_bind
                self._public_port = self.public.server_address[1]
                threading.Thread(target=self.public.serve_forever, daemon=True).start()
                log.info("對外入口改綁定 %s:%s", self._public_bind, self._public_port)

            self._probe_reset.set()
            self._start_tunnel_for_mode()
            log.info("已切換連線模式：%s", mode)
            return {"ok": True, "mode": mode, "public_base": self.current_public_base()}

    def _api_set_mode(self, data: dict) -> dict:
        mode = str(data.get("mode") or self.cfg.get("connection_mode") or "quick")
        lan_host = data.get("lan_host") if "lan_host" in data else None
        return self.apply_mode(mode, lan_host=lan_host)

    def _api_set_autostart(self, enabled: bool) -> bool:
        ok = set_autostart(enabled)
        self._refresh_menu()
        return ok

    def _api_toggle_setting(self, key: str, value) -> dict:
        if key in ("notify", "pull_enabled", "image_to_album"):
            self.cfg[key] = bool(value)
        elif key == "auto_mode" and value in bridge.AUTO_MODES:
            self.cfg["auto_mode"] = value
        else:
            raise ValueError("無法修改這個設定項目")
        save_config(self.cfg)
        self._refresh_menu()
        return {"ok": True, key: self.cfg[key]}

    def _api_setup_custom(self, hostname: str) -> dict:
        if self._custom_setup.get("running"):
            return {"ok": True, "already_running": True}
        host = tunnel_mod.clean_hostname(hostname)
        self._custom_setup = {"running": True, "step": "準備連線元件…", "error": "", "auth_url": ""}

        def worker():
            try:
                exe = self._ensure_cloudflared()
                res = tunnel_mod.setup_custom_tunnel(
                    exe, host, self.cfg.get("tunnel_name", "clip-bridge"),
                    DATA_DIR, int(self.cfg["public_port"]),
                    on_step=lambda m: self._custom_setup.update(step=m),
                    on_auth_url=lambda u: self._custom_setup.update(auth_url=u),
                )
                with self._mode_lock:
                    self.cfg["hostname"] = res["hostname"]
                    save_config(self.cfg)
                self.apply_mode("custom")
                note = res.get("dns_warning") or f"設定完成！正在連線到 https://{res['hostname']}…"
                self._custom_setup = {"running": False, "step": note, "error": "", "auth_url": ""}
            except Exception as e:
                log.exception("自有網域設定失敗")
                self._custom_setup = {"running": False, "step": "", "error": str(e), "auth_url": ""}

        threading.Thread(target=worker, name="custom-setup", daemon=True).start()
        return {"ok": True, "started": True}

    def start_core(self):
        for srv in (self.public, self.admin):
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        threading.Thread(target=self._watch_clipboard, daemon=True).start()
        threading.Thread(target=self._watch_show_event, daemon=True).start()
        log.info("對外入口 %s:%s、設定頁 127.0.0.1:%s（模式：%s）",
                 self._public_bind, self._public_port, self._admin_port, self.cfg.get("connection_mode"))
        self._start_tunnel_for_mode()

    def stop_core(self):
        self._stop_ev.set()
        if self._watcher:
            self._watcher.stop()
        with self._mode_lock:
            if self.tunnel:
                self.tunnel.stop()
                self.tunnel = None
            pub = self.public
        for srv in (pub, self.admin):
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        log.info("已結束")

    # ---------- 系統匣 ----------
    def _status_text(self, _item=None):
        return "狀態：" + STATE_TEXT.get(self._tstate, self._tstate)

    @staticmethod
    def _hm(at):
        return time.strftime("%H:%M", time.localtime(at))

    def _last_text(self, _item=None):
        lc = self.state.last_clip
        return f"{bridge.PHONE_TO_PC}　" + (f"上次 {self._hm(lc['at'])}，{lc['summary']}" if lc else "還沒有")

    def _last_pull_text(self, _item=None):
        lp = self.state.last_pull
        return f"{bridge.PC_TO_PHONE}　" + (f"上次 {self._hm(lp['at'])}，{lp['summary']}" if lp else "還沒有")

    def _last_auto_text(self, _item=None):
        la = self.state.last_auto
        if not la:
            return "一鍵同步　還沒按過"
        return f"一鍵同步　上次 {self._hm(la['at'])}，{bridge.AUTO_NAMES.get(la['dir'], la['dir'])}（{la['reason']}）"

    def _mode_item(self, mode):
        def act(*_):
            self.cfg["auto_mode"] = mode
            save_config(self.cfg)
            log.info("一鍵同步的方向：%s", {"auto": "自動判斷"}.get(mode, f"固定 {bridge.AUTO_NAMES.get(mode)}"))
            self._refresh_menu()
        return act

    def _mode_checked(self, mode):
        return lambda _i: self.cfg.get("auto_mode", "auto") == mode

    def _toggle_notify(self, *_):
        self.cfg["notify"] = not self.cfg.get("notify", True)
        save_config(self.cfg)

    def _toggle_pull(self, *_):
        self.cfg["pull_enabled"] = not self.cfg.get("pull_enabled", True)
        save_config(self.cfg)
        log.info("允許 %s：%s", bridge.PC_TO_PHONE, "開" if self.cfg["pull_enabled"] else "關")

    def _toggle_album(self, *_):
        self.cfg["image_to_album"] = not self.cfg.get("image_to_album", True)
        save_config(self.cfg)
        log.info("電腦的圖片存進手機相簿：%s", "開" if self.cfg["image_to_album"] else "關")

    def _toggle_autostart(self, *_):
        set_autostart(not is_autostart())
        self._refresh_menu()

    def _open_logs(self, *_):
        os.startfile(LOG_DIR)

    def _open_official(self, *_):
        webbrowser.open(OFFICIAL_URL)

    def _quit(self, icon, _item):
        icon.visible = False
        icon.stop()

    def _probe(self, base_url: str) -> tuple:
        """從外面繞一圈打自己的 /health：通道和伺服器都通才算手機連得到。回傳 (ok, is_dns_err)。"""
        if not base_url:
            return False, False
        url = f"{base_url.rstrip('/')}/health"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "clip-bridge-selfcheck"})
            with urllib.request.urlopen(req, timeout=8) as r:
                return (r.status == 200 and r.read(16) == b"ok"), False
        except urllib.error.URLError as e:
            return False, isinstance(e.reason, socket.gaierror)
        except Exception:
            return False, False

    @staticmethod
    def _flush_dns():
        """避免 Windows 把剛建好還沒生效的免費網址負向快取（NXDOMAIN）卡住。"""
        try:
            subprocess.run(["ipconfig", "/flushdns"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=tunnel_mod.CREATE_NO_WINDOW, timeout=5)
        except Exception:
            pass

    def _watch(self):
        last_probe, reachable, probed_url, url_seen_at, last_flush = 0.0, False, "", 0.0, 0.0
        while not self._stop_ev.is_set():
            if self._probe_reset.is_set():
                self._probe_reset.clear()
                last_probe, reachable, probed_url, url_seen_at = 0.0, False, "", 0.0

            mode = self.cfg.get("connection_mode", "quick")
            conns = 0
            if mode == "lan":
                st = "lan" if self.current_public_base() else "down"
            elif self.args.no_tunnel:
                st = "off"
            elif self._downloading_cf:
                st = "downloading"
            elif self._cf_error and not self.tunnel:
                st = "no_cf"
            elif mode == "custom" and not tunnel_ready(self.cfg):
                st = "unset"
            elif not self.tunnel:
                st = "connecting"
            else:
                t = self.tunnel.status()
                st, conns = t["state"], t["connections"]
                base = self.current_public_base()
                if st == "up" and base:
                    now_m = time.monotonic()
                    if base != probed_url:
                        last_probe, reachable, probed_url, url_seen_at = 0.0, False, base, now_m
                    # 免費臨時網址剛建好先等 3 秒再探測，避免 Windows 過早查到 NXDOMAIN 而被負向快取卡住
                    ready_to_probe = (mode != "quick") or (now_m - url_seen_at >= 3.0)
                    gap = 60 if reachable else (4 if mode == "quick" else 12)
                    if ready_to_probe and now_m - last_probe > gap:
                        reachable, dns_err = self._probe(base)
                        last_probe = time.monotonic()
                        if dns_err and time.monotonic() - last_flush > 12:
                            self._flush_dns()
                            last_flush = time.monotonic()
                    if not reachable:
                        st = "connecting" if mode == "quick" else "unrouted"
                else:
                    last_probe, reachable = 0.0, False

            self._tinfo = {"state": st, "connections": conns}
            if st != self._tstate:
                self._tstate = st
                log.info("連線狀態：%s", STATE_TEXT.get(st, st))
                if self.icon:
                    self.icon.icon = make_icon(st)
                    self.icon.title = f"{APP_TITLE}・{STATE_TEXT.get(st, st)}"
                    self.icon.update_menu()
            self._stop_ev.wait(2)

    def run_tray(self):
        import pystray
        from pystray import Menu, MenuItem as Item
        menu = Menu(
            Item(self._status_text, None, enabled=False),
            Item(self._last_text, None, enabled=False),
            Item(self._last_pull_text, None, enabled=False),
            Item(self._last_auto_text, None, enabled=False),
            Menu.SEPARATOR,
            Item("打開設定與條碼（QR）", self.open_setup, default=True),
            Item("一鍵同步的方向", Menu(
                Item("自動判斷", self._mode_item("auto"), checked=self._mode_checked("auto"), radio=True),
                Item(f"固定 {bridge.PHONE_TO_PC}", self._mode_item("send"), checked=self._mode_checked("send"), radio=True),
                Item(f"固定 {bridge.PC_TO_PHONE}", self._mode_item("pull"), checked=self._mode_checked("pull"), radio=True),
            )),
            Item("傳送時跳通知", self._toggle_notify, checked=lambda _i: self.cfg.get("notify", True)),
            Item(f"允許 {bridge.PC_TO_PHONE}", self._toggle_pull, checked=lambda _i: self.cfg.get("pull_enabled", True)),
            Item("電腦的圖片存進手機相簿", self._toggle_album, checked=lambda _i: self.cfg.get("image_to_album", True)),
            Item("開機自動啟動", self._toggle_autostart, checked=lambda _i: is_autostart()),
            Item("開啟紀錄資料夾", self._open_logs),
            Menu.SEPARATOR,
            Item("啪啦本舖洛伊製作・免費禁止轉賣", None, enabled=False),
            Item("前往官網 Palahonpo.com/clip", self._open_official),
            Menu.SEPARATOR,
            Item("結束", self._quit),
        )
        self.icon = pystray.Icon("clip-bridge", make_icon("connecting"), f"{APP_TITLE}・正在建立連線…", menu)

        def ready(icon):
            icon.visible = True
            if not self.args.autostart:
                self.open_setup()

        threading.Thread(target=self._watch, daemon=True).start()
        self.icon.run(setup=ready)

    def run_headless(self):
        threading.Thread(target=self._watch, daemon=True).start()
        print("設定頁：", self.setup_url(), flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--no-tunnel", action="store_true")
    ap.add_argument("--autostart", action="store_true")
    ap.add_argument("--data-dir", type=Path, default=None)
    args = ap.parse_args()
    if args.data_dir:
        use_data_dir(args.data_dir)

    setup_logging()
    if not single_instance():
        if not args.headless and signal_existing_instance():
            return
        message_box(f"{APP_TITLE}已經在執行了，請看右下角系統匣的咖啡色圖示。")
        return
    try:
        app = App(args)
    except OSError as e:
        log.exception("啟動失敗")
        message_box(f"啟動失敗：{e}\n\n可能是連接埠被占用，詳見 {LOG_DIR / 'clip-bridge.log'}")
        return
    app.start_core()
    try:
        if args.headless:
            app.run_headless()
        else:
            app.run_tray()
    finally:
        app.stop_core()


if __name__ == "__main__":
    main()
