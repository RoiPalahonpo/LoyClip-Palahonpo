"""HTTP 端。

兩個入口，分開兩個 port：
- 對外（public_port）：只綁 127.0.0.1，由 Cloudflare Tunnel 轉進來給手機用。
  POST /clip           帶金鑰，把文字（含格式）或圖片寫進電腦剪貼簿（只送）
  GET  /clip           帶金鑰，拿電腦剪貼簿現在的文字或圖片（只拿）
  POST /sync           帶金鑰，送手機剪貼簿過來，由電腦判斷這次是「手機 → 電腦」還是「電腦 → 手機」；
                       回應一定是幾行文字（方向／內容預覽／放到哪裡），裡面有「放進手機」時，
                       手機端接著 GET /clip 把電腦剪貼簿拿進手機
  GET  /setup/<token>  手機一次性設定頁（10 分鐘內有效）
  GET  /app            手機網頁版（Android、沒有捷徑時用）；本身不含金鑰，金鑰存在手機瀏覽器裡
  GET  /app.webmanifest、/icon-192.png、/icon-512.png、/apple-touch-icon.png  加到主畫面用
  GET  /health         給連線檢查用
- 本機設定頁（admin_port）：只綁 127.0.0.1，tunnel 不會轉到這個 port。
  路徑前面要帶每次啟動隨機產生的 admin token，Host 也要是 127.0.0.1 / localhost。

不記錄剪貼簿內容，也不記錄網址（網址裡有一次性 token）。
"""
import hashlib
import hmac
import json
import logging
import re
import secrets
import socket
import threading
import time
import unicodedata
import urllib.parse
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import appicon
import images
import pages
import richtext

log = logging.getLogger("clip-bridge")

PAIR_TTL = 600          # 手機設定頁有效 10 分鐘
FAIL_WINDOW = 600       # 10 分鐘內
FAIL_LIMIT = 10         # 錯 10 次
BLOCK_SECONDS = 900     # 就擋 15 分鐘


class Unsupported(ValueError):
    pass


class TooLarge(ValueError):
    pass


def _new_key() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


# ---------- 自動判斷用的指紋：只存雜湊，比對兩邊是不是同一個東西 ----------
AUTO_MARK = "放進手機"   # 回應裡有這四個字，捷徑才接著把電腦剪貼簿拿進手機


def text_fp(s):
    if not s:
        return None
    t = unicodedata.normalize("NFC", s).replace("\r\n", "\n").replace("\r", "\n")
    t = "\n".join(line.rstrip() for line in t.split("\n")).strip()
    if not t:
        return None
    return {"kind": "text", "digest": hashlib.sha256(t.encode("utf-8")).hexdigest()}


def clip_fp(clip):
    if clip is None:
        return None
    if clip.image:
        return clip.image.get("fp")
    return text_fp(clip.text)


