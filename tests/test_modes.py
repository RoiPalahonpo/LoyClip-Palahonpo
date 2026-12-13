"""離線測試：三種連線模式（免費臨時連線 / 同 Wi-Fi / 自有網域）、設定頁渲染與管理端 API。
不碰真的剪貼簿、不開對外 tunnel、不改動系統開機啟動。
用法：python -X utf8 tests/test_modes.py
"""
import argparse
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

proj = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
sys.path.insert(0, str(proj))

import app as app_mod  # noqa: E402
import bridge  # noqa: E402
import pages  # noqa: E402
import tunnel as tunnel_mod  # noqa: E402

fails = 0


def ok(name, cond, detail=""):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name + (f"\n  {detail}" if detail and not cond else ""))


# 1. 電腦端設定頁渲染檢查
pc_html = pages.pc_setup("https://demo.trycloudflare.com")
ok("電腦設定頁包含三種連線模式卡片",
   all(f'data-mode="{m}"' in pc_html for m in ("quick", "lan", "custom")))
ok("電腦設定頁包含作者署名", "啪啦本舖洛伊" in pc_html and "Palahonpo.com" in pc_html)
ok("電腦設定頁無未替換佔位符", "__BASE__" not in pc_html and "__INITHOST__" not in pc_html)
ok("電腦設定頁顯示初始同步網址", "https://demo.trycloudflare.com/sync" in pc_html)

# 2. 手機端設定頁：HTTPS 與 HTTP（同 Wi-Fi）分別正確渲染
k = "a" * 40
ph_https = pages.phone_setup("https://abc-xyz.trycloudflare.com", k)
ok("手機設定頁 HTTPS 保留 https:// 與網頁版推薦標章",
   "https://abc-xyz.trycloudflare.com/sync" in ph_https
   and "https://<wbr>abc-xyz.trycloudflare.com<wbr>/sync" in ph_https
   and "最簡單・30 秒上手" in ph_https)
ok("手機設定頁包含兩個乾淨版 iCloud 一鍵捷徑按鈕",
   "b16bd4d6868f41a083b4151a730e6b48" in ph_https
   and "20a79932e239460ea190fef7e5082408" in ph_https)

ph_http = pages.phone_setup("http://192.168.1.50:8790", k)
ok("手機設定頁同 Wi-Fi 模式保留 http://（不誤寫成 https）",
   "http://192.168.1.50:8790/sync" in ph_http
   and "http://<wbr>192.168.1.50:8790<wbr>/sync" in ph_http
   and "https://<wbr>192.168.1.50:8790" not in ph_http)
ok("手機設定頁同 Wi-Fi 模式標記 iPhone 捷徑推薦並附網頁版提醒",
   "此模式推薦" in ph_http and "貼上框" in ph_http)

# 3. 網域清理與防呆
ok("clean_hostname 正規化大寫與前綴",
   tunnel_mod.clean_hostname("  HTTPS://Clip.Example.COM/sync ") == "clip.example.com")
bad_ok = True
for bad in ("", "localhost", "not a host", "http://127.0.0.1", "../evil.com"):
    try:
        tunnel_mod.clean_hostname(bad)
        bad_ok = False
    except ValueError:
        pass
ok("clean_hostname 正確拒絕不合法網域", bad_ok)

# 4. 區網候選位址格式
cands = app_mod.detect_lan_candidates(18790)
ok("detect_lan_candidates 回傳結構正確",
   isinstance(cands, list) and all({"host", "url", "label"} <= set(c) for c in cands))

# 5. App 實體在獨立暫存資料夾與高位 port 測試動態切換模式（不影響線上版）
tmp = Path(tempfile.mkdtemp(prefix="clip-bridge-modes-"))
app_mod.use_data_dir(tmp)
(tmp / "config.json").write_text(json.dumps({
    "connection_mode": "quick",
    "public_port": 19790,
    "admin_port": 19791,
    "metrics_port": 19792,
}), encoding="utf-8")

args = argparse.Namespace(headless=True, no_tunnel=True, autostart=False, data_dir=tmp)
inst = app_mod.App(args)
inst.state.on_clip = lambda _c: None
inst.state.on_peek = lambda: {"kind": "empty"}
inst.state.pc_snapshot = lambda: None
inst.start_core()


