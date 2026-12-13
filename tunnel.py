"""管 cloudflared：支援「免費臨時通道（Quick Tunnel）」與「自有網域固定通道（Named Tunnel）」。

用 Windows Job Object 綁住子程序：就算主程式被強制結束，cloudflared 也會跟著被系統收掉，
不會留下一堆孤兒程序。連線狀態從 cloudflared 的 metrics /ready 讀。
"""
import ctypes
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger("clip-bridge")

CREATE_NO_WINDOW = 0x08000000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JobObjectExtendedLimitInformation = 9

CLOUDFLARED_DL_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    "cloudflared-windows-amd64.exe"
)
_QUICK_URL_RE = re.compile(r"https://([a-z0-9-]+\.trycloudflare\.com)", re.I)
_LOGIN_URL_RE = re.compile(r"https://dash\.cloudflare\.com/\S+", re.I)
_HOST_RE = re.compile(r"^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$")


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
_k32.CreateJobObjectW.restype = wintypes.HANDLE
_k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
_k32.SetInformationJobObject.restype = wintypes.BOOL
_k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_k32.AssignProcessToJobObject.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.CloseHandle.restype = wintypes.BOOL


def _make_kill_job():
    job = _k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _k32.SetInformationJobObject(job, JobObjectExtendedLimitInformation,
                                        ctypes.byref(info), ctypes.sizeof(info)):
        _k32.CloseHandle(job)
        return None
    return job


def find_cloudflared(cfg_path: str = "", extra_dirs=()) -> str:
    candidates = [cfg_path]
    for d in extra_dirs or ():
        if d:
            candidates.append(str(Path(d) / "cloudflared.exe"))
    candidates.extend([
        shutil.which("cloudflared"),
        r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
        r"C:\Program Files\cloudflared\cloudflared.exe",
    ])
    for p in candidates:
        if p and Path(p).is_file():
            return str(p)
    raise FileNotFoundError("找不到 cloudflared.exe")


def has_cloudflared(cfg_path: str = "", extra_dirs=()) -> bool:
    try:
        find_cloudflared(cfg_path, extra_dirs)
        return True
    except FileNotFoundError:
        return False


