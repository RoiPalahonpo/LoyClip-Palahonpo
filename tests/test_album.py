"""離線測試：電腦的圖片存進手機相簿（image_to_album），用假的電腦剪貼簿和照新捷徑做的假手機。
用法: python -X utf8 tests/test_album.py [程式資料夾，預設是上一層]
"""
import io
import sys
import tempfile
from pathlib import Path

proj = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
sys.path.insert(0, str(proj))
import bridge  # noqa: E402
import images  # noqa: E402
from PIL import Image  # noqa: E402

MARK = bridge.AUTO_MARK
fails = 0


def ok(name, cond, detail=""):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name + (f"\n  {detail}" if detail and not cond else ""))


class FakePC:
    def __init__(self):
        self.c = ("empty",)
        self.writes = 0

    def on_clip(self, clip):
        self.writes += 1
        if clip.image:
            if clip.image.get("png"):
                im = Image.open(io.BytesIO(clip.image["png"]))
            else:
                dib = clip.image["dib"]
                bmp = b"BM" + (14 + len(dib)).to_bytes(4, "little") + b"\0\0\0\0" + (54).to_bytes(4, "little") + dib
                im = Image.open(io.BytesIO(bmp))
            im.load()
            self.c = ("image", im)
        else:
            self.c = ("text", clip.text)

    def on_peek(self):
        k = self.c[0]
        if k == "text":
            return {"kind": "text", "fp": bridge.text_fp(self.c[1]), "summary": f"{len(self.c[1])} 字",
                    "preview": bridge.preview_text(self.c[1])}
        if k == "image":
            fp = images.fingerprint(self.c[1])
            return {"kind": "image", "fp": fp, "summary": f"{fp['w']}×{fp['h']} 圖片",
                    "preview": f"圖片 {fp['w']}×{fp['h']}"}
        return {"kind": k}

    def on_pull(self):
        k = self.c[0]
        if k == "text":
            return "text", self.c[1]
        if k == "image":
            data, mime = images.encode_for_phone(self.c[1])
            return "image", (data, mime, *self.c[1].size)
        return "empty", "空的"

    def snapshot(self):
        return [] if self.c[0] == "empty" else [("fake", self.c)]

    def restore(self, items):
        self.c = items[0][1] if items else ("empty",)


class Phone:
    def __init__(self):
        self.body, self.ctype = b"", "text/plain"
        self.album = []

    def copy_text(self, s):
        self.body, self.ctype = s.encode("utf-8"), "text/plain"

    def copy_image(self, color, size=(150, 90)):
        im = Image.new("RGB", size, color)
        for x in range(0, size[0], 6):
            for y in range(size[1]):
                im.putpixel((x, y), (color[2], 255 - color[0], color[1]))
        b = io.BytesIO()
        im.save(b, "PNG")
        self.body, self.ctype = b.getvalue(), "image/png"

    def clear(self):
        self.body, self.ctype = b"", "text/plain"

    def text(self):
        return self.body.decode("utf-8") if self.ctype == "text/plain" else self.ctype


T = [1_000_000.0]
pc, phone = FakePC(), Phone()
tmp = Path(tempfile.mkdtemp())
cfg = {"hostname": "x", "pull_enabled": True, "image_to_album": True}
st = bridge.State(cfg, tmp / "key", pc.on_clip, pc.on_pull,
                  on_peek=pc.on_peek, pc_snapshot=pc.snapshot, pc_restore=pc.restore)
st.now = lambda: T[0]
responses = []
pull_flags = []


def press(after=5, old_shortcut=False):
    """按一次：POST /sync；回應有「放進手機」就 GET /clip。新捷徑：圖片存進相簿、文字放剪貼簿。"""
    T[0] += after
    code, text = st.auto_sync(phone.body, phone.ctype)
    responses.append(text)
    if MARK in text:
        kind, payload = st.pull()
        pull_flags.append((kind, st.album_pull))
        if kind == "text":
            phone.copy_text(payload)
        elif kind == "image":
            if old_shortcut:
                phone.body, phone.ctype = payload[0], payload[1]
            else:
                phone.album.append(payload[0])
    return text