def same_fp(a, b, loose: bool = False) -> bool:
    """loose：圖片尺寸一樣、縮圖幾乎一樣也算同一張（手機可能把電腦給的圖重新壓縮過）。"""
    if not a or not b or a["kind"] != b["kind"]:
        return False
    if a["digest"] == b["digest"]:
        return True
    if loose and a["kind"] == "image" and (a["w"], a["h"]) == (b["w"], b["h"]):
        ta, tb = a["thumb"], b["thumb"]
        if not ta or len(ta) != len(tb):
            return False
        diffs = [abs(x - y) for x, y in zip(ta, tb)]
        if sum(diffs) / len(diffs) >= 2.0:
            return False
        # 相似截圖若只改了一小塊區域（例如新訊息或按鈕變色），整體平均差可能小於 2，但局部差值會很大
        hot = sum(1 for d in diffs if d >= 18)
        return hot <= max(2, len(diffs) // 300)
    return False


def _same_or_empty(a, b) -> bool:
    return (a is None and b is None) or same_fp(a, b, loose=True)


def _secs(n: float) -> str:
    n = int(n)
    return f"{n // 60} 分鐘" if n % 60 == 0 else f"{n} 秒"


def _pc_reason(pc: dict, pull_ok: bool) -> str:
    if not pull_ok:
        return f"電腦端關掉了「允許 {PC_TO_PHONE}」"
    return {"refused": "電腦剪貼簿是密碼，不傳到手機",
            "files": "電腦剪貼簿是檔案，目前只能拿文字或圖片"}.get(pc.get("kind"), "電腦剪貼簿也是空的")


# ---------- 給人看的方向文字 ----------
# 通知固定排版：第一行是方向（來源 → 目的地），第二行是內容預覽，第三行是放到哪裡、傳反了怎麼辦。
PHONE_TO_PC = "手機 → 電腦"
PC_TO_PHONE = "電腦 → 手機"
PC_TO_ALBUM = "電腦 → 手機相簿"   # 電腦的圖片存進手機相簿（「放進手機相簿」裡也有 AUTO_MARK）
ALBUM_ALREADY = "電腦的這張圖已經存進手機相簿"
ALBUM_KEEP = "剛剛那張圖已經存進相簿，不要的話到「照片」刪掉"
FROM_PHONE = "電腦剪貼簿是手機送來的那張圖，不再送回手機"
NOTHING = "沒有傳"
FIXED_NOTE = "一鍵同步目前固定這個方向，電腦右下角圖示的選單可以改回自動判斷"
AUTO_NAMES = {"send": PHONE_TO_PC, "pull": PC_TO_PHONE, "same": NOTHING, "none": NOTHING,
              "pull-album": PC_TO_ALBUM, "flip-pull-album": f"改方向，{PC_TO_ALBUM}",
              "flip-pull": f"改方向，{PC_TO_PHONE}", "flip-send": f"改方向，{PHONE_TO_PC}",
              "flip-fail": "沒辦法改方向"}
AUTO_MODES = ("auto", "send", "pull")    # 自動判斷／固定 手機 → 電腦／固定 電腦 → 手機


def looks_secret(s: str) -> bool:
    """一整串沒有空白、混了字母、數字和符號的英數字，多半是密碼或金鑰：通知裡不顯示內容。"""
    t = (s or "").strip()
    if not 8 <= len(t) <= 200 or any(ch.isspace() or ord(ch) > 127 for ch in t) or t.lower().startswith(("http://", "https://")):
        return False
    kinds = sum(bool(re.search(p, t)) for p in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"))
    return kinds >= 3


def preview_text(s: str, width: int = 32) -> str:
    """通知用的內容預覽：第一段文字、連續空白併成一格，最多約 16 個中文字寬，後面還有就加「…」。"""
    if looks_secret(s):
        return f"{len(s.strip())} 字，看起來像密碼，不顯示內容"
    lines = [ln for ln in (s or "").splitlines() if ln.strip()]
    if not lines:
        return "空白"
    one, out, w = " ".join(lines[0].split()), "", 0
    for ch in one:
        cw = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if w + cw > width:
            return f"「{out.rstrip()}…」"
        out, w = out + ch, w + cw
    return f"「{out}…」" if len(lines) > 1 else f"「{out}」"


def clip_preview(clip) -> str:
    if clip.image:
        return f"圖片 {clip.image['w']}×{clip.image['h']}"
    return preview_text(clip.text)


def say(*lines) -> str:
    """把幾行組成一則通知，空的那行略過。"""
    return "\n".join(ln for ln in lines if ln)


def _then(a: str, b: str) -> str:
    return f"{a}，{b}" if b else a


class State:
    def __init__(self, cfg: dict, key_path: Path, on_clip, on_pull=None, on_peek=None,
                 pc_snapshot=None, pc_restore=None, notify=None):
        self.cfg = cfg
        self.key_path = key_path
        self.on_clip = on_clip
        self.on_pull = on_pull
        self.on_peek = on_peek            # 看電腦剪貼簿是什麼（不讀內容出去）：{"kind", "fp", "summary"}
        self.pc_snapshot = pc_snapshot    # 存下電腦剪貼簿每一種格式，猜錯時換回去
        self.pc_restore = pc_restore
        self.notify = notify or (lambda msg, title=None: None)   # 電腦這邊的通知：(內文, 標題)
        self.album_pull = False           # 手機正在拿的這一次，圖片是不是存進相簿（電腦通知用）
        self.album_on = False             # 這一次一鍵同步，電腦的圖片要不要存進手機相簿（捷徑才會，網頁版不會）
        self.mute_pull_until = 0.0        # 改方向時手機接著拿的那一次，電腦不另外跳「電腦 → 手機」
        self.now = time.time
        self.pc_changed_at = 0.0          # 電腦剪貼簿上次被別的程式改動的時間（app 監看）
        # 自動判斷用的記憶，只存指紋（雜湊），不存內容；last 裡的 phone_clip／pc_before 只留到下一次按
        self.sync = {"phone_fp": None, "sent_fp": None, "given_fp": None, "last": None}
        self.last_auto = None             # {"at", "dir", "summary", "reason"}
        self.on_changed = lambda: None    # 系統匣選單重畫
        self.lock = threading.Lock()
        self.clip_lock = threading.RLock()
        self.first_run = not key_path.exists()
        self.key = self._load_or_create_key()
        self.admin_token = secrets.token_urlsafe(18)
        self.pair_token = None
        self.pair_expires = 0.0
        self.pair_opened_at = None
        self.pair_synced = False
        self.last_auth_error = None
        self.last_clip = None    # {"at": epoch, "chars": n, "kind": "text"|"image", "summary": "…"}
        self.last_pull = None    # 手機上次拿電腦剪貼簿：{"at": epoch, "summary": "…"}
        self.count = 0           # 這次啟動收到的總次數
        self.shortcut_count = 0  # 不含手機設定頁的「測試」按鈕
        self.setup_test_ok = False
        self.fails = {}          # ip -> [epoch, ...]
        self.blocked = {}        # ip -> until
        self.tunnel_status = lambda: {"state": "unknown", "connections": 0}
        self.get_public_base = None
        self.get_mode_info = lambda: {
            "mode": self.cfg.get("connection_mode") or "custom",
            "lan_candidates": [],
            "lan_host": self.cfg.get("lan_host", ""),
            "autostart": False,
            "custom_setup": {"running": False, "step": "", "error": "", "auth_url": ""},
            "has_cloudflared": True,
        }
        self.on_set_mode = None
        self.on_set_autostart = None
        self.on_setup_custom = None
        self.on_toggle_setting = None

    # ---------- 金鑰 ----------
    def _load_or_create_key(self) -> str:
        if self.key_path.exists():
            k = self.key_path.read_text(encoding="ascii").strip()
            if len(k) >= 32:
                return k
        k = _new_key()
        self.key_path.write_text(k, encoding="ascii")
        return k

    def rotate_key(self) -> None:
        with self.lock:
            k = _new_key()
            self.key_path.write_text(k, encoding="ascii")
            self.key = k
            self.pair_token = None
            self.pair_expires = 0.0
            self.pair_opened_at = None
            self.pair_synced = False
            self.last_auth_error = None
        log.info("金鑰已更換，舊的捷徑會失效")

    def check_key(self, supplied) -> bool:
        if not supplied:
            return False
        with self.lock:
            key = self.key
        return hmac.compare_digest(supplied.strip().encode("utf-8", "ignore"), key.encode("ascii"))

    # ---------- 配對（手機設定頁） ----------
    def new_pair(self) -> str:
        with self.lock:
            self.pair_token = secrets.token_urlsafe(16)
            self.pair_expires = time.time() + PAIR_TTL
            self.pair_opened_at = None
            self.pair_synced = False
            self.last_auth_error = None
            self.setup_test_ok = False
            return self.pair_token

    def open_pair(self, token: str) -> bool:
        with self.lock:
            ok = bool(self.pair_token) and time.time() < self.pair_expires and \
                hmac.compare_digest(token.encode("utf-8", "ignore"), self.pair_token.encode("ascii"))
            if ok and self.pair_opened_at is None:
                self.pair_opened_at = time.time()
            return ok

    def public_url(self, path: str = "") -> str:
        if self.get_public_base:
            base = (self.get_public_base() or "").rstrip("/")
            return f"{base}{path}" if base else ""
        h = (self.cfg.get("hostname") or "").strip()
        return f"https://{h}{path}" if h else ""

    # ---------- 失敗次數限制 ----------
    def is_blocked(self, ip: str) -> bool:
        with self.lock:
            return self.blocked.get(ip, 0) > time.time()

    def record_fail(self, ip: str, auth_reason: str = "") -> None:
        now = time.time()
        with self.lock:
            if len(self.fails) > 2000:  # 防止被灌爆
                self.fails = {k: v for k, v in self.fails.items() if v and now - v[-1] < FAIL_WINDOW}
                self.blocked = {k: v for k, v in self.blocked.items() if v > now}
            lst = [t for t in self.fails.get(ip, []) if now - t < FAIL_WINDOW]
            lst.append(now)
            if len(lst) >= FAIL_LIMIT:
                self.blocked[ip] = now + BLOCK_SECONDS
                lst = []
                log.warning("來源 %s 錯太多次，先擋 15 分鐘", ip)
            self.fails[ip] = lst
            if auth_reason:
                self.pair_synced = False
                self.last_auth_error = {"at": now, "reason": auth_reason}

    def mark_pair_synced(self) -> None:
        with self.lock:
            self.pair_synced = True
            self.last_auth_error = None

    # ---------- 收到剪貼簿 ----------
    def deliver(self, clip, from_setup_test: bool = False) -> None:
        if isinstance(clip, str):
            clip = Clip(text=clip)
        with self.clip_lock:
            self.on_clip(clip)
        with self.lock:
            self.last_clip = {"at": time.time(), "chars": len(clip.text), "kind": clip.kind,
                              "summary": clip.summary()}
            self.count += 1
            if from_setup_test:
                self.setup_test_ok = True
            else:
                self.shortcut_count += 1
                self.pair_synced = True
                self.last_auth_error = None

    # ---------- 手機拿電腦剪貼簿 ----------
    def pull(self, web: bool = False):
        """回傳 ("text", 字串) / ("image", (bytes, MIME, 寬, 高)) / ("empty"|"refused", 說明)。
        web：網頁版來拿的，圖片放進剪貼簿，不算存進相簿。"""
        with self.clip_lock:
            self.album_pull = bool(self.cfg.get("image_to_album")) and not web
            kind, payload = self.on_pull()
            if kind in ("text", "image"):
                fp = text_fp(payload) if kind == "text" else images.fingerprint_bytes(payload[0])
                self.sync["given_fp"] = fp
                # 內容進了手機剪貼簿（文字，或沒開存相簿時的圖片）：更新手機目前記憶，之後重複製舊內容才算新的
                if kind == "text" or not self.album_pull:
                    self.sync["phone_fp"] = fp
        if kind in ("text", "image"):
            summary = f"{len(payload)} 字" if kind == "text" else f"{payload[2]}×{payload[3]} 圖片"
            with self.lock:
                self.last_pull = {"at": time.time(), "summary": summary}
        return kind, payload

    def expire_undo(self) -> None:
        """反悔時間過了，就丟掉暫存的電腦剪貼簿與手機內容（只留指紋）。"""
        with self.clip_lock:
            last = self.sync["last"]
            if last and self.now() - last["at"] > float(self.cfg.get("auto_flip_seconds", 60)):
                self.sync["last"] = None

    def note_manual_send(self, clip) -> None:
        """手動 POST /clip（只送）送來的也記下來，自動判斷才不會把它當成新的。"""
        with self.clip_lock:
            fp = clip_fp(clip)
            self.sync.update(phone_fp=fp, sent_fp=fp, given_fp=None, last=None)

    # ---------- 自動判斷方向（一鍵同步） ----------
    def auto_sync(self, body: bytes, ctype: str, meta: str = "", web: bool = False):
        """回傳 (HTTP 狀態碼, 給手機看的一句話)。要捷徑接著把電腦剪貼簿放進手機時，句子裡一定有 AUTO_MARK。"""
        try:
            clip = extract(body, ctype) if body and body.strip() else None
        except Unsupported as e:
            with self.clip_lock:
                self.sync["last"] = None      # 沒有動作的這一次之後，再按不會去反轉更早的那一次
            log.info("自動判斷：沒有傳，手機的內容不支援%s", meta)
            return 415, say(NOTHING, str(e))
        if clip is not None and clip.kind == "text" and not clip.text.strip():
            clip = None
        with self.clip_lock:
            self.album_on = bool(self.cfg.get("image_to_album")) and not web   # 網頁版不能存進相簿
            return self._auto(clip, meta)

    def _auto(self, clip, meta):
        cfg, s, now = self.cfg, self.sync, self.now()
        flip_s = float(cfg.get("auto_flip_seconds", 60))
        fresh_s = float(cfg.get("auto_fresh_seconds", 25))
        hint = f"傳反了就 {_secs(flip_s)}內再按一次"
        pull_ok = bool(cfg.get("pull_enabled", True))
        fp_phone = clip_fp(clip)
        pc = self.on_peek() if self.on_peek else {"kind": "empty"}
        fp_pc = pc.get("fp")
        giveable = pull_ok and pc["kind"] in ("text", "image")
        same = bool(fp_phone and fp_pc and same_fp(fp_phone, fp_pc, loose=True))
        # 電腦這張圖已經給過手機、存進了相簿：手機剪貼簿不會變成這張圖，所以要另外認得，免得每按一次就多存一張
        album_given = (not same and pc["kind"] == "image" and self.album_on
                       and same_fp(fp_pc, s["given_fp"], loose=True))
        last = s["last"]

        mode = cfg.get("auto_mode", "auto")
        if mode in ("send", "pull"):               # 電腦端選單固定了方向：不猜，也不反轉
            s["last"] = None
            if same:
                s["phone_fp"] = fp_phone
                return self._done("same", None, "兩邊一樣", meta, 200, say(NOTHING, "手機和電腦的剪貼簿一樣"))
            if mode == "pull" and album_given:
                s["phone_fp"] = fp_phone
                return self._done("same", None, "圖片已經在手機相簿", meta, 200, say(NOTHING, ALBUM_ALREADY, FIXED_NOTE))
            if mode == "send" and fp_phone is None:
                return self._done("none", None, "手機剪貼簿是空的", meta, 200,
                                  say(NOTHING, "手機剪貼簿是空的", FIXED_NOTE))
            if mode == "pull" and not giveable:
                return self._done("none", None, "電腦沒有可以給手機的", meta, 200,
                                  say(NOTHING, _pc_reason(pc, pull_ok), FIXED_NOTE))
            go = self._go_send if mode == "send" else self._go_pull
            r = go(clip, fp_phone, pc, now, f"固定 {AUTO_NAMES[mode]}", "", meta, FIXED_NOTE)
            s["last"] = None
            return r

        if album_given:
            # 1 分鐘內再按、手機剪貼簿沒變：剛剛那次猜錯，改成把手機的送到電腦（相簿裡的圖留著）
            if (last and last["dir"] == "pull" and last.get("album") and now - last["at"] <= flip_s
                    and _same_or_empty(fp_phone, clip_fp(last.get("phone_clip")))):
                return self._flip_album(clip, fp_phone, pc, now, meta)
            phone_new = fp_phone is not None and not same_fp(fp_phone, s["phone_fp"]) \
                and not same_fp(fp_phone, s["given_fp"], loose=True)
            if not phone_new:
                s.update(phone_fp=fp_phone, last=None)
                return self._done("same", None, "圖片已經在手機相簿", meta, 200, say(NOTHING, ALBUM_ALREADY))
        if same:
            if last and now - last["at"] <= flip_s and same_fp(fp_phone, last["result_fp"], loose=True):
                return self._flip(clip, fp_phone, pc, pull_ok, now, hint, meta)
            s.update(phone_fp=fp_phone, last=None)
            return self._done("same", None, "兩邊一樣", meta, 200, say(NOTHING, "手機和電腦的剪貼簿一樣"))
        if fp_phone is None:
            if not giveable:
                s["last"] = None
                return self._done("none", None, "兩邊都沒有可以傳的", meta, 200,
                                  say(NOTHING, "手機剪貼簿是空的，" + _pc_reason(pc, pull_ok)))
            return self._go_pull(clip, fp_phone, pc, now, "手機剪貼簿是空的", "", meta)
        if not giveable:
            return self._go_send(clip, fp_phone, pc, now, "電腦沒有可以給手機的", hint, meta)

        phone_new = not same_fp(fp_phone, s["phone_fp"]) and not same_fp(fp_phone, s["given_fp"], loose=True)
        pc_new = not same_fp(fp_pc, s["sent_fp"], loose=True) and not same_fp(fp_pc, s["given_fp"], loose=True)
        if phone_new and not pc_new:
            return self._go_send(clip, fp_phone, pc, now, "手機有新複製的", hint, meta)
        if pc_new and not phone_new:
            return self._go_pull(clip, fp_phone, pc, now, "電腦有新複製的", hint, meta)
        if phone_new and pc_new:
            if now - self.pc_changed_at <= fresh_s:
                return self._go_pull(clip, fp_phone, pc, now, "兩邊都有新複製的，電腦那份是剛剛複製的", hint, meta)
            return self._go_send(clip, fp_phone, pc, now, "兩邊都有新複製的，電腦那份不是剛剛複製的", hint, meta)
        return self._go_pull(clip, fp_phone, pc, now, "兩邊都沒有新的", hint, meta)

    def _snapshot_pc(self, pc):
        if pc["kind"] == "refused" or not self.pc_snapshot:      # 密碼不暫存
            return None
        try:
            return self.pc_snapshot()
        except Exception:
            log.exception("暫存電腦剪貼簿失敗")
            return None

    def _go_send(self, clip, fp_phone, pc, now, reason, hint, meta, note=None):
        snap = self._snapshot_pc(pc)
        self.deliver(clip)
        self.sync.update(phone_fp=fp_phone, sent_fp=fp_phone, given_fp=None,
                         last={"at": now, "dir": "send", "phone_clip": clip, "pc_before": snap,
                               "pc_before_kind": pc["kind"], "result_fp": fp_phone})
        page = "這張圖片帶連結，送到的是網址。要傳圖片，先存到「照片」再拷貝" if clip.page is not None else None
        why = f"（{reason}）" if reason.startswith("兩邊") else None
        return self._done("send", clip.summary(), reason, meta, 200,
                          say(PHONE_TO_PC, clip_preview(clip), _then("放進電腦剪貼簿", hint), page, why, note))

    def _to_phone(self, pc_kind):
        """電腦給手機的這一次放到哪：(第一行, 放到哪, 是不是相簿)。兩種「放到哪」裡都有 AUTO_MARK。"""
        if pc_kind == "image" and self.album_on:
            return PC_TO_ALBUM, "放進手機相簿", True
        return PC_TO_PHONE, "放進手機剪貼簿", False

    def _go_pull(self, clip, fp_phone, pc, now, reason, hint, meta, note=None):
        head, place, album = self._to_phone(pc["kind"])
        if album and same_fp(pc.get("fp"), self.sync["sent_fp"], loose=True):
            # 電腦剪貼簿裡是手機剛送來的圖：送回去只會在手機相簿多存一張自己的圖
            self.sync.update(phone_fp=fp_phone, last=None)
            return self._done("none", None, "電腦剪貼簿是手機送來的圖", meta, 200, say(NOTHING, FROM_PHONE, note))
        self.sync.update(phone_fp=fp_phone,
                         last={"at": now, "dir": "pull", "phone_clip": clip, "pc_before": None,
                               "pc_before_kind": pc["kind"], "result_fp": pc.get("fp"), "album": album})
        why = f"（{reason}）" if reason.startswith("兩邊") else None
        # 「放進手機剪貼簿／相簿」裡有 AUTO_MARK，捷徑看到才會接著拿電腦剪貼簿
        return self._done("pull-album" if album else "pull", pc["summary"], reason, meta, 200,
                          say(head, pc.get("preview") or pc["summary"], _then(place, hint), why, note))

    def _flip(self, clip, fp_phone, pc, pull_ok, now, hint, meta):
        """上一次猜錯了：1 分鐘內再按、兩邊又一樣時，把上一次反過來。"""
        s = self.sync
        last = s["last"]
        reason = "1 分鐘內又按了一次"
        if last["dir"] == "send":
            snap = last.get("pc_before")
            if snap is None:
                s["last"] = None
                why = "是密碼，為了安全沒有暫存" if last.get("pc_before_kind") == "refused" else "太大或讀不到，沒有暫存"
                return self._done("flip-fail", None, "沒辦法改方向", meta, 200,
                                  say("沒辦法改方向", f"電腦原本的剪貼簿{why}"))
            self.pc_restore(snap)
            pc2 = self.on_peek()
            s["phone_fp"] = fp_phone
            if pull_ok and pc2["kind"] in ("text", "image"):
                head, place, album = self._to_phone(pc2["kind"])
                self.mute_pull_until = self.now() + 20
                self.notify(f"手機那次傳反了，電腦剪貼簿換回原本的內容，也{place}", f"已改方向：{head}")
                s["last"] = {"at": now, "dir": "pull", "phone_clip": clip, "pc_before": None,
                             "pc_before_kind": pc2["kind"], "result_fp": pc2.get("fp"), "album": album}
                return self._done("flip-pull-album" if album else "flip-pull", pc2["summary"], reason, meta, 200,
                                  say(f"{head}（已改方向）", pc2.get("preview") or pc2["summary"],
                                      f"電腦剪貼簿換回原本的，也{place}", hint))
            self.notify("手機那次傳反了，電腦剪貼簿換回原本的內容", "電腦剪貼簿已換回")
            s["last"] = None
            return self._done("flip-pull", None, reason, meta, 200,
                              say("電腦剪貼簿已換回原本的", _pc_reason(pc2, pull_ok) + "，手機的不變"))
        # 上一次是電腦 → 手機：改成把手機原本的送到電腦，也放回手機
        p0 = last.get("phone_clip")
        if p0 is None:
            s["last"] = None
            return self._done("flip-fail", None, "沒辦法改方向", meta, 200,
                              say("沒辦法改方向", "剛剛手機剪貼簿是空的，沒有東西可以送"))
        snap = self._snapshot_pc(pc)
        self.deliver(p0)                          # 電腦會跳「手機 → 電腦」
        fp0 = clip_fp(p0)
        s.update(phone_fp=fp_phone, sent_fp=fp0, given_fp=None,
                 last={"at": now, "dir": "send", "phone_clip": p0, "pc_before": snap,
                       "pc_before_kind": pc["kind"], "result_fp": fp0})
        if p0.kind == "image" and self.album_on:
            # 手機原本的圖不叫手機拿回去：新捷徑拿到圖片會存進相簿，等於多存一張手機自己的圖
            return self._done("flip-send", p0.summary(), reason, meta, 200,
                              say(f"{PHONE_TO_PC}（已改方向）", clip_preview(p0), _then("放進電腦剪貼簿", hint),
                                  "手機剪貼簿維持電腦剛給的內容，那張圖不會送回手機"))
        self.mute_pull_until = self.now() + 20     # 手機接著拿回去的那一次不另外跳通知
        return self._done("flip-send", p0.summary(), reason, meta, 200,
                          say(f"{PHONE_TO_PC}（已改方向）", clip_preview(p0), "放進電腦剪貼簿，也重新放進手機", hint))

    def _flip_album(self, clip, fp_phone, pc, now, meta):
        """上一次是電腦的圖片存進手機相簿、手機剪貼簿沒變：改成把手機剪貼簿送到電腦，不用再放回手機。"""
        s = self.sync
        p0 = s["last"].get("phone_clip")
        if p0 is None:
            s["last"] = None
            return self._done("flip-fail", None, "沒辦法改方向", meta, 200,
                              say("沒辦法改方向", "剛剛手機剪貼簿是空的，沒有東西可以送", ALBUM_KEEP))
        snap = self._snapshot_pc(pc)
        self.deliver(p0)                          # 電腦會跳「手機 → 電腦」
        fp0 = clip_fp(p0)
        s.update(phone_fp=fp_phone, sent_fp=fp0, given_fp=None,
                 last={"at": now, "dir": "send", "phone_clip": p0, "pc_before": snap,
                       "pc_before_kind": pc["kind"], "result_fp": fp0})
        # 沒有 AUTO_MARK：手機剪貼簿本來就是這份，不用再拿
        return self._done("flip-send", p0.summary(), "1 分鐘內又按了一次", meta, 200,
                          say(f"{PHONE_TO_PC}（已改方向）", clip_preview(p0), "放進電腦剪貼簿，手機的不變", ALBUM_KEEP))

    def _done(self, direction, summary, reason, meta, code, text):
        with self.lock:
            self.last_auto = {"at": self.now(), "dir": direction, "summary": summary, "reason": reason}
        log.info("自動判斷：%s%s（%s）%s", AUTO_NAMES.get(direction, direction), f"，{summary}" if summary else "",
                 reason, meta)
        try:
            self.on_changed()
        except Exception:
            pass
        return code, text

    def status(self) -> dict:
        with self.lock:
            now = time.time()
            pair_left = max(0, int(self.pair_expires - now)) if self.pair_token else 0
            mode_info = self.get_mode_info() if self.get_mode_info else {}
            return {
                "tunnel": self.tunnel_status(),
                "hostname": self.cfg.get("hostname", ""),
                "public_base": self.public_url(),
                "connection_mode": mode_info.get("mode", self.cfg.get("connection_mode") or "custom"),
                "lan_candidates": mode_info.get("lan_candidates", []),
                "lan_host": mode_info.get("lan_host", ""),
                "autostart": bool(mode_info.get("autostart", False)),
                "custom_setup": mode_info.get("custom_setup", {"running": False, "step": "", "error": "", "auth_url": ""}),
                "has_cloudflared": bool(mode_info.get("has_cloudflared", True)),
                "notify": bool(self.cfg.get("notify", True)),
                "image_to_album": bool(self.cfg.get("image_to_album", True)),
                "last_clip": self.last_clip,
                "last_pull": self.last_pull,
                "last_auto": self.last_auto,
                "auto_mode": self.cfg.get("auto_mode", "auto"),
                "pull_enabled": bool(self.cfg.get("pull_enabled", True)),
                "count": self.count,
                "shortcut_count": self.shortcut_count,
                "setup_test_ok": self.setup_test_ok,
                "pair_seconds_left": pair_left,
                "pair_opened": self.pair_opened_at is not None,
                "pair_synced": self.pair_synced,
                "last_auth_error": self.last_auth_error,
                "now": now,
            }


# ---------- 解析手機送來的內容 ----------
PLAIN = "純文字"
IMAGE = "圖片"
LINK = "連結"
_ONLY_URL = re.compile(r"\s*https?://\S+\s*")


class Clip:
    """要放進 Windows 剪貼簿的東西：文字（可以帶 RTF／HTML 格式），或一張圖片。
    page 不是 None 時，代表收到的是捷徑把「連結」下載回來的整個網頁，text 是那個網址。"""

    def __init__(self, text: str = "", fmt: str = PLAIN, rtf: bytes = None, html: str = None, image: dict = None,
                 page: dict = None):
        self.text = text
        self.fmt = IMAGE if image else fmt
        self.rtf = rtf
        self.html = html
        self.image = image
        self.page = page
        self.parts = None        # 表單送來好幾份時，每份的名稱、型別、大小（寫紀錄用，不含內容）

    @property
    def kind(self) -> str:
        return "image" if self.image else "text"

    @property
    def styled(self) -> bool:
        return bool(self.rtf or self.html)

    def summary(self) -> str:
        if self.image:
            return f"{self.image['w']}×{self.image['h']} 圖片"
        if self.page is not None:
            return "1 個網址"
        return f"{len(self.text)} 字"

    def formats(self) -> list:
        """給 clipboard_win.set_formats：格式最完整的放前面，貼上的程式自己挑看得懂的。"""
        import clipboard_win as cw
        if self.image:
            items = [(cw.CF_DIB, self.image["dib"])]
            if self.image.get("png"):
                items.append(("PNG", self.image["png"]))
            if self.image.get("jfif"):
                items.append(("JFIF", self.image["jfif"]))
            return items
        items = [(cw.CF_UNICODETEXT, cw.text_bytes(self.text))]
        if self.html:
            items.append(("HTML Format", richtext.cf_html(self.html) + b"\x00"))
        if self.rtf:
            items.append(("Rich Text Format", self.rtf + b"\x00"))
        return items


def _split_ctype(ctype: str):
    parts = [p.strip() for p in (ctype or "").split(";")]
    mime = parts[0].lower()
    charset = None
    for p in parts[1:]:
        if p.lower().startswith("charset="):
            charset = p.split("=", 1)[1].strip().strip('"') or None
    return mime, charset


def _decode_text(b: bytes, charset: str = None) -> str:
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        return b.decode("utf-16")
    if charset and charset.lower().replace("_", "-") not in ("utf-8", "utf8"):
        try:
            return b.decode(charset)
        except (LookupError, UnicodeDecodeError):
            pass
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unsupported("收到的內容看不懂：目前支援文字和圖片")


def _rtf_clip(data, label: str = "RTF") -> Clip:
    if isinstance(data, str):
        raw = data.encode("latin-1") if all(ord(c) < 256 for c in data) else None
        src = data
    else:
        raw = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
        src = raw
    text, html = richtext.rtf_convert(src)
    return Clip(text=text, fmt=label, rtf=raw, html=html or None)


def _html_clip(s: str, label: str = "HTML") -> Clip:
    return Clip(text=richtext.html_to_text(s), fmt=label, html=richtext.html_fragment(s) or None)


def _page_clip(page: dict) -> Clip:
    """整個網頁不轉成文字（會是一整頁選單和頁尾），改放網址。"""
    if not page["url"]:
        raise Unsupported("收到的是一整個網頁，看不出網址，沒有放進電腦剪貼簿。"
                          "手機剪貼簿裡可能是連結；如果複製的是網頁上的圖片，捷徑送來的是連結的網頁，不是圖片")
    return Clip(text=page["url"], fmt=LINK, page=page)


def _inner_clip(kind: str, s: str, label: str) -> Clip:
    if kind == "rtf":
        return _rtf_clip(s, label)
    if kind == "html":
        return _html_clip(s, label)
    return Clip(text=s)


def _from_bytes(b: bytes, mime: str, charset: str = None) -> Clip:
    kind = images.sniff(b)
    if mime.startswith(("video/", "audio/")) or kind == "video":
        raise Unsupported("目前支援文字和圖片，影片和聲音還不行")
    if kind or mime.startswith("image/"):
        try:
            return Clip(image=images.decode_for_clipboard(b))
        except images.ImageError as e:
            raise Unsupported(str(e))
    if richtext.looks_like_rtf(b):
        return _rtf_clip(b)
    if b.startswith(b"bplist00") or mime == "application/x-webarchive":
        return _inner_clip(*richtext.webarchive_inner(b), label="網頁封存")
    if b.startswith(b"PK\x03\x04"):
        return _inner_clip(*richtext.rtfd_inner(b), label="RTFD")
    s = _decode_text(b, charset)
    # 明說是 text/plain 的就不動（可能是使用者刻意複製的 HTML 原始碼）
    if mime in ("text/html", "application/xhtml+xml") or (mime != "text/plain" and richtext.looks_like_html(s)):
        page = richtext.downloaded_page(s)
        if page is not None:
            return _page_clip(page)
        return _html_clip(s)
    return Clip(text=s)


def _rank(c: Clip) -> int:
    """同一次送來好幾份時挑哪一份：真正的文字 > 圖片 > 只有網址的文字 > 下載回來的網頁。"""
    if c.page is not None:
        return 1
    if c.kind == "image":
        return 3
    if not c.text.strip():
        return 0
    if _ONLY_URL.fullmatch(c.text):
        return 2
    return 5 if c.styled else 4


def choose(clips: list) -> Clip:
    """表單一次帶好幾份剪貼簿內容時（例如連結＋圖片），挑最像使用者要的那份。"""
    best = max(clips, key=_rank, default=None)
    return best if best is not None else Clip()


def _from_str(s: str) -> Clip:
    if s.lstrip().startswith("{\\rtf"):
        return _rtf_clip(s)
    return Clip(text=s)


def extract(body: bytes, ctype: str) -> Clip:
    mime, charset = _split_ctype(ctype)
    try:
        if mime == "application/json":
            try:
                obj = json.loads(body.decode("utf-8-sig") or "null")
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise Unsupported("JSON 格式不對")
            if isinstance(obj, dict):
                v = obj.get("text")
                if not isinstance(v, str):
                    v = next((x for x in obj.values() if isinstance(x, str)), "")
                obj = v
            return _from_str(obj) if isinstance(obj, str) else Clip()
        if mime == "application/x-www-form-urlencoded":
            # 標錯類型的 RTF／封存檔／壓縮檔／圖片不能當表單拆
            if richtext.looks_like_rtf(body) or body.startswith((b"bplist00", b"PK\x03\x04")) or images.sniff(body):
                return _from_bytes(body, "", charset)
            q = urllib.parse.parse_qs(_decode_text(body, charset), keep_blank_values=True)
            vals = q.get("text") or next(iter(q.values()), [""])
            return _from_str(vals[0])
        if mime == "multipart/form-data":
            head = b"Content-Type: " + ctype.encode("latin-1", "ignore") + b"\r\n\r\n"
            msg = BytesParser(policy=email_policy).parsebytes(head + body)
            clips, notes, first_err = [], [], None
            for part in msg.iter_parts():
                data = part.get_payload(decode=True) or b""
                name = part.get_param("name", header="content-disposition") or "?"
                if not data:
                    notes.append(f"{name}=空")
                    continue
                try:
                    c = _from_bytes(data, part.get_content_type(), part.get_content_charset())
                except (Unsupported, richtext.RichTextError) as e:
                    first_err = first_err or e
                    notes.append(f"{name}={part.get_content_type()} {len(data)}B 看不懂")
                    continue
                clips.append(c)
                notes.append(f"{name}={part.get_content_type()} {len(data)}B→{'網頁' if c.page else c.fmt}")
            if not clips and first_err:
                raise first_err if isinstance(first_err, Unsupported) else Unsupported(f"有格式的內容看不懂：{first_err}")
            best = choose(clips)
            best.parts = notes
            return best
        return _from_bytes(body, mime, charset)
    except richtext.RichTextError as e:
        raise Unsupported(f"有格式的內容看不懂：{e}")


def extract_text(body: bytes, ctype: str):
    """舊介面：只要純文字和格式名稱。"""
    c = extract(body, ctype)
    return c.text, c.fmt


# ---------- 共用的回應工具 ----------
class _Base(BaseHTTPRequestHandler):
    server_version = "clip-bridge"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    state: State = None  # 由 make_servers 設定

    def log_message(self, fmt, *args):  # 不把網址寫進紀錄
        pass

    def _send(self, code: int, body: bytes, ctype: str, extra: dict = None):
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Connection", "close")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_text(self, code: int, text: str):
        self._send(code, text.encode("utf-8"), "text/plain; charset=utf-8")

    def send_json(self, code: int, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def send_html(self, code: int, html: str, csp: str = None):
        csp = csp or ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                      "img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self._send(code, html.encode("utf-8"), "text/html; charset=utf-8",
                   {"Content-Security-Policy": csp, "X-Robots-Tag": "noindex, nofollow"})

    def read_body(self, limit: int) -> bytes:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            chunks, total = [], 0
            while True:
                line = self.rfile.readline(65537)
                if not line:
                    break
                size = int(line.split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline(65537) not in (b"\r\n", b"\n", b""):
                        pass
                    break
                total += size
                if total > limit:
                    raise TooLarge()
                chunks.append(self.rfile.read(size))
                self.rfile.readline()
            return b"".join(chunks)
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise TooLarge()
        return self.rfile.read(n) if n > 0 else b""


# 手機網頁版：金鑰存在手機瀏覽器（localStorage），頁面本身是固定內容
APP_CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
           "img-src 'self' blob: data:; connect-src 'self'; manifest-src 'self'; "
           "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
APP_ICONS = {"/icon-192.png": 192, "/icon-512.png": 512, "/apple-touch-icon.png": 180}
_icon_cache = {}


def _app_icon(size: int) -> bytes:
    if size not in _icon_cache:
        _icon_cache[size] = appicon.png_bytes(size)
    return _icon_cache[size]


class PublicHandler(_Base):
    def _ip(self) -> str:
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1"):
            return self.headers.get("CF-Connecting-IP") or peer
        return peer

    def _supplied_key(self):
        k = self.headers.get("key") or self.headers.get("X-Clip-Key")
        if k:
            return k
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:]
        return None

    def _authorized(self) -> bool:
        """金鑰檢查（含錯太多次封鎖）。不通過時已經回應，呼叫端直接 return。"""
        ip = self._ip()
        if self.state.is_blocked(ip):
            self.state.record_fail(ip, "金鑰連續錯誤已暫時封鎖")
            self.send_text(429, "嘗試太多次，請 15 分鐘後再試")
            return False
        if not self.state.check_key(self._supplied_key()):
            self.state.record_fail(ip, "金鑰不對")
            log.warning("金鑰不對（來源 %s）", ip)
            self.send_text(401, "金鑰不對：請在電腦右下角圖示開「手機設定」重新掃一次")
            return False
        return True

    def _pull(self):
        if not self._authorized():
            return
        if not self.state.cfg.get("pull_enabled", True):
            return self.send_text(403, f"電腦端關掉了「允許 {PC_TO_PHONE}」，要用請在電腦右下角圖示的選單打開")
        if self.state.on_pull is None:
            return self.send_text(503, "電腦端還沒準備好，請再試一次")
        from_test = self.headers.get("X-Clip-Source") == "setup-test"
        try:
            kind, payload = self.state.pull(web=self.headers.get("X-Clip-Client") == "web")
        except Exception:
            log.exception("讀電腦剪貼簿失敗")
            return self.send_text(500, "電腦端讀剪貼簿失敗，請再試一次")
        if kind in ("text", "image"):
            if from_test:
                with self.state.lock:
                    self.state.setup_test_ok = True
            else:
                self.state.mark_pair_synced()
        if kind == "text":
            log.info("%s：%d 字", PC_TO_PHONE, len(payload))
            return self._send(200, payload.encode("utf-8"), "text/plain; charset=utf-8", {"X-Clip-Kind": "text"})
        if kind == "image":
            data, mime, w, h = payload
            log.info("%s：%d×%d 圖片（%s，%d KB）", PC_TO_PHONE, w, h, mime, len(data) // 1024)
            ext = "jpg" if mime == "image/jpeg" else "png"
            # 捷徑用「URL 內容的名稱 包含 album」決定存相簿；iPhone 連文字都能轉成「影像」，不能只看類型
            name = "album" if self.state.album_pull else "clipboard"
            return self._send(200, data, mime, {"X-Clip-Kind": "image",
                                                "Content-Disposition": f'inline; filename="{name}.{ext}"'})
        log.info("%s：沒有東西可給（%s）", PC_TO_PHONE, payload)
        return self.send_text(404 if kind == "empty" else 403, payload)

    def do_HEAD(self):
        if urllib.parse.urlsplit(self.path).path.rstrip("/") in ("/clip", "/sync"):
            return self.send_text(405, "method not allowed")  # HEAD 不能觸發讀剪貼簿
        return self.do_GET()

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/health":
            return self.send_text(200, "ok")
        if path.rstrip("/") == "/app":
            return self.send_html(200, pages.web_app(), APP_CSP)
        if path == "/app.webmanifest":
            return self._send(200, pages.web_manifest().encode("utf-8"), "application/manifest+json; charset=utf-8")
        if path in APP_ICONS:
            return self._send(200, _app_icon(APP_ICONS[path]), "image/png", {"Cache-Control": "max-age=86400"})
        if path.rstrip("/") == "/sync":
            return self.send_text(405, "這個網址要用 POST，把手機剪貼簿當「檔案」送過來")
        if path.rstrip("/") == "/clip":
            return self._pull()
        if path.startswith("/setup/"):
            ip = self._ip()
            if self.state.is_blocked(ip):
                return self.send_text(429, "嘗試太多次，請 15 分鐘後再試")
            token = path[len("/setup/"):].strip("/")
            if token and self.state.open_pair(token):
                log.info("手機打開了設定頁")
                with self.state.lock:
                    key = self.state.key
                return self.send_html(200, pages.phone_setup(self.state.public_url(), key))
            self.state.record_fail(ip)
            return self.send_html(410, pages.phone_expired())
        return self.send_text(404, "not found")

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        if path not in ("/clip", "/sync"):
            return self.send_text(404, "not found")
        if not self._authorized():
            return
        limit = int(self.state.cfg.get("max_bytes", 50_000_000))
        try:
            body = self.read_body(limit)
        except TooLarge:
            return self.send_text(413, f"內容太大，一次最多 {limit // 1_000_000} MB")
        except ValueError:
            return self.send_text(400, "送來的資料格式不對")
        ctype = self.headers.get("Content-Type", "")
        if path == "/sync":
            meta = f"（手機送來 {len(body)} bytes，Content-Type: {(ctype or '無').split(';')[0]}）"
            try:
                code, text = self.state.auto_sync(body, ctype, meta,
                                                  web=self.headers.get("X-Clip-Client") == "web")
            except Exception:
                log.exception("自動判斷時出錯%s", meta)
                return self.send_text(500, say(NOTHING, "電腦端出錯了，已記錄下來"))
            if code == 200:
                self.state.mark_pair_synced()
            return self.send_text(code, text)
        try:
            clip = extract(body, ctype)
        except Unsupported as e:
            log.info("收到不支援的內容（Content-Type: %s，%d bytes）：%s", ctype or "無", len(body), e)
            return self.send_text(415, str(e))
        except Exception:
            log.exception("轉換格式時出錯（Content-Type: %s，%d bytes）", ctype or "無", len(body))
            return self.send_text(422, "這段內容轉換失敗，已記錄下來；可以先改成複製純文字")
        if clip.kind == "text":
            if clip.fmt != PLAIN and not clip.text.strip():
                return self.send_text(400, f"這段 {clip.fmt} 內容裡沒有文字")
            if not clip.text:
                return self.send_text(400, "剪貼簿是空的，先在手機上複製文字或圖片")
        try:
            self.state.deliver(clip, self.headers.get("X-Clip-Source") == "setup-test")
        except Exception as e:  # 寫剪貼簿失敗
            log.exception("寫入剪貼簿失敗")
            return self.send_text(500, f"電腦端寫入剪貼簿失敗：{e}")
        self.state.note_manual_send(clip)
        # 只記格式與大小，不記內容和網址
        log.info("%s：%s（%s，Content-Type: %s，%d bytes，UA: %s%s），已寫入剪貼簿", PHONE_TO_PC, clip.summary(),
                 "整個網頁→放網址" if clip.page else clip.fmt, (ctype or "無").split(";")[0], len(body),
                 (self.headers.get("User-Agent") or "無")[:60],
                 "，各份：" + "；".join(clip.parts) if clip.parts else "")
        if clip.page:
            return self.send_text(200, say(PHONE_TO_PC, clip_preview(clip), "放進電腦的是網址，不是圖片",
                                           "這張圖片帶連結，捷徑送來的是連結的網頁。要傳圖片，先存到「照片」再拷貝"))
        return self.send_text(200, say(PHONE_TO_PC, clip_preview(clip),
                                       "放進電腦剪貼簿，保留原本的格式" if clip.styled else "放進電腦剪貼簿"))


class AdminHandler(_Base):
    def _route(self):
        port = self.server.server_address[1]
        if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send_text(403, "forbidden")
            return None
        parts = urllib.parse.urlsplit(self.path).path.split("/")
        if len(parts) < 2 or not hmac.compare_digest(parts[1].encode("utf-8", "ignore"),
                                                     self.state.admin_token.encode("ascii")):
            self.send_text(404, "not found")
            return None
        return "/".join(parts[2:])

    def _same_origin(self) -> bool:
        port = self.server.server_address[1]
        origin = self.headers.get("Origin")
        return origin in (None, f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def do_GET(self):
        sub = self._route()
        if sub is None:
            return
        if sub == "":
            return self.send_html(200, pages.pc_setup(self.state.public_url()))
        if sub == "status":
            return self.send_json(200, self.state.status())
        return self.send_text(404, "not found")

    def do_POST(self):
        sub = self._route()
        if sub is None:
            return
        if not self._same_origin():
            return self.send_text(403, "forbidden")
        raw = self.read_body(16384)
        data = {}
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                return self.send_json(400, {"error": "請求格式不對"})
        if sub == "pair":
            if not self.state.public_url():
                return self.send_json(409, {"error": "連線還在準備中，請等幾秒後會自動出現條碼"})
            token = self.state.new_pair()
            url = self.state.public_url(f"/setup/{token}")
            # url 只回給本機設定頁（同樣的內容就在 QR 裡），頁面不顯示
            return self.send_json(200, {"svg": pages.qr_svg(url), "url": url, "seconds": PAIR_TTL})
        if sub == "rotate":
            self.state.rotate_key()
            return self.send_json(200, {"ok": True})
        if sub == "mode":
            if not self.state.on_set_mode:
                return self.send_json(501, {"error": "不支援切換模式"})
            try:
                res = self.state.on_set_mode(data)
                return self.send_json(200, res or {"ok": True})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
        if sub == "autostart":
            if not self.state.on_set_autostart:
                return self.send_json(501, {"error": "不支援設定開機啟動"})
            try:
                res = self.state.on_set_autostart(bool(data.get("enabled")))
                return self.send_json(200, {"ok": True, "autostart": bool(res)})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
        if sub == "setup-custom":
            if not self.state.on_setup_custom:
                return self.send_json(501, {"error": "不支援線上設定自有網域"})
            try:
                res = self.state.on_setup_custom(str(data.get("hostname") or ""))
                return self.send_json(200, res or {"ok": True})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
        if sub == "toggle":
            if not self.state.on_toggle_setting:
                return self.send_json(501, {"error": "不支援切換設定"})
            try:
                res = self.state.on_toggle_setting(str(data.get("key") or ""), data.get("value"))
                return self.send_json(200, res or {"ok": True})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
        return self.send_text(404, "not found")


class _ExclusiveHTTPServer(ThreadingHTTPServer):
    """在 Windows 停用 SO_REUSEADDR 並啟用 SO_EXCLUSIVEADDRUSE，避免與已執行程式默默搶到同一個 port。"""
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_public_server(state: State, bind_host: str = "127.0.0.1", port: int = None, fallback_port: bool = False):
    pub = type("Pub", (PublicHandler,), {"state": state})
    want = int(state.cfg["public_port"] if port is None else port)
    try:
        srv = _ExclusiveHTTPServer((bind_host, want), pub)
    except OSError:
        if not fallback_port:
            raise
        srv = _ExclusiveHTTPServer((bind_host, 0), pub)
    srv.daemon_threads = True
    return srv


def make_servers(state: State, public_host: str = "127.0.0.1",
                 fallback_admin: bool = False, fallback_public: bool = False):
    public = make_public_server(state, public_host, fallback_port=fallback_public)
    adm = type("Adm", (AdminHandler,), {"state": state})
    try:
        admin = _ExclusiveHTTPServer(("127.0.0.1", int(state.cfg["admin_port"])), adm)
    except OSError:
        if not fallback_admin:
            public.server_close()
            raise
        admin = _ExclusiveHTTPServer(("127.0.0.1", 0), adm)
    admin.daemon_threads = True
    return public, admin