def download_cloudflared(dest: Path, on_progress=None) -> Path:
    """從 Cloudflare 官方 GitHub Releases 下載 Windows 版 cloudflared.exe。"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".exe.tmp")
    req = urllib.request.Request(CLOUDFLARED_DL_URL, headers={"User-Agent": "clip-bridge"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            with open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    out.write(chunk)
                    got += len(chunk)
                    if on_progress:
                        on_progress(got, total)
        if tmp.stat().st_size < 10_000_000:
            raise RuntimeError("下載的連線元件檔案過小，可能未下載完整")
        with open(tmp, "rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("下載的檔案不是有效的 Windows 執行檔")
        os.replace(tmp, dest)
        log.info("已下載官方 cloudflared.exe（%d MB）", dest.stat().st_size // 1_000_000)
        return dest
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def _read_metrics_ready(metrics_port: int) -> tuple:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{metrics_port}/ready", timeout=1) as r:
            data = json.loads(r.read() or b"{}")
            return True, int(data.get("readyConnections") or 0)
    except urllib.error.HTTPError as e:  # 503 = 還沒連上
        try:
            n = int(json.loads(e.read() or b"{}").get("readyConnections") or 0)
        except Exception:
            n = 0
        return True, n
    except Exception:
        return False, 0


class Tunnel:
    """自有網域固定通道（Named Tunnel）。"""

    def __init__(self, exe: str, config: Path, name: str, metrics_port: int, log_path: Path):
        self.exe = exe
        self.config = config
        self.name = name
        self.metrics_port = metrics_port
        self.log_path = log_path
        self.proc = None
        self._stop = threading.Event()
        self._job = _make_kill_job()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="cloudflared", daemon=True)
        self._thread.start()

    def _launch(self):
        if self.log_path.exists() and self.log_path.stat().st_size > 5_000_000:
            self.log_path.unlink()
        logf = open(self.log_path, "ab")
        cmd = [self.exe, "tunnel", "--no-autoupdate", "--config", str(self.config),
               "--metrics", f"127.0.0.1:{self.metrics_port}", "run", self.name]
        proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW)
        logf.close()
        if self._job:
            _k32.AssignProcessToJobObject(self._job, wintypes.HANDLE(proc._handle))
        return proc

    def _loop(self):
        backoff = 2
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                self.proc = self._launch()
                log.info("cloudflared（固定網域）已啟動（pid %s）", self.proc.pid)
                code = self.proc.wait()
            except Exception:
                log.exception("cloudflared 啟動失敗")
                code = None
            if self._stop.is_set():
                break
            backoff = 2 if time.monotonic() - started > 60 else min(backoff * 2, 60)
            log.warning("cloudflared 結束（代碼 %s），%d 秒後重開", code, backoff)
            self._stop.wait(backoff)

    def status(self) -> dict:
        if not self.proc or self.proc.poll() is not None:
            return {"state": "down", "connections": 0}
        _, n = _read_metrics_ready(self.metrics_port)
        return {"state": "up" if n > 0 else "connecting", "connections": n}

    def stop(self):
        self._stop.set()
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if self._job:
            _k32.CloseHandle(self._job)
            self._job = None


class QuickTunnel:
    """免帳號、免買網域的免費臨時通道（trycloudflare.com）。"""

    def __init__(self, exe: str, public_port: int, metrics_port: int, log_path: Path, on_url=None):
        self.exe = exe
        self.public_port = public_port
        self.metrics_port = metrics_port
        self.log_path = log_path
        self.on_url = on_url
        self.public_url = ""
        self.proc = None
        self._stop = threading.Event()
        self._job = _make_kill_job()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, name="cloudflared-quick", daemon=True)
        self._thread.start()

    def _launch(self):
        if self.log_path.exists() and self.log_path.stat().st_size > 5_000_000:
            self.log_path.unlink()
        cmd = [
            self.exe, "tunnel", "--no-autoupdate",
            "--url", f"http://127.0.0.1:{self.public_port}",
            "--metrics", f"127.0.0.1:{self.metrics_port}",
        ]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
        if self._job:
            _k32.AssignProcessToJobObject(self._job, wintypes.HANDLE(proc._handle))
        return proc

    def _pump_output(self, proc):
        with open(self.log_path, "ab") as logf:
            for raw in iter(proc.stdout.readline, b""):
                logf.write(raw)
                logf.flush()
                if not self.public_url:
                    line = raw.decode("utf-8", "ignore")
                    m = _QUICK_URL_RE.search(line)
                    if m:
                        url = f"https://{m.group(1).lower()}"
                        self.public_url = url
                        log.info("免費臨時通道已取得網址")
                        if self.on_url:
                            try:
                                self.on_url(url)
                            except Exception:
                                log.exception("通知臨時網址回呼失敗")

    def _loop(self):
        backoff = 2
        while not self._stop.is_set():
            started = time.monotonic()
            self.public_url = ""
            try:
                self.proc = self._launch()
                log.info("cloudflared（免費臨時通道）已啟動（pid %s）", self.proc.pid)
                self._pump_output(self.proc)
                code = self.proc.wait()
            except Exception:
                log.exception("cloudflared（免費臨時通道）啟動失敗")
                code = None
            if self._stop.is_set():
                break
            backoff = 2 if time.monotonic() - started > 60 else min(backoff * 2, 60)
            log.warning("免費臨時通道結束（代碼 %s），%d 秒後重連", code, backoff)
            self._stop.wait(backoff)

    def status(self) -> dict:
        if not self.proc or self.proc.poll() is not None:
            return {"state": "down", "connections": 0, "url": ""}
        _, n = _read_metrics_ready(self.metrics_port)
        ready = n > 0 and bool(self.public_url)
        return {"state": "up" if ready else "connecting", "connections": n, "url": self.public_url}

    def stop(self):
        self._stop.set()
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if self._job:
            _k32.CloseHandle(self._job)
            self._job = None


def clean_hostname(raw: str) -> str:
    h = (raw or "").strip().lower()
    h = re.sub(r"^https?://", "", h)
    h = re.sub(r"/.*$", "", h)
    if not _HOST_RE.match(h):
        raise ValueError(f"網址格式不對：{raw}（請填像 clip.example.com 這樣的網址）")
    return h


def setup_custom_tunnel(exe: str, hostname: str, tunnel_name: str, data_dir: Path, public_port: int,
                        on_step=None, on_auth_url=None) -> dict:
    """在背景完成 Cloudflare 自有網域綁定（登入 → 建立 tunnel → 設 DNS → 寫 tunnel.yml）。"""
    step = on_step or (lambda _m: None)
    host = clean_hostname(hostname)
    cf_dir = Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".cloudflared"

    if not (cf_dir / "cert.pem").exists():
        step("正在開啟瀏覽器，請登入 Cloudflare 並點選你的網域…")
        proc = subprocess.Popen(
            [exe, "tunnel", "login"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
        deadline = time.monotonic() + 300
        out_lines = []

        def reader():
            for raw in iter(proc.stdout.readline, b""):
                ln = raw.decode("utf-8", "ignore").strip()
                if ln:
                    out_lines.append(ln)
                    m = _LOGIN_URL_RE.search(ln)
                    if m and on_auth_url:
                        on_auth_url(m.group(0))

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.3)
        if proc.poll() is None:
            proc.kill()
            raise RuntimeError("等待 Cloudflare 登入逾時（超過 5 分鐘），請再按一次重試")
        t.join(timeout=2)
        if proc.returncode != 0 or not (cf_dir / "cert.pem").exists():
            raise RuntimeError("Cloudflare 登入沒有完成，請確認已在瀏覽器按「授權」後再試一次")

    def list_tunnels():
        r = subprocess.run(
            [exe, "tunnel", "list", "--output", "json"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
            creationflags=CREATE_NO_WINDOW, timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError("讀不到 Cloudflare 通道清單，請檢查網路連線後重試")
        return json.loads(r.stdout or "[]") or []

    step(f"正在檢查通道「{tunnel_name}」…")
    existing = next((x for x in list_tunnels() if x.get("name") == tunnel_name), None)
    if not existing:
        step(f"正在建立新的通道「{tunnel_name}」…")
        r = subprocess.run(
            [exe, "tunnel", "create", tunnel_name],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
            creationflags=CREATE_NO_WINDOW, timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError("建立 Cloudflare 通道失敗：" + (r.stderr or r.stdout or "").strip()[:200])
        existing = next((x for x in list_tunnels() if x.get("name") == tunnel_name), None)
        if not existing:
            raise RuntimeError("通道已建立但在清單找不到，請稍後再試一次")

    tid = existing["id"]
    cred = cf_dir / f"{tid}.json"
    if not cred.exists():
        raise RuntimeError(
            f"找不到這個通道的本機憑證（{cred.name}），它可能是在別台電腦建的。"
            "請到 config.json 把 tunnel_name 換個名字後再設定。"
        )

    step(f"正在把 {host} 指向這台電腦…")
    r_dns = subprocess.run(
        [exe, "tunnel", "route", "dns", tunnel_name, host],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
        creationflags=CREATE_NO_WINDOW, timeout=30,
    )
    dns_warning = ""
    if r_dns.returncode != 0:
        msg = (r_dns.stderr or r_dns.stdout or "").strip()
        if "already exists" not in msg.lower():
            dns_warning = f"提醒：自動設定網址紀錄未完全成功（{host} 可能已有舊紀錄），若連不上請到 Cloudflare 後台檢查。"

    yml = (
        f"tunnel: {tid}\n"
        f"credentials-file: {cred}\n"
        f"ingress:\n"
        f"  - hostname: {host}\n"
        f"    service: http://127.0.0.1:{int(public_port)}\n"
        f"  - service: http_status:404\n"
    )
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "tunnel.yml").write_text(yml, encoding="utf-8")
    return {"ok": True, "hostname": host, "tunnel_id": tid, "dns_warning": dns_warning}