def pc_image(color, size=(160, 100), ago=1):
    im = Image.new("RGB", size, color)
    for x in range(0, size[0], 10):
        for y in range(size[1]):
            im.putpixel((x, y), (color[0] // 2, 255 - color[1], color[2]))
    pc.c = ("image", im)
    st.pc_changed_at = T[0] - ago


def pc_text(s, ago=1):
    pc.c = ("text", s)
    st.pc_changed_at = T[0] - ago


def pc_now():
    return pc.c[1] if pc.c[0] == "text" else pc.c[0]


# 先讓手機有一份電腦已經認得的內容
phone.copy_text("手機的 T")
pc_text("電腦舊的", ago=3600)
press(after=10)                                   # 手機 → 電腦

# A1. 電腦剛複製圖片 → 存進手機相簿，手機剪貼簿不變
pc_image((200, 60, 40), ago=2)
t = press(after=100)
lines = t.split("\n")
ok(f"電腦的圖片 → 第一行寫「電腦 → 手機相簿」：{t!r}", lines[0] == bridge.PC_TO_ALBUM and "圖片 160×100" in lines[1])
ok("回應有「放進手機」，新捷徑才會去拿", MARK in t and "放進手機相簿" in t and "剪貼簿" not in t)
ok("圖片進了相簿，手機剪貼簿沒變", len(phone.album) == 1 and phone.text() == "手機的 T")
ok("電腦這次記下是存進相簿（電腦通知用）", pull_flags[-1] == ("image", True))
ok(f"選單的上次方向是 電腦 → 手機相簿：{st.last_auto['dir']}", st.last_auto["dir"] == "pull-album"
   and bridge.AUTO_NAMES["pull-album"] == "電腦 → 手機相簿")

# A2. 過了 1 分鐘再按、兩邊都沒變 → 不會再存一張，也不會把手機舊的送到電腦
writes = pc.writes
t = press(after=200)
ok(f"再按 → 沒有傳，不重複存：{t!r}", t.startswith("沒有傳\n電腦的這張圖已經存進手機相簿") and MARK not in t
   and len(phone.album) == 1 and pc.writes == writes and pc.c[0] == "image")
t = press(after=5)
ok(f"馬上又按一次 → 還是沒有傳：{t!r}", t.startswith("沒有傳") and len(phone.album) == 1 and pc.c[0] == "image")

# A3. 猜錯：手機剛複製了 U、電腦剛複製圖片 → 判斷成 電腦 → 手機相簿；1 分鐘內再按 → 改成把 U 送到電腦
phone.copy_text("手機剛複製的 U")
pc_image((30, 90, 200), ago=5)
t = press(after=10)
ok(f"兩邊都有新的、電腦是剛剛複製的 → 存進相簿：{t!r}", t.startswith(bridge.PC_TO_ALBUM) and len(phone.album) == 2)
writes = pc.writes
t = press(after=8)
ok(f"1 分鐘內再按 → 改方向，U 送到電腦：{t!r}", t.startswith("手機 → 電腦（已改方向）") and pc_now() == "手機剛複製的 U"
   and pc.writes == writes + 1)
ok("改方向時不用再拿（沒有「放進手機」），相簿也沒有多一張", MARK not in t and len(phone.album) == 2)
ok("改方向的通知說明那張圖還在相簿、怎麼刪", "相簿" in t and "「照片」" in t and len(t.split("\n")) <= 4)

# A4. 改方向後 1 分鐘內又按 → 再反過來：電腦換回圖片，也存進相簿（使用者明確按了第三次）
t = press(after=8)
ok(f"再按又反過來 → 電腦換回圖片、存進相簿：{t!r}", t.startswith(f"{bridge.PC_TO_ALBUM}（已改方向）") and pc.c[0] == "image"
   and MARK in t and len(phone.album) == 3 and phone.text() == "手機剛複製的 U")

# A5. 手機剪貼簿是空的、電腦是圖片 → 存進相簿；1 分鐘內再按 → 說明沒辦法改方向；之後再按不重複存
phone.clear()
pc_image((90, 200, 90), ago=400)
t = press(after=200)
ok(f"手機是空的 → 電腦的圖片存進相簿：{t!r}", t.startswith(bridge.PC_TO_ALBUM) and len(phone.album) == 4)
t = press(after=5)
ok(f"1 分鐘內再按、手機原本是空的 → 沒辦法改方向：{t!r}", t.startswith("沒辦法改方向\n剛剛手機剪貼簿是空的")
   and "相簿" in t and len(phone.album) == 4 and pc.c[0] == "image")
t = press(after=200)
ok(f"手機還是空的再按 → 沒有傳，不重複存：{t!r}", t.startswith("沒有傳\n電腦的這張圖已經存進手機相簿") and len(phone.album) == 4)

# A6. 存進相簿之後，手機複製新的 → 照常送到電腦；電腦複製文字 → 照常放進手機剪貼簿
phone.copy_text("手機新的 V")
t = press(after=200)
ok(f"手機有新的 → 手機 → 電腦：{t!r}", t.startswith("手機 → 電腦\n") and pc_now() == "手機新的 V" and MARK not in t)
pc_text("電腦剛複製的文字 W", ago=2)
t = press(after=200)
ok(f"電腦的文字 → 放進手機剪貼簿，不是相簿：{t!r}", t.startswith("電腦 → 手機\n") and "放進手機剪貼簿" in t
   and "相簿" not in t and phone.text() == "電腦剛複製的文字 W" and len(phone.album) == 4)
ok("文字那次電腦通知寫剪貼簿", pull_flags[-1][0] == "text")

# A7. 固定 電腦 → 手機：圖片存過一次就不再存
cfg["auto_mode"] = "pull"
pc_image((240, 200, 20), ago=999)
t = press(after=200)
ok(f"固定方向 → 存進相簿：{t!r}", t.startswith(bridge.PC_TO_ALBUM) and "固定" in t and len(phone.album) == 5)
t = press(after=200)
ok(f"固定方向再按 → 沒有傳，不重複存：{t!r}", t.startswith("沒有傳\n電腦的這張圖已經存進手機相簿") and "固定" in t
   and len(phone.album) == 5)
cfg["auto_mode"] = "auto"

# A8. 手機還沒改捷徑（圖片放進剪貼簿）：照樣能用，不會重複，猜錯也能反轉
phone.copy_text("手機的 X")
press(after=200)                                   # 先讓電腦認得 X（手機 → 電腦）
pc_image((10, 120, 160), size=(180, 120), ago=2)
t = press(after=100, old_shortcut=True)
ok(f"舊捷徑：通知寫相簿，但圖片放進了手機剪貼簿：{t!r}", t.startswith(bridge.PC_TO_ALBUM) and phone.ctype.startswith("image/"))
t = press(after=200, old_shortcut=True)
ok(f"舊捷徑再按 → 兩邊一樣，沒有傳：{t!r}", t.startswith("沒有傳\n手機和電腦的剪貼簿一樣"))
pc_image((160, 20, 160), size=(180, 120), ago=2)
press(after=100, old_shortcut=True)
t = press(after=5, old_shortcut=True)
ok(f"舊捷徑 1 分鐘內再按 → 改方向，手機原本的圖送到電腦，但不叫手機拿回去：{t!r}",
   t.startswith("手機 → 電腦（已改方向）" + chr(10) + "圖片 180×120") and MARK not in t and pc.c[0] == "image"
   and "不會送回手機" in t and len(phone.album) == 5)

# A9. 關掉「電腦的圖片存進手機相簿」→ 跟以前一樣放進手機剪貼簿
cfg["image_to_album"] = False
phone.copy_text("手機的 Y")
press(after=200)
pc_image((70, 70, 220), ago=2)
t = press(after=100, old_shortcut=True)
ok(f"關掉後 → 電腦 → 手機、放進手機剪貼簿：{t!r}", t.startswith("電腦 → 手機\n") and "放進手機剪貼簿" in t
   and "相簿" not in t and pull_flags[-1] == ("image", False))
cfg["image_to_album"] = True

# A11. 網頁版來的（X-Clip-Client: web）：網頁不能存進相簿，圖片照舊放進手機剪貼簿，也不擋重複拿
cfg["auto_mode"] = "auto"
phone.copy_text("手機的 Z")
st.auto_sync(phone.body, phone.ctype, web=True)
T[0] += 200
pc_image((200, 200, 200), ago=2)
code, t = st.auto_sync(phone.body, phone.ctype, web=True)
responses.append(t)
ok(f"網頁版 → 電腦 → 手機、放進手機剪貼簿：{t!r}", t.startswith("電腦 → 手機" + chr(10)) and "放進手機剪貼簿" in t and "相簿" not in t)
kind, payload = st.pull(web=True)
ok("網頁版拿圖片 → 電腦通知不寫相簿", kind == "image" and st.album_pull is False)
kind, payload = st.pull()
ok("捷徑拿圖片 → 電腦通知寫相簿", kind == "image" and st.album_pull is True)

# A12. 手機送來的圖不再送回手機（主人回報：電腦 → 手機收到的是手機之前傳過去的舊圖）
cfg["auto_mode"] = "auto"
phone.copy_image((250, 120, 30))
t = press(after=200)
ok(f"手機送圖到電腦：{t!r}", t.startswith("手機 → 電腦\n圖片 150×90") and pc.c[0] == "image")
album_before = len(phone.album)
phone.clear()
t = press(after=200)
ok(f"手機剪貼簿空了、電腦還是手機那張圖 → 沒有傳，不存進相簿：{t!r}",
   t.startswith("沒有傳\n電腦剪貼簿是手機送來的那張圖") and MARK not in t and len(phone.album) == album_before)
cfg["auto_mode"] = "pull"
t = press(after=200)
ok(f"固定 電腦 → 手機、電腦是手機那張圖 → 沒有傳：{t!r}", t.startswith("沒有傳\n電腦剪貼簿是手機送來的那張圖")
   and len(phone.album) == album_before)
cfg["auto_mode"] = "auto"

# 手機有圖、電腦剛複製文字 → 文字放進手機剪貼簿；1 分鐘內再按（改方向）→ 手機的圖送到電腦，但不回到手機相簿
phone.copy_image((20, 200, 120))
press(after=200)                                   # 手機 → 電腦（電腦認得這張圖）
pc_text("電腦剛複製的文字 K", ago=2)
t = press(after=100)
ok(f"電腦的文字 → 放進手機剪貼簿：{t!r}", t.startswith("電腦 → 手機\n「電腦剛複製的文字 K」") and phone.text() == "電腦剛複製的文字 K")
t = press(after=5)
ok(f"1 分鐘內再按 → 改方向，手機原本的圖送到電腦：{t!r}", t.startswith("手機 → 電腦（已改方向）\n圖片 150×90") and pc.c[0] == "image")
ok("改方向時不叫手機拿回那張圖，相簿沒有多一張、手機剪貼簿還是文字",
   MARK not in t and len(phone.album) == album_before and phone.text() == "電腦剛複製的文字 K")

# 電腦之後真的複製了新的圖 → 照樣存相簿（只擋手機送來的那張）
pc_image((120, 40, 220), size=(140, 70), ago=2)
t = press(after=200)
ok(f"電腦剛複製的新圖 → 存進相簿：{t!r}", t.startswith(bridge.PC_TO_ALBUM) and len(phone.album) == album_before + 1)

# A10. 每一則通知的排版
HEADS = ("手機 → 電腦", "電腦 → 手機", "沒有傳", "沒辦法改方向", "電腦剪貼簿已換回原本的")
ok(f"第一行都是方向（共 {len(responses)} 則）", all(r.split("\n")[0].startswith(HEADS) for r in responses))
ok("最多 4 行", all(len(r.split("\n")) <= 4 for r in responses), str([r for r in responses if len(r.split("\n")) > 4][:2]))
ok("沒有 emoji", not any(ch in r for r in responses for ch in "📱💻🖼📷✓✔"))
ok("「放進手機相簿」一定出現在第一行是 電腦 → 手機相簿 的通知",
   all(r.split("\n")[0].startswith(bridge.PC_TO_ALBUM) for r in responses if "放進手機相簿" in r and "換回" not in r))

print("\n全部通過" if not fails else f"\n{fails} 項失敗")
sys.exit(1 if fails else 0)
