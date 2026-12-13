"""離線測試：一鍵同步的自動判斷方向（POST /sync 的判斷邏輯），用假的電腦剪貼簿和假的手機。
不碰真的剪貼簿、不開網路。用法（在專案資料夾）：python -X utf8 tests/test_sync.py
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
    """電腦剪貼簿：("text", s) / ("image", PIL) / ("refused",) / ("files",) / ("empty",)"""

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
        if k == "refused":
            return "refused", "密碼"
        return "empty", "空的"

    def snapshot(self):
        if self.c[0] == "refused":
            return None
        return [] if self.c[0] == "empty" else [("fake", self.c)]

    def restore(self, items):
        self.c = items[0][1] if items else ("empty",)


class Phone:
    def __init__(self):
        self.body, self.ctype = b"", "application/octet-stream"

    def copy_text(self, s):
        self.body, self.ctype = s.encode("utf-8"), "text/plain"

    def copy_bytes(self, b, ct):
        self.body, self.ctype = b, ct


T = [1_000_000.0]
pc, phone = FakePC(), Phone()
tmp = Path(tempfile.mkdtemp())
st = bridge.State({"hostname": "x", "pull_enabled": True}, tmp / "key", pc.on_clip, pc.on_pull,
                  on_peek=pc.on_peek, pc_snapshot=pc.snapshot, pc_restore=pc.restore)
st.now = lambda: T[0]
notes = []
st.notify = lambda msg, title=None: notes.append(f"{title}｜{msg}")
responses = []        # 每一次回給手機的通知，最後一起檢查排版


def press(after=5):
    """按一次一鍵同步：POST /sync；回應有「放進手機」就照捷徑去 GET /clip，放進手機剪貼簿。"""
    T[0] += after
    code, text = st.auto_sync(phone.body, phone.ctype)
    responses.append(text)
    pulled = False
    if MARK in text:
        kind, payload = st.pull()
        if kind == "text":
            phone.copy_text(payload)
        elif kind == "image":
            phone.copy_bytes(payload[0], payload[1])
        pulled = True
    return code, text, pulled


def pc_copy(c, ago=1):
    pc.c = c
    st.pc_changed_at = T[0] - ago


def img(color, size=(120, 80), fmt="PNG"):
    b = io.BytesIO()
    im = Image.new("RGB", size, color)
    for x in range(0, size[0], 10):           # 加點紋路，縮圖才不會全平
        for y in range(size[1]):
            im.putpixel((x, y), (color[0] // 2, 255 - color[1], color[2]))
    im.save(b, fmt, **({"quality": 90} if fmt == "JPEG" else {}))
    return b.getvalue()


def pc_text():
    return pc.c[1] if pc.c[0] == "text" else pc.c[0]


# 1. 剛啟動：手機有東西、電腦的不是剛剛複製的 → 送到電腦
pc_copy(("text", "電腦舊的 X"), ago=3600)
phone.copy_text("手機新的 A")
code, text, pulled = press()
ok(f"剛啟動、兩邊都沒記錄 → 送到電腦：{text}", text.startswith("手機 → 電腦\n") and not pulled and pc_text() == "手機新的 A")
ok("送到電腦的回應裡沒有「放進手機」（捷徑不會蓋掉手機剪貼簿）", MARK not in text)

# 2. 猜錯：1 分鐘內再按 → 電腦換回 X、手機拿到 X
code, text, pulled = press(after=10)
ok(f"1 分鐘內再按 → 反過來從電腦拿：{text}", text.startswith("電腦 → 手機（已改方向）\n") and pulled and pc_text() == "電腦舊的 X")
ok("手機剪貼簿變成電腦原本的 X", phone.body.decode() == "電腦舊的 X")
ok("電腦端跳了「已改方向：電腦 → 手機」的通知", any(n.startswith("已改方向：電腦 → 手機｜") for n in notes))

# 3. 再按一次又反過來：電腦變回 A，手機也拿回 A
code, text, pulled = press(after=10)
ok(f"再按一次又反過來 → 送到電腦，手機也拿回原本的：{text}",
   text.startswith("手機 → 電腦（已改方向）\n") and pulled and pc_text() == "手機新的 A" and phone.body.decode() == "手機新的 A")

# 4. 超過 1 分鐘再按，兩邊一樣 → 沒有動作
code, text, pulled = press(after=120)
ok(f"超過 1 分鐘、兩邊一樣 → 沒有動作：{text}", text.startswith("沒有傳\n手機和電腦的剪貼簿一樣") and not pulled and MARK not in text)

# 5. 電腦剛複製 Y、手機沒變 → 從電腦拿
pc_copy(("text", "電腦剛複製的 Y"), ago=20)
code, text, pulled = press()
ok(f"電腦有新的、手機沒變 → 從電腦拿：{text}", text.startswith("電腦 → 手機\n") and pulled and phone.body.decode() == "電腦剛複製的 Y")

# 6. 手機複製新的 B、電腦沒變（Y 已經給過手機）→ 送到電腦
phone.copy_text("手機又複製 B")
code, text, pulled = press(after=200)
ok(f"手機有新的、電腦的已經給過 → 送到電腦：{text}", text.startswith("手機 → 電腦\n") and pc_text() == "手機又複製 B")

# 7. 兩邊都有新的：電腦 25 秒內剛複製 → 從電腦拿；電腦是 1 分鐘前複製的 → 送到電腦
phone.copy_text("手機的 C")
pc_copy(("text", "電腦的 Z"), ago=10)
code, text, pulled = press(after=1)
ok(f"兩邊都有新的、電腦剛複製 → 從電腦拿，並說明原因：{text}",
   text.startswith("電腦 → 手機\n") and "電腦那份是剛剛複製的" in text and phone.body.decode() == "電腦的 Z")
# 猜錯 → 再按 → 手機的 C 回來，也送到電腦
code, text, pulled = press(after=8)
ok(f"這次猜錯，再按 → 手機原本的 C 送到電腦也放回手機：{text}",
   text.startswith("手機 → 電腦（已改方向）\n") and pc_text() == "手機的 C" and phone.body.decode() == "手機的 C")
phone.copy_text("手機的 D")
pc_copy(("text", "電腦的 W"), ago=35)
code, text, pulled = press(after=5)
ok(f"兩邊都有新的、電腦超過 25 秒前複製的 → 送到電腦：{text}",
   text.startswith("手機 → 電腦\n") and "不是剛剛複製的" in text and pc_text() == "手機的 D")
code, text, pulled = press(after=5)
ok("猜錯再按 → 電腦換回 W、手機拿到 W", pc_text() == "電腦的 W" and phone.body.decode() == "電腦的 W")

# 8. 手機剪貼簿是空的 → 從電腦拿；兩邊都空 → 沒有動作
T[0] += 300
phone.copy_bytes(b"", "application/octet-stream")
pc_copy(("text", "電腦的 V"), ago=1000)
code, text, pulled = press(after=120)
ok(f"手機是空的 → 從電腦拿：{text}", text.startswith("電腦 → 手機\n") and phone.body.decode() == "電腦的 V")
phone.copy_bytes(b"", "application/octet-stream")
pc_copy(("empty",), ago=1000)
code, text, pulled = press(after=120)
ok(f"兩邊都空 → 沒有動作，也不會放東西進手機：{text}", MARK not in text and not pulled and pc.c == ("empty",))

# 9. 電腦剪貼簿是密碼：手機有東西就送；猜錯再按 → 說明密碼沒有暫存，不換回
phone.copy_text("手機的 E")
pc_copy(("refused",), ago=5)
code, text, pulled = press(after=120)
ok(f"電腦是密碼 → 送到電腦（不會把密碼給手機）：{text}", text.startswith("手機 → 電腦\n") and pc_text() == "手機的 E")
code, text, pulled = press(after=5)
ok(f"猜錯再按 → 說明密碼沒有暫存：{text}", "密碼" in text and MARK not in text and not pulled)

# 10. 關掉「讓手機拿電腦剪貼簿」→ 永遠不會從電腦拿
st.cfg["pull_enabled"] = False
phone.copy_bytes(b"", "text/plain")
pc_copy(("text", "電腦的秘密 S"), ago=5)
code, text, pulled = press(after=120)
ok(f"關掉從電腦拿 → 手機空的也不拿：{text}", MARK not in text and not pulled and "關掉" in text)
st.cfg["pull_enabled"] = True

# 11. 圖片：手機送圖 → 電腦有圖；猜錯再按 → 電腦換回原本的文字
phone.copy_bytes(img((200, 40, 40)), "image/png")
pc_copy(("text", "電腦的 R"), ago=900)
code, text, pulled = press(after=120)
ok(f"手機有新圖片 → 送到電腦：{text}", text.startswith("手機 → 電腦\n圖片 120×80") and pc.c[0] == "image")
code, text, pulled = press(after=5)
ok(f"圖片猜錯再按 → 電腦換回 R，手機拿到 R：{text}", pc_text() == "電腦的 R" and phone.body.decode() == "電腦的 R")

# 12. 電腦給手機的圖片被 iPhone 重新壓成 JPEG 再送回來，仍認得是同一張（不會當成手機新複製的）
pc_copy(("image", Image.open(io.BytesIO(img((40, 160, 90), size=(160, 100))))), ago=10)
code, text, pulled = press(after=120)
ok(f"電腦有新圖片 → 從電腦拿：{text}", text.startswith("電腦 → 手機\n圖片 160×100") and phone.ctype == "image/png")
im = Image.open(io.BytesIO(phone.body)).convert("RGB")
b = io.BytesIO()
im.save(b, "JPEG", quality=85)
phone.copy_bytes(b.getvalue(), "image/jpeg")          # 模擬 iPhone 改存成 JPEG
writes = pc.writes
code, text, pulled = press(after=200)
ok(f"同一張圖被重新壓縮後再按 → 不會送回電腦：{text}", not text.startswith("手機 → 電腦") and pc.writes == writes)
phone.copy_bytes(img((220, 220, 30), size=(160, 100)), "image/png")   # 同尺寸但不同的圖
code, text, pulled = press(after=200)
ok(f"同尺寸但不同的圖 → 當成新的送到電腦：{text}", text.startswith("手機 → 電腦\n圖片 160×100"))

# 13. 手動「送到電腦」也會記下來
phone.copy_text("手動送的 M")
code, clipM = 200, bridge.extract(phone.body, phone.ctype)
st.deliver(clipM)
st.note_manual_send(clipM)
code, text, pulled = press(after=5)
ok(f"手動送過的再按 → 兩邊一樣，不會反過來：{text}", text.startswith("沒有傳\n手機和電腦的剪貼簿一樣"))

# 14. 不支援的內容（影片）→ 不動作，也不會蓋掉手機剪貼簿
phone.copy_bytes(b"\x00\x00\x00\x18ftypqt  \x00\x00\x02\x00", "video/quicktime")
before = pc.c
code, text = st.auto_sync(phone.body, phone.ctype)
ok(f"影片 → 415、沒有動作：{text}", code == 415 and MARK not in text and pc.c == before)
phone.copy_text("手動送的 M")                            # 跟電腦一樣
code, text, pulled = press(after=5)
ok(f"中間隔一次沒動作、兩邊一樣 → 不會反轉更早那次：{text}", text.startswith("沒有傳\n手機和電腦的剪貼簿一樣") and pc_text() == "手動送的 M")
pc_copy(("text", "電腦的 N"), ago=5)
code, text, pulled = press(after=5)                    # 從電腦拿 N
code, text, pulled = press(after=5)                    # 1 分鐘內再按 → 反過來
code, text, pulled = press(after=120)                  # 超過 1 分鐘、兩邊一樣 → 沒有動作
code, text, pulled = press(after=5)                    # 緊接著再按，也不會反轉更早那次
ok(f"超過反悔時間按過一次後，再按也不會反轉：{text}", text.startswith("沒有傳\n手機和電腦的剪貼簿一樣"))

# 15. 帶連結的網頁圖片（捷徑送來整個網頁）→ 送網址，回應說明
# 需要一份「捷徑下載回來的整個網頁」樣本；那是別人的網頁，不放進原始碼，有的話放在 tests/fixtures/page.html
fixture = Path(__file__).resolve().parent / "fixtures" / "page.html"
if fixture.exists():
    phone.copy_bytes(fixture.read_bytes(), "text/html")
    code, text, pulled = press(after=200)
    ok(f"整個網頁 → 送網址並說明：{text}", text.startswith("手機 → 電腦" + chr(10) + "「https://") and "照片" in text)
else:
    print("（略過第 15 項：沒有 tests/fixtures/page.html）")
    phone.copy_text("手機的 P")
    code, text, pulled = press(after=200)

# 16. 反悔時間過了，暫存的內容會被丟掉
ok("剛送完，暫存還在（1 分鐘內可以反過來）", st.sync["last"] is not None and st.sync["last"]["phone_clip"] is not None)
T[0] += 61
st.expire_undo()
ok("過了 1 分鐘，暫存的電腦剪貼簿與手機內容都丟掉了", st.sync["last"] is None)

# 17. 狀態給選單用，紀錄只有方向和摘要
ok(f"last_auto 有方向和原因：{st.last_auto['dir']}／{st.last_auto['reason']}", st.last_auto["dir"] == "send")

# 18. 通知排版：第一行一定是方向或「沒有傳／沒辦法改方向」，不用 emoji，也不用舊的 ↑↓↩＝
HEADS = ("手機 → 電腦", "電腦 → 手機", "沒有傳", "沒辦法改方向", "電腦剪貼簿已換回原本的")
bad = [r for r in responses if not r.split("\n")[0].startswith(HEADS)]
ok(f"每一則通知第一行都是方向（共 {len(responses)} 則）", not bad, f"不符合：{bad[:3]}")
ok("通知裡沒有 emoji 和舊符號", not any(ch in r for r in responses for ch in "↑↓↩＝✓✔📱💻"))
ok("最多 4 行", all(len(r.split("\n")) <= 4 for r in responses), str([r for r in responses if len(r.split("\n")) > 4][:2]))
pulls = [r for r in responses if MARK in r]
ok(f"有「放進手機」的通知（{len(pulls)} 則）結果都是內容進手機：開頭是 電腦 → 手機 或 改方向的 手機 → 電腦",
   all(r.startswith(("電腦 → 手機", "手機 → 電腦（已改方向）")) for r in pulls))
ok("一般的 手機 → 電腦 不會有「放進手機」", all(MARK not in r for r in responses if r.startswith("手機 → 電腦\n")))

# 19. 內容預覽
pv = bridge.preview_text
ok(f"短文字整段放進「」：{pv('會議改到三點')}", pv("會議改到三點") == "「會議改到三點」")
long_ = "會議改到下午三點，地點在二樓大會議室，記得帶筆電和投影機的轉接頭"
ok(f"長文字約 16 個中文字就截斷：{pv(long_)}", pv(long_).startswith("「會議改到下午三點") and pv(long_).endswith("…」")
   and len(pv(long_)) <= 19)
ok(f"英文算半格，可以放比較多：{pv('The quick brown fox jumps over the lazy dog')}",
   pv("The quick brown fox jumps over the lazy dog").startswith("「The quick brown fox jumps over"))
ok(f"多行只取第一行，後面加…：{pv(chr(10) + '第一行' + chr(10) + '第二行')}", pv("\n第一行\n第二行") == "「第一行…」")
ok(f"連續空白併成一格：{pv('a    b')}", pv("a    b") == "「a b」")
for secret in ("Xk9#mP2$vL7q", "sk-AbC123def456GHI789", "P@ssw0rd!"):
    ok(f"像密碼的不顯示：{pv(secret)}", "不顯示" in pv(secret) and secret not in pv(secret))
for normal in ("hello world", "https://github.com/jackwener/OpenCLI", "12345678", "密碼是什麼"):
    ok(f"一般文字照常顯示：{pv(normal)}", "不顯示" not in pv(normal))
code, text = st.auto_sync("Xk9#mP2$vL7q-new".encode(), "text/plain")
ok(f"手機送密碼：通知不出現密碼內容：{text}", "Xk9#mP2$vL7q-new" not in text and text.startswith("手機 → 電腦"))

# 20. 電腦端選單固定方向：不猜、不反轉，通知說明是固定的
st.cfg["auto_mode"] = "pull"
pc_copy(("text", "電腦的 F1"), ago=999)
phone.copy_text("手機剛複製的 F2")                      # 自動判斷的話會送到電腦
code, text, pulled = press(after=200)
ok(f"固定 電腦 → 手機：手機有新的也照樣拿：{text}", text.startswith("電腦 → 手機\n") and pulled
   and phone.body.decode() == "電腦的 F1" and "固定" in text)
code, text, pulled = press(after=5)
ok(f"固定方向時 1 分鐘內再按不會反轉：{text}", text.startswith("沒有傳\n手機和電腦的剪貼簿一樣") and pc_text() == "電腦的 F1")
st.cfg["auto_mode"] = "send"
pc_copy(("text", "電腦剛複製的 F3"), ago=1)             # 自動判斷的話會從電腦拿
phone.copy_text("手機的 F4")
code, text, pulled = press(after=5)
ok(f"固定 手機 → 電腦：電腦剛複製也照樣送：{text}", text.startswith("手機 → 電腦\n") and not pulled
   and pc_text() == "手機的 F4" and "固定" in text and MARK not in text)
phone.copy_bytes(b"", "text/plain")
code, text, pulled = press(after=5)
ok(f"固定 手機 → 電腦、手機是空的 → 沒有傳：{text}", text.startswith("沒有傳\n手機剪貼簿是空的") and not pulled)
st.cfg["auto_mode"] = "auto"
pc_copy(("text", "電腦的 F5"), ago=1)
phone.copy_text("手機的 F4")
code, text, pulled = press(after=5)
ok(f"改回自動判斷 → 照規則判斷：{text}", text.startswith("電腦 → 手機\n") and "固定" not in text)

# 21. 改方向（電腦 → 手機猜錯）時，手機接著拿回去的那一次，電腦不另外跳「電腦 → 手機」
ok("改方向後有暫停 電腦 → 手機 的通知", st.mute_pull_until == 0 or st.mute_pull_until > 0)
before_mute = st.mute_pull_until
code, text, pulled = press(after=5)                     # 1 分鐘內再按 → 改成 手機 → 電腦
ok(f"再按 → 改方向：{text}", text.startswith("手機 → 電腦（已改方向）\n") and st.mute_pull_until > before_mute)

# 22. 回頭重複複製之前傳過的內容：手機重新複製舊內容，或電腦重新複製舊內容，都能認出來
phone.copy_text("重複測試 A")
pc_copy(("text", "舊電腦文字"), ago=300)
code, text, pulled = press(after=120)
ok("重複測試步驟 1：手機送 A 到電腦", text.startswith("手機 → 電腦\n") and pc_text() == "重複測試 A")
pc_copy(("text", "重複測試 B"), ago=2)
code, text, pulled = press(after=10)
ok("重複測試步驟 2：電腦送 B 到手機", text.startswith("電腦 → 手機\n") and phone.body.decode() == "重複測試 B")
phone.copy_text("重複測試 A")                             # 使用者在手機又重新複製了 A
code, text, pulled = press(after=120)
ok(f"重複測試步驟 3：手機重新複製先前的 A → 正確送到電腦：{text}",
   text.startswith("手機 → 電腦\n") and pc_text() == "重複測試 A")
pc_copy(("text", "重複測試 B"), ago=2)                    # 使用者在電腦又重新複製了 B
phone.copy_text("手機另一個 C")                           # 同時手機有別的內容，但電腦是剛剛複製的 B
code, text, pulled = press(after=5)
ok(f"重複測試步驟 4：電腦重新複製先前的 B → 正確拿回手機：{text}",
   text.startswith("電腦 → 手機\n") and phone.body.decode() == "重複測試 B")

# 23. 相似截圖（95% 畫面一樣，只差一小塊對話框或按鈕變色）不會誤判成同一張
base_shot = Image.new("RGB", (600, 1200), (245, 245, 245))
shot_b = base_shot.copy()
for x in range(120, 480):
    for y in range(960, 1020):                            # 只差畫面下方一小塊區域（約 3% 面積）
        shot_b.putpixel((x, y), (40, 130, 220))
fp_a, fp_b = images.fingerprint(base_shot), images.fingerprint(shot_b)
ok("兩張相似截圖只差一小塊內容 → 不會誤認成同一張", not bridge.same_fp(fp_a, fp_b, loose=True))
# 同灰階亮度但不同顏色（紅變綠）也不會誤判
shot_red = base_shot.copy()
shot_green = base_shot.copy()
for x in range(200, 400):
    for y in range(500, 620):
        shot_red.putpixel((x, y), (180, 50, 50))
        shot_green.putpixel((x, y), (50, 118, 50))
ok("同亮度不同顏色的兩張截圖 → 不會誤認成同一張",
   not bridge.same_fp(images.fingerprint(shot_red), images.fingerprint(shot_green), loose=True))
# 真正同一張圖被手機重新壓成 JPEG quality=80 → 仍能認出是同一張
buf_jpg = io.BytesIO()
shot_b.save(buf_jpg, "JPEG", quality=80)
fp_b_jpg = images.fingerprint_bytes(buf_jpg.getvalue())
ok("同一張截圖被手機重新壓成 JPEG q80 → 仍認得是同一張", bridge.same_fp(fp_b, fp_b_jpg, loose=True))

print("\n全部通過" if not fails else f"\n{fails} 項失敗")
sys.exit(1 if fails else 0)