def req(url, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


try:
    adm = inst.setup_url()
    code, body = req(adm)
    ok("本機設定頁回傳 200 HTML", code == 200 and "第一步：選擇連線方式" in body)

    code, body = req(adm + "status")
    st = json.loads(body)
    ok("status 回傳預設為 quick 模式", code == 200 and st["connection_mode"] == "quick")

    code, body = req(adm + "pair", "POST", {})
    ok("quick 模式未取得網址前 pair 回傳 409 提示", code == 409 and "準備中" in body)

    # 切換到同 Wi-Fi 模式（動態改綁 0.0.0.0）
    code, body = req(adm + "mode", "POST", {"mode": "lan", "lan_host": "127.0.0.1"})
    ok("POST /mode 切換成 lan 成功", code == 200 and json.loads(body)["mode"] == "lan", body)

    code, body = req(adm + "status")
    st = json.loads(body)
    ok("切到 lan 後 public_base 為 http://127.0.0.1:<port>",
       st["connection_mode"] == "lan" and st["public_base"].startswith("http://127.0.0.1:"),
       str(st))

    code, body = req(adm + "pair", "POST", {})
    pair_res = json.loads(body)
    ok("lan 模式 pair 立即產出 SVG 條碼", code == 200 and "<svg" in pair_res.get("svg", ""))

    # 透過公開 port 打開手機設定頁與 /health
    code, body = req(f"http://127.0.0.1:{inst._public_port}/health")
    ok("lan 模式下 /health 正常回應 ok", code == 200 and body == "ok")

    code, body = req(pair_res["url"])
    ok("透過條碼網址開啟手機設定頁成功", code == 200 and "設定手機" in body and "此模式推薦" in body)

    # 用錯誤金鑰打 /sync：必須 401、pair_synced 為 False、last_auth_error 有紀錄
    r_bad = urllib.request.Request(
        f"http://127.0.0.1:{inst._public_port}/sync",
        data="wrong-key-test".encode("utf-8"),
        headers={"key": "WRONG_KEY_000000", "Content-Type": "text/plain; charset=utf-8"},
        method="POST",
    )
    try:
        urllib.request.urlopen(r_bad, timeout=5)
        bad_code = 200
    except urllib.error.HTTPError as e:
        bad_code = e.code
    st_bad = json.loads(req(adm + "status")[1])
    ok("錯誤金鑰回 401 且不會誤打勾（pair_synced=False，帶錯誤提示）",
       bad_code == 401 and st_bad["pair_synced"] is False and (st_bad.get("last_auth_error") or {}).get("reason") == "金鑰不對",
       str((bad_code, st_bad.get("pair_synced"), st_bad.get("last_auth_error"))))

    # 改用正確金鑰打 /sync：200 且 pair_synced=True、錯誤提示自動清除
    r_ok = urllib.request.Request(
        f"http://127.0.0.1:{inst._public_port}/sync",
        data="hello-right-key".encode("utf-8"),
        headers={"key": inst.state.key, "Content-Type": "text/plain; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(r_ok, timeout=5) as resp:
        ok_code = resp.status
    st_ok = json.loads(req(adm + "status")[1])
    ok("正確金鑰同步成功後才打勾並清除錯誤提示",
       ok_code == 200 and st_ok["pair_synced"] is True and st_ok.get("last_auth_error") is None,
       str((ok_code, st_ok.get("pair_synced"), st_ok.get("last_auth_error"))))

    # 若後續第二支捷徑（GET /clip）用錯金鑰，也會立刻取消打勾並跳錯誤提示
    r_bad_pull = urllib.request.Request(
        f"http://127.0.0.1:{inst._public_port}/clip",
        headers={"key": "WRONG_KEY_PULL"},
        method="GET",
    )
    try:
        urllib.request.urlopen(r_bad_pull, timeout=5)
        bp_code = 200
    except urllib.error.HTTPError as e:
        bp_code = e.code
    st_bp = json.loads(req(adm + "status")[1])
    ok("GET /clip 用錯金鑰時會立刻取消打勾並回報金鑰錯誤",
       bp_code == 401 and st_bp["pair_synced"] is False and (st_bp.get("last_auth_error") or {}).get("reason") == "金鑰不對")

    # 切換設定開關
    code, body = req(adm + "toggle", "POST", {"key": "notify", "value": False})
    ok("POST /toggle 可即時關閉通知並寫入 config.json",
       code == 200 and json.loads((tmp / "config.json").read_text(encoding="utf-8"))["notify"] is False)

    # 切回 quick 模式（動態切回 127.0.0.1）
    code, body = req(adm + "mode", "POST", {"mode": "quick"})
    ok("切回 quick 模式成功且本機 /health 仍正常",
       code == 200 and req(f"http://127.0.0.1:{inst._public_port}/health")[0] == 200)

    # 測試 Windows 連接埠占用退避（不可跟已執行程式搶同一個 port）
    state2 = bridge.State(
        {"public_port": inst._public_port, "admin_port": inst._admin_port, "connection_mode": "quick", "max_bytes": 1024},
        tmp / ".clip_key_2", lambda _c: None,
    )
    pub2, adm2 = bridge.make_servers(state2, fallback_admin=True, fallback_public=True)
    try:
        t_adm2 = threading.Thread(target=adm2.serve_forever, daemon=True)
        t_adm2.start()
        ok("占用同一 port 時不會搶綁，會自動退避到新空閒 port",
           pub2.server_address[1] != inst._public_port and adm2.server_address[1] != inst._admin_port,
           f"pub2={pub2.server_address[1]} adm2={adm2.server_address[1]}")
        c2, b2 = req(f"http://127.0.0.1:{adm2.server_address[1]}/{state2.admin_token}/")
        ok("退避後的新設定頁可正常回傳 200（不會跳 not found）", c2 == 200 and "第一步：選擇連線方式" in b2)
    finally:
        adm2.shutdown()
        adm2.server_close()
        pub2.server_close()
finally:
    inst.stop_core()

print("\n全部通過" if not fails else f"\n{fails} 項失敗")
sys.exit(1 if fails else 0)
